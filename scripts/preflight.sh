#!/usr/bin/env bash
# Pre-publication checks. Run from the repo root. Exits non-zero on any finding.
set -u
fail=0

echo "[1/5] absolute home paths"
HOMEROOT="$(printf '/%s/' Users)"
if git grep -InE "${HOMEROOT}[A-Za-z0-9._-]+" -- . ':!scripts/preflight.sh' ; then
  echo "FAIL: absolute home path in tracked content"; fail=1
else
  echo "ok: no absolute home paths"
fi

echo "[2/5] credential patterns"
PAT='ghp_[A-Za-z0-9]{20,}|github_pat_|sk-[A-Za-z0-9]{20,}|xox[baprs]-|AKIA[0-9A-Z]{16}|-----BEGIN [A-Z ]*PRIVATE KEY-----|Authorization: Bearer'
if git grep -InE "$PAT" -- . ':!scripts/preflight.sh' ; then
  echo "FAIL: credential-shaped string"; fail=1
else
  echo "ok: no credential patterns"
fi

echo "[3/5] env files and large binaries"
if git ls-files | grep -E '(^|/)\.env($|\.)' ; then
  echo "FAIL: env file tracked"; fail=1
else
  echo "ok: no env files tracked"
fi
big=$(git ls-files -z | xargs -0 -I{} sh -c 'test -f "$1" && s=$(wc -c <"$1") && [ "$s" -gt 2097152 ] && echo "$s $1"' _ {})
if [ -n "$big" ]; then echo "FAIL: tracked file over 2 MB"; echo "$big"; fail=1; else echo "ok: no tracked file over 2 MB"; fi

echo "[4/5] gitignore coverage"
for pat in '.venv' '__pycache__' 'sandbox/' 'state/' '*.gguf'; do
  if ! grep -qF "$pat" .gitignore; then echo "FAIL: .gitignore missing $pat"; fail=1; fi
done
[ "$fail" -eq 0 ] && echo "ok: gitignore covers venv, caches, runtime state, weights"

echo "[5/5] offline tests"
if python3 tests/fuzz_gates.py; then echo "ok: gate fuzzer clean"; else echo "FAIL: gate fuzzer"; fail=1; fi

if [ "$fail" -ne 0 ]; then echo "PREFLIGHT FAILED"; exit 1; fi
echo "PREFLIGHT PASSED"
