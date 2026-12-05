"""Test execution for unit tests and property-based tests."""

from __future__ import annotations

import ast
import subprocess
import sys
import tempfile
import os
import xml.etree.ElementTree as ET
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any, Sequence


@dataclass
class ExecutionSection:
    passed: int = 0
    failed: int = 0
    failures: list[dict[str, Any]] | None = None
    stdout: str = ""
    stderr: str = ""
    junit_xml: str = ""


@dataclass
class ExecutionReport:
    unit_tests: ExecutionSection
    property_tests: ExecutionSection
    runtime_errors: list[str]
    timeouts: list[str]

    def to_dict(self) -> dict[str, Any]:
        return {
            "unit_tests": asdict(self.unit_tests),
            "property_tests": asdict(self.property_tests),
            "runtime_errors": self.runtime_errors,
            "timeouts": self.timeouts,
        }


class BenchmarkExecutor:
    def __init__(self, *, timeout_seconds: int) -> None:
        self.timeout_seconds = timeout_seconds

    @staticmethod
    def _collect_top_level_assertions(tests: str) -> str:
        """Turn legacy module-level assertions into a pytest-collected test."""
        try:
            tree = ast.parse(tests)
        except SyntaxError:
            return tests

        assertions = [
            node
            for node in tree.body
            if isinstance(node, ast.Assert)
        ]
        if not assertions:
            return tests

        lines = tests.splitlines()
        assertion_lines = {
            line_number
            for node in assertions
            for line_number in range(node.lineno, node.end_lineno + 1)
        }
        remaining_lines = [
            line for index, line in enumerate(lines, start=1)
            if index not in assertion_lines
        ]
        assertion_source = [
            ast.get_source_segment(tests, node)
            for node in assertions
        ]
        collected_assertions = "\n".join(
            "    " + line
            for source in assertion_source
            if source is not None
            for line in source.splitlines()
        )
        if not collected_assertions:
            return tests
        module_source = "\n".join(remaining_lines).rstrip()
        return (
            module_source
            + "\n\n\ndef test_generated_module_assertions():\n"
            + collected_assertions
            + "\n"
        )

    @staticmethod
    def _pytest_result(
        junit_path: Path,
        *,
        returncode: int | None,
        stdout: str,
        stderr: str,
        timed_out: bool,
        label: str,
    ) -> tuple[ExecutionSection, str | None]:
        junit_xml = (
            junit_path.read_text(encoding="utf-8")
            if junit_path.is_file()
            else ""
        )
        failures: list[dict[str, Any]] = []
        passed = 0
        failed = 0
        if junit_xml:
            try:
                root = ET.fromstring(junit_xml)
            except ET.ParseError as exc:
                failed += 1
                failures.append(
                    {
                        "test": label,
                        "message": f"pytest produced invalid JUnit XML: {exc}",
                        "details": stderr,
                    }
                )
            else:
                for case in root.iter("testcase"):
                    failure = case.find("failure")
                    error = case.find("error")
                    skipped = case.find("skipped")
                    if failure is not None or error is not None:
                        failed += 1
                        result = failure if failure is not None else error
                        failures.append(
                            {
                                "test": case.get("classname", "") + "::" + case.get("name", ""),
                                "message": result.get("message", "") if result is not None else "",
                                "details": result.text if result is not None else "",
                            }
                        )
                    elif skipped is None:
                        passed += 1

        if returncode == 5:
            failed += 1
            failures.append(
                {
                    "test": label,
                    "message": "pytest collected no tests.",
                    "details": stderr,
                }
            )
        elif timed_out and not failures:
            failed += 1
            failures.append(
                {
                    "test": label,
                    "message": "pytest execution timed out.",
                    "details": stderr,
                }
            )
        elif returncode not in (0, 1, 2, 3, 4, 5, None) and not failures:
            failed += 1
            failures.append(
                {
                    "test": label,
                    "message": f"pytest exited with code {returncode}.",
                    "details": stderr,
                }
            )
        elif returncode not in (0, None) and not failures:
            failed += 1
            failures.append(
                {
                    "test": label,
                    "message": f"pytest failed before reporting test results (exit {returncode}).",
                    "details": stderr,
                }
            )

        section = ExecutionSection(
            passed=passed,
            failed=failed,
            failures=failures,
            stdout=stdout,
            stderr=stderr,
            junit_xml=junit_xml,
        )
        error = None
        if timed_out:
            error = "Timed out"
        elif failed:
            error = stderr or stdout or f"pytest exited with code {returncode}."
        return section, error

    def _run_pytest(
        self,
        *,
        directory: Path,
        test_path: Path,
        junit_path: Path,
        python_paths: Sequence[Path],
    ) -> tuple[int | None, str, str, bool]:
        env = os.environ.copy()
        existing_pythonpath = env.get("PYTHONPATH", "")
        paths = [str(path.resolve()) for path in python_paths]
        if existing_pythonpath:
            paths.append(existing_pythonpath)
        if paths:
            env["PYTHONPATH"] = os.pathsep.join(paths)
        try:
            completed = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "pytest",
                    "-q",
                    "-o",
                    "addopts=",
                    "--junitxml",
                    str(junit_path),
                    str(test_path),
                ],
                capture_output=True,
                text=True,
                timeout=self.timeout_seconds,
                check=False,
                cwd=directory,
                env=env,
            )
            return completed.returncode, completed.stdout, completed.stderr, False
        except subprocess.TimeoutExpired as exc:
            stdout = exc.stdout or ""
            stderr = exc.stderr or "pytest execution timed out."
            if isinstance(stdout, bytes):
                stdout = stdout.decode("utf-8", errors="replace")
            if isinstance(stderr, bytes):
                stderr = stderr.decode("utf-8", errors="replace")
            return None, stdout, stderr, True

    def _execute_suite(
        self,
        *,
        label: str,
        implementation: str,
        tests: str,
        entry_point: str | None,
        python_paths: Sequence[Path],
    ) -> tuple[ExecutionSection, str | None, bool]:
        if not tests.strip():
            if label == "property_tests":
                return ExecutionSection(), None, False
            message = f"{label} source is empty; no tests were executed."
            return (
                ExecutionSection(
                    failed=1,
                    failures=[{"stderr": message, "stdout": ""}],
                    stderr=message,
                ),
                message,
                False,
            )

        tests = self._collect_top_level_assertions(tests)
        with tempfile.TemporaryDirectory() as tmpdir:
            directory = Path(tmpdir)
            test_path = directory / f"{label}.py"
            junit_path = directory / f"{label}-junit.xml"
            if entry_point and entry_point.isidentifier() and implementation.strip():
                (directory / f"{entry_point}.py").write_text(
                    implementation, encoding="utf-8"
                )
                import_candidate = f"from {entry_point} import *\n\n"
            else:
                import_candidate = implementation + "\n\n"
            test_path.write_text(import_candidate + tests, encoding="utf-8")
            returncode, stdout, stderr, timed_out = self._run_pytest(
                directory=directory,
                test_path=test_path,
                junit_path=junit_path,
                python_paths=python_paths,
            )
            section, runtime_error = self._pytest_result(
                junit_path,
                returncode=returncode,
                stdout=stdout,
                stderr=stderr,
                timed_out=timed_out,
                label=label,
            )
            return section, runtime_error, timed_out

    def execute(
        self,
        *,
        implementation: str,
        unit_tests: str,
        property_tests: str | None,
        entry_point: str | None = None,
        python_paths: Sequence[Path] = (),
    ) -> ExecutionReport:
        unit_section, unit_error, unit_timeout = self._execute_suite(
            label="unit_tests",
            implementation=implementation,
            tests=unit_tests,
            entry_point=entry_point,
            python_paths=python_paths,
        )
        property_section, property_error, property_timeout = self._execute_suite(
            label="property_tests",
            implementation=implementation,
            tests=property_tests or "",
            entry_point=entry_point,
            python_paths=python_paths,
        )
        runtime_errors = [error for error in (unit_error, property_error) if error]
        timeouts = [
            label
            for label, did_timeout in (
                ("unit_tests", unit_timeout),
                ("property_tests", property_timeout),
            )
            if did_timeout
        ]
        return ExecutionReport(
            unit_tests=unit_section,
            property_tests=property_section,
            runtime_errors=runtime_errors,
            timeouts=timeouts,
        )
