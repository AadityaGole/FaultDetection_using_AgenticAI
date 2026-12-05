"""Feedback formatters for each experimental arm."""

from __future__ import annotations

import json
from typing import Any


def format_feedback_a1(property_report: dict[str, Any]) -> str:
    """Arm A1: Standard property test pytest diagnostics."""
    failures = property_report.get("failures", [])
    if not failures:
        return "No failures recorded."

    feedback_blocks = []
    for idx, f in enumerate(failures, 1):
        test_name = f.get("test", "unknown_property_test")
        msg = f.get("message", "Assertion failed")
        details = f.get("details", "")

        # Extract relevant assertion error lines
        relevant_lines = [
            line for line in details.split("\n")
            if line.strip().startswith(">") or line.strip().startswith("E   ") or "assert" in line
        ]
        trace_snippet = "\n".join(relevant_lines) if relevant_lines else details[:300]

        feedback_blocks.append(
            f"[Failure #{idx} in `{test_name}`]\n"
            f"Assertion Error: {msg}\n"
            f"Failed Code Context:\n{trace_snippet}"
        )

    return "\n\n".join(feedback_blocks)


def format_feedback_a2() -> str:
    """Arm A2: Generic unguided feedback sentence."""
    return "Your trajectory may contain errors. Re-check it against the user request and tool schemas and fix anything wrong."


def format_feedback_a3(bfcl_error: dict[str, Any]) -> str:
    """Arm A3 (ORACLE): Official BFCL checker diagnostic."""
    if not bfcl_error:
        return "No official checker errors recorded."

    # Error can be structured dict or string
    err_obj = bfcl_error.get("error", bfcl_error)
    if isinstance(err_obj, dict):
        err_type = err_obj.get("error_type", "unknown_error_type")
        err_msg = err_obj.get("error_message", err_obj.get("error", "Official BFCL checker validation failed."))
        details = err_obj.get("details", {})
        details_str = json.dumps(details, indent=2, default=str) if details else ""
        
        block = (
            f"[BFCL Official Checker Diagnostic (ORACLE / not deployable)]\n"
            f"Error Type: {err_type}\n"
            f"Error Message: {err_msg}"
        )
        if details_str and details_str != "{}":
            block += f"\nDifferences/Details:\n{details_str}"
        return block
    else:
        return f"[BFCL Official Checker Diagnostic (ORACLE / not deployable)]\n{str(err_obj)}"


def format_feedback_a4(property_report: dict[str, Any], superficial_tests: set[str]) -> tuple[str, bool]:
    """Arm A4 (Ablation): Only property tests classified as SUPERFICIAL."""
    failures = property_report.get("failures", [])
    if not failures:
        return "No failures recorded.", False

    superficial_failures = []
    for f in failures:
        test_name = f.get("test")
        # If test_name is None (e.g. collection/syntax error) or in superficial_tests set
        if test_name is None or test_name in superficial_tests or "schema" in str(test_name).lower():
            superficial_failures.append(f)

    if not superficial_failures:
        return "No superficial failures recorded.", False

    feedback_blocks = []
    for idx, f in enumerate(superficial_failures, 1):
        test_name = f.get("test", "unknown_property_test")
        msg = f.get("message", "Assertion failed")
        details = f.get("details", "")

        relevant_lines = [
            line for line in details.split("\n")
            if line.strip().startswith(">") or line.strip().startswith("E   ") or "assert" in line
        ]
        trace_snippet = "\n".join(relevant_lines) if relevant_lines else details[:300]

        feedback_blocks.append(
            f"[Failure #{idx} in `{test_name}` (SUPERFICIAL)]\n"
            f"Assertion Error: {msg}\n"
            f"Failed Code Context:\n{trace_snippet}"
        )

    return "\n\n".join(feedback_blocks), True
