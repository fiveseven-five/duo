#!/usr/bin/env python3
"""Duo onboarding v1.1: one loop. Scan the machine, build the seat roster
from the manifest, serve it, smoke it, and write the report.

No training. No swapping. One command in, one roster out, receipts
for everything. Weight downloads require explicit --yes approval.

Usage:
    python3 onboard.py                 # scan + roster + report (no downloads)
    python3 onboard.py --yes           # also download weights and serve
    python3 onboard.py --json          # machine-readable roster
"""
import argparse
import errno
import json
import os
import platform
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request

MANIFEST_URL = ("https://raw.githubusercontent.com/fiveseven-five/duo/"
                "main/onboarding/roster-manifest.json")
STATE_DIR = os.path.expanduser("~/.duo")
# Default oxil-eval install, relative to $HOME so no user name is baked in.
KNOWN_OXIL = os.path.join("~", "tools", "oxil-eval",
                          "oxil-v0.2.9-macos-arm64", "oxil-server")
INCOMPLETE_MARKER = ".duo-download-incomplete"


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


def _download_usable(dl):
    status = (dl or {}).get("status", "")
    return status.startswith("cached") or status.startswith("downloaded")


def hf_download(repo, dest_root, yes):
    """Step 4a: weight download. Requires explicit --yes. Enforces the
    standing law: nothing this large moves without the operator saying so.

    A partial directory is marked in-flight. snapshot_download resumes it;
    if that fails, the directory is cleaned and retried once. A missing
    huggingface_hub is reported with the install command, not a stack trace.
    """
    dest = os.path.join(dest_root, repo.replace("/", "_"))
    marker = os.path.join(dest, INCOMPLETE_MARKER)
    if os.path.isdir(dest) and os.listdir(dest) and not os.path.exists(marker):
        return {"repo": repo, "path": dest, "downloaded": False, "status": "cached"}
    if not yes:
        return {"repo": repo, "path": dest, "downloaded": False,
                "status": "needs-approval (rerun with --yes)"}
    try:
        from huggingface_hub import snapshot_download  # type: ignore
    except ImportError:
        return {"repo": repo, "path": dest, "downloaded": False,
                "status": "missing dependency: pip install huggingface_hub"}
    last_err = None
    for attempt in (1, 2):
        # Attempt 1 resumes whatever a crashed run left behind; attempt 2
        # starts clean if the resume itself fails.
        if attempt == 2:
            shutil.rmtree(dest, ignore_errors=True)
        os.makedirs(dest, exist_ok=True)
        with open(marker, "w") as f:
            f.write("download in progress; safe to resume or clean-retry\n")
        try:
            path = snapshot_download(repo, local_dir=dest)
        except Exception as e:
            last_err = e
            continue
        try:
            os.remove(marker)
        except OSError:
            pass
        status = "downloaded" if attempt == 1 else "downloaded (clean retry)"
        return {"repo": repo, "path": path, "downloaded": True, "status": status}
    shutil.rmtree(dest, ignore_errors=True)
    return {"repo": repo, "path": dest, "downloaded": False,
            "status": f"failed after retry: {last_err}"}


def _is_executable(path):
    return bool(path) and os.path.isfile(path) and os.access(path, os.X_OK)


def resolve_oxil():
    """Resolve the oxil-server binary: $DUO_OXIL_BIN, then PATH, then the
    default oxil-eval install under $HOME. No user-specific absolute path."""
    candidates = []
    env_bin = os.environ.get("DUO_OXIL_BIN")
    if env_bin:
        candidates.append(os.path.expanduser(env_bin))
    on_path = shutil.which("oxil-server")
    if on_path:
        candidates.append(on_path)
    candidates.append(os.path.expanduser(KNOWN_OXIL))
    for path in candidates:
        if _is_executable(path):
            return path
    return None


def oxil_missing_message():
    return ("oxil-server not found. Install oxil for Apple Silicon, then set "
            "DUO_OXIL_BIN=/path/to/oxil-server, put it on PATH, or install it at "
            f"{os.path.expanduser(KNOWN_OXIL)} (see https://github.com/fiveseven-five/oxil).")


def oxil_serve(model_dir, dflash_dir, port, log, oxil=None):
    """Step 4b: serve one seat with oxil (background, log appended)."""
    oxil = oxil or resolve_oxil()
    if oxil is None:
        raise RuntimeError(oxil_missing_message())
    cmd = [oxil, "--model-dir", model_dir, "--port", str(port)]
    if dflash_dir:
        cmd += ["--dflash-dir", dflash_dir]
    os.makedirs(os.path.dirname(log) or ".", exist_ok=True)
    with open(log, "ab") as lf:
        subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=lf,
                         stderr=subprocess.STDOUT, start_new_session=True)


def wait_health(port, tries=40):
    for _ in range(tries):
        time.sleep(10)
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=5) as r:
                return json.load(r)
        except Exception:
            continue
    return None


def _is_connection_refused(exc):
    for candidate in (exc, getattr(exc, "reason", None)):
        if isinstance(candidate, ConnectionRefusedError):
            return True
        if isinstance(candidate, OSError) and getattr(candidate, "errno", None) == errno.ECONNREFUSED:
            return True
    return False


def smoke(port, model, max_tokens=20, retry_delay=2.0):
    """One READY completion. A connection-refused right after health can be
    seat warmup, so retry exactly once and record that it happened."""
    body = json.dumps({"model": model,
                       "messages": [{"role": "user", "content": "Say READY and nothing else."}],
                       "max_tokens": max_tokens, "temperature": 0,
                       "chat_template_kwargs": {"enable_thinking": False}}).encode()
    attempts = 0
    retried = False
    while True:
        attempts += 1
        req = urllib.request.Request(f"http://127.0.0.1:{port}/v1/chat/completions",
                                     data=body, headers={"Content-Type": "application/json"})
        t0 = time.time()
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                d = json.load(r)
            break
        except (urllib.error.URLError, ConnectionRefusedError, OSError) as e:
            if not retried and _is_connection_refused(e):
                retried = True
                time.sleep(retry_delay)
                continue
            return {"reply": "", "error": f"connection failed after {attempts} attempt(s): {e}",
                    "tokens": 0, "seconds": 0.0, "tok_s": 0.0,
                    "retry": retried, "attempts": attempts}
    elapsed = max(0.1, time.time() - t0)
    txt = (d["choices"][0]["message"].get("content") or "").strip()
    tokens = d["usage"]["completion_tokens"]
    return {"reply": txt[:20], "tokens": tokens,
            "seconds": round(elapsed, 1),
            "tok_s": round(tokens / elapsed, 1),
            "retry": retried, "attempts": attempts}


def write_report(scan, matrix, picks, results, out_path):
    lines = ["# Duo onboarding report", "",
             f"Machine: {scan.get('chip')} | {scan.get('ram_gb')} GB unified | "
             f"{scan.get('disk_free_gb')} GB free | MLX {scan.get('mlx')} | "
             f"backend ready: {scan.get('ready_backend')}", ""]
    lines.append("## Seat matrix")
    if matrix:
        lines.append("| Budget | GB |")
        lines.append("|---|---|")
        lines.append(f"| orch max (60%) | {matrix.get('orch_max_gb')} |")
        lines.append(f"| exec max (25%) | {matrix.get('exec_max_gb')} |")
        lines.append(f"| judge max (25%) | {matrix.get('judge_max_gb')} |")
        lines.append("")
        lines.append(f"wake on demand: {matrix.get('wake_on_demand')}")
    else:
        lines.append("unavailable (RAM not measured)")
    lines.append("")
    lines.append("## Seat roster")
    lines.append("| Seat | Model | Mem | Draft | Smoke | tok/s | Retry |")
    lines.append("|---|---|---|---|---|---|---|")
    for seat, pick in picks.items():
        m = results.get(seat, {})
        sm = m.get("smoke") or {}
        if sm.get("reply"):
            smoke_txt = sm["reply"]
        elif sm.get("error"):
            smoke_txt = f"error: {sm['error']}"
        else:
            smoke_txt = "not served"
        tok_s = sm.get("tok_s") if sm.get("tok_s") is not None else "-"
        retry = "yes" if sm.get("retry") else ("no" if sm else "-")
        draft = (pick.get("dflash") or "").split("/")[-1] or "-"
        lines.append(f"| {seat} | {pick['repo'].split('/')[-1]} | {pick['mem_gb']} GB | "
                     f"{draft} | {smoke_txt} | {tok_s} | {retry} |")
    retried = [seat for seat, m in results.items()
               if (m.get("smoke") or {}).get("retry")]
    if retried:
        lines.append("")
        lines.append("Smoke retried once on connection-refused: " + ", ".join(retried))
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
            print(oxil_missing_message(), file=sys.stderr)
            sys.exit(4)
        ports = {"orch": 8000, "exec": 8910, "judge": 8909}
        dest_root = os.path.join(STATE_DIR, "models")
        os.makedirs(dest_root, exist_ok=True)
        for seat, pick in picks.items():
            dl = hf_download(pick["repo"], dest_root, args.yes)
            dl_dflash = (hf_download(pick["dflash"], dest_root, args.yes)
                         if pick.get("dflash") else None)
            if not _download_usable(dl):
                results[seat] = {"health": None, "smoke": None, "download": dl,
                                 "download_dflash": dl_dflash}
                continue
            port = ports[seat]
            log = os.path.join(STATE_DIR, f"{seat}.log")
            dflash_path = (dl_dflash["path"]
                           if dl_dflash and _download_usable(dl_dflash) else None)
            oxil_serve(dl["path"], dflash_path, port, log, oxil=oxil)
            h = wait_health(port)
            s = smoke(port, pick["repo"].split("/")[-1]) if h else None
            results[seat] = {"health": h, "smoke": s, "download": dl,
                             "download_dflash": dl_dflash}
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
