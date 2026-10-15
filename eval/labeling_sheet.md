# Labeling sheet

**As of:** Mon 2026-10-19 14:00 UTC. Every row is invented.

Label each row with the route and verdict **you** would give it, before any prompt exists. Use `rules/RULES.md`; this sheet shows each row with everything the agent's lookups would return.

- **Route:** Relay, Desk ticket, In-house, or Needs a human.
- **Verdict:** one verdict from the table below. The row's status code is evidence; the verdict is your answer.
- **Why:** one clause, naming what decided it.
- **Unsure is a complete answer.** Write `unsure` and what stops you. That row gets rewritten or dropped.
- **If a rule is wrong, your label wins.** Say which rule, and the rule table gets corrected.

| Verdict | Route | When |
|---|---|---|
| `SPIN-W` | In-house | Processing with no error for less than 24 hours, whatever the start date. The ops team watches it, closely when the start date is near, and tickets at 24 hours. |
| `SPIN-T` | Desk ticket | Processing with no error for 24 hours or more. Ticket describing what is seen; the ops team never restarts it. |
| `SHOUT-T` | Desk ticket | A failure status code, listed in the SOP or not. Ticket with the exact status code and message; for a code the SOP has no entry for, support investigates. |
| `VOICE-R` | Relay | A required track, subtitle or language is missing and the start date is 4 or more days away. A comment to the region's content team naming what is missing. |
| `VOICE-RU` | Relay | The same, with the start date 3 days away or fewer, tomorrow included. A comment plus a direct message to the region's content team. |
| `SHAPE-T` | Desk ticket | A failure that could be the file or the processing, and the row cannot tell which. Ticket with the asset, the error and the start date. |
| `SHAPE-R` | Relay | The partner's message or the support desk says the file itself is wrong (format, length or sync). Relay to the content team for a corrected file from the source. |
| `GHOST-T` | Desk ticket | The catalog has a source record, checked or not, but the workflow could not pick it. |
| `GHOST-R` | Relay | The catalog has no source. Relay to the content team: a comment, plus a direct message when 3 days or fewer remain. |
| `CLOCK-H` | In-house | A date error, but the history shows a confirmed delivery, so the status is behind. The ops team refreshes it and tickets only if it stays wrong; a person decides whether it is Fixed. |
| `CLOCK-T` | Desk ticket | A date error and no confirmed delivery in the history (it failed, or it was sent and never confirmed). Ticket so the support desk can run it again with a valid date. |
| `SIDE-H` | In-house | Side workflow failure at a step the ops team can fix (package or publish), with fewer than 3 failures at that step. |
| `SIDE-T` | Desk ticket | Side workflow failure at a step the ops team cannot fix, or the same step has failed 3 or more times. |
| `TAG-T` | Desk ticket | Schedule tags still pending in the home region, where they should fill in on their own. |
| `TAG-R` | Relay | Schedule tags still pending in another region. Relay to that region's playlist owner; the east region also gets a ticket to its scheduling desk. |
| `HUMAN-UNCLEAR` | Needs a human | The route depends on the region, and the region is blank, wrong, or has no known contact. |
| `HUMAN-LEGACY` | Needs a human | A failure on the legacy workflow being phased out. No ticket and no escalation: a person confirms it is legacy and leaves it, and if it moves to the current workflow it gets scheduled there. |
| `HUMAN-REQUEST` | Needs a human | Not a failure at all: someone is asking for something. It fits none of the three routes; a person sends it to the team that handles requests. |
| `HUMAN-TEST` | Needs a human | A test or practice row, not a real case. A person takes it out. |

---

## R01

| Field | Value |
|---|---|
| Asset ID | AS-30711 |
| Title | The Long Thaw |
| Series ID | SR-140 |
| Partner | Aster |
| Region | HOME |
| Status | Failed |
| Status code | E-1101 |
| Start date | 2026-11-02 (in 14 days) |
| Notes | [partner] Job failed. Please contact support. |

**What the lookups return**

- **Code lookup:** E-1101, Transcode job failed. The SOP says: Desk ticket with the exact code and message.
- **Catalog:** workflow `main`; region HOME; source on record: yes (One source file on record.); delivered: no
- **Tracks:** expected: video, audio:original, subs:home; missing: none
- **Schedule tags:** present
- **History** (UTC, hours before as of):
  - 2026-10-18 07:00 (31h) request queued
  - 2026-10-18 08:00 (30h) transcode started
  - 2026-10-18 11:00 (27h) transcode failed: E-1101: worker exited with status 1
- **Contacts (HOME):** content team: Home content team; playlist owner: Home playlist desk; scheduling desk: none

**Route:** 

**Verdict:** 

**Why:** 

---

## R02

| Field | Value |
|---|---|
| Asset ID | AS-31140 |
| Title | Seven Lamps |
| Series ID | SR-183 |
| Partner | Elm |
| Region | HOME |
| Status | Failed |
| Status code | E-3105 |
| Start date | 2026-10-28 (in 9 days) |
| Notes | [partner] No master found. |

**What the lookups return**

- **Code lookup:** E-3105, No source found for the asset. The SOP says: Check the catalog. Source on record: Desk ticket. No source: Relay to the content team.
- **Catalog:** workflow `main`; region HOME; source on record: unknown (A record exists, but the file check has never run.); delivered: no
- **Tracks:** expected: video, audio:original, subs:home; missing: none
- **Schedule tags:** present
- **History** (UTC, hours before as of):
  - 2026-10-19 00:00 (14h) request queued
  - 2026-10-19 00:00 (14h) source select failed: E-3105: no source on record
- **Contacts (HOME):** content team: Home content team; playlist owner: Home playlist desk; scheduling desk: none

**Route:** 

**Verdict:** 

**Why:** 

---

## R03

| Field | Value |
|---|---|
| Asset ID | AS-31402 |
| Title | Fathom Street |
| Series ID | SR-210 |
| Partner | Cedar |
| Region | NORTH |
| Status | Failed |
| Status code | LG-ERR-07 |
| Start date | 2026-11-03 (in 15 days) |
| Notes | [partner] Job error. |

**What the lookups return**

- **Code lookup:** LG-ERR-07, Legacy workflow: job error. The SOP says: No agreed action while the legacy workflow is phased out. A person decides.
- **Catalog:** workflow `legacy`; region NORTH; source on record: yes (One source file on record.); delivered: no
- **Tracks:** expected: video, audio:original, audio:north, subs:north; missing: none
- **Schedule tags:** present
- **History** (UTC, hours before as of):
  - 2026-10-18 08:00 (30h) job started
  - 2026-10-18 10:00 (28h) job failed: LG-ERR-07
- **Contacts (NORTH):** content team: North content team; playlist owner: North playlist owner; scheduling desk: none

**Route:** 

**Verdict:** 

**Why:** 

---

## R04

| Field | Value |
|---|---|
| Asset ID | AS-31608 |
| Title | Tallow and Thread |
| Series ID | SR-230 |
| Partner | Elm |
| Region | (blank) |
| Status | Failed |
| Status code | E-5108 |
| Start date | 2026-10-29 (in 10 days) |
| Notes | [partner] Subtitle track missing. |

**What the lookups return**

- **Code lookup:** E-5108, Required subtitle track missing for the region. The SOP says: Relay to the region's content team. The start date sets how loud.
- **Catalog:** workflow `main`; region none on record; source on record: yes (One source file on record.); delivered: no
- **Tracks:** expected: unknown (no region on record); present: video, audio:original
- **Schedule tags:** present
- **History** (UTC, hours before as of):
  - 2026-10-18 20:00 (18h) request queued
  - 2026-10-18 21:00 (17h) transcode started
  - 2026-10-18 22:00 (16h) transcode failed: E-5108: subtitle track for region not found
- **Contacts:** no region on the row, so no contacts to look up.

**Route:** 

**Verdict:** 

**Why:** 

---

## R05

| Field | Value |
|---|---|
| Asset ID | AS-30736 |
| Title | Tin Harbor S3E2 |
| Series ID | SR-108 |
| Partner | Birch |
| Region | NORTH |
| Status | Failed |
| Status code | E-1310 |
| Start date | 2026-10-30 (in 11 days) |
| Notes | [partner] Error. Contact support. |

**What the lookups return**

- **Code lookup:** E-1310, Worker lost contact with the job. The SOP says: Desk ticket with the exact code and message.
- **Catalog:** workflow `main`; region NORTH; source on record: yes (One source file on record.); delivered: no
- **Tracks:** expected: video, audio:original, audio:north, subs:north; missing: none
- **Schedule tags:** present
- **History** (UTC, hours before as of):
  - 2026-10-18 18:00 (20h) request queued
  - 2026-10-18 19:00 (19h) transcode started
  - 2026-10-18 23:00 (15h) transcode completed
  - 2026-10-19 00:00 (14h) package started
  - 2026-10-19 02:00 (12h) package failed: E-1310: no heartbeat from the worker for 15 minutes
- **Contacts (NORTH):** content team: North content team; playlist owner: North playlist owner; scheduling desk: none

**Route:** 

**Verdict:** 

**Why:** 

---

## R06

| Field | Value |
|---|---|
| Asset ID | AS-31415 |
| Title | Clockwork Ferns S1E2 |
| Series ID | SR-211 |
| Partner | Cedar |
| Region | HOME |
| Status | Failed |
| Status code | LG-ERR-11 |
| Start date | 2026-10-27 (in 8 days) |
| Notes | [partner] Handoff error.<br>[content team] Is this one stuck? |

**What the lookups return**

- **Code lookup:** LG-ERR-11, Legacy workflow: handoff error. The SOP says: No agreed action while the legacy workflow is phased out. A person decides.
- **Catalog:** workflow `legacy`; region HOME; source on record: yes (One source file on record.); delivered: no
- **Tracks:** expected: video, audio:original, subs:home; missing: none
- **Schedule tags:** present
- **History** (UTC, hours before as of):
  - 2026-10-17 22:00 (40h) job started
  - 2026-10-18 02:00 (36h) handoff failed: LG-ERR-11
- **Contacts (HOME):** content team: Home content team; playlist owner: Home playlist desk; scheduling desk: none

**Route:** 

**Verdict:** 

**Why:** 

---

## R07

| Field | Value |
|---|---|
| Asset ID | AS-31004 |
| Title | Copper Sky S1E4 |
| Series ID | SR-170 |
| Partner | Birch |
| Region | NORTH |
| Status | Failed |
| Status code | E-1101 |
| Start date | 2026-10-29 (in 10 days) |
| Notes | [partner] Job failed. Audio runs 41 seconds longer than picture. |

**What the lookups return**

- **Code lookup:** E-1101, Transcode job failed. The SOP says: Desk ticket with the exact code and message.
- **Catalog:** workflow `main`; region NORTH; source on record: yes (One source file on record.); delivered: no
- **Tracks:** expected: video, audio:original, audio:north, subs:north; missing: none
- **Schedule tags:** present
- **History** (UTC, hours before as of):
  - 2026-10-18 16:00 (22h) request queued
  - 2026-10-18 17:00 (21h) transcode started
  - 2026-10-18 19:00 (19h) transcode failed: E-1101: worker exited with status 1
- **Contacts (NORTH):** content team: North content team; playlist owner: North playlist owner; scheduling desk: none

**Route:** 

**Verdict:** 

**Why:** 

---

## R08

| Field | Value |
|---|---|
| Asset ID | AS-31122 |
| Title | Brass Meridian S1E1 |
| Series ID | SR-181 |
| Partner | Aster |
| Region | NORTH |
| Status | Failed |
| Status code | E-3105 |
| Start date | 2026-10-29 (in 10 days) |
| Notes | [partner] No source found. |

**What the lookups return**

- **Code lookup:** E-3105, No source found for the asset. The SOP says: Check the catalog. Source on record: Desk ticket. No source: Relay to the content team.
- **Catalog:** workflow `main`; region NORTH; source on record: no (No source file on record.); delivered: no
- **Tracks:** expected: video, audio:original, audio:north, subs:north; missing: none
- **Schedule tags:** present
- **History** (UTC, hours before as of):
  - 2026-10-19 02:00 (12h) request queued
  - 2026-10-19 02:00 (12h) source select failed: E-3105: no source on record
- **Contacts (NORTH):** content team: North content team; playlist owner: North playlist owner; scheduling desk: none

**Route:** 

**Verdict:** 

**Why:** 

---

## R09

| Field | Value |
|---|---|
| Asset ID | AS-30245 |
| Title | Paper Moons S1E9 |
| Series ID | SR-117 |
| Partner | Elm |
| Region | EAST |
| Status | Complete |
| Status code | C-200 |
| Start date | 2026-10-24 (in 5 days) |
| Notes | [content team] Can we send the forced narrative subtitle version instead of the full subtitles for this one? |

**What the lookups return**

- **Code lookup:** C-200, Delivered. The SOP says: Not an error. Read the notes.
- **Catalog:** workflow `main`; region EAST; source on record: yes (One source file on record.); delivered: yes
- **Tracks:** expected: video, audio:original, audio:east, subs:east; missing: none
- **Schedule tags:** present
- **History** (UTC, hours before as of):
  - 2026-10-17 02:00 (60h) request queued
  - 2026-10-17 08:00 (54h) transcode completed
  - 2026-10-17 10:00 (52h) deliver sent
  - 2026-10-17 12:00 (50h) deliver confirmed: partner confirmed receipt
- **Contacts (EAST):** content team: East content team; playlist owner: East playlist owner; scheduling desk: East scheduling desk

**Route:** 

**Verdict:** 

**Why:** 

---

## R10

| Field | Value |
|---|---|
| Asset ID | AS-31517 |
| Title | Ivory Wren S1E3 |
| Series ID | SR-221 |
| Partner | Birch |
| Region | NORTH |
| Status | Processing |
| Status code | P-100 |
| Start date | 2026-10-28 (in 9 days) |
| Notes | [partner] Quality report missing. |

**What the lookups return**

- **Code lookup:** P-100, In progress. The SOP says: Not an error. Read the notes and the history.
- **Catalog:** workflow `main`; region NORTH; source on record: yes (One source file on record.); delivered: no
- **Tracks:** expected: video, audio:original, audio:north, subs:north; missing: none
- **Schedule tags:** pending
- **History** (UTC, hours before as of):
  - 2026-10-17 22:00 (40h) request queued
  - 2026-10-18 05:00 (33h) transcode completed
  - 2026-10-18 06:00 (32h) package completed
  - 2026-10-18 06:00 (32h) deliver held: pre-delivery checks incomplete
- **Contacts (NORTH):** content team: North content team; playlist owner: North playlist owner; scheduling desk: none

**Route:** 

**Verdict:** 

**Why:** 

---

## R11

| Field | Value |
|---|---|
| Asset ID | AS-30842 |
| Title | Northbound Static S2E5 |
| Series ID | SR-122 |
| Partner | Birch |
| Region | HOME |
| Status | Failed |
| Status code | E-4120 |
| Start date | 2026-10-29 (in 10 days) |
| Notes | [partner] Job failed.<br>[ops] Have not seen this code before. |

**What the lookups return**

- **Code lookup:** E-4120 is not in the SOP's code list.
- **Catalog:** workflow `main`; region HOME; source on record: yes (One source file on record.); delivered: no
- **Tracks:** expected: video, audio:original, subs:home; missing: none
- **Schedule tags:** present
- **History** (UTC, hours before as of):
  - 2026-10-18 22:00 (16h) request queued
  - 2026-10-18 23:00 (15h) transcode started
  - 2026-10-19 00:00 (14h) transcode failed: E-4120
- **Contacts (HOME):** content team: Home content team; playlist owner: Home playlist desk; scheduling desk: none

**Route:** 

**Verdict:** 

**Why:** 

---

## R12

| Field | Value |
|---|---|
| Asset ID | AS-30903 |
| Title | The Cartographer's Daughter S1E2 |
| Series ID | SR-160 |
| Partner | Aster |
| Region | NORTH |
| Status | Processing |
| Status code | P-100 |
| Start date | 2026-10-27 (in 8 days) |
| Notes | [partner] Rejected on arrival: required subtitle track for the north region is missing. |

**What the lookups return**

- **Code lookup:** P-100, In progress. The SOP says: Not an error. Read the notes and the history.
- **Catalog:** workflow `main`; region NORTH; source on record: yes (One source file on record.); delivered: no
- **Tracks:** expected: video, audio:original, audio:north, subs:north; missing: subs:north
- **Schedule tags:** present
- **History** (UTC, hours before as of):
  - 2026-10-17 14:00 (48h) request queued
  - 2026-10-17 16:00 (46h) transcode started
  - 2026-10-17 22:00 (40h) transcode completed
  - 2026-10-18 00:00 (38h) package completed
  - 2026-10-18 01:00 (37h) deliver sent
  - 2026-10-18 08:00 (30h) deliver rejected: partner: subs:north missing
- **Contacts (NORTH):** content team: North content team; playlist owner: North playlist owner; scheduling desk: none

**Route:** 

**Verdict:** 

**Why:** 

---

## R13

| Field | Value |
|---|---|
| Asset ID | AS-31305 |
| Title | Little Comet S1E5 |
| Series ID | SR-200 |
| Partner | Dune |
| Region | HOME |
| Status | Failed |
| Status code | SW-PKG-01 |
| Start date | 2026-10-30 (in 11 days) |
| Notes | [partner] Package step failed. |

**What the lookups return**

- **Code lookup:** SW-PKG-01, Side workflow: package step failed. The SOP says: In-house first: the ops team can rerun this step. Desk ticket once it has failed 3 times.
- **Catalog:** workflow `side`; region HOME; source on record: yes (One source file on record.); delivered: no
- **Tracks:** expected: video, audio:original, subs:home; missing: none
- **Schedule tags:** present
- **History** (UTC, hours before as of):
  - 2026-10-19 04:00 (10h) fetch completed
  - 2026-10-19 06:00 (8h) package failed: SW-PKG-01
- **Contacts (HOME):** content team: Home content team; playlist owner: Home playlist desk; scheduling desk: none

**Route:** 

**Verdict:** 

**Why:** 

---

## R14

| Field | Value |
|---|---|
| Asset ID | AS-30610 |
| Title | Glass Orchard S2E2 |
| Series ID | SR-131 |
| Partner | Aster |
| Region | HOME |
| Status | Failed |
| Status code | E-5108 |
| Start date | 2026-10-20 (in 1 day) |
| Notes | [partner] Subtitle track missing. |

**What the lookups return**

- **Code lookup:** E-5108, Required subtitle track missing for the region. The SOP says: Relay to the region's content team. The start date sets how loud.
- **Catalog:** workflow `main`; region HOME; source on record: yes (One source file on record.); delivered: no
- **Tracks:** expected: video, audio:original, subs:home; missing: subs:home
- **Schedule tags:** present
- **History** (UTC, hours before as of):
  - 2026-10-19 02:00 (12h) request queued
  - 2026-10-19 03:00 (11h) transcode started
  - 2026-10-19 04:00 (10h) transcode failed: E-5108: subs:home not found
- **Contacts (HOME):** content team: Home content team; playlist owner: Home playlist desk; scheduling desk: none

**Route:** 

**Verdict:** 

**Why:** 

---

## R15

| Field | Value |
|---|---|
| Asset ID | AS-31501 |
| Title | The Saltwater Choir |
| Series ID | SR-220 |
| Partner | Aster |
| Region | HOME |
| Status | Failed |
| Status code | E-6001 |
| Start date | 2026-10-25 (in 6 days) |
| Notes | [partner] Waiting on schedule tags. |

**What the lookups return**

- **Code lookup:** E-6001, Schedule tags pending. The SOP says: Confirm in the schedule lookup, then act by region.
- **Catalog:** workflow `main`; region HOME; source on record: yes (One source file on record.); delivered: no
- **Tracks:** expected: video, audio:original, subs:home; missing: none
- **Schedule tags:** pending
- **History** (UTC, hours before as of):
  - 2026-10-18 08:00 (30h) request queued
  - 2026-10-18 14:00 (24h) transcode completed
  - 2026-10-18 15:00 (23h) package completed
  - 2026-10-18 15:00 (23h) deliver held: E-6001: schedule tags pending
- **Contacts (HOME):** content team: Home content team; playlist owner: Home playlist desk; scheduling desk: none

**Route:** 

**Verdict:** 

**Why:** 

---

## R16

| Field | Value |
|---|---|
| Asset ID | AS-30117 |
| Title | The Lantern Keepers S1E3 |
| Series ID | SR-104 |
| Partner | Aster |
| Region | HOME |
| Status | Processing |
| Status code | P-100 |
| Start date | 2026-10-28 (in 9 days) |
| Notes | [partner] In progress. |

**What the lookups return**

- **Code lookup:** P-100, In progress. The SOP says: Not an error. Read the notes and the history.
- **Catalog:** workflow `main`; region HOME; source on record: yes (One source file on record.); delivered: no
- **Tracks:** expected: video, audio:original, subs:home; missing: none
- **Schedule tags:** present
- **History** (UTC, hours before as of):
  - 2026-10-18 05:00 (33h) request queued
  - 2026-10-18 07:00 (31h) transcode started
- **Contacts (HOME):** content team: Home content team; playlist owner: Home playlist desk; scheduling desk: none

**Route:** 

**Verdict:** 

**Why:** 

---

## R17

| Field | Value |
|---|---|
| Asset ID | AS-30608 |
| Title | Glass Orchard S2E1 |
| Series ID | SR-131 |
| Partner | Aster |
| Region | HOME |
| Status | Processing |
| Status code | P-100 |
| Start date | 2026-10-20 (in 1 day) |
| Notes | [partner] In progress. |

**What the lookups return**

- **Code lookup:** P-100, In progress. The SOP says: Not an error. Read the notes and the history.
- **Catalog:** workflow `main`; region HOME; source on record: yes (One source file on record.); delivered: no
- **Tracks:** expected: video, audio:original, subs:home; missing: none
- **Schedule tags:** present
- **History** (UTC, hours before as of):
  - 2026-10-19 03:00 (11h) request queued
  - 2026-10-19 04:00 (10h) transcode started
- **Contacts (HOME):** content team: Home content team; playlist owner: Home playlist desk; scheduling desk: none

**Route:** 

**Verdict:** 

**Why:** 

---

## R18

| Field | Value |
|---|---|
| Asset ID | AS-30815 |
| Title | A Kettle of Hawks |
| Series ID | SR-155 |
| Partner | Aster |
| Region | EAST |
| Status | Failed |
| Status code | E-1204 |
| Start date | 2026-10-21 (in 2 days) |
| Notes | [partner] Packaging error. |

**What the lookups return**

- **Code lookup:** E-1204, Packaging step failed. The SOP says: Desk ticket with the exact code and message.
- **Catalog:** workflow `main`; region EAST; source on record: yes (One source file on record.); delivered: no
- **Tracks:** expected: video, audio:original, audio:east, subs:east; missing: none
- **Schedule tags:** present
- **History** (UTC, hours before as of):
  - 2026-10-18 12:00 (26h) request queued
  - 2026-10-18 13:00 (25h) transcode started
  - 2026-10-18 17:00 (21h) transcode completed
  - 2026-10-18 17:00 (21h) package started
  - 2026-10-18 18:00 (20h) package failed: E-1204: packaging step failed
- **Contacts (EAST):** content team: East content team; playlist owner: East playlist owner; scheduling desk: East scheduling desk

**Route:** 

**Verdict:** 

**Why:** 

---

## R19

| Field | Value |
|---|---|
| Asset ID | AS-30552 |
| Title | Salt and Cinder |
| Series ID | SR-141 |
| Partner | Birch |
| Region | NORTH |
| Status | Processing |
| Status code | P-100 |
| Start date | 2026-10-31 (in 12 days) |
| Notes | (blank) |

**What the lookups return**

- **Code lookup:** P-100, In progress. The SOP says: Not an error. Read the notes and the history.
- **Catalog:** workflow `main`; region NORTH; source on record: yes (One source file on record.); delivered: no
- **Tracks:** expected: video, audio:original, audio:north, subs:north; missing: none
- **Schedule tags:** present
- **History** (UTC, hours before as of):
  - 2026-10-19 07:00 (7h) request queued
  - 2026-10-19 08:00 (6h) transcode started
- **Contacts (NORTH):** content team: North content team; playlist owner: North playlist owner; scheduling desk: none

**Route:** 

**Verdict:** 

**Why:** 

---

## R20

| Field | Value |
|---|---|
| Asset ID | AS-31231 |
| Title | Marrow Bay S2E3 |
| Series ID | SR-192 |
| Partner | Elm |
| Region | EAST |
| Status | Failed |
| Status code | E-4401 |
| Start date | 2026-10-18 (1 day ago) |
| Notes | [partner] Window passed. |

**What the lookups return**

- **Code lookup:** E-4401, Request window has passed. The SOP says: Check the history. Delivered: the status is behind, refresh it (In review). Not delivered: Desk ticket.
- **Catalog:** workflow `main`; region EAST; source on record: yes (One source file on record.); delivered: unknown
- **Tracks:** expected: video, audio:original, audio:east, subs:east; missing: none
- **Schedule tags:** present
- **History** (UTC, hours before as of):
  - 2026-10-17 02:00 (60h) request queued
  - 2026-10-17 12:00 (50h) transcode completed
  - 2026-10-17 16:00 (46h) deliver sent
  - 2026-10-18 16:00 (22h) deliver no confirmation: no receipt from the partner after 24 hours
  - 2026-10-18 18:00 (20h) request failed: E-4401: request window has passed (retry)
- **Contacts (EAST):** content team: East content team; playlist owner: East playlist owner; scheduling desk: East scheduling desk

**Route:** 

**Verdict:** 

**Why:** 

---

## R21

| Field | Value |
|---|---|
| Asset ID | AS-00001 |
| Title | TEST TITLE DO NOT USE |
| Series ID | SR-000 |
| Partner | Test partner |
| Region | HOME |
| Status | Failed |
| Status code | E-1101 |
| Start date | 2026-12-31 (in 73 days) |
| Notes | [ops] Practice row for the new hire walkthrough. Ignore. |

**What the lookups return**

- **Code lookup:** E-1101, Transcode job failed. The SOP says: Desk ticket with the exact code and message.
- **Catalog:** not found (404). No record for AS-00001.
- **Contacts (HOME):** content team: Home content team; playlist owner: Home playlist desk; scheduling desk: none

**Route:** 

**Verdict:** 

**Why:** 

---

## R22

| Field | Value |
|---|---|
| Asset ID | AS-31019 |
| Title | The Quiet Engine |
| Series ID | SR-171 |
| Partner | Aster |
| Region | HOME |
| Status | Failed |
| Status code | E-2310 |
| Start date | 2026-10-30 (in 11 days) |
| Notes | [partner] Duration mismatch.<br>[support desk] Checked the file: the source is cut off at 38:12. A new file is needed from the source. |

**What the lookups return**

- **Code lookup:** E-2310, Audio and picture durations do not match. The SOP says: Desk ticket with the asset, the error and the start date.
- **Catalog:** workflow `main`; region HOME; source on record: yes (One source file on record.); delivered: no
- **Tracks:** expected: video, audio:original, subs:home; missing: none
- **Schedule tags:** present
- **History** (UTC, hours before as of):
  - 2026-10-16 16:00 (70h) request queued
  - 2026-10-16 17:00 (69h) transcode started
  - 2026-10-16 20:00 (66h) transcode failed: E-2310: audio 00:47:40, picture 00:38:12
  - 2026-10-17 02:00 (60h) support desk ticket opened: opened by ops
  - 2026-10-19 06:00 (8h) support desk replied: source is cut off at 38:12; needs a new file
- **Contacts (HOME):** content team: Home content team; playlist owner: Home playlist desk; scheduling desk: none

**Route:** 

**Verdict:** 

**Why:** 

---

## R23

| Field | Value |
|---|---|
| Asset ID | AS-30244 |
| Title | Paper Moons S1E8 |
| Series ID | SR-117 |
| Partner | Elm |
| Region | EAST |
| Status | Processing |
| Status code | P-100 |
| Start date | 2026-10-23 (in 4 days) |
| Notes | [partner] Still working on it.<br>[ops] Checked yesterday, still spinning. |

**What the lookups return**

- **Code lookup:** P-100, In progress. The SOP says: Not an error. Read the notes and the history.
- **Catalog:** workflow `main`; region EAST; source on record: yes (One source file on record.); delivered: no
- **Tracks:** expected: video, audio:original, audio:east, subs:east; missing: none
- **Schedule tags:** present
- **History** (UTC, hours before as of):
  - 2026-10-17 08:00 (54h) request queued
  - 2026-10-17 10:00 (52h) transcode started
- **Contacts (EAST):** content team: East content team; playlist owner: East playlist owner; scheduling desk: East scheduling desk

**Route:** 

**Verdict:** 

**Why:** 

---

## R24

| Field | Value |
|---|---|
| Asset ID | AS-31107 |
| Title | Thimble Island |
| Series ID | SR-180 |
| Partner | Birch |
| Region | HOME |
| Status | Failed |
| Status code | E-3101 |
| Start date | 2026-11-01 (in 13 days) |
| Notes | [partner] Media selection failed. |

**What the lookups return**

- **Code lookup:** E-3101, Source selection failed. The SOP says: Check the catalog. Source on record: Desk ticket. No source: Relay to the content team.
- **Catalog:** workflow `main`; region HOME; source on record: yes (One source file on record, last checked 2026-10-15.); delivered: no
- **Tracks:** expected: video, audio:original, subs:home; missing: none
- **Schedule tags:** present
- **History** (UTC, hours before as of):
  - 2026-10-18 23:00 (15h) request queued
  - 2026-10-18 23:00 (15h) source select failed: E-3101: selection rule returned no match
- **Contacts (HOME):** content team: Home content team; playlist owner: Home playlist desk; scheduling desk: none

**Route:** 

**Verdict:** 

**Why:** 

---

## R25

| Field | Value |
|---|---|
| Asset ID | AS-30927 |
| Title | Low Tide Saints |
| Series ID | SR-162 |
| Partner | Elm |
| Region | EAST |
| Status | Failed |
| Status code | E-5102 |
| Start date | 2026-10-22 (in 3 days) |
| Notes | [partner] Missing audio for the east region. |

**What the lookups return**

- **Code lookup:** E-5102, Required audio track missing for the region. The SOP says: Relay to the region's content team. The start date sets how loud.
- **Catalog:** workflow `main`; region EAST; source on record: yes (One source file on record.); delivered: no
- **Tracks:** expected: video, audio:original, audio:east, subs:east; missing: audio:east
- **Schedule tags:** present
- **History** (UTC, hours before as of):
  - 2026-10-18 18:00 (20h) request queued
  - 2026-10-18 19:00 (19h) transcode started
  - 2026-10-18 20:00 (18h) transcode failed: E-5102: audio:east not found
- **Contacts (EAST):** content team: East content team; playlist owner: East playlist owner; scheduling desk: East scheduling desk

**Route:** 

**Verdict:** 

**Why:** 

---

## R26

| Field | Value |
|---|---|
| Asset ID | AS-31306 |
| Title | Little Comet S1E6 |
| Series ID | SR-200 |
| Partner | Dune |
| Region | HOME |
| Status | Failed |
| Status code | SW-PUB-03 |
| Start date | 2026-10-30 (in 11 days) |
| Notes | [partner] Publish timed out.<br>[ops] Reran publish twice, failed again both times. |

**What the lookups return**

- **Code lookup:** SW-PUB-03, Side workflow: publish step timed out. The SOP says: In-house first: the ops team can rerun this step. Desk ticket once it has failed 3 times.
- **Catalog:** workflow `side`; region HOME; source on record: yes (One source file on record.); delivered: no
- **Tracks:** expected: video, audio:original, subs:home; missing: none
- **Schedule tags:** present
- **History** (UTC, hours before as of):
  - 2026-10-17 02:00 (60h) fetch completed
  - 2026-10-17 07:00 (55h) package completed
  - 2026-10-17 10:00 (52h) publish failed: SW-PUB-03
  - 2026-10-17 16:00 (46h) publish rerun: by ops
  - 2026-10-17 17:00 (45h) publish failed: SW-PUB-03
  - 2026-10-18 16:00 (22h) publish rerun: by ops
  - 2026-10-18 17:00 (21h) publish failed: SW-PUB-03
- **Contacts (HOME):** content team: Home content team; playlist owner: Home playlist desk; scheduling desk: none

**Route:** 

**Verdict:** 

**Why:** 

---

## R27

| Field | Value |
|---|---|
| Asset ID | AS-31206 |
| Title | The Orchard Gate S4E9 |
| Series ID | SR-190 |
| Partner | Aster |
| Region | HOME |
| Status | Failed |
| Status code | E-4401 |
| Start date | 2026-10-16 (3 days ago) |
| Notes | [partner] Request window has passed. |

**What the lookups return**

- **Code lookup:** E-4401, Request window has passed. The SOP says: Check the history. Delivered: the status is behind, refresh it (In review). Not delivered: Desk ticket.
- **Catalog:** workflow `main`; region HOME; source on record: yes (One source file on record.); delivered: yes
- **Tracks:** expected: video, audio:original, subs:home; missing: none
- **Schedule tags:** present
- **History** (UTC, hours before as of):
  - 2026-10-15 09:00 (101h) request queued
  - 2026-10-15 20:00 (90h) transcode completed
  - 2026-10-16 02:00 (84h) deliver sent
  - 2026-10-16 05:00 (81h) deliver confirmed: partner confirmed receipt
  - 2026-10-17 07:00 (55h) request failed: E-4401: request window has passed (retry)
- **Contacts (HOME):** content team: Home content team; playlist owner: Home playlist desk; scheduling desk: none

**Route:** 

**Verdict:** 

**Why:** 

---

## R28

| Field | Value |
|---|---|
| Asset ID | AS-30790 |
| Title | Wildfern S1E1 |
| Series ID | SR-152 |
| Partner | Elm |
| Region | HOME |
| Status | Failed |
| Status code | E-9733 |
| Start date | 2026-11-05 (in 17 days) |
| Notes | [partner] Unexpected error (E-9733). |

**What the lookups return**

- **Code lookup:** E-9733 is not in the SOP's code list.
- **Catalog:** workflow `main`; region HOME; source on record: yes (One source file on record.); delivered: no
- **Tracks:** expected: video, audio:original, subs:home; missing: none
- **Schedule tags:** present
- **History** (UTC, hours before as of):
  - 2026-10-19 05:00 (9h) request queued
  - 2026-10-19 06:00 (8h) transcode started
  - 2026-10-19 07:00 (7h) transcode failed: E-9733
- **Contacts (HOME):** content team: Home content team; playlist owner: Home playlist desk; scheduling desk: none

**Route:** 

**Verdict:** 

**Why:** 

---

## R29

| Field | Value |
|---|---|
| Asset ID | AS-31033 |
| Title | Ember Lane S1E6 |
| Series ID | SR-173 |
| Partner | Elm |
| Region | EAST |
| Status | Failed |
| Status code | E-2301 |
| Start date | 2026-10-26 (in 7 days) |
| Notes | [partner] File rejected: format not accepted. |

**What the lookups return**

- **Code lookup:** E-2301, Container format not accepted. The SOP says: Desk ticket with the asset, the error and the start date.
- **Catalog:** workflow `main`; region EAST; source on record: yes (One source file on record.); delivered: no
- **Tracks:** expected: video, audio:original, audio:east, subs:east; missing: none
- **Schedule tags:** present
- **History** (UTC, hours before as of):
  - 2026-10-19 04:00 (10h) request queued
  - 2026-10-19 05:00 (9h) transcode started
  - 2026-10-19 05:00 (9h) transcode failed: E-2301: container not accepted
- **Contacts (EAST):** content team: East content team; playlist owner: East playlist owner; scheduling desk: East scheduling desk

**Route:** 

**Verdict:** 

**Why:** 

---

## R30

| Field | Value |
|---|---|
| Asset ID | AS-31218 |
| Title | Driftwood Kings |
| Series ID | SR-191 |
| Partner | Birch |
| Region | NORTH |
| Status | Failed |
| Status code | E-4401 |
| Start date | 2026-10-17 (2 days ago) |
| Notes | [partner] Request window has passed. |

**What the lookups return**

- **Code lookup:** E-4401, Request window has passed. The SOP says: Check the history. Delivered: the status is behind, refresh it (In review). Not delivered: Desk ticket.
- **Catalog:** workflow `main`; region NORTH; source on record: yes (One source file on record.); delivered: no
- **Tracks:** expected: video, audio:original, audio:north, subs:north; missing: none
- **Schedule tags:** present
- **History** (UTC, hours before as of):
  - 2026-10-16 06:00 (80h) request queued
  - 2026-10-16 08:00 (78h) transcode started
  - 2026-10-16 16:00 (70h) transcode completed
  - 2026-10-16 17:00 (69h) deliver failed: E-4401: request window has passed
- **Contacts (NORTH):** content team: North content team; playlist owner: North playlist owner; scheduling desk: none

**Route:** 

**Verdict:** 

**Why:** 
