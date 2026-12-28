#!/usr/bin/env python3
"""Duo onboarding: one loop. Scan the machine, build the seat roster
from the manifest, serve it, smoke it, and write the report.

No training. No swapping. One command in, one roster out, receipts
for everything. Weight downloads require explicit --yes approval.

Usage:
    python3 onboard.py                 # scan + roster + report (no downloads)
    python3 onboard.py --yes           # also download weights and serve
    python3 onboard.py --json          # machine-readable roster
"""
import argparse
import json
import os
import platform
import subprocess
import sys
import time
import urllib.request
import shutil

MANIFEST_URL = ("https://raw.githubusercontent.com/fiveseven-five/duo/"
                "main/onboarding/roster-manifest.json")
STATE_DIR = os.path.expanduser("~/.duo")


def machine_scan():
    """Step 1: measure the machine. Nothing is claimed that is not checked."""
    info = {
        "platform": platform.platform(),
        "machine": platform.machine(),
        "python": platform.python_version(),
        "apple_silicon": platform.machine() == "arm64" and sys.platform == "darwin",
    }
    try:
        info["chip"] = subprocess.run(
            ["sysctl", "-n", "machdep.cpu.brand_string"],
            capture_output=True, text=True, timeout=10).stdout.strip()
    except Exception:
        info["chip"] = "unknown"
    try:
        info["ram_gb"] = round(int(subprocess.run(
            ["sysctl", "-n", "hw.memsize"],
            capture_output=True, text=True, timeout=10).stdout.strip()) / (1 << 30), 1)
    except Exception:
        info["ram_gb"] = None
    st = os.statvfs("/")
    info["disk_free_gb"] = round((st.f_bavail * st.f_frsize) / (1 << 30), 1)
    try:
        import mlx.core as mx  # type: ignore
        info["mlx"] = getattr(mx, "__version__", "installed")
    except Exception:
        info["mlx"] = None
    try:
        r = subprocess.run(["pgrep", "-f", "oxil-server"],
                           capture_output=True, text=True, timeout=10)
        info["oxil_server_running"] = bool(r.stdout.strip())
    except Exception:
        info["oxil_server_running"] = False
    info["ready_backend"] = bool(info["mlx"]) and info["apple_silicon"]
    return info


def seat_matrix(scan):
    """Step 2: the seat budget. Orch gets at most 60 percent of RAM,
    exec and judge split the rest. Co-residency is wake-on-demand,
    not all-hot: the 64 GB thrash lesson is encoded here."""
    ram = scan.get("ram_gb") or 0
    if ram <= 0:
        return None
    return {
        "orch_max_gb": round(ram * 0.60, 1),
        "exec_max_gb": round(ram * 0.25, 1),
        "judge_max_gb": round(ram * 0.25, 1),
        "wake_on_demand": True,
        "note": "three hot seats on 64 GB unified memory thrash; seats wake, serve, and reap",
    }


def fetch_manifest(scan):
    """Step 3: the curated, versioned roster manifest. Dated, because
    HF moves. Falls back to the bundled copy when offline."""
    bundled = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                           "onboarding", "roster-manifest.json")
    try:
        with urllib.request.urlopen(MANIFEST_URL, timeout=20) as r:
            text = r.read().decode()
        m = json.loads(text)
        m["source"] = "remote"
        return m
    except Exception:
        try:
            with open(bundled) as f:
                m = json.load(f)
            m["source"] = "bundled"
            return m
        except Exception:
            return None


def hf_download(repo, dest_root, yes):
    """Step 4a: weight download. Requires explicit --yes. Enforces the
    standing law: nothing this large moves without the operator saying so."""
    dest = os.path.join(dest_root, repo.replace("/", "_"))
    if os.path.isdir(dest) and os.listdir(dest):
        return {"repo": repo, "path": dest, "downloaded": False, "status": "cached"}
    if not yes:
        return {"repo": repo, "path": dest, "downloaded": False,
                "status": "needs-approval (rerun with --yes)"}
    try:
        from huggingface_hub import snapshot_download  # type: ignore
        path = snapshot_download(repo, local_dir=dest)
        return {"repo": repo, "path": path, "downloaded": True, "status": "downloaded"}
    except Exception as e:
        return {"repo": repo, "path": dest, "downloaded": False,
                "status": f"failed: {e}"}


def oxil_serve(model_dir, dflash_dir, port, log):
    """Step 4b: serve one seat with oxil."""
    cmd = ["nohup", "/Users/willpatterson/tools/oxil-eval/oxil-v0.2.9-macos-arm64/oxil-server",
           "--model-dir", model_dir, "--port", str(port)]
    # NOTE: oxil path is resolved lazily; see resolve_oxil()
    if dflash_dir:
        cmd += ["--dflash-dir", dflash_dir]
    cmd += [">>", log, "2>&1", "<", "/dev/null", "&"]
    subprocess.run(" ".join(cmd), shell=True, capture_output=True, timeout=30)


def resolve_oxil():
    for p in ("/Users/willpatterson/tools/oxil-eval/oxil-v0.2.9-macos-arm64/oxil-server",
              shutil.which("oxil-server") or ""):
        if p and os.path.exists(p):
            return p
    return None


def wait_health(port, tries=40):
    for _ in range(tries):
        time.sleep(10)
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=5) as r:
                return json.load(r)
        except Exception:
            continue
    return None


def smoke(port, model, max_tokens=20):
    body = json.dumps({"model": model,
                       "messages": [{"role": "user", "content": "Say READY and nothing else."}],
                       "max_tokens": max_tokens, "temperature": 0,
                       "chat_template_kwargs": {"enable_thinking": False}}).encode()
    req = urllib.request.Request(f"http://127.0.0.1:{port}/v1/chat/completions",
                                 data=body, headers={"Content-Type": "application/json"})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=120) as r:
        d = json.load(r)
    txt = (d["choices"][0]["message"].get("content") or "").strip()
    return {"reply": txt[:20], "tokens": d["usage"]["completion_tokens"],
            "seconds": round(time.time() - t0, 1),
            "tok_s": round(d["usage"]["completion_tokens"] / max(0.1, time.time() - t0), 1)}


def write_report(scan, matrix, picks, results, out_path):
    lines = ["# Duo onboarding report", "",
             f"Machine: {scan.get('chip')} | {scan.get('ram_gb')} GB unified | "
             f"{scan.get('disk_free_gb')} GB free | MLX {scan.get('mlx')} | "
             f"backend ready: {scan.get('ready_backend')}", ""]
    lines.append("## Seat roster")
    lines.append("| Seat | Model | Mem | Draft | Smoke |")
    lines.append("|---|---|---|---|---|")
    for seat, pick in picks.items():
        m = results.get(seat, {})
        lines.append(f"| {seat} | {pick['repo'].split('/')[-1]} | {pick['mem_gb']} GB | "
                     f"{(pick.get('dflash') or '-').split('/')[-1] if pick.get('dflash') else '-'} | "
                     f"{m.get('smoke', {}).get('reply', 'not served')} |")
    lines.append("")
    lines.append("## Next moves")
    lines.append("- Train or swap: the pass-runner and gate-runner live in duo-internal")
    lines.append("- Re-run anytime: `python3 onboard.py --yes`")
    with open(out_path, "w") as f:
        f.write("\n".join(lines))
    return out_path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--yes", action="store_true", help="approve weight downloads")
    ap.add_argument("--json", action="store_true", help="machine-readable output")
    ap.add_argument("--serve", action="store_true", help="also serve the roster")
    args = ap.parse_args()

    scan = machine_scan()
    matrix = seat_matrix(scan)
    manifest = fetch_manifest(scan)
    if manifest is None:
        print("no manifest available (offline and no bundled copy)", file=sys.stderr)
        sys.exit(2)
    if not scan.get("ready_backend"):
        print("this machine is not a supported target yet (Apple Silicon + MLX required)",
              file=sys.stderr)
        sys.exit(3)

    picks = {}
    for seat, cands in manifest["seats"].items():
        for c in cands:
            if c["mem_gb"] <= matrix[seat.replace("-", "_") + "_max_gb"]:
                picks[seat] = c
                break

    results = {}
    if args.serve:
        oxil = resolve_oxil()
        if oxil is None:
            print("oxil-server not found; install from github.com/fiveseven-five/oxil",
                  file=sys.stderr)
            sys.exit(4)
        ports = {"orch": 8000, "exec": 8910, "judge": 8909}
        dest_root = os.path.join(STATE_DIR, "models")
        os.makedirs(dest_root, exist_ok=True)
        for seat, pick in picks.items():
            dl = hf_download(pick["repo"], dest_root, args.yes)
            dl_dflash = (hf_download(pick["dflash"], dest_root, args.yes)
                         if pick.get("dflash") else None)
            port = ports[seat]
            log = os.path.join(STATE_DIR, f"{seat}.log")
            oxil_serve(dl["path"], dl_dflash["path"] if dl_dflash else None, port, log)
            h = wait_health(port)
            s = smoke(port, pick["repo"].split("/")[-1]) if h else None
            results[seat] = {"health": h, "smoke": s, "download": dl}
    report = {
        "schema": "duo-onboarding-report/1",
        "scan": scan, "matrix": matrix, "picks": picks,
        "results": {k: {kk: vv for kk, vv in v.items() if kk != "health"} for k, v in results.items()},
    }
    out = os.path.join(STATE_DIR, "onboarding-report.md")
    os.makedirs(STATE_DIR, exist_ok=True)
    write_report(scan, matrix, picks, results, out)
    if args.json:
        print(json.dumps(report, indent=1))
    else:
        print(open(out).read())
        print(f"report: {out}")


if __name__ == "__main__":
    main()
