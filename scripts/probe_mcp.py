"""Named checks against the flagship's MCP endpoint. Writes a JSON record and prints a summary.

    python scripts/probe_mcp.py <out.json> [--base URL] [--token-file PATH] [--compare RECORD]

The token is read from a file (by default tools/.flagship_mcp_token beside this repo) and is
never written to the record. With --compare, each check is also compared with the same named
check in an earlier record: HTTP status and the full response, timings ignored. Exits 1 if any
check differs or is missing from either side. The data's as of time is fixed, so a rerun on
unchanged data gives the same responses.
"""
import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLS_DIR = Path(os.environ.get("FTA_TOOLS_DIR", ROOT.parent / "tools"))
PROPOSED = "2025-11-25"

parser = argparse.ArgumentParser()
parser.add_argument("out_file")
parser.add_argument("--base", default="https://n8n.mariomoreno.dev")
parser.add_argument("--token-file", default=str(TOOLS_DIR / ".flagship_mcp_token"))
parser.add_argument("--compare", metavar="RECORD")
opts = parser.parse_args()

URL = opts.base.rstrip("/") + "/mcp/fta-tools"
TOKEN = Path(opts.token_file).read_text(encoding="utf-8").strip()


def post(body, token=TOKEN, session=None):
    headers = {"content-type": "application/json", "accept": "application/json, text/event-stream"}
    if token:
        headers["authorization"] = f"Bearer {token}"
    if session:
        headers["mcp-session-id"] = session
        headers["mcp-protocol-version"] = PROPOSED
    req = urllib.request.Request(URL, method="POST", data=json.dumps(body).encode(), headers=headers)
    t0 = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            status, hdrs, raw = r.status, dict(r.headers), r.read().decode()
    except urllib.error.HTTPError as e:
        status, hdrs, raw = e.code, dict(e.headers), e.read().decode()
    ms = round((time.monotonic() - t0) * 1000)
    hdrs = {k.lower(): v for k, v in hdrs.items()}
    # Streamable HTTP may answer as JSON or as one SSE event; keep the JSON-RPC message either way.
    msg = None
    if raw.strip():
        if "text/event-stream" in hdrs.get("content-type", ""):
            data = [line[5:].strip() for line in raw.splitlines() if line.startswith("data:")]
            msg = json.loads(data[-1]) if data else None
        else:
            try:
                msg = json.loads(raw)
            except json.JSONDecodeError:
                msg = raw
    return status, hdrs, msg, ms


record = {"endpoint": URL, "checks": []}


def check(name, expect, status, msg, ms, **extra):
    record["checks"].append({"check": name, "expect": expect, "http_status": status, "ms": ms, **extra, "response": msg})


INIT = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
    "protocolVersion": PROPOSED, "capabilities": {}, "clientInfo": {"name": "fta-probe", "version": "1"}}}

# Auth
s, h, m, ms = post(INIT, token=None)
check("no token", "403", s, m, ms)
s, h, m, ms = post(INIT, token="wrong" * 8)
check("wrong token", "403", s, m, ms)

# Session
s, h, m, ms = post(INIT)
session = h.get("mcp-session-id")
check("initialize", f"200, protocolVersion {PROPOSED}, a session ID", s, m, ms, session_id_present=bool(session))
post({"jsonrpc": "2.0", "method": "notifications/initialized"}, session=session)
s, h, m, ms = post({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, session=session)
check("tools/list", "six tools, get_triage_rules first in the build", s, m, ms)

# Values from the invented data: E-4120 is one of the two row codes deliberately missing
# from the SOP list, AS-30117 is a catalog asset, HOME a region with contacts.
CALLS = [
    ("rules", "get_triage_rules", {}, "the rule table, status 200"),
    ("code, listed", "lookup_status_code", {"code": "E-1101"}, "found true, with meaning, failure and what the SOP says"),
    ("code, lower case", "lookup_status_code", {"code": "e-1101"}, "the same answer as E-1101"),
    ("code, not in the SOP", "lookup_status_code", {"code": "E-4120"}, "found false, status 200"),
    ("code, empty", "lookup_status_code", {"code": ""}, "status 400, code is required"),
    ("code, no argument", "lookup_status_code", {}, "a schema error, not a lookup"),
    ("asset", "get_asset", {"asset_id": "AS-30117"}, "status 200, workflow, region, source, tracks"),
    ("asset, unknown", "get_asset", {"asset_id": "AS-99999"}, "status 404, no catalog record"),
    ("asset, malformed", "get_asset", {"asset_id": "30117"}, "status 400, malformed asset_id"),
    ("history", "get_asset_history", {"asset_id": "AS-30117"}, "status 200, events with hours before the as of time"),
    ("schedule tags", "get_schedule_tags", {"asset_id": "AS-30117"}, "status 200, pending or present"),
    ("contacts", "get_region_contacts", {"region": "HOME"}, "status 200, three contacts"),
    ("contacts, unknown region", "get_region_contacts", {"region": "MARS"}, "status 404, no contacts on record"),
]
for i, (name, tool, args, expect) in enumerate(CALLS, start=10):
    s, h, m, ms = post({"jsonrpc": "2.0", "id": i, "method": "tools/call",
                        "params": {"name": tool, "arguments": args}}, session=session)
    check(name, expect, s, m, ms, tool=tool, arguments=args)

Path(opts.out_file).write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
for c in record["checks"]:
    brief = json.dumps(c["response"], ensure_ascii=False)[:150] if c["response"] is not None else ""
    print(f"{c['check']:<26} {c['http_status']} {c['ms']:>5}ms  {brief}")

if opts.compare:
    # Everything a client sees is compared; timings and the endpoint URL are not.
    def comparable(c):
        return {k: v for k, v in c.items() if k not in ("ms", "expect")}

    before = {c["check"]: c for c in json.loads(Path(opts.compare).read_text(encoding="utf-8"))["checks"]}
    now = {c["check"]: c for c in record["checks"]}
    differing = 0
    print(f"\nCompared with {opts.compare}:")
    for name in list(before) + [n for n in now if n not in before]:
        if name not in now or name not in before:
            differing += 1
            print(f"  MISSING  {name}  ({'not run now' if name not in now else 'not in the record'})")
        elif comparable(now[name]) != comparable(before[name]):
            differing += 1
            print(f"  DIFF     {name}")
            for key in sorted(set(now[name]) | set(before[name])):
                a, b = before[name].get(key), now[name].get(key)
                if key not in ("ms", "expect") and a != b:
                    print(f"           {key}: was {json.dumps(a, ensure_ascii=False)[:200]}")
                    print(f"           {' ' * len(key)}  now {json.dumps(b, ensure_ascii=False)[:200]}")
        else:
            print(f"  MATCH    {name}")
    total = len(set(before) | set(now))
    print(f"{total - differing} of {total} checks match.")
    sys.exit(1 if differing else 0)
