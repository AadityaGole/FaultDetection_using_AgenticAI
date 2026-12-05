import json
import glob
import os
import sys
from dotenv import load_dotenv

load_dotenv("Agent Coder 2.0/.env")
sys.path.insert(0, "Agent Coder 2.0")

from bfcl_eval.utils import load_dataset_entry, load_ground_truth_entry
from bfcl_eval.model_handler.api_inference.openai_completion import OpenAICompletionsHandler
from bfcl_eval.eval_checker.multi_turn_eval.multi_turn_checker import multi_turn_checker

handler = OpenAICompletionsHandler(
    model_name="gemini-3.5-flash-lite",
    temperature=0,
    registry_name="gemini-3.5-flash-lite",
    is_fc_model=True,
    request_timeout=60,
    gemini_compatible=True,
)

cats = ['multi_turn_base', 'multi_turn_miss_func', 'multi_turn_miss_param', 'multi_turn_long_context']

for cat in cats:
    sum_data = json.load(open(f'Agent Coder 2.0/runs/bfcl/{cat}/run_summary.json'))
    prompts = load_dataset_entry(cat, include_prereq=False, include_language_specific_hint=False)
    gold_entries = load_ground_truth_entry(cat)
    
    prompt_by_id = {p['id']: p for p in prompts}
    gold_by_id = {g['id']: g for g in gold_entries}
    
    cat_original_passes = 0
    cat_summary_passes = 0
    
    for r in sum_data['results']:
        tid = r['id']
        resp_file = os.path.join(f'Agent Coder 2.0/runs/bfcl/{cat}/responses', r['response_file'])
        resp_data = json.load(open(resp_file))
        raw_turns = resp_data['result']
        gold_turns = gold_by_id[tid]['ground_truth']
        prompt_entry = prompt_by_id[tid]
        
        # Check raw turns vs gold
        if not isinstance(raw_turns, list) or len(raw_turns) != len(gold_turns):
            valid = False
        else:
            decoded_turns = []
            for raw_turn in raw_turns:
                decoded_steps = []
                for raw_step in raw_turn:
                    try:
                        decoded = handler.decode_execute(raw_step, has_tool_call_tag=False)
                    except Exception:
                        continue
                    if decoded and not (len(decoded) == 1 and not decoded[0]):
                        decoded_steps.append(decoded)
                decoded_turns.append(decoded_steps)
            
            chk = multi_turn_checker(
                decoded_turns,
                gold_turns,
                prompt_entry,
                cat,
                "agentcoder_bfcl",
            )
            valid = bool(chk.get("valid"))
        
        if valid:
            cat_original_passes += 1
        if r['bfcl_passed']:
            cat_summary_passes += 1
            
        if valid != r['bfcl_passed']:
            print(f"DIFFERENCE on {tid}: original_valid={valid}, summary_passed={r['bfcl_passed']}, repaired={r.get('repaired')}")
            
    print(f"{cat}: original_passes={cat_original_passes}/20, summary_passes={cat_summary_passes}/20")
