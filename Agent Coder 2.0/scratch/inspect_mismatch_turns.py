import json
import os

mismatch_ids = [
    'multi_turn_base_10', 'multi_turn_base_16',
    'multi_turn_miss_func_9', 'multi_turn_miss_func_10', 'multi_turn_miss_func_12',
    'multi_turn_miss_func_16', 'multi_turn_miss_func_19',
    'multi_turn_miss_param_2', 'multi_turn_miss_param_9', 'multi_turn_miss_param_10',
    'multi_turn_long_context_10'
]

for tid in mismatch_ids:
    cat = tid.rsplit("_", 1)[0]
    sum_path = f"Agent Coder 2.0/runs/bfcl/{cat}/run_summary.json"
    summary = json.load(open(sum_path))
    r_item = next(r for r in summary['results'] if r['id'] == tid)
    resp_path = os.path.join('Agent Coder 2.0/runs/bfcl', cat, 'responses', r_item['response_file'])
    
    raw = json.load(open(resp_path, encoding='utf-8'))
    inf_log = raw.get('inference_log', [])
    res = raw.get('result', [])
    
    print(f"\n==========================================")
    print(f"TASK: {tid} (result turns: {len(res)}, inf_log turns: {len(inf_log)})")
    print(f"==========================================")
    for i, t in enumerate(res):
        calls = []
        assistant_msg = ""
        for step in t:
            if isinstance(step, list):
                for c in step:
                    calls.append(list(c.keys())[0] if isinstance(c, dict) else str(c))
            elif isinstance(step, dict):
                calls.append(list(step.keys())[0])
            elif isinstance(step, str):
                assistant_msg = step[:120].replace('\n', ' ')
        print(f"  Turn {i}: calls={calls} | text='{assistant_msg}'")
