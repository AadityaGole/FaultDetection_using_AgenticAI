import json

data_path = "Agent Coder 2.0/.venv-bfcl/Lib/site-packages/bfcl_eval/data/BFCL_v4_multi_turn_base.json"
q_1 = next(json.loads(l) for l in open(data_path, encoding='utf-8') if json.loads(l)['id'] == 'multi_turn_base_1')

print("q_1 keys:", list(q_1.keys()))
print("tools type:", type(q_1.get('function')), "len:", len(q_1.get('function', [])) if isinstance(q_1.get('function'), list) else "N/A")
if isinstance(q_1.get('function'), list):
    print("tool names sample:", [t.get('name') for t in q_1.get('function', [])][:10])
