#!/usr/bin/env python3
"""duo-mcp — expose the TEAMLOOP factory over MCP so any agent can use it.

Safety invariants (never violated):
  - The loop's existing gates ARE the boundary: submitted tasks go through
    parse → wrong_task_gate → spec_gate exactly like operator tasks.
  - risk:high submissions park at awaiting_approval; a remote agent can NEVER
    approve its own high-risk spec.
  - The lockf single-instance lock is respected for GPU-heavy operations; this
    server NEVER runs cycle/bench concurrently with the cron.
  - No exposure of run_task internals, sandbox paths, or approve-file writing.

Run:  python3 duo_mcp.py            # stdio transport
Register in an MCP client with command: python3, args: [path/to/duo_mcp.py]
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

from mcp.server import MCPServer

import teamloop as tl

server = MCPServer(
    name="duo",
    title="DUO — two-model local software factory",
    description=("Read-only insight into the loop plus gated task submission. "
                 "Existing gates are the boundary; human approval for high risk."),
    version="0.1.0",
)


def duo_status() -> str:
    queue = tl.queue_tasks()
    open_names = [t["name"] for t in queue]
    done = [f[:-5] for f in os.listdir(tl.STATE) if f.endswith(".done")]
    cal = {}
    cal_files = sorted(
        f for f in os.listdir(tl.STATE)
        if f.startswith("calibration-") and f.endswith(".json"))
    if cal_files:
        c = json.load(open(os.path.join(tl.STATE, cal_files[-1])))
        cal = {"agreement": c.get("agreement"), "mean_spread": c.get("mean_spread"),
               "when": c.get("when")}
    bench = {}
    bench_files = sorted(
        f for f in os.listdir(tl.STATE)
        if f.startswith("bench-") and f.endswith(".json"))
    if bench_files:
        b = json.load(open(os.path.join(tl.STATE, bench_files[-1])))
        bench = {"when": b.get("when"),
                 "results": [{"task": r["task"], "verdict": r["verdict"],
                              "secs": r.get("secs")} for r in b.get("results", [])]}
    return json.dumps({
        "queued_tasks": open_names,
        "done_tasks": sorted(done),
        "calibration": cal,
        "last_bench": bench,
        "note": "GPU-heavy ops (cycle/bench) are operator-cron owned; this server "
                "reports state and accepts task submissions only.",
    }, indent=1)


def duo_submit_task(name: str, goal: str, intent: str, rubric: str,
                    acceptance: list) -> str:
    # validation BEFORE anything touches disk
    if not name or not name.replace("_", "").isalnum():
        return json.dumps({"error": "task name must be alphanumeric/underscore"})
    if len(name) > 64:
        return json.dumps({"error": "task name too long (max 64 chars)"})
    if len(goal) < 20:
        return json.dumps({"error": "goal too short to be meaningful (min 20 chars)"})
    if len(goal) > 4000:
        return json.dumps({"error": "goal too long (max 4000 chars) — split into tasks"})
    if not acceptance or not isinstance(acceptance, list):
        return json.dumps({"error": "acceptance required (mechanically checkable)"})
    for i, a in enumerate(acceptance):
        if a.get("type") not in ("exit_zero", "output_contains", "file_exists",
                                 "property", "seeded_content"):
            return json.dumps({"error": f"acceptance {i}: bad type {a.get('type')!r}"})
        if not a.get("check"):
            return json.dumps({"error": f"acceptance {i}: missing check description"})
    path = os.path.join(tl.QUEUE, f"{name}.task")
    if os.path.exists(path):
        return json.dumps({"error": f"task '{name}' already queued/done"})
    if os.path.exists(os.path.join(tl.STATE, f"{name}.done")):
        return json.dumps({"error": f"task '{name}' is already done"})
    # risk: medium (never high from remote — high must come from the operator)
    body = (f"# {name} (submitted via duo-mcp)\n"
            f"goal: {goal}\nintent: {intent}\ntag: coding\n"
            f"rubric: {rubric}\nrisk: medium\n"
            f"acceptance: {json.dumps(acceptance, separators=(',', ':'))}\n")
    with open(path, "w") as fh:
        fh.write(body)
    # validate it parses + gates the same way operator tasks do
    task = tl.parse_task_file(path, name)
    spec, how = tl._preauth_spec(task)
    ok, reasons = (True, []) if spec is not None else (False, ["preauth failed — "
                                                            "will retry on cycle"])
    tl.ledger({"event": "mcp_submit", "task": name,
               "accepted": True, "spec_preauth_ok": spec is not None})
    return json.dumps({"queued": name, "gates_pass": ok, "gate_reasons": reasons,
                       "note": "runs on the next cycle (operator cron or approved run)",
                       "risk": "medium (remote submissions capped at medium)"})


def duo_watch_task(name: str) -> str:
    rows = []
    path = os.path.join(tl.STATE, "ledger.jsonl")
    for line in open(path):
        try:
            r = json.loads(line)
        except Exception:
            continue
        if r.get("task") == name:
            rows.append(r)
    if not rows:
        return json.dumps({"error": f"no ledger events for task '{name}'"})
    return json.dumps({"task": name, "events": rows[-40:]}, indent=1, default=str)


def duo_report() -> str:
    tl.cmd_report()
    return open(os.path.join(tl.STATE, "report.md")).read()




server.add_tool(duo_status, name="duo_status",
                description="Factory status: queue state, gate health, last bench + calibration.")
server.add_tool(duo_submit_task, name="duo_submit_task",
                description="Submit a task to the factory: validated behind ALL gates; risk capped at medium for remote submissions; high risk requires the operator.")
server.add_tool(duo_watch_task, name="duo_watch_task",
                description="Stream a task's full lifecycle from the ledger: spec, execute turns, verify, review, verdict.")
server.add_tool(duo_report, name="duo_report",
                description="Render the full factory report (per-task verdicts, timings).")

if __name__ == "__main__":
    import anyio
    anyio.run(server.run_stdio_async)
