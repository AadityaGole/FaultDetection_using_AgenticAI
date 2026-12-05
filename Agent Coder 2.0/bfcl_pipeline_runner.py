"""Run only BFCL's mock-backed multi-turn categories with the official evaluator."""



from __future__ import annotations



import argparse

import contextlib

import hashlib

import json

import os

import sys

import subprocess

import tempfile

import time

from dataclasses import dataclass

from copy import deepcopy

from pathlib import Path

from typing import Any



from openai import APIError



from agents.bfcl_category_agent import BFCLCategoryAgent
from agents.bfcl_property_test_agent import BFCLPropertyTestAgent
from agents.bfcl_repair_agent import BFCLRepairAgent

from config import AppConfig

from bfcl_eval.eval_checker.multi_turn_eval.multi_turn_checker import (

    multi_turn_checker,

)

from bfcl_eval.model_handler.api_inference.openai_completion import (

    OpenAICompletionsHandler,

)

from bfcl_eval.utils import load_dataset_entry, load_ground_truth_entry

from formal_spec.adapter import FormalSpecAdapter

from llm.client import LLMClientError, build_llm_client

from utils.bfcl_property_tests import build_property_context, run_property_test_suite

from utils.bfcl_json import json_safe_bfcl_value

from utils.gemini_compat import gemini_compatible_tools



from utils.terminal_progress import TerminalProgress





SUPPORTED_CATEGORIES = (

    "multi_turn_base",

    "multi_turn_miss_func",

    "multi_turn_miss_param",

    "multi_turn_long_context",

)



EVALUATOR_MODEL_IDENTIFIER = "agentcoder_bfcl"





@dataclass(frozen=True)

class BFCLFormalSpecProblem:

    task_id: str

    text: str

    entry_point: str = "bfcl_tool_trajectory"





class _QuietOutput:

    def write(self, value: str) -> int:

        return len(value)



    def flush(self) -> None:

        return None





class _ProgressOpenAIHandler(OpenAICompletionsHandler):

    def __init__(

        self,

        *,

        on_request,

        request_timeout: float,

        gemini_compatible: bool = False,

        **kwargs: Any,

    ) -> None:

        self.request_timeout = request_timeout

        super().__init__(**kwargs)

        self._on_request = on_request

        self._gemini_compatible = gemini_compatible



    def _build_client_kwargs(self) -> dict[str, Any]:

        kwargs = super()._build_client_kwargs()

        kwargs.update(timeout=self.request_timeout, max_retries=0)

        return kwargs



    def _query_FC(self, inference_data: dict[str, Any]):

        try:

            request_started = time.time()

            message = inference_data["message"]

            tools = inference_data["tools"]

            inference_data["inference_input_log"] = {

                "message": repr(message),

                "tools": tools,

            }

            kwargs = {

                "messages": message,

                "model": self.model_name,

                "temperature": self.temperature,

            }

            if self._gemini_compatible:

                if tools:

                    kwargs["tools"] = gemini_compatible_tools(tools)

            elif tools:

                kwargs["tools"] = tools

            max_attempts = 6

            for attempt in range(max_attempts):

                try:

                    response = self.client.chat.completions.create(**kwargs)

                    return response, time.time() - request_started

                except Exception as exc:

                    err_str = str(exc)

                    is_rate_limit = (

                        "429" in err_str

                        or "quota" in err_str.lower()

                        or "resource_exhausted" in err_str.lower()

                        or "rate" in err_str.lower()

                    )

                    is_transient_error = (

                        "503" in err_str

                        or "502" in err_str

                        or "500" in err_str

                        or "504" in err_str

                        or "unavailable" in err_str.lower()

                        or "high demand" in err_str.lower()

                        or "internalservererror" in err_str.lower()

                    )

                    if attempt < max_attempts - 1 and (is_rate_limit or is_transient_error):

                        if is_rate_limit:

                            import re

                            match = re.search(r"retry(?:\s+in|\s*delay['\":\s]+)\s*(\d+(?:\.\d+)?)s?", err_str, re.IGNORECASE)

                            wait_seconds = float(match.group(1)) + 2.0 if match else 45.0

                            print(

                                f"\n[Rate Limit] 429 hit during tool query. Waiting {wait_seconds:.1f}s before retry (attempt {attempt + 1}/{max_attempts})...",

                                flush=True,

                            )

                        else:

                            wait_seconds = min(5.0 * (attempt + 1), 30.0)

                            print(

                                f"\n[Temporary Demand Spike] 503/server spike during tool query. Waiting {wait_seconds:.1f}s before retry (attempt {attempt + 1}/{max_attempts})...",

                                flush=True,

                            )

                        time.sleep(wait_seconds)

                    else:

                        raise

        finally:

            self._on_request()





class _ProgressLLMClient:

    def __init__(self, client: Any, on_request) -> None:

        self._client = client

        self._on_request = on_request
        self._last_call = 0.0



    def chat(self, **kwargs: Any) -> str:

        elapsed = time.monotonic() - self._last_call
        if elapsed < 4.0:
            time.sleep(4.0 - elapsed)
        self._last_call = time.monotonic()
        self._on_request()

        return self._client.chat(**kwargs)





def _write_json(path: Path, payload: Any) -> None:

    path.parent.mkdir(parents=True, exist_ok=True)

    temporary_path: Path | None = None

    try:

        with tempfile.NamedTemporaryFile(

            mode="w",

            encoding="utf-8",

            dir=path.parent,

            prefix=f".{path.name}.",

            suffix=".tmp",

            delete=False,

        ) as temporary_file:

            temporary_path = Path(temporary_file.name)

            json.dump(payload, temporary_file, indent=2, ensure_ascii=False)

            temporary_file.flush()

            os.fsync(temporary_file.fileno())

        os.replace(temporary_path, path)

    finally:

        if temporary_path is not None and temporary_path.exists():

            temporary_path.unlink()





def _write_text(path: Path, content: str) -> None:

    path.parent.mkdir(parents=True, exist_ok=True)

    temporary_path: Path | None = None

    try:

        with tempfile.NamedTemporaryFile(

            mode="w",

            encoding="utf-8",

            dir=path.parent,

            prefix=f".{path.name}.",

            suffix=".tmp",

            delete=False,

        ) as temporary_file:

            temporary_path = Path(temporary_file.name)

            temporary_file.write(content)

            temporary_file.flush()

            os.fsync(temporary_file.fileno())

        os.replace(temporary_path, path)

    finally:

        if temporary_path is not None and temporary_path.exists():

            temporary_path.unlink()





def _fingerprint(entry: dict[str, Any]) -> str:

    serialized = json.dumps(entry, sort_keys=True, ensure_ascii=False)

    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()





def _read_cached_artifact(

    path: Path,

    expected_id: str,

    fingerprint: str,

) -> dict[str, Any] | None:

    if not path.is_file():

        return None

    cached = json.loads(path.read_text(encoding="utf-8"))

    if (

        not isinstance(cached, dict)

        or cached.get("id") != expected_id

        or cached.get("input_fingerprint") != fingerprint

    ):

        return None

    return cached





def _formal_spec_problem(prompt_entry: dict[str, Any]) -> BFCLFormalSpecProblem:

    user_turns = [

        message.get("content", "")

        for turn in prompt_entry.get("question", [])

        if isinstance(turn, list)

        for message in turn

        if isinstance(message, dict) and message.get("role") == "user"

    ]

    tool_schemas = [

        {

            "name": function.get("name"),

            "description": function.get("description", ""),

            "parameters": function.get("parameters", {}),

        }

        for function in prompt_entry.get("function", [])

        if isinstance(function, dict)

    ]

    text = (

        "User conversation turns:\n"

        + "\n".join(f"{index + 1}. {message}" for index, message in enumerate(user_turns))

        + "\n\nAvailable tool schemas:\n"

        + json.dumps(tool_schemas, ensure_ascii=False, indent=2)

    )

    return BFCLFormalSpecProblem(task_id=prompt_entry["id"], text=text)





def _read_cached_result(path: Path, expected_id: str, fingerprint: str) -> dict[str, Any] | None:

    if not path.is_file():

        return None

    cached = json.loads(path.read_text(encoding="utf-8"))

    if (

        not isinstance(cached, dict)

        or cached.get("id") != expected_id

        or cached.get("input_fingerprint") != fingerprint

        or not isinstance(cached.get("result"), list)

    ):

        return None

    return cached





def _official_multi_turn_entry_valid(

    handler: OpenAICompletionsHandler,

    model_result: dict[str, Any],

    prompt_entry: dict[str, Any],

    possible_answer: dict[str, Any],

    model_name: str,

    category: str,

) -> tuple[bool, dict[str, Any] | None]:

    """Apply BFCL's official multi-turn decode and trajectory checker to one entry."""

    raw_turns = model_result.get("result")

    gold_turns = possible_answer["ground_truth"]

    if not isinstance(raw_turns, list) or len(raw_turns) != len(gold_turns):

        return False, {

            "id": model_result.get("id"),

            "error": "BFCL model response turns do not match the expected trajectory length.",

            "model_turn_count": len(raw_turns) if isinstance(raw_turns, list) else None,

            "expected_turn_count": len(gold_turns),

        }



    decoded_turns: list[list[list[str]]] = []

    for raw_turn in raw_turns:

        decoded_steps: list[list[str]] = []

        for raw_step in raw_turn:

            try:

                decoded = handler.decode_execute(raw_step, has_tool_call_tag=False)

            except Exception:

                continue

            if decoded and not (len(decoded) == 1 and not decoded[0]):

                decoded_steps.append(decoded)

        decoded_turns.append(decoded_steps)



    result = multi_turn_checker(

        decoded_turns,

        gold_turns,

        prompt_entry,

        category,

        model_name,

    )

    if result.get("valid"):

        return True, None

    return False, json_safe_bfcl_value({

        "id": model_result.get("id"),

        "error": result,

    })





def run(

    *,

    categories: list[str],

    limit: int | None,

    model: str,

    output_dir: Path,

    resume: bool,

    formal_spec_model: str,

    property_test_model: str,

    test_python: str,

    test_timeout_seconds: int,

    enable_repair: bool = False,

    repair_model: str | None = None,

) -> None:

    if not os.environ.get("OPENAI_API_KEY"):

        raise RuntimeError("OPENAI_API_KEY was not forwarded to the BFCL environment.")

    if not categories or any(category not in SUPPORTED_CATEGORIES for category in categories):

        raise ValueError(f"BFCL categories must be selected from {SUPPORTED_CATEGORIES}.")

    if limit is not None and limit < 1:

        raise ValueError("--limit must be greater than zero.")

    if test_timeout_seconds < 1:

        raise ValueError("--test-timeout-seconds must be greater than zero.")

    try:

        pytest_check = subprocess.run(

            [test_python, "-m", "pytest", "--version"],

            capture_output=True,

            text=True,

            timeout=15,

            check=False,

        )

    except (OSError, subprocess.TimeoutExpired) as exc:

        raise RuntimeError(

            f"Unable to verify pytest with test interpreter {test_python}: {exc}"

        ) from exc

    if pytest_check.returncode:

        raise RuntimeError(

            f"pytest is unavailable in test interpreter {test_python}: "

            f"{pytest_check.stderr.strip() or pytest_check.stdout.strip()}"

        )



    prompts_by_category: dict[str, list[dict[str, Any]]] = {}

    for category in categories:

        prompts_by_category[category] = load_dataset_entry(

            category,

            include_prereq=False,

            include_language_specific_hint=False,

        )

    progress = TerminalProgress(

        total=sum(

            len(prompts[:limit]) if limit is not None else len(prompts)

            for prompts in prompts_by_category.values()

        ),

        label=categories[0],

    )



    handler: OpenAICompletionsHandler

    config = AppConfig()

    llm_client = _ProgressLLMClient(

        build_llm_client(config),

        on_request=lambda: progress.record_request(),

    )

    handler = _ProgressOpenAIHandler(

        model_name=model,

        temperature=0,

        registry_name=model,

        is_fc_model=True,

        request_timeout=config.request_timeout_seconds,

        gemini_compatible=(

            "generativelanguage.googleapis.com" in config.kilo_base_url.lower()

        ),

        on_request=lambda: progress.record_request(),

    )

    output_dir.mkdir(parents=True, exist_ok=True)

    status_path = output_dir / "bfcl_run_status.json"

    run_state: dict[str, Any] = {

        "status": "running",

        "model": model,

        "formal_spec_model": formal_spec_model,

        "property_test_model": property_test_model,

        "categories": categories,

        "limit_per_category": limit,

        "total_tasks": progress.total,

    }



    def save_run_state(**updates: Any) -> None:

        run_state.update(updates)

        _write_json(status_path, run_state)



    save_run_state()



    for category_index, category in enumerate(categories):

        # The generation phase loads prompt entries only. Gold trajectories are

        # intentionally not loaded until every selected prompt has a saved result.

        if category_index:

            progress.set_label(category)

        all_prompts = prompts_by_category[category]

        prompts = all_prompts[:limit] if limit is not None else all_prompts

        category_dir = output_dir / category

        results_dir = category_dir / "responses"

        result_entries: list[dict[str, Any]] = []

        response_files: dict[str, str] = {}

        response_reused: dict[str, bool] = {}

        generation_durations: dict[str, float] = {}



        for prompt_entry in prompts:

            test_id = prompt_entry["id"]

            save_run_state(category=category, task_id=test_id, stage="response_generation")

            progress.begin_task(test_id)

            generation_started = time.monotonic()

            input_fingerprint = _fingerprint(

                {"category": category, "model": model, "prompt": prompt_entry}

            )

            task_path = results_dir / f"{hashlib.sha256(test_id.encode('utf-8')).hexdigest()}.json"

            try:

                result_entry = (

                    _read_cached_result(task_path, test_id, input_fingerprint)

                    if resume

                    else None

                )

            except json.JSONDecodeError as exc:

                print(

                    f"Ignoring unreadable response checkpoint {task_path}: {exc}",

                    flush=True,

                )

                result_entry = None

            if result_entry is None:

                with contextlib.redirect_stdout(_QuietOutput()):

                    model_result, metadata = handler.inference(

                        deepcopy(prompt_entry),

                        include_input_log=False,

                        exclude_state_log=True,

                    )

                result_entry = {

                    "id": test_id,

                    "result": model_result,

                    "inference_log": metadata.get("inference_log", ""),

                    "input_fingerprint": input_fingerprint,

                }

                _write_json(task_path, result_entry)

                status = "saved"

            else:

                status = "reused"

            generation_durations[test_id] = (

                max(0.0, time.monotonic() - generation_started)

                if status == "saved"

                else 0.0

            )

            response_reused[test_id] = status == "reused"

            result_entries.append(result_entry)

            response_files[test_id] = task_path.name

        # The evaluator-only gold loader is reached after the last solver call.

        ordered_prompts = prompts

        possible_answers = load_ground_truth_entry(category)

        if len(possible_answers) != len(all_prompts):

            raise ValueError(

                f"BFCL prompt/gold counts differ for {category}: "

                f"{len(all_prompts)} prompts and {len(possible_answers)} gold entries."

            )

        ordered_answers = possible_answers[:len(result_entries)]

        official_model_results = [

            {

                key: value

                for key, value in result_entry.items()

                if key != "input_fingerprint"

            }

            for result_entry in result_entries

        ]

        failures = []

        formal_spec_failures = []

        property_test_failures = []

        correct_count = 0

        formal_spec_count = 0

        property_test_count = 0

        pipeline_passed_count = 0

        task_results = []

        for model_result, prompt_entry, possible_answer in zip(

            official_model_results,

            ordered_prompts,

            ordered_answers,

        ):

            test_id = prompt_entry["id"]

            progress.begin_task(

                test_id,

                prior_elapsed_seconds=generation_durations.get(test_id, 0.0),

            )

            task_started = time.monotonic()

            save_run_state(category=category, task_id=test_id, stage="formal_specification")

            formal_problem = _formal_spec_problem(prompt_entry)

            task_dir = (

                category_dir

                / "analysis"

                / hashlib.sha256(test_id.encode("utf-8")).hexdigest()

            )

            formal_spec_path = task_dir / "formal_spec.json"

            formal_spec_meta_path = task_dir / "formal_spec_metadata.json"

            spec_fingerprint = _fingerprint(

                {

                    "task": formal_problem.text,

                    "formal_spec_model": formal_spec_model,

                    "formal_spec_version": 2,

                }

            )

            cached_spec = None

            if resume:

                try:

                    cached_spec = _read_cached_artifact(

                        formal_spec_meta_path,

                        test_id,

                        spec_fingerprint,

                    )

                except json.JSONDecodeError as exc:

                    print(

                        f"Ignoring unreadable formal-spec checkpoint "

                        f"{formal_spec_meta_path}: {exc}",

                        flush=True,

                    )

            if cached_spec is not None and cached_spec.get("validation_status") not in {

                "validated",

                "validated_after_repair",

            }:

                cached_spec = None

            if cached_spec is not None and not formal_spec_path.is_file():

                cached_spec = None

            if cached_spec is not None:

                try:

                    formal_spec = json.loads(

                        formal_spec_path.read_text(encoding="utf-8")

                    )

                except json.JSONDecodeError as exc:

                    print(

                        f"Ignoring unreadable formal spec {formal_spec_path}: {exc}",

                        flush=True,

                    )

                    cached_spec = None

                else:

                    if not isinstance(formal_spec, dict):

                        print(

                            f"Ignoring non-object formal spec {formal_spec_path}",

                            flush=True,

                        )

                        cached_spec = None

            if cached_spec is not None:

                formal_spec_status = str(cached_spec.get("validation_status", "failed"))

            else:

                formal_result = FormalSpecAdapter(

                    client=llm_client,

                    config=config,

                ).generate(formal_problem, model=formal_spec_model)

                formal_spec = formal_result.formal_spec

                formal_spec_status = formal_result.validation_status

                _write_json(formal_spec_path, formal_spec)

                _write_json(

                    formal_spec_meta_path,

                    {

                        "id": test_id,

                        "input_fingerprint": spec_fingerprint,

                        "validation_status": formal_spec_status,

                        "validation_errors": (

                            formal_result.result.artifacts.validation_errors

                        ),

                        "refinement_attempts": (

                            formal_result.result.artifacts.refinement_attempts

                        ),

                    },

                )

            formal_spec_valid = formal_spec_status in {

                "validated",

                "validated_after_repair",

            }

            if formal_spec_valid:

                formal_spec_count += 1

            else:

                formal_spec_failures.append(

                    {

                        "id": test_id,

                        "validation_status": formal_spec_status,

                    }

                )



            property_tests_path = task_dir / "property_tests.py"

            property_meta_path = task_dir / "property_tests_metadata.json"

            save_run_state(category=category, task_id=test_id, stage="property_test_generation")

            property_fingerprint = _fingerprint(

                {

                    "spec_fingerprint": spec_fingerprint,

                    "property_test_model": property_test_model,

                    "property_test_prompt_version": 4,

                }

            )

            cached_property = None

            if resume:

                try:

                    cached_property = _read_cached_artifact(

                        property_meta_path,

                        test_id,

                        property_fingerprint,

                    )

                except json.JSONDecodeError as exc:

                    print(

                        f"Ignoring unreadable pytest checkpoint "

                        f"{property_meta_path}: {exc}",

                        flush=True,

                    )

            if (

                cached_property is not None

                and property_tests_path.is_file()

                and isinstance(cached_property.get("code"), str)

                and property_tests_path.read_text(encoding="utf-8")

                == cached_property["code"]

            ):

                property_test_code = property_tests_path.read_text(encoding="utf-8")

            else:

                generated_tests = BFCLPropertyTestAgent(

                    client=llm_client,

                    model=property_test_model,

                ).generate(

                    task_text=formal_problem.text,

                    formal_spec=formal_spec,

                )

                property_test_code = generated_tests.code

                _write_text(property_tests_path, property_test_code)

                _write_json(

                    property_meta_path,

                    {

                        "id": test_id,

                        "input_fingerprint": property_fingerprint,

                        "code": property_test_code,

                        "model": generated_tests.model,

                    },

                )



            response_fingerprint = _fingerprint(

                {"result": model_result.get("result")}

            )

            property_result_fingerprint = _fingerprint(

                {

                    "response_fingerprint": response_fingerprint,

                    "property_fingerprint": property_fingerprint,

                    "source": property_test_code,

                }

            )

            property_result_path = task_dir / "property_test_results.json"

            cached_property_result = None

            if resume:

                try:

                    cached_property_result = _read_cached_artifact(

                        property_result_path,

                        test_id,

                        property_result_fingerprint,

                    )

                except json.JSONDecodeError as exc:

                    print(

                        f"Ignoring unreadable pytest result checkpoint "

                        f"{property_result_path}: {exc}",

                        flush=True,

                    )

            if (

                cached_property_result is not None

                and isinstance(cached_property_result.get("report"), dict)

            ):

                property_report = cached_property_result["report"]

            else:

                cached_property_result = None

            if cached_property_result is None:

                save_run_state(category=category, task_id=test_id, stage="property_test_execution")

                property_report = run_property_test_suite(

                    property_test_code,

                    build_property_context(prompt_entry, model_result, formal_spec),

                    python_executable=test_python,

                    timeout_seconds=test_timeout_seconds,

                )

                _write_json(

                    property_result_path,

                    {

                        "id": test_id,

                        "input_fingerprint": property_result_fingerprint,

                        "report": property_report,

                    },

                )

            property_tests_passed = bool(property_report.get("passed"))

            if property_tests_passed:

                property_test_count += 1

            else:

                property_test_failures.append(

                    {

                        "id": test_id,

                        "report": property_report,

                    }

                )



            repaired_applied = False
            evaluation_model_result = model_result

            if enable_repair and not property_tests_passed:
                repair_path = task_dir / "repaired_response.json"
                cat_path = task_dir / "category_classification.json"
                cached_repair = None
                repair_fingerprint = _fingerprint({
                    "property_result_fingerprint": property_result_fingerprint,
                    "repair_model": repair_model or property_test_model,
                    "repair_version": "v4_category_sorted_specific_feedback",
                })
                if resume:
                    try:
                        cached_repair = _read_cached_artifact(repair_path, test_id, repair_fingerprint)
                    except Exception:
                        cached_repair = None

                if cached_repair is not None and isinstance(cached_repair.get("repaired_result"), list):
                    repaired_trajectory = cached_repair["repaired_result"]
                    repaired_applied = True
                else:
                    prop_ctx = build_property_context(prompt_entry, model_result, formal_spec)

                    # 1. BFCL-Only Category Sorting Prompt (Executed before the 2nd prompt)
                    save_run_state(category=category, task_id=test_id, stage="category_classification")
                    category_agent = BFCLCategoryAgent(
                        client=llm_client,
                        model=repair_model or property_test_model,
                    )
                    cat_classification = category_agent.classify(
                        task_description=prop_ctx.get("TASK_DESCRIPTION", ""),
                        tool_schemas=prop_ctx.get("TOOL_SCHEMAS", []),
                        current_trajectory=model_result.get("result", []),
                        property_report=property_result_path,
                    )
                    _write_json(
                        cat_path,
                        {
                            "id": test_id,
                            "classified_category": cat_classification.category,
                            "confidence": cat_classification.confidence,
                            "reasoning": cat_classification.reasoning,
                            "category_guidelines": cat_classification.category_guidelines,
                        },
                    )

                    # 2. 2nd Prompt: Specific Feedback Repair Prompt with Category Context
                    save_run_state(category=category, task_id=test_id, stage="trajectory_repair")
                    repair_agent = BFCLRepairAgent(
                        client=llm_client,
                        model=repair_model or property_test_model,
                    )
                    repair_res = repair_agent.repair(
                        task_description=prop_ctx.get("TASK_DESCRIPTION", ""),
                        tool_schemas=prop_ctx.get("TOOL_SCHEMAS", []),
                        formal_spec=formal_spec,
                        current_trajectory=model_result.get("result", []),
                        property_report=property_result_path,
                        category_classification=cat_classification,
                    )
                    if repair_res.success:
                        repaired_trajectory = repair_res.repaired_result
                        repaired_applied = True
                        _write_json(
                            repair_path,
                            {
                                "id": test_id,
                                "input_fingerprint": repair_fingerprint,
                                "repaired_result": repaired_trajectory,
                                "category_classification": {
                                    "category": cat_classification.category,
                                    "confidence": cat_classification.confidence,
                                    "reasoning": cat_classification.reasoning,
                                },
                                "feedback_applied": repair_res.feedback_applied,
                                "patches_applied": getattr(repair_res, "patches", []),
                                "analysis": getattr(repair_res, "analysis", []),
                            },
                        )
                    else:
                        repaired_trajectory = model_result.get("result", [])

                if repaired_applied:
                    evaluation_model_result = {
                        "id": test_id,
                        "result": repaired_trajectory,
                    }

            save_run_state(category=category, task_id=test_id, stage="official_bfcl_evaluation")

            valid, failure = _official_multi_turn_entry_valid(

                handler,

                evaluation_model_result,

                prompt_entry,

                possible_answer,

                EVALUATOR_MODEL_IDENTIFIER,

                category,

            )

            if valid:

                correct_count += 1

            elif failure is not None:

                failures.append(failure)

            pipeline_passed = valid and formal_spec_valid and property_tests_passed

            if pipeline_passed:

                pipeline_passed_count += 1

            task_results.append(

                {

                    "id": test_id,

                    "bfcl_passed": valid,

                    "formal_spec_status": formal_spec_status,

                    "formal_spec_passed": formal_spec_valid,

                    "property_tests_passed": property_tests_passed,

                    "repaired": repaired_applied,

                    "property_test_results": str(property_result_path.relative_to(output_dir)),

                    "pipeline_passed": pipeline_passed,

                }

            )

            task_duration = generation_durations.get(test_id, 0.0) + max(

                0.0, time.monotonic() - task_started

            )

            progress.finish_task(

                reused=(

                    response_reused.get(test_id, False)

                    and cached_spec is not None

                    and cached_property is not None

                    and cached_property_result is not None

                ),

                duration_seconds=task_duration,

            )

            save_run_state(

                category=category,

                task_id=test_id,

                stage="task_complete",

                tasks_completed=progress.completed,

            )

        total = len(official_model_results)

        accuracy = correct_count / total if total else 0.0

        _write_json(

            category_dir / "run_summary.json",

            {

                "dataset": "BFCL",

                "category": category,

                "model": model,

                "formal_spec_model": formal_spec_model,

                "property_test_model": property_test_model,

                "total": total,

                "passed": correct_count,

                "accuracy": accuracy,

                "formal_specs_passed": formal_spec_count,

                "formal_spec_failures": formal_spec_failures,

                "property_tests_passed": property_test_count,

                "property_test_failures": property_test_failures,

                "pipeline_passed": pipeline_passed_count,

                "official_evaluator": (

                    "bfcl_eval.eval_checker.multi_turn_eval.multi_turn_checker"

                ),

                "evaluator_model_identifier": EVALUATOR_MODEL_IDENTIFIER,

                "gold_loaded_after_generation": True,

                "failures": failures,

                "results": [

                    {

                        **task_result,

                        "response_file": response_files[task_result["id"]],

                    }

                    for task_result in task_results

                ],

            },

        )

        progress.finish_category(

            result=(

                f"BFCL {correct_count}/{total}; specs {formal_spec_count}/{total}; "

                f"pytest {property_test_count}/{total}; pipeline "

                f"{pipeline_passed_count}/{total}"

            )

        )

        save_run_state(

            category=category,

            task_id=None,

            stage="category_complete",

            tasks_completed=progress.completed,

        )

    save_run_state(

        status="completed",

        category=None,

        task_id=None,

        stage="complete",

        tasks_completed=progress.completed,

    )





def main() -> None:

    parser = argparse.ArgumentParser(description=__doc__)

    parser.add_argument("--categories", nargs="+", choices=SUPPORTED_CATEGORIES, required=True)

    parser.add_argument("--model", required=True)

    parser.add_argument("--output-dir", type=Path, required=True)

    parser.add_argument("--limit", type=int, default=None)

    parser.add_argument("--resume", action="store_true")

    parser.add_argument("--formal-spec-model")

    parser.add_argument("--property-test-model")

    parser.add_argument("--test-python", default=sys.executable)

    parser.add_argument("--test-timeout-seconds", type=int, default=30)

    parser.add_argument("--enable-repair", action="store_true", help="Enable single-shot repair from property test feedback")

    parser.add_argument("--repair-model", default=None, help="LLM model used for trajectory repair")

    args = parser.parse_args()

    try:

        run(

            categories=args.categories,

            limit=args.limit,

            model=args.model,

            output_dir=args.output_dir,

            resume=args.resume,

            formal_spec_model=args.formal_spec_model or args.model,

            property_test_model=args.property_test_model or args.model,

            test_python=args.test_python,

            test_timeout_seconds=args.test_timeout_seconds,

            enable_repair=args.enable_repair,

            repair_model=args.repair_model,

        )

    except (LLMClientError, APIError) as exc:

        status_path = args.output_dir / "bfcl_run_status.json"

        if status_path.is_file():

            try:

                run_state = json.loads(status_path.read_text(encoding="utf-8"))

            except (OSError, json.JSONDecodeError):

                run_state = {}

        else:

            run_state = {}

        run_state.update(

            {

                "status": "paused",

                "error_type": type(exc).__name__,

                "error": str(exc)[:2000],

            }

        )

        _write_json(status_path, run_state)

        location = ""

        if run_state.get("category") and run_state.get("task_id"):

            location = (

                f" at {run_state['category']} task {run_state['task_id']} "

                f"during {run_state.get('stage', 'unknown stage')}"

            )

        print(

            f"\n[PAUSED]{location}: provider/API request failed. "

            f"{type(exc).__name__}: {str(exc)[:300]}. Saved progress is in "

            f"{status_path}. Resolve the rate limit, then rerun with --resume.",

            flush=True,

        )

        raise SystemExit(75) from None





if __name__ == "__main__":

    main()

