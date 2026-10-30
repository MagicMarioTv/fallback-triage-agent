"""Write the Day 3 tracker seed: data/rows_test.json (the test row T01) and
data/tracker_seed.csv (the 30 fitted rows plus T01, ready to import as the Sheet's
tracker tab).

  python scripts/make_tracker_seed.py

The first ten columns are the row exactly as the agent's intake expects it (Check Row
requires every one, as a string). The rest start blank and are filled by the gate.
The row's own field is `status` (Failed, Delivered, ...), so the gate's result is
`triage_status`, never `status`. Every value here is invented.
"""
import csv
import json
import os

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROW_FIELDS = ["row_id", "asset_id", "title", "series_id", "partner", "status",
              "status_code", "start_date", "notes", "region"]
GATE_FIELDS = ["triage_status", "route", "verdict", "evidence", "confidence",
               "decision", "decided_by", "decided_at", "updated_at"]

# T01 exists to test the dead letter path: from agent v1.8, the lookups API answers
# 503 to every tool for AS-95030, so no proposal ever comes back. It is in no eval set.
TEST_ROWS = {
    "source": "Day 3 test rows, invented 10/30/2026; in no eval set",
    "as_of": "2026-10-19T14:00:00Z",
    "rows": [{
        "row_id": "T01",
        "asset_id": "AS-95030",
        "title": "Quiet Harbor S1E1",
        "series_id": "SR-950",
        "partner": "Aster",
        "status": "Failed",
        "status_code": "E-1101",
        "start_date": "2026-11-04",
        "notes": "[ops] Test row for the dead letter path. Its lookups are set to fail.",
        "region": "HOME",
    }],
}


def main():
    fitted = json.load(open(os.path.join(HERE, "data", "rows.json"), encoding="utf-8"))
    if fitted["as_of"] != TEST_ROWS["as_of"]:
        raise SystemExit("the test row's as of time must match rows.json")

    out_test = os.path.join(HERE, "data", "rows_test.json")
    with open(out_test, "w", encoding="utf-8", newline="\n") as f:
        json.dump(TEST_ROWS, f, indent=2, ensure_ascii=False)
        f.write("\n")

    rows = fitted["rows"] + TEST_ROWS["rows"]
    for r in rows:
        missing = [k for k in ROW_FIELDS if not isinstance(r.get(k), str)]
        if missing:
            raise SystemExit(f"{r.get('row_id')}: missing or not a string: {missing}")

    out_csv = os.path.join(HERE, "data", "tracker_seed.csv")
    with open(out_csv, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(ROW_FIELDS + GATE_FIELDS)
        for r in rows:
            w.writerow([r[k] for k in ROW_FIELDS] + [""] * len(GATE_FIELDS))
    print(f"{out_test}: 1 row")
    print(f"{out_csv}: {len(rows)} rows, {len(ROW_FIELDS) + len(GATE_FIELDS)} columns")


if __name__ == "__main__":
    main()
