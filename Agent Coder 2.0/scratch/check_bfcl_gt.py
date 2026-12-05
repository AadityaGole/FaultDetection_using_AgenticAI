import os
import json
import sys

sys.path.append("Agent Coder 2.0/.venv-bfcl/Lib/site-packages")
data_dir = "Agent Coder 2.0/.venv-bfcl/Lib/site-packages/bfcl_eval/data"

print("Files in data_dir:")
for f in os.listdir(data_dir):
    if "possible" in f or "ground_truth" in f or "answer" in f:
        print(" ", f)

# Also check constants or eval runner to see where ground truth is loaded
from bfcl_eval.eval_checker.eval_runner_helper import load_ground_truth
print("load_ground_truth function exists:", load_ground_truth)
gt_base = load_ground_truth("multi_turn_base")
print("gt_base type:", type(gt_base), "len:", len(gt_base))
sample_id = list(gt_base.keys())[0] if isinstance(gt_base, dict) else gt_base[0]['id']
print("sample_id:", sample_id)
print("sample_gt:", gt_base[sample_id] if isinstance(gt_base, dict) else gt_base[0])
