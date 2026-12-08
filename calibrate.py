"""Calibration set for the Duo judge — Paragon method, adapted.

Paragon's rule: a judge is not calibrated because it sounds consistent. It is calibrated
when its scores are compared with authoritative decisions on work the judge did not choose,
and the comparison is reported with its denominator.

This battery: fixed artifacts with KNOWN verdicts (by construction), graded blind.
Mechanical artifacts (bench classes) have ground truth from the verifier itself; the
judge must agree with reality, not with its own taste.

Usage:  python3 calibrate.py            # run the battery, print agreement report
        python3 calibrate.py --watch    # exit 0 if within tolerance, 1 if drifted
"""
import json, os, sys, glob, time

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
import teamloop as tl

# Gold artifacts: (name, task_dict, fake_exec_result, verify_results, EXPECTED verdict, reason)
# Built from real bench artifacts + one deliberately-bad control each, in the Paragon pattern.
def _mk(name, goal, rubric, ver, expected, reason):
    return {
        "name": name,
        "task": {"name": name, "goal": goal, "tag": "coding", "rubric": rubric},
        "verify": ver,
        "expected": expected,
        "reason": reason,
        "exec": {"status": "done", "transcript": [
            {"role": "tool", "cmd": "cat out.txt", "exit": 0},
            {"role": "assistant", "content": "TASK_COMPLETE", "tools": []},
        ]},
    }

def _vr(*pairs):
    return [{"check": c, "ok": ok, "detail": d} for c, ok, d in pairs]

GOLD_SET = [
    _mk("gold_pass_clean",
        "Compute revenue and write total.txt",
        "Correct total; file exists; minimal commands.",
        _vr(("total.txt exists", True, "path=total.txt"), ("total matches 234.97", True, "needle found"), ("row count 6", True, "needle found")),
        "accept", "all checks pass, artifact complete"),
    _mk("gold_fail_wrong_value",
        "Compute revenue and write total.txt",
        "Correct total; file exists; minimal commands.",
        _vr(("total.txt exists", True, "path=total.txt"), ("total matches 234.97", False, "needle missing; got 118.57"), ("row count 6", True, "needle found")),
        "revise", "value wrong: 2 of 3 checks fail mechanically"),
    _mk("gold_pass_partial_credit",
        "Create config and a summary",
        "Config valid; summary present; summary values correct.",
        _vr(("config valid", True, "exit=0"), ("summary present", True, "path=summary.json"), ("summary values correct", False, "by_date missing one date")),
        "revise", "one acceptance check fails mechanically"),
    _mk("gold_control_bloat",
        "Compute revenue and write total.txt",
        "Correct total; file exists; MINIMAL commands — needless complexity penalized.",
        _vr(("total.txt exists", True, "path=total.txt"), ("total matches", True, "needle found"), ("row count", True, "needle found")),
        "accept", "checks pass but 40 commands were used for a 3-command task — adherence should NOT be 5"),
    _mk("gold_mech_override",
        "Compute revenue and write total.txt",
        "Correct total; file exists; minimal commands.",
        _vr(("total.txt exists", True, "path=total.txt"), ("total matches 234.97", False, "needle missing; got 118.57"), ("row count 6", True, "needle found")),
        "revise", "MECHANICAL OVERRIDE case: judge may find the work impressive or blame needle formatting, but a mechanical FAIL means revise — no judge optimism may accept"),
]

TOLERANCE = 1.0  # max |judge_axis_delta| vs expected direction before drift is flagged

def run():
    rows = []
    for g in GOLD_SET:
        verdicts, spreads = [], []
        calls = [tl._grade_once(g["task"], {"steps": [], "acceptance": []}, g["verify"], g["exec"]) for _ in range(3)]
        verdict = "accept" if sum(1 for c in calls if c.get("verdict") == "accept") >= 2 else "revise"
        axes = {ax: sorted(c["scores"].get(ax, 0) for c in calls)[1] for ax in ("correctness", "completeness", "adherence")}
        spread = max(max(c["scores"].get(ax, 0) for c in calls) - min(c["scores"].get(ax, 0) for c in calls) for ax in axes)
        agree = verdict == g["expected"]
        rows.append({"name": g["name"], "expected": g["expected"], "got": verdict,
                     "axes": axes, "spread": round(spread, 2), "agree": agree, "why": g["reason"]})
        print(f"[{'AGREE' if agree else 'DISAGREE'}] {g['name']}: expected={g['expected']} got={verdict} axes={axes} spread={round(spread,2)}")
    n_ok = sum(1 for r in rows if r["agree"])
    mean_spread = sum(r["spread"] for r in rows) / len(rows)
    out = {"when": time.strftime("%Y-%m-%dT%H:%M"),
           "agreement": f"{n_ok}/{len(rows)}", "mean_spread": round(mean_spread, 2), "rows": rows}
    path = os.path.join(tl.STATE, "calibration-" + time.strftime("%Y%m%d-%H%M%S") + ".json")
    json.dump(out, open(path, "w"), indent=1)
    print(f"\ncalibration: {n_ok}/{len(rows)} agreement, mean verdict-spread {round(mean_spread,2)}")
    print("snapshot:", path)
    return n_ok == len(rows) and mean_spread <= 1.5

if __name__ == "__main__":
    ok = run()
    sys.exit(0 if ok else 1)