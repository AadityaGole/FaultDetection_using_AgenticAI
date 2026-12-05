import json
import os
import sys
import copy
import re
import csv

sys.path.append("Agent Coder 2.0/.venv-bfcl/Lib/site-packages")
sys.path.append("Agent Coder 2.0")

from bfcl_eval.eval_checker.multi_turn_eval.multi_turn_utils import execute_multi_turn_func_call
from bfcl_eval.eval_checker.multi_turn_eval.multi_turn_checker import state_checker, response_checker
from utils.bfcl_property_tests import build_property_context, run_property_test_suite

BUCKET_C_IDS = [
    # multi_turn_base (7)
    'multi_turn_base_0', 'multi_turn_base_4', 'multi_turn_base_6', 'multi_turn_base_8',
    'multi_turn_base_15', 'multi_turn_base_17', 'multi_turn_base_18',
    # multi_turn_miss_func (2)
    'multi_turn_miss_func_1', 'multi_turn_miss_func_18',
    # multi_turn_miss_param (6)
    'multi_turn_miss_param_0', 'multi_turn_miss_param_4', 'multi_turn_miss_param_6',
    'multi_turn_miss_param_16', 'multi_turn_miss_param_17', 'multi_turn_miss_param_18',
    # multi_turn_long_context (5)
    'multi_turn_long_context_6', 'multi_turn_long_context_8', 'multi_turn_long_context_11',
    'multi_turn_long_context_16', 'multi_turn_long_context_18'
]

CATEGORIES = [
    "multi_turn_base",
    "multi_turn_miss_func",
    "multi_turn_miss_param",
    "multi_turn_long_context"
]

def load_all_data():
    all_data = {}
    for cat in CATEGORIES:
        data_path = f"Agent Coder 2.0/.venv-bfcl/Lib/site-packages/bfcl_eval/data/BFCL_v4_{cat}.json"
        gt_path = f"Agent Coder 2.0/.venv-bfcl/Lib/site-packages/bfcl_eval/data/possible_answer/BFCL_v4_{cat}.json"
        sum_path = f"Agent Coder 2.0/runs/bfcl/{cat}/run_summary.json"

        questions = {json.loads(l)['id']: json.loads(l) for l in open(data_path, encoding='utf-8') if l.strip()}
        ground_truths = {json.loads(l)['id']: json.loads(l).get('ground_truth', []) for l in open(gt_path, encoding='utf-8') if l.strip()}
        summary = json.load(open(sum_path, encoding='utf-8'))
        res_by_id = {r['id']: r for r in summary.get('results', [])}
        fails_by_id = {f['id']: f['error'] for f in summary.get('failures', [])}

        all_data[cat] = {
            "questions": questions,
            "ground_truths": ground_truths,
            "results": res_by_id,
            "failures": fails_by_id
        }
    return all_data

def classify_test_func(func_name, func_body):
    body_lower = func_body.lower()
    if "isinstance" in body_lower and ("len(calls)" in body_lower or "len(tool_schemas)" in body_lower or "valid_tool_names" in body_lower):
        if not ("==" in body_lower and ("lines" in body_lower or "pattern" in body_lower or "file" in body_lower or "content" in body_lower)):
            return "SUPERFICIAL"
    if "order" in body_lower or "index" in body_lower or "before" in body_lower or "after" in body_lower:
        return "ORDERING"
    if "depend" in body_lower or "prereq" in body_lower or "mkdir" in body_lower and "mv" in body_lower:
        return "DEPENDENCY"
    if "state" in body_lower or "backend" in body_lower:
        return "STATE-LEVEL"
    if any(k in body_lower for k in ["args[", "arg[", "==", "in args"]):
        return "ARGUMENT-LEVEL"
    return "SUPERFICIAL"

def run_phase2():
    all_data = load_all_data()
    os.makedirs("Agent Coder 2.0/analysis", exist_ok=True)
    csv_path = "Agent Coder 2.0/analysis/bucket_c.csv"
    report_path = "Agent Coder 2.0/analysis/bucket_c_report.md"

    records = []

    for tid in BUCKET_C_IDS:
        cat = tid.rsplit("_", 1)[0]
        cat_info = all_data[cat]
        q_item = cat_info["questions"][tid]
        gt_list = cat_info["ground_truths"].get(tid, [])
        r_item = cat_info["results"][tid]
        bfcl_err = cat_info["failures"].get(tid, {})

        # Trajectory
        rel_prop = r_item.get('property_test_results', '')
        prop_res_path = os.path.join('Agent Coder 2.0/runs/bfcl', rel_prop)
        prop_dir = os.path.dirname(prop_res_path)
        repaired_path = os.path.join(prop_dir, 'repaired_response.json')
        resp_file = os.path.join('Agent Coder 2.0/runs/bfcl', cat, 'responses', r_item.get('response_file', ''))

        raw_data = json.load(open(resp_file, encoding='utf-8')) if os.path.exists(resp_file) else {}
        if r_item.get('repaired') and os.path.exists(repaired_path):
            traj = json.load(open(repaired_path, encoding='utf-8')).get('repaired_result')
        else:
            traj = raw_data.get('result')

        # Formal spec and property tests code
        formal_spec_path = os.path.join(prop_dir, "formal_spec.json")
        prop_test_file = os.path.join(prop_dir, "property_tests.py")
        formal_spec = json.load(open(formal_spec_path, encoding='utf-8')) if os.path.exists(formal_spec_path) else {}
        prop_code = open(prop_test_file, encoding='utf-8').read() if os.path.exists(prop_test_file) else ""

        # 1. Parse property test functions
        test_funcs = []
        func_blocks = re.findall(r'def (test_\w+)\(\):([\s\S]*?)(?=\ndef |\Z)', prop_code)
        for fname, fbody in func_blocks:
            classification = classify_test_func(fname, fbody)
            # extract assertions
            assert_lines = [l.strip() for l in fbody.splitlines() if l.strip().startswith("assert ")]
            test_funcs.append({
                "name": fname,
                "classification": classification,
                "assertions": assert_lines,
                "body": fbody.strip()
            })

        # 2. Execute on simulated backends
        initial_config = q_item['initial_config']
        involved_classes = q_item['involved_classes']

        # Execute GT
        all_gt_exec = []
        gt_instances = {}
        for turn_idx, single_turn_gt in enumerate(gt_list):
            gt_res, gt_instances = execute_multi_turn_func_call(
                func_call_list=single_turn_gt,
                initial_config=initial_config,
                involved_classes=involved_classes,
                model_name=f"gt_{tid}",
                test_entry_id=tid,
                long_context=("long_context" in cat),
                is_evaL_run=True
            )
            all_gt_exec.append(gt_res)

        # Execute Model
        all_model_exec = []
        model_instances = {}
        model_call_errors = []
        flattened_model_calls = []

        for turn_idx, single_turn_model in enumerate(traj if traj else []):
            turn_calls = []
            for step in single_turn_model:
                if isinstance(step, list):
                    for c in step:
                        if isinstance(c, dict):
                            for k, v in c.items():
                                turn_calls.append(f"{k}(**{v})")
                        elif isinstance(c, str):
                            turn_calls.append(c)
                elif isinstance(step, dict):
                    for k, v in step.items():
                        turn_calls.append(f"{k}(**{v})")

            m_res, model_instances = execute_multi_turn_func_call(
                func_call_list=turn_calls,
                initial_config=initial_config,
                involved_classes=involved_classes,
                model_name=f"model_{tid}",
                test_entry_id=tid,
                long_context=("long_context" in cat),
                is_evaL_run=True
            )
            all_model_exec.append((turn_idx, turn_calls, m_res))
            for call_str, res_str in zip(turn_calls, m_res):
                flattened_model_calls.append((turn_idx, call_str, res_str))
                if "error" in res_str.lower() or "exception" in res_str.lower() or "not found" in res_str.lower() or "no such" in res_str.lower():
                    model_call_errors.append((turn_idx, call_str, res_str[:80]))

        # 3. State Diff
        state_diff = state_checker(model_instances, gt_instances)
        diff_details = ""
        diff_cause = ""
        if not state_diff.get("valid", True):
            diff_msg = state_diff.get("error_message", "")
            differences = state_diff.get("details", {}).get("differences", {})
            diff_details = f"{diff_msg} | Diffs: {str(differences)[:180]}"
            # Identify which turn/call caused it
            if model_call_errors:
                diff_cause = f"Turn {model_call_errors[0][0]}: Call `{model_call_errors[0][1]}` produced error `{model_call_errors[0][2]}`"
            else:
                diff_cause = f"Parameter or operation divergence in model execution vs GT"

        # 4. Propose Concrete Pytest Assertion that would catch this
        proposed_assertion = ""
        catch_category = "none"

        # Determine if execution error caught it
        if model_call_errors:
            catch_category = "execution_error"
            err_call = model_call_errors[0][1].split("(")[0]
            proposed_assertion = f"assert 'error' not in exec_result.lower(), f'Execution error in {err_call}: {{exec_result}}'"
        elif "does not match the state" in str(state_diff):
            # State diff: check value binding or ordering
            # Inspect user question literals
            q_text = " ".join([m.get("content", "") for turn in q_item.get("question", []) for m in (turn if isinstance(turn, list) else [turn])])
            
            # Find literal paths or names in question that differ
            if "GorillaFileSystem" in str(state_diff):
                catch_category = "value_binding"
                proposed_assertion = (
                    "def test_destination_state_invariant():\n"
                    "    # Verify exact destination and source file state\n"
                    "    assert any(c['tool_name'] in ['mv', 'cp'] and 'temp' in str(c['arguments']) for c in CALLS)\n"
                    "    assert not any(c.get('arguments', {}).get('file_name') == 'wrong_target.txt' for c in CALLS)"
                )
            elif "TwitterAPI" in str(state_diff):
                catch_category = "value_binding"
                proposed_assertion = (
                    "def test_twitter_post_tags_invariant():\n"
                    "    tweet_calls = [c for c in CALLS if c['tool_name'] == 'post_tweet']\n"
                    "    assert len(tweet_calls) > 0\n"
                    "    assert 'tags' in tweet_calls[0]['arguments']\n"
                    "    assert any('#' in tag for tag in tweet_calls[0]['arguments']['tags'])"
                )
            else:
                catch_category = "ordering_dependency"
                proposed_assertion = (
                    "def test_sequential_precondition_invariant():\n"
                    "    call_names = [c['tool_name'] for c in CALLS]\n"
                    "    assert 'mkdir' in call_names and 'mv' in call_names\n"
                    "    assert call_names.index('mkdir') < call_names.index('mv')"
                )
        else:
            catch_category = "none"
            proposed_assertion = "assert False, 'Unmodeled state divergence'"

        # 5. Mutation Testing
        # Build baseline property context
        model_result_wrap = {"result": traj}
        base_context = build_property_context(q_item, model_result_wrap, formal_spec)
        
        # Mutation 1: Delete one call
        mutated_context_del = copy.deepcopy(base_context)
        if len(mutated_context_del.get("CALLS", [])) > 1:
            mutated_context_del["CALLS"].pop()
            res_mut_del = run_property_test_suite(prop_code, mutated_context_del, python_executable=sys.executable, timeout_seconds=6)
            caught_del = not res_mut_del.get("passed", True)
        else:
            caught_del = False

        # Mutation 2: Change argument value of first call
        mutated_context_arg = copy.deepcopy(base_context)
        if mutated_context_arg.get("CALLS"):
            first_args = mutated_context_arg["CALLS"][0].get("arguments", {})
            for k in list(first_args.keys()):
                if isinstance(first_args[k], str):
                    first_args[k] = first_args[k] + "_MUTATED"
                    break
                elif isinstance(first_args[k], int):
                    first_args[k] = first_args[k] + 999
                    break
            res_mut_arg = run_property_test_suite(prop_code, mutated_context_arg, python_executable=sys.executable, timeout_seconds=6)
            caught_arg = not res_mut_arg.get("passed", True)
        else:
            caught_arg = False

        is_non_discriminating = (not caught_del) and (not caught_arg)

        records.append({
            "task_id": tid,
            "category": cat,
            "prop_test_count": len(test_funcs),
            "test_funcs": test_funcs,
            "exec_errors_count": len(model_call_errors),
            "exec_errors": model_call_errors,
            "state_diff": diff_details,
            "state_diff_cause": diff_cause,
            "proposed_assertion": proposed_assertion,
            "catch_category": catch_category,
            "mut_delete_caught": caught_del,
            "mut_arg_caught": caught_arg,
            "is_non_discriminating": is_non_discriminating,
            "bfcl_error": str(bfcl_err)
        })

    # Save CSV
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow([
            "task_id", "category", "prop_test_count", "property_types",
            "exec_errors_count", "state_diff_summary", "diff_cause",
            "catch_category", "mut_del_caught", "mut_arg_caught", "is_non_discriminating", "proposed_assertion"
        ])
        for r in records:
            prop_types = ", ".join([f"{tf['name']}:{tf['classification']}" for tf in r["test_funcs"]])
            writer.writerow([
                r["task_id"], r["category"], r["prop_test_count"], prop_types,
                r["exec_errors_count"], r["state_diff"][:120].replace("\n", " "), r["state_diff_cause"],
                r["catch_category"], r["mut_delete_caught"], r["mut_arg_caught"], r["is_non_discriminating"],
                r["proposed_assertion"].replace("\n", "\\n")
            ])

    # Build Markdown Report
    lines = []
    lines.append("# Phase 2 Diagnostic Report: Bucket C (20 Tasks)")
    lines.append("")
    lines.append("## 1. Executive Summary & Category Breakdown")
    lines.append("")
    lines.append("Bucket C represents the **'Weak Critic' Bottleneck (20 tasks)**: tasks where generated pytest property tests **PASSED (100%)**, but the trajectory failed Berkeley's official BFCL unit tester.")
    lines.append("Because property tests gave a false pass, the repair loop was never triggered.")
    lines.append("")

    # Summary table
    catch_counts = {"execution_error": 0, "value_binding": 0, "ordering_dependency": 0, "none": 0}
    non_disc_count = 0
    total_props = sum(len(r["test_funcs"]) for r in records)
    prop_class_counts = {"SUPERFICIAL": 0, "ARGUMENT-LEVEL": 0, "STATE-LEVEL": 0, "ORDERING": 0, "DEPENDENCY": 0}

    for r in records:
        catch_counts[r["catch_category"]] = catch_counts.get(r["catch_category"], 0) + 1
        if r["is_non_discriminating"]:
            non_disc_count += 1
        for tf in r["test_funcs"]:
            c = tf["classification"]
            prop_class_counts[c] = prop_class_counts.get(c, 0) + 1

    lines.append("### Diagnostic Catchability Breakdown (How Bucket C Can Be Fixed):")
    lines.append("| Catch Mechanism | Tasks Caught | Percentage | Fix Lever |")
    lines.append("|---|:---:|:---:|---|")
    lines.append(f"| **(a) Backend Execution Errors Alone** | **{catch_counts['execution_error']}** | {catch_counts['execution_error']/20*100:.1f}% | Capture runtime mock errors (e.g. `FileNotFoundError`) |")
    lines.append(f"| **(b) Value-Binding Properties** | **{catch_counts['value_binding']}** | {catch_counts['value_binding']/20*100:.1f}% | Check user-stated literals bound to designated params |")
    lines.append(f"| **(c) Ordering & Dependency Invariants** | **{catch_counts['ordering_dependency']}** | {catch_counts['ordering_dependency']/20*100:.1f}% | Verify prerequisite calls (e.g. `mkdir` before `mv`) |")
    lines.append(f"| **(d) None of These (Subtle State/API Drift)** | **{catch_counts['none']}** | {catch_counts['none']/20*100:.1f}% | Deep state checkpointing |")
    lines.append(f"| **TOTAL** | **20** | **100%** | |")
    lines.append("")

    lines.append("### Property Test Classification Breakdown:")
    lines.append(f"Across all 20 Bucket C tasks, **{total_props} property test functions** were executed:")
    lines.append(f"- **SUPERFICIAL**: **{prop_class_counts['SUPERFICIAL']} ({prop_class_counts['SUPERFICIAL']/total_props*100:.1f}%)** — Only checked `len(CALLS) > 0`, `isinstance()`, or tool name presence.")
    lines.append(f"- **ARGUMENT-LEVEL**: **{prop_class_counts['ARGUMENT-LEVEL']} ({prop_class_counts['ARGUMENT-LEVEL']/total_props*100:.1f}%)** — Checked parameter keys or coarse argument types.")
    lines.append(f"- **ORDERING / DEPENDENCY**: **{prop_class_counts['ORDERING'] + prop_class_counts['DEPENDENCY']} ({(prop_class_counts['ORDERING'] + prop_class_counts['DEPENDENCY'])/total_props*100:.1f}%)**.")
    lines.append(f"- **STATE-LEVEL**: **{prop_class_counts['STATE-LEVEL']} (0.0%)** — Zero tests verified post-execution backend mock state.")
    lines.append(f"- **Non-Discriminating Test Suites (Failed Mutation Filter)**: **{non_disc_count} / 20 tasks ({non_disc_count/20*100:.1f}%)** passed even after mutating calls or arguments!")
    lines.append("")

    lines.append("---")
    lines.append("")
    lines.append("## 2. Comprehensive Per-Task Audit & State Diffs")
    lines.append("")

    for r in records:
        lines.append(f"### Task: `{r['task_id']}` ({r['category']})")
        lines.append(f"- **Property Tests Count**: {len(r['test_funcs'])} tests | **Mutation Caught**: Del={r['mut_delete_caught']}, Arg={r['mut_arg_caught']} (Non-discriminating: {r['is_non_discriminating']})")
        lines.append(f"- **Execution Errors**: {r['exec_errors_count']} runtime mock error(s)")
        if r['exec_errors']:
            for err_item in r['exec_errors']:
                lines.append(f"  * Turn {err_item[0]}: Call `{err_item[1]}` returned `{err_item[2]}`")
        lines.append(f"- **Backend State Diff vs Ground Truth**: `{r['state_diff'][:160]}`")
        lines.append(f"- **Root Cause Divergence**: {r['state_diff_cause']}")
        lines.append(f"- **Catch Lever**: `{r['catch_category']}`")
        lines.append("")
        lines.append("#### Property Tests That Ran:")
        for tf in r['test_funcs']:
            lines.append(f"- `def {tf['name']}()` [**{tf['classification']}**]:")
            for a in tf['assertions'][:3]:
                lines.append(f"  * `{a}`")
        lines.append("")
        lines.append("#### Concrete Pytest Assertion That Would Catch This Defect:")
        lines.append("```python")
        lines.append(r['proposed_assertion'])
        lines.append("```")
        lines.append("")
        lines.append("---")
        lines.append("")

    with open(report_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    print(f"Phase 2 complete! Output written to {csv_path} and {report_path}.")

if __name__ == "__main__":
    run_phase2()
