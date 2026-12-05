"""Launch the isolated official BFCL runner while forwarding live progress."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from typing import Sequence


def run_bfcl_pipeline(
    *,
    categories: Sequence[str],
    limit: int | None,
    model: str,
    python_executable: str | None,
    output_dir: Path,
    api_key: str,
    base_url: str,
    resume: bool,
    formal_spec_model: str,
    property_test_model: str,
    test_timeout_seconds: int,
    enable_repair: bool = False,
    repair_model: str | None = None,
) -> None:
    if not api_key:
        raise RuntimeError("KILO_API_KEY or OPENAI_API_KEY is required to run BFCL.")
    interpreter = python_executable or os.environ.get("BFCL_PYTHON") or sys.executable
    runner = Path(__file__).with_name("bfcl_pipeline_runner.py")
    command = [
        interpreter,
        str(runner),
        "--categories",
        *categories,
        "--model",
        model,
        "--output-dir",
        str(output_dir.resolve()),
        "--formal-spec-model",
        formal_spec_model,
        "--property-test-model",
        property_test_model,
        "--test-python",
        sys.executable,
        "--test-timeout-seconds",
        str(test_timeout_seconds),
    ]
    if limit is not None:
        command.extend(["--limit", str(limit)])
    if resume:
        command.append("--resume")
    if enable_repair:
        command.append("--enable-repair")
    if repair_model:
        command.extend(["--repair-model", repair_model])

    environment = os.environ.copy()
    environment["OPENAI_API_KEY"] = api_key
    if base_url:
        environment["OPENAI_BASE_URL"] = base_url
    environment["PYTHONUNBUFFERED"] = "1"
    completed = subprocess.run(command, check=False, env=environment)
    if completed.returncode == 75:
        raise SystemExit(75) from None
    if completed.returncode:
        raise RuntimeError(
            f"BFCL runner exited with code {completed.returncode}. "
            "Inspect its progress output and resume with --resume."
        )
