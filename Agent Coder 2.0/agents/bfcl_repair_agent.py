"""Repair BFCL multi-turn tool calling trajectories using conservative classified patching."""

from __future__ import annotations

import copy
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from agents.common import extract_code_block, load_prompt, normalize_whitespace
from llm.client import ChatMessage


@dataclass
class RepairedBFCLTrajectory:
    repaired_result: list[Any]
    raw_response: str
    model: str
    success: bool
    feedback_applied: str
    patches: list[dict[str, Any]] = field(default_factory=list)
    analysis: list[dict[str, Any]] = field(default_factory=list)
    category_classification: dict[str, Any] = field(default_factory=dict)


def load_property_report_from_json(json_path: str | Path) -> dict[str, Any]:
    """Read property test report directly from a property_test_results.json file."""
    p = Path(json_path)
    if not p.is_file():
        return {}
    try:
        with open(p, "r", encoding="utf-8") as f:
            payload = json.load(f)
        return payload.get("report", payload) if isinstance(payload, dict) else {}
    except Exception:
        return {}


def _classify_property_error_code(test_name: str, msg: str, details: str) -> str:
    """Derive a structured diagnostic error code from a pytest failure payload."""
    combined = f"{test_name}\n{msg}\n{details}".lower()
    exc_match = re.search(r"\b([A-Za-z_]*Error|Exception)\b", f"{msg}\n{details}")
    exc_type = exc_match.group(1) if exc_match else "AssertionError"

    if "invalid python syntax" in combined or "syntaxerror" in combined:
        return f"E_TEST_SYNTAX ({exc_type})"
    if "not in valid_tool_names" in combined or "in tool_map" in combined or "not in available" in combined:
        return f"E_TOOL_NOT_IN_SCHEMA ({exc_type})"
    if "keyerror" in combined or "indexerror" in combined:
        return f"E_TEST_LOOKUP_CRASH ({exc_type})"
    if "required" in combined or "missing" in combined or "not in args" in combined:
        return f"E_MISSING_PARAM_OR_STEP ({exc_type})"
    if "isinstance" in combined or "type" in combined:
        return f"E_ARG_TYPE_MISMATCH ({exc_type})"
    if "order" in combined or "sequence" in combined or "turn" in combined:
        return f"E_TRAJECTORY_SEQUENCE ({exc_type})"
    return f"E_ASSERTION_MISMATCH ({exc_type})"


def format_property_feedback(property_report: dict[str, Any] | str | Path) -> str:
    """Format pytest report failures into actionable, structured feedback for each testcase."""
    if isinstance(property_report, (str, Path)):
        property_report = load_property_report_from_json(property_report)

    if not isinstance(property_report, dict):
        return "No property test failures recorded."

    failures = property_report.get("failures", [])
    if not failures:
        return "No property test failures recorded."

    feedback_blocks = []
    for idx, f in enumerate(failures, 1):
        test_name = f.get("test", f"property_test_{idx}")
        msg = f.get("message", "Assertion failed")
        details = f.get("details", "")
        error_code = _classify_property_error_code(test_name, msg, details)

        # Extract relevant assertion error lines
        relevant_lines = [
            line for line in details.split("\n")
            if line.strip().startswith(">") or line.strip().startswith("E   ") or "assert" in line
        ]
        trace_snippet = "\n".join(relevant_lines) if relevant_lines else details[:400]

        block = [
            f"======================================================================",
            f"FAILING TESTCASE #{idx}: `{test_name}`",
            f"======================================================================",
            f"• Error Code: {error_code}",
            f"• Assertion Failure Message:\n  {msg.strip()}",
            f"• Failed Code Context / Traceback:\n{trace_snippet}",
        ]
        feedback_blocks.append("\n".join(block))

    return "\n\n".join(feedback_blocks)


def index_trajectory_calls(current_trajectory: list[Any]) -> tuple[list[dict[str, Any]], str]:
    """Index every tool call in current_trajectory and produce a readable numbered listing."""
    indexed_calls: list[dict[str, Any]] = []
    lines: list[str] = []
    call_id = 0

    if not isinstance(current_trajectory, list):
        return indexed_calls, "No tool calls found in trajectory."

    for turn_idx, turn in enumerate(current_trajectory):
        if not isinstance(turn, list):
            continue
        for step_idx, step in enumerate(turn):
            if isinstance(step, str):
                continue
            tool_calls = step if isinstance(step, list) else [step]
            for tc_idx, tool_call in enumerate(tool_calls):
                if not isinstance(tool_call, dict):
                    continue
                for tool_name, raw_args in tool_call.items():
                    raw_is_str = isinstance(raw_args, str)
                    parsed_args = raw_args
                    if raw_is_str:
                        try:
                            parsed_args = json.loads(raw_args)
                        except Exception:
                            parsed_args = raw_args

                    call_info = {
                        "call_id": call_id,
                        "turn_index": turn_idx,
                        "step_index": step_idx,
                        "tool_call_index": tc_idx,
                        "tool_name": tool_name,
                        "arguments": parsed_args,
                        "raw_is_str": raw_is_str,
                        "step_is_list": isinstance(step, list),
                    }
                    indexed_calls.append(call_info)
                    args_repr = (
                        json.dumps(parsed_args, ensure_ascii=False)
                        if isinstance(parsed_args, (dict, list))
                        else str(parsed_args)
                    )
                    lines.append(f"Call #{call_id} [Turn {turn_idx}, Step {step_idx}]: {tool_name}({args_repr})")
                    call_id += 1

    formatted_str = "\n".join(lines) if lines else "No tool calls found in trajectory."
    return indexed_calls, formatted_str


def apply_surgical_patches(
    current_trajectory: list[Any],
    indexed_calls: list[dict[str, Any]],
    patches: list[dict[str, Any]],
) -> tuple[list[Any], list[dict[str, Any]]]:
    """Apply parameter and tool name patches strictly in-place to preserve trajectory structure."""
    repaired = copy.deepcopy(current_trajectory)
    call_by_id = {c["call_id"]: c for c in indexed_calls}
    applied_patches: list[dict[str, Any]] = []

    for patch in patches:
        if not isinstance(patch, dict):
            continue

        action = str(patch.get("action", "modify")).lower().strip()

        raw_cid = patch.get("call_id")
        target_call = None
        if raw_cid is not None:
            try:
                cid = int(raw_cid)
                target_call = call_by_id.get(cid)
            except (ValueError, TypeError):
                target_call = None

        if not target_call:
            turn_idx = patch.get("turn_index")
            step_idx = patch.get("step_index")
            tool_name = patch.get("tool_name")
            for c in indexed_calls:
                if turn_idx is not None and c["turn_index"] == turn_idx:
                    if step_idx is None or c["step_index"] == step_idx:
                        if tool_name is None or c["tool_name"] == tool_name:
                            target_call = c
                            break

        if not target_call:
            continue

        t_idx = target_call["turn_index"]
        s_idx = target_call["step_index"]
        tc_idx = target_call["tool_call_index"]
        old_tool = target_call["tool_name"]
        new_tool = patch.get("tool_name") or old_tool

        patched_args = patch.get("patched_arguments")
        if patched_args is None:
            patched_args = patch.get("arguments", {})

        if isinstance(patched_args, str):
            try:
                patched_args = json.loads(patched_args)
            except Exception:
                pass

        new_raw_args = json.dumps(patched_args) if target_call["raw_is_str"] else patched_args

        try:
            turn_obj = repaired[t_idx]
            step_obj = turn_obj[s_idx]

            if action == "delete":
                if target_call["step_is_list"] and tc_idx < len(step_obj):
                    del step_obj[tc_idx]
                elif not target_call["step_is_list"]:
                    if old_tool in step_obj:
                        del step_obj[old_tool]
                applied_patches.append({
                    "call_id": target_call["call_id"],
                    "turn_index": t_idx,
                    "step_index": s_idx,
                    "action": "delete",
                    "old_tool": old_tool,
                })

            elif action == "insert_after":
                new_call = {new_tool: new_raw_args}
                if target_call["step_is_list"]:
                    step_obj.insert(tc_idx + 1, new_call)
                applied_patches.append({
                    "call_id": target_call["call_id"],
                    "turn_index": t_idx,
                    "step_index": s_idx,
                    "action": "insert_after",
                    "tool_name": new_tool,
                    "patched_arguments": patched_args,
                })

            else:  # "modify" (default)
                if target_call["step_is_list"]:
                    tc_obj = step_obj[tc_idx]
                    if old_tool in tc_obj:
                        del tc_obj[old_tool]
                    tc_obj[new_tool] = new_raw_args
                else:
                    if old_tool in step_obj:
                        del step_obj[old_tool]
                    step_obj[new_tool] = new_raw_args

                applied_patches.append({
                    "call_id": target_call["call_id"],
                    "turn_index": t_idx,
                    "step_index": s_idx,
                    "action": "modify",
                    "old_tool": old_tool,
                    "new_tool": new_tool,
                    "patched_arguments": patched_args,
                })
        except Exception:
            continue

    return repaired, applied_patches


class BFCLRepairAgent:
    def __init__(self, *, client: Any, model: str) -> None:
        self.client = client
        self.model = model

    def repair(
        self,
        *,
        task_description: str,
        tool_schemas: list[dict[str, Any]],
        formal_spec: dict[str, Any],
        current_trajectory: list[Any],
        property_report: dict[str, Any] | str | Path,
        category_classification: Any | None = None,
    ) -> RepairedBFCLTrajectory:
        if isinstance(property_report, (str, Path)):
            property_report = load_property_report_from_json(property_report)

        property_feedback = format_property_feedback(property_report)
        indexed_calls, indexed_calls_str = index_trajectory_calls(current_trajectory)

        # Extract category context if available
        cat_dict = {}
        if category_classification is not None:
            if hasattr(category_classification, "__dict__"):
                cat_dict = {
                    "category": getattr(category_classification, "category", "multi_turn_base"),
                    "confidence": getattr(category_classification, "confidence", "MEDIUM"),
                    "reasoning": getattr(category_classification, "reasoning", ""),
                    "category_guidelines": getattr(category_classification, "category_guidelines", ""),
                }
            elif isinstance(category_classification, dict):
                cat_dict = category_classification

        classified_category = cat_dict.get("category", "multi_turn_base")
        category_rationale = cat_dict.get("reasoning", "Standard multi-turn trajectory evaluation.")
        category_guidelines = cat_dict.get(
            "category_guidelines",
            "Follow user requests sequentially with strict fidelity to tool schemas and explicit user arguments.",
        )

        prompt_template = load_prompt("bfcl_repair_prompt.txt")
        prompt = prompt_template.format(
            classified_category=classified_category,
            category_rationale=category_rationale,
            category_guidelines=category_guidelines,
            task_description=task_description,
            tool_schemas=json.dumps(tool_schemas, indent=2),
            formal_spec=json.dumps(formal_spec, indent=2),
            indexed_calls=indexed_calls_str,
            property_feedback=property_feedback,
        )

        response = self.client.chat(
            messages=[
                ChatMessage(
                    role="system",
                    content=(
                        "You are a conservative tool-call repair engineer for the Berkeley Function Calling Leaderboard. "
                        "Validate property test failures against user conversation, tool schemas, and category guidelines. "
                        "Only patch REAL_BUGs. Never patch SPEC_ERRORs. Output valid JSON only."
                    ),
                ),
                ChatMessage(role="user", content=prompt),
            ],
            model=self.model,
            temperature=0.1,
            max_tokens=4096,
        )

        raw_text = normalize_whitespace(extract_code_block(response))
        cleaned_text = re.sub(r"^```(?:json)?\s*", "", raw_text.strip(), flags=re.IGNORECASE)
        cleaned_text = re.sub(r"\s*```$", "", cleaned_text.strip())

        parsed_json = None
        try:
            parsed_json = json.loads(cleaned_text)
        except Exception:
            # Fallback regex search for JSON object with "patches"
            match = re.search(r"\{\s*\"(?:analysis|patches)\".*\}\s*$", cleaned_text, re.DOTALL)
            if match:
                try:
                    parsed_json = json.loads(match.group(0))
                except Exception:
                    pass
            if parsed_json is None:
                # Try finding any outer JSON object
                match_obj = re.search(r"\{.*\}", cleaned_text, re.DOTALL)
                if match_obj:
                    try:
                        parsed_json = json.loads(match_obj.group(0))
                    except Exception:
                        pass
                else:
                    # Try finding a JSON list
                    match_list = re.search(r"\[\s*\{.*\}\s*\]", cleaned_text, re.DOTALL)
                    if match_list:
                        try:
                            parsed_json = json.loads(match_list.group(0))
                        except Exception:
                            pass

        patches: list[dict[str, Any]] = []
        analysis: list[dict[str, Any]] = []

        if isinstance(parsed_json, dict):
            analysis = [a for a in parsed_json.get("analysis", []) if isinstance(a, dict)]
            raw_patches = parsed_json.get("patches", [])
            if isinstance(raw_patches, list):
                patches = [p for p in raw_patches if isinstance(p, dict)]
            elif isinstance(raw_patches, dict):
                patches = [raw_patches]
        elif isinstance(parsed_json, list):
            patches = [p for p in parsed_json if isinstance(p, dict)]

        repaired_data, applied_patches = apply_surgical_patches(
            current_trajectory, indexed_calls, patches
        )
        # Success if valid JSON parsed (even if patches is empty due to SPEC_ERROR verdict)
        success = parsed_json is not None

        if not success:
            repaired_data = current_trajectory

        return RepairedBFCLTrajectory(
            repaired_result=repaired_data,
            raw_response=response,
            model=self.model,
            success=success,
            feedback_applied=property_feedback,
            patches=applied_patches,
            analysis=analysis,
            category_classification=cat_dict,
        )
