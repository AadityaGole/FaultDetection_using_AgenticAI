"""Single-line terminal progress display with elapsed time and ETA."""

from __future__ import annotations

import sys
import shutil
import time
from typing import Callable, TextIO


def format_duration(seconds: float) -> str:
    total_seconds = max(0, int(seconds))
    minutes, seconds_part = divmod(total_seconds, 60)
    hours, minutes = divmod(minutes, 60)
    if hours:
        return f"{hours:d}:{minutes:02d}:{seconds_part:02d}"
    return f"{minutes:02d}:{seconds_part:02d}"


class TerminalProgress:
    def __init__(
        self,
        *,
        total: int,
        label: str = "",
        stream: TextIO | None = None,
        clock: Callable[[], float] = time.monotonic,
        terminal_width: int | None = None,
    ) -> None:
        self.total = total
        self.label = label
        self.stream = stream or sys.stdout
        self.clock = clock
        self.terminal_width = terminal_width or shutil.get_terminal_size((100, 24)).columns
        self.started_at = clock()
        self.completed = 0
        self.request_count = 0
        self.completed_task_durations: list[float] = []
        self.current_task = ""
        self.current_task_started_at: float | None = None
        self.current_task_prior_elapsed = 0.0
        self.current_task_requests = 0
        self._last_line_length = 0

    def begin_task(self, task_id: str, *, prior_elapsed_seconds: float = 0.0) -> None:
        self.current_task = task_id
        self.current_task_started_at = self.clock()
        self.current_task_prior_elapsed = max(0.0, prior_elapsed_seconds)
        self.current_task_requests = 0
        self._render()

    def set_label(self, label: str) -> None:
        self.label = label

    def record_request(self) -> None:
        self.request_count += 1
        self.current_task_requests += 1
        self._render()

    def finish_task(
        self,
        *,
        reused: bool,
        duration_seconds: float | None = None,
    ) -> None:
        if not reused:
            self.completed_task_durations.append(
                max(
                    0.0,
                    duration_seconds
                    if duration_seconds is not None
                    else (
                        self.clock() - self.current_task_started_at
                        if self.current_task_started_at is not None
                        else 0.0
                    ),
                )
            )
        self.completed += 1
        self.current_task = ""
        self.current_task_started_at = None
        self.current_task_prior_elapsed = 0.0
        self.current_task_requests = 0
        self._render()

    def finish_category(self, result: str = "") -> None:
        self._render(result=result)
        self.stream.write("\n")
        self.stream.flush()
        self._last_line_length = 0

    def _render(self, *, result: str = "") -> None:
        elapsed = max(0.0, self.clock() - self.started_at)
        percent = (self.completed / self.total * 100.0) if self.total else 100.0
        remaining = max(0, self.total - self.completed)
        active_elapsed = (
            self.current_task_prior_elapsed
            + max(0.0, self.clock() - self.current_task_started_at)
            if self.current_task_started_at is not None
            else 0.0
        )
        if remaining == 0:
            eta = format_duration(0)
        elif self.completed_task_durations:
            average_task = sum(self.completed_task_durations) / len(
                self.completed_task_durations
            )
            remaining_after_current = max(0.0, average_task - active_elapsed)
            eta = format_duration(
                average_task * max(0, remaining - 1) + remaining_after_current
            )
        else:
            eta = "estimating"

        bar_width = 12
        filled = round(bar_width * self.completed / self.total) if self.total else bar_width
        bar = "#" * filled + "-" * (bar_width - filled)
        line = (
            f"{self.label} [{bar}] {self.completed}/{self.total} "
            f"{percent:.0f}% | ETA {eta} | elapsed {format_duration(elapsed)} "
            f"| calls {self.request_count}"
        )
        if self.current_task:
            line += f" | {self.current_task}"
        if result:
            line += f" | {result}"

        max_line_length = max(20, self.terminal_width - 1)
        if len(line) > max_line_length:
            line = line[:max_line_length - 3] + "..."
        padding = " " * max(0, self._last_line_length - len(line))
        self.stream.write(f"\r{line}{padding}")
        self.stream.flush()
        self._last_line_length = len(line)
