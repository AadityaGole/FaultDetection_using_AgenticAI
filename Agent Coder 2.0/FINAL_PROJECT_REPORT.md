# Fault Detection and Code Generation Using Agentic AI: Comprehensive Project & Prompt Evolution Report

> **20-Credit Course Project Report** — Extended AgentCoder 2.0: Formal Specifications, Deterministic & Hypothesis Property-Based Testing, and Multi-Turn Surgical Trajectory Repair across Code Synthesis & Tool-Use Benchmarks.

---

## 1. Executive Summary

This report consolidates all experimental phases, prompting iterations, architectural evolutions, free-tier API configurations, and empirical benchmark results across **Vanilla AgentCoder**, **Extended AgentCoder 2.0**, and our **BFCL Multi-Turn Repair** experiments.

Across the project, we investigated whether LLM-generated **Formal Specifications** (3-stage Annotation $\rightarrow$ Lifting $\rightarrow$ Translation) and **Property-Based Tests** improve fault detection and downstream program/trajectory repair across five benchmarks (**MBPP**, **DS-1000**, **API-Bank L1/L2**, **BigCodeBench**, and **BFCL Multi-Turn**).

**Core Empirical Takeaways:**
1. **Executable Code Benchmarks Benefit Substantially from Formal Spec + Hypothesis PBT**: Extending AgentCoder with formal contracts and Hypothesis counterexamples raised MBPP from **50.2% $\rightarrow$ 63.42%** (and up to **71.6%** in deep-dive evaluation), DS-1000 from **1.9% $\rightarrow$ 11.2%**, and API-Bank Level 1 from **7.2% $\rightarrow$ 47.87%**.
2. **BFCL Property Test Prompt Engineering Improved Validity & Localization**: Iterating `prompts/bfcl_property_test_prompt.txt` from **v1 (33.3%)** to **v2 Grounded (61.3%)** and **v3 Atomic (58.8%)** eliminated `KeyError` test crashes and brittle workflow assumptions, achieving **69.7% precision** in predicting official BFCL failures.
3. **Trajectory Repair Architecture Matters**: Naive full-trajectory rewrites collapsed conversation turns (**0% evaluator compatibility**), whereas **In-Place Surgical Patching** (`modify`, `delete`, `insert_after`) preserved **100% of turn structures** and lifted `multi_turn_miss_param` from **10.0% $\rightarrow$ 20.0%** in focused evaluation.
4. **Structural Limits of Prompt-Only Repair Revealed by Controlled Ablations**: Across 80-task multi-arm experiments (`A0–A4`), our no-hallucination ablation (16 tasks), and the fresh `SUBSET_12` full rerun (12 tasks), we discovered that **mock backend state drift** and **static Turn-0 schema blindness** (missing BFCL's dynamically injected `missed_function` tools) create an empirical ceiling (**23.8%–31.2%** vs. **32.5%** A0 baseline and **39.6%** `ORACLE A3`).

---

## 2. Free APIs & Model Infrastructure Used

All runs in this project were executed strictly using **free-tier API endpoints** configured via OpenAI-compatible clients in [`config.py`](./config.py) and `.env`, without paid commercial API credits:

| Provider / Gateway | Endpoint | Free-Tier Models Used | Pipeline Roles & Stages | Free-Tier Constraints & Mitigations |
|:---|:---|:---|:---|:---|
| **Kilo Gateway** | `https://api.kilo.ai/api/gateway` | `liquid/lfm-2.5-2.6b:free` | Historical BFCL 800-task run; baseline/extended MBPP, DS-1000, API-Bank runs | Shared free-tier throttling and occasional `403` challenges; handled via bounded retries and exponential backoff. |
| **Google AI Studio (Free Tier)** | `https://generativelanguage.googleapis.com/v1beta/openai/` | `gemini-3.5-flash-lite` | BFCL multi-turn trajectory generation, 3-stage Formal Spec generation (`FormalSpecAdapter`), Property Test generation (`v1`–`v3`), `SUBSET_12` fresh rerun | Enforced **15 RPM / 500 RPD** free-tier limits; mitigated via `4.0s–4.2s` inter-request pacing, `Retry-After` parsing on `429`, and `503` spike backoff. |
| **Google AI Studio (Free Tier)** | `https://generativelanguage.googleapis.com/v1beta/openai/` | `gemini-3.1-flash-lite` | BFCL Category Classification (`BFCLCategoryAgent`), Surgical Trajectory Repair (`BFCLRepairAgent`), 5-Arm Experiment (`A0–A4`), No-Hallucination Ablation, `SUBSET_12` repair | Used for downstream classification/repair after exhausting `gemini-3.5-flash-lite` daily free-tier RPD during 80-task sweeps. *(Note: `gemini-2.5-flash` returned HTTP 404 / unavailable).* |

---

## 3. Prompt Catalog: Objectives, Design Goals & Key Differences

Every stage of the pipeline is governed by a specialized prompt template under `prompts/` (and `experiment/prompts/`). Below is what each prompt is designed to achieve and how they differ across pipeline tracks and iterations.

### A. Code Synthesis & Formal Specification Prompts (Extended AgentCoder 2.0)

| Prompt File | Target Stage | Primary Objective (What It Tries to Achieve) | Inputs $\rightarrow$ Output Contract | Key Difference vs. Other Prompts |
|:---|:---|:---|:---|:---|
| [`requirement_analysis.txt`](./prompts/requirement_analysis.txt) | Requirement Analysis | Translate raw task prose into concrete, implementation-independent behavioral constraints, input/output contracts, and edge cases *before* coding. | Task text, entry point, spec context $\rightarrow$ Natural-language bullet points (no code/JSON). | Pre-code behavioral distillation; strictly forbids pseudo-code or hidden test assumptions. |
| [`test_case_plan_prompt.txt`](./prompts/test_case_plan_prompt.txt) | Pre-Code Test Planner | Plan observable normal and boundary test scenarios independently of implementation code to eliminate programmer confirmation bias. | Task text, entry point, requirement summary $\rightarrow$ Plain-text test plan (inputs + expected outcome + purpose). | Produces non-executable test *designs* prior to coding rather than Python `assert` code. |
| [`programmer_prompt.txt`](./prompts/programmer_prompt.txt) | Code Generation | Synthesize clean, self-contained Python functions (or `ApiName(...)` wrappers for API-Bank) and apply fixes from prior execution failures. | Task, analysis, spec, test plan, prior code + feedback $\rightarrow$ Single executable Python code block. | Only prompt tasked with *producing* candidate code; includes specific formatting rules for API-Bank string wrappers. |
| [`formal_spec_annotation.txt`](./prompts/formal_spec_annotation.txt) | Formal Spec (Stage 1) | Decompose task descriptions into atomic, testable `actionable_sentences` specifying domains, transitions, and edge cases. | Task ID + task text $\rightarrow$ Raw JSON (`operationId`, `operationName`, `actionable_sentences`). | First step of 3-stage STS; extracts raw atomic claims without normative phrasing yet. |
| [`formal_spec_lift.txt`](./prompts/formal_spec_lift.txt) | Formal Spec (Stage 2) | Standardize raw sentences into unambiguous, normative `lifted_nl` rules (`"must"`, `"shall"`, `"is required to"`). | Annotation JSON $\rightarrow$ Raw JSON (`lifted_nl` list). | Enforces one concrete normative guarantee per string while forbidding new domain facts. |
| [`formal_spec_translate.txt`](./prompts/formal_spec_translate.txt) | Formal Spec (Stage 3) | Formalize lifted rules into structured contract schemas (`Precondition`, `Function`, `Postcondition`, `assumptions`, `invariants`). | Task + annotation + lifted JSON $\rightarrow$ Raw JSON (`operations` array). | Bridges natural language to machine-readable contracts tailored to general Python, Data Science shapes/dtypes, or API prerequisites. |
| [`unit_test_prompt.txt`](./prompts/unit_test_prompt.txt) | Unit Testing (Testing II) | Generate compact, deterministic example-based `assert` tests covering main paths, empty/singleton/duplicate boundaries, and `evaluate_api_call()` (API-Bank). | Task, entry point, implementation, summary, spec $\rightarrow$ Executable Python tests. | Tests *concrete fixed examples* (and can inspect the candidate signature), whereas property tests fuzz ranges. |
| [`property_test_prompt.txt`](./prompts/property_test_prompt.txt) | Property Testing (Testing II) | Generate randomized Hypothesis property checks (`@given`, `assume`, `@settings(max_examples=20)`) directly from formal preconditions/postconditions. | Task, entry point, formal spec $\rightarrow$ Hypothesis pytest module. | **Does not use concrete hand-picked inputs**; fuzzes small bounded domains (`st.integers`, `st.lists`, `st.text`) to discover minimal counterexamples (`s=""`, `n=-1`). |

### B. BFCL Trajectory Critics vs. Python Code Property Tests

| Dimension | `property_test_prompt.txt` (MBPP / DS-1000 / API-Bank) | `bfcl_property_test_prompt.txt` (BFCL Multi-Turn) |
|:---|:---|:---|
| **Artifact Under Test** | Callable Python function or API-Bank evaluator wrapper | Static pre-recorded multi-turn trajectory JSON (`TRAJECTORY`, `CALLS`, `TEXT_RESPONSES`) |
| **Test Mechanism** | Randomized Hypothesis fuzzing (`@given`, strategies) | Deterministic pytest assertions (Hypothesis explicitly **banned**) |
| **Ground-Truth Boundary** | Blind to hidden reference tests | Imports `bfcl_property_context` (`TOOL_SCHEMAS`, `FORMAL_SPEC`); blind to gold trajectories |
| **Evolution (`v1 -> v3`)** | Single-template Hypothesis contract | **v1**: brittle dict indexing (`KeyError`) $\rightarrow$ **v2**: defensive `.get()` & `operations` traversal $\rightarrow$ **v3**: $\ge 2$ atomic `test_*` functions to avoid test masking |

### C. Differences Across BFCL Trajectory Repair & Ablation Prompts

| Prompt / Variant | Objective (What It Tries to Achieve) | What Changed vs. Previous Version | Observed Impact |
|:---|:---|:---|:---|
| **Gen 2: Full Trajectory Rewrite** *(Historical)* | Regenerate the entire corrected multi-turn JSON list when property tests fail. | Asked LLM to rewrite raw JSON arrays from scratch. | **Failed structurally**: collapsed turns ($5 \to 4$) and stripped assistant strings (`0/9` passed). |
| [`repair_template.txt`](./experiment/prompts/repair_template.txt) *(Monolithic / 5-Arm Experiment)* | Surgically fix confirmed bugs without breaking turn structure, using a strict Source-of-Truth priority (`User > Schemas > Tool Outputs > Spec/Tests`). | Switched from full rewrite to indexed JSON patches (`modify`, `delete`, `insert_after`) + `REAL_BUG` / `SPEC_ERROR` / `UNCLEAR` triage and isolated `{feedback}` slot (`A1–A4`). | Preserved **100% turn structure**; doubled `miss_param` in early deep dive (`10% -> 20%`), though `A1` averaged `29.6%` vs `32.5%` `A0` overall. |
| [`bfcl_category_prompt.txt`](./prompts/bfcl_category_prompt.txt) *(Two-Stage Prompt 1)* | Pre-diagnose which official BFCL category (`base`, `miss_func`, `miss_param`, `long_context`) a failing task belongs to before repair runs. | Decoupled **category triage** from patching; added definitions, correct behavior, diagnostic signs, and custom `category_guidelines` output. | Achieved **76.5% recall** on `miss_func` failures, enabling category-tailored repair context. |
| [`bfcl_repair_prompt.txt`](./prompts/bfcl_repair_prompt.txt) *(Two-Stage Prompt 2)* | Perform category-aware surgical repair directly from `property_test_results.json` failure reports and diagnostic error codes. | Added `{classified_category}`, `{category_rationale}`, `{category_guidelines}`, strict category directives (e.g., delete unlisted tools on `miss_func`), and structured **Error Codes** (`E_TOOL_NOT_IN_SCHEMA`, etc.). | Raised property-test pass rates (e.g. `4/6` repaired tasks in `SUBSET_12`), but deleting Turn-1/2 dynamic `missed_function` tools triggered BFCL `empty_turn_model_response` regressions (`32.5% -> 23.8%`). |
| [`bfcl_category_no_hallucination.txt`](./experiment/prompts/bfcl_category_no_hallucination.txt) & [`bfcl_repair_no_hallucination.txt`](./experiment/prompts/bfcl_repair_no_hallucination.txt) *(Ablation)* | Test whether strict `"do NOT hallucinate / never invent / delete hallucinated tool"` wording caused over-aggressive deletions. | Identical to the Two-Stage prompts above, with **every explicit anti-hallucination / anti-invention rule removed**. | **Zero accuracy change** (`3/16 = 18.8%` vs `18.8%`), proving the regression is caused by missing Turn-1/2 schemas in `TOOL_SCHEMAS`, not prompt wording. |

---

## 4. Pipeline 1: Extended AgentCoder 2.0 (Code Synthesis & API-Bank)

![Extended AgentCoder 2.0 Architecture](./figures/pipeline_extended_agentcoder.png)

### Architecture Overview
Unlike **Vanilla AgentCoder** (which runs a single loop between a Programmer Agent and an example-based Unit Test Designer), **Extended AgentCoder 2.0** introduces independent pre-code specification and dual-track verification:
1. **Requirement Analysis** (`prompts/requirement_analysis.txt`) & **Pre-Code Test Planner** (`prompts/test_case_plan_prompt.txt`): Extract implementation-independent constraints and boundary edge cases before code is written.
2. **Programmer Agent** (`prompts/programmer_prompt.txt`): Generates candidate Python implementations or API-Bank wrapper functions.
3. **Formal Specification Pipeline (Testing I)** (`formal_spec_annotation.txt` $\rightarrow$ `formal_spec_lift.txt` $\rightarrow$ `formal_spec_translate.txt`): Produces schema-validated JSON contracts (`Precondition`, `Function`, `Postcondition`, `invariants`).
4. **Dual-Track Test Generation (Testing II)**:
   - Concrete unit tests (`prompts/unit_test_prompt.txt`)
   - Hypothesis property-based tests (`prompts/property_test_prompt.txt`) generating randomized counterexamples (`s=""`, `n=-1`, shape mismatches).
5. **Isolated Test Executor (Testing III)**: Executes both suites under strict timeouts (`@settings(max_examples=30, deadline=1500)`), returning traces and counterexamples to the refinement loop before final benchmark evaluation.

### Cross-Benchmark Code Synthesis Results (Kilo Gateway)

| Benchmark | Method | Evaluation Unit | Tasks / Turns Evaluated | Passed | Accuracy | Result Artifact |
|:---|:---|:---:|---:|---:|---:|:---|
| **MBPP** | Vanilla AgentCoder | Python task | 257 | 129 | 50.2% | `dataset/mbpp_agent_evaluation.json` |
| **MBPP** | **Extended AgentCoder 2.0** | Python task | 257 | **163** *(184 deep-dive)* | **63.42%** *(71.6%)* | `runs/mbpp/run_summary.json` |
| **DS-1000** | Vanilla AgentCoder | Data-science task | 1,000 | 19 | 1.9% | `dataset/ds1000_agent_results.json` |
| **DS-1000** | **Extended AgentCoder 2.0** | Data-science task | 1,000 *(220 subset)* | **112** *(21)* | **11.2%** *(9.55%)* | `runs/ds1000/run_summary.json` |
| **API-Bank (L1)** | Vanilla AgentCoder | API-call turn | 389 | 28 | 7.2% | `dataset/api_bank_level_1_agent_results.json` |
| **API-Bank (L1)** | **Extended AgentCoder v4** | API-call turn | 399 | **191** | **47.87%** | `runs_api_tested_v4/api_bank_level_1/run_summary.json` |
| **API-Bank (L2)** | Vanilla AgentCoder | API-call turn | 119 | 18 | 15.1% | `dataset/api_bank_level_2_agent_results.json` |
| **API-Bank (L2)** | **Extended AgentCoder v4** | API-call turn | 135 | **22** | **16.30%** | `runs_api_tested_v4/api_bank_level_2/run_summary.json` |

---

## 5. BFCL Property-Test Prompt Evolution (Prompt v1 $\rightarrow$ v2 $\rightarrow$ v3)

### Historical Baseline Caveat (Kilo `liquid/lfm-2.5-2.6b:free`)
An initial 800-task BFCL-only run using `liquid/lfm-2.5-2.6b:free` reported `396 / 800 (49.5%)`. Forensic auditing ([`BFCL_RESULTS.md`](./BFCL_RESULTS.md)) uncovered that **384 of the 404 failures** were caused by an evaluator identifier bug where the `:` character in `liquid/lfm-2.5-2.6b:free` was not sanitized before Python `eval()`, invalidating that run as a true accuracy score. Switching to Google AI Studio (`gemini-3.5-flash-lite`) eliminated identifier syntax failures and established a verified baseline.

### Evolution of Property Test Prompts (`bfcl_property_test_prompt.txt`)
In BFCL, models emit multi-turn tool-call trajectories rather than standalone Python functions, so Hypothesis fuzzing is replaced by **deterministic pytest invariant checks** over the recorded trajectory (`TRAJECTORY`, `CALLS`, `TOOL_SCHEMAS`, `FORMAL_SPEC`).

| Prompt Version | Design Strategy & Key Changes | Categories & Scale | Pytest Suites Passed | Key Finding |
|:---|:---|:---|:---:|:---|
| **Prompt v1 (Pilot)** | Early BFCL property generation prompt; allowed direct dict indexing and rigid expected tool workflows | 3 categories, **15 tasks** (`base`, `miss_func`, `miss_param`) | **5 / 15 (33.3%)** | **10 suites failed (13 errors)**: `8` brittle workflow assumptions, `4` missing schema assumptions, `1` `KeyError` crash. Joint BFCL pass among pytest-passing: `1/5 (20%)`. |
| **Prompt v2 (Grounded Monolithic)** | Added strict rules: traverse `FORMAL_SPEC["operations"]`, defensive `.get()` / `'in'` lookups, forbid vacuous passes & ungrounded exact call sequences | 4 categories, **80 tasks** (20 per category) | **49 / 80 (61.3%)** | Drastically reduced false-positive crashes (`+28.0 pp` over v1): `base 16/20`, `miss_func 4/20`, `miss_param 15/20`, `long_context 14/20`. |
| **Prompt v3 (Atomic Checks)** *(Current)* | Split monolithic tests into **at least 2 distinct atomic `test_*` functions** (schema validity, required actions, parameter constraints) to prevent test masking | 4 categories, **80 tasks** (20 per category) | **47 / 80 (58.8%)** | Localized diagnostics cleanly: `base 18/20 (90%)`, `miss_param 11/20 (55%)`, `long_context 15/20 (75%)`, `miss_func 3/20 (15% — 85% defect rejection)`. |

#### Per-Category Breakdown: Prompt v1 vs. v2 vs. v3 (Pytest Pass Rate)

| BFCL Category | Prompt v1 (Pilot / 5) | Prompt v2 (Grounded / 20) | Prompt v3 (Atomic / 20) | Raw Baseline BFCL Checker (`A0`) | Joint Agreement (v3 + BFCL) |
|:---|:---:|:---:|:---:|:---:|:---:|
| `multi_turn_base` | 1 / 5 (20.0%) | 16 / 20 (80.0%) | **18 / 20 (90.0%)** | 9 / 20 (45.0%) | 8 / 20 (40.0%) |
| `multi_turn_miss_func` | 1 / 5 (20.0%) | 4 / 20 (20.0%) | **3 / 20 (15.0%)** | 5 / 20 (25.0%) | 0 / 20 (0.0%) |
| `multi_turn_miss_param` | 3 / 5 (60.0%) | 15 / 20 (75.0%) | **11 / 20 (55.0%)** | 4 / 20 (20.0%) | 2 / 20 (10.0%) |
| `multi_turn_long_context` | *(Paused)* | 14 / 20 (70.0%) | **15 / 20 (75.0%)** | 8 / 20 (40.0%) | 6 / 20 (30.0%) |
| **Total Benchmark** | **5 / 15 (33.3%)** | **49 / 80 (61.3%)** | **47 / 80 (58.8%)** | **26 / 80 (32.5%)** | **16 / 80 (20.0%)** |

---

## 6. Pipeline 2: Evolution of BFCL Trajectory Repair (Gen 1 $\rightarrow$ Gen 2 $\rightarrow$ Gen 3)

![Evolution of BFCL Multi-Turn Repair Architectures](./figures/pipeline_bfcl_evolution.png)

### Architectural Progression on `multi_turn_miss_param` (20 Tasks) and Full 80-Task Benchmark

1. **Generation 1 — Parallel Dual-Branch (No Repair)**:
   Evaluated trajectories and property tests independently without a feedback loop. `multi_turn_miss_param` scored **2 / 20 (10.0%)** *(earlier snapshot)*.
2. **Generation 2 — Naive Full Trajectory Regeneration**:
   Asked an LLM to rewrite the entire multi-turn JSON trajectory array when property tests failed. The LLM collapsed multi-turn arrays (e.g., 5 turns $\rightarrow$ 4 turns) and stripped assistant text strings, causing BFCL's evaluator to abort on turn-count mismatches (**0 / 9 repaired tasks passed**, overall `miss_param` stayed **2 / 20 = 10.0%**).
3. **Generation 3a — In-Place Surgical Patching (Unclassified)**:
   Introduced `index_trajectory_calls()` (`Call #0..#N`) and `apply_surgical_patches()` (`modify`, `delete`, `insert_after`), preserving **100% of turn counts and dialogue structure**. Flipped `multi_turn_miss_param_1` from fail to pass (`lines=10 -> 20`), raising `miss_param` to **3 / 20 (15.0%)**.
4. **Generation 3b — Conservative Classified Repair (`REAL_BUG` vs. `SPEC_ERROR` vs. `UNCLEAR`)**:
   Added a source-of-truth hierarchy prioritizing the user conversation and tool schemas over potentially flawed LLM-generated property tests. On the `miss_param` deep dive, this reached **4 / 20 (20.0%)** (rejecting `21` over-strict `SPEC_ERROR` assertions across 45 failures). Across the full 80-task cached benchmark (`runs/bfcl/` summary), this achieved **25 / 80 (31.2%)** compared to **26 / 80 (32.5%)** raw `A0` baseline (`1` regression on `multi_turn_miss_func_17`).

| Repair Architecture / Iteration | `multi_turn_miss_param` (20) | Full 80-Task BFCL Pass Rate | Structural Turn Preservation | Key Mechanism / Limitation |
|:---|:---:|:---:|:---:|:---|
| **Gen 1: Parallel Dual-Branch** | 2 / 20 (10.0%) | — | 100% (Immutable) | No repair loop; passive diagnostics only. |
| **Gen 2: Naive Full Rewrite** | 2 / 20 (10.0%) | — | **0%** (Collapsed turns) | Turn-count mismatch aborted BFCL checker on all repaired tasks. |
| **Gen 3a: In-Place Surgical (Unclassified)** | 3 / 20 (15.0%) | — | **100%** | Fixed `miss_param_1`, but over-patched false-positive property assertions. |
| **Gen 3b: Conservative Classified (`A1` / Summary)** | **4 / 20 (20.0%)** | **25 / 80 (31.2%)** | **100%** | Classified `REAL_BUG` vs `SPEC_ERROR`; `1` regression (`miss_func_17` / `miss_param_11`). |

---

## 7. Controlled 5-Arm Experiment (`experiment/run_experiment.py`)

To rigorously isolate whether LLM-generated property test feedback actually helps trajectory repair beyond generic feedback or oracle errors, we evaluated **5 experimental arms across all 80 tasks, 3 seeds (`42, 43, 44`), and 2 repair rounds** using `gemini-3.1-flash-lite` and byte-identical templates (`experiment/prompts/repair_template.txt`) with strict zero-leakage verification (`results/summary.md`).

### Pass Rates by Arm & Category (Round 1 & Round 2 Mean Across 3 Seeds)

| Arm | Configuration | `base` (20) | `miss_func` (20) | `miss_param` (20) | `long_context` (20) | Total / 80 (R1) | Pass Rate (R1) | Pass Rate (R2) |
|:---|:---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| **A0** | Baseline (No Repair) | 9.0 | 5.0 | 4.0 | 8.0 | **26.0 / 80** | **32.5%** | **32.5%** |
| **A1** | Property Critic Feedback | 9.0 | 3.7 | 3.0 | 8.0 | **23.7 / 80** | **29.6%** | **29.6%** |
| **A2** | Generic Unguided Feedback | 9.0 | 4.3 | 5.0 | 8.0 | **26.3 / 80** | **32.9%** | **32.9%** |
| **A3** | **ORACLE (BFCL Checker Errors)** *(Non-deployable)* | 11.0 | 6.0 | 5.0 *(5.7 R2)* | 8.3 *(9.0 R2)* | **30.3 / 80** | **37.9%** | **39.6%** |
| **A4** | Ablation (Superficial Tests Only) | 9.0 | 1.0 | 4.0 | 8.0 | **22.0 / 80** | **27.5%** | **27.5%** |

### Statistical Significance & Detector Quality Findings
- **Paired Flips (Round 1, Seed 42)**:
  - `A1` vs `A0`: `+0` fixed, `-1` broken (`multi_turn_miss_param_11`), McNemar $p = 1.000$ (95% CI $[-3.8\%, 0.0\%]$).
  - `A2` vs `A0`: `+1` fixed (`multi_turn_miss_param_8`), `-1` broken (`multi_turn_miss_func_3`).
  - `A3 (ORACLE)` vs `A0`: `+4` fixed, `0` broken (reaching **39.6%** in Round 2).
  - `A4` vs `A0`: `+0` fixed, `-4` broken (all 4 in `multi_turn_miss_func`).
- **Property Test Detector Quality (on A0 trajectories)**:
  - **TP = 23**, **FP = 10**, **FN = 31**, **TN = 16** $\rightarrow$ **Precision = 69.7%**, **Recall = 42.6%**, **F1 = 0.529**.
  - **Root Bottleneck**: **0% of generated property tests inspect post-execution mock state** (`STATE` tests = 0), causing **31 false negatives** (38.8% of the benchmark failed BFCL silently without triggering repair) and leaving a **6.6%–8.3% gap** behind `ORACLE A3`.

---

## 8. Pipeline 3: Two-Stage Category-Guided BFCL Repair (JSON Feedback + Error Codes)

![Two-Stage Category-Guided BFCL Repair Pipeline](./figures/pipeline_two_stage_bfcl.png)

### Architecture Overview
To address unguided repair failures on BFCL, we built a dedicated two-stage BFCL pipeline ([`bfcl_pipeline_runner.py`](./bfcl_pipeline_runner.py)):
1. **Direct JSON Failure Ingestion**: [`agents/bfcl_repair_agent.py`](./agents/bfcl_repair_agent.py) parses `property_test_results.json` per testcase and enriches each failure with structured **Diagnostic Error Codes** (`E_TOOL_NOT_IN_SCHEMA`, `E_MISSING_PARAM_OR_STEP`, `E_ARG_TYPE_MISMATCH`, `E_TRAJECTORY_SEQUENCE`, `E_TEST_LOOKUP_CRASH`, `E_TEST_SYNTAX`).
2. **Stage 1 — Category Classifier (`prompts/bfcl_category_prompt.txt`)**: [`agents/bfcl_category_agent.py`](./agents/bfcl_category_agent.py) sorts each failing task into one of the 4 BFCL categories (`multi_turn_base`, `multi_turn_miss_func`, `multi_turn_miss_param`, `multi_turn_long_context`) and produces custom category guidelines (`category_classification.json`).
3. **Stage 2 — Category-Guided Surgical Repair (`prompts/bfcl_repair_prompt.txt`)**: Consumes the predicted category, rationale, category directives, and per-testcase error codes/tracebacks to output `REAL_BUG` vs `SPEC_ERROR` verdicts and surgical patches (`repaired_response.json`).

### 80-Task Evaluation Results (`gemini-3.1-flash-lite` on cached A0 trajectories)

| Benchmark Category | Tasks | Raw Baseline (`A0`) | Previous Monolithic Repair | Two-Stage Category-Guided Repair | Property Tests Passed (Initial) |
|:---|:---:|:---:|:---:|:---:|:---:|
| `multi_turn_base` | 20 | 9 / 20 (45.0%) | 9 / 20 (45.0%) | **9 / 20 (45.0%)** | 18 / 20 (90.0%) |
| `multi_turn_miss_func` | 20 | 5 / 20 (25.0%) | 4 / 20 (20.0%) | **0 / 20 (0.0%)** | 3 / 20 (15.0%) |
| `multi_turn_miss_param` | 20 | 4 / 20 (20.0%) | 4 / 20 (20.0%) | **3 / 20 (15.0%)** | 11 / 20 (55.0%) |
| `multi_turn_long_context` | 20 | 8 / 20 (40.0%) | 8 / 20 (40.0%) | **7 / 20 (35.0%)** | 15 / 20 (75.0%) |
| **Total Benchmark** | **80** | **26 / 80 (32.5%)** | **25 / 80 (31.2%)** | **19 / 80 (23.8%)** | **47 / 80 (58.8%)** |

#### Category Classifier Confusion Matrix (33 Failing Tasks Evaluated)

| Actual Category | Pred: `base` | Pred: `miss_func` | Pred: `miss_param` | Pred: `long_context` | Total |
|:---|:---:|:---:|:---:|:---:|:---:|
| `multi_turn_base` | 0 | 0 | 0 | 2 | 2 |
| `multi_turn_miss_func` | 2 | **13 (76.5%)** | 0 | 2 | 17 |
| `multi_turn_miss_param` | 8 | 0 | 0 | 1 | 9 |
| `multi_turn_long_context` | 4 | 0 | 0 | 1 | 5 |

**Forensic Diagnosis of the 7 Broken Tasks (`26 -> 19`)**:
1. **Static Schema Blindness in `multi_turn_miss_func` (5 of 7 breaks)**: BFCL dynamically injects `missed_function` tools (e.g., `find`, `mkdir`, `post_tweet`, `ls`) in Turn 1/2, but `build_property_context()` only exposed Turn-0 static `prompt_entry["function"]`. Property tests falsely flagged valid calls as unlisted tools; the two-stage classifier accurately recognized `miss_func` (76.5% recall) and instructed deleting them, creating empty turns (`[]`) rejected by BFCL (`multi_turn:empty_turn_model_response`) or incomplete state (`instance_state_mismatch`).
2. **Over-Strict `SPEC_ERROR` Mutation (2 of 7 breaks)**: On `multi_turn_miss_param_11` (forced `#fileshowcase` into `content` instead of `tags`) and `multi_turn_long_context_17` (changed `user_name` from `"Kelly"` to `"Kelly Total Score: 96"`), repair obeyed flawed pytest assertions rather than rejecting them.

---

## 9. Prompt Ablation & Fresh End-to-End Rerun (`SUBSET_12`)

### A. "No Hallucinations" Prompt Ablation (16-Task Balanced Subset)
To test whether removing the explicit *"do NOT hallucinate / never invent / delete hallucinated tool"* rules prevents over-deletion, we ran [`experiment/run_no_hallucination_ablation.py`](./experiment/run_no_hallucination_ablation.py) on 16 tasks (8 A0-passing + 8 A0-failing) using [`bfcl_category_no_hallucination.txt`](./experiment/prompts/bfcl_category_no_hallucination.txt) and [`bfcl_repair_no_hallucination.txt`](./experiment/prompts/bfcl_repair_no_hallucination.txt):

| Condition | Passed / 16 | Accuracy | Broken (A0 Pass $\to$ Fail) | Fixed (A0 Fail $\to$ Pass) | Total Patches |
|:---|:---:|:---:|:---:|:---:|:---:|
| **A0 (Raw Unrepaired)** | 8 / 16 | **50.0%** | 0 | 0 | 0 |
| **Strict Prompt (With "No Hallucinations")** | 3 / 16 | **18.8%** | 5 | 0 | 18 |
| **Relaxed Prompt (No "Hallucinations" Mention)** | 3 / 16 | **18.8%** | 5 | 0 | 17 |

**Finding**: Removing the "no hallucinations" wording changed **0** BFCL pass/fail outcomes. Because `TOOL_SCHEMAS` still lacked dynamic Turn-1/2 tools, the LLM independently inferred schema violations and applied the exact same `delete` patches on `miss_func_3`, `miss_func_7`, and `miss_func_11`. Thus, the failure mode is **structural (schema scope + empty-turn deletion)**, not prompt phrasing.

### B. Full End-to-End `SUBSET_12` Rerun from Scratch (With Diagnostic Error Codes)
Finally, we re-executed the **entire pipeline from scratch** (fresh code generation with `gemini-3.5-flash-lite`, fresh formal specs, fresh property tests, error-code-enriched two-stage repair with `gemini-3.1-flash-lite`, and before/after evaluation) on 12 representative tasks (`3` per category) via [`experiment/run_subset12_full_pipeline.py`](./experiment/run_subset12_full_pipeline.py):

| Problem No. | Property Tests Passed Before Refinement | Official BFCL Checker Before Refinement | Property Tests Passed After Refinement | Official BFCL Checker After Refinement |
|:---|:---:|:---:|:---:|:---:|
| `multi_turn_base_3` | 2 / 2 | PASS | 2 / 2 | PASS |
| `multi_turn_base_1` | 4 / 4 | PASS | 4 / 4 | PASS |
| `multi_turn_base_10` | 4 / 10 | FAIL | 7 / 10 | FAIL |
| `multi_turn_miss_func_3` | 1 / 3 | PASS | 3 / 3 | FAIL |
| `multi_turn_miss_func_0` | 2 / 3 | FAIL | 3 / 3 | FAIL |
| `multi_turn_miss_func_1` | 2 / 2 | FAIL | 2 / 2 | FAIL |
| `multi_turn_miss_param_1` | 3 / 4 | PASS | 4 / 4 | PASS |
| `multi_turn_miss_param_11` | 1 / 2 | FAIL | 1 / 2 | FAIL |
| `multi_turn_miss_param_3` | 1 / 2 | FAIL | 1 / 2 | FAIL |
| `multi_turn_long_context_3` | 2 / 2 | PASS | 2 / 2 | PASS |
| `multi_turn_long_context_17` | 4 / 4 | FAIL | 4 / 4 | FAIL |
| `multi_turn_long_context_4` | 4 / 4 | FAIL | 4 / 4 | FAIL |

**Takeaway**: Across the 6 tasks that triggered refinement (`tests_failed > 0`), **4 tasks improved their property-test pass count** (`base_10`: 4/10 $\to$ 7/10, `miss_func_3`: 1/3 $\to$ 3/3, `miss_func_0`: 2/3 $\to$ 3/3, `miss_param_1`: 3/4 $\to$ 4/4). Yet the official BFCL score moved from **5 / 12 (41.7%)** before refinement to **4 / 12 (33.3%)** after refinement solely because `multi_turn_miss_func_3` passed all 3 property tests *precisely by deleting dynamic tool `find`*, causing BFCL to reject the empty turn.

---

## 10. Monotonic Refinement Loop & Multi-Turn Architectural Upgrades (`SUBSET_12`, Versions V1–V5.1)

As documented in Section 10 of [`BFCL_PROMPT_COMPARISON_RESULTS.md`](./BFCL_PROMPT_COMPARISON_RESULTS.md), iterative engineering on the same 12-task `SUBSET_12` benchmark (`gemini-3.5-flash-lite`, answer-blind generation/refinement) systematically targeted the structural regressions identified above across seven incremental loop versions (**V1–V5.1**):

### A. Version Progression on `SUBSET_12`

| Version | Method & Structural / Prompt Additions | Prop Before $\rightarrow$ After | BFCL Before $\rightarrow$ After | `PASS -> FAIL` Regressions | Key Outcome |
|:---|:---|---:|---:|---:|:---|
| **V1** | Monotonic v5 loop (`score = (#pass, -fail, -penalty)`), ReAct repair prompt, negation prober, episodic & semantic memory | 32/39 $\rightarrow$ 35/39 (82.1% $\rightarrow$ 89.7%) | 7/12 $\rightarrow$ 6/12 (58.3% $\rightarrow$ 50.0%) | 1 (`long_context_17`) | First monotonic rollback; lacked holdout turn slots and mock runtime execution |
| **V2** | Cross-prompt overhaul across `bfcl_property_test_prompt.txt`, `bfcl_repair_prompt.txt`, `bfcl_category_prompt.txt`, `property_test_prompt.txt` | 32/43 $\rightarrow$ 37/43 (74.4% $\rightarrow$ 86.0%) | 6/12 $\rightarrow$ 4/12 (50.0% $\rightarrow$ 33.3%) | 2 (`miss_func_3`, `long_context_17`) | Empty holdout turn slots (`[]`) caused turn-count false failures (`3 -> 2` turns) |
| **V3a** | `EXPECTED_TURN_COUNT` & `"[follow-up turn]"` holdout slots, `turn_emptied_by_patch`, `extra_penalty` regression gate, lazy `run_mock_execution()` | 36/45 $\rightarrow$ 38/45 (80.0% $\rightarrow$ 84.4%) | 6/12 $\rightarrow$ 4/12 (50.0% $\rightarrow$ 33.3%) | 2 (`miss_func_0`, `long_context_17`) | Eliminated `miss_func_3` collapse; Turn-0 schemas still omitted unlocked tools (`miss_func_0`) |
| **V3b** | `RUNTIME_AVAILABLE_TOOLS` via `involved_classes`, `unlocked_runtime_tool_deleted`, `identifier_corrupted_by_patch`, prefix/identifier guardrails | 33/43 $\rightarrow$ 37/43 (76.7% $\rightarrow$ 86.0%) | **5/12 $\rightarrow$ 5/12** (41.7% $\rightarrow$ 41.7%) | **0** | Eliminated regressions completely; blocked 3 harmful multi-patch edits via `extra_penalty` |
| **V4** | Simulated **Mock Environment State Diff** (`_diff_mock_instances`), **Mock Execution Trace** (`run_mock_execution_with_trace`), **Online Duplicate-Error Circuit Breaker**, and **Closed-Loop Turn Re-Rollout** (`_ReplaySeededHandler`) | 31/39 $\rightarrow$ 32/39 (79.5% $\rightarrow$ 82.1%) | **5/12 $\rightarrow$ 5/12** (41.7% $\rightarrow$ 41.7%) | **0** | Zero regressions (`24/24` unit tests passed); cleared runtime penalties (`base_1` `-1->0`, `long_context_3` `-2->0`, `miss_param_3` `-9->-3`) |
| **V5** *(on V4 baselines)* | Fixed `_ReplaySeededHandler._query_FC()` `(resp, 0.0)` return tuple; added `analyze_state_diff_issues()` & `infer_fail_turn()` | **31/39 $\rightarrow$ 35/39** (79.5% $\rightarrow$ **89.7%**) | 5/12 $\rightarrow$ 4/12 (41.7% $\rightarrow$ 33.3%) | 2 (`base_1`, `miss_param_11`) | **First truncated-episode rescue (`FAIL -> PASS`)**: `multi_turn_miss_param_3` recovered `2/3 -> 3/3` turns and passed BFCL |
| **V5.1** *(on V4 baselines)* | Restricted `should_reroll` (skip when Prop=100% & no `state_issues`/truncation); removed prior `state_diff` hints; added deterministic `tag_duplicated_into_content` guard | **31/39 $\rightarrow$ 33/39** (79.5% $\rightarrow$ **84.6%**) | **5/12 $\rightarrow$ 5/12** (41.7% $\rightarrow$ 41.7%) | **0** | **Restored 0/5 regressions**: preserved both `base_1` and `miss_param_11` (`PASS->PASS`); `25/25` unit tests passed |

### B. Key Insights From V1–V5.1
1. **Deterministic Guardrails Outperform Prompt-Only Rules**: Adding explicit validator checks (`turn_emptied_by_patch`, `unlocked_runtime_tool_deleted`, `identifier_corrupted_by_patch`, and `tag_duplicated_into_content`) inside `extra_penalty` monotonically eliminated every `PASS -> FAIL` regression (`0/5` in V3b, V4, and V5.1).
2. **Closed-Loop Re-Rollout Can Rescue Truncated Dialogues**: Replaying verified prefix turns deterministically and re-rolling from `fail_turn` successfully rescued `multi_turn_miss_param_3` from a truncated `2/3`-turn failure into an official BFCL `PASS` in V5, while gating `should_reroll` in V5.1 prevented unnecessary re-rollouts from destabilizing already passing tasks (`multi_turn_base_1`).
3. **Remaining Multi-Turn Ceiling**: Full recovery of truncated multi-turn episodes (`base_10` `2/5`, `miss_func_0` `4/5`) and exact report-prefix content mismatches (`long_context_17`) remains bounded by `gemini-3.5-flash-lite` single-turn tool-syntax retries under tight step budgets.

---

## 11. Summary of Verified Fixes & Future Work

Across the full project lifecycle, the structural fixes identified in our initial BFCL audits were progressively implemented and verified in [`BFCL_PROMPT_COMPARISON_RESULTS.md`](./BFCL_PROMPT_COMPARISON_RESULTS.md):
1. **Dynamic Multi-Turn Schema Awareness (`RUNTIME_AVAILABLE_TOOLS`)** $\rightarrow$ Verified in **V3b**, eliminating false-positive unlisted-tool deletions.
2. **Empty-Turn & Tag-Duplication Guards (`turn_emptied_by_patch`, `tag_duplicated_into_content`)** $\rightarrow$ Verified in **V3a / V5.1**, reducing `PASS -> FAIL` regressions to **0 / 5**.
3. **Monotonic Rollback & State-Diff / Re-Rollout Loop (`score = (#pass, -fail, -penalty)`)** $\rightarrow$ Verified in **V4 / V5 / V5.1**, lifting `SUBSET_12` property tests to **84.6%–89.7%** with zero BFCL regressions in V5.1 while enabling truncated-episode recovery.
4. **Remaining Open Work**: Evaluating V5.1 across all 80 BFCL tasks and pairing closed-loop re-rollout with stronger base tool-calling models to break through the 41.7%–58.3% multi-turn generation ceiling.
