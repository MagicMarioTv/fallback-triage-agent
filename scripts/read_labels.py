"""Read the hand labels out of the labeling sheet, check them, and save them.

    python scripts/read_labels.py                      # eval/labeling_sheet.md -> eval/labels.json
    python scripts/read_labels.py <sheet> <out.json>   # any other copy

For every row it reads the Route, Code and Why lines, then sorts the row into one
of five states:
    ok        a known route and a known code that agree with each other
    mismatch  both known, but the rule table puts that code on a different route
              (not necessarily a mistake: it can mean the rule table is wrong)
    unsure    the labeler wrote "unsure"
    invalid   a route or code the rule table does not have
    missing   nothing written yet
It always writes the JSON, with each row's state, so a half labeled sheet can be
checked as it goes. The baselines are printed only once every row is ok.
"""
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def squash(text):
    """'Desk ticket', 'desk-ticket' and 'DESK TICKET' all become 'deskticket'."""
    return re.sub(r"[^a-z]", "", text.lower())


def field(block, name):
    """The answer after **Name:**, without backticks, or '' if there is none.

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


def main():
    sheet = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "eval" / "labeling_sheet.md"
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "eval" / "labels.json"
    rules = json.loads((ROOT / "rules" / "triage_rules.json").read_text(encoding="utf-8"))

    route_by_name = {squash(r["name"]): r["id"] for r in rules["routes"]}
    # Short forms a person typing quickly will use. "inhouse" is already covered by squash.
    route_by_name.update({"needshuman": "needs_human", "human": "needs_human",
                          "desk": "desk_ticket", "ticket": "desk_ticket"})
    route_name = {r["id"]: r["name"] for r in rules["routes"]}
    code_route = {c["code"]: c["route"] for c in rules["codes"]}

    # Splitting on the row headings with a capture group gives
    # [text before R01, "R01", body of R01, "R02", body of R02, ...]
    parts = re.split(r"^## (R\d\d)\s*$", sheet.read_text(encoding="utf-8"), flags=re.MULTILINE)
    labels = []
    for row_id, body in zip(parts[1::2], parts[2::2]):
        route_text, code_text, why = field(body, "Route"), field(body, "Code"), field(body, "Why")
        route = route_by_name.get(squash(route_text))
        code = code_text.upper()
        if not route_text and not code_text:
            state, note = "missing", ""
        elif "unsure" in (route_text + " " + code_text).lower():
            state, note = "unsure", why
        elif route is None:
            state, note = "invalid", f"route '{route_text}' is not one of {', '.join(route_name.values())}"
        elif code not in code_route:
            state, note = "invalid", f"code '{code_text}' is not in the rule table"
        elif code_route[code] != route:
            state, note = "mismatch", f"the rule table puts {code} on {route_name[code_route[code]]}"
        else:
            state, note = "ok", ""
        labels.append({"row_id": row_id, "route": route, "code": code if code in code_route else None,
                       "route_written": route_text, "code_written": code_text, "why": why,
                       "state": state, "note": note})

    out.write_text(json.dumps({"sheet": sheet.name, "labels": labels}, indent=2) + "\n",
                   encoding="utf-8", newline="\n")

    states = Counter(l["state"] for l in labels)
    print(f"{len(labels)} rows read: " +
          ", ".join(f"{states[s]} {s}" for s in ("ok", "mismatch", "unsure", "invalid", "missing")))
    for l in labels:
        if l["state"] not in ("ok", "missing"):
            print(f"  {l['row_id']} {l['state']}: {l['note'] or l['route_written'] + ' / ' + l['code_written']}")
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
