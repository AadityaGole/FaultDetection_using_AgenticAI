"""Ablation Experiment: Two-stage BFCL repair WITHOUT the 'no hallucinations' prompt rules.

Runs on a balanced subset of 16 tasks (8 A0-passed, 8 A0-failed) across all 4 BFCL
multi-turn categories, reusing the exact cached original trajectories, formal specs,
and property test results.

Compares three conditions side-by-side on the official BFCL multi_turn_checker:
  1. A0 Baseline (original unrepaired trajectory)
  2. Strict Prompt (cached two-stage run WITH 'no hallucinations' rules)
  3. Relaxed Prompt (two-stage run WITHOUT 'no hallucinations' rules)
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from openai import OpenAI

WORKSPACE_ROOT = Path(__file__).resolve().parent.parent
if str(WORKSPACE_ROOT) not in sys.path:
    sys.path.insert(0, str(WORKSPACE_ROOT))

load_dotenv(WORKSPACE_ROOT / ".env")

import bfcl_eval.eval_checker.multi_turn_eval.multi_turn_utils as mtu
from agents.bfcl_repair_agent import (
    apply_surgical_patches,
    format_property_feedback,
    index_trajectory_calls,
)
from agents.common import extract_code_block, normalize_whitespace
from bfcl_eval.eval_checker.multi_turn_eval.multi_turn_checker import multi_turn_checker
from bfcl_eval.model_handler.api_inference.openai_completion import OpenAICompletionsHandler
from bfcl_eval.utils import load_dataset_entry, load_ground_truth_entry
from config import AppConfig
from utils.bfcl_property_tests import build_property_context, run_property_test_suite

VALID_CATEGORIES = {
    "multi_turn_miss_func",
    "multi_turn_miss_param",
    "multi_turn_long_context",
    "multi_turn_base",
}

# Balanced 16-task subset (all 16 failed at least 1 property test so repair triggers):
#   8 passed A0 (5 broken in strict run + 3 stayed passing in strict run)
#   8 failed A0 (across all 4 categories)
SUBSET_TASKS: list[tuple[str, str, str]] = [
    # (category, task_id, a0_group)
    ("multi_turn_base", "multi_turn_base_1", "A0_PASSED"),
    ("multi_turn_long_context", "multi_turn_long_context_1", "A0_PASSED"),
    ("multi_turn_long_context", "multi_turn_long_context_17", "A0_PASSED"),
    ("multi_turn_miss_param", "multi_turn_miss_param_1", "A0_PASSED"),
    ("multi_turn_miss_param", "multi_turn_miss_param_11", "A0_PASSED"),
    ("multi_turn_miss_func", "multi_turn_miss_func_3", "A0_PASSED"),
    ("multi_turn_miss_func", "multi_turn_miss_func_7", "A0_PASSED"),
    ("multi_turn_miss_func", "multi_turn_miss_func_11", "A0_PASSED"),
    ("multi_turn_base", "multi_turn_base_10", "A0_FAILED"),
    ("multi_turn_long_context", "multi_turn_long_context_2", "A0_FAILED"),
    ("multi_turn_long_context", "multi_turn_long_context_4", "A0_FAILED"),
    ("multi_turn_miss_func", "multi_turn_miss_func_0", "A0_FAILED"),
    ("multi_turn_miss_func", "multi_turn_miss_func_4", "A0_FAILED"),
    ("multi_turn_miss_func", "multi_turn_miss_func_13", "A0_FAILED"),
    ("multi_turn_miss_param", "multi_turn_miss_param_3", "A0_FAILED"),
    ("multi_turn_miss_param", "multi_turn_miss_param_14", "A0_FAILED"),
]

MODEL_NAME = "gemini-3.1-flash-lite"
_LAST_CALL_TS = 0.0


def rate_limited_chat(
    client: OpenAI,
    *,
    system_prompt: str,
    user_prompt: str,
    temperature: float,
    max_tokens: int,
) -> tuple[str, int, int, int]:
    """Call OpenAI-compatible client with 4.2s free-tier pacing and retry backoff."""
    global _LAST_CALL_TS
    for attempt in range(10):
        try:
            elapsed = time.time() - _LAST_CALL_TS
            if elapsed < 4.2:
                time.sleep(4.2 - elapsed)
            _LAST_CALL_TS = time.time()

            resp = client.chat.completions.create(
                model=MODEL_NAME,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=temperature,
                max_tokens=max_tokens,
            )
            content = (resp.choices[0].message.content or "").strip()
            if not content:
                raise RuntimeError("Empty LLM response")
            usage = getattr(resp, "usage", None)
            p_tok = getattr(usage, "prompt_tokens", 0) or 0
            c_tok = getattr(usage, "completion_tokens", 0) or 0
            t_tok = getattr(usage, "total_tokens", 0) or (p_tok + c_tok)
            return content, p_tok, c_tok, t_tok
        except Exception as exc:
            err = str(exc)
            if "429" in err or "quota" in err.lower() or "resource_exhausted" in err.lower():
                wait_s = 22.0
            else:
                wait_s = min(2.0 ** attempt, 12.0)
            print(f"    [Retry {attempt + 1}/10] {err[:80]} -> sleeping {wait_s:.1f}s", flush=True)
            if attempt == 9:
                raise
            time.sleep(wait_s)
    return "", 0, 0, 0


def parse_json_payload(raw_response: str, key_hint: str) -> Any:
    raw_text = normalize_whitespace(extract_code_block(raw_response))
    cleaned = re.sub(r"^```(?:json)?\s*", "", raw_text.strip(), flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```$", "", cleaned.strip())
    try:
        return json.loads(cleaned)
    except Exception:
        pass
    match_hint = re.search(rf"\{{\s*\"{key_hint}\".*\}}\s*$", cleaned, re.DOTALL)
    if match_hint:
        try:
            return json.loads(match_hint.group(0))
        except Exception:
            pass
    match_obj = re.search(r"\{.*\}", cleaned, re.DOTALL)
    if match_obj:
        try:
            return json.loads(match_obj.group(0))
        except Exception:
            pass
    return None


def evaluate_bfcl(
    trajectory: list[Any],
    prompt_entry: dict[str, Any],
    gold_entry: dict[str, Any],
    category: str,
    handler: OpenAICompletionsHandler,
) -> tuple[bool, dict[str, Any] | None]:
    gold_turns = gold_entry["ground_truth"]
    if not isinstance(trajectory, list) or len(trajectory) != len(gold_turns):
        return False, {
            "error_type": "multi_turn:turn_count_mismatch",
            "error_message": "Turn count mismatch.",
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

    valid = bool(chk.get("valid"))
    return valid, None if valid else chk


def main() -> None:
    config = AppConfig()
    client = OpenAI(
        api_key=config.kilo_api_key,
        base_url=config.kilo_base_url,
        timeout=60.0,
    )
    handler = OpenAICompletionsHandler(
        model_name="gemini-3.5-flash-lite",
        temperature=0,
        registry_name="gemini-3.5-flash-lite",
        is_fc_model=True,
        request_timeout=60,
        gemini_compatible=True,
    )

    pytest_python = str((WORKSPACE_ROOT.parent / ".venv" / "Scripts" / "python.exe").resolve())
    cat_template = (WORKSPACE_ROOT / "experiment" / "prompts" / "bfcl_category_no_hallucination.txt").read_text(encoding="utf-8")
    rep_template = (WORKSPACE_ROOT / "experiment" / "prompts" / "bfcl_repair_no_hallucination.txt").read_text(encoding="utf-8")

    # Pre-load dataset entries and run summaries per category
    cache_by_cat: dict[str, dict[str, Any]] = {}
    for cat in VALID_CATEGORIES:
        summary_path = WORKSPACE_ROOT / "runs" / "bfcl" / cat / "run_summary.json"
        sum_data = json.loads(summary_path.read_text(encoding="utf-8"))
        prompts = load_dataset_entry(cat, include_prereq=False, include_language_specific_hint=False)
        golds = load_ground_truth_entry(cat)
        cache_by_cat[cat] = {
            "results_by_id": {r["id"]: r for r in sum_data["results"]},
            "prompts_by_id": {p["id"]: p for p in prompts},
            "golds_by_id": {g["id"]: g for g in golds},
        }

    out_dir = WORKSPACE_ROOT / "results" / "hallucination_ablation"
    out_dir.mkdir(parents=True, exist_ok=True)

    records: list[dict[str, Any]] = []
    print(f"Running No-Hallucination-Rule Ablation on {len(SUBSET_TASKS)} tasks using {MODEL_NAME}...", flush=True)

    for idx, (cat, tid, a0_group) in enumerate(SUBSET_TASKS, 1):
        cat_cache = cache_by_cat[cat]
        r_meta = cat_cache["results_by_id"][tid]
        prompt_entry = cat_cache["prompts_by_id"][tid]
        gold_entry = cat_cache["golds_by_id"][tid]

        resp_path = WORKSPACE_ROOT / "runs" / "bfcl" / cat / "responses" / r_meta["response_file"]
        orig_traj = json.loads(resp_path.read_text(encoding="utf-8"))["result"]

        analysis_dir = WORKSPACE_ROOT / "runs" / "bfcl" / os.path.dirname(r_meta["property_test_results"])
        formal_spec = json.loads((analysis_dir / "formal_spec.json").read_text(encoding="utf-8"))
        prop_report_json = json.loads((WORKSPACE_ROOT / "runs" / "bfcl" / r_meta["property_test_results"]).read_text(encoding="utf-8"))
        prop_report = prop_report_json.get("report", prop_report_json)
        prop_code = (analysis_dir / "property_tests.py").read_text(encoding="utf-8")

        # Strict run (cached)
        strict_cat_json = json.loads((analysis_dir / "category_classification.json").read_text(encoding="utf-8"))
        strict_rep_json = json.loads((analysis_dir / "repaired_response.json").read_text(encoding="utf-8"))
        strict_traj = strict_rep_json.get("repaired_result", orig_traj)

        a0_valid, a0_err = evaluate_bfcl(orig_traj, prompt_entry, gold_entry, cat, handler)
        strict_valid, strict_err = evaluate_bfcl(strict_traj, prompt_entry, gold_entry, cat, handler)

        prop_ctx = build_property_context(prompt_entry, {"result": orig_traj}, formal_spec)
        prop_feedback = format_property_feedback(prop_report)
        indexed_calls, indexed_calls_str = index_trajectory_calls(orig_traj)

        print(f"[{idx:02d}/{len(SUBSET_TASKS)}] {tid} ({a0_group}) | A0={a0_valid}, Strict={strict_valid}", flush=True)

        # Stage 1: Category prompt WITHOUT hallucination rules
        cat_prompt = cat_template.format(
            task_description=prop_ctx.get("TASK_DESCRIPTION", ""),
            tool_schemas=json.dumps(prop_ctx.get("TOOL_SCHEMAS", []), indent=2),
            indexed_calls=indexed_calls_str,
            property_feedback=prop_feedback,
        )
        cat_raw, cp_tok, cc_tok, ct_tok = rate_limited_chat(
            client,
            system_prompt=(
                "You are an expert diagnostic classifier for the Berkeley Function Calling Leaderboard (BFCL). "
                "Classify tasks strictly into one of the 4 BFCL categories: "
                "multi_turn_miss_func, multi_turn_miss_param, multi_turn_long_context, multi_turn_base. "
                "Output ONLY valid JSON."
            ),
            user_prompt=cat_prompt,
            temperature=0.0,
            max_tokens=2048,
        )
        cat_parsed = parse_json_payload(cat_raw, "category") or {}
        raw_cat = str(cat_parsed.get("category", "")).lower().strip()
        pred_cat = "multi_turn_base"
        for vc in VALID_CATEGORIES:
            if vc in raw_cat:
                pred_cat = vc
                break
        cat_conf = str(cat_parsed.get("confidence", "MEDIUM")).upper()
        cat_reason = str(cat_parsed.get("reasoning", "Classified based on tool schemas and dialogue turns."))
        cat_guidelines = str(
            cat_parsed.get(
                "category_guidelines",
                "Follow user requests sequentially with fidelity to tool schemas and explicit user arguments.",
            )
        )

        # Stage 2: Repair prompt WITHOUT hallucination rules
        rep_prompt = rep_template.format(
            classified_category=pred_cat,
            category_rationale=cat_reason,
            category_guidelines=cat_guidelines,
            task_description=prop_ctx.get("TASK_DESCRIPTION", ""),
            tool_schemas=json.dumps(prop_ctx.get("TOOL_SCHEMAS", []), indent=2),
            formal_spec=json.dumps(formal_spec, indent=2),
            indexed_calls=indexed_calls_str,
            property_feedback=prop_feedback,
        )
        rep_raw, rp_tok, rc_tok, rt_tok = rate_limited_chat(
            client,
            system_prompt=(
                "You are a conservative tool-call repair engineer for the Berkeley Function Calling Leaderboard. "
                "Validate property test failures against user conversation, tool schemas, and category guidelines. "
                "Only patch REAL_BUGs. Never patch SPEC_ERRORs. Output valid JSON only."
            ),
            user_prompt=rep_prompt,
            temperature=0.1,
            max_tokens=4096,
        )
        rep_parsed = parse_json_payload(rep_raw, "patches")
        if not isinstance(rep_parsed, dict):
            rep_parsed = parse_json_payload(rep_raw, "analysis")
        patches: list[dict[str, Any]] = []
        analysis: list[dict[str, Any]] = []
        if isinstance(rep_parsed, dict):
            analysis = [a for a in rep_parsed.get("analysis", []) if isinstance(a, dict)]
            raw_p = rep_parsed.get("patches", [])
            if isinstance(raw_p, list):
                patches = [p for p in raw_p if isinstance(p, dict)]

        relaxed_traj, applied_patches = apply_surgical_patches(orig_traj, indexed_calls, patches)
        relaxed_valid, relaxed_err = evaluate_bfcl(relaxed_traj, prompt_entry, gold_entry, cat, handler)

        # Check property test pass rate on repaired trajectory
        rep_prop_ctx = build_property_context(prompt_entry, {"result": relaxed_traj}, formal_spec)
        relaxed_prop_report = run_property_test_suite(
            source=prop_code,
            context=rep_prop_ctx,
            python_executable=pytest_python,
            timeout_seconds=15,
        )
        relaxed_prop_passed = bool(relaxed_prop_report.get("passed"))

        print(
            f"   -> Relaxed={relaxed_valid} | PropPassed={relaxed_prop_passed} | "
            f"PredCat={pred_cat} | Patches={len(applied_patches)} "
            f"(Strict patches={len(strict_rep_json.get('patches_applied', []))})",
            flush=True,
        )

        record = {
            "id": tid,
            "true_category": cat,
            "a0_group": a0_group,
            "a0_bfcl_passed": a0_valid,
            "a0_error_type": None if a0_err is None else a0_err.get("error_type"),
            "strict_bfcl_passed": strict_valid,
            "strict_error_type": None if strict_err is None else strict_err.get("error_type"),
            "strict_pred_category": strict_cat_json.get("classified_category"),
            "strict_patches_count": len(strict_rep_json.get("patches_applied", [])),
            "strict_patches": strict_rep_json.get("patches_applied", []),
            "relaxed_bfcl_passed": relaxed_valid,
            "relaxed_error_type": None if relaxed_err is None else relaxed_err.get("error_type"),
            "relaxed_error_message": None if relaxed_err is None else relaxed_err.get("error_message"),
            "relaxed_prop_passed": relaxed_prop_passed,
            "relaxed_pred_category": pred_cat,
            "relaxed_cat_confidence": cat_conf,
            "relaxed_cat_reasoning": cat_reason,
            "relaxed_patches_count": len(applied_patches),
            "relaxed_patches": applied_patches,
            "relaxed_analysis": analysis,
            "tokens_total": ct_tok + rt_tok,
        }
        records.append(record)

        # Save individual artifact
        (out_dir / f"{tid}.json").write_text(json.dumps(record, indent=2), encoding="utf-8")

    # Summary statistics
    summary_payload = {
        "model": MODEL_NAME,
        "subset_size": len(records),
        "a0_passed_count": sum(1 for r in records if r["a0_bfcl_passed"]),
        "strict_passed_count": sum(1 for r in records if r["strict_bfcl_passed"]),
        "relaxed_passed_count": sum(1 for r in records if r["relaxed_bfcl_passed"]),
        "relaxed_prop_passed_count": sum(1 for r in records if r["relaxed_prop_passed"]),
        "records": records,
    }
    json_out = WORKSPACE_ROOT / "results" / "hallucination_ablation_results.json"
    json_out.write_text(json.dumps(summary_payload, indent=2), encoding="utf-8")

    # Write Markdown comparison table
    md_lines = [
        "# Hallucination Prompt Ablation Study (16-Task Balanced Subset)",
        "",
        f"- **Model**: `{MODEL_NAME}`",
        f"- **Subset**: {len(records)} tasks (8 originally A0-passing + 8 originally A0-failing across all 4 categories, all with property test failures)",
        "",
        "## Overall Accuracy on Subset",
        "",
        "| Condition | Passed / 16 | Accuracy | Broken (A0 Pass -> Fail) | Fixed (A0 Fail -> Pass) | Total Patches Applied |",
        "|:---|:---:|:---:|:---:|:---:|:---:|",
    ]
    a0_pass = summary_payload["a0_passed_count"]
    st_pass = summary_payload["strict_passed_count"]
    rx_pass = summary_payload["relaxed_passed_count"]
    st_broken = sum(1 for r in records if r["a0_bfcl_passed"] and not r["strict_bfcl_passed"])
    st_fixed = sum(1 for r in records if not r["a0_bfcl_passed"] and r["strict_bfcl_passed"])
    rx_broken = sum(1 for r in records if r["a0_bfcl_passed"] and not r["relaxed_bfcl_passed"])
    rx_fixed = sum(1 for r in records if not r["a0_bfcl_passed"] and r["relaxed_bfcl_passed"])
    st_patches = sum(r["strict_patches_count"] for r in records)
    rx_patches = sum(r["relaxed_patches_count"] for r in records)

    md_lines.extend([
        f"| **A0 (Raw Unrepaired)** | {a0_pass} / 16 | {a0_pass/16:.1%} | 0 | 0 | 0 |",
        f"| **Strict Prompt (With 'No Hallucinations')** | {st_pass} / 16 | {st_pass/16:.1%} | {st_broken} | {st_fixed} | {st_patches} |",
        f"| **Relaxed Prompt (No 'Hallucinations' Mention)** | {rx_pass} / 16 | {rx_pass/16:.1%} | {rx_broken} | {rx_fixed} | {rx_patches} |",
        "",
        "## Task-by-Task Breakdown",
        "",
        "| Task ID | Group | A0 | Strict (With Rule) | Relaxed (No Rule) | Strict Patches | Relaxed Patches | Relaxed Prop Passed |",
        "|:---|:---|:---:|:---:|:---:|:---:|:---:|:---:|",
    ])
    for r in records:
        md_lines.append(
            f"| `{r['id']}` | {r['a0_group']} | {'PASS' if r['a0_bfcl_passed'] else 'FAIL'} | "
            f"{'PASS' if r['strict_bfcl_passed'] else 'FAIL'} | "
            f"{'PASS' if r['relaxed_bfcl_passed'] else 'FAIL'} | "
            f"{r['strict_patches_count']} | {r['relaxed_patches_count']} | "
            f"{'PASS' if r['relaxed_prop_passed'] else 'FAIL'} |"
        )

    md_out = WORKSPACE_ROOT / "results" / "hallucination_ablation_comparison.md"
    md_out.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    print(f"\nDONE! Saved results to {json_out} and {md_out}", flush=True)


if __name__ == "__main__":
    main()
