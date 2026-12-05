import sys
sys.path.append("Agent Coder 2.0/.venv-bfcl/Lib/site-packages")
from bfcl_eval.utils import load_dataset_entry

prompts = load_dataset_entry("multi_turn_base")
sample = prompts[0]
print("sample keys from load_dataset_entry:", list(sample.keys()))
if "function" in sample:
    print("function list len:", len(sample["function"]), [f["name"] for f in sample["function"][:5]])
