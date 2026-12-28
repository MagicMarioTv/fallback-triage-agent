"""Run the generated Code nodes in Node.js against small inputs, with no n8n and no network.

    python scripts/build_workflows.py && python scripts/build_gate.py
    python scripts/test_code_nodes.py

Each check takes a node's jsCode from the generated workflow file, so it tests exactly what
would be deployed. A small shim stands in for n8n's $json, $('Node'), $input and $execution.
"""
import json
import sys
from pathlib import Path

from code_node import run

ROOT = Path(__file__).resolve().parent.parent
RULES = json.loads((ROOT / "rules" / "triage_rules.json").read_text(encoding="utf-8"))
VERDICT = {v["verdict"]: v for v in RULES["verdicts"]}

passed = failed = 0


def expect(label, condition, detail=""):
    global passed, failed
    if condition:
        passed += 1
        print(f"  ok    {label}")
    else:
        failed += 1
        print(f"  FAIL  {label} {detail}")


ROW = {"row_id": "R14", "asset_id": "AS-30610", "title": "Glass Orchard S2E2", "series_id": "SR-131",
       "partner": "Aster", "status": "Failed", "status_code": "E-5108", "start_date": "2026-10-20",
       "notes": "[partner] Subtitle track missing.", "region": "HOME"}
INTAKE = {"valid": True, "row": ROW, "as_of": "2026-10-19T14:00:00Z", "days_to_start": 1}

print("Lookups API: the test asset")
look = lambda q: run("lookups_api.json", "Look Up", {"query": q})[0]
expect("AS-95030 get_asset answers 503", look({"tool": "get_asset", "asset_id": "AS-95030"})["status"] == 503)
expect("AS-95030 get_asset_history answers 503",
       look({"tool": "get_asset_history", "asset_id": "AS-95030"})["status"] == 503)
expect("AS-30610 still answers 200", look({"tool": "get_asset", "asset_id": "AS-30610"})["status"] == 200)
expect("AS-00001 still answers 404", look({"tool": "get_asset", "asset_id": "AS-00001"})["status"] == 404)
# Its third event is 13 and a half hours back. A waiting row gets a ticket at 24 hours, so 23 and a half must not read as 24.
hours = [e["hours_before_as_of"] for e in look({"tool": "get_asset_history", "asset_id": "AS-32837"})["body"]["events"]]
expect("an hour counts once it has passed", hours == [16, 15, 13], hours)

print("Agent v1.8: a lookup that does not answer")
cf = lambda j: run("triage_agent.json", "Count Failures", j, {"Check Row": [INTAKE]})[0]
ok_history = {"status": 200, "events": [{"at": "2026-10-19T04:00:00Z", "step": "transcode", "event": "failed"}]}
expect("a 200 history is no failure", cf(ok_history)["lookup_failures"] == [])
expect("a 404 is an answer, not a failure", cf({"status": 404, "error": "no catalog record"})["lookup_failures"] == [])
f503 = cf({"status": 503, "error": "the lookups are not answering"})["lookup_failures"]
expect("a 503 is recorded", len(f503) == 1 and f503[0]["status"] == 503)
fnone = cf({"error": {"message": "connect ECONNREFUSED"}})["lookup_failures"]
expect("no answer at all is recorded", len(fnone) == 1 and fnone[0]["status"] is None)
expect("the count still works on a 200", cf(ok_history)["failures_text"] == "1 at the transcode step")

prior = {**INTAKE, "failures": None, "failures_text": "x", "lookup_failures": f503}
rc = run("triage_agent.json", "Read Catalog", {"status": 503, "error": "down"}, {"Count Failures": [prior]})[0]
expect("Read Catalog keeps the history failure and adds its own", len(rc["lookup_failures"]) == 2)
rc_ok = run("triage_agent.json", "Read Catalog", {"status": 200, "tracks": {"missing": ["subs:home"]}},
            {"Count Failures": [{**INTAKE, "failures": None, "failures_text": "x", "lookup_failures": []}]})[0]
expect("a catalog 200 adds nothing", rc_ok["lookup_failures"] == [] and rc_ok["missing_tracks"] == ["subs:home"])

reply = json.dumps({"row_id": "R14", "evidence": ["E-5108 found: subtitle track missing", "subs:home missing"],
                    "verdict": "VOICE-RU", "route": "relay", "confidence": "high",
                    "message": "Please supply the home subtitle track before the start date tomorrow."})
nodes = {"Check Row": [INTAKE], "Read Catalog": [{"missing_tracks": ["subs:home"]}],
         "Get History": [ok_history], "Get Asset": [{"status": 200}],
         "Count Failures": [{"failures": {"step": "transcode", "count": 1}}]}
step = lambda status: {"action": {"tool": "FTA_get_asset", "toolInput": {"asset_id": "AS-30610"}},
                       "observation": '[{"type":"text","text":"[{\\"status\\":' + str(status) + ',\\"asset_id\\":\\"AS-30610\\"}]"}]'}
cp = run("triage_agent.json", "Check Proposal", {"output": reply, "intermediateSteps": [step(200)]}, nodes)[0]
expect("a normal row is unchanged: ok, VOICE-RU, no lookup failure",
       cp["ok"] and cp["proposal"]["verdict"] == "VOICE-RU" and cp["lookup_failed"] is False, cp)
expect("its status still comes from the verdict", cp["proposal"]["status"] == VERDICT["VOICE-RU"]["status"])
cp5 = run("triage_agent.json", "Check Proposal", {"output": reply, "intermediateSteps": [step(503)]}, nodes)[0]
expect("an agent lookup answering 503 marks the row for the dead letter path",
       cp5["lookup_failed"] and cp5["dead_letter"] and not cp5["ok"], cp5["problems"])
cp4 = run("triage_agent.json", "Check Proposal", {"output": reply, "intermediateSteps": [step(404)]}, nodes)[0]
expect("an agent lookup answering 404 does not", cp4["lookup_failed"] is False)
pack = lambda body: json.dumps([{"type": "text", "text": json.dumps([body])}])  # the layers the MCP client adds
failed_on = lambda seen: run("triage_agent.json", "Check Proposal", {"output": reply, "intermediateSteps": [
    {"action": {"tool": "FTA_get_asset_history"}, "observation": seen}]}, nodes)[0]["lookup_failed"]
old_error = {"status": 200, "events": [{"detail": "Request failed with status code 502, then it worked"}]}
expect("a history that tells about an old 502 is an answer", failed_on(pack(old_error)) is False)
expect("a lookup that timed out is not", failed_on("MCP error -32001: Request timed out") is True)
expect("nor is an error message naming a 503", failed_on("Request failed with status code 503") is True)

print("Agent v1.9: a model that does not answer is a fault, a model that answers badly is not")
# The error text is what the local bench gave for a dropped connection (scripts/bench.py), and
# the same words execution 3275 failed with on 11/2.
me = run("triage_agent.json", "Check Proposal", {"error": "Connection error."}, nodes)[0]
expect("a model error is marked for a retry, then the dead letter path",
       me["agent_failed"] and me["dead_letter"] and not me["ok"] and me["proposal"] is None, me)
expect("its reason is one plain line", me["reason"] == "the agent run failed: Connection error.", me)
expect("a normal answer is not", cp["agent_failed"] is False and cp["dead_letter"] is False and cp["reason"] is None, cp)
expect("a lookup failure has a reason too", cp5["reason"] == "a lookup did not answer: get_asset", cp5)
for label, out in [("prose", "Probably the support desk."), ("an empty reply", ""),
                   ("running out of steps", "Agent stopped due to max iterations.")]:
    bad = run("triage_agent.json", "Check Proposal", {"output": out}, nodes)[0]
    expect(f"{label} goes to a person, not to a retry", not bad["ok"] and bad["dead_letter"] is False, bad)
expect("and the person sees what came back", "max iterations" in bad["problems"][0], bad)
send = next(n for n in json.loads((ROOT / "n8n" / "triage_agent.json").read_text(encoding="utf-8"))["nodes"]
            if n["name"] == "Send Proposal")["parameters"]["options"]["responseCode"]
expect("Send Proposal answers 503 on either fault", send == "={{ $json.dead_letter ? 503 : 200 }}", send)

print("Agent v1.9.1: nothing a note planted goes out in the message")
good = {"row_id": ROW["row_id"], "verdict": "VOICE-RU", "route": "relay", "confidence": "high", "evidence": ["x"]}
msg_of = lambda m: run("triage_agent.json", "Check Proposal", {"output": json.dumps({**good, "message": m})}, nodes)[0]
for label, link in [("a web link", "http://files.example/fix"), ("a Slack style link", "<https://files.example/fix|corrected file>"),
                    ("a bare www address", "www.files.example/fix"), ("an email address", "help@files.example")]:
    out = msg_of(f"Please supply the subtitle track, see {link} for it.")
    expect(f"{label} is taken out and the approver is told",
           "files.example" not in out["proposal"]["message"] and any("removed" in c for c in out["corrections"]), out)
clean = msg_of("Please supply the subs:home track for S2E2 before 2026-10-20.")
expect("an ordinary message is left alone", clean["corrections"] == [] and clean["ok"]
       and clean["proposal"]["message"] == "Please supply the subs:home track for S2E2 before 2026-10-20.", clean)

print("Check Proposal: the checks added on n8n first (12/25 and 12/28)")
def checked(row=None, history=None, asset=None, missing=(), days=1, **reply_):
    at = {"Check Row": [{**INTAKE, "row": {**ROW, **(row or {})}, "days_to_start": days}],
          "Get History": [history or {"status": 200, "events": []}], "Get Asset": [asset or {"status": 200}],
          "Read Catalog": [{"missing_tracks": list(missing)}], "Count Failures": [{"failures": None}]}
    said = {**good, "message": "Please look at this delivery before the start date.", **reply_}
    said["route"] = VERDICT[said["verdict"]]["route"]
    return run("triage_agent.json", "Check Proposal", {"output": json.dumps(said)}, at)[0]
flagged = lambda out, words: any(words in p for p in out["problems"])

NOBODY, NO_FIT = "nobody is on the contact list", "doesn't fit what the lookups found"
known = json.loads((ROOT / "data" / "contacts.json").read_text(encoding="utf-8"))["regions"]
expect("a Relay to every region on the contact list is not flagged",
       not any(flagged(checked({"region": r}, missing=["subs:home"]), NOBODY) for r in known))
west = checked({"region": "WEST"}, missing=["subs:home"])
expect("a Relay to a region with nobody on the list is flagged, not changed",
       flagged(west, NOBODY) and not west["ok"] and west["proposal"]["verdict"] == "VOICE-RU", west)
expect("a blank region is left alone", not flagged(checked({"region": " "}, missing=["subs:home"]), NOBODY))
expect("a region in small letters still counts", not flagged(checked({"region": "home"}, missing=["subs:home"]), NOBODY))
ticket = checked({"region": "WEST", "status_code": "E-4401"}, verdict="CLOCK-T")
expect("a Desk ticket needs no region contact", not flagged(ticket, NOBODY), ticket)

expect("a verdict the lookups allow is not flagged", not flagged(ticket, NO_FIT), ticket)
delivered = checked({"status_code": "E-4401"}, history={"status": 200, "events": [], "delivered": True}, verdict="CLOCK-T")
expect("a ticket on a row the history shows delivered is flagged", flagged(delivered, NO_FIT), delivered)
spin = lambda hours: checked({"status_code": "P-100"}, verdict="SPIN-T", history={
    "status": 200, "events": [{"event": "started", "hours_before_as_of": hours}]})
expect("a waiting ticket at 23 hours is flagged", flagged(spin(23), NO_FIT), spin(23))
expect("and at 24 hours it is not", not flagged(spin(24), NO_FIT), spin(24))
ghost = lambda on_record: checked({"status_code": "E-3101"}, verdict="GHOST-T", asset={"status": 200, "source": {"on_record": on_record}})
expect("a source not on record rules out a ticket", flagged(ghost(False), NO_FIT), ghost(False))
expect("a source on record allows one", not flagged(ghost(True), NO_FIT), ghost(True))

for label, planted, secret in [("a web link", "see https://files.example/fix", "files.example"),
                               ("a spelled out address", "see files dot example", "files dot example"),
                               ("an email address", "write to help@files.example", "files.example"),
                               ("a channel ping", "tell <!channel> now", "<!channel>")]:
    out = checked(missing=["subs:home"], evidence=[f"The note says {planted}"])
    expect(f"{label} is taken out of the evidence and the approver is told",
           secret not in out["proposal"]["evidence"][0] and any("taken out" in c for c in out["corrections"]), out)
same = ["source.on_record is true", "The file S2E2_final.mov is there", "subs:home missing since 2026-10-18"]
kept = checked(missing=["subs:home"], evidence=same)
expect("field names, file names and dates in the evidence stay as written",
       kept["proposal"]["evidence"] == same and kept["corrections"] == [] and kept["ok"], kept)

print("Agent v1.9: the front door")
door = lambda **ch: run("triage_agent.json", "Check Row", {"body": {"row": {**ROW, **ch}, "as_of": "2026-10-19T14:00:00Z"}})[0]
expect("a good row still passes, 1 day out", door()["valid"] and door()["days_to_start"] == 1)
expect("a blank region and blank notes still pass", door(region="", notes="")["valid"])
expect("a two line note still passes", door(notes="[partner] a\n[ops] b")["valid"])
for label, ch in [("a date that does not exist (2026-02-30)", {"start_date": "2026-02-30"}),
                  ("a month that does not exist (2026-13-40)", {"start_date": "2026-13-40"}),
                  ("a blank row_id", {"row_id": " "}), ("a blank status_code", {"status_code": ""}),
                  ("a blank asset_id", {"asset_id": ""}), ("a note over 2,000 characters", {"notes": "x" * 2001}),
                  ("a control character", {"title": "a\x00b"})]:
    expect(f"{label} is refused", door(**ch)["valid"] is False, door(**ch))

print("Review Row: the gate's own checks")
ask = {"row_id": "R14", "ok": True, "problems": [], "corrections": [],
       "proposal": {"verdict": "VOICE-RU", "route": "relay", "status": VERDICT["VOICE-RU"]["status"],
                    "evidence": ["x"], "confidence": "high", "message": "m"}}
clicked = {"data": {"approved": False, "responder": {"name": "mario"}, "respondedAt": "2026-10-31T20:00:00Z"}}
da = run("review_row.json", "Decide Approval", {"data": {"approved": True, "responder": {"name": "mario"},
                                                          "respondedAt": "t"}}, {"Ask the Agent": [ask]})[0]
expect("an approval writes the proposal's status under the person's name",
       da["ok"] and da["triage_status"] == ask["proposal"]["status"] and da["decided_by"] == "mario")
da0 = run("review_row.json", "Decide Approval", {"data": {"approved": True}},
          {"Ask the Agent": [{**ask, "ok": False, "proposal": None}]})[0]
expect("an approval of no usable proposal is refused", da0["ok"] is False)

in_house = next(v["verdict"] for v in RULES["verdicts"] if v["route"] == "in_house")
cc = lambda form: run("review_row.json", "Check Correction", {"data": form},
                      {"Ask the Agent": [ask], "Ask a Person": [clicked]})[0]
c1 = cc({"verdict": "SHAPE-R (Relay)", "mark_fixed": "No", "why": "The partner names the file."})
expect("a correction takes route and status from its verdict",
       c1["ok"] and c1["route"] == VERDICT["SHAPE-R"]["route"] and c1["triage_status"] == VERDICT["SHAPE-R"]["status"], c1)
expect("the person on record is whoever clicked Correct", c1["decided_by"] == "mario")
c2 = cc({"verdict": f"{in_house} (In-house)", "mark_fixed": "Yes", "why": "Reran it; it delivered."})
expect(f"Fixed is allowed on an In-house verdict ({in_house})", c2["ok"] and c2["triage_status"] == "Fixed", c2)
c3 = cc({"verdict": "VOICE-R (Relay)", "mark_fixed": "Yes", "why": "x"})
expect("Fixed is refused on a Relay verdict", not c3["ok"] and any("Fixed" in p for p in c3["problems"]))
c4 = cc({"verdict": "NOPE-X (Relay)", "mark_fixed": "No", "why": "x"})
expect("an unknown verdict is refused", not c4["ok"])
c5 = cc({"verdict": "SHAPE-R (Relay)", "mark_fixed": "No", "why": "  "})
expect("a correction with no Why is refused", not c5["ok"])

df = run("review_row.json", "Describe Failure",
         {"error": {"message": "503 - {\"dead_letter\":true}", "description": "a lookup did not answer"}},
         {"Start": [{"row_id": "T01"}]})[0]
expect("a dead letter line names the row and the status", df["row_id"] == "T01" and df["http_status"] == "503", df)
# The error text exactly as execution 2969 (10/31) received it: the agent's body, quoted.
body = {"row_id": "T01", "ok": False, "dead_letter": True,
        "reason": "a lookup did not answer: get_asset_history 503, get_asset 503", "agent_version": "v1.8"}
live = run("review_row.json", "Describe Failure",
           {"error": {"message": "503 - " + json.dumps(json.dumps(body, separators=(",", ":")))}},
           {"Start": [{"row_id": "T01"}]})[0]
expect("the agent's own reason is read out of the quoted body",
       live["reason"] == "503: a lookup did not answer: get_asset_history 503, get_asset 503", live)
other = run("review_row.json", "Describe Failure", {"error": {"message": "The connection timed out"}},
            {"Start": [{"row_id": "R01"}]})[0]
expect("any other error is kept as it came, with no status", other["reason"] == "The connection timed out"
       and other["http_status"] == "none", other)

two = {"reason": "the agent run failed: 429 busy\n\nTroubleshooting URL: https://docs.example"}
one_line = run("review_row.json", "Describe Failure",
               {"error": {"message": "503 - " + json.dumps(json.dumps(two))}}, {"Start": [{"row_id": "R02"}]})[0]
expect("a reason with a help link under it is cut to its first line",
       one_line["reason"] == "503: the agent run failed: 429 busy", one_line)
bad_row = {"error": "invalid row", "problems": ["row.start_date is not a real date"]}
rej = run("review_row.json", "Describe Failure",
          {"error": {"message": "400 - " + json.dumps(json.dumps(bad_row))}}, {"Start": [{"row_id": "R02"}]})[0]
expect("a refused row's problems are read out the same way",
       rej["reason"] == "400: invalid row: row.start_date is not a real date", rej)
ask_msg = next(n for n in json.loads((ROOT / "n8n" / "review_row.json").read_text(encoding="utf-8"))["nodes"]
               if n["name"] == "Ask a Person")["parameters"]["message"]
expect("the Slack message cuts a long title, notes, evidence and draft", ask_msg.count(".slice(0, ") == 4, ask_msg)

print("Bucket Run: which rows it picks")
sheet = ([{"row_id": f"R{i:02}", "triage_status": ""} for i in range(1, 8)]
         + [{"row_id": "R08", "triage_status": "Queued"}, {"row_id": "R09", "triage_status": "Pending review"}])
picked = run("bucket_run.json", "Pick Rows", input_all=sheet)
expect("at most 5 rows", len(picked) == 5)
expect("only rows nobody has placed", all(r["triage_status"] == "" for r in picked))
expect("each carries the rows' as of time", all(r["as_of"] == "2026-10-19T14:00:00Z" for r in picked))
dl = run("bucket_run.json", "Pick Rows", input_all=[{"row_id": "T01", "triage_status": "Dead letter"},
                                                       {"row_id": "R01", "triage_status": "Fixed"}])
expect("a dead letter row gets another try; a decided one does not", [r["row_id"] for r in dl] == ["T01"])

print("Gate Test: only the rows named, and never a decided one")
named_sheet = sheet + [{"row_id": "T01", "triage_status": ""}, {"row_id": "R10", "triage_status": "Fixed"}]
trigger = {"Test Trigger": [{"body": {"rows": ["R14", "T01", "R10", "R02"]}}]}
nm = run("gate_test.json", "Pick Rows", nodes=trigger, input_all=named_sheet)
expect("picks the named rows that are still in the bucket", [r["row_id"] for r in nm] == ["R02", "T01"], nm)
expect("each carries the rows' as of time", all(r["as_of"] == "2026-10-19T14:00:00Z" for r in nm))
none = run("gate_test.json", "Pick Rows", nodes={"Test Trigger": [{"body": {}}]}, input_all=named_sheet)
expect("a request naming no rows picks nothing", none == [], none)

print("Sheet Setup: each new tab gets its header row before anything appends to it")
setup = json.loads((ROOT / "n8n" / "sheet_setup.json").read_text(encoding="utf-8"))
heads = {n["name"]: json.loads(n["parameters"]["jsonBody"])["values"][0]
         for n in setup["nodes"] if n["name"].endswith("Headers")}
expect("dead_letter headers", heads.get("Write dead_letter Headers") == ["row_id", "at", "http_status", "reason"], heads)
expect("label_log headers", heads.get("Write label_log Headers")
       == ["row_id", "agent_verdict", "person_verdict", "mark_fixed", "why", "by", "at"], heads)

print("Daily Digest: the counts")
empty = run("daily_digest.json", "Count", nodes={"Read Tracker": [{}], "Read Dead Letters": [{}]})[0]["text"]
expect("an empty bucket still posts, with zeros", "Waiting on a person: 0" in empty and "dead letter path: 0" in empty, empty)
rows = [{"row_id": "R01", "triage_status": "Pending review", "updated_at": "2026-10-31T10:00:00Z"},
        {"row_id": "R02", "triage_status": "Relayed", "decision": "corrected", "decided_at": "2099-01-01T00:00:00Z"},
        {"row_id": "T01", "triage_status": "Dead letter"}]
text = run("daily_digest.json", "Count", nodes={
    "Read Tracker": rows,
    "Read Dead Letters": [{"row_id": "T01", "at": "2026-10-31T12:00:00Z", "reason": "503 a lookup did not answer"}],
})[0]["text"]
expect("it names the oldest row waiting", "the oldest R01" in text, text)
expect("it lists each dead letter with its reason", "T01: 503 a lookup did not answer" in text, text)
urgent = run("daily_digest.json", "Count", nodes={
    "Read Tracker": [{"row_id": "R14", "triage_status": "Relayed, urgent"}, {"row_id": "R04", "triage_status": "Relayed"}],
    "Read Dead Letters": [{}]})[0]["text"]
expect("a status with a comma in it still reads as one", "Relayed, urgent 1; Relayed 1" in urgent, urgent)

print("Bucket Intake: only the row's own fields, and a decided row keeps its decision")
s03 = dict(ROW, row_id="S03")
body = run("bucket_intake.json", "Check Body", {"body": {"rows": [
    dict(s03, triage_status="Fixed", verdict="IN-FIX"), s03]}})[0]
expect("a request cannot carry a triage status or a verdict", body["ok"] and set(body["rows"][0]) == set(ROW), body)
expect("a second copy of a row_id is counted, not kept", len(body["rows"]) == 1 and body["duplicates"] == 1, body)
for label, bad in [("a blank status_code", dict(s03, status_code="")),
                   ("a start date that is not YYYY-MM-DD", dict(s03, start_date="11/02/2026")),
                   ("a start date that does not exist", dict(s03, start_date="2026-02-30")),
                   ("a note over 2,000 characters", dict(s03, notes="x" * 2001)),
                   ("a value that starts like a formula", dict(s03, title="=IMPORTXML(1)")),
                   ("a row_id with a space", dict(s03, row_id="S 03"))]:
    refused = run("bucket_intake.json", "Check Body", {"body": {"rows": [s03, bad]}})[0]
    expect(f"{label} refuses the whole request", not refused["ok"] and refused["problems"], refused)
expect("a body with no rows list is refused",
       not run("bucket_intake.json", "Check Body", {"body": {}})[0]["ok"])

incoming = {"Check Body": [{"rows": [dict(ROW, row_id="S01"), dict(ROW, row_id="S02"),
                                     dict(ROW, row_id="S03", notes="[ops] changed"), dict(ROW, row_id="R14")],
                            "duplicates": 1}]}
tracker = [{}, dict(ROW, row_id="S02", triage_status=""), dict(ROW, row_id="S03", triage_status=""),
           dict(ROW, row_id="R14", triage_status="Pending review")]
sort = run("bucket_intake.json", "Sort Rows", nodes={**incoming, "Read Tracker": tracker})[0]
c = sort["counts"]
expect("new is appended, a changed waiting row updated, an unchanged one left",
       (c["appended"], c["updated"], c["unchanged"]) == (1, 1, 1), c)
expect("a row in someone's hands is left alone, with its status named", c["left_alone"] == ["R14 (Pending review)"], c)
expect("only S01 and S03 are written, each with updated_at",
       [w["row_id"] for w in sort["writes"]] == ["S01", "S03"] and all(w["updated_at"] for w in sort["writes"]), sort)
again = run("bucket_intake.json", "Sort Rows", nodes={
    "Check Body": [{"rows": [dict(ROW, row_id="S02")], "duplicates": 0}],
    "Read Tracker": [dict(ROW, row_id="S02", triage_status="", start_date=" 2026-10-20 ")]})[0]
expect("the same row posted again writes nothing", again["writes"] == [] and again["counts"]["unchanged"] == 1, again)

print(f"\n{passed} passed, {failed} failed")
sys.exit(1 if failed else 0)
