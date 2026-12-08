#!/usr/bin/env python3
"""TEAMLOOP dashboard — zero-dependency local UI (python3 stdlib only).

Serves a live view of the factory: queue state, per-task verdicts, execution timings,
calibration status, and the ledger tail. Read-only: the dashboard NEVER mutates loop
state (no run controls — run.sh owns the lock and the cron owns the schedule).

Usage:  python3 dashboard.py [port]      # default 8091, loopback only
"""
import json, os, socket, sys, time, glob
from http.server import HTTPServer, BaseHTTPRequestHandler
from datetime import datetime

ROOT = os.path.dirname(os.path.abspath(__file__))
STATE = os.path.join(ROOT, "state")
QUEUE = os.path.join(ROOT, "queue")
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8091

def _read_ledger(limit=500):
    path = os.path.join(STATE, "ledger.jsonl")
    if not os.path.exists(path):
        return []
    rows = []
    with open(path) as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    rows.append(json.loads(line))
                except Exception:
                    pass
    return rows[-limit:]

def _task_view():
    rows = _read_ledger(2000)
    by = {}
    for r in rows:
        by.setdefault(r.get("task", "?"), []).append(r)
    tasks = []
    for name, evs in sorted(by.items()):
        last = evs[-1]
        execs = [e for e in evs if e.get("event") == "execute"]
        reviews = [e for e in evs if e.get("event") == "review"]
        accept = any(e.get("event") in ("review",) and e.get("verdict") == "accept" for e in evs)
        parked = any(e.get("event") == "parked" for e in evs)
        scores = next((e.get("scores") for e in reversed(reviews) if e.get("scores")), None)
        secs = sum(e.get("secs", 0) for e in execs)
        tasks.append({
            "name": name,
            "state": "accept" if (accept and os.path.exists(os.path.join(STATE, f"{name}.done"))) else
                     ("parked" if parked else "queued/running"),
            "scores": scores,
            "executions": len(execs),
            "gpu_seconds": round(secs, 1),
            "last_event": last.get("event"),
            "last_ts": last.get("ts"),
            "intent_check": next((e.get("intent_check") for e in reversed(reviews) if e.get("intent_check")), None),
        })
    return tasks

def _queue_view():
    q = [f[:-5] for f in sorted(os.listdir(QUEUE)) if f.endswith(".task")]
    done = {f[:-5] for f in os.listdir(STATE) if f.endswith(".done")}
    return [{"task": t, "status": "done" if t in done else "open"} for t in q]

def _html(data):
    tasks = data["tasks"]
    rows = ""
    for t in tasks:
        sc = t.get("scores") or {}
        color = {"accept": "#1a7f37", "parked": "#b42318"}.get(t["state"], "#666")
        rows += (f"<tr><td>{t['name']}</td>"
                 f"<td style='color:{color};font-weight:600'>{t['state']}</td>"
                 f"<td>{sc.get('correctness','–')}/{sc.get('completeness','–')}/{sc.get('adherence','–')}</td>"
                 f"<td>{t['executions']}</td><td>{t['gpu_seconds']}s</td>"
                 f"<td style='max-width:420px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap'>{t.get('intent_check') or ''}</td></tr>")
    qrows = "".join(f"<tr><td>{q['task']}</td><td>{q['status']}</td></tr>" for q in data["queue"])
    cal = data["calibration"]
    return f"""<!doctype html><html><head><meta charset="utf-8"><title>TEAMLOOP</title>
<style>
body{{font:14px -apple-system,'Helvetica Neue',sans-serif;margin:24px;color:#1a1a1a;background:#faf9f7}}
h1{{font-size:18px;margin-bottom:2px}} .sub{{color:#888;margin-bottom:18px;font-size:12px}}
table{{border-collapse:collapse;width:100%;margin-bottom:28px;background:#fff;border:1px solid #e5e2dd;border-radius:6px}}
th,td{{text-align:left;padding:7px 10px;border-bottom:1px solid #f0ede8;vertical-align:top}}
th{{font-size:11px;text-transform:uppercase;letter-spacing:.04em;color:#999;background:#f6f4f1}}
.kpi{{display:inline-block;margin-right:28px}} .kpi b{{font-size:22px;display:block}}
.live{{color:#1a7f37}} .idle{{color:#999}}
</style></head><body>
<h1>TEAMLOOP <span class="{'live' if data['running'] else 'idle'}">●</span></h1>
<div class="sub">duo factory — {data['now']} — {data['n_done']} done / {data['n_open']} open — ledger {data['n_events']} events</div>
<div>
 <span class="kpi"><b>{data['n_done']}</b>tasks done</span>
 <span class="kpi"><b>{data['gpu_total']}s</b>GPU time (last 2k events)</span>
 <span class="kpi"><b>{cal.get('agreement','–')}</b>last calibration</span>
 <span class="kpi"><b>{cal.get('mean_spread','–')}</b>mean spread</span>
</div>
<table><tr><th>task</th><th>state</th><th>C/Comp/A</th><th>runs</th><th>gpu s</th><th>intent check</th></tr>{rows}</table>
<table><tr><th>queue</th><th>status</th></tr>{qrows}</table>
</body></html>"""

class H(BaseHTTPRequestHandler):
    def do_GET(self):
        data = {
            "now": datetime.now().strftime("%H:%M:%S"),
            "tasks": _task_view(),
            "queue": _queue_view(),
            "n_events": len(_read_ledger(100000)),
            "calibration": _last_calibration(),
            "running": _is_running(),
        }
        data["n_done"] = sum(1 for q in data["queue"] if q["status"] == "done")
        data["n_open"] = sum(1 for q in data["queue"] if q["status"] == "open")
        data["gpu_total"] = round(sum(t["gpu_seconds"] for t in data["tasks"]), 1)
        body = _html(data).encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
    def log_message(self, *a):  # silence request logging
        pass

def _last_calibration():
    snaps = sorted(glob.glob(os.path.join(STATE, "calibration-*.json")))
    if not snaps:
        return {}
    try:
        d = json.load(open(snaps[-1]))
        return {"agreement": d.get("agreement"), "mean_spread": d.get("mean_spread")}
    except Exception:
        return {}

def _is_running():
    out = os.popen("pgrep -fl 'teamloop.py cycle' 2>/dev/null").read()
    return bool(out.strip())

if __name__ == "__main__":
    srv = HTTPServer(("127.0.0.1", PORT), H)
    print(f"TEAMLOOP dashboard: http://127.0.0.1:{PORT} (read-only, loopback only)")
    srv.serve_forever()
