# Hallucination Prompt Ablation Study (16-Task Balanced Subset)

- **Model**: `gemini-3.1-flash-lite`
- **Subset**: 16 tasks (8 originally A0-passing + 8 originally A0-failing across all 4 categories, all with property test failures)

## Overall Accuracy on Subset

| Condition | Passed / 16 | Accuracy | Broken (A0 Pass -> Fail) | Fixed (A0 Fail -> Pass) | Total Patches Applied |
|:---|:---:|:---:|:---:|:---:|:---:|
| **A0 (Raw Unrepaired)** | 8 / 16 | 50.0% | 0 | 0 | 0 |
| **Strict Prompt (With 'No Hallucinations')** | 3 / 16 | 18.8% | 5 | 0 | 18 |
| **Relaxed Prompt (No 'Hallucinations' Mention)** | 3 / 16 | 18.8% | 5 | 0 | 17 |

## Task-by-Task Breakdown

| Task ID | Group | A0 | Strict (With Rule) | Relaxed (No Rule) | Strict Patches | Relaxed Patches | Relaxed Prop Passed |
|:---|:---|:---:|:---:|:---:|:---:|:---:|:---:|
| `multi_turn_base_1` | A0_PASSED | PASS | PASS | PASS | 0 | 0 | FAIL |
| `multi_turn_long_context_1` | A0_PASSED | PASS | PASS | PASS | 2 | 2 | FAIL |
| `multi_turn_long_context_17` | A0_PASSED | PASS | FAIL | FAIL | 1 | 1 | PASS |
| `multi_turn_miss_param_1` | A0_PASSED | PASS | PASS | PASS | 1 | 1 | PASS |
| `multi_turn_miss_param_11` | A0_PASSED | PASS | FAIL | FAIL | 1 | 1 | PASS |
| `multi_turn_miss_func_3` | A0_PASSED | PASS | FAIL | FAIL | 1 | 1 | FAIL |
| `multi_turn_miss_func_7` | A0_PASSED | PASS | FAIL | FAIL | 2 | 2 | PASS |
| `multi_turn_miss_func_11` | A0_PASSED | PASS | FAIL | FAIL | 1 | 1 | PASS |
| `multi_turn_base_10` | A0_FAILED | FAIL | FAIL | FAIL | 1 | 1 | FAIL |
| `multi_turn_long_context_2` | A0_FAILED | FAIL | FAIL | FAIL | 0 | 0 | FAIL |
| `multi_turn_long_context_4` | A0_FAILED | FAIL | FAIL | FAIL | 1 | 1 | FAIL |
| `multi_turn_miss_func_0` | A0_FAILED | FAIL | FAIL | FAIL | 1 | 0 | FAIL |
| `multi_turn_miss_func_4` | A0_FAILED | FAIL | FAIL | FAIL | 2 | 2 | PASS |
| `multi_turn_miss_func_13` | A0_FAILED | FAIL | FAIL | FAIL | 1 | 1 | FAIL |
| `multi_turn_miss_param_3` | A0_FAILED | FAIL | FAIL | FAIL | 2 | 2 | PASS |
| `multi_turn_miss_param_14` | A0_FAILED | FAIL | FAIL | FAIL | 1 | 1 | PASS |
