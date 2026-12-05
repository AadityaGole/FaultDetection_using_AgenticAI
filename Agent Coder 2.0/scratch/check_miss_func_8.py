import sys
sys.path.append("Agent Coder 2.0/.venv-bfcl/Lib/site-packages")
from bfcl_eval.utils import load_dataset_entry

prompts = load_dataset_entry("multi_turn_miss_func")
p8 = next(p for p in prompts if p['id'] == 'multi_turn_miss_func_8')
print("p8 keys:", list(p8.keys()))
print("p8 function len:", len(p8['function']), [f['name'] for f in p8['function']])
print("p8 excluded_function:", p8.get('excluded_function'))
print("p8 involved_classes:", p8.get('involved_classes'))
