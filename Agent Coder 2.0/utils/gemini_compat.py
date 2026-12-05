"""Helpers for Gemini's OpenAI-compatible request format."""

from __future__ import annotations

from copy import deepcopy
from typing import Any


def gemini_compatible_tools(tools: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Remove BFCL-only function response schemas before sending tools to Gemini."""
    compatible_tools = deepcopy(tools)
    for tool in compatible_tools:
        function = tool.get("function")
        if isinstance(function, dict):
            function.pop("response", None)
    return compatible_tools
