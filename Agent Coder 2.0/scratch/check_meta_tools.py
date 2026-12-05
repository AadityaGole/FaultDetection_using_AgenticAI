import json

meta = json.load(open("Agent Coder 2.0/runs/bfcl/multi_turn_base/analysis/be204b353ac0a628192bd6b597bc2df8e36f25d2643ac4df9a7d2f88ce9aea95/property_tests_metadata.json"))
print("meta keys:", list(meta.keys()))
if "tool_schemas" in meta:
    print("tool_schemas in meta:", len(meta["tool_schemas"]), [t["name"] for t in meta["tool_schemas"]])
