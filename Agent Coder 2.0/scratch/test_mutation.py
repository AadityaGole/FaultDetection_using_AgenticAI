import sys
import os
import json
import tempfile
import pytest

sys.path.append("Agent Coder 2.0/.venv-bfcl/Lib/site-packages")
sys.path.append("Agent Coder 2.0")

# Test mutation on multi_turn_base_0
analysis_dir = "Agent Coder 2.0/runs/bfcl/multi_turn_base/analysis"
task_hash = "64f9cb6504a7eebaf2b89d816f94b3da59f337f717cf7b02c611417537b0d4da"

# Let's find the task hash for multi_turn_base_0
sum_path = "Agent Coder 2.0/runs/bfcl/multi_turn_base/run_summary.json"
summary = json.load(open(sum_path))
r_0 = next(r for r in summary['results'] if r['id'] == 'multi_turn_base_0')
prop_res_path = os.path.join('Agent Coder 2.0/runs/bfcl', r_0['property_test_results'])
prop_dir = os.path.dirname(prop_res_path)
print("prop_dir:", prop_dir)
prop_test_file = os.path.join(prop_dir, "property_tests.py")
print("prop_test_file exists:", os.path.exists(prop_test_file))

# Let's read the property test file
code = open(prop_test_file).read()
print("property tests code sample:\n", code[:300])
