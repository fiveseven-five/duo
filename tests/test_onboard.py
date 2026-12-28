"""Tests for the onboarding tool (v1.1).

Run: python3 -m pytest tests/test_onboard.py -q
"""
import errno
import io
import json
import os
import sys
import types
import urllib.error

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import onboard  # noqa: E402


def test_machine_scan_reports_ram():
    scan = onboard.machine_scan()
    assert scan["ram_gb"] is not None
    assert scan["ram_gb"] > 0
    assert isinstance(scan["ready_backend"], bool)


def test_seat_matrix_budgets():
    m = onboard.seat_matrix({"ram_gb": 100.0})
    assert m["orch_max_gb"] == 60.0
    assert m["exec_max_gb"] == 25.0
    assert m["judge_max_gb"] == 25.0
    assert m["wake_on_demand"] is True

    m64 = onboard.seat_matrix({"ram_gb": 64.0})
    assert m64["orch_max_gb"] == 38.4
    assert m64["exec_max_gb"] == 16.0
    assert m64["judge_max_gb"] == 16.0

    assert onboard.seat_matrix({"ram_gb": 0}) is None


def test_manifest_schema():
    path = os.path.join(ROOT, "onboarding", "roster-manifest.json")
    with open(path) as f:
        m = json.load(f)
    assert m["schema"] == "duo-roster-manifest/1"
    assert "generated" in m
    assert set(m["seats"]) == {"orch", "exec", "judge"}
    assert m["min_ram_gb"] > 0
    assert m["min_disk_gb"] > 0
    for seat, cands in m["seats"].items():
        assert isinstance(cands, list) and cands, seat
        for c in cands:
            assert isinstance(c.get("repo"), str) and "/" in c["repo"], (seat, c)
            assert c.get("mem_gb", 0) > 0, (seat, c)
            assert "dflash" in c, (seat, c)
            if c["dflash"] is not None:
                assert isinstance(c["dflash"], str) and "/" in c["dflash"]


def test_write_report(tmp_path):
    scan = {"chip": "Test Chip", "ram_gb": 64.0, "disk_free_gb": 100.0,
            "mlx": "0.33.0", "ready_backend": True}
    matrix = {"orch_max_gb": 38.4, "exec_max_gb": 16.0, "judge_max_gb": 16.0,
              "wake_on_demand": True}
    picks = {
        "orch": {"repo": "org/Muse-Glimmer", "mem_gb": 15, "dflash": "org/draft"},
        "exec": {"repo": "org/Qwen3-8B", "mem_gb": 5, "dflash": None},
    }
    results = {
        "orch": {"smoke": {"reply": "READY", "tokens": 1, "tok_s": 12.5,
                            "retry": True, "attempts": 2}},
        "exec": {"smoke": {"reply": "READY", "tokens": 1, "tok_s": 52.3,
                            "retry": False, "attempts": 1}},
    }
    out = tmp_path / "report.md"
    returned = onboard.write_report(scan, matrix, picks, results, str(out))
    assert returned == str(out)
    assert out.exists()
    text = out.read_text()
    for needle in ("38.4", "16.0", "wake on demand: True", "12.5", "52.3",
                   "READY", "orch", "exec", "Smoke retried once"):
        assert needle in text


def test_resolve_oxil_env_bin(tmp_path, monkeypatch):
    fake = tmp_path / "oxil-server"
    fake.write_text("#!/bin/sh\n")
    fake.chmod(0o755)
    monkeypatch.setenv("DUO_OXIL_BIN", str(fake))
    assert onboard.resolve_oxil() == str(fake)


def test_resolve_oxil_missing_pointer(monkeypatch):
    monkeypatch.setenv("DUO_OXIL_BIN", "/nonexistent/oxil-server")
    monkeypatch.setattr(onboard.shutil, "which", lambda name: None)
    monkeypatch.setattr(onboard, "KNOWN_OXIL", "/nonexistent/known/oxil-server")
    assert onboard.resolve_oxil() is None
    msg = onboard.oxil_missing_message()
    assert "DUO_OXIL_BIN" in msg and "oxil-server" in msg and "install" in msg.lower()


def test_hf_download_cached_and_approval(tmp_path):
    dest = tmp_path / "org_model"
    dest.mkdir()
    (dest / "config.json").write_text("{}")
    r = onboard.hf_download("org/model", str(tmp_path), yes=False)
    assert r["status"] == "cached"
    r2 = onboard.hf_download("org/other", str(tmp_path), yes=False)
    assert "needs-approval" in r2["status"]


def test_hf_download_missing_dependency(tmp_path, monkeypatch):
    monkeypatch.setitem(sys.modules, "huggingface_hub", None)
    r = onboard.hf_download("org/model", str(tmp_path), yes=True)
    assert r["downloaded"] is False
    assert "pip install huggingface_hub" in r["status"]


def test_hf_download_clean_retry_after_partial_crash(tmp_path, monkeypatch):
    calls = {"n": 0}
    fake = types.ModuleType("huggingface_hub")

    def snapshot_download(repo, local_dir=None):
        calls["n"] += 1
        if calls["n"] == 1:
            with open(os.path.join(local_dir, "partial.bin"), "w") as f:
                f.write("partial from a crashed run")
            raise RuntimeError("connection reset mid-download")
        assert not os.path.exists(os.path.join(local_dir, "partial.bin"))
        return local_dir

    fake.snapshot_download = snapshot_download
    monkeypatch.setitem(sys.modules, "huggingface_hub", fake)
    r = onboard.hf_download("org/model", str(tmp_path), yes=True)
    assert r["status"] == "downloaded (clean retry)"
    assert calls["n"] == 2
    dest = tmp_path / "org_model"
    assert dest.is_dir()
    assert not (dest / onboard.INCOMPLETE_MARKER).exists()


def test_smoke_retries_once_on_connection_refused(monkeypatch):
    calls = {"n": 0}
    payload = json.dumps({
        "choices": [{"message": {"content": "READY"}}],
        "usage": {"completion_tokens": 1},
    }).encode()

    def fake_urlopen(req, timeout=None):
        calls["n"] += 1
        if calls["n"] == 1:
            raise urllib.error.URLError(
                ConnectionRefusedError(errno.ECONNREFUSED, "refused"))
        return io.BytesIO(payload)

    monkeypatch.setattr(onboard.urllib.request, "urlopen", fake_urlopen)
    res = onboard.smoke(1234, "m", retry_delay=0.01)
    assert calls["n"] == 2
    assert res["reply"] == "READY"
    assert res["retry"] is True
    assert res["attempts"] == 2
    assert res["tok_s"] > 0
