import json
import os
import sys

sys.path.append("Agent Coder 2.0/.venv-bfcl/Lib/site-packages")

CATEGORIES = [
    "multi_turn_base",
    "multi_turn_miss_func",
    "multi_turn_miss_param",
    "multi_turn_long_context"
]

def get_bucketed_tasks():
    # Let's inspect run_summary.json for each category
    buckets = {"A": [], "B": [], "C": [], "D": []}
    passing = []
    task_details = {}

    for cat in CATEGORIES:
        summary_path = f"Agent Coder 2.0/runs/bfcl/{cat}/run_summary.json"
        summary = json.load(open(summary_path, encoding="utf-8"))
        results_by_id = {r['id']: r for r in summary.get('results', [])}
        failures_by_id = {f['id']: f['error'] for f in summary.get('failures', [])}

        for r in summary.get('results', []):
            tid = r['id']
            bfcl_passed = r.get('bfcl_passed', False)
            if bfcl_passed:
                passing.append((cat, tid))
                continue

            err = failures_by_id.get(tid, {})
            err_str = str(err)

            # Property test results
            rel_prop = r.get('property_test_results', '')
            prop_res_path = os.path.join('Agent Coder 2.0/runs/bfcl', rel_prop)
            prop_passed = False
            prop_fails = []
            if os.path.exists(prop_res_path):
                pr = json.load(open(prop_res_path, encoding="utf-8"))
                rep = pr.get('report', {})
                prop_passed = rep.get('passed', False)
                prop_fails = [f.get('message', '') for f in rep.get('failures', [])]

            # Repaired response
            repaired_path = os.path.join(os.path.dirname(prop_res_path), 'repaired_response.json')
            patches = None
            analysis = []
            if os.path.exists(repaired_path):
                rr = json.load(open(repaired_path, encoding="utf-8"))
                patches = rr.get('patches_applied', [])
                analysis = rr.get('analysis', [])

            is_turn_mismatch = "turns do not match the expected trajectory length" in err_str or \
                               "Model response list is empty for turn" in err_str or \
                               "turn length mismatch" in err_str.lower()
            is_call_missing = "does not contain all the ground truth response" in err_str or \
                              "wrong number of function calls" in err_str.lower()

            if is_turn_mismatch or is_call_missing:
                b = "D"
            elif prop_passed:
                b = "C"
            elif patches is not None and len(patches) == 0:
                b = "A"
            elif patches is not None and len(patches) > 0:
                b = "B"
            else:
                b = "C"

            buckets[b].append((cat, tid))
            task_details[tid] = {
                "category": cat,
                "bucket": b,
                "prop_passed": prop_passed,
                "patches_count": len(patches) if patches is not None else 0,
                "analysis": analysis,
                "bfcl_error": err_str,
                "response_file": r.get('response_file', ''),
                "prop_res_path": prop_res_path,
                "repaired_path": repaired_path
            }

    print(f"Passing ({len(passing)}):", [t[1] for t in passing])
    for b in ["A", "B", "C", "D"]:
        print(f"Bucket {b} ({len(buckets[b])}):", [t[1] for t in buckets[b]])
    
    return buckets, passing, task_details

if __name__ == "__main__":
    get_bucketed_tasks()
