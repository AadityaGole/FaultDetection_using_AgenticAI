import sys
sys.path.append("Agent Coder 2.0/.venv-bfcl/Lib/site-packages")

from bfcl_eval.eval_checker.multi_turn_eval.multi_turn_utils import execute_multi_turn_func_call
import inspect

print("execute_multi_turn_func_call signature:")
print(inspect.signature(execute_multi_turn_func_call))
