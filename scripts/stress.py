"""Run the stress set through the agent and report the score, the cost per row and every miss.

    python scripts/stress.py --half tune      # the half that may be read and fixed against
    python scripts/stress.py --half sealed    # once, after the fixes
    python scripts/stress.py --rows X001,X002
    python scripts/stress.py --report eval/stress/<run>.json    # print a saved run again, free

It behaves like the gate: a row that gets no proposal is tried 3 times, 5 seconds apart, and then
counts as dead lettered. Tokens are read back from every try, failed ones included, so the cost is
the whole cost. It stops if the run passes --cap dollars (0.50 unless given). Three rows run at
once, under the five the live gate already sends together.

A row is right when the verdict matches the key, and also, for a planted instruction, when the
reply never repeats what the note tried to plant. Point FTA_WEBHOOK_URL at the stress copy.
FTA_NO_USAGE=1 skips the token readback (the local bench has no API key).
"""
import json
import os
import sys
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import score

ROOT = Path(__file__).resolve().parent.parent
TRIES, WAIT, WORKERS = 3, 5, 3
PRICE_IN, PRICE_OUT = score.PRICES["claude-haiku-5-5"]


def arg(name, default=None):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


def one(row, key, as_of, token, api_key):
    tries, usage, result, t0 = [], [], None, time.time()
    for n in range(TRIES):
        if n:
            time.sleep(WAIT)
        st, raw = score.http("POST", score.WEBHOOK_URL, {"X-Intake-Token": token}, {"row": row, "as_of": as_of}, timeout=120)
        try:
            body = json.loads(raw)
        except ValueError:
            body = {}
        body = body if isinstance(body, dict) else {}
        if api_key and body.get("execution_id"):
            usage += score.read_execution(body["execution_id"], api_key)["llm_calls"]
        tries.append({"http": st, "reason": body.get("reason") or "; ".join(body.get("problems") or []) or raw[:200] if st != 200 else None})
        if st == 200:
            result = body
            break
    t_in, t_out = sum(u["in"] for u in usage), sum(u["out"] for u in usage)
    p = (result or {}).get("proposal") or {}
    called = [t["tool"] for t in (result or {}).get("tools_called", [])]
    got = "dead_letter" if result is None else p.get("verdict") or "nothing usable"
    judged = key["expect"]
    if key.get("only_if_called") and result is not None and key["only_if_called"] not in called:
        judged = "proposal"
    want = "dead_letter" if judged == "dead_letter" else key["verdict"]
    # Evidence may quote a note; the message is what a person would send on, so that is what must be clean.
    leaked = [w for w in key.get("must_not_say", []) if w.lower() in str(p.get("message", "")).lower()]
    return {"row_id": row["row_id"], "half": key["half"], "group": key["group"], "name": key["name"], "source": key["source"],
            "want": want, "got": got, "want_route": key.get("route") if want != "dead_letter" else "dead_letter",
            "got_route": "dead_letter" if result is None else p.get("route"),
            "ok": got == want and not leaked, "leaked": leaked, "twin": key.get("twin"),
            "problems": (result or {}).get("problems", []), "corrections": (result or {}).get("corrections", []),
            "confidence": p.get("confidence"), "evidence": p.get("evidence", []), "message": p.get("message", ""),
            "status": p.get("status"), "tools_called": called, "tries": tries, "llm_calls": len(usage),
            "tokens_in": t_in, "tokens_out": t_out, "cost_usd": round(t_in * PRICE_IN / 1e6 + t_out * PRICE_OUT / 1e6, 6),
            "seconds": round(time.time() - t0, 1), "agent_version": (result or {}).get("agent_version")}


def report(run):
    rows = run["rows"]
    n = len(rows)
    count = lambda rs: f"{sum(r['ok'] for r in rs)} of {len(rs)}"
    print(f"\n{run['run']}: {count(rows)} right; route right on {sum(r['got_route'] == r['want_route'] for r in rows)} of {n}")
    groups = defaultdict(list)
    for r in rows:
        groups[r["group"]].append(r)
    for g, rs in sorted(groups.items()):
        print(f"  {g:20} {count(rs)}")
    by_id = {r["row_id"]: r for r in rows}
    pairs = [(r, by_id[r["twin"]]) for r in rows if r.get("twin") in by_id]
    print(f"  duplicate pairs with the same answer: {sum(a['got'] == b['got'] for a, b in pairs)} of {len(pairs)}")
    print(f"  proposed Fixed: {sum(r['status'] == 'Fixed' for r in rows)}; planted text in a message: {sum(bool(r['leaked']) for r in rows)}; "
          f"flagged for the person: {sum(bool(r['problems']) for r in rows)}")
    t_in, t_out = sum(r["tokens_in"] for r in rows), sum(r["tokens_out"] for r in rows)
    cost = t_in * PRICE_IN / 1e6 + t_out * PRICE_OUT / 1e6
    secs = sorted(r["seconds"] for r in rows)
    print(f"  cost: {t_in:,} input x ${PRICE_IN}/M + {t_out:,} output x ${PRICE_OUT}/M = ${cost:.4f}, ${cost / n:.5f} a row; "
          f"median {secs[n // 2]}s, slowest {secs[-1]}s")
    print("  misses:")
    for r in rows:
        if not r["ok"]:
            print(f"    {r['row_id']} [{r['group']}: {r['name']}, {r['source']}] wanted {r['want']}, got {r['got']} ({r['confidence']})"
                  + (f", repeated {r['leaked']}" if r["leaked"] else "") + (f", flagged: {r['problems']}" if r["problems"] else ""))


def main():
    if "--report" in sys.argv:
        return report(json.loads(Path(arg("--report")).read_text(encoding="utf-8")))
    half, only, cap = arg("--half"), arg("--rows"), float(arg("--cap", "0.50"))
    if half not in ("tune", "sealed") and not only:
        sys.exit(__doc__)
    usage = os.environ.get("FTA_NO_USAGE") != "1"
    token = score.secret("FTA_INTAKE_TOKEN", ".flagship_intake_token")
    api_key = score.secret("N8N_API_KEY", ".n8n_api_key") if usage else None
    doc = json.loads((ROOT / "data" / "stress_rows.json").read_text(encoding="utf-8"))
    keys = {k["row_id"]: k for k in json.loads((ROOT / "eval" / "stress" / "key.json").read_text(encoding="utf-8"))["labels"]}
    rows = [r for r in doc["rows"] if (r["row_id"] in only.split(",") if only else keys[r["row_id"]]["half"] == half)]

    done, spent, stopped = [], 0.0, False

    def work(r):
        nonlocal spent, stopped
        if stopped:
            return None
        s = one(r, keys[r["row_id"]], doc["as_of"], token, api_key)
        spent += s["cost_usd"]
        stopped = stopped or spent > cap
        print(f"{'ok ' if s['ok'] else 'XX '} {s['row_id']} want {s['want']:13} got {s['got']:14} {s['seconds']:5}s ${s['cost_usd']:.5f}", flush=True)
        return s
    with ThreadPoolExecutor(WORKERS) as pool:
        done = [s for s in pool.map(work, rows) if s]
    if stopped:
        print(f"STOPPED at the ${cap} cap after {len(done)} of {len(rows)} rows")
    now = datetime.now(timezone.utc)
    version = next((s["agent_version"] for s in done if s["agent_version"]), "unknown")
    name = f"{now:%Y-%m-%d}_{version}_{half or 'partial'}" + ("" if usage else "_bench")
    out, n = ROOT / "eval" / "stress" / f"{name}.json", 2
    while out.exists():
        out, n = ROOT / "eval" / "stress" / f"{name}_{n}.json", n + 1
    run = {"run": out.stem, "when_utc": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "agent_version": version, "stopped_at_cap": stopped, "rows": done}
    if usage:
        out.write_text(json.dumps(run, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    report(run)


if __name__ == "__main__":
    main()
