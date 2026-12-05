"""BFCL category classification agent to sort multi-turn tasks into official benchmark categories."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

from agents.bfcl_repair_agent import format_property_feedback, index_trajectory_calls
from agents.common import extract_code_block, load_prompt, normalize_whitespace
from llm.client import ChatMessage


VALID_CATEGORIES = {
    "multi_turn_miss_func",
    "multi_turn_miss_param",
    "multi_turn_long_context",
    "multi_turn_base",
}


@dataclass
class BFCLCategoryClassification:
    category: str
    confidence: str
    reasoning: str
    category_guidelines: str
    raw_response: str


class BFCLCategoryAgent:
    def __init__(self, *, client: Any, model: str) -> None:
        self.client = client
        self.model = model

    def classify(
        self,
        *,
        task_description: str,
        tool_schemas: list[dict[str, Any]],
        current_trajectory: list[Any],
        property_report: dict[str, Any],
    ) -> BFCLCategoryClassification:
        property_feedback = format_property_feedback(property_report)
        _, indexed_calls_str = index_trajectory_calls(current_trajectory)

        prompt_template = load_prompt("bfcl_category_prompt.txt")
        prompt = prompt_template.format(
            task_description=task_description,
            tool_schemas=json.dumps(tool_schemas, indent=2),
            indexed_calls=indexed_calls_str,
            property_feedback=property_feedback,
        )

        response = self.client.chat(
            messages=[
                ChatMessage(
                    role="system",
                    content=(
                        "You are an expert diagnostic classifier for the Berkeley Function Calling Leaderboard (BFCL). "
                        "Classify tasks strictly into one of the 4 BFCL categories: "
                        "multi_turn_miss_func, multi_turn_miss_param, multi_turn_long_context, multi_turn_base. "
                        "Output ONLY valid JSON."
                    ),
                ),
                ChatMessage(role="user", content=prompt),
            ],
            model=self.model,
            temperature=0.0,
            max_tokens=2048,
        )

        raw_text = normalize_whitespace(extract_code_block(response))
        cleaned_text = re.sub(r"^```(?:json)?\s*", "", raw_text.strip(), flags=re.IGNORECASE)
        cleaned_text = re.sub(r"\s*```$", "", cleaned_text.strip())

        parsed_json: dict[str, Any] = {}
        try:
            parsed_json = json.loads(cleaned_text)
        except Exception:
            # Fallback regex search for JSON object with "category"
            match = re.search(r"\{\s*\"category\".*\}\s*$", cleaned_text, re.DOTALL)
            if match:
                try:
                    parsed_json = json.loads(match.group(0))
                except Exception:
                    pass
            if not parsed_json:
                match_any = re.search(r"\{.*\}", cleaned_text, re.DOTALL)
                if match_any:
                    try:
                        parsed_json = json.loads(match_any.group(0))
                    except Exception:
                        pass

        raw_cat = str(parsed_json.get("category", "")).lower().strip()
        matched_category = "multi_turn_base"
        for vc in VALID_CATEGORIES:
            if vc in raw_cat:
                matched_category = vc
                break

        confidence = str(parsed_json.get("confidence", "MEDIUM")).upper()
        reasoning = str(parsed_json.get("reasoning", "Classified based on tool schemas and dialogue turns."))
        guidelines = str(parsed_json.get("category_guidelines", ""))

        if not guidelines:
            if matched_category == "multi_turn_miss_func":
                guidelines = (
                    "Strictly verify that every tool called exists in the provided tool schemas. "
                    "If the user requested an action for which no tool is provided, DO NOT call any tool "
                    "or hallucinate nonexistent functions."
                )
            elif matched_category == "multi_turn_miss_param":
                guidelines = (
                    "Strictly verify that all required arguments were explicitly provided by the user. "
                    "DO NOT fabricate or guess unstated parameters."
                )
            elif matched_category == "multi_turn_long_context":
                guidelines = (
                    "Carefully track identifiers, files, and return states from earlier turns. "
                    "Ensure calls maintain consistency across the entire conversation history."
                )
            else:
                guidelines = (
                    "Follow user requests sequentially with strict fidelity to tool schemas and explicit user arguments."
                )

        return BFCLCategoryClassification(
            category=matched_category,
            confidence=confidence,
            reasoning=reasoning,
            category_guidelines=guidelines,
            raw_response=response,
        )
