# FaultDetection_using_AgenticAI: Extended AgentCoder 2.0

> Fault Detection and Code Generation using Agentic AI with Formal Specifications & Property-Based Testing (20-Credit Course Project).

This project contains both the baseline vanilla AgentCoder (`Vanilla_Method/`) and the **Extended AgentCoder 2.0** framework integrating pre-code test planning, formal specifications, executable unit tests, and property-based testing across benchmarks: **MBPP**, **DS-1000**, **API-Bank**, **BigCodeBench**, and selected **BFCL** categories.

## Architecture

```mermaid
flowchart TD
    A["System + User Prompt<br/><b>(Requirement Analysis)</b>"] --> P["Pre-code Test Planner<br/><b>(Test Case Design)</b>"]
    P --> B["Code Generation<br/><b>(Implementation)</b>"]
    
    %% Parallel Testing Tracks
    B --> C["Unit Test Generator<br/><b>(Testing II)</b>"]
    B --> D["Formal Specification Generation<br/><b>(Testing I)</b>"]
    
    D --> E["Property Based Test Generator<br/><b>(Testing II)</b>"]
    
    %% Merging into Test Execution
    C --> F["Test Execution<br/><b>(Testing III)</b>"]
    E --> F
    
    %% Final Ground Truth Comparison
    F --> G["Ground Truth Comparison<br/><b>(Benchmark Pass / Fail Evaluation)</b>"]
```

### Stage Summary

- **Requirement Analysis**: Transforms task description into concise, implementation-independent constraints.
- **Code Generation (Implementation)**: Produces the Python candidate implementation.
- **Pre-code Test Planner**: Identifies observable cases from the solver-facing task before code generation; this plan is passed to the implementation agent.
- **Unit Test Generator (Testing II)**: After implementation, generates executable example-based unit tests from requirements, signature, and candidate code.
- **Formal Specification Generation (Testing I)**: Produces structured formal contracts (Preconditions, Postconditions, Invariants).
- **Property-Based Test Generator (Testing II)**: Produces Hypothesis property-based tests from the formal specification.
- **Test Execution (Testing III)**: Executes the implementation against both test branches.
- **Ground Truth Comparison**: Evaluates the candidate against reference benchmark test suite in isolated subprocess.


## Relationship to AgentCoder

This repository keeps the original multi-agent shape of AgentCoder:
- programmer agent
- test generation
- execution
- refinement loop

What changes in the extended mode is the test source:
- baseline mode keeps a classic AgentCoder-style code → tests → execute → refine loop (also found in `Vanilla_Method/`)
- extended mode inserts formal specification generation before both test branches

## LLM-Formal-Spec integration

The formal-spec stage is implemented in `formal_spec/pipeline.py` and `formal_spec/adapter.py`.

The adapted pipeline uses the same three conceptual stages as the source repository:
1. annotation
2. lifting
3. translation

The adapter consumes the task text and emits a structured specification object containing fields such as:
- operationId
- operationName
- actionable_sentences
- lifted_nl
- LABEL
- Precondition
- Function
- Postcondition

Validation is schema-based and retry-aware:
- JSON parsing is enforced
- required fields are checked
- invalid outputs trigger repair attempts up to the configured retry limit

## Benchmark Handling

- **MBPP**: Handled via `dataset/mbpp_loader.py` and `evaluation/evaluator.py`.
- **DS-1000**: Handled via `dataset/ds1000_loader.py` and `evaluation/ds1000_evaluator.py`.
- **API-Bank**: Multi-turn dialogue evaluation via `dataset/api_bank_loader.py` and `evaluation/api_bank_evaluator.py`.
- **BigCodeBench**: Handled via `dataset/bigcodebench_loader.py` and `evaluation/bigcodebench_evaluator.py`.

All LLM-backed stages receive a separate, allow-listed generation view rather than the loaded benchmark record. Reference solutions, hidden tests, evaluation contexts, target labels/parameters from evaluator fields, and original dataset IDs are not copied from solver prompts (information in the benchmark's actual task prompt remains available as intended). API-Bank's test-generation agents receive only a wrapper signature; the ground-truth-configured evaluator is attached later by the local test executor.

### BFCL: mock-backed multi-turn categories

The BFCL adapter runs only `multi_turn_base`, `multi_turn_miss_func`, `multi_turn_miss_param`, and `multi_turn_long_context`. It loads the official prompt entries for generation and does not load `possible_answer` gold trajectories until the selected model responses for a category have been saved. It uses BFCL's OpenAI-compatible handler and official multi-turn checker for local mock execution and scoring; tool results returned during a conversation remain visible to later turns as required by the benchmark.

BFCL evaluates tool-call trajectories rather than generated Python implementations. Its extended test track now generates a formal specification from only the user turns and available tool schemas, generates deterministic pytest property checks from that specification, and executes those checks against the saved model-generated trajectory. BFCL's official state/response checker is run separately against the benchmark mock environment. No Hypothesis strategies or hidden gold trajectories are used by the BFCL property-test track. The run summary reports the BFCL score, formal-spec validation, pytest results, and combined pipeline pass counts separately.

BFCL's pinned dependencies conflict with the main environment's OpenAI SDK version, so install it into its own Python 3.10 or 3.12 environment:

```powershell
py -3.12 -m venv ".\Agent Coder 2.0\.venv-bfcl"
& ".\Agent Coder 2.0\.venv-bfcl\Scripts\python.exe" -m pip install -r "Agent Coder 2.0\requirements-bfcl.txt"
```

Run from `Agent Coder 2.0`. First use `--limit 5` as a smoke test; the limit applies to each category. Omit `--limit` to run all 200 tasks in each category. The single-line progress display counts completed tasks across the selected categories and shows an ETA based on complete task durations, including formal-spec and pytest stages. `--resume` reuses matching model responses, specifications, generated pytest modules, and pytest reports.

```powershell
& '..\.venv\Scripts\python.exe' -u '.\main.py' `
  --dataset bfcl `
  --bfcl-python '.\.venv-bfcl\Scripts\python.exe' `
  --bfcl-categories multi_turn_base multi_turn_miss_func multi_turn_miss_param multi_turn_long_context `
  --limit 5 `
  --test-timeout-seconds 30 `
  --output-dir '.\runs' `
  --resume
```

Remove the `--limit 5` line for the full 800-task run. Per-task model responses, formal specs, generated `property_tests.py`, pytest results, and official category summaries are saved below `runs\bfcl`. The main project Python interpreter runs pytest; the isolated BFCL interpreter is used for BFCL generation and scoring.

### BFCL Multi-Turn Benchmark: Two-Stage Category-Guided Specific Repair Results

The BFCL multi-turn benchmark pipeline has been enhanced with a two-stage diagnostic and repair architecture:
1. **JSON Feedback Ingestion**: Test failure diagnostics are parsed directly from [`property_test_results.json`](file:///c:/Users/aadit/work/clg/20%20credit/FaultDetection_using_AgenticAI/Agent%20Coder%202.0/runs/bfcl/multi_turn_base/analysis/e3d02dc88924d05935ea7d16980da0b9f248036f56f0a4cfd5db065eb9748a9b/property_test_results.json) for each individual testcase.
2. **Category Sorting Prompt (Prompt 1)**: Executed via [`agents/bfcl_category_agent.py`](file:///c:/Users/aadit/work/clg/20%20credit/FaultDetection_using_AgenticAI/Agent%20Coder%202.0/agents/bfcl_category_agent.py) and [`prompts/bfcl_category_prompt.txt`](file:///c:/Users/aadit/work/clg/20%20credit/FaultDetection_using_AgenticAI/Agent%20Coder%202.0/prompts/bfcl_category_prompt.txt) to classify the interaction into one of the four official benchmark categories (`multi_turn_base`, `multi_turn_miss_func`, `multi_turn_miss_param`, `multi_turn_long_context`) and establish category-specific repair directives. Saved to [`category_classification.json`](file:///c:/Users/aadit/work/clg/20%20credit/FaultDetection_using_AgenticAI/Agent%20Coder%202.0/runs/bfcl/multi_turn_base/analysis/e3d02dc88924d05935ea7d16980da0b9f248036f56f0a4cfd5db065eb9748a9b/category_classification.json).
3. **Specific Feedback Repair Prompt (Prompt 2)**: Executed via [`agents/bfcl_repair_agent.py`](file:///c:/Users/aadit/work/clg/20%20credit/FaultDetection_using_AgenticAI/Agent%20Coder%202.0/agents/bfcl_repair_agent.py) and [`prompts/bfcl_repair_prompt.txt`](file:///c:/Users/aadit/work/clg/20%20credit/FaultDetection_using_AgenticAI/Agent%20Coder%202.0/prompts/bfcl_repair_prompt.txt) to perform conservative surgical repair with category awareness (e.g. forbidding tool hallucination on `miss_func`). Saved to [`repaired_response.json`](file:///c:/Users/aadit/work/clg/20%20credit/FaultDetection_using_AgenticAI/Agent%20Coder%202.0/runs/bfcl/multi_turn_base/analysis/e3d02dc88924d05935ea7d16980da0b9f248036f56f0a4cfd5db065eb9748a9b/repaired_response.json).

#### Head-to-Head Comparison: New Run vs. Previous Runs (Official BFCL Multi-Turn Checker)

| Benchmark Category | Tasks | Raw Unrepaired Baseline (A0) | Previous Monolithic Repair | New Two-Stage Category-Guided Specific Repair | Property Tests Passed |
|:---|:---:|:---:|:---:|:---:|:---:|
| `multi_turn_base` | 20 | 9 / 20 (45.0%) | 9 / 20 (45.0%) | **9 / 20 (45.0%)** | 18 / 20 (90.0%) |
| `multi_turn_miss_func` | 20 | 5 / 20 (25.0%) | 4 / 20 (20.0%) | **0 / 20 (0.0%)** | 3 / 20 (15.0%) |
| `multi_turn_miss_param` | 20 | 4 / 20 (20.0%) | 4 / 20 (20.0%) | **3 / 20 (15.0%)** | 11 / 20 (55.0%) |
| `multi_turn_long_context` | 20 | 8 / 20 (40.0%) | 8 / 20 (40.0%) | **7 / 20 (35.0%)** | 15 / 20 (75.0%) |
| **Total Benchmark** | **80** | **26 / 80 (32.5%)** | **25 / 80 (31.2%)** | **19 / 80 (23.8%)** | **47 / 80 (58.8%)** |

#### Category Sorting Classifier Confusion Matrix (33 Evaluated Tasks)

| Actual Ground-Truth Category | Pred: `multi_turn_base` | Pred: `multi_turn_miss_func` | Pred: `multi_turn_miss_param` | Pred: `multi_turn_long_context` | Total Failing Tasks |
|:---|:---:|:---:|:---:|:---:|:---:|
| `multi_turn_base` | 0 | 0 | 0 | 2 | 2 |
| `multi_turn_miss_func` | 2 | **13 (76.5%)** | 0 | 2 | 17 |
| `multi_turn_miss_param` | 8 | 0 | 0 | 1 | 9 |
| `multi_turn_long_context` | 4 | 0 | 0 | 1 | 5 |
| **Total** | 14 | 13 | 0 | 6 | **33** |

### Running Benchmarks

#### Run a single task
```bash
python main.py --dataset mbpp --task-id 42 --mode extended
```

#### Run a subset
```bash
python main.py --dataset mbpp --split test --limit 10 --mode extended
```

#### Run the baseline
```bash
python main.py --dataset mbpp --split test --limit 10 --mode baseline
```

#### Run the agentic API-Bank pipeline with visible progress
```powershell
$ErrorActionPreference = 'Continue'
Push-Location 'Agent Coder 2.0'
try {
    $progressLog = Join-Path (Get-Location) 'modifed pipeline\progress.log'
    New-Item -ItemType Directory -Force -Path (Split-Path $progressLog) | Out-Null
    $python = '..\.venv\Scripts\python.exe'

    & $python -u main.py --dataset api_bank --level 1 --limit 5 --workers 1 --requests-per-minute 5 --output-dir 'modifed pipeline' 2>&1 | Tee-Object -FilePath $progressLog -Append
    if ($LASTEXITCODE -ne 0) { throw 'API-Bank level 1 sample run failed; see progress.log and run_summary.json.' }
}
finally {
    Pop-Location
}
```

For API-Bank Levels 1 and 2, each task passes through a requirement-analysis agent, an API-call generation agent, a formal-specification pipeline, a unit-test agent, a property-test agent that receives the validated formal spec, and the test executor. The canonical `evaluation/api_bank_evaluator.py` remains the official correctness gate. A task passes only when that evaluator, the executable unit suite, the Hypothesis property suite, and formal-spec validation all pass. Empty responses, invalid calls, and stage errors are recorded separately. The example command runs five Level-1 samples and stores its summary, progress log, and per-task artifacts under `modifed pipeline\api_bank_level_1`; use `--level 2` to run Level 2. `--resume` retries incomplete pipeline tasks.

#### Head-to-Head Comparison Table
```bash
python generate_benchmark_table.py
```

## Repository Structure

```
├── Vanilla_Method/          # Aaditya Gole's vanilla AgentCoder baseline
├── agents/                  # Multi-agent system (Programmer, Unit Test, Property Test, etc.)
│   ├── common.py
│   ├── programmer_agent.py
│   ├── property_test_agent.py
│   ├── requirement_analyzer.py
│   ├── test_executor.py
│   └── unit_test_agent.py
├── dataset/                 # Dataset loaders (MBPP, DS-1000, API-Bank, BigCodeBench)
├── evaluation/              # Benchmark evaluators
├── formal_spec/             # Formal specification generation and verification
├── llm/                     # LLM gateway client (Kilo, OpenAI compatible)
├── prompts/                 # Prompt templates
├── tests/                   # Core unit and integration test suite
├── utils/                   # Artifact management and logging
├── config.py                # Configuration and environment management
├── generate_benchmark_table.py
├── main.py                  # CLI entrypoint
├── requirements.txt
├── .env.example
└── .gitignore
```

## Notes

- The repository is configured for real LLM-backed runs through Kilo or another OpenAI-compatible provider.
- MBPP generation path does not consume reference solutions or benchmark tests.
- The formal-spec stage is adapted from the existing LLM-sts-pipeline structure.
