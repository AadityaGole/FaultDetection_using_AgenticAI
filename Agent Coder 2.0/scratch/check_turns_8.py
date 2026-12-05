import sys
sys.path.append("Agent Coder 2.0/.venv-bfcl/Lib/site-packages")
from bfcl_eval.utils import load_dataset_entry

prompts = load_dataset_entry("multi_turn_miss_func")
p8 = next(p for p in prompts if p['id'] == 'multi_turn_miss_func_8')
for i, turn in enumerate(p8['question']):
    content = turn[0]['content'] if isinstance(turn, list) else turn['content']
    print(f"--- Turn {i} ---")
    print(content[:180])
