"""Plans behavior-focused test cases before candidate code is generated."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from agents.common import load_prompt
from llm.client import ChatMessage


@dataclass
class PlannedTestCases:
    plan: str
    raw_response: str
    model: str


class PreCodeTestPlanner:
    def __init__(self, *, client, model: str) -> None:
        self.client = client
        self.model = model

    def plan(self, problem: Any, requirements_summary: str) -> PlannedTestCases:
        task_text = getattr(problem, "text", getattr(problem, "prompt", str(problem)))
        response = self.client.chat(
            messages=[
                ChatMessage(
                    role="system",
                    content="You are a test designer. Identify observable behaviors before implementation.",
                ),
                ChatMessage(
                    role="user",
                    content=load_prompt("test_case_plan_prompt.txt").format(
                        task_text=task_text,
                        entry_point=getattr(problem, "entry_point", None) or "solution",
                        requirements_summary=requirements_summary,
                    ),
                ),
            ],
            model=self.model,
            temperature=0.2,
            max_tokens=2048,
        )
        if not response.strip():
            raise ValueError("The pre-code test-case planner returned an empty response.")
        return PlannedTestCases(plan=response.strip(), raw_response=response, model=self.model)
