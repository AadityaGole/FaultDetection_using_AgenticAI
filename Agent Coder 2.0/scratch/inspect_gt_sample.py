import json

path = "Agent Coder 2.0/.venv-bfcl/Lib/site-packages/bfcl_eval/data/possible_answer/BFCL_v4_multi_turn_miss_param.json"
with open(path) as f:
    items = [json.loads(line) for line in f if line.strip()]

print(f"Total entries: {len(items)}")
sample = items[0]
print("Keys:", list(sample.keys()))
print("id:", sample["id"])
print("ground_truth:", sample["ground_truth"])
