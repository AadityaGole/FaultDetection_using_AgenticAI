# Phase 4: Achievable Gain Estimation & Roadmap to 35+ Passes

## 1. Executive Summary

Based on the forensic audit across **Bucket D (27 tasks)**, **Bucket C (20 tasks)**, **Bucket B (6 tasks)**, and **Bucket A (2 tasks)**, this document defines the concrete roadmap to scale from our current **25 / 80 (31.3%)** baseline to **37 - 46 passes (46.3% - 57.5%)**, safely exceeding the **35+ target**.

Crucially, every proposed intervention strictly obeys the **no-leakage constraint**: using only the user conversation, tool schemas, model trajectories, and outputs from executing on the local simulated backends.

---

## 2. Comprehensive Intervention Analysis Matrix

| Intervention | Mechanism & Leakage-Free Data Used | Plausible Failing Tasks (Target Task IDs) | Task Count | Confidence | Cost |
|---|---|---|:---:|:---:|:---:|
| **1. Structural Validator + Per-Turn Regeneration** | Flags `turn_count` mismatch; clamps max sub-steps to 5 per turn to prevent recursive 21-call hallucination loops; regenerates only missing turns from user query. | `multi_turn_base_10`, `multi_turn_base_16`, `multi_turn_miss_func_9`, `multi_turn_miss_func_10`, `multi_turn_miss_func_12`, `multi_turn_miss_func_16`, `multi_turn_miss_func_19`, `multi_turn_miss_param_2`, `multi_turn_miss_param_9`, `multi_turn_miss_param_10`, `multi_turn_long_context_10` | 11 | **Medium**<br>*(Turn 0 is already valid; fixes early truncation)* | **M** |
| **2. Local Backend Execution Feedback** | Executes candidate calls on local simulated classes (`GorillaFileSystem`, `TwitterAPI`); catches runtime mock errors (`FileNotFoundError`, `invalid directory`) and provides diagnostics to repair agent. | `multi_turn_base_0`, `multi_turn_base_4`, `multi_turn_miss_param_0`, `multi_turn_miss_param_4`, `multi_turn_miss_param_16`, `multi_turn_long_context_6`, `multi_turn_miss_param_3`, `multi_turn_miss_func_4` | 8 | **High**<br>*(Unambiguous runtime feedback without ground truth)* | **M** |
| **3. Stronger Property Tests with Mutation Filter** | Replaces superficial presence checks with value-binding assertions (user literals $\rightarrow$ parameters); rejects non-discriminating property tests that pass when calls are mutated. | `multi_turn_base_6`, `multi_turn_base_8`, `multi_turn_miss_func_18`, `multi_turn_miss_param_6`, `multi_turn_miss_param_17`, `multi_turn_miss_param_18`, `multi_turn_long_context_8`, `multi_turn_long_context_11`, `multi_turn_long_context_16`, `multi_turn_long_context_18` | 10 | **Medium**<br>*(Forces critic to flag previously hidden semantic bugs)* | **M** |
| **4. Best-of-N Candidate Patching** | Samples $N=3$ surgical argument patches for failing calls and selects candidate that passes property tests and produces 0 backend runtime errors. | `multi_turn_miss_func_13`, `multi_turn_miss_func_14`, `multi_turn_miss_param_8`, `multi_turn_long_context_4` | 4 | **Medium**<br>*(Eliminates single-shot argument sampling variance)* | **S** |
| **5. Calibrated SPEC_ERROR Guardrail** | Prohibits classifying a failure as `SPEC_ERROR` if the tool call produced an active runtime backend execution exception. | `multi_turn_miss_param_14`, `multi_turn_miss_func_6` | 2 | **High**<br>*(Simple determinism guardrail)* | **S** |

---

## 3. Net Pass Projection (De-duplicated)

To avoid double-counting tasks that benefit from multiple interventions, tasks are assigned to their primary resolution stage:

```mermaid
flowchart TD
    Base["Current Baseline: 25 Passes"] --> I1["+4 to +7 Passes: Structural Validator + Clamped Regeneration"]
    I1 --> I2["+3 to +5 Passes: Backend Execution Feedback"]
    I2 --> I3["+3 to +5 Passes: Value-Binding Property Invariants"]
    I3 --> I4["+1 to +2 Passes: Best-of-N Patch Selection"]
    I4 --> I5["+1 to +2 Passes: Calibrated SPEC_ERROR Guardrail"]
    I5 --> Final["Total Target: 37 (Conservative) to 46 (Optimistic)"]
```

### Projected Pass Rates:

| Metric | Conservative Estimate | Optimistic Estimate |
|---|:---:|:---:|
| **Baseline Pass Count** | 25 / 80 (31.3%) | 25 / 80 (31.3%) |
| **Intervention 1 Gain** (Structural Turn Recovery) | +4 | +7 |
| **Intervention 2 Gain** (Execution Error Feedback) | +3 | +5 |
| **Intervention 3 Gain** (Value-Binding Invariants) | +3 | +5 |
| **Intervention 4 Gain** (Best-of-N Patch Selection) | +1 | +2 |
| **Intervention 5 Gain** (Calibrated SPEC_ERROR Rule) | +1 | +2 |
| **Net New Passing Tasks** | **+12 tasks** | **+21 tasks** |
| **Final Projected Score** | **37 / 80 (46.3%)** | **46 / 80 (57.5%)** |
| **Exceeds 35+ Target?** | **YES (+2 above goal)** | **YES (+11 above goal)** |

---

## 4. Recommended Build Order

1. **Step 1: Structural Turn Validator & Clamped Step Budget (Effort: S, Impact: +4-7)**
   - Integrate `structural_validator.py` as an immediate gate. Clamp per-turn tool calls to max 5 to prevent infinite 21-call exploration loops.
2. **Step 2: Execution Feedback Loop (Effort: M, Impact: +3-5)**
   - Execute trajectory on local simulation classes (`GorillaFileSystem`, `TwitterAPI`) and feed runtime exceptions into repair agent.
3. **Step 3: Value-Binding & Mutation-Filtered Property Critic (Effort: M, Impact: +3-5)**
   - Synthesize parameter-literal binding assertions and reject property test suites that pass mutant trajectories.
4. **Step 4: Best-of-N Candidate Sampling (Effort: S, Impact: +1-2)**
   - Generate 3 surgical patch candidates and filter by execution success.
