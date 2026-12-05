"""Answer-free problem view passed to LLM-backed generation agents."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class GenerationProblem:
    task_id: str
    text: str
    entry_point: str | None = None
    lib: str | None = None
    libs: tuple[str, ...] = ()

    @property
    def prompt(self) -> str:
        return self.text

    def generation_view(self) -> dict[str, Any]:
        return {
            "task_id": self.task_id,
            "text": self.text,
            "entry_point": self.entry_point,
            "lib": self.lib,
            "libs": list(self.libs),
        }


def for_generation(problem: Any) -> GenerationProblem:
    """Copy only explicitly approved generation fields; fail closed otherwise."""
    view_factory = getattr(problem, "generation_view", None)
    if not callable(view_factory):
        raise TypeError(
            f"{type(problem).__name__} does not provide a generation_view()."
        )
    view = view_factory()
    if not isinstance(view, dict):
        raise TypeError(
            f"{type(problem).__name__}.generation_view() must return a dictionary."
        )

    text = view.get("text", view.get("prompt", view.get("instruct_prompt")))
    if not isinstance(text, str) or not text.strip():
        raise ValueError(
            f"{type(problem).__name__}.generation_view() has no usable task text."
        )

    entry_point = view.get("entry_point")
    lib = view.get("lib")
    libs = view.get("libs", ())
    if isinstance(libs, str):
        libs = (libs,)
    elif isinstance(libs, list):
        libs = tuple(str(item) for item in libs)
    elif isinstance(libs, tuple):
        libs = tuple(str(item) for item in libs)
    else:
        libs = ()

    return GenerationProblem(
        task_id="generation_task",
        text=text,
        entry_point=str(entry_point) if entry_point else None,
        lib=str(lib) if lib else None,
        libs=libs,
    )
