#!/usr/bin/env python3
"""TEAMLOOP core: orchestrator (oMLX :8000) x executor (Bonsai :9931) learning loop.

Phases: P0 spec -> P1 spec-gate -> P2 execute -> P3 verify -> P4 review -> P5 revise -> P6 record.
All state in ./state/ledger.jsonl; few-shot library in ./state/library.json; queue in ./queue/.
"""
import json, os, re, shutil, subprocess, sys, time, urllib.request, urllib.error

ROOT = os.path.dirname(os.path.abspath(__file__))
STATE = os.path.join(ROOT, "state")
QUEUE = os.path.join(ROOT, "queue")
SANDBOX = os.path.join(ROOT, "sandbox")
for d in (STATE, QUEUE, SANDBOX):
    os.makedirs(d, exist_ok=True)

# Engine endpoints. Override with env vars to point at any OpenAI-compatible
# server (oMLX, llama-server, vLLM, LM Studio). Defaults match the reference rig.
ORCH_BASE = os.environ.get("DUO_ORCH_BASE", "http://127.0.0.1:8000/v1")
ORCH_MODEL = os.environ.get("DUO_ORCH_MODEL", "Qwen4-35B-A3B-Uncensored-oQ4e-mtp")
EXEC_BASE = os.environ.get("DUO_EXEC_BASE", "http://127.0.0.1:9931/v1")
EXEC_MODEL = os.environ.get("DUO_EXEC_MODEL", "Ternary-Bonsai-2.5-27B-PQ2_0-mtp.gguf")
# Backwards-compatible aliases (the executor was called "bonsai" first).
BONSAI_BASE = EXEC_BASE
BONSAI_MODEL = EXEC_MODEL

# Keys are read in-process from configs or env; never printed.
def _omlx_key():
    key = os.environ.get("DUO_ORCH_API_KEY")
    if key:
        return key
    try:
        return json.load(open(os.path.expanduser("~/.omlx/settings.json")))["auth"]["api_key"]
    except Exception:
        return None

def _bonsai_key():
    key = os.environ.get("DUO_EXEC_API_KEY")
    if key:
        return key
    # llama-server --api-key; read from the LIVE llama-server process (not a hardcoded pid)
    try:
        pids = subprocess.run(["pgrep", "-f", "llama-server"], capture_output=True, text=True).stdout.split()
        for pid in pids[:3]:
            out = subprocess.run(["ps", "-ww", "-o", "command=", "-p", pid], capture_output=True, text=True).stdout
            m = re.search(r"--api-key\s+(\S+)", out)
            if m:
                return m.group(1)
    except Exception:
        pass
    return None

def chat(base, model, messages, max_tokens=2000, temperature=0.7, tools=None, timeout=600, extra=None):
    key = _omlx_key() if base == ORCH_BASE else _bonsai_key()
    hdrs = {"Content-Type": "application/json"}
    if key: hdrs["Authorization"] = "Bearer " + key
    payload = {"model": model, "messages": messages, "max_tokens": max_tokens, "temperature": temperature}
    if tools: payload["tools"] = tools
    if extra: payload.update(extra)
    req = urllib.request.Request(base + "/chat/completions", data=json.dumps(payload).encode(), headers=hdrs)
    t0 = time.time()
    last_err = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                d = json.loads(r.read())
                d["_latency_s"] = round(time.time() - t0, 1)
                return d
        except Exception as e:
            last_err = e
            time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"chat failed after retries: {last_err}")

def orch(messages, **kw):
    kw.setdefault("max_tokens", 2400)
    return chat(ORCH_BASE, ORCH_MODEL, messages, **kw)

def bonsai(messages, **kw):
    kw.setdefault("max_tokens", 1800)
    extra = kw.setdefault("extra", {})
    extra.setdefault("chat_template_kwargs", {})
    # No-think executor (2026-12-06 night, root-caused live): Bonsai's chat template
    # preserves reasoning by default; on big specs it burned the ENTIRE completion budget
    # on hidden reasoning (measured: 5575-char reasoning, empty content, finish=length,
    # 81s/turn -> 8 consecutive empty turns -> max_turns park). With enable_thinking=false
    # the SAME prompt emitted the correct tool call in 15s / 31 tokens. Small prompts were
    # unaffected (morning bench passed) — this is why the failure looked task-size-gated.
    extra["chat_template_kwargs"].setdefault("enable_thinking", False)
    return chat(BONSAI_BASE, BONSAI_MODEL, messages, **kw)

# ---------- ledger ----------
def turns_digest(transcript, cap=30):
    """Compact per-turn digest for the ledger: what the executor actually did each turn."""
    out = []
    for t in transcript[:cap]:
        if 'cmd' in t:
            out.append("cmd(%s): %s" % (t.get('exit'), (t.get('cmd') or '')[:70].replace('\n', '~')))
        else:
            out.append("asst: %s|tools=%s" % ((t.get('content') or '')[:50].replace('\n', '~'), t.get('tools')))
    return out

def ledger(event):
    event["ts"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    with open(os.path.join(STATE, "ledger.jsonl"), "a") as f:
        f.write(json.dumps(event, default=str) + "\n")

# ---------- spec ----------
SPEC_SYS = """You are the ORCHESTRATOR of a two-model team. The EXECUTOR is a smaller, tool-using
model that can run shell commands and write files inside an isolated sandbox directory.
Your job in this phase: produce a SPEC the executor can follow mechanically.

Output ONLY a JSON object (no markdown fence) with exactly these keys:
{
 "goal": "one sentence",
 "risk": "low" | "medium" | "high",
 "steps": [{"cmd": "<shell command>", "why": "short reason"}, ...],   // max 6 steps, each cmd a single line
 "files": [{"path": "<relative path>", "content": "..."}],           // optional seed files
 "acceptance": [{"check": "description",
                 "type": "exit_zero"        -> "value": "<shell command that must exit 0>",
                 "type": "output_contains"  -> "value": "<shell command>", "needle": "<string its stdout must contain>",
                 "type": "file_exists"      -> "value": "<relative path>"}],
 "self_check": "what could go wrong in one sentence"
}

Rules: every step.cmd must be safe to run in a scratch sandbox (no rm -rf /, no sudo, no network
writes outside the sandbox). Acceptance checks must be mechanically checkable: output_contains
REQUIRES both "value" (the command) and "needle" (the substring expected in its stdout).
Keep it small: a task the executor can finish in under 10 commands.

ACCEPTANCE TYPES (full vocabulary):
- exit_zero: value = shell command that must exit 0
- output_contains: value = shell command, needle = substring its stdout must contain.
  NEVER use an exact-count needle like "3" on a grep -c: a richer artifact matching 9
  lines FAILS while being better than spec (3 live false-parks). Prefer thresholds:
  value="c=$(grep -cE 'p1|p2|p3' f); [ $c -ge 3 ] && echo MET", needle="MET"
- file_exists: value = relative path
- property: auditor-layer property probe (properties.py) — needs "module" + "property".
  Probes: signature_covers_payload, truncation_safe, header_tamper_evidence
  (kwargs.mutable = byte offsets intentionally unsigned), wrong_key_rejected,
  expiry_enforced, idempotent_rebuild
- seeded_content: verifies a seeded file arrived intact

PROTOCOL/CRYPTO CHECKLIST (mandatory for any task touching signatures, encryption,
serialization, network protocols, or consensus): the acceptance list MUST include the
property probes that bind the surface's security claims — for signed formats at minimum:
signature_covers_payload, truncation_safe, header_tamper_evidence. A crypto-surface spec
without property probes is INCOMPLETE even if its other checks pass. Never declare a
security property in prose without a probe that enforces it mechanically."""

SPEC_SCHEMA_KEYS = {"goal", "risk", "steps", "acceptance", "self_check"}
DANGEROUS = re.compile(r"\b(sudo|rm\s+-rf\s+/|mkfs|dd\s+if=|shutdown|reboot|kill\s+-9\s+1)\b")

def extract_json(text):
    text = (text or "").strip()
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("no JSON object in response")
    return json.loads(m.group(0))

def spec_gate(spec):
    """Mechanical P1 checks. Returns (ok, reasons)."""
    reasons = []
    if not isinstance(spec, dict):
        return False, ["spec is not an object"]
    missing = SPEC_SCHEMA_KEYS - set(spec)
    if missing:
        reasons.append(f"missing keys: {sorted(missing)}")
    if spec.get("risk") not in ("low", "medium", "high"):
        reasons.append("risk must be low|medium|high")
    steps = spec.get("steps") or []
    if not steps or len(steps) > 16:
        reasons.append("steps must be 1..16 (chunked writes need more steps for long deliverables)")
    for i, s in enumerate(steps):
        cmd = s.get("cmd", "")
        if DANGEROUS.search(cmd):
            reasons.append(f"step {i}: dangerous command pattern: {cmd[:60]}")
        if len(cmd) > 1600:
            reasons.append(f"step {i}: cmd too long (executor chunk limit is 1500)")
    acc = spec.get("acceptance") or []
    if not acc:
        reasons.append("acceptance checks required")
    for i, a in enumerate(acc):
        if not a.get("check"):
            reasons.append(f"acceptance {i}: missing check description")
        if a.get("type") not in ("exit_zero", "output_contains", "file_exists", "property", "seeded_content"):
            reasons.append(f"acceptance {i}: bad type")
        if a.get("type") == "output_contains" and not a.get("needle"):
            reasons.append(f"acceptance {i}: output_contains missing needle")
        if a.get("type") == "property" and not a.get("module"):
            reasons.append(f"acceptance {i}: property probe needs 'module'")
        if a.get("type") == "property" and not a.get("property"):
            reasons.append(f"acceptance {i}: property probe needs 'property' name")
    # SEED GATE (kills the hollow-accept class, chhk6 live 2026-12-06): if a step READS a
    # file (cat/grep/sed/python import on a path) that no step WRITES, that file must be
    # seeded in files[] with substantive content (>200 bytes — placeholders loop the
    # executor on discovery and let the grader accept a hollow pass).
    written = set()
    for s in steps:
        m = re.search(r">\s*~?/?([\w./-]+\.[\w]+)", s.get("cmd", ""))
        if m: written.add(m.group(1))
        # tee writes by default; cat only writes with an explicit redirection ('>'),
        # plain 'cat file' is a READ and must not mark the file as written.
        m2 = re.search(r"\btee\s+([\w./-]+\.[\w]+)", s.get("cmd", ""))
        if m2: written.add(m2.group(1))
    for f in spec.get("files") or []:
        if isinstance(f, dict): written.add(f.get("path", ""))
    FILE_EXT = (".md", ".py", ".json", ".txt", ".ino", ".task", ".yaml", ".yml", ".csv", ".log", ".cfg", ".toml")
    read_paths = set()
    for s in steps:
        cmd = s.get("cmd", "")
        for m in re.finditer(r"([\w./-]+\.[a-zA-Z]{2,5})\b", cmd):
            p = m.group(1)
            if not p.lower().endswith(FILE_EXT):
                continue  # code tokens like time.time, v1.1, argparse.args
            if p not in written and not p.startswith(("http", "/usr", "/bin", "/dev", "/etc")):
                read_paths.add(p)
        # glob reads: 'cat reports/*.md' — the DIRECTORY prefix is the seed requirement
        # (any dir/*.ext read means the executor needs files there that no step writes)
        for m in re.finditer(r"([\w-]+/\*\.[a-zA-Z]{2,5})\b", cmd):
            d = m.group(1).split("/")[0]
            if not any(w.startswith(d + "/") for w in written):
                read_paths.add(f"{d}/* (glob read of unseeded directory)")
    seeded = {f.get("path"): len(f.get("content") or "") for f in (spec.get("files") or []) if isinstance(f, dict)}
    for p in sorted(read_paths):
        if p not in seeded:
            reasons.append(f"seed gate: step reads '{p}' but no step writes it and it is not seeded (hollow-run guard)")
        elif seeded[p] < 200:
            reasons.append(f"seed gate: '{p}' seeded but content is a placeholder ({seeded[p]}B < 200B)")
    return (not reasons), reasons

# ---------- executor (P2) ----------
EXEC_SYS = """You are the EXECUTOR. You work inside an isolated sandbox directory. Complete the
task by running shell commands, one at a time. You will be given the task's INTENT (why this
work exists) along with the mechanical steps — if a step and the intent ever conflict, surface
it (TASK_BLOCKED: intent conflict) rather than silently following the step.
SUBMISSION-CONTRACT (skin in the game): BEFORE any work, output ONE line starting with
"STAKES:" — a compact JSON object predicting your own result:
  {"checks": {"<acceptance check name>": "pass"|"fail", ...},
   "needle_risk": "<the single step most likely to fail and why, one sentence>",
   "turn_estimate": <int>}
The keys of "checks" MUST be the EXACT acceptance-check names copied verbatim from the
ACCEPTANCE CHECKS list above (not the check types, not paraphrases) — one key per check.
This is your submitted quality claim: it travels with the artifact to the judge, your
prediction accuracy is recorded, and your score includes adherence to it. Do not skip
it; do not soften it after the fact. Then proceed with the work.
After each command you will see its output.
When writing LONG files (content longer than ~800 characters), build them in APPEND chunks —
never emit a single command longer than ~1500 characters (e.g. `cat >> file <<'EOF'` one
section at a time). SHORT files (<800 chars, most files) must be written in ONE command.
When the task is done, reply with exactly: TASK_COMPLETE
If you truly cannot proceed, reply with exactly: TASK_BLOCKED: <reason>"""

TOOLS = [{
    "type": "function",
    "function": {
        "name": "run_cmd",
        "description": "Run a shell command inside the sandbox working directory. Returns stdout/stderr/exit code.",
        "parameters": {"type": "object", "properties": {"cmd": {"type": "string"}}, "required": ["cmd"]},
    },
}]

SAFE_CD = re.compile(r"^\s*cd\s+(/|[~])", re.M)

def run_in_sandbox(cmd, cwd, timeout=120):
    """One executor command, sandbox-enforced."""
    if DANGEROUS.search(cmd):
        return {"stdout": "", "stderr": "BLOCKED: dangerous command pattern", "exit": 124, "blocked": True}
    if re.search(r"(?m)^\s*cd\s+(~|/)(?![\w./-])", cmd) or cmd.strip().startswith("cd /"):
        return {"stdout": "", "stderr": "BLOCKED: cd outside sandbox", "exit": 124, "blocked": True}
    try:
        p = subprocess.run(["bash", "-c", cmd], cwd=cwd, capture_output=True, text=True, timeout=timeout)
        out = {"stdout": p.stdout[-4000:], "stderr": p.stderr[-2000:], "exit": p.returncode}
    except subprocess.TimeoutExpired:
        out = {"stdout": "", "stderr": "TIMEOUT after {}s".format(timeout), "exit": 124}
    return out


def _safe_args(tc):
    """Parse tool-call args; tolerate truncated JSON. On truncation, return a loud error so the
    executor RETRIES with a smaller chunk — silent skipping taught the executor that writes
    vanish, which triggered environment-diagnosis spirals (observed: cwd_test.txt, marker.txt)."""
    raw = (tc.get("function") or {}).get("arguments") or "{}"
    try:
        return json.loads(raw)
    except Exception:
        # Truncated tool args: NEVER run the salvaged partial command — a partial heredoc
        # corrupts the target file (live evidence: chhk2b rounds 0-2 ended mid-write with
        # failed heredocs, verify 1/4). The loud retry error teaches smaller chunks;
        # salvage executed garbage instead.
        return {"cmd": "echo TRUNCATED_TOOL_ARGS: your command was cut off by the token budget - retry with ONLY the next ~800 characters of the file, as an append chunk"}

def _sandbox_progress(tsbox):
    """(file_count, newest_mtime) — progress signal for the no-progress abort."""
    n, newest = 0, 0.0
    for root, dirs, files in os.walk(tsbox):
        for f in files:
            n += 1
            try:
                newest = max(newest, os.stat(os.path.join(root, f)).st_mtime)
            except OSError:
                pass
    return n, newest


# ---------- submission contract (skin in the game) ----------
def parse_stakes(content):
    """Extract the executor's STAKES manifest (predicted pass/fail per check)."""
    if not content:
        return None
    m = re.search(r"STAKES:\s*(\{.*\})", content, re.S)
    if not m:
        return None
    try:
        s = json.loads(m.group(1))
        if not isinstance(s.get("checks"), dict):
            return None
        return s
    except Exception:
        return None

def prediction_error(stakes, verify_results, turns_used):
    """Compare the executor's submitted prediction with mechanical reality.

    Executors (esp. no-think small models) paraphrase or re-key check names — the
    matcher normalizes: split 'type: file' keys, expand type words to their check
    vocabulary, then match on shared content tokens (filename, domain words).
    """
    if not stakes:
        return {"submitted": False}
    TYPE_WORDS = {
        "file_exists": {"exists", "present"},
        "output_contains": {"contains", "prints", "text"},
        "output_equals": {"equals", "exact", "matches"},
        "content_equals": {"equals", "content", "exact"},
        "seeded_content": {"seed", "identical"},
        "exit_zero": {"exit", "runs", "passes"},
    }
    STOP = {"the", "a", "an", "is", "in", "of", "and", "to", "after", "with", "must", "be", "it"}
    def toks(s):
        return set(w for w in re.findall(r"[a-z0-9]+", s.lower()) if w not in STOP and len(w) > 2)
    def canon(key):
        # 'file_exists: ok.txt' -> tokens of 'ok.txt' + the type's check vocabulary
        base = key
        words = set()
        if ":" in key:
            head, base = key.split(":", 1)
            head = head.strip().lower().replace("-", "_")
            words |= TYPE_WORDS.get(head, toks(head))
        return toks(base) | words
    errs = []
    pred_items = list(stakes.get("checks", {}).items())
    for r in verify_results:
        rt = toks(r["check"])
        pred, best = None, 0
        for k, v in pred_items:
            ov = len(rt & canon(k))
            if ov > best:
                pred, best = v, ov
        if pred is None:
            errs.append({"check": r["check"], "kind": "unpredicted"})
        elif (pred == "pass") != bool(r["ok"]):
            errs.append({"check": r["check"], "kind": "wrong", "predicted": pred})
    te = stakes.get("turn_estimate")
    out = {"submitted": True, "n_checks": len(verify_results),
           "n_wrong": len([e for e in errs if e.get("kind") == "wrong"]),
           "n_unpredicted": len([e for e in errs if e.get("kind") == "unpredicted"]),
           "errors": errs[:6]}
    if isinstance(te, int):
        out["turn_estimate"] = te
        out["turns_actual"] = turns_used
        out["turn_error"] = abs(te - turns_used)
    nr = stakes.get("needle_risk")
    if nr:
        out["needle_risk"] = nr[:200]
    return out

def execute_spec(task, spec, max_turns=18):
    tsbox = os.path.join(SANDBOX, task["name"])
    os.makedirs(tsbox, exist_ok=True)
    for stale in os.listdir(tsbox):  # fresh-attempt determinism: clear artifacts of prior attempts
        p = os.path.join(tsbox, stale)
        shutil.rmtree(p, ignore_errors=True) if os.path.isdir(p) else os.remove(p)
    for f in spec.get("files") or []:
        fp = os.path.realpath(os.path.join(tsbox, f["path"]))
        if not fp.startswith(os.path.realpath(tsbox)):
            return {"status": "blocked", "reason": "seed file escapes sandbox", "transcript": []}
        os.makedirs(os.path.dirname(fp), exist_ok=True)
        with open(fp, "w") as fh:
            fh.write(f.get("content", ""))
    steps_txt = "\n".join(f"- {s['cmd']}  # {s.get('why','')}" for s in spec["steps"])
    acc_txt = "\n".join(f"- {a['check']} ({a['type']}: {a.get('value','')})" for a in spec["acceptance"])
    intent_txt = task.get("intent", "")
    msgs = [
        {"role": "system", "content": EXEC_SYS},
        {"role": "user", "content": (f"TASK INTENT (why this work exists):\n{intent_txt}\n\n" if intent_txt else "") +
            f"TASK GOAL: {task['goal']}\n\nSPEC STEPS:\n{steps_txt}\n\nACCEPTANCE CHECKS:\n{acc_txt}\n\nBegin. Use run_cmd."},
    ]
    transcript, tool_rounds = [], 0
    stakes = None
    base_progress = _sandbox_progress(tsbox)
    for turn in range(max_turns):
        if turn >= 8 and _sandbox_progress(tsbox) == base_progress:
            return {"status": "no_progress", "reason": "sandbox untouched after 8 executor turns (monologue spiral guard)", "transcript": transcript, "stakes": stakes}
        r = bonsai(msgs, tools=TOOLS, max_tokens=8000, temperature=0.3)
        msg = (r.get("choices") or [{}])[0].get("message", {})
        tcs = msg.get("tool_calls") or []
        transcript.append({"role": "assistant", "content": (msg.get("content") or "")[:400], "tools": [t["function"]["name"] for t in tcs]})
        # submission contract: capture the STAKES manifest (predicted pass/fail per check)
        if stakes is None and (msg.get("content") or "").strip():
            stakes = parse_stakes(msg.get("content") or "")
            if stakes:
                msgs.append({"role": "user", "content": "STAKES recorded. Your prediction is now part of your submission; work to it."})
        if not tcs:
            c = (msg.get("content") or "").strip()
            if c.startswith("TASK_COMPLETE"):
                return {"status": "done", "reason": "executor signaled completion", "transcript": transcript, "stakes": stakes}
            if c.startswith("TASK_BLOCKED"):
                return {"status": "blocked", "reason": c[:300], "transcript": transcript, "stakes": stakes}
            # nudge once by re-asking
            msgs.append(msg); msgs.append({"role": "user", "content": "Continue: use run_cmd, or reply TASK_COMPLETE / TASK_BLOCKED."})
            continue
        # History hygiene (2026-12-06 night): assistant monologues and 4500-char tool dumps
        # ballooned the context to 21.7K by turn ~8, putting every turn into a 2-4 min
        # prefill+decode regime and reinforcing no-tool-call monologue turns (chhk2b attempts
        # 1-3, zero artifacts). Keep tool_calls intact, stub the prose, cap tool dumps.
        msgs.append({**msg, "content": (msg.get("content") or "")[:200]})
        for tc in tcs:
            args = _safe_args(tc)
            res = run_in_sandbox(args.get("cmd", ""), tsbox)
            tool_rounds += 1
            transcript.append({"role": "tool", "cmd": args.get("cmd", "")[:200], "exit": res["exit"]})
            msgs.append({"role": "tool", "tool_call_id": tc.get("id", "x"), "content": json.dumps(res)[:1800]})
    return {"status": "max_turns", "reason": f"executor hit {max_turns} turns", "transcript": transcript, "stakes": stakes}

# ---------- verify (P3) ----------
def verify_spec(spec, sandbox_dir):
    results = []
    for a in (spec.get("acceptance") or []):
        t, v = a.get("type"), a.get("value", "")
        if t == "exit_zero":
            p = subprocess.run(["bash", "-c", v or "true"], cwd=sandbox_dir, capture_output=True, text=True, timeout=60)
            results.append({"check": a["check"], "ok": p.returncode == 0, "detail": f"exit={p.returncode}"})
        elif t == "output_contains":
            p = subprocess.run(["bash", "-c", v], cwd=sandbox_dir, capture_output=True, text=True, timeout=60)
            needle = a.get("needle", "")
            ok = p.returncode == 0 and needle.lower() in (p.stdout or "").lower()
            results.append({"check": a["check"], "ok": ok, "detail": f"needle={needle!r} in: {(p.stdout or '')[:120]!r}"})
        elif t == "file_exists":
            # sandbox containment (fuzz finding 2026-12-06): an acceptance check naming
            # an absolute/escaping path could "verify" host files outside the sandbox.
            real = os.path.realpath(os.path.join(sandbox_dir, v))
            if not real.startswith(os.path.realpath(sandbox_dir) + os.sep):
                results.append({"check": a["check"], "ok": False, "detail": f"path escapes sandbox: {v}"})
                continue
            ok = os.path.exists(real)
            results.append({"check": a["check"], "ok": ok, "detail": f"path={v}"})
        elif t == "seeded_content":
            # Seed gate verify: the seeded file must exist in the sandbox with byte-content
            # IDENTICAL to what the spec's files[] carried (sha256 over the seed, computed
            # HERE from the spec — never trust a hash stamped by the authoring model).
            # Live pitfall (smoke_pipeline 2026-12-06): a model-stamped sha256 field can be
            # empty/wrong; deriving from spec.files[] is the honest source.
            import hashlib
            real = os.path.realpath(os.path.join(sandbox_dir, v))
            if not real.startswith(os.path.realpath(sandbox_dir) + os.sep):
                results.append({"check": a["check"], "ok": False, "detail": f"path escapes sandbox: {v}"})
                continue
            p = real
            seed = next((f.get("content", "") for f in (spec.get("files") or [])
                         if isinstance(f, dict) and f.get("path") == v), None)
            if seed is None:
                results.append({"check": a["check"], "ok": False, "detail": f"no seed for {v} in spec.files (seeded_content misused)"})
            elif not os.path.exists(p):
                results.append({"check": a["check"], "ok": False, "detail": f"seed missing in sandbox: {v}"})
            else:
                norm = lambda b: b"".join(line.strip() for line in b.splitlines(keepends=False) if line.strip())
                ok = norm(open(p, "rb").read()) == norm(seed.encode())
                results.append({"check": a["check"], "ok": ok,
                                "detail": "seed intact" if ok else "seed content missing/changed in sandbox"})
        elif t == "property":
            # Auditor-layer property probe (properties.py): signature coverage, truncation
            # safety, tamper evidence, key/expiry enforcement, determinism. Mechanical —
            # a judge may never excuse a property FAIL (same override class as above).
            import properties
            results.append(properties.run_property_check(a, sandbox_dir))
    return results

# ---------- review (P4/P5) ----------
RUBRIC_SYS = """You are the ORCHESTRATOR grading the EXECUTOR's work. Score ONLY these axes,
0-5 each, per the pre-declared rubric for this task. Be strict but fair: grade what the
verification output shows, not what was intended.

Score axes:
- correctness: does the work do what the acceptance checks verify?
- completeness: are all parts of the goal delivered?
- adherence: does the work follow the rubric AND the task's intent? If the artifact is
  technically correct but misses the stated intent, that is an adherence failure.

Penalize needless length: shorter work that meets the checks scores higher on adherence.
Grade ONLY from the verification output and transcript shown. Do not reward what was intended
but not delivered.

Output ONLY JSON: {"scores": {"correctness": 0-5, "completeness": 0-5, "adherence": 0-5},
"verdict": "accept" | "revise", "fix_instructions": "<one or two concrete commands/edits if revise>",
"intent_check": "<one sentence: does the artifact serve the task intent, or has it drifted?>",
"notes": "<one sentence>"}"""

# ---------- review (P4/P5) ----------
def _grade_once(task, spec, verify_results, exec_result):
    acc_txt = "\n".join(f"- {a['check']} ({a['type']})" for a in spec["acceptance"])
    ver_txt = "\n".join(f"{r['check']}: {'OK' if r['ok'] else 'FAIL'} ({r['detail']})" for r in verify_results)
    tr = json.dumps(exec_result.get("transcript", [])[-12:])
    intent_txt = task.get("intent", "(not provided — grade intent_check against the goal only)")
    st = exec_result.get("stakes")
    stakes_txt = json.dumps(st, indent=1)[:800] if st else "(none submitted — adherence axis penalizes a missing submission contract)"
    msgs = [
        {"role": "system", "content": RUBRIC_SYS},
        {"role": "user", "content": f"TASK INTENT:\n{intent_txt}\n\nTASK RUBRIC:\n{task['rubric']}\n\nACCEPTANCE:\n{acc_txt}\n\nMECHANICAL VERIFICATION:\n{ver_txt}\n\nEXECUTOR TRANSCRIPT (truncated):\n{tr}\n\nSUBMITTED STAKES (the executor's own pre-work prediction; adherence to it is graded):\n{stakes_txt}\n\nGrade now."},
    ]
    r = orch(msgs, max_tokens=1600, temperature=0.3)
    txt = (r.get("choices") or [{}])[0].get("message", {}).get("content", "")
    try:
        g = extract_json(txt)
    except Exception:
        # one repair round before declaring the call invalid — a parse failure must NEVER
        # count as an all-zero grade (it poisons medians and spreads)
        r2 = orch(msgs + [{"role": "assistant", "content": txt[:1500]},
                          {"role": "user", "content": "That was not valid JSON. Output ONLY the corrected JSON object."}],
                  max_tokens=1600, temperature=0.2)
        try:
            g = extract_json((r2.get("choices") or [{}])[0].get("message", {}).get("content", ""))
        except Exception:
            return {"_invalid": True, "reason": "grader output unparseable after repair"}
    g.setdefault("scores", {"correctness": 0, "completeness": 0, "adherence": 0})
    g.setdefault("verdict", "revise")
    return g

def review(task, spec, verify_results, exec_result):
    """Median-of-3 cold grading (Paragon method): three INDEPENDENT VALID grader calls,
    per-axis median, majority verdict, spread recorded. Unparseable calls are discarded
    and re-drawn (max 5 attempts); <2 valid calls = grader-unstable revise."""
    calls, invalid = [], 0
    for _ in range(5):
        if len(calls) >= 3:
            break
        c = _grade_once(task, spec, verify_results, exec_result)
        if c.get("_invalid"):
            invalid += 1
            continue
        calls.append(c)
    if len(calls) < 2:
        return {"scores": {"correctness": 0, "completeness": 0, "adherence": 0},
                "verdict": "revise", "spread": None, "grader_invalid_calls": invalid,
                "fix_instructions": "grader unstable", "notes": f"only {len(calls)} valid grader calls of {3+invalid}"}
    verdicts = [c.get("verdict", "revise") for c in calls]
    verdict = "accept" if verdicts.count("accept") > len(verdicts) / 2 else "revise"
    # MECHANICAL OVERRIDE (anti-Goodhart): any mechanical verification FAIL caps the verdict
    # at revise regardless of judge optimism. The judge may strengthen a fail; it may never
    # excuse one. (Found live: rung4 accepted with verify 5/8 over 'needle-format' objections.)
    failed_mech = [r["check"] for r in verify_results if not r.get("ok")]
    if failed_mech:
        verdict = "revise"
    axes = {}
    for ax in ("correctness", "completeness", "adherence"):
        vals = sorted(c["scores"].get(ax, 0) for c in calls)
        axes[ax] = vals[len(vals) // 2] if len(vals) % 2 else (vals[len(vals)//2 - 1] + vals[len(vals)//2]) / 2
    spread = max(max(c["scores"].get(ax, 0) for c in calls) - min(c["scores"].get(ax, 0) for c in calls)
                 for ax in ("correctness", "completeness", "adherence"))
    matching = [c for c in calls if c.get("verdict") == verdict]
    g = dict(matching[0] if matching else calls[0])
    g["scores"] = axes
    g["verdict"] = verdict
    g["spread"] = round(float(spread), 2)
    if invalid:
        g["grader_invalid_calls"] = invalid
    return g

def revise_round(task, spec, fix_instructions, round_no):
    tsbox = os.path.join(SANDBOX, task["name"])
    msgs = [
        {"role": "system", "content": EXEC_SYS},
        {"role": "user", "content": f"Your previous attempt needed fixes. FIX INSTRUCTIONS:\n{fix_instructions}\n\nRe-verify the original goal: {task['goal']}\nUse run_cmd. Finish with TASK_COMPLETE."},
    ]
    transcript = []
    base_progress = _sandbox_progress(tsbox)
    for turn in range(14):
        if turn >= 8 and _sandbox_progress(tsbox) == base_progress:
            return {"status": "no_progress", "reason": "sandbox untouched after 8 revise turns (monologue spiral guard)", "transcript": transcript}
        r = bonsai(msgs, tools=TOOLS, max_tokens=8000, temperature=0.3)
        msg = (r.get("choices") or [{}])[0].get("message", {})
        tcs = msg.get("tool_calls") or []
        transcript.append({"role": "assistant", "content": (msg.get("content") or "")[:300], "tools": [t["function"]["name"] for t in tcs]})
        if not tcs:
            c = (msg.get("content") or "").strip()
            if c.startswith("TASK_COMPLETE"):
                return {"status": "done", "transcript": transcript}
            if c.startswith("TASK_BLOCKED"):
                return {"status": "blocked", "reason": c[:300], "transcript": transcript}
            msgs.append(msg); msgs.append({"role": "user", "content": "Continue with run_cmd, or TASK_COMPLETE/TASK_BLOCKED."})
            continue
        msgs.append({**msg, "content": (msg.get("content") or "")[:200]})
        for tc in tcs:
            args = _safe_args(tc)
            res = run_in_sandbox(args.get("cmd", ""), tsbox)
            transcript.append({"role": "tool", "cmd": args.get("cmd", "")[:200], "exit": res["exit"]})
            msgs.append({"role": "tool", "tool_call_id": tc.get("id", "x"), "content": json.dumps(res)[:1800]})
    return {"status": "max_turns", "transcript": transcript}

# ---------- learning library (P6) ----------
def library_path(): return os.path.join(STATE, "library.json")

def load_library():
    if os.path.exists(library_path()):
        return json.load(open(library_path()))
    return {"checklists": [], "examples": []}

def update_library(task, spec, verdict, review):
    lib = load_library()
    if verdict == "accept":
        lib.setdefault("examples", []).append({
            "tag": task.get("tag"), "goal": task["goal"],
            # intent-artifact: store the WHAT (goal/rubric structure), never the HOW (commands decay)
            "spec_digest": {"acceptance_types": [a["type"] for a in spec["acceptance"]]},
            "scores": review.get("scores", {}),
        })
        lib["examples"] = lib["examples"][-40:]
    else:
        note = review.get("notes", "")[:200]
        item = {"tag": task.get("tag"), "lesson": note or review.get("fix_instructions", "")[:200]}
        if item["lesson"] and item not in lib["checklists"]:
            lib["checklists"] = (lib.get("checklists", []) + [item])[-30:]
    json.dump(lib, open(library_path(), "w"), indent=1)

def fewshot_block(tag):
    lib = load_library()
    exs = [e for e in lib.get("examples", []) if e.get("tag") == tag][-3:]
    les = [c["lesson"] for c in lib.get("checklists", []) if c.get("tag") in (tag, None)][-5:]
    parts = []
    if les:
        parts.append("LESSONS FROM PAST FAILURES:\n" + "\n".join(f"- {l}" for l in les))
    if exs:
        parts.append("SUCCESSFUL SPEC SHAPES:\n" + "\n".join(f"- {e['goal'][:80]} -> {e['spec_digest']['acceptance_types']}" for e in exs))
    return "\n\n".join(parts)

# ---------- main cycle ----------
def queue_tasks():
    tasks = []
    for fn in sorted(os.listdir(QUEUE)):
        if not fn.endswith(".task"): continue
        name = fn[:-5]
        if os.path.exists(os.path.join(STATE, f"{name}.done")): continue
        d = parse_task_file(os.path.join(QUEUE, fn), name)
        # dependency gating: task stays queued until its 'after' task is done
        dep = d.get("after")
        if dep and not os.path.exists(os.path.join(STATE, f"{dep}.done")):
            continue
        tasks.append(d)
    return tasks

def parse_task_file(path, name):
    """Flat key:value task format; structured fields (acceptance, sandbox_files) are single-line JSON.
    Deliberately no PyYAML (system python lacks it) and no block scalars to mis-parse."""
    import json as _json
    d = {"name": name}
    for raw in open(path).read().splitlines():
        s = raw.strip()
        if not s or s.startswith("#"):
            continue
        key, _, val = s.partition(":")
        key, val = key.strip(), val.strip()
        if val.startswith(("[", "{")):
            try:
                d[key] = _json.loads(val)
                continue
            except Exception:
                pass
        d[key] = val
    d.setdefault("sandbox_files", [])
    d.setdefault("tag", "ops")
    d.setdefault("rubric", "Correctness first; minimal, clean solution; every acceptance check passes.")
    return d

def needs_approval(spec):
    return spec.get("risk") == "high" or any(DANGEROUS.search(s.get("cmd", "")) for s in spec.get("steps", []))

def mechanical_spec(task):
    """Deterministic fallback spec when the orchestrator cannot produce an on-task spec:
    goal verbatim, honest scaffold step, the task's own acceptance checks (ingest-gated runnable)."""
    goal = task.get("goal", "")
    toks = sorted(set(re.findall(r"[\w./-]+\.[a-zA-Z]{2,4}\b", goal)) - {"e.g.", "i.e.", "etc."})
    steps, dirs = [], sorted({os.path.dirname(t) for t in toks if os.path.dirname(t) and not t.startswith("/")})
    if dirs:
        steps.append({"cmd": "mkdir -p " + " ".join(dirs), "why": "scaffold dirs for the deliverables named in the goal"})
    else:
        steps.append({"cmd": "true  # no file scaffold needed", "why": "plan from TASK GOAL; acceptance below is authoritative"})
    return {"goal": goal, "risk": "low", "steps": steps, "files": [], "acceptance": task.get("acceptance") or [],
            "self_check": "mechanical fallback: orchestrator spec generation failed or was off-task; executor plans from the task goal, verification runs the task's own acceptance checks"}


def wrong_task_gate(task, spec, name):
    """Mechanical wrong-task gate. Returns (spec, fired: bool). A spec passes only if
    (a) every goal-named deliverable is written by a step or seeded, AND
    (b) at least half the goal's salient words appear in step commands or file paths
    (seed-file CONTENT does not count — content-stuffing hole, observed live)."""
    toks = set(re.findall(r"[\w./-]+\.[a-zA-Z]{2,4}\b", task.get("goal", ""))) - {"e.g.", "i.e.", "etc."}
    bases = {os.path.basename(x) for x in toks}
    steps = spec.get("steps") or []
    files = spec.get("files") or []
    written = any(any(re.search(r">\s*\S*" + re.escape(b) + r"\b", s.get("cmd", "")) for b in bases) for s in steps) \
        or any(any(b in (f.get("path") or "") for b in bases) for f in files if isinstance(f, dict))
    if not (toks and written):
        ledger({"event": "spec_offtask", "task": name, "reason": "deliverable not written", "toks": sorted(toks)})
        return None, True
    goal_words = re.findall(r"[a-z]{4,}", (task.get("goal", "") or "").lower())
    stopwords = {"with", "then", "that", "inside", "create", "write", "into", "from", "using", "make", "your", "them", "each", "when", "have", "must", "also", "than", "over", "under", "before", "after", "file", "files", "name", "task"}
    salient = [w for w in goal_words if w not in stopwords]
    if salient:
        steps_text = " ".join(s.get("cmd", "").lower() + " " + s.get("why", "").lower() for s in steps).lower()
        files_text = " ".join(f.get("path", "").lower() for f in files if isinstance(f, dict))
        covered = sum(1 for w in set(salient) if w in steps_text or w in files_text)
        threshold = max(1, len(set(salient)) // 2) if len(set(salient)) <= 20 else max(2, len(set(salient)) // 4)
        if covered < threshold:
            ledger({"event": "spec_offtask", "task": name, "reason": f"salient coverage {covered}/{len(set(salient))}",
                    "missing": sorted(set(salient) - {w for w in set(salient) if w in steps_text or w in files_text})[:8]})
            return None, True
    return spec, False

_NO_PREAUTH = object()  # sentinel: distinguish "no preauth computed" from preauth=None (failed preauth -> fallback path)

def run_task(task, bench=False, preauth=_NO_PREAUTH):
    name = task["name"]
    ledger({"event": "task_start", "task": name})
    # P0 spec — hand-authored override first, then cycle preauth (pipeline overlap),
    # then live authoring (drift-escalation path), then mechanical fallback.
    authored_path = os.path.join(STATE, f"{name}.spec-authored.json")
    spec = None
    if os.path.exists(authored_path):
        spec = json.load(open(authored_path))
        ledger({"event": "spec_authored", "task": name, "note": "hand-authored spec used (model drift escalation)"})
    elif preauth is not _NO_PREAUTH:
        spec = preauth
        if spec is not None:
            ledger({"event": "spec_preauth", "task": name, "note": "pre-authored at cycle start (pipeline overlap)"})
    fs = fewshot_block(task.get("tag"))
    spec_msgs = [
        {"role": "system", "content": SPEC_SYS},
        {"role": "user", "content": f"TASK: {task['goal']}\nTAG: {task.get('tag')}\n{('CONTEXT: ' + fs) if fs else ''}\n\nProduce the spec JSON now."},
    ]
    if spec is None:
        try:
            r = orch(spec_msgs, max_tokens=6000)
            txt = (r.get("choices") or [{}])[0].get("message", {}).get("content", "")
            spec = extract_json(txt)
        except Exception:
            spec = None
    if spec is None:
        # thinking-mode fallback: empty/malformed spec (reasoning spiral ate the budget) -> retry with thinking disabled
        anchor = {"role": "user", "content": ("ANCHORING: produce the spec for the EXACT TASK GOAL above only. "
                                              "Examples/lessons show FORMAT only — never reuse their steps, files, or acceptance content. "
                                              "Any deliverable file named in the goal must appear in your steps or files.")}
        try:
            r2 = orch(spec_msgs + [anchor], max_tokens=6000, extra={"chat_template_kwargs": {"enable_thinking": False}})
            spec = extract_json((r2.get("choices") or [{}])[0].get("message", {}).get("content", ""))
        except Exception:
            spec = None
    if spec is not None:
        spec, off = wrong_task_gate(task, spec, name)
        if off:
            ledger({"event": "gate_debug", "task": name, "fired": True})
    if spec is None:
        spec = mechanical_spec(task)
        ledger({"event": "spec_mechanical_fallback", "task": name})
    if spec is None:
        spec = mechanical_spec(task)
        ledger({"event": "spec_mechanical_fallback", "task": name})
    ok, reasons = spec_gate(spec)
    if not ok:
        r2 = orch([{"role": "user", "content": SPEC_SYS + f"\n\nYour spec failed validation: {reasons}. Output corrected JSON only."}], max_tokens=6000)
        spec = extract_json((r2.get("choices") or [{}])[0].get("message", {}).get("content", ""))
        # repaired specs MUST pass the wrong-task gate too (observed hole: gate-passing spec#1
        # failed spec_gate, repair emitted wordfreq spec, wrong-task gate never re-ran)
        spec, off = wrong_task_gate(task, spec, name)
        ok, reasons = spec_gate(spec) if spec is not None else (False, ["off-task after repair"])
        if not ok:
            ledger({"event": "spec_gate_fail", "task": name, "reasons": reasons})
            print(f"[{name}] SPEC-GATE FAIL: {reasons}")
            return {"task": name, "verdict": "spec_gate_fail"}
    ledger({"event": "spec_ok", "task": name, "risk": spec.get("risk"), "n_steps": len(spec.get("steps", [])),
            "steps_digest": [s.get("cmd", "")[:200] for s in (spec.get("steps") or [])],
            "files_digest": [f.get("path", "") for f in (spec.get("files") or []) if isinstance(f, dict)],
            "files_bytes": [len(f.get("content", "") or "") for f in (spec.get("files") or []) if isinstance(f, dict)]})
    # full-spec audit trail: every accepted spec lands on disk for post-hoc gate analysis
    with open(os.path.join(STATE, f"{name}.spec.json"), "w") as fh:
        json.dump(spec, fh, indent=1, default=str)

    if needs_approval(spec) and not bench:
        flag = os.path.join(STATE, f"{name}.approved")
        if not os.path.exists(flag):
            open(flag, "w").write("pending")
            ledger({"event": "awaiting_approval", "task": name})
            print(f"[{name}] AWAITING APPROVAL (risk={spec.get('risk')}): touch state/{name}.approved to proceed")
            return {"task": name, "verdict": "awaiting_approval"}
        if open(flag).read().strip() == "pending":
            ledger({"event": "awaiting_approval", "task": name})
            print(f"[{name}] AWAITING APPROVAL")
            return {"task": name, "verdict": "awaiting_approval"}

    tsbox = os.path.join(SANDBOX, name)
    # P2 execute (crash-proof: an executor-side exception becomes a failed execute, not a dead cycle)
    t0 = time.time()
    try:
        ex = execute_spec(task, spec)
    except Exception as e:
        ex = {"status": "executor_crash", "reason": str(e)[:200], "transcript": []}
    ledger({"event": "execute", "task": name, "status": ex["status"], "turns": len(ex.get("transcript", [])), "secs": round(time.time()-t0, 1), "turns_digest": turns_digest(ex.get("transcript", []))})
    # P3 verify
    vr = verify_spec(spec, tsbox)
    ledger({"event": "verify", "task": name, "passed": sum(1 for x in vr if x["ok"]), "total": len(vr)})
    # submission contract: score the executor's STAKES prediction against mechanical reality
    pe = prediction_error(ex.get("stakes"), vr, len(ex.get("transcript", [])))
    ledger({"event": "prediction_error", "task": name, **pe})
    # P4 review (+P5 revise loop)
    for round_no in range(3):  # initial + 2 revise
        g = review(task, spec, vr, ex)
        ledger({"event": "review", "task": name, "round": round_no, "scores": g["scores"], "verdict": g["verdict"],
                "spread": g.get("spread"),
                "intent_check": (g.get("intent_check") or "")[:200],
                "notes": (g.get("notes") or "")[:150]})
        if g["verdict"] == "accept":
            open(os.path.join(STATE, f"{name}.done"), "w").write(json.dumps({"scores": g["scores"], "when": time.time()}))
            update_library(task, spec, "accept", g)
            print(f"[{name}] ACCEPT scores={g['scores']}")
            return {"task": name, "verdict": "accept", "scores": g["scores"]}
        if round_no == 2:
            update_library(task, spec, "fail", g)
            ledger({"event": "parked", "task": name, "notes": (g.get("notes") or "")[:200]})
            print(f"[{name}] PARKED after 2 revise rounds: {(g.get('notes') or '')[:120]}")
            return {"task": name, "verdict": "parked", "scores": g["scores"]}
        try:
            ex2 = revise_round(task, spec, g.get("fix_instructions", ""), round_no)
        except Exception as e:
            ex2 = {"status": "revise_crash", "transcript": [], "reason": str(e)[:200]}
        vr = verify_spec(spec, tsbox)
        ex = {"status": ex2["status"], "transcript": ex2.get("transcript", [])}
        ledger({"event": "revise", "task": name, "round": round_no, "status": ex2["status"], "turns_digest": turns_digest(ex2.get("transcript", []))})

def _preauth_spec(task):
    """Author + gate a spec BEFORE the execution phase (pipeline overlap: Qwen4 authors
    while Bonsai is idle between tasks; eliminates mid-cycle spec stalls AND the staging
    race — every task enters execution with its spec already gated). Hand-authored-spec
    escalation path unchanged: state/<name>.spec-authored.json still wins if present."""
    name = task["name"]
    authored_path = os.path.join(STATE, f"{name}.spec-authored.json")
    if os.path.exists(authored_path):
        return json.load(open(authored_path)), "authored"
    fs = fewshot_block(task.get("tag"))
    spec_msgs = [
        {"role": "system", "content": SPEC_SYS},
        {"role": "user", "content": f"TASK: {task['goal']}\nTAG: {task.get('tag')}\n{('CONTEXT: ' + fs) if fs else ''}\n\nProduce the spec JSON now."},
    ]
    spec = None
    try:
        r = orch(spec_msgs, max_tokens=6000)
        spec = extract_json((r.get("choices") or [{}])[0].get("message", {}).get("content", ""))
    except Exception:
        spec = None
    if spec is None:
        anchor = {"role": "user", "content": ("ANCHORING: produce the spec for the EXACT TASK GOAL above only. "
                                              "Examples/lessons show FORMAT only — never reuse their steps, files, or acceptance content. "
                                              "Any deliverable file named in the goal must appear in your steps or files.")}
        try:
            r2 = orch(spec_msgs + [anchor], max_tokens=6000, extra={"chat_template_kwargs": {"enable_thinking": False}})
            spec = extract_json((r2.get("choices") or [{}])[0].get("message", {}).get("content", ""))
        except Exception:
            spec = None
    if spec is not None:
        spec, off = wrong_task_gate(task, spec, name)
        if off:
            spec = None
    if spec is not None:
        ok, reasons = spec_gate(spec)
        if not ok:
            spec = None  # fall through to live authoring/mechanical fallback at execution
    return spec, ("preauth" if spec is not None else "fallback")

def cmd_cycle():
    tasks = queue_tasks()
    if not tasks:
        print("queue empty (all tasks done or none queued)")
        return
    # Pre-author + pre-gate every task's spec in one upfront Qwen4 pass (pipeline overlap:
    # the orchestrator is otherwise idle during each executor run, and pre-gating every
    # spec before ANY executor time converts spec failures into zero-GPU-cost rejections).
    preauth = {}
    for t in tasks:
        spec, how = _preauth_spec(t)
        preauth[t["name"]] = spec
        if spec is not None:
            with open(os.path.join(STATE, f"{t['name']}.spec.json"), "w") as fh:
                json.dump(spec, fh, indent=1, default=str)
        ledger({"event": "preauth", "task": t["name"], "how": how, "ok": spec is not None})
    for t in tasks:
        run_task(t, preauth=preauth.get(t["name"]))

def cmd_report():
    # render state/report.md
    rows = []
    if os.path.exists(os.path.join(STATE, "ledger.jsonl")):
        for line in open(os.path.join(STATE, "ledger.jsonl")):
            d = json.loads(line)
            rows.append(d)
    by_task = {}
    for d in rows:
        by_task.setdefault(d.get("task", "?"), []).append(d)
    out = ["# TEAMLOOP report", "", f"_{time.strftime('%Y-%m-%d %H:%M')}_", ""]
    for t, evs in sorted(by_task.items()):
        verdict = next((e for e in reversed(evs) if e["event"] in ("review", "parked", "awaiting_approval", "spec_gate_fail")), {})
        scores = verdict.get("scores")
        out.append(f"## {t}")
        out.append(f"- last event: {verdict.get('event')} {('scores=' + json.dumps(scores)) if scores else ''}")
        execs = [e for e in evs if e["event"] == "execute"]
        if execs:
            out.append(f"- executions: {[(e['status'], e.get('secs')) for e in execs]}")
        out.append("")
    open(os.path.join(STATE, "report.md"), "w").write("\n".join(out))
    print("report written:", os.path.join(STATE, "report.md"))

def cmd_gates():
    ok = True
    def gate(name, fn):
        nonlocal ok
        try:
            r = fn()
            print(f"[{'PASS' if r else 'FAIL'}] {name}")
            ok &= bool(r)
        except Exception as e:
            print(f"[FAIL] {name}: {e}")
            ok = False
    gate("G0 omlx :8000 alive", lambda: _probe(ORCH_BASE, _omlx_key(), ORCH_MODEL))
    gate("G1 bonsai :9931 alive", lambda: _probe(BONSAI_BASE, _bonsai_key(), BONSAI_MODEL))
    gate("G2 orch json", lambda: _probe_json(ORCH_BASE, _omlx_key(), ORCH_MODEL))
    gate("G3 bonsai tool schema", lambda: _probe_tools(BONSAI_BASE, _bonsai_key(), BONSAI_MODEL))
    print("GATES:", "PASS" if ok else "FAIL")
    return ok

def _probe(base, key, model):
    """Transport-level liveness: HTTP 200 + well-formed chat completion. Content-agnostic
    (thinking-first models can return empty content on a tiny budget)."""
    try:
        r = chat(base, model, [{"role": "user", "content": "Reply OK"}], max_tokens=80, timeout=90)
        ch = (r.get("choices") or [{}])[0]
        return bool(ch.get("finish_reason")) and ("message" in ch)
    except Exception:
        return False

def _probe_json(base, key, model):
    try:
        r = chat(base, model, [{"role": "user", "content": 'Output JSON {"ok": true} only'}], max_tokens=200, timeout=90)
        return extract_json((r.get("choices") or [{}])[0].get("message", {}).get("content", "")).get("ok") is True
    except Exception:
        return False

def _probe_tools(base, key, model):
    try:
        r = chat(base, model, [{"role": "user", "content": "Run: echo hi"}], tools=TOOLS, max_tokens=300, timeout=90)
        return bool((r.get("choices") or [{}])[0].get("message", {}).get("tool_calls"))
    except Exception:
        return False

if __name__ == "__main__":
    cmds = {"cycle": cmd_cycle, "report": cmd_report, "gates": cmd_gates}
    if len(sys.argv) < 2 or sys.argv[1] not in cmds:
        print("usage: teamloop.py cycle|report|gates"); sys.exit(2)
    sys.exit(0 if cmds[sys.argv[1]]() is not False else 1)
