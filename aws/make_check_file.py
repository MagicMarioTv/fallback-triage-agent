"""Write data/s3_check.csv, the file that proves the S3 path: 5 good rows, 1 bad, 1 duplicate.

    python aws/make_check_file.py

The repo ignores every CSV (a real tracker must never be committed by accident), so this file
is generated, never committed, and the Lambda tests build the same text in memory.

It is a tracker export in the tracker tab's shape (all nineteen columns, the gate's columns
blank). The rows are copies, not new rows: S01 to S05 are five fitted rows (R02, R06, R14,
R22, R25) under new IDs with every other field unchanged, as X01 copies R01, so no labeling
round is opened and the agent's answer to each is already known from its source row.
S06 is bad on purpose (2026-13-40 has the right shape and is not a date), and the last line
repeats S03 exactly. Every value is invented. In no eval set and never part of a score.

Expected: the Lambda logs good 5, bad 1 (S06, start_date), duplicates 1, and Bucket Intake
appends S01 to S05. Uploaded a second time: appended 0, updated 0, unchanged 5.
"""
import csv
import io
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from make_tracker_seed import GATE_FIELDS, ROW_FIELDS  # noqa: E402
COPIES = [("S01", "R02"), ("S02", "R06"), ("S03", "R14"), ("S04", "R22"), ("S05", "R25")]
BAD = ("S06", "R10", {"start_date": "2026-13-40"})


def check_csv():
    """The check file's text, exactly as main() writes it."""
    rows = {r["row_id"]: r for r in json.loads((ROOT / "data" / "rows.json").read_text(encoding="utf-8"))["rows"]}
    header = ROW_FIELDS + GATE_FIELDS  # the tracker tab's columns, as make_tracker_seed.py writes them

    def copy(new_id, source_id, changes=None):
        row = {column: "" for column in header}
        row.update({k: v for k, v in rows[source_id].items() if k in header})
        row.update(changes or {})
        row["row_id"] = new_id
        return row

    out = [copy(new_id, source_id) for new_id, source_id in COPIES]
    out.append(copy(BAD[0], BAD[1], BAD[2]))
    out.append(dict(out[2]))  # S03 again, byte for byte
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=header, lineterminator="\n")
    writer.writeheader()
    writer.writerows(out)
    return buf.getvalue()


def main():
    path = ROOT / "data" / "s3_check.csv"
    path.write_text(check_csv(), encoding="utf-8", newline="")
    print(f"Wrote {path.relative_to(ROOT)} (ignored by git, as every CSV here is)")


if __name__ == "__main__":
    main()
