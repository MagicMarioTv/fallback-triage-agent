"""Build the Day 3 workflows: the Slack gate, the dead letter path and the daily digest.

    python scripts/build_gate.py

Writes, beside the three workflows build_workflows.py makes:
  n8n/sheet_setup.json   run once by hand: adds the dead_letter and label_log tabs
  n8n/review_row.json    one row: ask the agent, then a person in Slack, then write it back
  n8n/bucket_run.json    picks up to five rows nobody has placed and hands each to Review Row
  n8n/daily_digest.json  8am Eastern: what is waiting, decided or stuck, posted to Slack
  n8n/gate_test.json     test only: Bucket Run behind a webhook, for the rows named in the request,
                         so one row, a correction and test row T01 can each go through alone
                         (T01 is the last row of the tracker, so a real run reaches it last)
  n8n/bucket_intake.json the AWS piece's landing point: the S3 Lambda posts a file's good rows
                         here, and it appends or updates them in the tracker tab (added 11/2)

The plan is Build_Flagship_Day3.md in the roadmap folder. Like the agent, these call the
scored workflow from outside rather than sitting after it, so an eval run posts nothing to
Slack and leaves nothing waiting.

Three values are placeholders in the repo copies and filled in only for a deploy:
the tracker Sheet's ID (private, as w7's is), Review Row's workflow ID (unknown until
Review Row exists) and the Slack user ID of the one person allowed to approve (kept out
of the repo with the others). Set FTA_SHEET_ID, FTA_REVIEW_ROW_ID and FTA_APPROVER_ID to
also write filled copies to <FTA_TOOLS_DIR>/fta_deploy/, outside the repo. A deploy copy
is refused without FTA_APPROVER_ID: a placeholder left in the approver list would let
nobody approve.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_workflows import (  # noqa: E402
    AGENT_VERSION, BASE_URL, INTAKE_CRED, INTAKE_PATH, OUT, ROW_FIELDS, TOOLS_DIR,
    check, link, load, node, node_id,
)

SHEET_ID = "__FTA_TRACKER_SHEET_ID__"
REVIEW_ROW_ID = "__REVIEW_ROW_WORKFLOW_ID__"
APPROVER_ID = "__FTA_APPROVER_SLACK_ID__"
SHEET_NAME = "fta-tracker"
CHANNEL = "#fallback-triage"
ROWS_PER_RUN = 5          # Mario, 10/26: one run cannot flood the channel
DIGEST_HOUR = 8           # Mario, 10/26: 8am Eastern
TIMEZONE = "America/New_York"
QUEUED_STALE_HOURS = 1    # a row Queued longer than this is named in the digest

# The w7 credentials, reused. IDs are references, not secrets.
SHEETS_CRED = {"googleSheetsOAuth2Api": {"id": "SP4GKtMhnAhcTKeV", "name": "Google Sheets account"}}
SLACK_CRED = {"slackApi": {"id": "A5aesSaR36SpTURV", "name": "Slack account"}}

# The tracker tab: the row's own fields, then what the gate writes. The row has its own
# `status` (Failed, Processing, ...), so the gate's result is `triage_status`.
GATE_FIELDS = ["triage_status", "route", "verdict", "evidence", "confidence",
               "decision", "decided_by", "decided_at", "updated_at"]
DEAD_LETTER_FIELDS = ["row_id", "at", "http_status", "reason"]
LABEL_LOG_FIELDS = ["row_id", "agent_verdict", "person_verdict", "mark_fixed", "why", "by", "at"]


def doc():
    return {"__rl": True, "value": SHEET_ID, "mode": "id", "cachedResultName": SHEET_NAME}


def tab(name):
    return {"__rl": True, "value": name, "mode": "name"}


def schema(columns):
    return [{"id": c, "displayName": c, "required": False, "defaultMatch": False, "display": True,
             "type": "string", "canBeUsedToMatch": True, "removed": False} for c in columns]


def sheet_write(name, position, sheet, values, operation, match=None, options=None):
    """A Sheets append or update, in the column mapping shape w7 runs live."""
    return node(name, "n8n-nodes-base.googleSheets", 4.7, position, {
        "operation": operation,
        "documentId": doc(),
        "sheetName": tab(sheet),
        "columns": {"mappingMode": "defineBelow", "value": values,
                    "matchingColumns": [match] if match else [],
                    "schema": schema(values), "attemptToConvertTypes": False, "convertFieldsToString": False},
        "options": options or {},
    }, credentials=SHEETS_CRED)


def sheet_read(name, position, sheet, **extra):
    return node(name, "n8n-nodes-base.googleSheets", 4.7, position, {
        "operation": "read", "documentId": doc(), "sheetName": tab(sheet), "options": {},
    }, credentials=SHEETS_CRED, **extra)


def is_true(name, position, expression):
    return node(name, "n8n-nodes-base.if", 2.3, position, {
        "conditions": {
            "options": {"caseSensitive": True, "leftValue": "", "typeValidation": "strict", "version": 3},
            "conditions": [{"id": node_id("condition " + name), "leftValue": expression, "rightValue": "",
                            "operator": {"type": "boolean", "operation": "true", "singleValue": True}}],
            "combinator": "and"},
        "options": {}})


def code(name, position, js, **extra):
    return node(name, "n8n-nodes-base.code", 2, position, {"jsCode": js}, **extra)


def slack_post(name, position, text):
    return node(name, "n8n-nodes-base.slack", 2.7, position, {
        "select": "channel", "channelId": {"__rl": True, "value": CHANNEL, "mode": "name"},
        "text": text, "otherOptions": {},
    }, webhookId=node_id("webhook " + name), credentials=SLACK_CRED)


# ---------------------------------------------------------------------------
# Sheet setup: run once by hand. The tracker tab is Mario's import; these add the other two,
# and the first run proves the n8n credential can reach this Sheet.
# ---------------------------------------------------------------------------
def build_setup():
    """Each new tab gets its header row written here, before anything appends to it. On an empty
    tab, n8n 2.35.7's append switches to auto mapping and takes the header from whatever item
    arrives (append.operation.ts: `if (!sheetData?.length) dataMode = 'autoMapInputData'`), and
    Log Label's input is Write Corrected's output, so label_log would get the tracker's columns.
    Found 10/31 in the source, before the first deploy."""
    nodes = [node("Run Once", "n8n-nodes-base.manualTrigger", 1, [0, 0], {})]
    connections = {}
    prev = "Run Once"
    for i, (title, fields) in enumerate([("dead_letter", DEAD_LETTER_FIELDS), ("label_log", LABEL_LOG_FIELDS)]):
        name = f"Add {title} Tab"
        nodes.append(node(name, "n8n-nodes-base.googleSheets", 4.7, [440 * i + 220, 0], {
            "resource": "sheet", "operation": "create", "documentId": doc(), "title": title, "options": {},
        }, credentials=SHEETS_CRED))
        link(connections, prev, name)
        headers = f"Write {title} Headers"
        nodes.append(node(headers, "n8n-nodes-base.httpRequest", 4.2, [440 * i + 440, 0], {
            "method": "PUT",
            "url": f"https://sheets.googleapis.com/v4/spreadsheets/{SHEET_ID}/values/{title}!A1",
            "authentication": "predefinedCredentialType", "nodeCredentialType": "googleSheetsOAuth2Api",
            "sendQuery": True,
            "queryParameters": {"parameters": [{"name": "valueInputOption", "value": "RAW"}]},
            "sendBody": True, "specifyBody": "json", "jsonBody": json.dumps({"values": [fields]}),
            "options": {},
        }, credentials=SHEETS_CRED))
        link(connections, name, headers)
        prev = headers
    return {"name": "FTA - Sheet Setup", "nodes": nodes, "connections": connections,
            "settings": {"executionOrder": "v1"}}


# ---------------------------------------------------------------------------
# Review Row: the gate. Called once per row by Bucket Run, without waiting, so each row
# waits for its own Slack click.
# ---------------------------------------------------------------------------
ROW_BODY = ("={{ JSON.stringify({ row: { " + ", ".join(f"{f}: String($json.{f} ?? '')" for f in ROW_FIELDS)
            + " }, as_of: $json.as_of }) }}")

ASK = "$('Ask the Agent').item.json"
# Slack refuses a section over 3,000 characters, and a refused post would leave the row Pending
# review with nobody asked. The three free text parts are cut; notes and evidence are whole in the Sheet.
APPROVAL_MESSAGE = (
    "=*Fallback row {{ " + ASK + ".row_id }}*  " + "{{ $('Start').item.json.title.slice(0, 120) }}\n"
    "*Status code:* {{ $('Start').item.json.status_code }}    *Start date:* {{ $('Start').item.json.start_date }}"
    "    *Region:* {{ $('Start').item.json.region || 'blank' }}\n"
    "*Notes:* {{ ($('Start').item.json.notes || 'none').slice(0, 600) }}\n"
    "\n"
    "*The agent proposes:* {{ " + ASK + ".proposal ? " + ASK + ".proposal.verdict + ' (' + "
    + ASK + ".proposal.route + ', ' + " + ASK + ".proposal.status + '), confidence ' + "
    + ASK + ".proposal.confidence : 'nothing usable' }}\n"
    "*Evidence:*\n{{ (" + ASK + ".proposal ? " + ASK + ".proposal.evidence : []).map(e => '- ' + e).join('\\n').slice(0, 900) }}\n"
    "*Message it drafted:* {{ " + ASK + ".proposal ? " + ASK + ".proposal.message.slice(0, 700) : '' }}\n"
    "{{ " + ASK + ".corrections.length ? '*Corrected in code:* ' + " + ASK + ".corrections.join('; ') + '\\n' : '' }}"
    "{{ " + ASK + ".problems.length ? '*The checker flagged:* ' + " + ASK + ".problems.join('; ') + '\\n' : '' }}"
    "\n"
    "Approve writes this to the tracker under your name. Correct opens a form for the right verdict."
)

CORRECTION_MESSAGE = (
    "=*Correct row {{ " + ASK + ".row_id }}*  The agent said {{ " + ASK + ".proposal ? "
    + ASK + ".proposal.verdict : 'nothing usable' }}. Pick the verdict it should be; the route and "
    "status follow from it. Fixed is allowed only on an In-house verdict."
)

DESCRIBE_FAILURE_JS = r"""// The agent workflow gave no proposal after 3 tries: a 503 (a lookup did not answer),
// another error status, or no answer at all. Turn the error into one dead letter line.
const e = $json.error || {};
const message = typeof e === 'string' ? e : (e.message || JSON.stringify($json));
const status = (message.match(/\b([45]\d\d)\b/) || [])[1] || (e.httpCode ? String(e.httpCode) : 'none');
// The agent's 503 names what failed, but n8n hands its body back as a quoted JSON
// string inside the error text (503 - "{\"reason\": ...}"). Read the reason out of it, so the
// Sheet and the digest show one plain line (10/31, the first live dead letter, T01).
let reason = e.description ? `${message}: ${e.description}` : message;
const quoted = message.match(/^\d{3} - ("[\s\S]*")$/);
if (quoted) {
  try {
    const body = JSON.parse(JSON.parse(quoted[1]));
    if (body && typeof body.reason === 'string') reason = `${status}: ${body.reason}`;
    // A 400 from the agent's front door: the row itself is bad, and problems says how.
    else if (body && Array.isArray(body.problems)) reason = `${status}: ${body.error}: ${body.problems.join('; ')}`;
  } catch (_) { /* not the agent's JSON: keep the error text as it came */ }
}
return [{ json: {
  row_id: $('Start').item.json.row_id,
  at: new Date().toISOString(),
  http_status: status,
  reason: reason.split('\n')[0].slice(0, 500),  // n8n adds a troubleshooting link under some errors
} }];
"""

DECIDE_APPROVAL_JS = r"""// Approve means: write the agent's proposal as it stands. A proposal the checker could not
// build (proposal is null) has nothing to write, so it is refused and the row stays Pending review.
const ask = $('Ask the Agent').item.json;
const slack = $json.data || {};
const by = (slack.responder && slack.responder.name) || 'unknown';
if (!ask.proposal) {
  return [{ json: { ok: false, row_id: ask.row_id,
    problems: ['there is no usable proposal to approve; use Correct'] } }];
}
return [{ json: { ok: true, row_id: ask.row_id, triage_status: ask.proposal.status, route: ask.proposal.route,
  verdict: ask.proposal.verdict, decision: 'approved', decided_by: by,
  decided_at: slack.respondedAt || new Date().toISOString() } }];
"""

CHECK_CORRECTION_JS = r"""// The person's correction, checked against the rule table before anything is written.
// The verdict decides the route and the status; Fixed is allowed only on an In-house verdict.
// The person on record is whoever clicked Correct in Slack (a verified click); the form
// itself is a link, so its answers are validated here, never trusted.
const VERDICTS = __VERDICTS__;
const FIXED_ROUTE = 'in_house';
const ask = $('Ask the Agent').item.json;
const clicked = $('Ask a Person').item.json.data || {};
const form = $json.data || {};
const problems = [];

const verdict = String(form.verdict || '').split(' ')[0];
const v = VERDICTS[verdict];
if (!v) problems.push(`unknown verdict "${form.verdict || ''}"`);
const markFixed = String(form.mark_fixed || 'No') === 'Yes';
if (markFixed && v && v.route !== FIXED_ROUTE) problems.push(`Fixed is only allowed on an In-house verdict, not ${verdict}`);
const why = String(form.why || '').trim();
if (!why) problems.push('a correction needs a Why');

const by = (clicked.responder && clicked.responder.name) || 'unknown';
const at = form.respondedAt || new Date().toISOString();
return [{ json: {
  ok: problems.length === 0, problems, row_id: ask.row_id,
  agent_verdict: ask.proposal ? ask.proposal.verdict : '',
  person_verdict: verdict, route: v ? v.route : '', triage_status: v ? (markFixed ? 'Fixed' : v.status) : '',
  mark_fixed: markFixed ? 'Yes' : 'No', why, decision: 'corrected', decided_by: by, decided_at: at,
} }];
"""


def build_review(rules):
    verdicts = {v["verdict"]: {"route": v["route"], "status": v["status"]} for v in rules["verdicts"]}
    route_name = {r["id"]: r["name"] for r in rules["routes"]}
    options = [{"option": f"{v['verdict']} ({route_name[v['route']]})"} for v in rules["verdicts"]]
    now = "={{ $now.toISO() }}"
    row_id = "={{ $json.row_id }}"

    nodes = [
        node("Start", "n8n-nodes-base.executeWorkflowTrigger", 1.1, [0, 0], {"inputSource": "passthrough"}),
        # The whole dead letter rule: no proposal after 3 tries, 5 seconds apart, goes down the error output.
        node("Ask the Agent", "n8n-nodes-base.httpRequest", 4.2, [220, 0], {
            "method": "POST", "url": f"{BASE_URL}/webhook/{INTAKE_PATH}",
            "authentication": "genericCredentialType", "genericAuthType": "httpHeaderAuth",
            "sendBody": True, "specifyBody": "json", "jsonBody": ROW_BODY,
            # n8n 2.48.8 retries a model that is not answering up to 6 times by itself, 63 to 126 seconds in
            # all, with no setting for it. Waiting past that brings back the reason, not a bare timeout.
            "options": {"timeout": 240000},
        }, credentials={"httpHeaderAuth": INTAKE_CRED},
            retryOnFail=True, maxTries=3, waitBetweenTries=5000, onError="continueErrorOutput"),
        sheet_write("Mark Pending", [440, -100], "tracker", {
            "row_id": "={{ $json.row_id }}",
            "triage_status": "Pending review",
            "route": "={{ $json.proposal ? $json.proposal.route : '' }}",
            "verdict": "={{ $json.proposal ? $json.proposal.verdict : '' }}",
            "evidence": "={{ ($json.proposal ? $json.proposal.evidence : $json.problems).join('; ') }}",
            "confidence": "={{ $json.proposal ? $json.proposal.confidence : '' }}",
            "updated_at": now,
        }, "update", match="row_id"),
        # Limit Wait Time stays off, as in w7: a row nobody has looked at is still waiting. The digest is
        # the reminder. Capture Who Responded needs the w7 app's interactivity URL, already set (9/14).
        # Restrict Who Can Approve (Mario, 11/2): with no list, n8n 2.35.7 lets anyone in the channel
        # answer. With one, a click from anyone else is refused in the node's own code and the row
        # keeps waiting. It covers Correct too, since the correction form is reached only through it.
        node("Ask a Person", "n8n-nodes-base.slack", 2.7, [660, -100], {
            "operation": "sendAndWait", "select": "channel",
            "channelId": {"__rl": True, "value": CHANNEL, "mode": "name"},
            "message": APPROVAL_MESSAGE,
            "approvalOptions": {"values": {"approvalType": "double", "approveLabel": "Approve",
                                           "disapproveLabel": "Correct"}},
            "captureResponder": True, "approvers": [APPROVER_ID], "options": {},
        }, webhookId=node_id("webhook Ask a Person"), credentials=SLACK_CRED),
        is_true("Approved?", [880, -100], "={{ $json.data.approved }}"),
        code("Decide Approval", [1100, -200], DECIDE_APPROVAL_JS),
        is_true("Approval OK?", [1320, -200], "={{ $json.ok }}"),
        sheet_write("Write Approved", [1540, -280], "tracker", {
            "row_id": row_id, "triage_status": "={{ $json.triage_status }}", "decision": "approved",
            "decided_by": "={{ $json.decided_by }}", "decided_at": "={{ $json.decided_at }}", "updated_at": now,
        }, "update", match="row_id"),
        # The form is a plain link button in Slack; n8n 2.35.7 cannot capture who submits it
        # (verified 10/30 in the source). Answers come back keyed by fieldName.
        node("Ask for the Correction", "n8n-nodes-base.slack", 2.7, [1100, 0], {
            "operation": "sendAndWait", "select": "channel",
            "channelId": {"__rl": True, "value": CHANNEL, "mode": "name"},
            "message": CORRECTION_MESSAGE,
            "responseType": "customForm", "defineForm": "fields",
            "formFields": {"values": [
                {"fieldLabel": "Verdict", "fieldName": "verdict", "fieldType": "dropdown",
                 "fieldOptions": {"values": options}, "requiredField": True},
                {"fieldLabel": "Mark it Fixed (In-house verdicts only)", "fieldName": "mark_fixed",
                 "fieldType": "dropdown", "fieldOptions": {"values": [{"option": "No"}, {"option": "Yes"}]},
                 "requiredField": True},
                {"fieldLabel": "Why", "fieldName": "why", "fieldType": "textarea", "requiredField": True},
            ]},
            "options": {"messageButtonLabel": "Open the correction form",
                        "responseFormTitle": "={{ 'Correct row ' + $('Ask the Agent').item.json.row_id }}"},
        }, webhookId=node_id("webhook Ask for the Correction"), credentials=SLACK_CRED),
        code("Check Correction", [1320, 0],
             CHECK_CORRECTION_JS.replace("__VERDICTS__", json.dumps(verdicts, indent=2))),
        is_true("Correction OK?", [1540, 0], "={{ $json.ok }}"),
        sheet_write("Write Corrected", [1760, -80], "tracker", {
            "row_id": row_id, "triage_status": "={{ $json.triage_status }}", "route": "={{ $json.route }}",
            "verdict": "={{ $json.person_verdict }}", "decision": "corrected",
            "decided_by": "={{ $json.decided_by }}", "decided_at": "={{ $json.decided_at }}", "updated_at": now,
        }, "update", match="row_id"),
        sheet_write("Log Label", [1980, -80], "label_log", {
            "row_id": "={{ $('Check Correction').item.json.row_id }}",
            "agent_verdict": "={{ $('Check Correction').item.json.agent_verdict }}",
            "person_verdict": "={{ $('Check Correction').item.json.person_verdict }}",
            "mark_fixed": "={{ $('Check Correction').item.json.mark_fixed }}",
            "why": "={{ $('Check Correction').item.json.why }}",
            "by": "={{ $('Check Correction').item.json.decided_by }}",
            "at": "={{ $('Check Correction').item.json.decided_at }}",
        }, "append"),
        slack_post("Post Refusal", [1760, 120],
                   "=:warning: *Not written, row {{ $json.row_id }}.* {{ $json.problems.join('; ') }}. "
                   "The row stays Pending review."),
        code("Describe Failure", [440, 160], DESCRIBE_FAILURE_JS),
        sheet_write("Log Dead Letter", [660, 160], "dead_letter",
                    {f: "={{ $json." + f + " }}" for f in DEAD_LETTER_FIELDS}, "append"),
        sheet_write("Mark Dead Letter", [880, 160], "tracker", {
            "row_id": "={{ $('Describe Failure').item.json.row_id }}", "triage_status": "Dead letter",
            "updated_at": now,
        }, "update", match="row_id"),
    ]
    c = {}
    link(c, "Start", "Ask the Agent")
    link(c, "Ask the Agent", "Mark Pending", out_index=0)
    link(c, "Ask the Agent", "Describe Failure", out_index=1)
    link(c, "Mark Pending", "Ask a Person")
    link(c, "Ask a Person", "Approved?")
    link(c, "Approved?", "Decide Approval", out_index=0)
    link(c, "Approved?", "Ask for the Correction", out_index=1)
    link(c, "Decide Approval", "Approval OK?")
    link(c, "Approval OK?", "Write Approved", out_index=0)
    link(c, "Approval OK?", "Post Refusal", out_index=1)
    link(c, "Ask for the Correction", "Check Correction")
    link(c, "Check Correction", "Correction OK?")
    link(c, "Correction OK?", "Write Corrected", out_index=0)
    link(c, "Correction OK?", "Post Refusal", out_index=1)
    link(c, "Write Corrected", "Log Label")
    link(c, "Describe Failure", "Log Dead Letter")
    link(c, "Log Dead Letter", "Mark Dead Letter")
    return {"name": "FTA - Review Row", "nodes": nodes, "connections": c, "settings": {"executionOrder": "v1"}}


# ---------------------------------------------------------------------------
# Bucket Run: started by hand. Picks rows nobody has placed and hands each to Review Row.
# ---------------------------------------------------------------------------
PICK_ROWS_JS = r"""// Rows with no triage status are the fallback bucket; a Dead letter row gets another try.
// At most __ROWS_PER_RUN__ a run, so one run cannot flood the channel. The rows' as of time
// goes with each row, or Check Row would count days from today.
const AS_OF = '__AS_OF__';
const picked = $input.all()
  .map(i => i.json)
  .filter(r => r.row_id && ['', 'Dead letter'].includes(String(r.triage_status || '').trim()))
  .slice(0, __ROWS_PER_RUN__);
return picked.map(r => ({ json: { ...r, as_of: AS_OF } }));
"""

PICK_NAMED_JS = r"""// Test only: the rows named in the request ({"rows": ["R14"]}), under the same rule as a real run
// (no triage status yet, or Dead letter), so a test can never reopen a decided row.
const AS_OF = '__AS_OF__';
const body = $('Test Trigger').first().json.body || {};
const named = Array.isArray(body.rows) ? body.rows.map(String) : [];
const picked = $input.all()
  .map(i => i.json)
  .filter(r => r.row_id && named.includes(r.row_id))
  .filter(r => ['', 'Dead letter'].includes(String(r.triage_status || '').trim()))
  .slice(0, __ROWS_PER_RUN__);
return picked.map(r => ({ json: { ...r, as_of: AS_OF } }));
"""

HAND_OFF_JS = r"""// Mark Queued answers with what it wrote, not the whole row. Hand Review Row the rows as picked.
return $('Pick Rows').all();
"""

GATE_TEST_PATH = "fta-gate-test"


def build_bucket(as_of, test=False):
    """test=True is the Gate Test copy: a webhook behind the intake token in place of the
    Manual Trigger, and the rows named in the request in place of the first five."""
    if test:
        trigger = node("Test Trigger", "n8n-nodes-base.webhook", 2, [0, 0],
                       {"httpMethod": "POST", "path": GATE_TEST_PATH, "authentication": "headerAuth",
                        "options": {}},
                       ns="gate test ", webhookId=node_id("webhook " + GATE_TEST_PATH),
                       credentials={"httpHeaderAuth": INTAKE_CRED})
    else:
        trigger = node("Start Run", "n8n-nodes-base.manualTrigger", 1, [0, 0], {})
    nodes = [
        trigger,
        sheet_read("Read Bucket", [220, 0], "tracker"),
        code("Pick Rows", [440, 0], (PICK_NAMED_JS if test else PICK_ROWS_JS).replace("__AS_OF__", as_of)
             .replace("__ROWS_PER_RUN__", str(ROWS_PER_RUN))),
        sheet_write("Mark Queued", [660, 0], "tracker", {
            "row_id": "={{ $json.row_id }}", "triage_status": "Queued", "updated_at": "={{ $now.toISO() }}",
        }, "update", match="row_id"),
        code("Hand Off", [880, 0], HAND_OFF_JS, executeOnce=True),
        node("Review Each Row", "n8n-nodes-base.executeWorkflow", 1.2, [1100, 0], {
            "source": "database",
            "workflowId": {"__rl": True, "value": REVIEW_ROW_ID, "mode": "id"},
            "mode": "each",
            "options": {"waitForSubWorkflow": False},
        }),
    ]
    c = {}
    for a, b in [(trigger["name"], "Read Bucket"), ("Read Bucket", "Pick Rows"), ("Pick Rows", "Mark Queued"),
                 ("Mark Queued", "Hand Off"), ("Hand Off", "Review Each Row")]:
        link(c, a, b)
    name = "FTA - Gate Test (named rows)" if test else "FTA - Bucket Run"
    return {"name": name, "nodes": nodes, "connections": c, "settings": {"executionOrder": "v1"}}


# ---------------------------------------------------------------------------
# Bucket Intake (AWS, 11/2): the S3 Lambda posts a file's good rows here. It writes the
# tracker tab and nothing else, so a row from S3 still waits for Bucket Run and the gate.
# ---------------------------------------------------------------------------
BUCKET_INTAKE_PATH = "fta-bucket-intake"
BUCKET_HEADER = "X-Bucket-Token"
# Its own token, not the agent's intake token: whoever holds this one can add rows to the
# bucket and can never call the agent. The id is filled in once the credential exists.
BUCKET_CRED = {"id": "kXejdZYpjGq3p4ZH", "name": "FTA bucket intake token"}
MAX_INTAKE_ROWS = 500

CHECK_BODY_JS = r"""// The second line of defence. The Lambda already checked these rows, but this webhook does
// not trust its caller: only the row's own fields are kept, so a request can never set a
// triage status, a verdict, a decision or Fixed. One bad row refuses the whole request,
// because the Lambda never sends one; if one arrives, something is wrong upstream.
const FIELDS = __ROW_FIELDS__;
const REQUIRED = ['row_id', 'asset_id', 'status_code', 'start_date'];
const MAX_ROWS = __MAX_ROWS__;
const body = $json.body || {};
const problems = [];
const rows = [];
const seen = new Set();
let duplicates = 0;
if (!Array.isArray(body.rows)) problems.push('rows must be a list');
else if (body.rows.length > MAX_ROWS) problems.push(`at most ${MAX_ROWS} rows a request`);
else body.rows.forEach((r, i) => {
  const row = {};
  for (const f of FIELDS) row[f] = String((r && r[f]) ?? '').trim();
  const blank = REQUIRED.find(f => !row[f]);
  if (blank) return problems.push(`row ${i + 1}: ${blank} is blank`);
  if (!/^[A-Za-z0-9_-]{1,32}$/.test(row.row_id)) return problems.push(`row ${i + 1}: row_id ${row.row_id} is not allowed`);
  if (!/^\d{4}-\d{2}-\d{2}$/.test(row.start_date)) return problems.push(`row ${i + 1}: start_date is not YYYY-MM-DD`);
  const day = new Date(row.start_date + 'T00:00:00Z');  // 2026-02-30 would roll over to March 2
  if (isNaN(day.getTime()) || day.toISOString().slice(0, 10) !== row.start_date) return problems.push(`row ${i + 1}: start_date is not a real date`);
  const long = FIELDS.find(f => row[f].length > 2000);
  if (long) return problems.push(`row ${i + 1}: ${long} is longer than 2000 characters`);
  const formula = FIELDS.find(f => /^[=+@]/.test(row[f]));
  if (formula) return problems.push(`row ${i + 1}: ${formula} starts like a formula`);
  if (seen.has(row.row_id)) { duplicates++; return; }
  seen.add(row.row_id);
  rows.push(row);
});
return [{ json: { ok: problems.length === 0, problems, rows, duplicates } }];
"""

SORT_ROWS_JS = r"""// Each incoming row is new (appended), already in the tracker with no triage status (updated,
// only if a field changed), or already in someone's hands (left alone). So a decided row
// keeps its decision, and the same file posted twice writes nothing the second time.
const FIELDS = __ROW_FIELDS__;
const body = $('Check Body').first().json;
const tracker = {};
for (const item of $('Read Tracker').all()) {
  const r = item.json;
  if (r.row_id) tracker[String(r.row_id).trim()] = r;
}
const now = new Date().toISOString();
const writes = [];
const counts = { appended: 0, updated: 0, unchanged: 0, left_alone: [], duplicates: body.duplicates };
for (const row of body.rows) {
  const have = tracker[row.row_id];
  if (!have) { writes.push({ ...row, updated_at: now }); counts.appended++; continue; }
  const status = String(have.triage_status ?? '').trim();
  if (status) { counts.left_alone.push(`${row.row_id} (${status})`); continue; }
  const same = FIELDS.every(f => String(have[f] ?? '').trim() === row[f]);
  if (same) { counts.unchanged++; continue; }
  writes.push({ ...row, updated_at: now });
  counts.updated++;
}
return [{ json: { writes, counts } }];
"""


def build_intake():
    js = {k: v.replace("__ROW_FIELDS__", json.dumps(ROW_FIELDS)).replace("__MAX_ROWS__", str(MAX_INTAKE_ROWS))
          for k, v in (("check", CHECK_BODY_JS), ("sort", SORT_ROWS_JS))}
    nodes = [
        node("Bucket Webhook", "n8n-nodes-base.webhook", 2, [0, 0], {
            "httpMethod": "POST", "path": BUCKET_INTAKE_PATH, "authentication": "headerAuth",
            "responseMode": "responseNode", "options": {},
        }, webhookId=node_id("webhook " + BUCKET_INTAKE_PATH), credentials={"httpHeaderAuth": BUCKET_CRED}),
        code("Check Body", [220, 0], js["check"]),
        is_true("Body OK?", [440, 0], "={{ $json.ok }}"),
        node("Refuse", "n8n-nodes-base.respondToWebhook", 1.1, [660, 160], {
            "respondWith": "json", "responseBody": "={{ JSON.stringify({ ok: false, problems: $json.problems }) }}",
            "options": {"responseCode": 400},
        }),
        sheet_read("Read Tracker", [660, -80], "tracker", alwaysOutputData=True, executeOnce=True),
        code("Sort Rows", [880, -80], js["sort"], executeOnce=True),
        is_true("Anything to Write?", [1100, -80], "={{ $json.writes.length > 0 }}"),
        node("One Item per Row", "n8n-nodes-base.splitOut", 1, [1320, -160],
             {"fieldToSplitOut": "writes", "options": {}}),
        # Append if the row_id is new, update if not; Sort Rows has already removed every row
        # that must not change. RAW, because n8n's default (USER_ENTERED) would read "=..." as a
        # formula and turn 2026-11-02 into a date (commonDescription.ts, 2.35.7).
        sheet_write("Write Rows", [1540, -160], "tracker",
                    {**{f: "={{ $json." + f + " }}" for f in ROW_FIELDS}, "updated_at": "={{ $json.updated_at }}"},
                    "appendOrUpdate", match="row_id", options={"cellFormat": "RAW"}),
        node("Answer", "n8n-nodes-base.respondToWebhook", 1.1, [1760, -80], {
            "respondWith": "json",
            "responseBody": "={{ JSON.stringify({ ok: true, ...$('Sort Rows').first().json.counts }) }}",
            "options": {},
        }, executeOnce=True),
    ]
    c = {}
    link(c, "Bucket Webhook", "Check Body")
    link(c, "Check Body", "Body OK?")
    link(c, "Body OK?", "Read Tracker", out_index=0)
    link(c, "Body OK?", "Refuse", out_index=1)
    link(c, "Read Tracker", "Sort Rows")
    link(c, "Sort Rows", "Anything to Write?")
    link(c, "Anything to Write?", "One Item per Row", out_index=0)
    link(c, "Anything to Write?", "Answer", out_index=1)
    link(c, "One Item per Row", "Write Rows")
    link(c, "Write Rows", "Answer")
    return {"name": "FTA - Bucket Intake", "nodes": nodes, "connections": c, "settings": {"executionOrder": "v1"}}


# ---------------------------------------------------------------------------
# Daily Digest: the reminder w7 never had. No model: counting is a rule.
# ---------------------------------------------------------------------------
COUNT_JS = r"""// Each line answers one question: is something stuck? It posts even when every count is
// zero, because a silent digest looks exactly like a dead one.
const STALE_HOURS = __STALE_HOURS__;
const now = Date.now();
const rows = $('Read Tracker').all().map(i => i.json).filter(r => r.row_id);
const dead = $('Read Dead Letters').all().map(i => i.json).filter(r => r.row_id);
const hours = t => (now - Date.parse(t)) / 36e5;
const status = r => String(r.triage_status || '').trim() || 'Not yet run';

const byStatus = {};
for (const r of rows) byStatus[status(r)] = (byStatus[status(r)] || 0) + 1;

const pending = rows.filter(r => status(r) === 'Pending review' && r.updated_at)
  .sort((a, b) => Date.parse(a.updated_at) - Date.parse(b.updated_at));
const decided = rows.filter(r => r.decided_at && hours(r.decided_at) <= 24);
const corrected = decided.filter(r => r.decision === 'corrected').length;
const stuckQueued = rows.filter(r => status(r) === 'Queued' && r.updated_at && hours(r.updated_at) > STALE_HOURS);
const inDeadLetter = rows.filter(r => status(r) === 'Dead letter').map(r => {
  const last = dead.filter(d => d.row_id === r.row_id).sort((a, b) => Date.parse(b.at) - Date.parse(a.at))[0];
  return `${r.row_id}: ${last ? last.reason : 'no reason logged'}`;
});

const lines = [
  `*Fallback bucket, ${new Date().toISOString().slice(0, 10)}*`,
  // Semicolons, because one status ("Relayed, urgent") holds a comma (the first live digest, 10/31).
  `Rows by status: ${Object.entries(byStatus).map(([s, n]) => `${s} ${n}`).join('; ') || 'none'}`,
  pending.length
    ? `Waiting on a person: ${pending.length}, the oldest ${pending[0].row_id} for ${Math.round(hours(pending[0].updated_at))} hours`
    : 'Waiting on a person: 0',
  `Decided in the last 24 hours: ${decided.length} (${decided.length - corrected} approved, ${corrected} corrected)`,
  `In the dead letter path: ${inDeadLetter.length}${inDeadLetter.length ? '\n' + inDeadLetter.map(l => '- ' + l).join('\n') : ''}`,
  `Queued over ${STALE_HOURS} hour with no answer: ${stuckQueued.length ? stuckQueued.map(r => r.row_id).join(', ') : 0}`,
];
return [{ json: { text: lines.join('\n') } }];
"""


def build_digest():
    nodes = [
        node("Every Morning", "n8n-nodes-base.scheduleTrigger", 1.2, [0, 0], {
            "rule": {"interval": [{"field": "days", "daysInterval": 1, "triggerAtHour": DIGEST_HOUR}]}}),
        sheet_read("Read Tracker", [220, 0], "tracker", alwaysOutputData=True),
        sheet_read("Read Dead Letters", [440, 0], "dead_letter", alwaysOutputData=True, executeOnce=True),
        code("Count", [660, 0], COUNT_JS.replace("__STALE_HOURS__", str(QUEUED_STALE_HOURS)), executeOnce=True),
        slack_post("Post Digest", [880, 0], "={{ $json.text }}"),
    ]
    c = {}
    for a, b in [("Every Morning", "Read Tracker"), ("Read Tracker", "Read Dead Letters"),
                 ("Read Dead Letters", "Count"), ("Count", "Post Digest")]:
        link(c, a, b)
    # The schedule runs in the workflow's own timezone, so it is set here, not assumed.
    return {"name": "FTA - Daily Digest", "nodes": nodes, "connections": c,
            "settings": {"executionOrder": "v1", "timezone": TIMEZONE}}


def main():
    rules = load("rules/triage_rules.json")
    as_of = load("data/rows.json")["as_of"]
    workflows = {
        "sheet_setup.json": build_setup(),
        "review_row.json": build_review(rules),
        "bucket_run.json": build_bucket(as_of),
        "daily_digest.json": build_digest(),
        "gate_test.json": build_bucket(as_of, test=True),
        "bucket_intake.json": build_intake(),
    }
    failed = False
    for fname, wf in workflows.items():
        problems = check(wf)
        text = json.dumps(wf)
        # The Sheet ID stays a placeholder in the repo, as w7's does.
        sheet_id = os.environ.get("FTA_SHEET_ID", "")
        if sheet_id and sheet_id in text:
            problems.append("the real Sheet ID appears in a repo copy")
        approver = os.environ.get("FTA_APPROVER_ID", "")
        if approver and approver in text:
            problems.append("the real approver ID appears in a repo copy")
        if problems:
            failed = True
            print(f"{fname}: build FAILED")
            print("\n".join(f"  {p}" for p in problems))
    if failed:
        sys.exit(1)

    OUT.mkdir(exist_ok=True)
    for fname, wf in workflows.items():
        (OUT / fname).write_text(json.dumps(wf, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
        print(f"Wrote n8n/{fname}: {len(wf['nodes'])} nodes")

    sheet_id, review_id = os.environ.get("FTA_SHEET_ID", ""), os.environ.get("FTA_REVIEW_ROW_ID", "")
    approver_id = os.environ.get("FTA_APPROVER_ID", "")
    if sheet_id:
        if not approver_id.startswith("U"):
            sys.exit("FTA_APPROVER_ID must be a Slack user ID (U...): without it no deploy copy is written")
        deploy = TOOLS_DIR / "fta_deploy"
        deploy.mkdir(exist_ok=True)
        for fname, wf in workflows.items():
            text = json.dumps(wf, indent=2, ensure_ascii=False).replace(SHEET_ID, sheet_id)
            text = text.replace(APPROVER_ID, approver_id)
            if review_id:
                text = text.replace(REVIEW_ROW_ID, review_id)
            (deploy / fname).write_text(text + "\n", encoding="utf-8", newline="\n")
        print(f"  deploy copies with the real IDs written to {deploy} (outside the repo)")
    print(f"  all guards passed; agent {AGENT_VERSION}, {ROWS_PER_RUN} rows a run, digest {DIGEST_HOUR}:00 {TIMEZONE}")


if __name__ == "__main__":
    main()
