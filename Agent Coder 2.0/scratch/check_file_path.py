import json

summary = json.load(open('Agent Coder 2.0/runs/bfcl/multi_turn_base/run_summary.json'))
r = next(item for item in summary['results'] if item['id'] == 'multi_turn_base_10')
print("multi_turn_base_10 r:", r)
