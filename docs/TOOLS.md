# The agent's tools

Written 10/13/2026, before any of them exists. Each tool mirrors one lookup a person on the ops team does by hand today. They are served over MCP since Wed 10/21, using the same endpoint pattern as Project 2: an n8n MCP Server Trigger behind a Bearer token. Since v1.3 the agent reaches them that way too (below).

**Every tool is read only.** The agent proposes; it never writes. The write back to the tracker happens in the n8n workflow, after a person approves the proposal in Slack. No tool can set a status, close a row, post a comment, open a ticket or send a message. That boundary is the main security decision in this project, and the security README maps it to NSA's MCP guidance and OWASP ASI04.

## The list

| # | Tool | Input | Returns | Backed by | The lookup it mirrors |
|---|---|---|---|---|---|
| 1 | `get_triage_rules` | none | Routes, statuses, verdicts, thresholds, the eight kinds, the agent's rules | `rules/triage_rules.json` | The rule table |
| 2 | `lookup_status_code` | `code` | `found`, and when found: meaning, whether it is a failure, what the SOP says to do | `rules/error_codes.json` | The SOP's list of codes |
| 3 | `get_asset` | `asset_id` | Workflow (`main`, `side`, `legacy`), region, whether a source is on record, expected and present tracks | `data/catalog.json` | The catalog |
| 4 | `get_asset_history` | `asset_id` | Every event with its time, step, event and detail, and whether it delivered (`true`, `false`, or unknown) | `data/catalog.json` | The asset's history |
| 5 | `get_schedule_tags` | `asset_id` | `pending` or `present` | `data/catalog.json` | The scheduling lookup |
| 6 | `get_region_contacts` | `region` | Content team, playlist owner, scheduling desk, each possibly unknown | `data/contacts.json` | The contacts list |

## As built on Day 1 (Sat 10/17)

- **The lookups are a mock API,** the n8n workflow in `n8n/lookups_api.json`: one webhook, `GET /webhook/fta-lookups?tool=<name>` plus the tool's argument, answering `200`, `400` for a malformed ID and `404` for an asset or region it does not know. It stands in for the systems a person checks by hand. The status goes in the body as well as the HTTP code, because the agent's tools read the body.
- **The agent's tools are five HTTP Request tools** in front of that API, tools 2 to 6 above. They are set to never treat a `400` or `404` as an error, so the agent reads `{"status": 404, "error": "no catalog record for AS-00001"}` instead of a stack trace.
- **Tool 1 is not one of the agent's tools.** The rule table goes into the agent's system prompt instead, rendered from `rules/triage_rules.json` by `scripts/build_workflows.py`. Every row needs all of it, so a tool call would cost a round trip per row and give the model a way to skip the rules; in the prompt it costs the same tokens and cannot be skipped. The API still serves `get_triage_rules`, for the MCP clients on Day 2.
- **Two numbers are worked out in code, not by the model:** intake computes the days until the start date, and the history tool gives each event's hours before the as of time. The rules hinge on both (24 hours, 3 days), and date arithmetic is deterministic, which is the whole argument of this project: code wherever a rule exists, the model only for judgment.
- **Not built yet:** the `503` that clears on a retry, and the dead letter path behind it (Mon 10/26 to Wed 10/28). Today a tool still failing after its 3 tries returns its error to the agent.

## As built for Day 2 (Wed 10/21)

- **The tools over MCP** are a third generated workflow, `n8n/mcp_tools.json`: the MCP Server Trigger at `/mcp/fta-tools`, behind a Bearer Auth credential, with all six tools as HTTP Request tools in front of the lookups API. They keep the Day 1 settings: a `400` or `404` comes back as data, and a call gets three tries.
- **The agent goes through MCP, since v1.3** (Mario, 10/21). Its five HTTP Request tools are gone; one MCP Client Tool node, `FTA`, connects to the endpoint with the same credential and hands the agent tools 2 to 6. So the agent takes the path any outside client takes, the score measures that path, and the security README covers a path in use. Tool 1 stays out of the agent's list, for the Day 1 reason above.
- **One history read skips MCP, since v1.4** (Mario, 10/22). Before the agent runs, the workflow itself calls `get_asset_history` on the lookups API to count the failures at the failing step, which Check Proposal enforces. It is the workflow's own check, not one of the agent's lookups, so it does not go through the endpoint, and an MCP execution count still matches the agent's tool calls.
- **n8n renames the tools it hands the agent.** In 2.35.7 the MCP Client Tool prefixes every tool with its node's name (`buildMcpToolName`), so the agent sees `FTA_lookup_status_code` and so on. The system prompt uses those names, and Check Proposal strips the prefix, so `tools_called` reads as it did in v1.2 and the runs compare row by row.
- **`get_triage_rules` takes no input.** An HTTP Request tool with no `$fromAI()` parameter is published with an empty input schema. (A Call n8n Workflow Tool with none is not: it gets a required `input` string, which the w11 study measured.)
- **Checked:** `scripts/probe_mcp.py`, 17 named checks, on a local n8n 2.35.7 twice and then through Caddy on the VPS, all identical (`eval/mcp/`).

**Considered and left out for now: `search_sops`,** Project 2's search over the SOP corpus. Tools 1 and 2 already carry everything the eight kinds need, as exact lookups. Decided on Mon 10/19 whether the agent gains anything from it; if the baseline misses rows because of missing context, it comes back.

## Why each choice

- **The code lookup is an exact match, not a search.** The Blank Shout needs a reliable answer to one question: is this status code in the SOP or not? A search cannot give that answer. Project 2 measured it on 10/3: a question with no matching SOP still returned four unrelated passages, and n8n discarded the score that would have shown they were weak. An unknown code has to come back as `found: false`, every time.
- **The catalog, the history and the schedule are separate tools,** because they are separate lookups in the real work and each kind needs only some of them. A Long Spin needs the history and nothing else; a Missing Voice needs the catalog and the contacts. Separate tools make the agent's choices visible in the trace: which lookups it ran for a row is part of the evidence.
- **The catalog behaves like a real API,** the pattern from the w8 build: `200` with the record, `404` for an asset it does not know (an answer, not a failure: the practice row in the eval depends on it), `400` for a malformed ID, and a `503` that clears on a retry.
- **A tool that is still failing after its retries sends the row to the dead letter path,** not to Needs a human. Needs a human is a judgment about the row. A lookup that never answered is a fault in the system, and the row should be retried, not judged.

## What the agent never gets

- A tool that writes to the tracker, or sets any status. Only the workflow writes, and only after the Slack approval.
- A way to propose `Fixed`. The rule table marks it as person only, and `scripts/render.py` fails the build if any verdict would let the agent propose it.
- A tool that contacts anyone: no comment, ticket, direct message or email. The proposal carries the text; a person decides whether it goes.
