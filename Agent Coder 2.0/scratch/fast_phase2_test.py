import sys
import os
import json
import time

sys.path.append("Agent Coder 2.0/.venv-bfcl/Lib/site-packages")
sys.path.append("Agent Coder 2.0")

from bfcl_eval.eval_checker.multi_turn_eval.multi_turn_checker import multi_turn_checker
from bfcl_eval.model_handler.api_inference.openai_completion import OpenAICompletionsHandler
from utils.bfcl_property_tests import build_property_context, run_property_test_suite

handler = OpenAICompletionsHandler(model_name="gemini-3.5-flash-lite", temperature=0)

BUCKET_C_SAMPLE = ['multi_turn_base_0', 'multi_turn_base_4', 'multi_turn_miss_func_1']

for tid in BUCKET_C_SAMPLE:
    t0 = time.time()
    cat = tid.rsplit("_", 1)[0]
    data_path = f"Agent Coder 2.0/.venv-bfcl/Lib/site-packages/bfcl_eval/data/BFCL_v4_{cat}.json"
    gt_path = f"Agent Coder 2.0/.venv-bfcl/Lib/site-packages/bfcl_eval/data/possible_answer/BFCL_v4_{cat}.json"
    q_item = next(json.loads(l) for l in open(data_path, encoding='utf-8') if json.loads(l)['id'] == tid)
    gt_list = next(json.loads(l) for l in open(gt_path, encoding='utf-8') if json.loads(l)['id'] == tid)['ground_truth']

    sum_path = f"Agent Coder 2.0/runs/bfcl/{cat}/run_summary.json"
    summary = json.load(open(sum_path))
    r_item = next(r for r in summary['results'] if r['id'] == tid)

    rel_prop = r_item.get('property_test_results', '')
    prop_res_path = os.path.join('Agent Coder 2.0/runs/bfcl', rel_prop)
    prop_dir = os.path.dirname(prop_res_path)
    resp_file = os.path.join('Agent Coder 2.0/runs/bfcl', cat, 'responses', r_item.get('response_file', ''))
    raw_data = json.load(open(resp_file, encoding='utf-8'))
    traj = raw_data.get('result', [])

    # Decode
    decoded_turns = []
    for turn in traj:
        decoded_steps = []
        for raw_step in turn:
            try:
                decoded = handler.decode_execute(raw_step, has_tool_call_tag=False)
                if decoded and not (len(decoded) == 1 and not decoded[0]):
                    decoded_steps.append(decoded)
            except Exception:
                continue
        decoded_turns.append(decoded_steps)

    # Run multi_turn_checker
    bfcl_res = multi_turn_checker(decoded_turns, gt_list, q_item, cat, "gemini-3.5-flash-lite")
    print(f"Task {tid} BFCL check ({time.time()-t0:.2f}s): valid={bfcl_res.get('valid')}, err={bfcl_res.get('error_message')}")
