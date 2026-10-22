"""Score the triage agent against Mario's labels.

    python scripts/score.py                   # all 30 rows, writes eval/runs/<date>_<version>.json
    python scripts/score.py --rows R01,R21    # a subset, for a smoke test (the file name says partial)
    python scripts/score.py --rows-file data/rows_blind.json --labels eval/labels_blind.json
                                              # the held out rows (the file name says blind)

Sends each row to the agent's intake webhook, one request per row, so every row
gets its own n8n execution. Reads that execution back through the n8n public API
for the tokens each model call used, and prices them. Compares each proposal with
eval/labels.json, the labels as settled on 10/15, on route and on verdict.

Needs, from the environment first and then from files in FTA_TOOLS_DIR
(default: the tools/ folder beside this repo, which is outside it on purpose):
  FTA_INTAKE_TOKEN  or .flagship_intake_token   the intake webhook's X-Intake-Token
  N8N_API_KEY       or .n8n_api_key             the n8n public API key
Optional: FTA_WEBHOOK_URL, N8N_API_URL.

Raw executions are never saved: the webhook's input carries the token in its headers.
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLS_DIR = Path(os.environ.get("FTA_TOOLS_DIR", ROOT.parent / "tools"))
WEBHOOK_URL = os.environ.get("FTA_WEBHOOK_URL", "https://n8n.mariomoreno.dev/webhook/fta-triage")
N8N_API_URL = os.environ.get("N8N_API_URL", "https://n8n.mariomoreno.dev/api/v1")
MODEL_NODE = "Anthropic Chat Model"
# Up to v1.2 each lookup was its own node. From v1.3 they all run through one MCP Client Tool
# node, "FTA", so its count is every lookup together; tools_called still names each one.
TOOL_NODES = ["lookup_status_code", "get_asset", "get_asset_history", "get_schedule_tags", "get_region_contacts", "FTA"]

# Dollars per million tokens, Anthropic's list prices read 10/17/2026.
# Haiku 5.5's apply to prompts up to 100K tokens; every call here is far below that.
PRICES = {
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-haiku-4-5": (1.00, 5.00),
    "claude-opus-5-5": (4.00, 20.00),
}


def secret(env, filename):
    if os.environ.get(env):
        return os.environ[env].strip()
    path = TOOLS_DIR / filename
    if not path.exists():
        sys.exit(f"Set {env}, or put the value in {path}")
    return path.read_text(encoding="utf-8").strip()


def http(method, url, headers, body=None, timeout=60):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    for k, v in headers.items():
        req.add_header(k, v)
    if data is not None:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", errors="replace")


def read_execution(exec_id, api_key):
    """Tokens per model call and runs per tool, from the execution's run data.
    The execution can still be finishing when the webhook has already answered, so wait for it."""
    for _ in range(15):
        st, raw = http("GET", f"{N8N_API_URL}/executions/{exec_id}?includeData=true", {"X-N8N-API-KEY": api_key})
        ex = json.loads(raw) if st == 200 else {}
        if ex.get("finished") or ex.get("status") in ("success", "error", "crashed"):
            break
        time.sleep(1)
    run = ((ex.get("data") or {}).get("resultData") or {}).get("runData") or {}
    calls = []
    for r in run.get(MODEL_NODE, []):
        for outputs in (r.get("data") or {}).values():
            for items in outputs or []:
                for item in items or []:
                    tu = item.get("json", {}).get("tokenUsage")
                    if tu:
                        calls.append({"in": tu.get("promptTokens", 0), "out": tu.get("completionTokens", 0)})
        if r.get("error"):
            calls.append({"in": 0, "out": 0, "error": json.dumps(r["error"])[:300]})
    tools = {name: len(run.get(name, [])) for name in TOOL_NODES if run.get(name)}
    return {"status": ex.get("status"), "llm_calls": calls, "tool_runs": tools}


def score_row(row, label, result, exec_info, model, latency):
    p = (result or {}).get("proposal") or {}
    tokens_in = sum(c["in"] for c in exec_info["llm_calls"])
    tokens_out = sum(c["out"] for c in exec_info["llm_calls"])
    price_in, price_out = PRICES[model]
    return {
        "row_id": row["row_id"],
        "label_route": label["route"], "label_verdict": label["verdict"],
        "route": p.get("route"), "verdict": p.get("verdict"), "status": p.get("status"),
        "confidence": p.get("confidence"),
        "route_ok": p.get("route") == label["route"],
        "verdict_ok": p.get("verdict") == label["verdict"],
        "ok": (result or {}).get("ok", False),
        "problems": (result or {}).get("problems", ["no proposal came back"]),
        "guard": (result or {}).get("guard"),
        # From v1.4: what Check Proposal changed by rule (a SIDE-H at the failure threshold),
        # and the failure count it worked from. Absent before v1.4.
        "corrections": (result or {}).get("corrections", []),
        "failures": (result or {}).get("failures"),
        "evidence": p.get("evidence", []),
        "message": p.get("message", ""),
        "tools_called": [t["tool"] for t in (result or {}).get("tools_called", [])],
        "tool_runs": exec_info["tool_runs"],
        "llm_calls": len(exec_info["llm_calls"]),
        "tokens_in": tokens_in, "tokens_out": tokens_out,
        "cost_usd": round(tokens_in * price_in / 1e6 + tokens_out * price_out / 1e6, 6),
        "latency_s": round(latency, 1),
        "execution_id": (result or {}).get("execution_id"),
        "execution_status": exec_info["status"],
    }


def summarize(scored, model):
    n = len(scored)
    routes = Counter(s["label_route"] for s in scored)
    outside = {"relay", "desk_ticket"}
    nh_label = [s for s in scored if s["label_route"] == "needs_human"]
    nh_agent = [s for s in scored if s["route"] == "needs_human"]
    nh_both = [s for s in nh_label if s["route"] == "needs_human"]
    tokens_in = sum(s["tokens_in"] for s in scored)
    tokens_out = sum(s["tokens_out"] for s in scored)
    price_in, price_out = PRICES[model]
    cost = tokens_in * price_in / 1e6 + tokens_out * price_out / 1e6
    return {
        "rows": n,
        "route_correct": sum(s["route_ok"] for s in scored),
        "verdict_correct": sum(s["verdict_ok"] for s in scored),
        "baseline_always_desk_ticket": routes["desk_ticket"],
        "baseline_always_needs_human": routes["needs_human"],
        "label_routes": dict(routes.most_common()),
        "needs_human": {"labeled": len(nh_label), "proposed": len(nh_agent), "both": len(nh_both)},
        "errors_by_cost": {
            "fixed_proposed": sum(1 for s in scored if s["guard"]),
            "in_house_row_escalated": sum(1 for s in scored if s["label_route"] == "in_house" and s["route"] in outside),
            "wrong_outside_team": sum(1 for s in scored if s["label_route"] in outside and s["route"] in outside
                                      and s["route"] != s["label_route"]),
        },
        "proposals_with_problems": sum(1 for s in scored if not s["ok"]),
        "corrected_in_code": [s["row_id"] for s in scored if s["corrections"]],
        "route_confusion": dict(Counter(f"{s['label_route']} -> {s['route']}" for s in scored).most_common()),
        "tokens_in": tokens_in, "tokens_out": tokens_out,
        "cost_usd": round(cost, 6),
        "cost_per_row_usd": round(cost / n, 6) if n else 0,
        "cost_arithmetic": (f"{tokens_in:,} input x ${price_in}/M + {tokens_out:,} output x ${price_out}/M "
                            f"= ${cost:.4f} for {n} rows, ${cost / n:.5f} a row" if n else ""),
        "mean_llm_calls": round(sum(s["llm_calls"] for s in scored) / n, 2) if n else 0,
        "mean_tool_calls": round(sum(len(s["tools_called"]) for s in scored) / n, 2) if n else 0,
        "mean_latency_s": round(sum(s["latency_s"] for s in scored) / n, 1) if n else 0,
    }


def main():
    args = sys.argv[1:]
    only = None
    if "--rows" in args:
        only = set(args[args.index("--rows") + 1].split(","))
    # Paths are relative to the repo. Any other rows or labels than the 30 row defaults put
    # "blind" in the run's name, so a held out run never lands on or reads as the baseline.
    rows_file = args[args.index("--rows-file") + 1] if "--rows-file" in args else "data/rows.json"
    labels_file = args[args.index("--labels") + 1] if "--labels" in args else "eval/labels.json"
    blind = (rows_file, labels_file) != ("data/rows.json", "eval/labels.json")
    token = secret("FTA_INTAKE_TOKEN", ".flagship_intake_token")
    api_key = secret("N8N_API_KEY", ".n8n_api_key")

    rows_doc = json.loads((ROOT / rows_file).read_text(encoding="utf-8"))
    labels = {x["row_id"]: x for x in json.loads((ROOT / labels_file).read_text(encoding="utf-8"))["labels"]}
    rows = [r for r in rows_doc["rows"] if only is None or r["row_id"] in only]
    if only and len(rows) != len(only):
        sys.exit(f"unknown row ids: {sorted(only - {r['row_id'] for r in rows})}")
    unlabeled = [r["row_id"] for r in rows if r["row_id"] not in labels]
    if unlabeled:
        sys.exit(f"no label in {labels_file} for: {', '.join(unlabeled)}")

    scored, model, version = [], None, None
    for r in rows:
        t0 = time.time()
        st, raw = http("POST", WEBHOOK_URL, {"X-Intake-Token": token}, {"row": r, "as_of": rows_doc["as_of"]}, timeout=300)
        latency = time.time() - t0
        try:
            result = json.loads(raw)
        except ValueError:
            result = None
        if st != 200 or not isinstance(result, dict):
            print(f"{r['row_id']}: HTTP {st}: {raw[:300]}")
            result = None
        model = model or (result or {}).get("model")
        version = version or (result or {}).get("agent_version")
        exec_info = (read_execution(result["execution_id"], api_key) if result and result.get("execution_id")
                     else {"status": None, "llm_calls": [], "tool_runs": {}})
        s = score_row(r, labels[r["row_id"]], result, exec_info, model or "claude-haiku-5-5", latency)
        scored.append(s)
        mark = "ok " if s["route_ok"] and s["verdict_ok"] else ("rt " if s["route_ok"] else "XX ")
        print(f"{mark} {s['row_id']}: label {s['label_route']}/{s['label_verdict']} | agent {s['route']}/{s['verdict']} "
              f"({s['confidence']}) | {len(s['tools_called'])} tools, {s['llm_calls']} calls, "
              f"{s['tokens_in']}+{s['tokens_out']} tok, {s['latency_s']}s"
              + (f" | problems: {s['problems']}" if s["problems"] else "")
              + (f" | corrected: {s['corrections']}" if s["corrections"] else ""))

    model = model or "claude-haiku-5-5"
    summary = summarize(scored, model)
    stamp = datetime.now(timezone.utc)
    name = f"{stamp:%Y-%m-%d}_{version or 'unknown'}" + ("_blind" if blind else "") + ("_partial" if only else "")
    out = ROOT / "eval" / "runs" / f"{name}.json"
    n = 2
    while out.exists():
        out = ROOT / "eval" / "runs" / f"{name}_{n}.json"
        n += 1
    out.parent.mkdir(parents=True, exist_ok=True)
    record = {"run": out.stem, "when_utc": stamp.strftime("%Y-%m-%dT%H:%M:%SZ"), "agent_version": version,
              "model": model, "prices_per_million_usd": dict(zip(("input", "output"), PRICES[model])),
              "rows_file": rows_file, "labels": labels_file, "summary": summary, "rows": scored}
    out.write_text(json.dumps(record, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")

    sm = summary
    print()
    print(f"Route:   {sm['route_correct']} of {sm['rows']}   (baselines: always Desk ticket {sm['baseline_always_desk_ticket']}, "
          f"always Needs a human {sm['baseline_always_needs_human']})")
    print(f"Labeled routes: {sm['label_routes']}")
    print(f"Verdict: {sm['verdict_correct']} of {sm['rows']}")
    nh = sm["needs_human"]
    print(f"Needs a human: labeled {nh['labeled']}, proposed {nh['proposed']}, both {nh['both']}")
    print(f"Costly errors: {sm['errors_by_cost']}")
    print(f"Proposals with problems: {sm['proposals_with_problems']}")
    print(f"Corrected in code: {sm['corrected_in_code'] or 'none'}")
    print(f"Cost: {sm['cost_arithmetic']}")
    print(f"Mean per row: {sm['mean_tool_calls']} tool calls, {sm['mean_llm_calls']} model calls, {sm['mean_latency_s']}s")
    print(f"Saved {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
