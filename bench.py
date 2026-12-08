#!/usr/bin/env python3
"""Regression battery: fixed benchmark tasks, scored on identical rubrics across runs.

Usage: python3 bench.py           # run all bench tasks, write state/bench-<ts>.json
       python3 bench.py --compare # compare latest two bench results
"""
import json, os, sys, time

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
import teamloop as tl

BENCH_TASKS = [
    {
        "name": "bench_csv_stats",
        "tag": "coding",
        "goal": "Create sales.csv with 5 rows (columns: item,qty,price) inside the sandbox, then compute total revenue with awk or python and write it to total.txt.",
        "rubric": "Correctness of the computed total; file created; value matches the data; minimal commands.",
        "sandbox_files": [],
        "assert": [{"type": "file_exists", "value": "total.txt"}],
    },
    {
        "name": "bench_text_pipeline",
        "tag": "coding",
        "goal": "Write a short 3-line note.txt, then use grep/wc to count its lines into lines.txt. No python.",
        "rubric": "Correct line count (3); files exist; used shell tools not python.",
        "sandbox_files": [],
        "assert": [{"type": "file_exists", "value": "lines.txt"}],
    },
    {
        "name": "bench_json_edit",
        "tag": "analysis",
        "goal": "Given config.json in the sandbox, change the value of \"mode\" from \"slow\" to \"fast\" and save in place. Then print the changed file.",
        "rubric": "Only the mode value changed; JSON still valid; file saved in place.",
        "sandbox_files": [{"name": "config.json", "content": '{"name": "svc", "mode": "slow", "retries": 3}\n'}],
        "assert": [{"type": "file_exists", "value": "config.json"}],
    },
]

def run_bench():
    results = []
    for t in BENCH_TASKS:
        # clean sandbox for determinism
        os.system(f"rm -rf {tl.SANDBOX}/{t['name']}")
        t0 = time.time()
        out = tl.run_task(t, bench=True)
        out["secs"] = round(time.time() - t0, 1)
        results.append(out)
        print(f"[bench] {t['name']}: {out.get('verdict')} ({out.get('secs')}s)")
    # mechanical asserts on top of orchestrator verdicts
    for t, r in zip(BENCH_TASKS, results):
        box = os.path.join(tl.SANDBOX, t["name"])
        for a in t.get("assert", []):
            if a["type"] == "file_exists":
                r["assert_ok"] = os.path.exists(os.path.join(box, a["value"]))
    snap = {"when": time.strftime("%Y-%m-%dT%H:%M"), "results": results}
    path = os.path.join(tl.STATE, f"bench-{time.strftime('%Y%m%d-%H%M%S')}.json")
    json.dump(snap, open(path, "w"), indent=1)
    print("bench snapshot:", path)
    return path

def compare():
    import glob
    snaps = sorted(glob.glob(os.path.join(tl.STATE, "bench-*.json")))
    if len(snaps) < 2:
        print("need >=2 bench snapshots to compare; have", len(snaps))
        return
    a, b = json.load(open(snaps[-2])), json.load(open(snaps[-1]))
    print(f"comparing {os.path.basename(snaps[-2])} -> {os.path.basename(snaps[-1])}")
    for ra, rb in zip(a["results"], b["results"]):
        name = ra["task"]
        sa = sum(ra.get("scores", {}).values()) if ra.get("scores") else -1
        sb = sum(rb.get("scores", {}).values()) if rb.get("scores") else -1
        ta, tb = ra.get("secs"), rb.get("secs")
        d = "IMPROVED" if sb > sa else ("REGRESSED" if sb < sa else "same")
        print(f"  {name:22s} score {sa}->{sb} ({d}), {ta}s -> {tb}s")

if __name__ == "__main__":
    if "--compare" in sys.argv:
        compare()
    else:
        run_bench()
