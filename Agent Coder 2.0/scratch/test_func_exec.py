import sys
sys.path.append("Agent Coder 2.0/.venv-bfcl/Lib/site-packages")
from bfcl_eval.eval_checker.multi_turn_eval.multi_turn_utils import execute_multi_turn_func_call
import ast

print("Testing simple call...")
res, instances = execute_multi_turn_func_call(
    func_call_list=["cd(folder='document')"],
    initial_config={'GorillaFileSystem': {'root': {'workspace': {'type': 'directory', 'contents': {}}}}},
    involved_classes=['GorillaFileSystem'],
    model_name="test",
    test_entry_id="test",
    long_context=False,
    is_evaL_run=True
)
print("Result:", res)
print("Instances:", instances)
