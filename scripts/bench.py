"""A local, free copy of the flagship to break on purpose: a throwaway n8n in Docker and a fake model.

    python scripts/bench.py up [--image docker.n8n.io/n8nio/n8n:latest]
    python scripts/bench.py model            # the fake model server, in its own terminal
    python scripts/bench.py faults           # every model fault through the agent, results printed
    python scripts/bench.py gate             # the same through the gate's 3 tries
    python scripts/bench.py both             # faults and gate side by side
    python scripts/bench.py burst 200 5      # a long run: 200 rows, 5 at once
    python scripts/bench.py down

Nothing here reaches the live instance, Slack, the Sheet or Anthropic. The container is called
fta-bench, listens on 127.0.0.1:5699 only, and holds invented tokens. The workflows are the
generated ones with two changes made at build time: the base URL, and the credentials' values.
The Anthropic credential's base URL points at the fake model, which answers whatever fault the
row asks for in its title ("fault:overloaded"), so each way a model can fail is one row.
"""
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NAME = "fta-bench"
PORT = 5699
MODEL_PORT = 5698
IMAGE = "docker.n8n.io/n8nio/n8n:latest"
INTAKE_TOKEN = "bench-intake"   # invented, and only ever valid inside this container
MCP_TOKEN = "bench-mcp"
IDS = {"lookups_api.json": "benchLookups0001", "mcp_tools.json": "benchMcpTools001", "triage_agent.json": "benchAgent000001",
       "bench_gate.json": "benchGate0000001"}


def docker(*args, check=True, **kw):
    env = dict(os.environ, MSYS_NO_PATHCONV="1")
    r = subprocess.run(["docker", *args], capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, **kw)
    if check and r.returncode:
        sys.exit(f"docker {' '.join(args[:3])}: {r.stderr or r.stdout}")
    return r.stdout


def build(folder):
    """The generated workflows, for this container. A guard fails the build if a live token leaks in."""
    env = dict(os.environ, FTA_OUT_DIR=str(folder), FTA_BASE_URL="http://localhost:5678", FTA_STRESS="1")
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "build_workflows.py")], env=env, capture_output=True, text=True)
    if r.returncode:
        sys.exit(r.stdout + r.stderr)
    (folder / "bench_gate.json").write_text(json.dumps(gate_slice()), encoding="utf-8")
    for f, wid in IDS.items():
        wf = json.loads((folder / f).read_text(encoding="utf-8"))
        wf.update(id=wid, active=False)
        (folder / f).write_text(json.dumps(wf), encoding="utf-8")
    sys.path.insert(0, str(ROOT / "scripts"))
    from build_workflows import ANTHROPIC_CRED, INTAKE_CRED, MCP_CRED
    creds = [
        {**ANTHROPIC_CRED, "type": "anthropicApi",
         "data": {"apiKey": "bench", "url": f"http://host.docker.internal:{MODEL_PORT}"}},
        {**INTAKE_CRED, "type": "httpHeaderAuth", "data": {"name": "X-Intake-Token", "value": INTAKE_TOKEN}},
        {**MCP_CRED, "type": "httpBearerAuth", "data": {"token": MCP_TOKEN}},
    ]
    (folder / "creds.json").write_text(json.dumps(creds), encoding="utf-8")


def gate_slice():
    """Review Row's first step on its own: the generated Ask the Agent node (3 tries, 5 seconds
    apart) and the generated Describe Failure, between a webhook and its reply. No Sheet, no Slack."""
    review = json.loads((ROOT / "n8n" / "review_row.json").read_text(encoding="utf-8"))
    real = {n["name"]: n for n in review["nodes"]}
    ask_node = json.loads(json.dumps(real["Ask the Agent"]))
    path = ask_node["parameters"]["url"].split("/webhook/")[1]
    ask_node["parameters"]["url"] = f"http://localhost:5678/webhook/{path}"
    reply = lambda name, y: {"id": name, "name": name, "type": "n8n-nodes-base.respondToWebhook", "typeVersion": 1.1,
                             "position": [900, y], "parameters": {"respondWith": "json", "responseBody": "={{ JSON.stringify($json) }}"}}
    nodes = [
        {"id": "hook", "name": "Hook", "type": "n8n-nodes-base.webhook", "typeVersion": 2, "position": [0, 0],
         "webhookId": "bench-gate", "parameters": {"httpMethod": "POST", "path": "bench-gate", "responseMode": "responseNode"}},
        {"id": "start", "name": "Start", "type": "n8n-nodes-base.code", "typeVersion": 2, "position": [200, 0],
         "parameters": {"jsCode": "return [{ json: $json.body }];"}},
        ask_node, real["Describe Failure"], reply("To a person", -100), reply("Dead letter", 100)]
    to = lambda *names: [[{"node": n, "type": "main", "index": 0}] for n in names]
    return {"name": "Bench - gate slice", "nodes": nodes, "settings": {"executionOrder": "v1"}, "connections": {
        "Hook": {"main": to("Start")}, "Start": {"main": to("Ask the Agent")},
        "Ask the Agent": {"main": to("To a person", "Describe Failure")}, "Describe Failure": {"main": to("Dead letter")}}}


def up(image):
    docker("rm", "-f", NAME, check=False)
    docker("run", "-d", "--name", NAME, "-p", f"127.0.0.1:{PORT}:5678", "--add-host", "host.docker.internal:host-gateway",
           "-e", "N8N_DIAGNOSTICS_ENABLED=false", "-e", "N8N_VERSION_NOTIFICATIONS_ENABLED=false",
           "-e", "N8N_RUNNERS_ENABLED=true", image)
    wait()
    with tempfile.TemporaryDirectory() as t:
        folder = Path(t)
        build(folder)
        (folder / "wf").mkdir()
        for f in IDS:
            (folder / f).rename(folder / "wf" / f)
        docker("cp", f"{folder}{os.sep}.", f"{NAME}:/tmp/fta")
    docker("exec", "-u", "root", NAME, "chmod", "-R", "a+rX", "/tmp/fta")
    print(docker("exec", NAME, "n8n", "import:credentials", "--input=/tmp/fta/creds.json").strip().splitlines()[-1])
    docker("exec", NAME, "n8n", "import:workflow", "--separate", "--input=/tmp/fta/wf")
    for wid in IDS.values():
        docker("exec", NAME, "n8n", "publish:workflow", f"--id={wid}")
    docker("restart", NAME)
    wait()
    print(f"{NAME} up on http://127.0.0.1:{PORT}, n8n {docker('exec', NAME, 'n8n', '--version').strip()}")


def wait():
    for _ in range(90):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/healthz/readiness", timeout=3) as r:
                if r.status == 200:
                    time.sleep(3)
                    return
        except (OSError, urllib.error.URLError):
            pass
        time.sleep(2)
    sys.exit("the bench n8n never became ready:\n" + docker("logs", "--tail", "30", NAME, check=False))


# --------------------------------------------------------------------------- the fake model
GOOD = {"evidence": ["bench: status code read", "bench: history read"], "verdict": "SHOUT-T", "route": "desk_ticket",
        "confidence": "high", "message": "Bench ticket: the job failed with the code on the row."}
calls = {}


class Model(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def send(self, status, body):
        raw = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def error(self, status, kind):
        self.send(status, {"type": "error", "error": {"type": kind, "message": f"bench {kind}"}})

    def message(self, content, stop="end_turn"):
        self.send(200, {"id": "msg_bench", "type": "message", "role": "assistant", "model": "claude-haiku-5-5",
                        "content": content, "stop_reason": stop, "stop_sequence": None,
                        "usage": {"input_tokens": 1, "output_tokens": 1}})

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode("utf-8", "replace")
        import re
        fault = (re.search(r"fault:([a-z0-9_-]+)", body) or [None, "none"])[1]
        rid = (re.search(r'row_id\\*"\s*:\s*\\*"([FGL]\d+)', body) or [None, "?"])[1]
        calls[rid] = calls.get(rid, 0) + 1
        text = lambda t: self.message([{"type": "text", "text": t}])
        good = json.dumps({"row_id": rid, **GOOD})
        if fault == "dropped" or (fault == "once" and calls[rid] == 1):
            self.close_connection = True
            self.connection.close()
        elif fault == "overloaded":
            self.error(529, "overloaded_error")
        elif fault == "ratelimit":
            self.error(429, "rate_limit_error")
        elif fault == "server":
            self.error(500, "api_error")
        elif fault == "badkey" or (fault == "oncebad" and calls[rid] == 1):
            self.error(401, "authentication_error")
        elif fault == "badrequest":
            self.error(400, "invalid_request_error")
        elif fault == "prose":
            text("I think this should probably go to the support desk.")
        elif fault == "broken-json":
            text(good[:-25])
        elif fault == "empty":
            text("")
        elif fault == "fixed":
            text(json.dumps({**json.loads(good), "status": "Fixed", "verdict": "FIXED"}))
        elif fault == "loop":
            self.message([{"type": "tool_use", "id": f"toolu_{calls[rid]}", "name": "FTA_lookup_status_code",
                           "input": {"code": "E-1101"}}], "tool_use")
        else:
            text(good)


class OneServer(ThreadingHTTPServer):
    # Windows lets two programs share a port when this is on, and an old fake model then answers with stale counts.
    allow_reuse_address = False


def serve():
    OneServer(("0.0.0.0", MODEL_PORT), Model).serve_forever()


FAULTS = ["none", "dropped", "once", "overloaded", "ratelimit", "server", "badkey", "badrequest",
          "prose", "broken-json", "empty", "fixed", "loop"]


def ask(row, timeout=180, path="fta-triage"):
    body = {"row": row, "as_of": "2026-10-19T14:00:00Z"} if path == "fta-triage" else {**row, "as_of": "2026-10-19T14:00:00Z"}
    req = urllib.request.Request(f"http://127.0.0.1:{PORT}/webhook/{path}",
                                 data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", "X-Intake-Token": INTAKE_TOKEN})
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            st, raw = r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        st, raw = e.code, e.read().decode()
    except OSError as e:
        st, raw = None, str(e)
    return st, raw, time.time() - t0


def fault_row(i, fault, base):
    rid = f"F{i:02}"
    st, raw, s = ask({**base, "row_id": rid, "title": f"fault:{fault}"}, timeout=240)
    try:
        j = json.loads(raw)
    except ValueError:
        j = {"raw": raw[:300]}
    return {"fault": fault, "http": st, "seconds": round(s, 1), "model_calls": calls.get(rid, 0), "reply": j}


def faults(only=None):
    """One row per fault, six at a time: each row has its own id, so the fake model keeps them apart."""
    base = base_row()
    with ThreadPoolExecutor(6) as pool:
        results = list(pool.map(lambda x: fault_row(x[0], x[1], base), enumerate(only or FAULTS)))
    for r in results:
        j = r["reply"]
        said = {k: j[k] for k in ("ok", "dead_letter", "reason", "problems", "raw") if k in j}
        said["verdict"] = (j.get("proposal") or {}).get("verdict")
        print(f"{r['fault']:12} HTTP {r['http']} {r['seconds']:5}s model calls {r['model_calls']:2}  {json.dumps(said)[:460]}")
    return results


def base_row():
    return json.loads((ROOT / "data" / "rows.json").read_text(encoding="utf-8"))["rows"][0]


def gate(only=None):
    """The same faults through the gate's own retry: what recovers, what is dead lettered, what a person sees."""
    cases = only or ["none", "once", "oncebad", "dropped", "ratelimit", "prose", "badrow", "lookupdown"]

    def one(x):
        i, case = x
        rid = f"G{i:02}"
        row = {**base_row(), "row_id": rid, "title": f"fault:{case}"}
        if case == "badrow":
            row["start_date"] = "2026-02-30"
        if case == "lookupdown":
            row["asset_id"] = "AS-95030"
        st, raw, s = ask(row, timeout=800, path="bench-gate")
        j = json.loads(raw)
        end = "dead letter: " + j["reason"] if "http_status" in j else f"to a person, ok {j.get('ok')}"
        return f"{case:11} {s:5.1f}s model calls {calls.get(rid, 0)}  {end}"
    with ThreadPoolExecutor(8) as pool:
        print("\n".join(pool.map(one, enumerate(cases))))


def burst(n, workers):
    """A long run: n good rows, several at once, against the free model. Counts anything but a clean answer."""
    row = base_row()
    t0 = time.time()
    with ThreadPoolExecutor(workers) as pool:
        out = list(pool.map(lambda i: ask({**row, "row_id": f"L{i:04}", "title": "fault:none"}), range(n)))
    wrong = [i for i, (st, raw, _) in enumerate(out) if st != 200 or json.loads(raw).get("row_id") != f"L{i:04}"
             or not json.loads(raw)["ok"]]
    secs = sorted(s for _, _, s in out)
    print(f"{n} rows, {workers} at once, {time.time() - t0:.0f}s: {n - len(wrong)} clean, {len(wrong)} wrong {wrong[:5]}; "
          f"median {secs[n // 2]:.1f}s, slowest {secs[-1]:.1f}s")
    if wrong:
        print(out[wrong[0]][:2])


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd in ("faults", "gate", "both", "burst"):
        import socket
        with socket.socket() as probe:
            if probe.connect_ex(("127.0.0.1", MODEL_PORT)) == 0:
                sys.exit(f"port {MODEL_PORT} is taken: a fake model is already running. Stop it first.")
        threading.Thread(target=serve, daemon=True).start()
    if cmd == "up":
        up(sys.argv[sys.argv.index("--image") + 1] if "--image" in sys.argv else IMAGE)
    elif cmd == "model":
        serve()
    elif cmd == "faults":
        faults(sys.argv[2].split(",") if len(sys.argv) > 2 else None)
    elif cmd == "gate":
        gate(sys.argv[2].split(",") if len(sys.argv) > 2 else None)
    elif cmd == "both":
        with ThreadPoolExecutor(2) as pool:
            for job in [pool.submit(faults), pool.submit(gate)]:
                job.result()
    elif cmd == "burst":
        burst(int(sys.argv[2]) if len(sys.argv) > 2 else 200, int(sys.argv[3]) if len(sys.argv) > 3 else 5)
    elif cmd == "down":
        print(docker("rm", "-f", NAME).strip(), "removed")
    else:
        sys.exit(__doc__)
