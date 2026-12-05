import sys
sys.path.append("Agent Coder 2.0/.venv-bfcl/Lib/site-packages")

from bfcl_eval.eval_checker.multi_turn_eval.multi_turn_checker import state_checker, response_checker
import inspect

print("state_checker signature:", inspect.signature(state_checker))
print("response_checker signature:", inspect.signature(response_checker))
