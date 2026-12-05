import json
import os
import sys

sys.path.append("Agent Coder 2.0/.venv-bfcl/Lib/site-packages")
from bfcl_eval.eval_checker.multi_turn_eval.multi_turn_utils import execute_multi_turn_func_call
from bfcl_eval.eval_checker.multi_turn_eval.multi_turn_checker import state_checker, response_checker

BUCKET_C_IDS = [
    # multi_turn_base (7)
    'multi_turn_base_0', 'multi_turn_base_4', 'multi_turn_base_6', 'multi_turn_base_8',
    'multi_turn_base_15', 'multi_turn_base_17', 'multi_turn_base_18',
    # multi_turn_miss_func (2)
    'multi_turn_miss_func_1', 'multi_turn_miss_func_18',
    # multi_turn_miss_param (6)
    'multi_turn_miss_param_0', 'multi_turn_miss_param_4', 'multi_turn_miss_param_6',
    'multi_turn_miss_param_16', 'multi_turn_miss_param_17', 'multi_turn_miss_param_18',
    # multi_turn_long_context (5)
    'multi_turn_long_context_6', 'multi_turn_long_context_8', 'multi_turn_long_context_11',
    'multi_turn_long_context_16', 'multi_turn_long_context_18'
]

print("Bucket C tasks count:", len(BUCKET_C_IDS))

# Test on first task: multi_turn_base_0
tid = BUCKET_C_IDS[0]
cat = tid.rsplit("_", 1)[0]
data_path = f"Agent Coder 2.0/.venv-bfcl/Lib/site-packages/bfcl_eval/data/BFCL_v4_{cat}.json"
gt_path = f"Agent Coder 2.0/.venv-bfcl/Lib/site-packages/bfcl_eval/data/possible_answer/BFCL_v4_{cat}.json"

q_item = next(json.loads(line) for line in open(data_path, encoding='utf-8') if json.loads(line)['id'] == tid)
gt_list = next(json.loads(line) for line in open(gt_path, encoding='utf-8') if json.loads(line)['id'] == tid)['ground_truth']

sum_path = f"Agent Coder 2.0/runs/bfcl/{cat}/run_summary.json"
summary = json.load(open(sum_path))
r_item = next(r for r in summary['results'] if r['id'] == tid)

rel_prop = r_item.get('property_test_results', '')
prop_res_path = os.path.join('Agent Coder 2.0/runs/bfcl', rel_prop)
repaired_path = os.path.join(os.path.dirname(prop_res_path), 'repaired_response.json')
resp_file = os.path.join('Agent Coder 2.0/runs/bfcl', cat, 'responses', r_item.get('response_file', ''))

if r_item.get('repaired') and os.path.exists(repaired_path):
    traj = json.load(open(repaired_path))['repaired_result']
else:
    traj = json.load(open(resp_file))['result']

print(f"Task: {tid}, Trajectory turns: {len(traj)}, GT turns: {len(gt_list)}")

# Flatten calls per turn for execution
# In BFCL multi_turn_checker, it executes turn by turn:
initial_config = q_item['initial_config']
involved_classes = q_item['involved_classes']

print("Initial config classes:", list(initial_config.keys()))
print("Involved classes:", involved_classes)

# Execute GT
all_gt_exec = []
gt_instances = {}
for turn_idx, single_turn_gt in enumerate(gt_list):
    gt_res, gt_instances = execute_multi_turn_func_call(
        func_call_list=single_turn_gt,
        initial_config=initial_config,
        involved_classes=involved_classes,
        model_name="test_gt",
        test_entry_id=tid,
        long_context=False,
        is_evaL_run=True
    )
    all_gt_exec.append(gt_res)

# Execute Model
all_model_exec = []
model_instances = {}
for turn_idx, single_turn_model in enumerate(traj):
    # Flatten single_turn_model
    turn_calls = []
    for step in single_turn_model:
        if isinstance(step, list):
            for c in step:
                if isinstance(c, dict):
                    for k, v in c.items():
                        turn_calls.append(f"{k}(**{v})")
                elif isinstance(c, str):
                    turn_calls.append(c)
        elif isinstance(step, dict):
            for k, v in step.items():
                turn_calls.append(f"{k}(**{v})")
    
    m_res, model_instances = execute_multi_turn_func_call(
        func_call_list=turn_calls,
        initial_config=initial_config,
        involved_classes=involved_classes,
        model_name="test_model",
        test_entry_id=tid,
        long_context=False,
        is_evaL_run=True
    )
    all_model_exec.append((turn_calls, m_res))

print("Model execution completed!")
state_diff = state_checker(model_instances, gt_instances)
print("State checker diff result:", state_diff)
