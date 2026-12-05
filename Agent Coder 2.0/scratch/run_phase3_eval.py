import json
import os
import sys

sys.path.append("Agent Coder 2.0/.venv-bfcl/Lib/site-packages")
sys.path.insert(0, os.path.abspath("Agent Coder 2.0"))

from structural_validator import validate_trajectory_structure
from bfcl_eval.utils import load_dataset_entry

CATEGORIES = [
    "multi_turn_base",
    "multi_turn_miss_func",
    "multi_turn_miss_param",
    "multi_turn_long_context"
]

PASSING_IDS = [
    'multi_turn_base_1', 'multi_turn_base_3', 'multi_turn_base_5', 'multi_turn_base_7',
    'multi_turn_base_11', 'multi_turn_base_12', 'multi_turn_base_13', 'multi_turn_base_14', 'multi_turn_base_19',
    'multi_turn_miss_func_3', 'multi_turn_miss_func_7', 'multi_turn_miss_func_8', 'multi_turn_miss_func_11',
    'multi_turn_miss_param_1', 'multi_turn_miss_param_11', 'multi_turn_miss_param_13', 'multi_turn_miss_param_19',
    'multi_turn_long_context_1', 'multi_turn_long_context_3', 'multi_turn_long_context_5', 'multi_turn_long_context_7',
    'multi_turn_long_context_12', 'multi_turn_long_context_13', 'multi_turn_long_context_14', 'multi_turn_long_context_17'
]

BUCKET_D_IDS = [
    'multi_turn_base_2', 'multi_turn_base_9', 'multi_turn_base_10', 'multi_turn_base_16',
    'multi_turn_miss_func_0', 'multi_turn_miss_func_2', 'multi_turn_miss_func_5',
    'multi_turn_miss_func_9', 'multi_turn_miss_func_10', 'multi_turn_miss_func_12',
    'multi_turn_miss_func_15', 'multi_turn_miss_func_16', 'multi_turn_miss_func_17',
    'multi_turn_miss_func_19',
    'multi_turn_miss_param_2', 'multi_turn_miss_param_5', 'multi_turn_miss_param_7',
    'multi_turn_miss_param_9', 'multi_turn_miss_param_10', 'multi_turn_miss_param_12',
    'multi_turn_miss_param_15',
    'multi_turn_long_context_0', 'multi_turn_long_context_2', 'multi_turn_long_context_9',
    'multi_turn_long_context_10', 'multi_turn_long_context_15', 'multi_turn_long_context_19'
]

BUCKET_C_IDS = [
    'multi_turn_base_0', 'multi_turn_base_4', 'multi_turn_base_6', 'multi_turn_base_8',
    'multi_turn_base_15', 'multi_turn_base_17', 'multi_turn_base_18',
    'multi_turn_miss_func_1', 'multi_turn_miss_func_18',
    'multi_turn_miss_param_0', 'multi_turn_miss_param_4', 'multi_turn_miss_param_6',
    'multi_turn_miss_param_16', 'multi_turn_miss_param_17', 'multi_turn_miss_param_18',
    'multi_turn_long_context_6', 'multi_turn_long_context_8', 'multi_turn_long_context_11',
    'multi_turn_long_context_16', 'multi_turn_long_context_18'
]

def load_data():
    all_data = {}
    for cat in CATEGORIES:
        prompts = load_dataset_entry(cat)
        sum_path = f"Agent Coder 2.0/runs/bfcl/{cat}/run_summary.json"
        summary = json.load(open(sum_path, encoding='utf-8'))
        res_by_id = {r['id']: r for r in summary.get('results', [])}
        q_by_id = {p['id']: p for p in prompts}

        all_data[cat] = {
            "questions": q_by_id,
            "results": res_by_id
        }
    return all_data

def evaluate_group(task_ids, all_data, group_name):
    findings_by_task = {}
    flagged = []
    rule_counts = {}

    for tid in task_ids:
        cat = tid.rsplit("_", 1)[0]
        cat_info = all_data[cat]
        q_item = cat_info["questions"][tid]
        r_item = cat_info["results"][tid]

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

        q_turns = q_item.get("question", [])
        tool_schemas = q_item.get("function", [])
        findings = validate_trajectory_structure(tid, q_turns, tool_schemas, traj)

        findings_by_task[tid] = findings
        if len(findings) > 0:
            flagged.append((tid, findings))
            for f in findings:
                chk = f["check"]
                rule_counts[chk] = rule_counts.get(chk, 0) + 1

    print(f"\n[{group_name}] Total: {len(task_ids)}, Flagged: {len(flagged)} ({len(flagged)/len(task_ids)*100:.1f}%)")
    print(f"  Rule triggers: {rule_counts}")
    for tid, f_list in flagged:
        print(f"  {tid}: {[f['check'] + ':' + f['message'][:60] for f in f_list]}")

    return findings_by_task, flagged, rule_counts

if __name__ == "__main__":
    all_data = load_data()
    print("Running Phase 3 Evaluation across Passing, Bucket D, and Bucket C...")
    p_tasks, p_flagged, p_rules = evaluate_group(PASSING_IDS, all_data, "PASSING TASKS (25)")
    d_tasks, d_flagged, d_rules = evaluate_group(BUCKET_D_IDS, all_data, "BUCKET D (27)")
    c_tasks, c_flagged, c_rules = evaluate_group(BUCKET_C_IDS, all_data, "BUCKET C (20)")
