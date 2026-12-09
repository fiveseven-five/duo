# Release checklist

The repo is prepared. The flip is the operator's call.

## Before the flip

```bash
./scripts/preflight.sh     # paths, credentials, env files, large files, gate fuzzer
./run.sh test              # 800 gate-fuzz cases, no models needed
git log --oneline          # review every commit that will be public
git status --ignored       # confirm state/, queue/, sandbox/ stay out
```

All four must be green. `./run.sh test` is the gate: deterministic, offline, zero dependencies. There is no CI and none is required.

The branch `public-readiness` carries the tree tidy, the licence check, and this checklist. Merge it to `main` before flipping:

```bash
git switch main
git merge --ff-only public-readiness
git push origin main
```

History is three commits after the merge. Two are the original curated commits, one is the public-readiness pass. Nothing in history needs rewriting; the secrets scan covers every commit, not just the tip.

## Gates that are not code

- Operator approval of `docs/DUO-REPORT.md`.
- The MTP controlled re-test result. If it contradicts the 18 to 32 point acceptance gain in `docs/LIMITS.md`, that section and the report change before the flip.
- A clean clone plus `./run.sh test` on the merged tree.

## Flip

```bash
gh repo edit fiveseven-five/duo --visibility public --accept-visibility-change-consequences
gh repo edit fiveseven-five/duo --description "Two local models, one gated factory: a 35B orchestrator and a 27B executor with mechanical verification."
```

## After the flip

- Confirm the README renders and every relative link resolves.
- Clone into a clean directory and run `./run.sh test`. It must pass with no models and no network.
- Add the Duo entry to the portfolio site the same day.
- Announce after the CHHK post, not before.

## If something is wrong

The window between merge and flip is the last clean point. If a problem appears after the flip, fix forward with a normal commit. Do not force-push a public branch to hide a mistake; a corrected commit with an honest message is cheaper than a rewritten history someone may have cloned.

## Optional, needs both engines

```bash
./run.sh gates
./run.sh cycle
./run.sh bench
./run.sh calibrate
```
