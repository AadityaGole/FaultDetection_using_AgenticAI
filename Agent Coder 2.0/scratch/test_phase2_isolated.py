import sys
import os
import json

sys.path.append("Agent Coder 2.0/.venv-bfcl/Lib/site-packages")
sys.path.append("Agent Coder 2.0")

from utils.bfcl_property_tests import build_property_context, run_property_test_suite

PYTHON_EXEC = r"c:\Users\aadit\work\clg\20 credit\FaultDetection_using_AgenticAI\.venv\Scripts\python.exe"

print("Testing pytest invocation with PYTHON_EXEC...")
code = """
import pytest
from bfcl_property_context import CALLS

def test_calls_present():
    assert len(CALLS) > 0

def test_calls_is_list():
    assert isinstance(CALLS, list)
"""
context = {"CALLS": [{"tool_name": "ls", "arguments": {}}]}
res = run_property_test_suite(code, context, python_executable=PYTHON_EXEC, timeout_seconds=5)
print("Pytest result:", res)
