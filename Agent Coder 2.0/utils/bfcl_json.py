"""JSON conversion for BFCL evaluator results."""

from __future__ import annotations

from typing import Any


def json_safe_bfcl_value(value: Any) -> Any:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, dict):
        return {
            str(key): json_safe_bfcl_value(item)
            for key, item in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [json_safe_bfcl_value(item) for item in value]
    if isinstance(value, (set, frozenset)):
        items = [json_safe_bfcl_value(item) for item in value]
        try:
            return sorted(items)
        except TypeError:
            return items

    module = type(value).__module__
    type_name = type(value).__name__
    if module.endswith(".gorilla_file_system") and type_name == "Directory":
        return {
            "type": "Directory",
            "name": getattr(value, "name", str(value)),
            "contents": json_safe_bfcl_value(getattr(value, "contents", {})),
        }
    if module.endswith(".gorilla_file_system") and type_name == "File":
        return {
            "type": "File",
            "name": getattr(value, "name", str(value)),
            "content": getattr(value, "content", ""),
        }
    if hasattr(value, "__dict__"):
        try:
            return json_safe_bfcl_value(vars(value))
        except Exception:
            pass
    return str(value)
