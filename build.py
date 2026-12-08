#!/usr/bin/env python3
"""Duo builder: chunk a real build into a dependency-gated task DAG.

Usage:
  python3 build.py new <build-name> --goal "..." --intent "..." [--dir ./srcdir]   # scaffold a build
  python3 build.py add <build-name> --from task.json                               # add a task node
  python3 build.py ingest <build-name> [--approve]                                  # validate DAG + copy tasks into queue/
  python3 build.py status <build-name>                                             # DAG status (done/queued/blocked)

Design intent: lets Will (or anyone) prepare builds OFFLINE and feed them to the loop
without an agent in the conversation — the factory intake, in machine form.

A build lives in builds/<name>/ with:
  build.json      {goal, intent, risk_policy, created}
  nodes/*.task    task files (flat key:value; acceptance/sandbox_files single-line JSON)
  manifest.json   node list + dependency edges + approval state

Key rules enforced:
- every node MUST have mechanical acceptance checks (a node without them is rejected at ingest)
- intents are per-node: each node carries the slice of the build's why it serves
- risk_policy default "gate": nodes marked risk:high pause at state/<task>.approved
- DAG cannot have cycles; nodes without deps run first
"""
import json, os, shutil, sys, time

ROOT = os.path.dirname(os.path.abspath(__file__))
BUILDS = os.path.join(ROOT, "builds")
QUEUE = os.path.join(ROOT, "queue")
STATE = os.path.join(ROOT, "state")
os.makedirs(BUILDS, exist_ok=True)


def load_build(name):
    p = os.path.join(BUILDS, name)
    if not os.path.isdir(p):
        sys.exit(f"no such build: {name} (create with: build.py new {name} --goal '...')")
    manifest = json.load(open(os.path.join(p, "manifest.json")))
    meta = json.load(open(os.path.join(p, "build.json")))
    return p, meta, manifest


def save_build(p, meta, manifest):
    json.dump(meta, open(os.path.join(p, "build.json"), "w"), indent=1)
    json.dump(manifest, open(os.path.join(p, "manifest.json"), "w"), indent=1)


def cmd_new(name, goal, intent="", risk_policy="gate", srcdir=None):
    p = os.path.join(BUILDS, name)
    if os.path.exists(p):
        sys.exit(f"build exists: {name}")
    os.makedirs(os.path.join(p, "nodes"), exist_ok=True)
    meta = {"goal": goal, "intent": intent, "risk_policy": risk_policy,
            "created": time.strftime("%Y-%m-%dT%H:%M"), "source_dir": srcdir or ""}
    manifest = {"nodes": {}}
    save_build(p, meta, manifest)
    print(f"build scaffolded: builds/{name}/")
    if srcdir:
        print(f"source dir recorded: {srcdir} (node tasks should reference it in their goal/intent text)")


def cmd_add(name, taskfile):
    p, meta, manifest = load_build(name)
    d = {}
    for raw in open(taskfile).read().splitlines():
        s = raw.strip()
        if not s or s.startswith("#"): continue
        k, _, v = s.partition(":")
        d[k.strip()] = v.strip()
    node = d.get("name") or os.path.basename(taskfile).replace(".task", "")
    if node in manifest["nodes"]:
        sys.exit(f"node already exists: {node}")
    if not d.get("acceptance"):
        sys.exit(f"REFUSED: node '{node}' has no acceptance checks — every node needs mechanical verification")
    if d.get("after") and d["after"] not in manifest["nodes"]:
        sys.exit(f"REFUSED: node '{node}' depends on '{d['after']}' which is not in this build (add it first)")
    shutil.copy(taskfile, os.path.join(p, "nodes", f"{node}.task"))
    manifest["nodes"][node] = {"after": d.get("after", ""), "risk": d.get("risk", "low"), "added": time.strftime("%H:%M")}
    save_build(p, meta, manifest)
    print(f"node added: {node} (after={d.get('after', '-')}, risk={d.get('risk', 'low')})")


def cmd_ingest(name, approve=False):
    p, meta, manifest = load_build(name)
    if not manifest["nodes"]:
        sys.exit("build has no nodes — add task files first")
    # cycle check (topological sort must consume all nodes)
    deps = {n: [v["after"]] if v["after"] else [] for n, v in manifest["nodes"].items()}
    order, ready = [], [n for n in deps if not deps[n]]
    seen = set()
    while ready:
        n = ready.pop()
        if n in seen: continue
        seen.add(n); order.append(n)
        for m, dv in deps.items():
            if n in dv: dv.remove(n)
            if not dv and m not in seen: ready.append(m)
    if len(order) != len(deps):
        cycle = [n for n in deps if n not in seen]
        sys.exit(f"REFUSED: dependency cycle among {cycle}")
    # acceptance validation (reuse teamloop's gate)
    import teamloop as tl
    bad = []
    for node in manifest["nodes"]:
        d = tl.parse_task_file(os.path.join(p, "nodes", f"{node}.task"), node)
        if not d.get("acceptance"):
            bad.append(f"{node}: no acceptance")
        elif not isinstance(d["acceptance"], list):
            bad.append(f"{node}: acceptance is not a JSON list")
    if bad:
        sys.exit("REFUSED — mechanical gate: " + "; ".join(bad))
    if not approve:
        print(f"DAG valid: {len(order)} nodes, topological order = {' -> '.join(order)}")
        print("review the DAG, then run with --approve to push into the live queue")
        return
    # push: copy nodes into queue/ with a build tag; intent inherited from build unless node has its own
    os.makedirs(STATE, exist_ok=True)
    pushed = []
    for node in order:
        d = tl.parse_task_file(os.path.join(p, "nodes", f"{node}.task"), node)
        if not d.get("intent"):
            d["intent"] = f"[{name}] " + (meta.get("intent") or meta["goal"])
        # write the enriched task into queue/
        lines = [f"# build:{name} node:{node}"]
        for k, v in d.items():
            if k == "name": continue
            if isinstance(v, (list, dict)):
                lines.append(f"{k}: {json.dumps(v)}")
            else:
                lines.append(f"{k}: {v}")
        open(os.path.join(QUEUE, f"{node}.task"), "w").write("\n".join(lines) + "\n")
        manifest["nodes"][node]["queued"] = True
        pushed.append(node)
    save_build(p, meta, manifest)
    print(f"INGESTED {len(pushed)} nodes into queue/: {', '.join(pushed)}")
    print("the loop picks them up on its next cycle (deps gate execution order)")


def cmd_status(name):
    p, meta, manifest = load_build(name)
    print(f"build: {name} — {meta['goal'][:70]}")
    for node, info in sorted(manifest["nodes"].items(), key=lambda kv: kv[1].get("after", "")):
        done = os.path.exists(os.path.join(STATE, f"{node}.done"))
        queued = info.get("queued", False)
        blocked_by = info.get("after", "")
        status = "DONE" if done else ("queued" if queued else "staged")
        if blocked_by and not done:
            dep_done = os.path.exists(os.path.join(STATE, f"{blocked_by}.done"))
            status += f" (after {blocked_by}: {'done' if dep_done else 'pending'})"
        print(f"  {node:28s} {status:10s} risk={info.get('risk','low')}")


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    n = sub.add_parser("new"); n.add_argument("name"); n.add_argument("--goal", required=True); n.add_argument("--intent", default=""); n.add_argument("--dir", default="")
    a = sub.add_parser("add"); a.add_argument("name"); a.add_argument("--from", dest="taskfile", required=True)
    i = sub.add_parser("ingest"); i.add_argument("name"); i.add_argument("--approve", action="store_true")
    s = sub.add_parser("status"); s.add_argument("name")
    args = ap.parse_args()
    if args.cmd == "new": cmd_new(args.name, args.goal, args.intent, srcdir=args.dir)
    elif args.cmd == "add": cmd_add(args.name, args.taskfile)
    elif args.cmd == "ingest": cmd_ingest(args.name, approve=args.approve)
    elif args.cmd == "status": cmd_status(args.name)
