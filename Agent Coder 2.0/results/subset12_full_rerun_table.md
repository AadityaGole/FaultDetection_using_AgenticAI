# SUBSET_12 Full Pipeline Rerun Results

- **Code Generation / Formal Spec / Property Tests**: `gemini-3.5-flash-lite`
- **Category Classification / Repair (`bfcl_repair_prompt.txt`)**: `gemini-3.1-flash-lite`
- **BFCL Passed Before Refinement**: 5 / 12
- **BFCL Passed After Refinement**: 4 / 12

| Problem no. | Number of property tests passed before refinement | Official BFCL checker result before refinement | Number of property tests passed after refinement | Official BFCL checker result after refinement |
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
