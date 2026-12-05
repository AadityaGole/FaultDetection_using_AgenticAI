import json
import os
import csv

CATEGORIES = [
    "multi_turn_base",
    "multi_turn_miss_func",
    "multi_turn_miss_param",
    "multi_turn_long_context"
]

BUCKET_D_IDS = [
    # multi_turn_base (4)
    'multi_turn_base_2', 'multi_turn_base_9', 'multi_turn_base_10', 'multi_turn_base_16',
    # multi_turn_miss_func (10)
    'multi_turn_miss_func_0', 'multi_turn_miss_func_2', 'multi_turn_miss_func_5',
    'multi_turn_miss_func_9', 'multi_turn_miss_func_10', 'multi_turn_miss_func_12',
    'multi_turn_miss_func_15', 'multi_turn_miss_func_16', 'multi_turn_miss_func_17',
    'multi_turn_miss_func_19',
    # multi_turn_miss_param (7)
    'multi_turn_miss_param_2', 'multi_turn_miss_param_5', 'multi_turn_miss_param_7',
    'multi_turn_miss_param_9', 'multi_turn_miss_param_10', 'multi_turn_miss_param_12',
    'multi_turn_miss_param_15',
    # multi_turn_long_context (6)
    'multi_turn_long_context_0', 'multi_turn_long_context_2', 'multi_turn_long_context_9',
    'multi_turn_long_context_10', 'multi_turn_long_context_15', 'multi_turn_long_context_19'
]

def load_bfcl_data(cat):
    data_path = f"Agent Coder 2.0/.venv-bfcl/Lib/site-packages/bfcl_eval/data/BFCL_v4_{cat}.json"
    gt_path = f"Agent Coder 2.0/.venv-bfcl/Lib/site-packages/bfcl_eval/data/possible_answer/BFCL_v4_{cat}.json"
    
    questions = {}
    with open(data_path, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                item = json.loads(line)
                questions[item['id']] = item
                
    ground_truths = {}
    with open(gt_path, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                item = json.loads(line)
                ground_truths[item['id']] = item.get('ground_truth', [])
                
    return questions, ground_truths

def analyze_bucket_d():
    # Ensure analysis dir exists
    os.makedirs("Agent Coder 2.0/analysis", exist_ok=True)
    
    all_cat_data = {}
    for cat in CATEGORIES:
        q, gt = load_bfcl_data(cat)
        sum_path = f"Agent Coder 2.0/runs/bfcl/{cat}/run_summary.json"
        summary = json.load(open(sum_path, encoding="utf-8"))
        res_by_id = {r['id']: r for r in summary.get('results', [])}
        fails_by_id = {f['id']: f['error'] for f in summary.get('failures', [])}
        all_cat_data[cat] = {
            "questions": q,
            "ground_truths": gt,
            "results": res_by_id,
            "failures": fails_by_id
        }

    records = []

    for tid in BUCKET_D_IDS:
        cat = tid.rsplit("_", 1)[0]
        cat_info = all_cat_data[cat]
        q_item = cat_info["questions"].get(tid, {})
        gt_list = cat_info["ground_truths"].get(tid, [])
        r_item = cat_info["results"].get(tid, {})
        bfcl_err = cat_info["failures"].get(tid, {})

        # User question turns
        q_turns = q_item.get("question", [])
        num_user_turns = len(q_turns)

        # Generated trajectory
        rel_prop = r_item.get('property_test_results', '')
        prop_res_path = os.path.join('Agent Coder 2.0/runs/bfcl', rel_prop)
        repaired_path = os.path.join(os.path.dirname(prop_res_path), 'repaired_response.json')
        resp_file = os.path.join('Agent Coder 2.0/runs/bfcl', cat, 'responses', r_item.get('response_file', ''))

        traj = None
        raw_model_response = None

        if r_item.get('repaired') and os.path.exists(repaired_path):
            rr = json.load(open(repaired_path, encoding="utf-8"))
            traj = rr.get('repaired_result')
        elif os.path.exists(resp_file):
            raw = json.load(open(resp_file, encoding="utf-8"))
            traj = raw.get('result')
            raw_model_response = raw

        if traj is None and os.path.exists(resp_file):
            raw = json.load(open(resp_file, encoding="utf-8"))
            traj = raw.get('result')
            raw_model_response = raw

        num_gen_turns = len(traj) if isinstance(traj, list) else 0

        # Turn details
        turn_details = []
        has_unexpected_empty = False
        has_expected_empty_bug = False
        missing_calls = False
        extra_calls = False

        for t_idx in range(max(num_user_turns, num_gen_turns)):
            user_msg = ""
            if t_idx < len(q_turns):
                msgs = q_turns[t_idx]
                if isinstance(msgs, list) and len(msgs) > 0:
                    user_msg = msgs[0].get("content", "")
                elif isinstance(msgs, dict):
                    user_msg = msgs.get("content", "")

            # Truncate user message
            user_msg_trunc = (user_msg[:90] + "...") if len(user_msg) > 90 else user_msg
            user_msg_clean = user_msg_trunc.replace("\n", " ").strip()

            gen_calls = []
            is_turn_empty = True
            if traj and t_idx < len(traj):
                t_obj = traj[t_idx]
                # In BFCL, t_obj is list of steps, or step list
                if isinstance(t_obj, list):
                    for step in t_obj:
                        if isinstance(step, list):
                            for call in step:
                                if isinstance(call, dict):
                                    for k, v in call.items():
                                        gen_calls.append(f"{k}({str(v)[:30]})")
                                elif isinstance(call, str):
                                    gen_calls.append(call[:30])
                        elif isinstance(step, dict):
                            for k, v in step.items():
                                gen_calls.append(f"{k}({str(v)[:30]})")
                        elif isinstance(step, str):
                            # assistant response string
                            pass
                if len(gen_calls) > 0:
                    is_turn_empty = False

            gt_turn_calls = gt_list[t_idx] if t_idx < len(gt_list) else []
            gt_is_empty = (len(gt_turn_calls) == 0)

            if is_turn_empty and not gt_is_empty and t_idx < num_user_turns:
                has_unexpected_empty = True
            elif is_turn_empty and gt_is_empty and "empty" in str(bfcl_err).lower() and f"turn {t_idx}" in str(bfcl_err).lower():
                has_expected_empty_bug = True
            elif not is_turn_empty and len(gen_calls) < len(gt_turn_calls):
                missing_calls = True
            elif not is_turn_empty and len(gen_calls) > len(gt_turn_calls) and len(gt_turn_calls) > 0:
                extra_calls = True

            turn_details.append({
                "turn_index": t_idx,
                "user_msg": user_msg_clean,
                "gen_calls": gen_calls,
                "is_empty": is_turn_empty,
                "gt_calls_count": len(gt_turn_calls)
            })

        # Classify Failure Subtype exactly one of:
        # TURN_COUNT_MISMATCH, EMPTY_TURN_UNEXPECTED, EMPTY_TURN_EXPECTED_BY_GT, MISSING_CALL, EXTRA_CALL, OTHER
        err_str = str(bfcl_err)
        subtype = "OTHER"
        root_cause_quote = ""
        deterministic_check = "No"
        check_name = "N/A"

        if num_gen_turns != num_user_turns:
            subtype = "TURN_COUNT_MISMATCH"
            deterministic_check = "Yes"
            check_name = "turn_count_match (len(trajectory) == len(question))"
            # find root cause quote
            if raw_model_response:
                # inspect raw text or turns
                root_cause_quote = f"Model generated {num_gen_turns} turns, but input question had {num_user_turns} turns. BFCL evaluator: '{err_str[:120]}'"
            else:
                root_cause_quote = f"Model turn count {num_gen_turns} != {num_user_turns}. BFCL: '{err_str[:120]}'"
        elif "empty for turn" in err_str or "empty_turn_model_response" in err_str:
            if has_expected_empty_bug:
                subtype = "EMPTY_TURN_EXPECTED_BY_GT"
                deterministic_check = "No"
                check_name = "Requires knowing GT expectation"
                root_cause_quote = f"BFCL checker flagged empty turn, but Ground Truth was also empty: '{err_str[:120]}'"
            else:
                subtype = "EMPTY_TURN_UNEXPECTED"
                deterministic_check = "Yes"
                check_name = "no_unexpected_empty_turn (turn with user actionable tool request has empty calls list)"
                root_cause_quote = f"Model emitted 0 function calls for a turn that required execution. BFCL: '{err_str[:120]}'"
        elif "does not contain all the ground truth response" in err_str or missing_calls:
            subtype = "MISSING_CALL"
            deterministic_check = "Yes"
            check_name = "schema_required_operation_check (user prompt requested action that produced no corresponding tool call)"
            root_cause_quote = f"Trajectory omitted a required tool execution. BFCL: '{err_str[:120]}'"
        elif extra_calls or "wrong number of function calls" in err_str:
            subtype = "EXTRA_CALL"
            deterministic_check = "Yes"
            check_name = "excess_call_check (hallucinated redundant tool invocations)"
            root_cause_quote = f"Model emitted extra unrequested function calls. BFCL: '{err_str[:120]}'"
        else:
            subtype = "OTHER"
            root_cause_quote = f"State or execution mismatch: '{err_str[:120]}'"
            deterministic_check = "No"
            check_name = "None"

        records.append({
            "task_id": tid,
            "category": cat,
            "num_user_turns": num_user_turns,
            "num_gen_turns": num_gen_turns,
            "subtype": subtype,
            "deterministic_catchable": deterministic_check,
            "check_name": check_name,
            "root_cause_quote": root_cause_quote,
            "turn_details": turn_details,
            "bfcl_error": err_str
        })

    print(f"Processed {len(records)} Bucket D tasks.")
    return records

if __name__ == "__main__":
    records = analyze_bucket_d()
    print("Sample record:", records[0]["task_id"], records[0]["subtype"])
