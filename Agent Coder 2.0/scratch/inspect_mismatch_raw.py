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
    resp_file = os.path.join('Agent Coder 2.0/runs/bfcl', cat, 'responses', r_item['response_file'])
    
    raw = json.load(open(resp_file))
    print(f"=== {tid} ===")
    print("response keys:", list(raw.keys()))
    if 'raw_response' in raw:
        print("raw_response sample:", str(raw['raw_response'])[:200])
    elif 'result' in raw:
        res = raw['result']
        print(f"result length (turns): {len(res)}")
        for idx, turn in enumerate(res):
            print(f"  turn {idx}: {str(turn)[:100]}")
