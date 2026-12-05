from run_phase1_analysis import analyze_bucket_d

records = analyze_bucket_d()
for r in records:
    print(f"{r['task_id']:<28} | UserTurns: {r['num_user_turns']} | GenTurns: {r['num_gen_turns']} | Subtype: {r['subtype']:<22} | Catchable: {r['deterministic_catchable']}")
    print(f"   BFCL Error: {r['bfcl_error'][:110]}")
