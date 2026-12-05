import json
import os

cat = "multi_turn_miss_param"
summary_path = f"Agent Coder 2.0/runs/bfcl/{cat}/run_summary.json"
summary = json.load(open(summary_path))

for r in summary['results'][:3]:
    tid = r['id']
    rel_prop = r.get('property_test_results', '')
    prop_res_path = os.path.join('Agent Coder 2.0/runs/bfcl', rel_prop)
    repaired_path = os.path.join(os.path.dirname(prop_res_path), 'repaired_response.json')
    resp_file = os.path.join('Agent Coder 2.0/runs/bfcl', cat, 'responses', r.get('response_file', ''))
    
    print(f"=== {tid} ===")
    print("repaired:", r.get('repaired'))
    if r.get('repaired') and os.path.exists(repaired_path):
        rr = json.load(open(repaired_path))
        traj = rr.get('repaired_result')
        print("Loaded from repaired_response.json, turns:", len(traj))
    elif os.path.exists(resp_file):
        raw = json.load(open(resp_file))
        traj = raw.get('result')
        print("Loaded from raw responses, turns:", len(traj) if traj else None)
