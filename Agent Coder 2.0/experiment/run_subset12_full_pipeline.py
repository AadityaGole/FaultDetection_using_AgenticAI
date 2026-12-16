"""Full end-to-end pipeline rerun from scratch on SUBSET_12.

For each of the 12 BFCL tasks (3 per category), runs completely from scratch
without reusing cached trajectories, formal specs, or property tests:
  1. Code generation (BFCL multi-turn OpenAICompletionsHandler.inference)
  2. Formal specification generation (FormalSpecAdapter 3-stage STS)
  3. Property test generation (BFCLPropertyTestAgent)
  4. Before-refinement property test execution + official BFCL checker
  5. Refinement (when property tests fail):
     - Category classification (BFCLCategoryAgent, prompts/bfcl_category_prompt.txt)
     - Surgical repair with diagnostic error codes (BFCLRepairAgent, prompts/bfcl_repair_prompt.txt)
  6. After-refinement property test execution + official BFCL checker
"""

from __future__ import annotations

import contextlib
import json
import sys
import threading
import time
from copy import deepcopy
from pathlib import Path
from typing import Any

WORKSPACE_ROOT = Path(__file__).resolve().parent.parent
if str(WORKSPACE_ROOT) not in sys.path:
    sys.path.insert(0, str(WORKSPACE_ROOT))

import bfcl_eval.eval_checker.multi_turn_eval.multi_turn_utils as mtu
from agents.bfcl_category_agent import BFCLCategoryAgent
from agents.bfcl_property_test_agent import BFCLPropertyTestAgent
from agents.bfcl_repair_agent import BFCLRepairAgent
from bfcl_eval.utils import load_dataset_entry, load_ground_truth_entry
from bfcl_pipeline_runner import (
    EVALUATOR_MODEL_IDENTIFIER,
    _ProgressOpenAIHandler,
    _QuietOutput,
    _formal_spec_problem,
    _official_multi_turn_entry_valid,
    _write_json,
    _write_text,
)
from config import AppConfig
from formal_spec.adapter import FormalSpecAdapter
from llm.client import build_llm_client
from utils.bfcl_property_tests import build_property_context, run_property_test_suite

SUBSET_12: list[tuple[str, str]] = [
    ("multi_turn_base", "multi_turn_base_3"),
    ("multi_turn_base", "multi_turn_base_1"),
    ("multi_turn_base", "multi_turn_base_10"),
    ("multi_turn_miss_func", "multi_turn_miss_func_3"),
    ("multi_turn_miss_func", "multi_turn_miss_func_0"),
    ("multi_turn_miss_func", "multi_turn_miss_func_1"),
    ("multi_turn_miss_param", "multi_turn_miss_param_1"),
    ("multi_turn_miss_param", "multi_turn_miss_param_11"),
    ("multi_turn_miss_param", "multi_turn_miss_param_3"),
    ("multi_turn_long_context", "multi_turn_long_context_3"),
    ("multi_turn_long_context", "multi_turn_long_context_17"),
    ("multi_turn_long_context", "multi_turn_long_context_4"),
]

_PACING_LOCK = threading.Lock()
_LAST_REQUEST_TIME = 0.0


def _pace_request(min_interval_seconds: float = 4.2) -> None:
    global _LAST_REQUEST_TIME
    with _PACING_LOCK:
        now = time.monotonic()
        elapsed = now - _LAST_REQUEST_TIME
        if elapsed < min_interval_seconds:
            time.sleep(min_interval_seconds - elapsed)
        _LAST_REQUEST_TIME = time.monotonic()


class _PacedOpenAIHandler(_ProgressOpenAIHandler):
    def _query_FC(self, inference_data: dict[str, Any]):
        _pace_request(4.2)
        return super()._query_FC(inference_data)


class _PacedLLMClient:
    def __init__(self, inner_client: Any) -> None:
        self._client = inner_client

    def chat(self, **kwargs: Any) -> str:
        _pace_request(4.2)
        return self._client.chat(**kwargs)


def _evaluate_bfcl(
    handler: Any,
    task_id: str,
    trajectory: list[Any],
    prompt_entry: dict[str, Any],
    gold_entry: dict[str, Any],
    category: str,
) -> tuple[bool, dict[str, Any] | None]:
    for k in list(mtu.__dict__.keys()):
        if k.endswith("_instance"):
            del mtu.__dict__[k]
    valid, failure = _official_multi_turn_entry_valid(
        handler,
        {"id": task_id, "result": trajectory},
        prompt_entry,
        gold_entry,
        EVALUATOR_MODEL_IDENTIFIER,
        category,
    )
    for k in list(mtu.__dict__.keys()):
        if k.endswith("_instance"):
            del mtu.__dict__[k]
    return valid, failure


def _extract_error_label(failure: dict[str, Any] | None) -> str:
    if not failure:
        return "NONE"
    err = failure.get("error")
    if isinstance(err, dict):
        return str(err.get("error_type") or err.get("error_message") or "ERR")
    return str(err or "ERR")


def main() -> None:
    config = AppConfig()
    gen_model = "gemini-3.5-flash-lite"
    repair_model = "gemini-3.1-flash-lite"

    llm_client = _PacedLLMClient(build_llm_client(config))
    handler = _PacedOpenAIHandler(
        model_name=gen_model,
        temperature=0,
        registry_name=gen_model,
        is_fc_model=True,
        request_timeout=config.request_timeout_seconds,
        gemini_compatible=("generativelanguage.googleapis.com" in config.kilo_base_url.lower()),
        on_request=lambda: None,
    )

    pytest_python = str((WORKSPACE_ROOT.parent / ".venv" / "Scripts" / "python.exe").resolve())
    run_root = WORKSPACE_ROOT / "runs" / "bfcl_subset12_rerun"
    run_root.mkdir(parents=True, exist_ok=True)

    # Load prompts and gold entries by category
    prompts_by_cat: dict[str, dict[str, dict[str, Any]]] = {}
    golds_by_cat: dict[str, dict[str, dict[str, Any]]] = {}
    for cat, _ in SUBSET_12:
        if cat not in prompts_by_cat:
            prompts = load_dataset_entry(cat, include_prereq=False, include_language_specific_hint=False)
            golds = load_ground_truth_entry(cat)
            prompts_by_cat[cat] = {p["id"]: p for p in prompts}
            golds_by_cat[cat] = {g["id"]: g for g in golds}

    results: list[dict[str, Any]] = []
    print(f"Starting full fresh pipeline rerun on {len(SUBSET_12)} tasks...", flush=True)
    print(f"  CodeGen / Spec / PropTest model: {gen_model}", flush=True)
    print(f"  Category / Repair model        : {repair_model}", flush=True)

    for idx, (cat, tid) in enumerate(SUBSET_12, 1):
        print(f"\n[{idx:02d}/{len(SUBSET_12)}] === {tid} ({cat}) ===", flush=True)
        task_dir = run_root / cat / tid
        task_dir.mkdir(parents=True, exist_ok=True)

        prompt_entry = prompts_by_cat[cat][tid]
        gold_entry = golds_by_cat[cat][tid]

        # 1. Fresh Code Generation (unless already completed inside this rerun dir)
        orig_resp_path = task_dir / "original_response.json"
        if orig_resp_path.is_file():
            orig_entry = json.loads(orig_resp_path.read_text(encoding="utf-8"))
            orig_traj = orig_entry["result"]
            print("  [1/6] CodeGen loaded from rerun dir.", flush=True)
        else:
            print("  [1/6] Running fresh BFCL code generation...", flush=True)
            with contextlib.redirect_stdout(_QuietOutput()):
                model_result, metadata = handler.inference(
                    deepcopy(prompt_entry),
                    include_input_log=False,
                    exclude_state_log=True,
                )
            orig_traj = model_result
            _write_json(
                orig_resp_path,
                {
                    "id": tid,
                    "model": gen_model,
                    "result": orig_traj,
                    "inference_log": metadata.get("inference_log", ""),
                },
            )

        # 2. Fresh Formal Specification
        formal_spec_path = task_dir / "formal_spec.json"
        formal_problem = _formal_spec_problem(prompt_entry)
        if formal_spec_path.is_file():
            formal_spec = json.loads(formal_spec_path.read_text(encoding="utf-8"))
            formal_spec_status = "cached_in_rerun"
            print("  [2/6] FormalSpec loaded from rerun dir.", flush=True)
        else:
            print("  [2/6] Generating fresh Formal Specification...", flush=True)
            formal_res = FormalSpecAdapter(client=llm_client, config=config).generate(
                formal_problem, model=gen_model
            )
            formal_spec = formal_res.formal_spec
            formal_spec_status = formal_res.validation_status
            _write_json(formal_spec_path, formal_spec)

        # 3. Fresh Property Test Generation
        prop_code_path = task_dir / "property_tests.py"
        if prop_code_path.is_file():
            prop_code = prop_code_path.read_text(encoding="utf-8")
            print("  [3/6] PropertyTests loaded from rerun dir.", flush=True)
        else:
            print("  [3/6] Generating fresh Property Tests...", flush=True)
            generated_tests = BFCLPropertyTestAgent(client=llm_client, model=gen_model).generate(
                task_text=formal_problem.text,
                formal_spec=formal_spec,
            )
            prop_code = generated_tests.code
            _write_text(prop_code_path, prop_code)

        # 4. Evaluate BEFORE Refinement (Property Tests + Official BFCL Checker)
        prop_before_path = task_dir / "property_test_results_before.json"
        prop_ctx_before = build_property_context(prompt_entry, {"result": orig_traj}, formal_spec)
        prop_report_before = run_property_test_suite(
            prop_code,
            prop_ctx_before,
            python_executable=pytest_python,
            timeout_seconds=30,
        )
        _write_json(prop_before_path, {"id": tid, "report": prop_report_before})

        prop_passed_before = int(prop_report_before.get("tests_passed", 0))
        prop_failed_before = int(prop_report_before.get("tests_failed", 0))
        prop_total_before = prop_passed_before + prop_failed_before
        prop_all_passed_before = bool(prop_report_before.get("passed"))

        bfcl_passed_before, bfcl_failure_before = _evaluate_bfcl(
            handler, tid, orig_traj, prompt_entry, gold_entry, cat
        )
        _write_json(
            task_dir / "bfcl_before.json",
            {"id": tid, "passed": bfcl_passed_before, "failure": bfcl_failure_before},
        )
        print(
            f"  [4/6] BEFORE: PropTests={prop_passed_before}/{prop_total_before} "
            f"(all_pass={prop_all_passed_before}) | BFCL={'PASS' if bfcl_passed_before else 'FAIL'} "
            f"({_extract_error_label(bfcl_failure_before)})",
            flush=True,
        )

        # 5. Refinement (Category Classification + BFCL Repair Prompt with Error Codes)
        repaired_traj = orig_traj
        repaired_applied = False
        patches_applied: list[dict[str, Any]] = []
        pred_category = "no_op"

        if not prop_all_passed_before:
            print("  [5/6] Running Category Classification + Repair (Refinement)...", flush=True)
            cat_agent = BFCLCategoryAgent(client=llm_client, model=repair_model)
            cat_cls = cat_agent.classify(
                task_description=prop_ctx_before.get("TASK_DESCRIPTION", ""),
                tool_schemas=prop_ctx_before.get("TOOL_SCHEMAS", []),
                current_trajectory=orig_traj,
                property_report=prop_before_path,
            )
            pred_category = cat_cls.category
            _write_json(
                task_dir / "category_classification.json",
                {
                    "id": tid,
                    "classified_category": cat_cls.category,
                    "confidence": cat_cls.confidence,
                    "reasoning": cat_cls.reasoning,
                    "category_guidelines": cat_cls.category_guidelines,
                },
            )

            rep_agent = BFCLRepairAgent(client=llm_client, model=repair_model)
            rep_res = rep_agent.repair(
                task_description=prop_ctx_before.get("TASK_DESCRIPTION", ""),
                tool_schemas=prop_ctx_before.get("TOOL_SCHEMAS", []),
                formal_spec=formal_spec,
                current_trajectory=orig_traj,
                property_report=prop_before_path,
                category_classification=cat_cls,
            )
            if rep_res.success:
                repaired_traj = rep_res.repaired_result
                patches_applied = rep_res.patches
                repaired_applied = len(patches_applied) > 0
            _write_json(
                task_dir / "repaired_response.json",
                {
                    "id": tid,
                    "success": rep_res.success,
                    "repaired_result": repaired_traj,
                    "feedback_applied": rep_res.feedback_applied,
                    "patches_applied": patches_applied,
                    "analysis": rep_res.analysis,
                },
            )
        else:
            print("  [5/6] All property tests passed -> Refinement skipped (no-op).", flush=True)

        # 6. Evaluate AFTER Refinement (Property Tests + Official BFCL Checker)
        if repaired_applied:
            prop_ctx_after = build_property_context(prompt_entry, {"result": repaired_traj}, formal_spec)
            prop_report_after = run_property_test_suite(
                prop_code,
                prop_ctx_after,
                python_executable=pytest_python,
                timeout_seconds=30,
            )
        else:
            prop_report_after = prop_report_before

        _write_json(task_dir / "property_test_results_after.json", {"id": tid, "report": prop_report_after})
        prop_passed_after = int(prop_report_after.get("tests_passed", 0))
        prop_failed_after = int(prop_report_after.get("tests_failed", 0))
        prop_total_after = prop_passed_after + prop_failed_after

        if repaired_applied:
            bfcl_passed_after, bfcl_failure_after = _evaluate_bfcl(
                handler, tid, repaired_traj, prompt_entry, gold_entry, cat
            )
        else:
            bfcl_passed_after, bfcl_failure_after = bfcl_passed_before, bfcl_failure_before

        _write_json(
            task_dir / "bfcl_after.json",
            {"id": tid, "passed": bfcl_passed_after, "failure": bfcl_failure_after},
        )
        print(
            f"  [6/6] AFTER : PropTests={prop_passed_after}/{prop_total_after} | "
            f"BFCL={'PASS' if bfcl_passed_after else 'FAIL'} ({_extract_error_label(bfcl_failure_after)}) | "
            f"Patches={len(patches_applied)}",
            flush=True,
        )

        rec = {
            "problem_no": tid,
            "category": cat,
            "formal_spec_status": formal_spec_status,
            "prop_passed_before": prop_passed_before,
            "prop_total_before": prop_total_before,
            "bfcl_before": "PASS" if bfcl_passed_before else "FAIL",
            "bfcl_error_before": _extract_error_label(bfcl_failure_before),
            "pred_category": pred_category,
            "patches_count": len(patches_applied),
            "prop_passed_after": prop_passed_after,
            "prop_total_after": prop_total_after,
            "bfcl_after": "PASS" if bfcl_passed_after else "FAIL",
            "bfcl_error_after": _extract_error_label(bfcl_failure_after),
        }
        _write_json(task_dir / "task_comparison.json", rec)
        results.append(rec)

    results_dir = WORKSPACE_ROOT / "results"
    results_dir.mkdir(parents=True, exist_ok=True)
    summary_json_path = results_dir / "subset12_full_rerun_summary.json"
    _write_json(
        summary_json_path,
        {
            "gen_model": gen_model,
            "repair_model": repair_model,
            "total_tasks": len(results),
            "bfcl_passed_before": sum(1 for r in results if r["bfcl_before"] == "PASS"),
            "bfcl_passed_after": sum(1 for r in results if r["bfcl_after"] == "PASS"),
            "results": results,
        },
    )

    md_lines = [
        "# SUBSET_12 Full Pipeline Rerun Results",
        "",
        f"- **Code Generation / Formal Spec / Property Tests**: `{gen_model}`",
        f"- **Category Classification / Repair (`bfcl_repair_prompt.txt`)**: `{repair_model}`",
        f"- **BFCL Passed Before Refinement**: {sum(1 for r in results if r['bfcl_before'] == 'PASS')} / {len(results)}",
        f"- **BFCL Passed After Refinement**: {sum(1 for r in results if r['bfcl_after'] == 'PASS')} / {len(results)}",
        "",
        "| Problem no. | Number of property tests passed before refinement | Official BFCL checker result before refinement | Number of property tests passed after refinement | Official BFCL checker result after refinement |",
        "|:---|:---:|:---:|:---:|:---:|",
    ]
    for r in results:
        pb = f"{r['prop_passed_before']} / {r['prop_total_before']}"
        pa = f"{r['prop_passed_after']} / {r['prop_total_after']}"
        md_lines.append(
            f"| `{r['problem_no']}` | {pb} | {r['bfcl_before']} | {pa} | {r['bfcl_after']} |"
        )

    md_path = results_dir / "subset12_full_rerun_table.md"
    _write_text(md_path, "\n".join(md_lines) + "\n")
    print(f"\nALL DONE! Saved summary to {summary_json_path} and {md_path}", flush=True)


if __name__ == "__main__":
    main()
