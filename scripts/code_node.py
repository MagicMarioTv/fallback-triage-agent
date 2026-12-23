"""Run one generated Code node in Node.js, with a small shim standing in for n8n.

Shared by test_code_nodes.py (the unit checks) and stress_offline.py (the free half of the
stress test), so both run the exact jsCode that would be deployed. No n8n and no network.
"""
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SHIM = """
const INPUT = __INPUT__;
const NODES = __NODES__;
const $json = INPUT;
const $input = { all: () => (__INPUT_ALL__).map(j => ({ json: j })), first: () => ({ json: INPUT }) };
const $ = name => {
  if (!(name in NODES)) throw new Error('no test data for node ' + name);
  const list = NODES[name];
  return { first: () => ({ json: list[0] }), item: { json: list[0] }, all: () => list.map(j => ({ json: j })) };
};
const $execution = { id: 'test' };
(async () => {
  const out = await (async () => { __CODE__ })();
  console.log(JSON.stringify(out));
})().catch(e => { console.log(JSON.stringify({ thrown: String(e) })); });
"""


def js(workflow, node_name):
    wf = json.loads((ROOT / "n8n" / workflow).read_text(encoding="utf-8"))
    return next(n for n in wf["nodes"] if n["name"] == node_name)["parameters"]["jsCode"]


def run(workflow, node_name, input_json=None, nodes=None, input_all=None):
    program = (SHIM.replace("__INPUT__", json.dumps(input_json or {}))
               .replace("__NODES__", json.dumps(nodes or {}))
               .replace("__INPUT_ALL__", json.dumps(input_all or []))
               .replace("__CODE__", js(workflow, node_name)))
    out = subprocess.run(["node", "-"], input=program, capture_output=True, text=True, encoding="utf-8")
    if out.returncode != 0 or not out.stdout.strip():
        raise SystemExit(f"{node_name}: node failed\n{out.stderr}")
    result = json.loads(out.stdout.strip().splitlines()[-1])
    if isinstance(result, dict) and "thrown" in result:
        raise SystemExit(f"{node_name}: threw {result['thrown']}")
    return [r["json"] for r in result]
