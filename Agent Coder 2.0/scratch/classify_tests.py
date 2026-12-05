import ast
import json
import glob
import os
import re

def classify_test_function(func_node: ast.FunctionDef, source_code: str) -> str:
    func_name = func_node.name.lower()
    body_source = ast.get_source_segment(source_code, func_node) or ""
    
    # 1. State-level
    if any(k in body_source.lower() for k in ["mock_state", "backend_state", "instance_state", "globals()"]):
        return "STATE"
        
    # 2. Ordering / Dependency
    if any(k in func_name for k in ["sequence", "ordering", "workflow_sequence", "flow"]):
        # Check if it actually asserts ordering or just uses sequence in name
        if any(op in body_source for op in ["<", ">", "index", "before", "after", "order"]):
            return "ORDERING"
            
    # 3. Argument-level: checks parameter arguments / values
    has_arg_check = False
    for node in ast.walk(func_node):
        if isinstance(node, ast.Subscript):
            # Checking dictionary subscript like args['path'] or call['arguments']
            has_arg_check = True
        elif isinstance(node, ast.Compare):
            # Checking equality of arguments or substring in argument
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

# Test across all tasks
cats = ['multi_turn_base', 'multi_turn_miss_func', 'multi_turn_miss_param', 'multi_turn_long_context']
classified = {"SUPERFICIAL": 0, "ARGUMENT": 0, "ORDERING": 0, "STATE": 0, "DEPENDENCY": 0}
all_classified_tests = []

for cat in cats:
    d = json.load(open(f'Agent Coder 2.0/runs/bfcl/{cat}/run_summary.json'))
    for r in d['results']:
        tid = r['id']
        prop_file = os.path.join(f'Agent Coder 2.0/runs/bfcl', os.path.dirname(r['property_test_results']), 'property_tests.py')
        if not os.path.exists(prop_file):
            continue
        code = open(prop_file, encoding='utf-8').read()
        try:
            tree = ast.parse(code)
        except SyntaxError:
            # e.g. miss_func_2 syntax error
            classified["SUPERFICIAL"] += 1
            all_classified_tests.append((tid, "syntax_error_test", "SUPERFICIAL"))
            continue
            
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.name.startswith('test_'):
                cat_type = classify_test_function(node, code)
                classified[cat_type] += 1
                all_classified_tests.append((tid, node.name, cat_type))

print("Total classified tests:", sum(classified.values()))
print("Breakdown:", classified)

failing_by_type = {"SUPERFICIAL": 0, "ARGUMENT": 0, "ORDERING": 0, "STATE": 0}
tasks_with_superficial_fail = set()
tasks_with_any_fail = set()

for cat in cats:
    d = json.load(open(f'Agent Coder 2.0/runs/bfcl/{cat}/run_summary.json'))
    for r in d['results']:
        tid = r['id']
        prop_res_path = os.path.join(f'Agent Coder 2.0/runs/bfcl', r['property_test_results'])
        prop_file = os.path.join(f'Agent Coder 2.0/runs/bfcl', os.path.dirname(r['property_test_results']), 'property_tests.py')
        prop_data = json.load(open(prop_res_path))
        failures = prop_data['report'].get('failures', [])
        if not failures:
            continue
        tasks_with_any_fail.add(tid)
        if not os.path.exists(prop_file):
            continue
        code = open(prop_file, encoding='utf-8').read()
        try:
            tree = ast.parse(code)
            func_map = {n.name: n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
        except SyntaxError:
            func_map = {}

        for f in failures:
            tname = f.get('test')
            if tname in func_map:
                ftype = classify_test_function(func_map[tname], code)
            else:
                ftype = 'SUPERFICIAL'
            failing_by_type[ftype] += 1
            if ftype == 'SUPERFICIAL':
                tasks_with_superficial_fail.add(tid)

print("Failing tests by type:", failing_by_type)
print("Tasks with any failure:", len(tasks_with_any_fail))
print("Tasks with at least one SUPERFICIAL failure:", len(tasks_with_superficial_fail))

