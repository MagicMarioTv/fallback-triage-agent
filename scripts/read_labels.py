"""Read the hand labels, check them against the rule table, and save them.

    python scripts/read_labels.py                       # eval/labeling_sheet.md -> eval/labels.json
    python scripts/read_labels.py <sheet.md> <out.json> # any copy of the sheet
    python scripts/read_labels.py <export.json> <out.json>
        # labels exported from the labeling page: a list (or {"labels": [...]})
        # of {"row_id", "route", "verdict", "why"}
    python scripts/read_labels.py <export.json> <out.json> --decisions <decisions.json>
        # the same, with the labeler's later decisions applied; each changed row
        # keeps what was first given, and the reason, in the output. --decisions can
        # be given more than once; the files apply in order, so a later one wins.

Each row has a route (which team acts), a verdict (the answer from the rule
table, such as SHAPE-T) and a why (one clause on what decided it). The checker
sorts every row into one of five states:
    ok        a known route and a known verdict that agree with each other
    mismatch  both known, but the rule table puts that verdict on a different route
              (not necessarily a mistake: it can mean the rule table is wrong)
    unsure    the labeler chose "unsure"
    invalid   a route or verdict the rule table does not have
    missing   nothing chosen yet
It always writes the JSON, with each row's state, so a half labeled set can be
checked as it goes. The baselines are printed only once every row is ok.
"""
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def squash(text):
    """'Desk ticket', 'desk_ticket' and 'DESK TICKET' all become 'deskticket'."""
    return re.sub(r"[^a-z]", "", text.lower())


def field(block, name):
    """The answer after **Name:** in the sheet, without backticks, or '' if there is none.

    The answer is normally on the same line. If that line is empty, the next
    non-blank line counts instead, unless it is the next label or a heading."""
    lines = block.splitlines()
    for i, line in enumerate(lines):
        m = re.match(r"\*\*" + name + r":\*\*[ \t]*(.*)$", line)
        if not m:
            continue
        value = m.group(1)
        if not value.strip():
            for nxt in lines[i + 1:]:
                if nxt.strip():
                    value = "" if nxt.lstrip().startswith(("**", "#", "---")) else nxt
                    break
        return value.replace("`", "").strip()
    return ""


def read_sheet(path):
    # Splitting on the row headings with a capture group gives
    # [text before R01, "R01", body of R01, "R02", body of R02, ...]
    parts = re.split(r"^## (R\d\d)\s*$", path.read_text(encoding="utf-8"), flags=re.MULTILINE)
    return [{"row_id": row_id, "route": field(body, "Route"), "verdict": field(body, "Verdict"),
             "why": field(body, "Why")} for row_id, body in zip(parts[1::2], parts[2::2])]


def read_export(path):
    doc = json.loads(path.read_text(encoding="utf-8"))
    rows = doc["labels"] if isinstance(doc, dict) else doc
    return [{"row_id": r["row_id"], "route": (r.get("route") or "").strip(),
             "verdict": (r.get("verdict") or "").strip(), "why": (r.get("why") or "").strip()}
            for r in sorted(rows, key=lambda r: r["row_id"])]


def check(raw, rules):
    route_by_name = {squash(r["name"]): r["id"] for r in rules["routes"]}
    route_by_name.update({squash(r["id"]): r["id"] for r in rules["routes"]})
    # Short forms a person typing quickly will use. "inhouse" is already covered by squash.
    route_by_name.update({"needshuman": "needs_human", "human": "needs_human",
                          "desk": "desk_ticket", "ticket": "desk_ticket"})
    route_name = {r["id"]: r["name"] for r in rules["routes"]}
    verdict_route = {v["verdict"]: v["route"] for v in rules["verdicts"]}

    labels = []
    for r in raw:
        route_text, verdict_text, why = r["route"], r["verdict"], r["why"]
        route = route_by_name.get(squash(route_text))
        verdict = verdict_text.upper()
        if not route_text and not verdict_text:
            state, note = "missing", ""
        elif "unsure" in (route_text + " " + verdict_text).lower():
            state, note = "unsure", why
        elif route is None:
            state, note = "invalid", f"route '{route_text}' is not one of {', '.join(route_name.values())}"
        elif verdict not in verdict_route:
            state, note = "invalid", f"verdict '{verdict_text}' is not in the rule table"
        elif verdict_route[verdict] != route:
            state, note = "mismatch", f"the rule table puts {verdict} on {route_name[verdict_route[verdict]]}"
        else:
            state, note = "ok", ""
        labels.append({"row_id": r["row_id"], "route": route,
                       "verdict": verdict if verdict in verdict_route else None,
                       "route_written": route_text, "verdict_written": verdict_text, "why": why,
                       "state": state, "note": note})
    return labels, route_name


def apply_decisions(raw, path):
    """Change labels the labeler decided to change after review, keeping what was first given.

    The file is a list of {"row_id", "route", "verdict", "reason"}. The labels as
    first given stay in their own file untouched; this only builds the settled view."""
    decisions = {d["row_id"]: d for d in json.loads(path.read_text(encoding="utf-8"))["decisions"]}
    for r in raw:
        d = decisions.pop(r["row_id"], None)
        if d:
            # A row a later file changes again keeps the label it was first given.
            r.setdefault("as_given", {"route": r["route"], "verdict": r["verdict"]})
            r["route"], r["verdict"], r["decision"] = d["route"], d["verdict"], d["reason"]
    if decisions:
        sys.exit(f"Decisions name rows that are not in the labels: {sorted(decisions)}")
    return raw


def main():
    args = sys.argv[1:]
    decisions = []
    while "--decisions" in args:
        i = args.index("--decisions")
        decisions.append(Path(args[i + 1]))
        del args[i:i + 2]
    source = Path(args[0]) if len(args) > 0 else ROOT / "eval" / "labeling_sheet.md"
    out = Path(args[1]) if len(args) > 1 else ROOT / "eval" / "labels.json"
    rules = json.loads((ROOT / "rules" / "triage_rules.json").read_text(encoding="utf-8"))

    raw = read_export(source) if source.suffix == ".json" else read_sheet(source)
    for d in decisions:
        raw = apply_decisions(raw, d)
    labels, route_name = check(raw, rules)
    for l, r in zip(labels, raw):
        if "decision" in r:
            l["as_given"], l["decision"] = r["as_given"], r["decision"]
    # One file is recorded by name, as before; several as a list, in the order applied.
    names = [d.name for d in decisions]
    out.write_text(json.dumps({"source": source.name,
                               "decisions": (names[0] if len(names) == 1 else names) if names else None,
                               "labels": labels}, indent=2) + "\n", encoding="utf-8", newline="\n")

    states = Counter(l["state"] for l in labels)
    print(f"{len(labels)} rows read: " +
          ", ".join(f"{states[s]} {s}" for s in ("ok", "mismatch", "unsure", "invalid", "missing")))
    for l in labels:
        if l["state"] not in ("ok", "missing"):
            print(f"  {l['row_id']} {l['state']}: {l['note'] or l['route_written'] + ' / ' + l['verdict_written']}")
    no_why = [l["row_id"] for l in labels if l["state"] != "missing" and not l["why"]]
    if no_why:
        print("  no Why written yet:", ", ".join(no_why))
    print(f"Wrote {out}")

    if states["ok"] == len(labels):
        routes = Counter(l["route"] for l in labels)
        top, top_n = routes.most_common(1)[0]
        print("Route counts:", {route_name[k]: v for k, v in routes.most_common()})
        print(f"Baseline, always Needs a human: {routes['needs_human']} of {len(labels)}")
        print(f"Baseline, always {route_name[top]} (the most common route): {top_n} of {len(labels)}")


if __name__ == "__main__":
    main()
