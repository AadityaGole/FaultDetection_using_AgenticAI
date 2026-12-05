import json

raw = json.load(open('Agent Coder 2.0/runs/bfcl/multi_turn_base/responses/e77c4aa445ddc16b60c0429f64bf50c5bb1797f1fbc73059ef8c2f1f0a0584b4.json'))
print("multi_turn_base_10 inference_log keys:", list(raw['inference_log'].keys()) if isinstance(raw.get('inference_log'), dict) else len(raw.get('inference_log', [])))
if isinstance(raw.get('inference_log'), list):
    for i, log in enumerate(raw['inference_log']):
        print(f"--- Turn log {i} ---")
        if isinstance(log, dict):
            print("keys:", list(log.keys()))
            if 'model_response' in log:
                print("model_response:", str(log['model_response'])[:150])
