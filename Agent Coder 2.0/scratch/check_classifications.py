import json
from pathlib import Path
from collections import Counter

runs_dir = Path("runs/bfcl")
categories = ["multi_turn_base", "multi_turn_miss_func", "multi_turn_miss_param", "multi_turn_long_context"]

print("=== BFCL CATEGORY CLASSIFIER CONFUSION MATRIX ===\n")

matrix = {actual: Counter() for actual in categories}
all_records = []

for cat in categories:
    cat_dir = runs_dir / cat
    for p in cat_dir.glob("analysis/*/category_classification.json"):
        d = json.load(open(p, "r", encoding="utf-8"))
        pred = d.get("classified_category")
        tid = d.get("id")
        matrix[cat][pred] += 1
        all_records.append((tid, cat, pred, d.get("confidence"), d.get("reasoning")))

header = f"{'Actual Category':26s} | {'Pred: base':12s} | {'Pred: miss_func':16s} | {'Pred: miss_param':17s} | {'Pred: long_context':19s} | Total"
print(header)
print("-" * len(header))

for cat in categories:
    row = matrix[cat]
    base = row["multi_turn_base"]
    mf = row["multi_turn_miss_func"]
    mp = row["multi_turn_miss_param"]
    lc = row["multi_turn_long_context"]
    tot = sum(row.values())
    print(f"{cat:26s} | {base:12d} | {mf:16d} | {mp:17d} | {lc:19d} | {tot}")

print("\nTotal Classified Tasks:", len(all_records))
