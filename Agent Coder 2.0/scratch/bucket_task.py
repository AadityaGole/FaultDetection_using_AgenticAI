import json
import os

CATEGORIES = [
    "multi_turn_miss_param",
    "multi_turn_base",
    "multi_turn_miss_func",
    "multi_turn_long_context"
]

def analyze_all():
    all_tasks = {}
    
    for cat in CATEGORIES:
        summary_path = f"Agent Coder 2.0/runs/bfcl/{cat}/run_summary.json"
        if not os.path.exists(summary_path):
            continue
        summary = json.load(open(summary_path, encoding="utf-8"))
        results_by_id = {r['id']: r for r in summary.get('results', [])}
        failures_by_id = {f['id']: f['error'] for f in summary.get('failures', [])}

        cat_data = []
        for tid, err in failures_by_id.items():
            r = results_by_id.get(tid, {})
            rel_prop = r.get('property_test_results', '')
            prop_res_path = os.path.join('Agent Coder 2.0/runs/bfcl', rel_prop)
            
            prop_passed = False
            prop_fails = []
            if os.path.exists(prop_res_path):
                pr = json.load(open(prop_res_path, encoding="utf-8"))
                rep = pr.get('report', {})
                prop_passed = rep.get('passed', False)
                prop_fails = [f.get('message', '') for f in rep.get('failures', [])]
            
            repaired_path = os.path.join(os.path.dirname(prop_res_path), 'repaired_response.json')
            patches = None
            analysis = []
            if os.path.exists(repaired_path):
                rr = json.load(open(repaired_path, encoding="utf-8"))
                patches = rr.get('patches_applied', [])
                analysis = rr.get('analysis', [])
            
            err_str = str(err)
            
            # Structural check
            is_turn_mismatch = "turns do not match the expected trajectory length" in err_str or \
                               "Model response list is empty for turn" in err_str or \
                               "turn length mismatch" in err_str.lower()
            is_call_missing = "does not contain all the ground truth response" in err_str or \
                              "wrong number of function calls" in err_str.lower()
            
            # Bucket assignment logic:
            # D: Structural failure (turn count, missing or extra calls)
            # C: Property tests passed, but unit test fails (repair never triggered)
            # A: Property tests failed, patcher returned []
            # B: Property tests failed, patcher patched wrongly
            
            if is_turn_mismatch or is_call_missing:
                bucket = "D"
                sub_reason = "Turn length mismatch" if is_turn_mismatch else "Missing/extra ground truth calls"
            elif prop_passed:
                bucket = "C"
                sub_reason = "False pass in property tests"
            elif patches is not None and len(patches) == 0:
                bucket = "A"
                sub_reason = f"Patcher returned [] ({[a.get('verdict') for a in analysis]})"
            elif patches is not None and len(patches) > 0:
                bucket = "B"
                sub_reason = f"Patcher applied {len(patches)} patch(es) but state mismatch remained"
            else:
                bucket = "C"
                sub_reason = "No patcher execution"

            item = {
                "id": tid,
                "cat": cat,
                "prop_passed": prop_passed,
                "patches_count": len(patches) if patches is not None else 0,
                "verdicts": [a.get("verdict") for a in analysis],
                "err_str": err_str,
                "bucket": bucket,
                "sub_reason": sub_reason
            }
            cat_data.append(item)
            
        all_tasks[cat] = cat_data

    # Print summary per category and overall
    total_buckets = {"A": [], "B": [], "C": [], "D": []}
    
    for cat in CATEGORIES:
        tasks = all_tasks[cat]
        b_c = {"A": [], "B": [], "C": [], "D": []}
        for t in tasks:
            b_c[t["bucket"]].append(t["id"])
            total_buckets[t["bucket"]].append(t["id"])
            
        print(f"\n==========================================")
        print(f"Category: {cat} (Failed: {len(tasks)})")
        print(f"==========================================")
        for b in ["A", "B", "C", "D"]:
            print(f"  Bucket {b}: {len(b_c[b])} tasks -> {b_c[b]}")
            
    print(f"\n==========================================")
    print(f"TOTAL BENCHMARK (Failed: {sum(len(v) for v in all_tasks.values())})")
    print(f"==========================================")
    for b in ["A", "B", "C", "D"]:
        print(f"  Bucket {b} Total: {len(total_buckets[b])} tasks")
        
    return all_tasks

if __name__ == "__main__":
    analyze_all()
