"""Generate deterministic pytest properties for BFCL tool-call trajectories."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from agents.common import extract_code_block, load_prompt, normalize_whitespace
from llm.client import ChatMessage


@dataclass
class GeneratedBFCLPropertyTests:
    code: str
    raw_response: str
    model: str


class BFCLPropertyTestAgent:
    def __init__(self, *, client, model: str) -> None:
        self.client = client
        self.model = model

    def generate(
        self,
        *,
        task_text: str,
        formal_spec: dict[str, Any],
    ) -> GeneratedBFCLPropertyTests:
        prompt = load_prompt("bfcl_property_test_prompt.txt").format(
            task_text=task_text,
            formal_spec=formal_spec,
        )
        response = self.client.chat(
            messages=[
                ChatMessage(
                    role="system",
                    content=(
                        "You write deterministic pytest property checks for "
                        "BFCL tool-call traces. Never use Hypothesis."
                    ),
                ),
                ChatMessage(role="user", content=prompt),
            ],
            model=self.model,
            temperature=0.2,
            max_tokens=4096,
        )
        return GeneratedBFCLPropertyTests(
            code=normalize_whitespace(extract_code_block(response)),
            raw_response=response,
            model=self.model,
        )
