from __future__ import annotations

import json
from io import StringIO
from pathlib import Path

import pytest

from config import AppConfig
from agents.bfcl_property_test_agent import BFCLPropertyTestAgent
from dataset.generation import for_generation
from api_bank_direct_runner import (
    RequestPacer,
    _build_test_generation_stub,
    _has_property_evaluator_assertions,
    _has_unit_evaluator_assertions,
    _make_test_problem,
    _property_tests_passed,
    _strip_api_bank_evaluator_imports,
    _unit_tests_passed,
)
from dataset.api_bank_loader import _cached_api_bank_file, APIBankTurn, load_api_bank
from dataset.bigcodebench_loader import BigCodeBenchProblem, load_bigcodebench
from dataset.ds1000_loader import DS1000Problem
from dataset.mbpp_loader import MBPPProblem, load_mbpp, sanitize_for_generation
from evaluation.api_bank_evaluator import evaluate_api_bank, parse_api_call
from evaluation.bigcodebench_evaluator import evaluate_bigcodebench, parse_unittest_output
from agents.test_executor import BenchmarkExecutor
from llm.client import LLMClientError, OpenAICompatibleLLMClient, build_llm_client
from utils.artifact_manager import ArtifactManager
from utils.bfcl_property_tests import (
    build_property_context,
    run_property_test_suite,
    validate_property_test_source,
)
from utils.bfcl_json import json_safe_bfcl_value
from utils.gemini_compat import gemini_compatible_tools
from utils.terminal_progress import TerminalProgress, format_duration


def test_terminal_progress_shows_request_count_elapsed_and_eta():
    now = [0.0]
    stream = StringIO()
    progress = TerminalProgress(
        total=2,
        label="multi_turn_base",
        stream=stream,
        clock=lambda: now[0],
        terminal_width=140,
    )

    progress.begin_task("task-1")
    progress.record_request()
    now[0] = 5.0
    progress.finish_task(reused=False)
    progress.finish_category(result="score 1/2")

    output = stream.getvalue()
    assert "\rmulti_turn_base [######------] 1/2 50%" in output
    assert "| calls 1" in output
    assert "| elapsed 00:05" in output
    assert "ETA 00:05" in output
    assert "score 1/2" in output
    assert all(len(line) <= 139 for line in output.splitlines())
    assert output.endswith("\n")


def test_terminal_progress_uses_global_total_and_waits_for_completed_task_sample():
    now = [0.0]
    stream = StringIO()
    progress = TerminalProgress(
        total=10,
        label="multi_turn_base",
        stream=stream,
        clock=lambda: now[0],
        terminal_width=140,
    )

    progress.begin_task("task-1")
    now[0] = 3.0
    progress.finish_task(reused=True)
    progress.set_label("multi_turn_miss_func")
    progress.begin_task("task-2")
    now[0] = 4.0
    progress.finish_category()

    output = stream.getvalue()
    assert "multi_turn_base [------------] 0/10 0%" in output
    assert "multi_turn_miss_func [#-----------] 1/10 10%" in output
    assert "ETA estimating" in output


def test_terminal_progress_shows_zero_eta_when_all_tasks_are_reused():
    stream = StringIO()
    progress = TerminalProgress(total=1, stream=stream, clock=lambda: 1.0)
    progress.begin_task("cached-task")
    progress.finish_task(reused=True)
    progress.finish_category()

    assert "1/1 100% | ETA 00:00" in stream.getvalue()


def test_terminal_progress_does_not_extrapolate_partial_task_time():
    now = [0.0]
    stream = StringIO()
    progress = TerminalProgress(
        total=10,
        stream=stream,
        clock=lambda: now[0],
        terminal_width=120,
    )
    progress.begin_task("task-1")
    now[0] = 5.0

    assert "ETA estimating" in stream.getvalue()


def test_terminal_progress_eta_includes_elapsed_generation_time():
    now = [0.0]
    stream = StringIO()
    progress = TerminalProgress(
        total=3,
        stream=stream,
        clock=lambda: now[0],
        terminal_width=120,
    )
    progress.begin_task("task-1")
    now[0] = 10.0
    progress.finish_task(reused=False, duration_seconds=10.0)
    progress.begin_task("task-2", prior_elapsed_seconds=4.0)
    now[0] = 13.0
    progress.record_request()

    assert "ETA 00:13" in stream.getvalue()


def test_gemini_compatible_tools_remove_bfcl_response_schema_without_mutation():
    tools = [
        {
            "type": "function",
            "function": {
                "name": "lookup",
                "parameters": {"type": "object", "properties": {}},
                "response": {"type": "object"},
            },
        }
    ]

    compatible = gemini_compatible_tools(tools)

    assert "response" not in compatible[0]["function"]
    assert compatible[0]["function"]["name"] == "lookup"
    assert "response" in tools[0]["function"]


def test_bfcl_evaluator_failure_with_mock_directories_is_json_serializable():
    module_name = (
        "bfcl_eval.eval_checker.multi_turn_eval.func_source_code."
        "gorilla_file_system"
    )
    directory_type = type(
        "Directory",
        (),
        {"__module__": module_name},
    )
    file_type = type("File", (), {"__module__": module_name})
    file_value = file_type()
    file_value.name = "report.txt"
    file_value.content = "mock content"
    directory = directory_type()
    directory.name = "workspace"
    directory.contents = {"report.txt": file_value}

    safe_value = json_safe_bfcl_value(
        {"details": {"root": directory}}
    )

    assert safe_value == {
        "details": {
            "root": {
                "type": "Directory",
                "name": "workspace",
                "contents": {
                    "report.txt": {
                        "type": "File",
                        "name": "report.txt",
                        "content": "mock content",
                    }
                },
            }
        }
    }
    json.dumps(safe_value)


def test_format_duration_supports_minutes_and_hours():
    assert format_duration(75) == "01:15"
    assert format_duration(3661) == "1:01:01"


def test_bfcl_property_context_uses_prompt_and_generated_calls_only():
    prompt_entry = {
        "question": [[{"role": "user", "content": "Call lookup with a key."}]],
        "function": [
            {
                "name": "lookup",
                "description": "Look up a key",
                "parameters": {"required": ["key"]},
            }
        ],
        "initial_config": {"secret": "hidden answer state"},
    }
    model_result = {
        "result": [
            [
                [{"lookup": '{"key": "abc"}'}],
                "Found the item.",
            ]
        ]
    }

    context = build_property_context(
        prompt_entry,
        model_result,
        {"operations": [{"Postcondition": "The lookup uses the requested key."}]},
    )

    assert context["CALLS"] == [
        {
            "turn_index": 0,
            "step_index": 0,
            "tool_name": "lookup",
            "arguments": {"key": "abc"},
        }
    ]
    assert context["TEXT_RESPONSES"] == ["Found the item."]
    assert "hidden answer state" not in repr(context)


def test_bfcl_property_tests_reject_hypothesis_and_invalid_modules():
    hypothesis_errors = validate_property_test_source(
        "from hypothesis import given\n\ndef test_property_one():\n    assert True\n"
        "\ndef test_property_two():\n    assert True\n"
    )
    assert "BFCL property tests must not import Hypothesis." in hypothesis_errors
    validation_errors = validate_property_test_source(
        "def test_one():\n    assert True\n"
    )
    assert "Generated BFCL property tests must define at least two test_* functions." in validation_errors
    assert validate_property_test_source("def test_broken(:\n    assert True\n")


def test_bfcl_property_agent_formats_prompt_with_literal_example_braces():
    class FakeClient:
        def chat(self, *, messages, model, temperature, max_tokens):
            assert "{tool_name: JSON_arguments}" in messages[-1].content
            return "def test_tool_call_shape():\n    assert True\n"

    generated = BFCLPropertyTestAgent(
        client=FakeClient(),
        model="test-model",
    ).generate(
        task_text="Call the tool with valid arguments.",
        formal_spec={"operations": []},
    )

    assert "test_tool_call_shape" in generated.code
    assert generated.model == "test-model"


def test_bfcl_property_tests_run_with_pytest_and_context():
    import sys

    source = """
from bfcl_property_context import CALLS, TOOL_SCHEMAS


def test_emitted_calls_use_available_tools():
    allowed = {tool["name"] for tool in TOOL_SCHEMAS}
    assert CALLS
    assert all(call["tool_name"] in allowed for call in CALLS)


def test_emitted_calls_have_required_arguments():
    schemas = {tool["name"]: tool for tool in TOOL_SCHEMAS}
    assert CALLS
    for call in CALLS:
        required = schemas[call["tool_name"]]["parameters"].get("required", [])
        assert set(required).issubset(call["arguments"])
"""
    context = {
        "TASK_DESCRIPTION": "Use lookup.",
        "FORMAL_SPEC": {"operations": []},
        "TOOL_SCHEMAS": [
            {"name": "lookup", "parameters": {"required": ["key"]}}
        ],
        "TRAJECTORY": [[[{"lookup": '{"key": "abc"}'}]]],
        "CALLS": [
            {
                "turn_index": 0,
                "step_index": 0,
                "tool_name": "lookup",
                "arguments": {"key": "abc"},
            }
        ],
        "TEXT_RESPONSES": [],
    }

    report = run_property_test_suite(
        source,
        context,
        python_executable=sys.executable,
        timeout_seconds=15,
    )

    assert report["passed"]
    assert report["tests_passed"] == 2
    assert report["tests_failed"] == 0


def test_loader_sanitizes_generation_payload(tmp_path: Path):
    payload = [
        {
            "task_id": 7,
            "text": "Return the sum of two numbers.",
            "entry_point": "add",
            "code": "def add(a, b): return a + b",
            "test_list": ["assert add(1, 2) == 3"],
            "challenge_test_list": ["assert add(2, 2) == 4"],
        }
    ]
    local = tmp_path / "mbpp.json"
    local.write_text(json.dumps(payload), encoding="utf-8")

    problems = load_mbpp(local_path=str(local))
    assert len(problems) == 1
    sanitized = sanitize_for_generation(problems[0])
    assert sanitized == {"task_id": 7, "text": "Return the sum of two numbers.", "entry_point": "add"}
    assert problems[0].evaluation_view()["code"] == "def add(a, b): return a + b"

def test_mbpp_does_not_infer_entry_point_from_reference_data(tmp_path: Path):
    payload = [
        {
            "task_id": 11,
            "text": "Write a python function to remove occurrences of a character.",
            # Note: No 'entry_point' field!
            "code": "def remove_Occ(s, ch): return s.replace(ch, '')",
            "test_list": ["assert remove_Occ('hellolloll', 'l') == 'helollol'"],
        }
    ]
    local = tmp_path / "mbpp_missing_entry_point.json"
    local.write_text(json.dumps(payload), encoding="utf-8")

    problems = load_mbpp(local_path=str(local))
    assert len(problems) == 1
    assert problems[0].entry_point is None
    assert "remove_Occ" not in repr(for_generation(problems[0]).generation_view())

def test_artifact_manager_creates_expected_structure(tmp_path: Path):
    manager = ArtifactManager(tmp_path, dataset_name="mbpp")
    paths = manager.iteration_paths(42, 0)
    assert paths.iteration_dir.exists()
    assert paths.formal_spec_dir.exists()
    assert paths.unit_tests_dir.exists()
    assert paths.property_tests_dir.exists()
    assert paths.final_dir.exists()

def test_default_config_is_kilo_only():
    config = AppConfig()
    assert config.provider == "kilo"
    assert config.kilo_base_url == "https://api.kilo.ai/api/gateway"
    assert "liquid/lfm-2.5-2.6b:free" in config.kilo_model

def test_build_llm_client_requires_kilo_api_key():
    config = AppConfig(provider="kilo", kilo_api_key="")
    with pytest.raises(LLMClientError, match="KILO_API_KEY"):
        build_llm_client(config)

def test_problem_object_keeps_evaluation_payload():
    problem = MBPPProblem(task_id=3, text="Return the larger of two numbers.", entry_point="max2")
    assert problem.generation_view() == {"task_id": 3, "text": "Return the larger of two numbers.", "entry_point": "max2"}
    assert problem.evaluation_view()["task_id"] == 3

def test_ds1000_problem_views():
    ds_prob = DS1000Problem(task_id=1, prompt="Calculate sum", code_context="test()", lib="NumPy")
    assert ds_prob.generation_view()["lib"] == "NumPy"
    assert ds_prob.text == "Calculate sum"
    assert ds_prob.evaluation_view()["code_context"] == "test()"

def test_generation_problem_excludes_benchmark_answers_and_harnesses():
    secret = "REFERENCE_ANSWER_SHOULD_NOT_REACH_AGENT"
    problems = [
        MBPPProblem(
            task_id=secret,
            text="Return the result.",
            entry_point="solve",
            code=f"def solve(): return {secret!r}",
            test_list=[f"assert solve() == {secret!r}"],
        ),
        DS1000Problem(
            task_id=7,
            prompt="Compute the requested value.",
            code_context=secret,
            lib="numpy",
            reference_code=secret,
        ),
        BigCodeBenchProblem(
            task_id=secret,
            instruct_prompt="Write the requested function.",
            complete_prompt=secret,
            code_prompt=secret,
            canonical_solution=secret,
            test=secret,
            entry_point="task_func",
            doc_struct={"answer": secret},
            libs=["numpy"],
        ),
    ]

    for problem in problems:
        view = for_generation(problem).generation_view()
        assert view["task_id"] == "generation_task"
        assert secret not in repr(view)

def test_generation_problem_fails_closed_without_an_allow_list():
    with pytest.raises(TypeError, match="does not provide a generation_view"):
        for_generation(object())

def test_api_bank_test_agent_receives_no_expected_call_or_parameters():
    secret = "EXPECTED_VALUE_MUST_NOT_REACH_TEST_AGENT"
    turn = APIBankTurn(
        task_id=f"secret-{secret}",
        level=1,
        dialogue_id="dialogue",
        turn_id=0,
        api_descriptions='{"name": "Lookup", "input_parameters": {"value": {"type": "str"}}}',
        dialogue_history=[],
        expected_api_name="Lookup",
        expected_param_dict={"value": secret},
        prompt="Look up the requested value.",
    )

    test_problem = _make_test_problem(turn)
    stub = _build_test_generation_stub()

    assert test_problem.task_id == "api_bank_task"
    assert secret not in test_problem.text
    assert secret not in stub
    assert "EXPECTED_VALUE" not in stub

def test_api_bank_call_parser():
    text = "[SearchEngine(query='machine learning', limit=5)]"
    api_name, params = parse_api_call(text)
    assert api_name == "SearchEngine"
    assert params == {"query": "machine learning", "limit": 5}

def test_request_pacer_rejects_nonpositive_rate():
    with pytest.raises(ValueError, match="greater than zero"):
        RequestPacer(0)

def test_empty_test_sources_do_not_count_as_passed():
    from types import SimpleNamespace

    section = SimpleNamespace(passed=1, failed=0)
    assert not _unit_tests_passed("", section)
    assert not _property_tests_passed("", section)
    assert not _unit_tests_passed("def test_vacuous(): assert True", section)
    assert not _property_tests_passed("def test_plain(): pass", section)

def test_llm_client_honors_retry_after_seconds():
    from types import SimpleNamespace

    error = SimpleNamespace(response=SimpleNamespace(headers={"retry-after": "4"}))
    assert OpenAICompatibleLLMClient._retry_after_seconds(error) == 4

def test_llm_client_honors_nested_provider_retry_after_metadata():
    from types import SimpleNamespace

    error = SimpleNamespace(
        response=None,
        body={
            "error": {
                "metadata": {
                    "retry_after_seconds": 1,
                    "headers": {"Retry-After": "2"},
                }
            }
        },
    )
    assert OpenAICompatibleLLMClient._retry_after_seconds(error) == 1

def test_llm_client_honors_nested_provider_retry_after_header():
    from types import SimpleNamespace

    error = SimpleNamespace(
        response=None,
        body={"error": {"metadata": {"headers": {"Retry-After": "2"}}}},
    )
    assert OpenAICompatibleLLMClient._retry_after_seconds(error) == 2

def test_bfcl_runner_pauses_and_persists_resume_state_on_provider_error(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
):
    import sys
    from types import ModuleType

    package_names = (
        "bfcl_eval",
        "bfcl_eval.eval_checker",
        "bfcl_eval.eval_checker.multi_turn_eval",
        "bfcl_eval.model_handler",
        "bfcl_eval.model_handler.api_inference",
    )
    for name in package_names:
        package = ModuleType(name)
        package.__path__ = []
        monkeypatch.setitem(sys.modules, name, package)
    checker_module = ModuleType(
        "bfcl_eval.eval_checker.multi_turn_eval.multi_turn_checker"
    )
    checker_module.multi_turn_checker = lambda *args, **kwargs: {}
    monkeypatch.setitem(
        sys.modules,
        "bfcl_eval.eval_checker.multi_turn_eval.multi_turn_checker",
        checker_module,
    )
    handler_module = ModuleType(
        "bfcl_eval.model_handler.api_inference.openai_completion"
    )

    class MockOpenAICompletionsHandler:
        pass

    handler_module.OpenAICompletionsHandler = MockOpenAICompletionsHandler
    monkeypatch.setitem(
        sys.modules,
        "bfcl_eval.model_handler.api_inference.openai_completion",
        handler_module,
    )
    utils_module = ModuleType("bfcl_eval.utils")
    utils_module.load_dataset_entry = lambda *args, **kwargs: []
    utils_module.load_ground_truth_entry = lambda *args, **kwargs: []
    monkeypatch.setitem(sys.modules, "bfcl_eval.utils", utils_module)

    import bfcl_pipeline_runner

    request_calls = []
    handler = bfcl_pipeline_runner._ProgressOpenAIHandler.__new__(
        bfcl_pipeline_runner._ProgressOpenAIHandler
    )
    handler.model_name = "gemini-test"
    handler.temperature = 0
    handler._gemini_compatible = True
    handler._on_request = lambda: request_calls.append("request")
    handler.client = type(
        "FakeClient",
        (),
        {
            "chat": type(
                "FakeChat",
                (),
                {
                    "completions": type(
                        "FakeCompletions",
                        (),
                        {
                            "create": lambda _self, **kwargs: kwargs,
                        },
                    )()
                },
            )()
        },
    )()
    handler.generate_with_backoff = lambda **kwargs: pytest.fail(
        "BFCL requests must not enter the unbounded retry wrapper"
    )
    inference_data = {
        "message": [{"role": "user", "content": "Call the tool"}],
        "tools": [
            {
                "type": "function",
                "function": {
                    "name": "lookup",
                    "parameters": {"type": "object", "properties": {}},
                    "response": {"type": "object"},
                },
            }
        ],
    }
    response, latency = handler._query_FC(inference_data)
    request = response
    assert isinstance(latency, float)
    assert "store" not in request
    assert "response" not in request["tools"][0]["function"]
    assert request_calls == ["request"]

    status_path = tmp_path / "bfcl_run_status.json"

    def fail_during_property_generation(**kwargs):
        status_path.write_text(
            json.dumps(
                {
                    "status": "running",
                    "category": "multi_turn_base",
                    "task_id": "task_1",
                    "stage": "property_test_generation",
                }
            ),
            encoding="utf-8",
        )
        raise LLMClientError("upstream returned 429")

    monkeypatch.setattr(bfcl_pipeline_runner, "run", fail_during_property_generation)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "bfcl_pipeline_runner.py",
            "--categories",
            "multi_turn_base",
            "--model",
            "test-model",
            "--output-dir",
            str(tmp_path),
        ],
    )

    with pytest.raises(SystemExit) as error:
        bfcl_pipeline_runner.main()

    state = json.loads(status_path.read_text(encoding="utf-8"))
    output = capsys.readouterr().out
    assert error.value.code == 75
    assert state["status"] == "paused"
    assert state["task_id"] == "task_1"
    assert "property_test_generation" in output
    assert "rerun with --resume" in output

def test_llm_client_calls_request_hook_before_each_retry(monkeypatch):
    from types import SimpleNamespace
    import llm.client as llm_client_module

    class FakeCompletions:
        calls = 0

        def create(self, **kwargs):
            self.calls += 1
            if self.calls == 1:
                raise RuntimeError("temporary failure")
            return SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content="response"))]
            )

    completions = FakeCompletions()
    client = OpenAICompatibleLLMClient.__new__(OpenAICompatibleLLMClient)
    client._client = SimpleNamespace(
        chat=SimpleNamespace(completions=completions)
    )
    hooks = []
    monkeypatch.setattr(llm_client_module.time, "sleep", lambda _: None)

    response = client.chat(
        messages=[],
        model="test-model",
        retries=2,
        request_hook=lambda: hooks.append("requested"),
    )

    assert response == "response"
    assert hooks == ["requested", "requested"]

def test_llm_client_raises_after_empty_responses(monkeypatch):
    from types import SimpleNamespace
    import llm.client as llm_client_module

    class EmptyCompletions:
        calls = 0

        def create(self, **kwargs):
            self.calls += 1
            return SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content="  "))]
            )

    completions = EmptyCompletions()
    client = OpenAICompatibleLLMClient.__new__(OpenAICompatibleLLMClient)
    client._client = SimpleNamespace(chat=SimpleNamespace(completions=completions))
    hooks = []
    monkeypatch.setattr(llm_client_module.time, "sleep", lambda _: None)

    with pytest.raises(LLMClientError, match="returned empty content"):
        client.chat(messages=[], model="test-model", retries=2, request_hook=lambda: hooks.append(1))

    assert completions.calls == 2
    assert hooks == [1, 1]

def test_api_bank_loader_uses_configured_hub_cache(tmp_path: Path, monkeypatch):
    cache_file = (
        tmp_path
        / "datasets--liminghao1630--API-Bank"
        / "snapshots"
        / "test-revision"
        / "test-data"
        / "level-1-api.json"
    )
    cache_file.parent.mkdir(parents=True)
    cache_file.write_text(
        json.dumps(
            [
                {
                    "file": "sample.jsonl",
                    "id": 0,
                    "instruction": "Generate a call",
                    "input": "User: hello",
                    "expected_output": "[Hello(name='Ada')]",
                }
            ]
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("HF_HUB_CACHE", str(tmp_path))

    assert _cached_api_bank_file(1) == cache_file
    turns = load_api_bank(level=1, limit=1)
    assert len(turns) == 1
    assert turns[0].expected_api_name == "Hello"
    assert "[Hello(name='Ada')]" not in turns[0].prompt

def test_benchmark_table_generation(tmp_path: Path):
    from generate_benchmark_table import generate_main_table, generate_ds1000_library_table

    mbpp_dir = tmp_path / "mbpp"
    mbpp_dir.mkdir(parents=True)
    summary = {
        "dataset": "mbpp",
        "total": 10,
        "passed": 8,
        "accuracy": "80.00%",
        "successful_requests": 10,
        "failed_requests": 0,
    }
    (mbpp_dir / "run_summary.json").write_text(json.dumps(summary), encoding="utf-8")

    table = generate_main_table(tmp_path)
    assert "80.00%" in table
    assert "Vanilla AgentCoder" in table
    assert "Extended AgentCoder 2.0" in table

    ds_table = generate_ds1000_library_table(tmp_path)
    assert "NumPy" in ds_table
    assert "Pandas" in ds_table

def test_formal_spec_normalization_and_validation():
    from formal_spec.pipeline import normalize_formal_spec, _validate_formal_spec

    # 1. Test flat dictionary auto-wrapping (MBPP)
    mbpp_prob = MBPPProblem(task_id=1, text="Find max in list", entry_point="find_max")
    flat_spec = {
        "operationId": "OP-1",
        "operationName": "find_max",
        "actionable_sentences": ["Find max in list"],
        "lifted_nl": ["whenever find_max is called it returns the maximum element"],
        "LABEL": "FUNCTIONAL_SPEC",
        "Precondition": "isinstance(arr, list) and len(arr) > 0 and all(isinstance(x, int) for x in arr)",
        "Function": "find_max(arr: List[int]) -> int",
        "Postcondition": "result in arr and all(result >= x for x in arr)",
    }
    normalized = normalize_formal_spec(flat_spec, problem=mbpp_prob)
    assert "operations" in normalized
    assert len(normalized["operations"]) == 1
    assert _validate_formal_spec(mbpp_prob, normalized) == []

    # 2. Test API-Bank formal spec
    api_turn = APIBankTurn(
        task_id="turn_1",
        level=1,
        dialogue_id="diag_1",
        turn_id=0,
        api_descriptions="AddAlarm",
        dialogue_history=[],
        expected_api_name="AddAlarm",
        expected_param_dict={"time": "2023-09-12 14:00:00"},
        prompt="Schedule an alarm",
    )
    api_spec = {
        "operations": [
            {
                "operationId": "OP-ALARM",
                "operationName": "AddAlarm",
                "LABEL": "TOOL_CALL",
                "Precondition": "authenticated(user_token) and valid_iso_time(time)",
                "Function": "AddAlarm(token: str, time: str) -> status: str",
                "Postcondition": "alarm_registered(time) and status == 'success'",
            }
        ]
    }
    norm_api = normalize_formal_spec(api_spec, problem=api_turn)
    assert _validate_formal_spec(api_turn, norm_api) == []
    # Verify metadata was backfilled
    assert len(norm_api["operations"][0]["actionable_sentences"]) > 0

    # 3. Test DS-1000 formal spec
    ds_prob = DS1000Problem(task_id=10, prompt="Shuffle df by List", code_context="", lib="Pandas")
    ds_spec = {
        "operations": [
            {
                "operationId": "OP-DS10",
                "operationName": "shuffle_df",
                "LABEL": "DATA_TRANSFORM",
                "Precondition": "is_dataframe(df) and 'Type' in df.columns and len(List) == len(df)",
                "Function": "shuffle_df(df: pd.DataFrame, List: np.ndarray) -> int",
                "Postcondition": "0 <= result <= len(df) and result == count_type_changes(df, List)",
            }
        ]
    }
    norm_ds = normalize_formal_spec(ds_spec, problem=ds_prob)
    assert _validate_formal_spec(ds_prob, norm_ds) == []

    # 4. Verify rejection of generic placeholder specifications
    generic_spec = {
        "operations": [
            {
                "operationId": "OP-GEN",
                "operationName": "foo",
                "actionable_sentences": ["do something"],
                "lifted_nl": ["do it"],
                "LABEL": "FUNCTIONAL_SPEC",
                "Precondition": "inputs satisfy the problem statement",
                "Function": "foo(...) -> Any",
                "Postcondition": "the result satisfies the task description",
            }
        ]
    }
    errors = _validate_formal_spec(mbpp_prob, generic_spec)
    assert len(errors) >= 2
    assert any("generic or empty Precondition" in err for err in errors)
    assert any("generic or empty Postcondition" in err for err in errors)

def test_formal_spec_generation_does_not_turn_provider_errors_into_fallbacks():
    from types import SimpleNamespace
    from formal_spec.pipeline import generate_formal_spec

    class FailingClient:
        def chat(self, **kwargs):
            raise LLMClientError("upstream returned 429")

    problem = SimpleNamespace(task_id="bfcl_1", text="Call a tool.", entry_point="tool")
    config = SimpleNamespace(formal_spec_retries=1)
    with pytest.raises(LLMClientError, match="429"):
        generate_formal_spec(
            problem,
            client=FailingClient(),
            model="test-model",
            config=config,
        )

def test_api_bank_evaluator_requires_schema_execution_success():
    turn = APIBankTurn(
        task_id="turn_1",
        level=1,
        dialogue_id="diag_1",
        turn_id=0,
        api_descriptions=[
            {
                "name": "ModifyRegistration",
                "input_parameters": {
                    "appointment_id": {"type": "str"},
                    "new_appointment_date": {"type": "str"},
                    "new_appointment_doctor": {"type": "str"},
                },
            }
        ],
        dialogue_history=[],
        expected_api_name="ModifyRegistration",
        expected_param_dict={
            "appointment_id": "34567890",
            "new_appointment_date": "2023-03-26",
            "new_appointment_doctor": "Dr. Lee",
        },
        prompt="Modify appointment",
    )

    ok = evaluate_api_bank(turn, "[ModifyRegistration(appointment_id='34567890', new_appointment_date='2023-03-26', new_appointment_doctor='Dr. Lee')]")
    assert ok.passed is True

    bad = evaluate_api_bank(turn, "[ModifyRegistration(appointment_id='34567890', new_appointment_date='03/26/2023', new_appointment_doctor='Dr. Lee')]")
    assert bad.passed is False
    assert bad.error in {"Parameter mismatch", "API call failed mock execution"}

def test_unit_test_gate_requires_candidate_assertion_inside_test_function():
    valid = (
        "def test_candidate_is_correct():\n"
        "    result = evaluate_api_call()\n"
        "    assert result.passed is True\n"
    )
    module_level_bypass = (
        "assert evaluate_api_call().passed is True\n"
        "def test_candidate_is_correct():\n"
        "    assert True\n"
    )

    assert _has_unit_evaluator_assertions(valid)
    assert not _has_unit_evaluator_assertions(module_level_bypass)

def test_property_test_gate_requires_same_hypothesis_test_to_check_evaluator():
    valid = (
        "from hypothesis import given\n"
        "@given(value=st.integers())\n"
        "def test_candidate_property(value):\n"
        "    result = evaluate_api_call()\n"
        "    assert result.passed is True\n"
    )
    split_tests_bypass = (
        "from hypothesis import given\n"
        "@given(value=st.integers())\n"
        "def test_unrelated_property(value):\n"
        "    assert value == value\n"
        "def test_evaluator_separately():\n"
        "    assert evaluate_api_call().passed is True\n"
    )

    assert _has_property_evaluator_assertions(valid)
    assert not _has_property_evaluator_assertions(split_tests_bypass)

def test_api_bank_test_executor_uses_the_canonical_evaluator():
    project_root = Path(__file__).resolve().parents[1]
    turn = APIBankTurn(
        task_id="turn_1",
        level=1,
        dialogue_id="diag_1",
        turn_id=0,
        api_descriptions="",
        dialogue_history=[],
        expected_api_name="Calculator",
        expected_param_dict={"formula": "(5+6)*3"},
        prompt="Calculate the formula.",
    )
    implementation = (
        "from dataset.api_bank_loader import APIBankTurn\n"
        "from evaluation.api_bank_evaluator import evaluate_api_bank\n"
        f"_turn = APIBankTurn(**{turn.evaluation_view()!r})\n"
        "def api_call():\n"
        "    return \"[Calculator(formula='(5+6)*3')]\"\n"
        "def evaluate_api_call(candidate=None):\n"
        "    output = api_call() if candidate is None else candidate\n"
        "    return evaluate_api_bank(_turn, output)\n"
    )
    unit_tests = (
        "def test_exact_evaluator_checks():\n"
        "    result = evaluate_api_call()\n"
        "    assert result.passed\n"
        "    assert result.api_match\n"
        "    assert result.params_match\n"
        "    assert not evaluate_api_call('[Other(formula=\"(5+6)*3\")]').passed\n"
        "    assert not evaluate_api_call('[Calculator(formula=\"wrong\")]').passed\n"
    )
    property_tests = (
        "from hypothesis import given, strategies as st, settings\n"
        "@given(prefix=st.text(alphabet=' \\t\\n', max_size=8), "
        "suffix=st.text(alphabet=' \\t\\n', max_size=8))\n"
        "@settings(max_examples=10, deadline=1500)\n"
        "def test_evaluator_accepts_surrounding_whitespace(prefix, suffix):\n"
        "    assert evaluate_api_call(prefix + api_call() + suffix).passed\n"
    )

    report = BenchmarkExecutor(timeout_seconds=5).execute(
        implementation=implementation,
        unit_tests=unit_tests,
        property_tests=property_tests,
        entry_point="evaluate_api_call",
        python_paths=(project_root,),
    )

    assert report.unit_tests.failed == 0
    assert report.unit_tests.passed == 1
    assert report.property_tests.failed == 0
    assert report.property_tests.passed == 1

def test_api_bank_executor_strips_agent_imports_for_injected_evaluator():
    project_root = Path(__file__).resolve().parents[1]
    turn = APIBankTurn(
        task_id="turn_1",
        level=1,
        dialogue_id="diag_1",
        turn_id=0,
        api_descriptions="",
        dialogue_history=[],
        expected_api_name="Calculator",
        expected_param_dict={"formula": "(5+6)*3"},
        prompt="Calculate the formula.",
    )
    implementation = (
        "from dataset.api_bank_loader import APIBankTurn\n"
        "from evaluation.api_bank_evaluator import evaluate_api_bank\n"
        f"_turn = APIBankTurn(**{turn.evaluation_view()!r})\n"
        "def api_call():\n"
        "    return \"[Calculator(formula='(5+6)*3')]\"\n"
        "def evaluate_api_call(candidate=None):\n"
        "    output = api_call() if candidate is None else candidate\n"
        "    return evaluate_api_bank(_turn, output)\n"
    )
    generated_tests = (
        "from evaluate.api_bank_evaluator import evaluate_api_call\n\n"
        "def test_candidate_passes():\n"
        "    assert evaluate_api_call().passed is True\n"
    )
    tests = _strip_api_bank_evaluator_imports(generated_tests)
    assert "from evaluate.api_bank_evaluator" not in tests

    report = BenchmarkExecutor(timeout_seconds=5).execute(
        implementation=implementation,
        unit_tests=tests,
        property_tests="",
        entry_point="evaluate_api_call",
        python_paths=(project_root,),
    )

    assert report.unit_tests.passed == 1
    assert report.unit_tests.failed == 0

def test_executor_reports_property_syntax_error():
    executor = BenchmarkExecutor(timeout_seconds=5)
    report = executor.execute(
        implementation="def foo():\n    return 1\n",
        unit_tests="assert foo() == 1\n",
        property_tests="def test_bad(:\n    pass\n",
        entry_point="foo",
    )

    assert report.unit_tests.passed == 1
    assert report.property_tests.failed == 1
    assert any("SyntaxError" in err for err in report.runtime_errors)

def test_executor_runs_property_suite_when_unit_tests_do_not_compile():
    report = BenchmarkExecutor(timeout_seconds=5).execute(
        implementation="def foo():\n    return 1\n",
        unit_tests="def test_invalid(:\n    assert foo() == 1\n",
        property_tests="def test_property():\n    assert foo() == 1\n",
        entry_point="foo",
    )

    assert report.unit_tests.failed == 1
    assert report.property_tests.passed == 1
    assert report.property_tests.failed == 0

def test_bigcodebench_loader_reads_instruct_prompt(tmp_path: Path):
    payload = [
        {
            "task_id": "BigCodeBench/0",
            "complete_prompt": "Complete prompt",
            "instruct_prompt": "Write a function that returns 1.",
            "canonical_solution": "def task_func():\n    return 1",
            "code_prompt": "def task_func():\n    pass",
            "test": "import unittest\nclass TestCases(unittest.TestCase):\n    def test_one(self):\n        self.assertEqual(task_func(), 1)\n",
            "entry_point": "task_func",
            "doc_struct": "{\"description\": [\"Return 1\"], \"returns\": [\"int\"]}",
            "libs": "['unittest']",
        }
    ]
    local = tmp_path / "bigcodebench.json"
    local.write_text(json.dumps(payload), encoding="utf-8")

    problems = load_bigcodebench(local_path=str(local))
    assert len(problems) == 1
    assert problems[0].text == "Write a function that returns 1."
    assert problems[0].entry_point == "task_func"
    assert problems[0].libs == ["unittest"]

def test_bigcodebench_evaluator_runs_builtin_tests(tmp_path: Path):
    problem = BigCodeBenchProblem(
        task_id="BigCodeBench/0",
        instruct_prompt="Return 1.",
        complete_prompt="",
        code_prompt="",
        canonical_solution="def task_func():\n    return 1",
        test="import unittest\nclass TestCases(unittest.TestCase):\n    def test_one(self):\n        self.assertEqual(task_func(), 1)\n",
        entry_point="task_func",
        doc_struct={"description": ["Return 1"]},
        libs=["unittest"],
    )

    ok = evaluate_bigcodebench(problem, "def task_func():\n    return 1\n", timeout_seconds=5)
    assert ok.passed is True
    assert ok.passed_tests == 1
    assert ok.total_tests == 1

    bad = evaluate_bigcodebench(problem, "def task_func():\n    return 2\n", timeout_seconds=5)
    assert bad.passed is False
    assert bad.passed_tests == 0
    assert bad.total_tests == 1

def test_parse_unittest_output_counts():
    total, passed = parse_unittest_output("Ran 10 tests in 5.345s\n\nOK\n")
    assert total == 10
    assert passed == 10

    total, passed = parse_unittest_output("Ran 10 tests in 4.629s\n\nFAILED (errors=8)\n")
    assert total == 10
    assert passed == 2

    total, passed = parse_unittest_output("Ran 10 tests\n\nFAILED (failures=3, errors=2)\n")
    assert total == 10
    assert passed == 5

    total, passed = parse_unittest_output("Ran 10 tests\n\nFAILED (failures=10)\n")
    assert total == 10
    assert passed == 0

    total, passed = parse_unittest_output("SyntaxError: invalid syntax")
    assert total == 0
    assert passed == 0

def test_executor_parses_unittest_counts_for_unit_and_property_tests():
    executor = BenchmarkExecutor(timeout_seconds=5)
    unit_tests = """
def test_u1(): assert task_func(1) == 2
def test_u2(): assert task_func(2) == 4
def test_u3(): assert task_func(3) == 0  # should fail
"""
    property_tests = """
from hypothesis import given, strategies as st, settings

@settings(max_examples=10)
@given(st.integers(min_value=-100, max_value=100))
def test_p1(x):
    assert task_func(x) == x * 2

@settings(max_examples=10)
@given(st.integers(min_value=1, max_value=100))
def test_p2(x):
    assert task_func(x) > 0

@settings(max_examples=10)
@given(st.integers(min_value=-100, max_value=100))
def test_p3(x):
    assert task_func(x) < 0  # will fail for positive x
"""
    implementation = "def task_func(x): return x * 2\n"

    report = executor.execute(
        implementation=implementation,
        unit_tests=unit_tests,
        property_tests=property_tests,
        entry_point="task_func",
    )

    assert report.unit_tests.passed == 2
    assert report.unit_tests.failed == 1
    assert report.property_tests.passed == 2
    assert report.property_tests.failed == 1

def test_bigcodebench_evaluate_problem_test_counts():
    from main import evaluate_problem

    problem = BigCodeBenchProblem(
        task_id="BigCodeBench/0",
        instruct_prompt="Return 1.",
        complete_prompt="",
        code_prompt="",
        canonical_solution="def task_func():\n    return 1",
        test="import unittest\nclass TestCases(unittest.TestCase):\n    def test_one(self):\n        self.assertEqual(task_func(), 1)\n    def test_two(self):\n        self.assertEqual(task_func(), 1)\n",
        entry_point="task_func",
        doc_struct={"description": ["Return 1"]},
        libs=["unittest"],
    )

    # Without test_report, extracts passed count from ground-truth unittest stderr
    eval_dict = evaluate_problem("bigcodebench_instruct", problem, "def task_func():\n    return 1\n", timeout_seconds=5)
    assert eval_dict["passed"] is True
    assert eval_dict["unit_tests_passed"] == 2
    assert eval_dict["property_tests_passed"] == 0

    # With test_report, extracts passed counts for both unit and property based tests
    executor = BenchmarkExecutor(timeout_seconds=5)
    report = executor.execute(
        implementation="def task_func():\n    return 1\n",
        unit_tests="def test_u1(): assert task_func() == 1\ndef test_u2(): assert task_func() == 1\ndef test_u3(): assert task_func() == 1\n",
        property_tests="from hypothesis import given, strategies as st, settings\n@settings(max_examples=10)\n@given(st.integers())\ndef test_p1(x): assert task_func() == 1\n",
        entry_point="task_func",
    )
    eval_dict_with_report = evaluate_problem(
        "bigcodebench_instruct",
        problem,
        "def task_func():\n    return 1\n",
        timeout_seconds=5,
        test_report=report,
        include_property_tests=True,
    )
    assert eval_dict_with_report["passed"] is True
    assert eval_dict_with_report["unit_tests_passed"] == 3
    assert eval_dict_with_report["property_tests_passed"] == 1
