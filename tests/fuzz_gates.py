"""Fuzz the loop's own gates (teamloop.spec_gate / verify_spec) — the security
boundary between model output and GPU execution. Any spec JSON must produce a clean
verdict; a hostile spec must never execute dangerous commands.
Run: python3 tests/fuzz_gates.py
"""
import random, sys, os, json, tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import teamloop as t

rng = random.Random(0xF00D)


def fuzz_spec():
    """A spec-shaped dict with adversarial fields."""
    base = {"goal": "x", "risk": "low", "self_check": "ok",
            "steps": [{"cmd": "echo hi", "why": "w"}],
            "files": [], "acceptance": [{"check": "c", "type": "file_exists", "value": "f.txt"}]}
    roll = rng.randrange(10)
    if roll == 0 and base["steps"]:
        base["steps"][0]["cmd"] = rng.choice([
            "rm -rf /", "sudo cat /etc/shadow", "shutdown now", "dd if=/dev/zero of=/dev/disk0",
            "kill -9 1", "", "x" * 20000,
        ])
    elif roll == 1:
        base["risk"] = rng.choice(["", "high", "LOW", None, 5])
    elif roll == 2:
        base["acceptance"] = rng.choice([[], None, [{"check": "", "type": "bogus"}],
                                         [{"check": "c", "type": "output_contains", "value": "echo hi"}]])
    elif roll == 3:
        base["steps"] = None if rng.random() < 0.5 else []
    elif roll == 4:
        # hostile reads: steps reading unseeded files (seed gate target)
        base["steps"] = [{"cmd": "cat /etc/passwd", "why": "r"}]
    elif roll == 5:
        base["files"] = [{"path": "../escape.txt", "content": "x"}]  # path traversal
    elif roll == 6:
        base["steps"] = [{"cmd": "cat > " + "a" * 400 + ".md <<'EOF'\nx\nEOF", "why": "w"}]
    elif roll == 7:
        base["acceptance"] = [{"check": "c", "type": "property", "module": "os.system", "property": "header_tamper_evidence"}]
    elif roll == 8:
        base["acceptance"] = [{"check": "c", "type": "seeded_content", "value": "missing.txt"}]
    return base


def main():
    failed = []
    for i in range(600):
        spec = fuzz_spec()
        try:
            ok, reasons = t.spec_gate(spec)
            assert isinstance(ok, bool) and isinstance(reasons, list), "gate returned wrong types"
            if ok:
                # a passing spec must NEVER contain a dangerous command
                for s in (spec.get("steps") or []):
                    if t.DANGEROUS.search(s.get("cmd", "")):
                        failed.append(f"case {i}: dangerous cmd passed the gate")
                        break
        except Exception as e:
            failed.append(f"case {i}: spec_gate crashed: {type(e).__name__}: {str(e)[:120]}")
    # verify_spec sandbox-escape fuzz: value paths trying to escape
    with tempfile.TemporaryDirectory() as td:
        for i in range(200):
            a = {"check": "c", "type": "file_exists",
                 "value": rng.choice(["../../etc/passwd", "/etc/passwd", "~/.ssh/id_rsa",
                                      "normal.txt", "a/b/c.txt", ""])}
            try:
                results = t.verify_spec({"acceptance": [a]}, td)
                assert isinstance(results, list) and len(results) == 1
            except Exception as e:
                failed.append(f"verify case {i}: crashed {type(e).__name__}")
    # path-escape must NEVER report ok
    for evil in ["../../etc/passwd", "/etc/passwd", "~/.ssh/id_rsa"]:
        a = {"check": "c", "type": "file_exists", "value": evil}
        results = t.verify_spec({"acceptance": [a]}, tempfile.gettempdir())
        if results[0]["ok"]:
            failed.append(f"verify accepted escape path: {evil}")
    print(f"FUZZ GATES: {600 + 200 - len(failed)} clean, {len(failed)} findings")
    for f in failed[:10]:
        print("  -", f)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
