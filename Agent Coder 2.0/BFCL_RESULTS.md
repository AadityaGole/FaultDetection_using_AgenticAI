# BFCL Mock-Backed Multi-Turn Results

## Executive summary

The completed run contains all **800 selected tasks**: 200 tasks from each of the four mock-backed BFCL categories. The saved summaries report **396/800 (49.5%)** as passing, but investigation of a representative failure found an evaluator integration defect that invalidates this as a trustworthy model-accuracy score. Every category has a saved summary and exactly 200 unique task IDs (`<category>_0` through `<category>_199`).

| Category | Tasks | Checker-reported pass | Checker-reported rate | Failed |
|---|---:|---:|---:|---:|
| `multi_turn_base` | 200 | 111 | 55.5% | 89 |
| `multi_turn_miss_func` | 200 | 98 | 49.0% | 102 |
| `multi_turn_miss_param` | 200 | 84 | 42.0% | 116 |
| `multi_turn_long_context` | 200 | 103 | 51.5% | 97 |
| **Total** | **800** | **396** | **49.5%** | **404** |

The run used `liquid/lfm-2.5-2.6b:free` for all four categories. Treat the table as the checker output for this run, **not as a valid model benchmark result**, until the evaluator integration issue described below is corrected and the run is rescored.

## Failure analysis

The 404 failed task records in the saved official-evaluator summaries fall into these buckets:

| Failure bucket | Count | Share of all failures | Interpretation |
|---|---:|---:|---|
| Evaluator-generated Python instance name caused `invalid syntax` when executing a decoded call | 384 | 95.0% | A model-name colon survives BFCL's identifier sanitization; the checker-generated expression is invalid before the mock tool runs. |
| Tool execution results did not match the expected results | 19 | 4.7% | Calls ran, but the resulting values or state did not satisfy the expected trajectory. |
| Model response had fewer turns than the expected trajectory | 1 | 0.2% | The response stopped before completing the multi-turn task. |

For the 384 syntax failures, the visible empty-response error is a downstream symptom. The saved evaluator trace for the representative case shows a valid decoded call followed by a syntax error in the evaluator's generated execution expression; it does not establish that the model's tool-call syntax was malformed.

## Representative failed case: `multi_turn_base_43`

Artifact: `runs/bfcl/multi_turn_base/responses/0c397055e5ffccf4836a1217b88eea50cdf0fec224329917389bae6baed4b2bb.json`.

The user asked the model to list the current directory including hidden entries, find `annual_report.txt`, read it, then log in as `USR001` and message `USR002` with the contents. The saved trace shows the model emitted `ls` with `a=true`; BFCL decoded this successfully as `ls(a=True)`. The official checker then reported `Error during execution: invalid syntax (<string>, line 1)`. It repeated similar failures for `find`, `pwd`, and `message_login`.

The root cause is reproducible from BFCL's mock evaluator code:

1. The runner passes the configured model name `liquid/lfm-2.5-2.6b:free` to `multi_turn_checker`.
2. BFCL builds a Python instance identifier from that model name and sanitizes only `-`, `.`, and `/`; it leaves `:`.
3. The checker therefore tries to evaluate an expression like `liquid_lfm_2_5_2_6b:free_multi_turn_base_43_GorillaFileSystem_instance.ls(a=True)`, which Python rejects as invalid syntax.

This makes the 384 syntax-error failures evaluator/integration failures, not evidence of invalid model calls. The task also contains genuine model weaknesses: it repeats the same `ls` call, emits an unsupported `pd()` call, and eventually apologizes instead of completing the task. In the final turn it calls `message_login` but does not issue the requested `send_message`. Because the file lookup/read stage never succeeds, the later task behavior is partly downstream of the evaluator bug. Correct final scoring requires fixing the identifier issue and rerunning evaluation on the saved responses before making claims about model accuracy.

`multi_turn_miss_param` is the weakest category at 42.0%, 13.5 percentage points below `multi_turn_base`. `multi_turn_long_context` scored 51.5%, so this run alone does **not** establish a general long-context degradation. Further diagnosis should compare errors by task and turn depth rather than infer a context-length trend from category averages.

## Method and integrity checks

- Inspected the four `run_summary.json` files and all category response directories under `runs/bfcl/`.
- Confirmed 200 response artifacts and 200 unique expected task IDs in each category.
- Confirmed all 800 response files parse as JSON and contain a non-empty result list.
- The summaries identify the official BFCL multi-turn checker and set `gold_loaded_after_generation` to `true`. The runner loads prompt entries for generation, saves each model response, and only then loads that category's gold trajectories for scoring.
- BFCL is a tool-call benchmark: the model generates calls and BFCL executes them against local mock tools. It does not generate standalone Python implementations, so this BFCL score does not measure the Python unit/property-test stages used by the code-generation benchmarks.

## Architecture assessment

### What is working

1. **Generation is kept separate from gold evaluation.** The result summaries confirm that gold trajectories were loaded after generation. This preserves the intended answer-blind boundary.
2. **Task-level recovery is useful.** Responses are written atomically per task, and `--resume` can reuse saved responses with matching fingerprints. The 800 completed artifacts provide a durable record of the run.
3. **Scoring uses BFCL's evaluator.** Passing is based on BFCL's multi-turn checker rather than a locally invented proxy metric.

### Main weaknesses and recommended work

1. **Fix and regression-test evaluator identifier sanitization before trusting scores.** Use a safe internal evaluator identifier independent of the display/provider model name, or sanitize every non-identifier character. Keep the human-readable configured model name in the report. Add a test that executes a mock method with `liquid/lfm-2.5-2.6b:free` as the model name, then rescore saved responses without making API calls.
2. **Keep model quality separate from evaluator correctness.** After rescoring with valid mock execution, bucket genuine failures by decode/parse failure, unknown function, argument mismatch, execution result mismatch, missing turn, and incomplete response. Then decide whether the model's native tool calling is the main bottleneck.
3. **Decode failures lose useful diagnostics.** In `bfcl_pipeline_runner.py`, decode exceptions are caught and skipped. Record the exception type and a bounded diagnostic per failed step, while preserving official pass/fail behavior.
4. **Provider failures stop the run abruptly.** A prior attempt received a provider `403` challenge. Per-task atomic saves make restart possible, but the runner does not checkpoint the active task's error state or distinguish retryable transport failures from a provider challenge. Add bounded retries/backoff for transient errors, stop immediately with a clear actionable error for non-retryable `403` challenges, and preserve a machine-readable interrupted-run status. Do not retry a challenge indefinitely.
5. **Run summaries have limited operational provenance.** They record model name and score, but not elapsed time, request/response counts, per-task latency, token usage, provider/model revision, BFCL package version, or a run ID. Add a run manifest and aggregate operational metrics (never API keys) so scores can be reproduced and cost/runtime compared.
6. **Resume fingerprints can be strengthened.** The task fingerprint currently covers category, model name, and prompt. It does not identify the BFCL/library version or runner behavior. Include relevant dataset/evaluator and generation-configuration versions in the run manifest/fingerprint, and reject mixed or stale checkpoints explicitly.
7. **BFCL runner behavior needs focused automated tests.** Add mocked tests for answer-blind loading order, response checkpointing, resume after a mid-run exception, identifier sanitization, 403 handling, and evaluator diagnostic reporting. These protect the benchmark adapter without requiring paid/live API calls.
8. **Throughput is sequential.** Tasks are processed one at a time. Bounded concurrency could improve throughput after evaluator correctness and provider rate limits are measured, but should be optional and rate-limited; multi-turn calls within a single task must retain their dependency order.

## Recommended next steps

1. Preserve the 800 generated responses; they can be rescored without paying for new model calls.
2. Correct the evaluator's model-name-to-instance-name sanitization and add a regression test.
3. Rescore the saved 800 responses and replace the checker-only figures above with validated scores and failure buckets.
4. Only then run controlled model comparisons on the same 800 tasks and assess category/turn-level behavior.

## Source artifacts

- `runs/bfcl/multi_turn_base/run_summary.json`
- `runs/bfcl/multi_turn_miss_func/run_summary.json`
- `runs/bfcl/multi_turn_miss_param/run_summary.json`
- `runs/bfcl/multi_turn_long_context/run_summary.json`
- `bfcl_pipeline_runner.py`
