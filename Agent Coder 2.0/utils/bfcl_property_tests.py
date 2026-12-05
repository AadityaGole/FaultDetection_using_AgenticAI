"""Build and run deterministic pytest checks over saved BFCL trajectories."""

from __future__ import annotations

import ast
import json
import os
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any


def build_property_context(
    prompt_entry: dict[str, Any],
    model_result: dict[str, Any],
    formal_spec: dict[str, Any],
) -> dict[str, Any]:
    calls: list[dict[str, Any]] = []
    text_responses: list[str] = []
    trajectory = model_result.get("result")
    if not isinstance(trajectory, list):
        trajectory = []

    for turn_index, turn in enumerate(trajectory):
        if not isinstance(turn, list):
            continue
        for step_index, step in enumerate(turn):
            if isinstance(step, str):
                text_responses.append(step)
                continue
            if not isinstance(step, list):
                continue
            for tool_call in step:
                if not isinstance(tool_call, dict):
                    continue
                for tool_name, raw_arguments in tool_call.items():
                    call: dict[str, Any] = {
                        "turn_index": turn_index,
                        "step_index": step_index,
                        "tool_name": tool_name,
                        "arguments": {},
                    }
                    try:
                        arguments = (
                            json.loads(raw_arguments)
                            if isinstance(raw_arguments, str)
                            else raw_arguments
                        )
                        if not isinstance(arguments, dict):
                            raise ValueError("tool arguments must decode to an object")
                        call["arguments"] = arguments
                    except (json.JSONDecodeError, TypeError, ValueError) as exc:
                        call["arguments_parse_error"] = str(exc)
                    calls.append(call)

    question_turns = prompt_entry.get("question", [])
    user_messages = [
        message.get("content", "")
        for turn in question_turns
        if isinstance(turn, list)
        for message in turn
        if isinstance(message, dict) and message.get("role") == "user"
    ]
    tools = prompt_entry.get("function", [])
    tool_descriptions = [
        {
            "name": tool.get("name", ""),
            "description": tool.get("description", ""),
            "parameters": tool.get("parameters", {}),
        }
        for tool in tools
        if isinstance(tool, dict)
    ]
    task_description = (
        "User turns:\n"
        + "\n".join(f"{index + 1}. {message}" for index, message in enumerate(user_messages))
        + "\n\nAvailable tools:\n"
        + json.dumps(tool_descriptions, ensure_ascii=False, indent=2)
    )
    return {
        "TASK_DESCRIPTION": task_description,
        "FORMAL_SPEC": formal_spec,
        "TOOL_SCHEMAS": tools,
        "TRAJECTORY": trajectory,
        "CALLS": calls,
        "TEXT_RESPONSES": text_responses,
    }


def validate_property_test_source(source: str) -> list[str]:
    if not source.strip():
        return ["Generated property-test source is empty."]
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        return [f"Generated property tests have invalid Python syntax: {exc}"]

    errors: list[str] = []
    test_functions = [
        node
        for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name.startswith("test_")
    ]
    if len(test_functions) < 2:
        errors.append("Generated BFCL property tests must define at least two test_* functions.")
    imports_context = any(
        (
            isinstance(node, ast.Import)
            and any(alias.name == "bfcl_property_context" for alias in node.names)
        )
        or (
            isinstance(node, ast.ImportFrom)
            and node.module == "bfcl_property_context"
        )
        for node in tree.body
    )
    if not imports_context:
        errors.append("BFCL property tests must import the provided trajectory context.")
    if sum(isinstance(node, ast.Assert) for node in ast.walk(tree)) < 2:
        errors.append("BFCL property tests must contain at least two assertions.")

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == "hypothesis" or alias.name.startswith("hypothesis."):
                    errors.append("BFCL property tests must not import Hypothesis.")
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if module == "hypothesis" or module.startswith("hypothesis."):
                errors.append("BFCL property tests must not import Hypothesis.")
            if module in {"os", "subprocess", "socket", "pathlib", "requests", "urllib"}:
                errors.append(f"BFCL property tests may not import {module}.")
    return list(dict.fromkeys(errors))


def run_property_test_suite(
    source: str,
    context: dict[str, Any],
    *,
    python_executable: str,
    timeout_seconds: int,
) -> dict[str, Any]:
    validation_errors = validate_property_test_source(source)
    if validation_errors:
        return {
            "passed": False,
            "tests_passed": 0,
            "tests_failed": 1,
            "failures": [{"message": error} for error in validation_errors],
            "stdout": "",
            "stderr": "",
            "validation_errors": validation_errors,
        }

    with tempfile.TemporaryDirectory(prefix="bfcl-pytest-") as temporary_directory:
        working_dir = Path(temporary_directory)
        context_lines = [
            "import json",
            "",
        ]
        for name, value in context.items():
            serialized = json.dumps(value, ensure_ascii=True)
            context_lines.append(f"{name} = json.loads({serialized!r})")
        context_path = working_dir / "bfcl_property_context.py"
        tests_path = working_dir / "test_bfcl_properties.py"
        junit_path = working_dir / "property-tests-junit.xml"
        context_path.write_text("\n".join(context_lines) + "\n", encoding="utf-8")
        tests_path.write_text(source + "\n", encoding="utf-8")

        environment = os.environ.copy()
        environment["PYTHONDONTWRITEBYTECODE"] = "1"
        try:
            completed = subprocess.run(
                [
                    python_executable,
                    "-m",
                    "pytest",
                    "-q",
                    "-o",
                    "addopts=",
                    "--junitxml",
                    str(junit_path),
                    str(tests_path),
                ],
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
                check=False,
                cwd=working_dir,
                env=environment,
            )
        except subprocess.TimeoutExpired as exc:
            stdout = exc.stdout or ""
            stderr = exc.stderr or ""
            if isinstance(stdout, bytes):
                stdout = stdout.decode("utf-8", errors="replace")
            if isinstance(stderr, bytes):
                stderr = stderr.decode("utf-8", errors="replace")
            return {
                "passed": False,
                "tests_passed": 0,
                "tests_failed": 1,
                "failures": [{"message": f"pytest timed out after {timeout_seconds} seconds."}],
                "stdout": stdout,
                "stderr": stderr,
                "validation_errors": [],
                "timed_out": True,
            }
        except OSError as exc:
            return {
                "passed": False,
                "tests_passed": 0,
                "tests_failed": 1,
                "failures": [{"message": f"Unable to launch pytest: {exc}"}],
                "stdout": "",
                "stderr": str(exc),
                "validation_errors": [],
            }

        passed = 0
        failed = 0
        failures: list[dict[str, str]] = []
        if junit_path.is_file():
            try:
                root = ET.parse(junit_path).getroot()
            except ET.ParseError as exc:
                failed += 1
                failures.append({"message": f"pytest returned invalid JUnit XML: {exc}"})
            else:
                for case in root.iter("testcase"):
                    failure = case.find("failure")
                    error = case.find("error")
                    if failure is not None or error is not None:
                        failed += 1
                        details = failure if failure is not None else error
                        failures.append(
                            {
                                "test": case.get("name", ""),
                                "message": details.get("message", "") if details is not None else "",
                                "details": details.text or "" if details is not None else "",
                            }
                        )
                    elif case.find("skipped") is None:
                        passed += 1
        elif completed.returncode == 5:
            failed += 1
            failures.append({"message": "pytest collected no tests."})
        elif completed.returncode != 0:
            failed += 1
            failures.append(
                {
                    "message": "pytest failed before writing its JUnit report.",
                    "details": completed.stderr or completed.stdout,
                }
            )

        return {
            "passed": completed.returncode == 0 and failed == 0 and passed > 0,
            "tests_passed": passed,
            "tests_failed": failed,
            "failures": failures,
            "stdout": completed.stdout,
            "stderr": completed.stderr,
            "validation_errors": [],
            "timed_out": False,
        }
