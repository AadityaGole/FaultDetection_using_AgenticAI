import json
import glob
import os

cats = ['multi_turn_base', 'multi_turn_miss_func', 'multi_turn_miss_param', 'multi_turn_long_context']
for cat in cats:
    d = json.load(open(f'Agent Coder 2.0/runs/bfcl/{cat}/run_summary.json'))
    for r in d['results']:
        if r.get('repaired'):
            print(f"{r['id']}: repaired={r.get('repaired')}, bfcl_passed={r.get('bfcl_passed')}")
