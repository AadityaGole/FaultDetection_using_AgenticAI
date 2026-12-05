import json
import os
import sys

PASSING_IDS = [
    'multi_turn_base_1', 'multi_turn_base_3', 'multi_turn_base_5', 'multi_turn_base_7',
    'multi_turn_base_11', 'multi_turn_base_12', 'multi_turn_base_13', 'multi_turn_base_14', 'multi_turn_base_19',
    'multi_turn_miss_func_3', 'multi_turn_miss_func_7', 'multi_turn_miss_func_8', 'multi_turn_miss_func_11',
    'multi_turn_miss_param_1', 'multi_turn_miss_param_11', 'multi_turn_miss_param_13', 'multi_turn_miss_param_19',
    'multi_turn_long_context_1', 'multi_turn_long_context_3', 'multi_turn_long_context_5', 'multi_turn_long_context_7',
    'multi_turn_long_context_12', 'multi_turn_long_context_13', 'multi_turn_long_context_14', 'multi_turn_long_context_17'
]

OTHER_16_BUCKET_D = [
    'multi_turn_base_2', 'multi_turn_base_9',
    'multi_turn_miss_func_0', 'multi_turn_miss_func_2', 'multi_turn_miss_func_5',
    'multi_turn_miss_func_15', 'multi_turn_miss_func_17',
    'multi_turn_miss_param_5', 'multi_turn_miss_param_7', 'multi_turn_miss_param_12',
    'multi_turn_miss_param_15',
    'multi_turn_long_context_0', 'multi_turn_long_context_2', 'multi_turn_long_context_9',
    'multi_turn_long_context_15', 'multi_turn_long_context_19'
]

def analyze_passing_tasks():
    turn_call_counts = []
    task_max_counts = []

    for tid in PASSING_IDS:
        cat = tid.rsplit("_", 1)[0]
        sum_path = f"Agent Coder 2.0/runs/bfcl/{cat}/run_summary.json"
        summary = json.load(open(sum_path))
        r_item = next(r for r in summary['results'] if r['id'] == tid)

        rel_prop = r_item.get('property_test_results', '')
        prop_dir = os.path.join('Agent Coder 2.0/runs/bfcl', os.path.dirname(rel_prop))
        repaired_path = os.path.join(prop_dir, 'repaired_response.json')
        resp_file = os.path.join('Agent Coder 2.0/runs/bfcl', cat, 'responses', r_item.get('response_file', ''))

        if r_item.get('repaired') and os.path.exists(repaired_path):
            traj = json.load(open(repaired_path)).get('repaired_result')
        else:
            traj = json.load(open(resp_file)).get('result')

        t_counts = []
        for turn in traj:
            cnt = 0
            if isinstance(turn, list):
                for step in turn:
                    if isinstance(step, list):
                        for c in step:
                            if isinstance(c, dict):
                                cnt += len(c)
                    elif isinstance(step, dict):
                        cnt += len(step)
            t_counts.append(cnt)
            turn_call_counts.append(cnt)
        task_max_counts.append((tid, max(t_counts) if t_counts else 0, t_counts))

    print("=== PASSING TASKS (25) CALL-COUNT STATISTICS ===")
    print(f"Total turns analyzed: {len(turn_call_counts)}")
    print(f"Min calls per turn: {min(turn_call_counts)}")
    print(f"Max calls per turn across ALL passing tasks: {max(turn_call_counts)}")
    print(f"Average calls per turn: {sum(turn_call_counts)/len(turn_call_counts):.2f}")
    
    # Sort task max counts
    task_max_counts.sort(key=lambda x: x[1], reverse=True)
    print("\nTop 5 passing tasks with highest calls in a single turn:")
    for tid, mx, counts in task_max_counts[:5]:
        print(f"  {tid}: max={mx}, per-turn={counts}")

    print("\nCall counts distribution (histogram):")
    dist = {}
    for c in turn_call_counts:
        dist[c] = dist.get(c, 0) + 1
    for k in sorted(dist.keys()):
        print(f"  {k} calls/turn: {dist[k]} turns ({dist[k]/len(turn_call_counts)*100:.1f}%)")

def analyze_other_16_bucket_d():
    print("\n=== AUDITING THE OTHER 16 BUCKET D TASKS ===")
    for tid in OTHER_16_BUCKET_D:
        cat = tid.rsplit("_", 1)[0]
        data_path = f"Agent Coder 2.0/.venv-bfcl/Lib/site-packages/bfcl_eval/data/BFCL_v4_{cat}.json"
        gt_path = f"Agent Coder 2.0/.venv-bfcl/Lib/site-packages/bfcl_eval/data/possible_answer/BFCL_v4_{cat}.json"
        sum_path = f"Agent Coder 2.0/runs/bfcl/{cat}/run_summary.json"

        q_item = next(json.loads(l) for l in open(data_path, encoding='utf-8') if json.loads(l)['id'] == tid)
        gt_list = next(json.loads(l) for l in open(gt_path, encoding='utf-8') if json.loads(l)['id'] == tid)['ground_truth']
        summary = json.load(open(sum_path))
        r_item = next(r for r in summary['results'] if r['id'] == tid)
        bfcl_err = next(f['error'] for f in summary['failures'] if f['id'] == tid)

        rel_prop = r_item.get('property_test_results', '')
        prop_dir = os.path.join('Agent Coder 2.0/runs/bfcl', os.path.dirname(rel_prop))
        repaired_path = os.path.join(prop_dir, 'repaired_response.json')
        resp_file = os.path.join('Agent Coder 2.0/runs/bfcl', cat, 'responses', r_item.get('response_file', ''))

        if r_item.get('repaired') and os.path.exists(repaired_path):
            traj = json.load(open(repaired_path)).get('repaired_result')
        else:
            traj = json.load(open(resp_file)).get('result')

        # Compare per turn call counts vs GT call counts
        print(f"\nTask: {tid}")
        err_msg = bfcl_err.get('error_message', str(bfcl_err)) if isinstance(bfcl_err, dict) else str(bfcl_err)
        print(f"  Error: {err_msg[:100]}")
        for t_idx in range(len(q_item.get('question', []))):
            user_msg = q_item['question'][t_idx][0]['content'] if isinstance(q_item['question'][t_idx], list) and q_item['question'][t_idx] else ""
            gt_calls = gt_list[t_idx] if t_idx < len(gt_list) else []
            
            # Model calls
            m_calls = []
            if traj and t_idx < len(traj):
                turn = traj[t_idx]
                if isinstance(turn, list):
                    for step in turn:
                        if isinstance(step, list):
                            for c in step:
                                if isinstance(c, dict):
                                    m_calls.append(list(c.keys())[0])
                        elif isinstance(step, dict):
                            m_calls.append(list(step.keys())[0])
            
            if len(m_calls) != len(gt_calls):
                print(f"    Turn {t_idx}: Model calls={m_calls} ({len(m_calls)}) vs GT calls={gt_calls} ({len(gt_calls)})")
                print(f"       User: '{user_msg[:70]}...'")

if __name__ == "__main__":
    analyze_passing_tasks()
    analyze_other_16_bucket_d()
