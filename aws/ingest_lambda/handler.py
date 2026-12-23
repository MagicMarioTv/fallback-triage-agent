"""S3 to the tracker: read a tracker export that landed in S3, check each row, post the good ones.

An upload under exports/ in the bucket starts this function. It never sends a row to the
agent. It posts to Bucket Intake, an n8n webhook that writes the tracker tab, and Bucket Run
picks rows up from there like any other, so no row skips the Slack gate
(Build_Flagship_Day3.md, section 5, in the roadmap folder).

This function keeps no memory between runs. It drops duplicates inside one file; across
files, Bucket Intake matches on row_id, so the same file uploaded twice changes nothing.

Every value it needs from outside comes from two environment variables:
  INTAKE_URL       Bucket Intake's webhook URL (not a secret)
  TOKEN_PARAMETER  the name of the SSM SecureString holding Bucket Intake's token
The token itself is never in the code, the repo or an environment variable.
"""
import csv
import datetime
import hashlib
import io
import json
import os
import re
import urllib.parse
import urllib.request

# The row exactly as the agent's intake expects it. Any other column in the export (the
# gate's verdict, decision, Fixed and so on) is ignored, so a file can never set a decision.
ROW_FIELDS = ["row_id", "asset_id", "title", "series_id", "partner", "status",
              "status_code", "start_date", "notes", "region"]
REQUIRED = ["row_id", "asset_id", "status_code", "start_date"]
ROW_ID = re.compile(r"^[A-Za-z0-9_-]{1,32}$")
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
# A cell starting with one of these can be read as a formula by a spreadsheet.
FORMULA_START = ("=", "+", "@")
# Tabs and line breaks are fine in a note; anything else below a space is not text.
CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
MAX_FIELD = 2000
MAX_BYTES = 1_000_000
MAX_ROWS = 500

_token = None  # read from SSM on the first call after a cold start, then kept


class FileRejected(Exception):
    """The whole file is unusable. Retrying cannot fix it, so it is logged, not raised."""


def problem(row):
    """The reason a row is bad, or None if it is good."""
    for field in REQUIRED:
        if not row[field]:
            return f"{field} is blank"
    if not ROW_ID.match(row["row_id"]):
        return "row_id may hold only letters, digits, - and _ (at most 32)"
    if not DATE.match(row["start_date"]):
        return f"start_date {row['start_date']!r} is not YYYY-MM-DD"
    try:
        datetime.date.fromisoformat(row["start_date"])
    except ValueError:
        return f"start_date {row['start_date']!r} is not a real date"
    for field, value in row.items():
        if value.startswith(FORMULA_START):
            return f"{field} starts with {value[0]!r}, which a spreadsheet can read as a formula"
        if len(value) > MAX_FIELD:
            return f"{field} is longer than {MAX_FIELD} characters"
        if CONTROL.search(value):
            return f"{field} holds a control character"
    return None


def row_hash(row):
    """One fingerprint of the row's fields, in order. Two rows with the same one are the same row."""
    joined = "\x1f".join(row[field] for field in ROW_FIELDS)
    return hashlib.sha256(joined.encode("utf-8")).hexdigest()


def check_rows(text):
    """Split one CSV into good rows, bad rows (with the reason) and a count of duplicates.

    strict makes a broken quote an error. Without it, an unclosed quote swallows the rows after
    it into one note, and they vanish with nothing in the log.
    """
    try:
        return split_rows(text)
    except csv.Error as e:
        raise FileRejected(f"not a readable CSV: {e}")


def split_rows(text):
    # newline=None reads Windows and old Mac line endings as plain ones.
    reader = csv.DictReader(io.StringIO(text, newline=None), strict=True)
    header = reader.fieldnames or []
    missing = [field for field in ROW_FIELDS if field not in header]
    if missing:
        raise FileRejected(f"the header is missing {', '.join(missing)}")
    repeated = [field for field in ROW_FIELDS if header.count(field) > 1]
    if repeated:
        raise FileRejected(f"the header repeats {', '.join(repeated)}")

    good, bad, duplicates = [], [], 0
    seen_hashes, seen_ids = set(), {}
    for raw in reader:
        line = reader.line_num  # the line the row ends on; a note can span lines
        if None in raw:
            bad.append({"line": line, "row_id": raw.get("row_id") or "", "reason": "more values than the header has columns"})
            continue
        row = {field: (raw.get(field) or "").strip() for field in ROW_FIELDS}
        reason = problem(row)
        if reason:
            bad.append({"line": line, "row_id": row["row_id"], "reason": reason})
            continue
        digest = row_hash(row)
        if digest in seen_hashes:
            duplicates += 1
            continue
        if row["row_id"] in seen_ids:
            bad.append({"line": line, "row_id": row["row_id"],
                        "reason": f"row_id already used on line {seen_ids[row['row_id']]} with different values"})
            continue
        seen_hashes.add(digest)
        seen_ids[row["row_id"]] = line
        good.append(row)

    if len(good) > MAX_ROWS:
        raise FileRejected(f"{len(good)} good rows; at most {MAX_ROWS} a file")
    return {"good": good, "bad": bad, "duplicates": duplicates,
            "ignored_columns": [h for h in header if h not in ROW_FIELDS]}


def read_object(bucket, key):
    import boto3  # in the Lambda runtime; imported here so the tests run without AWS
    obj = boto3.client("s3").get_object(Bucket=bucket, Key=key)
    if obj["ContentLength"] > MAX_BYTES:
        raise FileRejected(f"{obj['ContentLength']} bytes; at most {MAX_BYTES}")
    try:
        return obj["Body"].read().decode("utf-8-sig")  # -sig drops the mark Excel puts first
    except UnicodeDecodeError:
        raise FileRejected("the file is not UTF-8 text")


def token():
    global _token
    if _token is None:
        import boto3
        param = boto3.client("ssm").get_parameter(Name=os.environ["TOKEN_PARAMETER"], WithDecryption=True)
        _token = param["Parameter"]["Value"]
    return _token


def post_rows(rows, source):
    """One request for the whole file. An error status raises, so Lambda retries the event;
    that is safe, because Bucket Intake matches on row_id."""
    request = urllib.request.Request(
        os.environ["INTAKE_URL"],
        data=json.dumps({"source": source, "rows": rows}).encode("utf-8"),
        headers={"Content-Type": "application/json", "X-Bucket-Token": token()},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=20) as response:
        return json.loads(response.read().decode("utf-8"))


def process(bucket, key):
    """One file: check it, post the good rows, log one line of counts. Returns that line."""
    source = f"s3://{bucket}/{key}"
    try:
        result = check_rows(read_object(bucket, key))
    except FileRejected as e:
        log = {"file": source, "rejected": str(e)}
        print(json.dumps(log))
        return log

    log = {"file": source, "good": len(result["good"]), "bad": len(result["bad"]),
           "duplicates": result["duplicates"], "bad_rows": result["bad"],
           "ignored_columns": result["ignored_columns"]}
    log["intake"] = post_rows(result["good"], source) if result["good"] else "nothing to post"
    print(json.dumps(log))
    return log


def handler(event, context):
    results = []
    for record in event.get("Records", []):
        bucket = record["s3"]["bucket"]["name"]
        # S3 sends the key URL encoded: a space arrives as "+". Decode it or the read 404s.
        key = urllib.parse.unquote_plus(record["s3"]["object"]["key"])
        results.append(process(bucket, key))
    return results
