"""Property-based acceptance checks for teamloop (auditor-layer, mechanical).

Standard property probes a spec can invoke by name:
  {type: "property", property: "<name>", module: "<dotted.module>", kwargs: {...}}

Each probe returns (ok: bool, detail: str). Probes are pure functions over the sandbox.
Adding a probe = adding one function here + naming it in a spec. The 2026-12-06
payload-signature gap was found by the truncation/tamper battery below — these are
promoted from ad-hoc auditor probes to first-class acceptance vocabulary.
"""
import hashlib, importlib, json, os, struct, subprocess, sys, time

def _import(module, sandbox):
    """Import a module from the sandbox, EVICTING any cached copy first — probes may run
    several sandboxes in one process (canary: real then vulnerable), and importlib would
    otherwise return the first-imported module forever (the MISSED-canary failure mode)."""
    top = module.split(".")[0]
    for name in list(sys.modules):
        if name == module or name == top or name.startswith(top + "."):
            del sys.modules[name]
    sys.path.insert(0, sandbox)
    try:
        return importlib.import_module(module)
    finally:
        sys.path.pop(0)

# ---- crypto property battery (from the live payload-sig gap, 2026-12-06) ----

def signature_covers_payload(module, sandbox, **kw):
    """Flip every payload byte; ALL flips must be rejected by parse()."""
    m = _import(module, sandbox)
    env, priv, _ = _make_env(m, kw)
    vk = _verify_key(priv)
    hl = _header_len(m, env)
    bad = 0
    for i in range(hl, len(env)):
        t = bytearray(env); t[i] ^= 0x01
        try:
            m.parse(bytes(t), vk); bad += 1
        except ValueError:
            pass
    return bad == 0, f"{bad} payload flips accepted" if bad else "all payload flips rejected"

def truncation_safe(module, sandbox, **kw):
    """Every truncation of a valid envelope must raise, never parse partially."""
    m = _import(module, sandbox)
    env, priv, _ = _make_env(m, kw)
    vk = _verify_key(priv)
    leaks = 0
    for cut in range(1, min(len(env), 160)):
        try:
            m.parse(env[:-cut], vk); leaks += 1
        except ValueError:
            pass
    return leaks == 0, f"{leaks} truncations accepted" if leaks else "all truncations rejected"

def header_tamper_evidence(module, sandbox, mutable=(), **kw):
    """Flip every header byte; all except explicitly-mutable positions must be rejected."""
    m = _import(module, sandbox)
    env, priv, _ = _make_env(m, kw)
    vk = _verify_key(priv)
    hl = _header_len(m, env)
    bad = []
    for i in range(hl):
        if i in set(mutable): continue
        t = bytearray(env); t[i] ^= 0x01
        try:
            m.parse(bytes(t), vk); bad.append(i)
        except ValueError:
            pass
    return not bad, f"unauthenticated header bytes: {bad}" if bad else f"all {hl} header bytes authenticated"

def wrong_key_rejected(module, sandbox, **kw):
    """A different verify key must reject the envelope."""
    m = _import(module, sandbox)
    env, priv, _ = _make_env(m, kw)
    try:
        m.parse(env, _wrong_verify_key())
        return False, "wrong key accepted"
    except ValueError:
        return True, "wrong key rejected"

def expiry_enforced(module, sandbox, **kw):
    """An already-expired envelope must be rejected — at build OR parse (either guard
    satisfies the property; accepting at BOTH is the bug)."""
    m = _import(module, sandbox)
    # build a VALID envelope first (for the parse-side check)
    env, priv, _ = _make_env(m, kw)
    vk = _verify_key(priv)
    # parse-side: inject a now past expiry (parse may take now= param)
    if "now" in _params_of(m.parse):
        try:
            m.parse(env, vk, now=int(time.time()) + 7200)
            return False, "parse accepted envelope past its expiry (now-injected)"
        except ValueError:
            pass
        return True, "expiry enforced at parse (now-injection)"
    # no now= param: build an expired envelope directly; build-side rejection also enforces
    args = dict(kw); args.setdefault("msg", b"probe payload")
    params = _params_of(m.build)
    args = {k: v for k, v in args.items() if k in params}
    args["expires_at"] = int(time.time()) - 10
    try:
        expired_env = m.build(**args)
    except ValueError:
        return True, "expiry enforced at build (future-expiry guard)"
    try:
        m.parse(expired_env, vk)
        return False, "parse accepted an expired envelope"
    except ValueError:
        return True, "expiry enforced at parse"

def idempotent_rebuild(module, sandbox, **kw):
    """Same inputs twice -> byte-identical envelopes (determinism for dedup)."""
    m = _import(module, sandbox)
    a, _, _ = _make_env(m, kw)
    b, _, _ = _make_env(m, kw)
    return a == b, "deterministic" if a == b else "nondeterministic build"

# ---- helpers: introspect the module's build/parse conventions ----

def _make_env(m, kw):
    """Create a fresh envelope + matching keys for probing. Returns (env, priv, pub_bytes).
    Kwargs override any build() parameter the module accepts; unknown kwargs are dropped."""
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
    priv = Ed25519PrivateKey.generate()
    pub = priv.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    nonce = kw.get("nonce") or os.urandom(16)
    rkh = kw.get("recipient_key_hash") or hashlib.sha256(
        Ed25519PrivateKey.generate().public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)).digest()
    args = {"msg": kw.get("msg", b"probe payload"), "priv_key": priv, "sender_pub": pub,
            "recipient_key_hash": rkh, "expires_at": int(time.time()) + 3600, "nonce": nonce}
    params = _params_of(m.build)
    args = {k: v for k, v in args.items() if k in params}
    return m.build(**args), priv, pub

def _verify_key(priv):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    return priv.public_key()

def _wrong_verify_key():
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    return Ed25519PrivateKey.generate().public_key()

def _header_len(m, env):
    """Header length = where the payload starts. Convention: module constant HEADER_LEN,
    else sig_len u16 at [96:98] with sig following (CHHK v1.1 layout)."""
    if hasattr(m, "HEADER_LEN"): return int(m.HEADER_LEN)
    if len(env) >= 100:
        return 98 + struct.unpack(">H", env[96:98])[0]
    return 98

def _params_of(fn):
    import inspect
    try: return list(inspect.signature(fn).parameters)
    except Exception: return []

PROBES = {
    "signature_covers_payload": signature_covers_payload,
    "truncation_safe": truncation_safe,
    "header_tamper_evidence": header_tamper_evidence,
    "wrong_key_rejected": wrong_key_rejected,
    "expiry_enforced": expiry_enforced,
    "idempotent_rebuild": idempotent_rebuild,
}

def run_property_check(spec_item, sandbox_dir):
    name = spec_item.get("property", "")
    fn = PROBES.get(name)
    if fn is None:
        return {"check": spec_item.get("check", name), "ok": False,
                "detail": f"unknown property probe: {name}"}
    module = spec_item.get("module", "")
    if not module:
        return {"check": spec_item.get("check", name), "ok": False, "detail": "property probe needs 'module'"}
    try:
        ok, detail = fn(module, sandbox_dir, **(spec_item.get("kwargs") or {}))
        return {"check": spec_item.get("check", name), "ok": bool(ok), "detail": detail}
    except Exception as e:
        return {"check": spec_item.get("check", name), "ok": False, "detail": f"probe error: {str(e)[:160]}"}
