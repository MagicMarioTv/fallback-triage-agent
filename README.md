# Fallback triage agent

**Work in progress. Ships Sat 11/7/2026.** An agent that investigates the status rows a rule engine gives up on and proposes where each one should go, with its evidence. A person approves or corrects every proposal in Slack before anything is written back, and every correction becomes a new eval label.

## The problem

Media operations teams track deliveries in trackers where a rule engine routes each status row to the team that acts on it. That engine is the right tool wherever a rule exists: a lookup table is faster, cheaper and more reliable than a model asked to copy it. **This project does not replace it.** It works on the rows the engine cannot place, the fallback bucket, which today a person investigates one at a time by reading the notes, checking the catalog and the asset's history, and deciding.

Every row that lands there goes one of three ways, by the action it needs:

| Route | Action |
|---|---|
| **Relay** | Escalate by comment to the content team that owns the asset |
| **Desk ticket** | Escalate by ticket to the support desk |
| **In-house** | The ops team checks or fixes it first |

and the agent has a fourth answer, **Needs a human**, for rows it cannot place. Saying so is a correct answer, and the eval scores it as one.

## How it fits together

```mermaid
flowchart TD
  subgraph intake["Intake (S3 and Lambda are a stretch, cut if not working by 10/24)"]
    S3[("S3: a tracker export lands")] --> LAMBDA["Python Lambda: validate rows, drop duplicates by row hash"]
    MANUAL["Manual or scheduled run"]
  end
  LAMBDA -->|"POST rows"| HOOK["n8n webhook"]
  MANUAL --> HOOK
  HOOK --> AGENT["Triage agent, one row at a time"]
  AGENT <-->|"MCP, read only"| TOOLS["Tools: rule table, status code lookup, catalog, history, schedule tags, contacts"]
  AGENT --> PROPOSAL["Proposal: route, status, verdict, evidence, confidence"]
  AGENT -->|"a lookup still failing after retries"| DLQ["Dead letter"]
  PROPOSAL --> GATE{"Slack: a person approves, corrects or takes it. Only a person sets Fixed."}
  GATE -->|"approved or corrected"| WRITE["Write back to the tracker"]
  GATE -->|"every correction"| LABELS[("Label log: corrections become eval labels")]
  DLQ --> DIGEST["Daily digest of the bucket"]
```

## Data: invented, all of it

Every row, status code, verdict, team, partner, region and title in this repo is invented. The rule table is distilled from a brief written from memory of the work, at the level of patterns, with no system, team, partner or field names. Nothing is copied from a real tracker. A name guard that lives **outside** this repo runs before every commit and fails it if a blocked name appears; the list stays outside because a public list of names to keep out would publish them.

## What is here so far

| Path | What it is |
|---|---|
| `rules/triage_rules.json` | The rule table: routes, statuses, the 19 verdicts, thresholds, the eight kinds of fallback row, the agent's rules. The source of truth. Version 2, settled against the hand labels on 10/15. |
| `eval/labels.json` | The answer key: 30 hand labels, settled. Built from the labels as first given (`eval/labels_export_2026-10-15.json`) and the six later decisions with their reasons (`eval/label_decisions_2026-10-15.json`). |
| `rules/error_codes.json` | The SOP's list of status codes and what to do for each. Two status codes in the rows are deliberately missing from it. |
| `rules/RULES.md` | The rule table rendered for reading. Generated; edit the JSON instead. |
| `data/rows.json` | 30 invented fallback rows, unlabeled, as of Mon 10/19 14:00 UTC. |
| `data/catalog.json`, `data/contacts.json` | What the agent's lookups return for those rows. |
| `docs/TOOLS.md` | The agent's six read only tools, and what it never gets. |
| `eval/labeling_sheet.md` | Each row with its lookups, for labeling by hand before any prompt exists. |
| `scripts/render.py` | Checks every cross reference in the data, then renders `RULES.md` and the labeling sheet. |
| `scripts/read_labels.py` | Reads the hand labels out of the sheet, flags anything missing, unknown, unsure or inconsistent with the rule table, and writes `eval/labels.json`. |

```
python scripts/render.py
```

## Eval first

The 30 rows are labeled by hand on Wed 10/14, before any prompt is written, so the labels cannot drift toward what a prompt happens to produce. Headline metrics: route accuracy against the labels; how often the agent correctly says Needs a human instead of guessing; cost per row, measured. Two trivial baselines are computed from the labels and the agent has to beat both: always answering Needs a human, and always answering the most common route. The set is rerun after every change and compared row by row.

The full README (quick start, how it works, trade-offs, idempotency, what broke, limitations, next) is written as the build happens and finished on ship day.
