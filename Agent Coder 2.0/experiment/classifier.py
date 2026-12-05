"""Classify generated pytest property tests into structural/semantic categories."""

from __future__ import annotations

import ast
from typing import Any


def classify_test_function(func_node: ast.FunctionDef, source_code: str) -> str:
    """Classify a single test function AST node into:
    - SUPERFICIAL (tool presence, call count > 0, schema checks)
    - ARGUMENT (checks parameter values, literals)
    - ORDERING (relative indices, sequence)
    - STATE (checks backend state after execution)
    - DEPENDENCY (prerequisite call dependency)
    """
    func_name = func_node.name.lower()
    body_source = ast.get_source_segment(source_code, func_node) or ""
    
    # 1. State-level
    if any(k in body_source.lower() for k in ["mock_state", "backend_state", "instance_state", "globals()"]):
        return "STATE"
        
    # 2. Ordering / Dependency
    if any(k in func_name for k in ["sequence", "ordering", "workflow_sequence", "flow"]):
        if any(op in body_source for op in ["<", ">", "index", "before", "after", "order"]):
            return "ORDERING"
            
    # 3. Argument-level: checks parameter arguments / values
    has_arg_check = False
    for node in ast.walk(func_node):
        if isinstance(node, ast.Subscript):
            has_arg_check = True
        elif isinstance(node, ast.Compare):
            for comp in node.comparators:
                if isinstance(comp, ast.Constant) and isinstance(comp.value, str):
                    if len(comp.value) > 2 and comp.value not in ["list", "dict", "str"]:
                        has_arg_check = True

    if any(k in func_name for k in ["arguments", "parameters", "argument", "parameter", "arg", "param"]):
        if has_arg_check:
            return "ARGUMENT"

    # 4. Superficial: tool presence, schema validity, call count, type checks
    if any(k in func_name for k in [
        "schema", "validity", "existence", "presence", "structure", "non_empty", 
        "tool_names", "called_functions", "required_tool", "calls_exist"
    ]):
        return "SUPERFICIAL"
        
    if has_arg_check:
        return "ARGUMENT"
        
    return "SUPERFICIAL"


def get_task_test_classifications(prop_file_path: str) -> dict[str, str]:
    """Parse a property_tests.py file and return a mapping of test_name -> category."""
    import os
    if not os.path.exists(prop_file_path):
        return {}
    
    try:
        with open(prop_file_path, "r", encoding="utf-8") as f:
            code = f.read()
        tree = ast.parse(code)
    except Exception:
        return {}

    classifications = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
            classifications[node.name] = classify_test_function(node, code)
    return classifications
