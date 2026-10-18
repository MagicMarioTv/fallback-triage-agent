"""Compare two scored runs row by row.

    python scripts/compare_runs.py eval/runs/2026-10-17_v1.json eval/runs/2026-10-17_v1.1.json

Names every row whose label moved and every row whose answer moved, then puts
the two summaries side by side. w7 showed that a change which moves labels can
look like a change which moves answers; listing them apart keeps that honest.
"""
import json
import sys
from pathlib import Path


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def pair(r, prefix=""):
    return f"{r[prefix + 'route']}/{r[prefix + 'verdict']}"


def mark(r):
    return "right" if r["route_ok"] and r["verdict_ok"] else ("route right" if r["route_ok"] else "wrong")


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    a, b = load(sys.argv[1]), load(sys.argv[2])
    rows_a = {r["row_id"]: r for r in a["rows"]}
    rows_b = {r["row_id"]: r for r in b["rows"]}
    shared = sorted(set(rows_a) & set(rows_b))
    if set(rows_a) != set(rows_b):
        print(f"Only in one run: {sorted(set(rows_a) ^ set(rows_b))}")

    print(f"{a['run']} ({a['agent_version']}, {a['model']})  ->  {b['run']} ({b['agent_version']}, {b['model']})")
    labels_moved = [rid for rid in shared if pair(rows_a[rid], "label_") != pair(rows_b[rid], "label_")]
    print(f"\nLabels moved: {len(labels_moved)}")
    for rid in labels_moved:
        print(f"  {rid}: {pair(rows_a[rid], 'label_')} -> {pair(rows_b[rid], 'label_')}")

    answers_moved = [rid for rid in shared if pair(rows_a[rid]) != pair(rows_b[rid])]
    print(f"\nAnswers moved: {len(answers_moved)}")
    for rid in answers_moved:
        x, y = rows_a[rid], rows_b[rid]
        print(f"  {rid}: {pair(x)} ({mark(x)}) -> {pair(y)} ({mark(y)}) | label {pair(y, 'label_')}")

    sa, sb = a["summary"], b["summary"]
    print(f"\n{'':24}{a['run']:>22}{b['run']:>22}")
    for key, name in [("route_correct", "route correct"), ("verdict_correct", "verdict correct"),
                      ("proposals_with_problems", "flagged proposals"), ("cost_per_row_usd", "cost per row ($)"),
                      ("mean_tool_calls", "tool calls per row"), ("mean_latency_s", "seconds per row")]:
        print(f"{name:24}{sa[key]:>22}{sb[key]:>22}")
    for key in sa["errors_by_cost"]:
        print(f"{key:24}{sa['errors_by_cost'][key]:>22}{sb['errors_by_cost'][key]:>22}")
    nha, nhb = sa["needs_human"], sb["needs_human"]
    print(f"{'needs a human (both)':24}{nha['both']:>22}{nhb['both']:>22}")


if __name__ == "__main__":
    main()
