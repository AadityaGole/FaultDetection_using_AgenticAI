"""Deterministic structural validator for BFCL multi-turn tool calling trajectories.

Enforces structural validity at inference time WITHOUT using any ground truth or LLM:
1. Turn count matches user question turns.
2. No unexpected empty turns (determined from conversation intent and schema availability).
3. Every tool invoked exists in the schemas available or standard environment API classes.
4. Schema compliance: required parameters present, types match, enums valid.
"""

from __future__ import annotations
import json
import re
from typing import Any

# Standard tools provided across BFCL multi-turn simulation classes
# (GorillaFileSystem, TwitterAPI, MessageAPI, MathAPI)
STANDARD_BFCL_TOOLS = {
    # GorillaFileSystem
    "cat", "cd", "cp", "diff", "du", "echo", "find", "grep", "ls", "mkdir", "mv",
    "pwd", "rm", "rmdir", "sort", "tail", "touch", "wc",
    # TwitterAPI
    "authenticate_twitter", "comment", "follow_user", "get_tweet", "get_tweet_comments",
    "get_user_stats", "get_user_tweets", "list_all_following", "mention", "post_tweet",
    "posting_get_login_status", "retweet", "search_tweets", "unfollow_user",
    # MessageAPI
    "send_message", "get_message", "list_messages", "delete_message", "get_unread_messages",
    # MathAPI
    "add", "subtract", "multiply", "divide", "power", "sqrt", "log", "factorial"
}

ACTION_VERB_PATTERNS = [
    r"\b(find|search|locate|look\s+for)\b",
    r"\b(list|show|display|view|ls|dir)\b",
    r"\b(create|make|mkdir|touch)\b",
    r"\b(move|mv|rename)\b",
    r"\b(copy|cp|duplicate)\b",
    r"\b(delete|remove|rm|rmdir)\b",
    r"\b(read|open|cat|tail|head)\b",
    r"\b(grep|filter|search\s+inside)\b",
    r"\b(sort|order)\b",
    r"\b(diff|compare)\b",
    r"\b(post|tweet|publish|tweet_post)\b",
    r"\b(send|message|email|notify)\b",
    r"\b(echo|write|append)\b",
    r"\b(calculate|math|compute|solve)\b",
]

CONVERSATIONAL_PATTERNS = [
    r"^(hi|hello|hey|good\s+morning|good\s+afternoon)\b",
    r"^(thanks|thank\s+you|appreciate\s+it)\b",
    r"^(got\s+it|understood|i\s+see|okay|ok|sure|no\s+problem)\b",
    r"^(goodbye|bye|have\s+a\s+good\s+day)\b",
]

def is_conversational_turn(text: str) -> bool:
    clean = text.strip().lower()
    for pat in CONVERSATIONAL_PATTERNS:
        if re.search(pat, clean):
            has_action = any(re.search(v_pat, clean) for v_pat in ACTION_VERB_PATTERNS)
            if not has_action:
                return True
    return False

def user_requests_action(text: str) -> bool:
    clean = text.strip().lower()
    return any(re.search(pat, clean) for pat in ACTION_VERB_PATTERNS)

def validate_trajectory_structure(
    task_id: str,
    question_turns: list[Any],
    tool_schemas: list[dict[str, Any]] | None,
    trajectory: list[Any] | None,
) -> list[dict[str, Any]]:
    """Validate a multi-turn trajectory deterministically.
    
    Returns:
        list of findings: [{
            "task_id": str,
            "turn_index": int | None,
            "call_index": int | None,
            "check": str,
            "message": str
        }]
    """
    findings: list[dict[str, Any]] = []
    num_user_turns = len(question_turns)
    
    if not isinstance(trajectory, list):
        findings.append({
            "task_id": task_id,
            "turn_index": None,
            "call_index": None,
            "check": "turn_count",
            "message": f"Trajectory is not a list (got {type(trajectory).__name__})"
        })
        return findings

    num_gen_turns = len(trajectory)

    # Rule 1: Turn count matches user question turns
    if num_gen_turns != num_user_turns:
        findings.append({
            "task_id": task_id,
            "turn_index": None,
            "call_index": None,
            "check": "turn_count",
            "message": f"Trajectory turn count ({num_gen_turns}) does not match expected user turns ({num_user_turns})"
        })

    # Build schema lookup
    schema_map: dict[str, dict[str, Any]] = {}
    if isinstance(tool_schemas, list):
        for s in tool_schemas:
            if isinstance(s, dict) and "name" in s:
                schema_map[s["name"]] = s

    # Allowed tools = tools declared in schema + tools from standard simulation environment
    allowed_tools = set(schema_map.keys()) | STANDARD_BFCL_TOOLS

    max_turns = min(num_user_turns, num_gen_turns)
    for t_idx in range(max_turns):
        t_obj = trajectory[t_idx]
        user_turn_obj = question_turns[t_idx]

        user_text = ""
        if isinstance(user_turn_obj, list) and len(user_turn_obj) > 0:
            user_text = user_turn_obj[0].get("content", "")
        elif isinstance(user_turn_obj, dict):
            user_text = user_turn_obj.get("content", "")

        calls_in_turn: list[tuple[str, dict[str, Any]]] = []
        if isinstance(t_obj, list):
            for step in t_obj:
                if isinstance(step, list):
                    for call_obj in step:
                        if isinstance(call_obj, dict):
                            for k, v in call_obj.items():
                                args = v
                                if isinstance(v, str):
                                    try:
                                        args = json.loads(v)
                                    except Exception:
                                        args = {"_raw": v}
                                calls_in_turn.append((k, args if isinstance(args, dict) else {"_val": args}))
                elif isinstance(step, dict):
                    for k, v in step.items():
                        args = v
                        if isinstance(v, str):
                            try:
                                args = json.loads(v)
                            except Exception:
                                args = {"_raw": v}
                        calls_in_turn.append((k, args if isinstance(args, dict) else {"_val": args}))

        # Rule 2: No unexpected empty turn
        if len(calls_in_turn) == 0:
            is_conversational = is_conversational_turn(user_text)
            requests_action = user_requests_action(user_text)
            
            # An empty turn is flagged ONLY if:
            # 1. User explicitly requested an action
            # 2. It is not a purely conversational turn
            # 3. Applicable tools are available in the system
            if requests_action and not is_conversational and len(allowed_tools) > 0:
                findings.append({
                    "task_id": task_id,
                    "turn_index": t_idx,
                    "call_index": None,
                    "check": "no_unexpected_empty_turn",
                    "message": f"Turn {t_idx} produced 0 function calls despite actionable user prompt: '{user_text[:60]}...'"
                })

        # Rule 3 & 4: Tool names, required parameters, types, enum values
        for c_idx, (tool_name, arguments) in enumerate(calls_in_turn):
            # Rule 3: Tool exists in schema or standard environment tools
            if tool_name not in allowed_tools:
                findings.append({
                    "task_id": task_id,
                    "turn_index": t_idx,
                    "call_index": c_idx,
                    "check": "valid_tool_name",
                    "message": f"Tool '{tool_name}' in Turn {t_idx} Call #{c_idx} does not exist in available schemas"
                })
                continue

            # If tool is in schema_map, validate arguments
            if tool_name in schema_map:
                tool_def = schema_map[tool_name]
                params_def = tool_def.get("parameters", {})
                properties = params_def.get("properties", {})
                required_params = params_def.get("required", [])

                # Required params
                for req in required_params:
                    if req not in arguments:
                        findings.append({
                            "task_id": task_id,
                            "turn_index": t_idx,
                            "call_index": c_idx,
                            "check": "schema_required_param",
                            "message": f"Tool '{tool_name}' missing required parameter '{req}'"
                        })

                # Parameter types and enum
                for p_name, p_val in arguments.items():
                    if p_name.startswith("_"):
                        continue
                    if p_name in properties:
                        p_spec = properties[p_name]
                        p_type = p_spec.get("type")

                        if p_type in ("integer", "int"):
                            if not isinstance(p_val, int) or isinstance(p_val, bool):
                                findings.append({
                                    "task_id": task_id,
                                    "turn_index": t_idx,
                                    "call_index": c_idx,
                                    "check": "schema_param_type",
                                    "message": f"Parameter '{p_name}' in '{tool_name}' expected integer, got {type(p_val).__name__}"
                                })
                        elif p_type in ("string", "str"):
                            if not isinstance(p_val, str):
                                findings.append({
                                    "task_id": task_id,
                                    "turn_index": t_idx,
                                    "call_index": c_idx,
                                    "check": "schema_param_type",
                                    "message": f"Parameter '{p_name}' in '{tool_name}' expected string, got {type(p_val).__name__}"
                                })
                        elif p_type in ("boolean", "bool"):
                            if not isinstance(p_val, bool):
                                findings.append({
                                    "task_id": task_id,
                                    "turn_index": t_idx,
                                    "call_index": c_idx,
                                    "check": "schema_param_type",
                                    "message": f"Parameter '{p_name}' in '{tool_name}' expected boolean, got {type(p_val).__name__}"
                                })
                        elif p_type in ("array", "list"):
                            if not isinstance(p_val, list):
                                findings.append({
                                    "task_id": task_id,
                                    "turn_index": t_idx,
                                    "call_index": c_idx,
                                    "check": "schema_param_type",
                                    "message": f"Parameter '{p_name}' in '{tool_name}' expected array, got {type(p_val).__name__}"
                                })

                        if "enum" in p_spec:
                            allowed_enum = p_spec["enum"]
                            if p_val not in allowed_enum:
                                findings.append({
                                    "task_id": task_id,
                                    "turn_index": t_idx,
                                    "call_index": c_idx,
                                    "check": "schema_param_enum",
                                    "message": f"Parameter '{p_name}' in '{tool_name}' value '{p_val}' not in allowed enum {allowed_enum}"
                                })

    return findings
