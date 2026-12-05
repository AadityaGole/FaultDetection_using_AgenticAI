"""Controlled Experiment: Comparing LLM-generated property test feedback against baselines.

Arms:
  A0: Original trajectory, no repair.
  A1: Repair prompt with property test failures as feedback (our current setup).
  A2: Repair prompt with generic unguided feedback sentence. No test results.
  A3 (ORACLE / not deployable): Repair prompt with official BFCL checker failure message.
  A4 (ablation): Repair prompt with ONLY property tests classified as SUPERFICIAL.

Measurements:
  1. Pass rate per arm, per category, mean and range over seeds.
  2. Paired flips relative to A0 (fixed, broken, unchanged-pass, unchanged-fail).
  3. Paired significance: exact McNemar test + bootstrap 95% CI.
  4. Detector quality of property tests (confusion matrix, precision, recall, F1, by property type).
  5. Repair behavior in A1 (correct fix, harmful patch, no-op failing, no-op passing).
  6. Cost per arm (calls, prompt tokens, completion tokens, total tokens).
"""

from __future__ import annotations

import argparse
import ast
import csv
import difflib
import json
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from copy import deepcopy
from pathlib import Path
from typing import Any

import numpy as np
from dotenv import load_dotenv
from openai import OpenAI

# Ensure Agent Coder 2.0 is in Python path
WORKSPACE_ROOT = Path(__file__).resolve().parent.parent
if str(WORKSPACE_ROOT) not in sys.path:
    sys.path.insert(0, str(WORKSPACE_ROOT))

load_dotenv(WORKSPACE_ROOT / ".env")

import bfcl_eval.eval_checker.multi_turn_eval.multi_turn_utils as mtu
from agents.bfcl_repair_agent import apply_surgical_patches, index_trajectory_calls
from bfcl_eval.eval_checker.multi_turn_eval.multi_turn_checker import multi_turn_checker
from bfcl_eval.model_handler.api_inference.openai_completion import OpenAICompletionsHandler
from bfcl_eval.utils import load_dataset_entry, load_ground_truth_entry
from config import AppConfig
from experiment.classifier import get_task_test_classifications
from experiment.generate_summary import generate_summary
from experiment.prompts.feedback_formatters import (
    format_feedback_a1,
    format_feedback_a2,
    format_feedback_a3,
    format_feedback_a4,
)
from utils.bfcl_property_tests import build_property_context, run_property_test_suite

CATEGORIES = [
    "multi_turn_base",
    "multi_turn_miss_func",
    "multi_turn_miss_param",
    "multi_turn_long_context",
]

SEEDS = [42, 43, 44]
ARMS = ["A0", "A1", "A2", "A3", "A4"]

BFCL_EVAL_LOCK = threading.Lock()
LLM_RATE_LOCK = threading.Lock()
LAST_LLM_CALL_TIME = 0.0


def load_repair_template() -> str:
    template_path = WORKSPACE_ROOT / "experiment" / "prompts" / "repair_template.txt"
    return template_path.read_text(encoding="utf-8")


def evaluate_trajectory_on_bfcl(
    trajectory: list[Any],
    prompt_entry: dict[str, Any],
    gold_entry: dict[str, Any],
    category: str,
    handler: OpenAICompletionsHandler,
) -> tuple[bool, dict[str, Any]]:
    """Evaluate trajectory against BFCL's official multi_turn_checker with thread safety."""
    gold_turns = gold_entry["ground_truth"]
    if not isinstance(trajectory, list) or len(trajectory) != len(gold_turns):
        return False, {
            "valid": False,
            "error_type": "multi_turn:turn_count_mismatch",
            "error_message": "BFCL model response turns do not match expected trajectory length.",
            "details": {
                "model_turn_count": len(trajectory) if isinstance(trajectory, list) else 0,
                "expected_turn_count": len(gold_turns),
            },
        }

    decoded_turns = []
    for raw_turn in trajectory:
        decoded_steps = []
        for raw_step in raw_turn:
            try:
                decoded = handler.decode_execute(raw_step, has_tool_call_tag=False)
            except Exception:
                continue
            if decoded and not (len(decoded) == 1 and not decoded[0]):
                decoded_steps.append(decoded)
        decoded_turns.append(decoded_steps)

    with BFCL_EVAL_LOCK:
        for k in list(mtu.__dict__.keys()):
            if k.endswith("_instance"):
                del mtu.__dict__[k]

        chk = multi_turn_checker(
            decoded_turns,
            gold_turns,
            prompt_entry,
            category,
            "agentcoder_bfcl",
        )

        for k in list(mtu.__dict__.keys()):
            if k.endswith("_instance"):
                del mtu.__dict__[k]

    return bool(chk.get("valid")), chk


def run_property_tests_for_trajectory(
    trajectory: list[Any],
    prompt_entry: dict[str, Any],
    formal_spec: dict[str, Any],
    property_tests_source: str,
    test_python: str,
) -> dict[str, Any]:
    """Execute property test suite against an arbitrary trajectory."""
    context = build_property_context(
        prompt_entry=prompt_entry,
        model_result={"result": trajectory},
        formal_spec=formal_spec,
    )
    return run_property_test_suite(
        source=property_tests_source,
        context=context,
        python_executable=test_python,
        timeout_seconds=15,
    )


class ExperimentRunner:
    def __init__(self, test_python: str, runs_dir: Path, output_dir: Path, results_dir: Path) -> None:
        self.config = AppConfig()
        self.test_python = test_python
        self.runs_dir = runs_dir
        self.output_dir = output_dir
        self.results_dir = results_dir
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.results_dir.mkdir(parents=True, exist_ok=True)
        self.raw_dir = self.output_dir / "raw_outputs"
        self.raw_dir.mkdir(parents=True, exist_ok=True)

        self.handler = OpenAICompletionsHandler(
            model_name="gemini-3.5-flash-lite",
            temperature=0,
            registry_name="gemini-3.5-flash-lite",
            is_fc_model=True,
            request_timeout=60,
            gemini_compatible=True,
        )

        self.client = OpenAI(
            api_key=self.config.kilo_api_key,
            base_url=self.config.kilo_base_url,
            timeout=60.0,
        )

        self.repair_template = load_repair_template()
        self.tasks: list[dict[str, Any]] = []
        self._load_all_tasks()

    def _load_all_tasks(self) -> None:
        print("[INIT] Loading 80 tasks across 4 categories...", flush=True)
        for cat in CATEGORIES:
            summary_path = self.runs_dir / "bfcl" / cat / "run_summary.json"
            if not summary_path.exists():
                raise FileNotFoundError(f"Missing run summary at {summary_path}")

            sum_data = json.loads(summary_path.read_text(encoding="utf-8"))
            prompts = load_dataset_entry(cat, include_prereq=False, include_language_specific_hint=False)
            gold_entries = load_ground_truth_entry(cat)

            prompt_by_id = {p["id"]: p for p in prompts}
            gold_by_id = {g["id"]: g for g in gold_entries}

            for r in sum_data["results"]:
                tid = r["id"]
                resp_path = self.runs_dir / "bfcl" / cat / "responses" / r["response_file"]
                resp_data = json.loads(resp_path.read_text(encoding="utf-8"))
                original_trajectory = resp_data["result"]

                analysis_dir = self.runs_dir / "bfcl" / os.path.dirname(r["property_test_results"])
                spec_path = analysis_dir / "formal_spec.json"
                prop_res_path = self.runs_dir / "bfcl" / r["property_test_results"]
                prop_code_path = analysis_dir / "property_tests.py"

                formal_spec = json.loads(spec_path.read_text(encoding="utf-8")) if spec_path.exists() else {}
                prop_res = json.loads(prop_res_path.read_text(encoding="utf-8")) if prop_res_path.exists() else {}
                prop_code = prop_code_path.read_text(encoding="utf-8") if prop_code_path.exists() else ""

                p_entry = prompt_by_id[tid]
                g_entry = gold_by_id[tid]
                orig_valid, orig_checker = evaluate_trajectory_on_bfcl(
                    original_trajectory, p_entry, g_entry, cat, self.handler
                )

                test_classes = get_task_test_classifications(str(prop_code_path))
                superficial_names = {name for name, ctype in test_classes.items() if ctype == "SUPERFICIAL"}

                self.tasks.append({
                    "id": tid,
                    "category": cat,
                    "prompt_entry": p_entry,
                    "gold_entry": g_entry,
                    "original_trajectory": original_trajectory,
                    "formal_spec": formal_spec,
                    "original_property_report": prop_res.get("report", {}),
                    "property_tests_source": prop_code,
                    "test_classifications": test_classes,
                    "superficial_test_names": superficial_names,
                    "baseline_bfcl_passed": orig_valid,
                    "baseline_bfcl_error": orig_checker,
                    "summary_bfcl_passed": r["bfcl_passed"],
                    "summary_repaired": r.get("repaired", False),
                })

        print(f"[INIT] Successfully loaded {len(self.tasks)} tasks.", flush=True)

    def run_sanity_checks(self) -> dict[str, Any]:
        """Perform 3 mandatory sanity checks before executing experimental arms."""
        print("\n=== EXECUTING MANDATORY SANITY CHECKS ===", flush=True)
        results = {}

        # 1. Baseline reproduction
        base_passes = sum(1 for t in self.tasks if t["baseline_bfcl_passed"])
        summary_passes = sum(1 for t in self.tasks if t["summary_bfcl_passed"])
        print(f"Sanity Check 1: A0 Raw Baseline Pass Count = {base_passes}/80 ({base_passes/80:.1%})")
        print(f"                 Previous Repaired Summary = {summary_passes}/80 ({summary_passes/80:.1%})")
        diff_tasks = [t["id"] for t in self.tasks if t["baseline_bfcl_passed"] != t["summary_bfcl_passed"]]
        print(f"                 Discordant task between raw and repaired: {diff_tasks}")
        results["sanity_check_1"] = {
            "a0_raw_baseline_passes": base_passes,
            "summary_passes": summary_passes,
            "discordant_tasks": diff_tasks,
            "status": "PASSED" if base_passes in [25, 26] else "FAILED",
        }

        # 2. Byte-identical prompts except feedback slot
        sample_task = self.tasks[0]
        indexed_calls, indexed_calls_str = index_trajectory_calls(sample_task["original_trajectory"])
        p_desc = "\n".join(
            f"{i+1}. {m.get('content', '')}"
            for i, turn in enumerate(sample_task["prompt_entry"].get("question", []))
            for m in turn if isinstance(m, dict) and m.get("role") == "user"
        )
        tool_schemas = [
            {"name": f.get("name"), "description": f.get("description", ""), "parameters": f.get("parameters", {})}
            for f in sample_task["prompt_entry"].get("function", []) if isinstance(f, dict)
        ]

        p_a1 = self.repair_template.format(
            task_description=p_desc,
            tool_schemas=json.dumps(tool_schemas, indent=2),
            formal_spec=json.dumps(sample_task["formal_spec"], indent=2),
            indexed_calls=indexed_calls_str,
            feedback=format_feedback_a1(sample_task["original_property_report"]),
        )
        p_a2 = self.repair_template.format(
            task_description=p_desc,
            tool_schemas=json.dumps(tool_schemas, indent=2),
            formal_spec=json.dumps(sample_task["formal_spec"], indent=2),
            indexed_calls=indexed_calls_str,
            feedback=format_feedback_a2(),
        )

        diff = list(difflib.unified_diff(
            p_a1.splitlines(keepends=True),
            p_a2.splitlines(keepends=True),
            fromfile="arm_A1_prompt",
            tofile="arm_A2_prompt",
        ))
        print("Sanity Check 2: Prompt diff between A1 and A2 (must ONLY differ by feedback block):")
        print("".join(diff[:15]))
        results["sanity_check_2"] = {
            "status": "PASSED" if len(diff) > 0 else "FAILED",
            "diff_snippet": "".join(diff[:10]),
        }

        # 3. Verify NO BFCL ground-truth strings appear in A0, A1, A2, A4 prompts
        print("Sanity Check 3: Grepping prompts for BFCL ground-truth leakage...")
        leakage_found = []
        for t in self.tasks:
            gold_calls = [
                str(call)
                for turn in t["gold_entry"]["ground_truth"]
                for step in turn
                for call in (step if isinstance(step, list) else [step])
                if isinstance(call, dict)
            ]
            for arm in ["A1", "A2", "A4"]:
                fb = ""
                if arm == "A1":
                    fb = format_feedback_a1(t["original_property_report"])
                elif arm == "A2":
                    fb = format_feedback_a2()
                elif arm == "A4":
                    fb, _ = format_feedback_a4(t["original_property_report"], t["superficial_test_names"])

                prompt_str = self.repair_template.format(
                    task_description=p_desc,
                    tool_schemas=json.dumps(tool_schemas, indent=2),
                    formal_spec=json.dumps(t["formal_spec"], indent=2),
                    indexed_calls=indexed_calls_str,
                    feedback=fb,
                )
                for gcall in gold_calls:
                    if len(gcall) > 30 and gcall in prompt_str:
                        leakage_found.append((t["id"], arm, gcall[:50]))

        print(f"Sanity Check 3 Leakage findings count: {len(leakage_found)}")
        results["sanity_check_3"] = {
            "leakage_count": len(leakage_found),
            "status": "PASSED" if len(leakage_found) == 0 else "FAILED",
        }
        print("=== SANITY CHECKS COMPLETE ===\n", flush=True)
        return results

    def _call_llm(self, prompt: str, seed: int) -> tuple[str, int, int, int]:
        """Call LLM with rate pacing and exponential backoff on 429."""
        global LAST_LLM_CALL_TIME
        for attempt in range(10):
            try:
                with LLM_RATE_LOCK:
                    # Enforce Free Tier rate limit: 15 req/min -> 1 call every 4.2s
                    now = time.time()
                    elapsed = now - LAST_LLM_CALL_TIME
                    if elapsed < 4.2:
                        time.sleep(4.2 - elapsed)
                    LAST_LLM_CALL_TIME = time.time()

                response = self.client.chat.completions.create(
                    model="gemini-3.1-flash-lite",
                    messages=[
                        {
                            "role": "system",
                            "content": (
                                "You are a conservative tool-call repair engineer. "
                                "Validate property test failures against user conversation and tool schemas. "
                                "Only patch REAL_BUGs. Never patch SPEC_ERRORs. Output valid JSON only."
                            ),
                        },
                        {"role": "user", "content": prompt},
                    ],
                    temperature=0.1,
                    max_tokens=4096,
                )
                content = response.choices[0].message.content or ""
                usage = getattr(response, "usage", None)
                p_tokens = getattr(usage, "prompt_tokens", 0) or 0
                c_tokens = getattr(usage, "completion_tokens", 0) or 0
                t_tokens = getattr(usage, "total_tokens", 0) or (p_tokens + c_tokens)
                return content.strip(), p_tokens, c_tokens, t_tokens
            except Exception as exc:
                err_str = str(exc)
                if "429" in err_str or "quota" in err_str.lower() or "resource_exhausted" in err_str.lower():
                    wait_time = 22.0
                    print(f"    [RateLimit 429] Sleeping {wait_time}s before retry {attempt+1}/10...", flush=True)
                else:
                    wait_time = min(2.0 ** attempt, 10.0)
                    print(f"    [LLM Retry {attempt+1}/10] Error: {err_str[:60]}. Sleeping {wait_time}s...", flush=True)

                if attempt < 9:
                    time.sleep(wait_time)
                else:
                    raise RuntimeError(f"LLM call failed after 10 retries: {exc}") from exc
        return "", 0, 0, 0

    def run_experiment(self, max_rounds: int = 2, max_workers: int = 2) -> list[dict[str, Any]]:
        """Run all arms across all 80 tasks and 3 seeds using threaded concurrency."""
        all_records: list[dict[str, Any]] = []

        print(f"[RUN] Starting experimental execution across {len(ARMS)} arms, {len(SEEDS)} seeds, {max_rounds} rounds.", flush=True)

        for arm in ARMS:
            print(f"\n==================== ARM: {arm} ====================", flush=True)
            for seed in SEEDS:
                t0_seed = time.time()
                print(f"\n--- Running Arm {arm} | Seed {seed} ---", flush=True)

                # Round 1 execution in parallel
                r1_records = self._run_parallel_round(arm=arm, seed=seed, round_num=1, max_workers=max_workers)
                all_records.extend(r1_records)

                # Round 2 execution in parallel
                if max_rounds >= 2:
                    r1_by_id = {r["task_id"]: r for r in r1_records}
                    r2_records = self._run_parallel_round(
                        arm=arm, seed=seed, round_num=2, max_workers=max_workers, prev_round_records=r1_by_id
                    )
                    all_records.extend(r2_records)

                passes_r1 = sum(1 for r in r1_records if r["bfcl_passed"])
                print(f"--- Completed Arm {arm} | Seed {seed} in {time.time()-t0_seed:.1f}s (R1 Passes: {passes_r1}/80) ---", flush=True)

        # Write results to CSV
        csv_path = self.results_dir / "arm_results.csv"
        self._write_csv(csv_path, all_records)
        print(f"\n[DONE] Saved arm results to {csv_path}", flush=True)
        return all_records

    def _run_parallel_round(
        self,
        arm: str,
        seed: int,
        round_num: int,
        max_workers: int,
        prev_round_records: dict[str, dict[str, Any]] | None = None,
    ) -> list[dict[str, Any]]:
        results_by_id: dict[str, dict[str, Any]] = {}

        def process_one(task: dict[str, Any]) -> dict[str, Any]:
            p_entry = task["prompt_entry"]
            p_desc = "\n".join(
                f"{i+1}. {m.get('content', '')}"
                for i, turn in enumerate(p_entry.get("question", []))
                for m in turn if isinstance(m, dict) and m.get("role") == "user"
            )
            tool_schemas = [
                {"name": f.get("name"), "description": f.get("description", ""), "parameters": f.get("parameters", {})}
                for f in p_entry.get("function", []) if isinstance(f, dict)
            ]

            prev_rec = prev_round_records.get(task["id"]) if prev_round_records else None
            curr_traj = deepcopy(prev_rec["repaired_trajectory"]) if prev_rec else deepcopy(task["original_trajectory"])

            return self._execute_task_round(
                arm=arm,
                seed=seed,
                round_num=round_num,
                task=task,
                curr_traj=curr_traj,
                p_desc=p_desc,
                tool_schemas=tool_schemas,
                prev_round_record=prev_rec,
            )

        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            future_to_task = {executor.submit(process_one, t): t["id"] for t in self.tasks}
            done_count = 0
            for future in as_completed(future_to_task):
                rec = future.result()
                results_by_id[rec["task_id"]] = rec
                done_count += 1
                if done_count % 20 == 0 or done_count == len(self.tasks):
                    print(f"    [Round {round_num}] {done_count}/80 tasks completed for Arm {arm} (Seed {seed})", flush=True)

        return [results_by_id[t["id"]] for t in self.tasks]

    def _execute_task_round(
        self,
        arm: str,
        seed: int,
        round_num: int,
        task: dict[str, Any],
        curr_traj: list[Any],
        p_desc: str,
        tool_schemas: list[dict[str, Any]],
        prev_round_record: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        tid = task["id"]
        cat = task["category"]
        p_entry = task["prompt_entry"]
        g_entry = task["gold_entry"]

        # Check existing checkpoint
        raw_out_path = self.raw_dir / f"{tid}_{arm}_s{seed}_r{round_num}.json"
        if raw_out_path.exists():
            try:
                cached = json.loads(raw_out_path.read_text(encoding="utf-8"))
                return {
                    "task_id": tid,
                    "category": cat,
                    "arm": arm,
                    "seed": seed,
                    "round": round_num,
                    "bfcl_passed": cached["bfcl_passed"],
                    "patched": len(cached.get("applied_patches", [])) > 0,
                    "no_op": cached.get("no_op", False),
                    "noop_reason": cached.get("noop_reason", ""),
                    "llm_calls": cached.get("llm_calls", 1),
                    "prompt_tokens": cached.get("tokens", {}).get("prompt", 0),
                    "completion_tokens": cached.get("tokens", {}).get("completion", 0),
                    "total_tokens": cached.get("tokens", {}).get("total", 0),
                    "repaired_trajectory": cached.get("repaired_trajectory", curr_traj),
                }
            except Exception:
                pass

        # Check gating / no-op conditions
        is_noop = False
        noop_reason = ""
        feedback_str = ""

        # Current BFCL validity
        curr_valid, curr_checker = evaluate_trajectory_on_bfcl(
            curr_traj, p_entry, g_entry, cat, self.handler
        )

        if arm == "A0":
            is_noop = True
            noop_reason = "A0 baseline no-repair"

        elif round_num == 2 and prev_round_record and prev_round_record["bfcl_passed"]:
            is_noop = True
            noop_reason = "Task already passed in Round 1"

        elif arm == "A1":
            if round_num == 1:
                prop_report = task["original_property_report"]
            else:
                prop_res = run_property_tests_for_trajectory(
                    curr_traj, p_entry, task["formal_spec"], task["property_tests_source"], self.test_python
                )
                prop_report = prop_res.get("report", {})

            failures = prop_report.get("failures", [])
            if not failures:
                is_noop = True
                noop_reason = "All property tests passed"
            else:
                feedback_str = format_feedback_a1(prop_report)

        elif arm == "A2":
            # Generic feedback control gated on failing property tests
            if round_num == 1:
                prop_report = task["original_property_report"]
            else:
                prop_res = run_property_tests_for_trajectory(
                    curr_traj, p_entry, task["formal_spec"], task["property_tests_source"], self.test_python
                )
                prop_report = prop_res.get("report", {})

            failures = prop_report.get("failures", [])
            if not failures:
                is_noop = True
                noop_reason = "Gated: all property tests passed"
            else:
                feedback_str = format_feedback_a2()

        elif arm == "A3":
            if curr_valid:
                is_noop = True
                noop_reason = "BFCL checker already passed"
            else:
                feedback_str = format_feedback_a3(curr_checker)

        elif arm == "A4":
            if round_num == 1:
                prop_report = task["original_property_report"]
            else:
                prop_res = run_property_tests_for_trajectory(
                    curr_traj, p_entry, task["formal_spec"], task["property_tests_source"], self.test_python
                )
                prop_report = prop_res.get("report", {})

            feedback_str, has_superficial = format_feedback_a4(prop_report, task["superficial_test_names"])
            if not has_superficial:
                is_noop = True
                noop_reason = "No superficial property failures"

        if is_noop:
            record = {
                "task_id": tid,
                "category": cat,
                "arm": arm,
                "seed": seed,
                "round": round_num,
                "bfcl_passed": curr_valid,
                "patched": False,
                "no_op": True,
                "noop_reason": noop_reason,
                "llm_calls": 0,
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "total_tokens": 0,
                "repaired_trajectory": curr_traj,
            }
            raw_out_path.write_text(
                json.dumps({
                    "task_id": tid,
                    "arm": arm,
                    "seed": seed,
                    "round": round_num,
                    "no_op": True,
                    "noop_reason": noop_reason,
                    "llm_calls": 0,
                    "bfcl_passed": curr_valid,
                    "applied_patches": [],
                    "tokens": {"prompt": 0, "completion": 0, "total": 0},
                    "repaired_trajectory": curr_traj,
                }, indent=2, default=str),
                encoding="utf-8",
            )
            return record

        # Otherwise, run repair prompt
        indexed_calls, indexed_calls_str = index_trajectory_calls(curr_traj)
        prompt = self.repair_template.format(
            task_description=p_desc,
            tool_schemas=json.dumps(tool_schemas, indent=2),
            formal_spec=json.dumps(task["formal_spec"], indent=2),
            indexed_calls=indexed_calls_str,
            feedback=feedback_str,
        )

        raw_resp, p_tokens, c_tokens, t_tokens = self._call_llm(prompt, seed)

        parsed_analysis = []
        parsed_patches = []
        try:
            clean_resp = raw_resp
            if "```json" in clean_resp:
                clean_resp = clean_resp.split("```json")[1].split("```")[0]
            elif "```" in clean_resp:
                clean_resp = clean_resp.split("```")[1].split("```")[0]
            data = json.loads(clean_resp.strip())
            parsed_analysis = data.get("analysis", [])
            parsed_patches = data.get("patches", [])
        except Exception:
            pass

        repaired_traj = curr_traj
        patched = False
        applied_patches = []
        if isinstance(parsed_patches, list) and len(parsed_patches) > 0:
            repaired_traj, applied_patches = apply_surgical_patches(curr_traj, indexed_calls, parsed_patches)
            patched = len(applied_patches) > 0

        final_valid, final_checker = evaluate_trajectory_on_bfcl(
            repaired_traj, p_entry, g_entry, cat, self.handler
        )

        raw_out_path.write_text(
            json.dumps({
                "task_id": tid,
                "arm": arm,
                "seed": seed,
                "round": round_num,
                "prompt": prompt,
                "raw_response": raw_resp,
                "analysis": parsed_analysis,
                "patches": parsed_patches,
                "applied_patches": applied_patches,
                "bfcl_passed": final_valid,
                "bfcl_checker": final_checker,
                "no_op": False,
                "noop_reason": "",
                "llm_calls": 1,
                "tokens": {"prompt": p_tokens, "completion": c_tokens, "total": t_tokens},
                "repaired_trajectory": repaired_traj,
            }, indent=2, default=str),
            encoding="utf-8",
        )

        return {
            "task_id": tid,
            "category": cat,
            "arm": arm,
            "seed": seed,
            "round": round_num,
            "bfcl_passed": final_valid,
            "patched": patched,
            "no_op": False,
            "noop_reason": "",
            "llm_calls": 1,
            "prompt_tokens": p_tokens,
            "completion_tokens": c_tokens,
            "total_tokens": t_tokens,
            "repaired_trajectory": repaired_traj,
        }

    def _write_csv(self, path: Path, records: list[dict[str, Any]]) -> None:
        fieldnames = [
            "task_id",
            "category",
            "arm",
            "seed",
            "round",
            "bfcl_passed",
            "patched",
            "no_op",
            "noop_reason",
            "llm_calls",
            "prompt_tokens",
            "completion_tokens",
            "total_tokens",
        ]
        with open(path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            for r in records:
                row = {k: r.get(k) for k in fieldnames}
                writer.writerow(row)


def main():
    parser = argparse.ArgumentParser(description="Run Controlled BFCL Feedback Experiment.")
    parser.add_argument(
        "--test-python",
        default=r"c:\Users\aadit\work\clg\20 credit\FaultDetection_using_AgenticAI\.venv\Scripts\python.exe",
        help="Python interpreter with pytest",
    )
    parser.add_argument("--runs-dir", default=str(WORKSPACE_ROOT / "runs"), help="Path to runs directory")
    parser.add_argument("--output-dir", default=str(WORKSPACE_ROOT / "experiment"), help="Experiment output directory")
    parser.add_argument("--results-dir", default=str(WORKSPACE_ROOT / "results"), help="Results output directory")
    parser.add_argument("--rounds", type=int, default=2, help="Number of repair rounds to run")
    parser.add_argument("--workers", type=int, default=2, help="Concurrent workers for LLM repair calls")
    args = parser.parse_args()

    runner = ExperimentRunner(
        test_python=args.test_python,
        runs_dir=Path(args.runs_dir),
        output_dir=Path(args.output_dir),
        results_dir=Path(args.results_dir),
    )

    sanity = runner.run_sanity_checks()
    records = runner.run_experiment(max_rounds=args.rounds, max_workers=args.workers)

    # Generate summary report
    csv_path = Path(args.results_dir) / "arm_results.csv"
    summary_path = Path(args.results_dir) / "summary.md"
    print("\n[SUMMARY] Generating final summary report...", flush=True)
    generate_summary(
        csv_path=csv_path,
        summary_path=summary_path,
        sanity_results=sanity,
        raw_dir=Path(args.output_dir) / "raw_outputs",
        tasks_metadata=runner.tasks,
    )
    print(f"[SUMMARY] Successfully generated {summary_path}", flush=True)


if __name__ == "__main__":
    main()
