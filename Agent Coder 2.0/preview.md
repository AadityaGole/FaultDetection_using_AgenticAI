# BFCL Property-Test Preview

## Scope and status

This preview reports the **BFCL extended-track pilot**: the first five tasks in
each of `multi_turn_base`, `multi_turn_miss_func`, and
`multi_turn_miss_param`. Those 15 tasks have saved formal specifications and
generated pytest reports. The planned run covers 20 tasks (five per selected
category), but `multi_turn_long_context` is not included in the property-test
totals below: the latest saved run status is paused during response generation
for that category.

The extended pilot used `gemini-3.5-flash-lite` for trajectory generation,
formal specification, and property-test generation. A separate historical
BFCL-only run reported **49.5% (396/800)**. Keep that as the reported BFCL
benchmark result, but label it provisional: the historical analysis found an
evaluator integration defect affecting many failures, so 49.5% is not yet a
verified model-accuracy score. The existing 200-task `multi_turn_long_context`
summary belongs to that BFCL-only run, not the extended property-test pilot.

## Property-test pilot and joint pass

| Category | Tasks analyzed | Formal specs validated | Generated pytest suites pass | BFCL pass among pytest-passing tasks |
|---|---:|---:|---:|---:|
| `multi_turn_base` | 5 | 5/5 (100%) | 1/5 (20%) | 1/1 (100%) |
| `multi_turn_miss_func` | 5 | 5/5 (100%) | 1/5 (20%) | 0/1 (0%) |
| `multi_turn_miss_param` | 5 | 5/5 (100%) | 3/5 (60%) | 0/3 (0%) |
| **Total** | **15** | **15/15 (100%)** | **5/15 (33.3%)** | **1/5 (20%)** |

“Formal spec validated” is the pipeline's structural validation status; it does
not prove that the spec is complete or semantically correct. A pytest suite
passes only when all of its generated checks pass. The 49.5% BFCL-only result
is a separate historical benchmark figure, not a score for this 15-task pilot.

The **joint pass rate is 20% of the pytest-passing cases**: of the five tasks
whose generated pytest suites passed, one also passed BFCL's official checker
(`1 ÷ 5 = 20%`). This is intentionally not `1 ÷ 15`; the denominator is the
number of pytest passes. Do not mistake this conditional rate for BFCL's
benchmark accuracy. In the full 15-task pilot, the same intersection is 1/15
(6.7%), which answers a different question.

## BFCL result context and common failures

The separate BFCL-only report recorded **396/800 = 49.5%**. This is the
reported headline rate to retain for now, but it must be described as
**provisional/unverified** until the evaluator issue noted in
[`BFCL_RESULTS.md`](./BFCL_RESULTS.md) is fixed and the saved trajectories are
rescored. The generated pytest pass rate (**5/15 = 33.3%**) describes only the
extended pilot's generated test suites; it is not a BFCL accuracy score and
should not be combined with 49.5%.

In the completed 15-task extended pilot, BFCL's failure records most often
showed mock-state mismatches (8 cases), then execution-response mismatches (2),
and a response with too few turns (1). These patterns point to common
tool-using-agent problems:

- **Stateful workflow errors:** a call is plausible in isolation but the
  accumulated mock state is wrong because an action is missing, repeated, or
  applied to the wrong file/object.
- **Tool/argument/ordering errors:** the chosen tool or parameters do not
  produce the expected result, or calls do not preserve state across turns.
- **Incomplete trajectories:** the model emits explanatory text or stops
  rather than making the next required tool call and verifying the outcome.
- **Evaluation caveat:** the 49.5% historical result is provisional because
  evaluator integration errors were found. Correct the evaluator and rescore
  saved responses before attributing every historical failure to model quality.

## Why the generated pytest suites failed

Ten suites failed, containing 13 individual failed pytest cases; no suite timed
out in this pilot.

| Observed assertion issue | Failed test cases | Example |
|---|---:|---|
| Tests require task-specific actions, arguments, or invariants that are too narrowly stated or unsupported by the generated spec | 8 | Requiring `mkdir`/a particular move sequence, an invariant to exist, or an exact tool workflow |
| Tests assume a tool is available even though it is missing from the task's tool schema | 4 | `find`, `sort`, or `cat` is treated as a valid schema tool |
| Test directly indexes a missing tool schema and raises `KeyError` | 1 | `KeyError: 'sort'` |

These are failure signatures from the pytest traces, not a definitive judgment
that every assertion is invalid. Some task-specific failures may expose an
incorrect trajectory, but the generated test and its assumptions must be
checked against the user turns and available tool schemas before classifying
them as model defects.

In general, property tests fail for two different reasons that must not be
conflated:

1. **A real trajectory defect:** a required action is missing, an argument is
   wrong, or the observed behavior violates a requirement grounded in the task.
2. **A bad generated test/spec:** the test invents a tool, exact workflow, or
   invariant; overfits one interpretation; or assumes a specification field
   that structural validation never required.

This pilot has both kinds of signals. Its tests are generated from model
specifications and trajectories rather than an independent gold oracle, so a
passing test can miss a real error and a failing test can be invalid. The
15/15 spec-validation rate only means the specs passed the current structural
validator; it is not proof that their requirements are correct.

### Representative generated checks

- In `multi_turn_base`, a generated test required at least one formal
  invariant; the validated spec had no `invariants` entries. The test failed
  because it asserted a schema shape that was not guaranteed.
- In `multi_turn_miss_func`, a generated test required the `find` tool even
  though it was absent from the available tool schemas.
- In `multi_turn_miss_param`, a generated test required `tail(lines=20)` while
  the trajectory used `lines=10`. This is a meaningful mismatch candidate, but
  the task prompt and tool schema should be consulted before deciding which
  value is correct.

## What the failures suggest

1. **Validate the BFCL evaluator first.** Resolve the historical identifier/
   checker integration bug, regression-test state and response checking, then
   rescore saved trajectories without additional model calls. Keep the 49.5%
   historical number explicitly provisional until this is done.
2. **Ground every generated test assertion.** Require each tool, argument,
   sequence, and invariant to cite a user-turn requirement or available
   tool-schema field. Reject assertions for tools absent from the task schema.
3. **Separate test validity from model correctness.** Add static checks for
   invented tools, unsupported parameters, and schema assumptions; review
   failed suites against the task and BFCL checker instead of counting every
   generated-test failure as a model failure.
4. **Use an independent validation path.** Have a separate reviewer or
   deterministic task/schema rules audit the spec and test before execution;
   avoid letting the same model family define a requirement and certify it.
5. **Test stable properties, not one guessed solution.** Prefer generic
   invariants (well-formed calls, required parameters present, state/result
   consistency) over brittle exact call sequences unless the user request
   explicitly requires that sequence.
6. **Improve trajectory recovery.** After tool errors, require the agent to
   inspect the result/state, correct arguments or choose an available
   alternative, and continue until a task-level completion condition is met.
7. **Finish the long-context pilot.** Its extended specs and pytest summaries
   are not present in the current saved artifacts.

## Example: the selected `DataSet1.csv` response

The selected artifact is `multi_turn_base_15`, from the saved 200-response
BFCL response corpus—not one of the first five tasks in the current extended
pilot. Its saved model response contains tool-call outputs (`touch`, `echo`,
`pwd`, `cat`, `wc`, and `mean`) followed by this assistant text:

> “I apologize, but I'm encountering persistent issues creating the file ...”

The apology is part of the model-generated response, not a message from the
tool runner or proof that no API request occurred. The saved artifact shows
that model output was produced, including tool calls. However, the model then
reported the tools as broken and did not recover or complete the requested
workflow; the saved trajectory is therefore not a successful task solution.

So the calls were **not useless**: they are useful evidence for debugging and
scoring. But API activity is not equivalent to correct tool execution or task
completion. The historical BFCL score should not be inferred from this one
case.

## Artifact locations

- Per-category summary: `runs/bfcl/<category>/run_summary.json`
- Generated test source: `runs/bfcl/<category>/analysis/<task-hash>/property_tests.py`
- Pytest report: `runs/bfcl/<category>/analysis/<task-hash>/property_test_results.json`
- Formal-spec metadata: `runs/bfcl/<category>/analysis/<task-hash>/formal_spec_metadata.json`
- Latest run status: `runs/bfcl/bfcl_run_status.json`

The run-status checkpoint records `multi_turn_long_context_4` paused during
`response_generation`, with 15 of 20 pilot tasks complete. Resume after
provider quota is available to produce the remaining long-context analysis.
