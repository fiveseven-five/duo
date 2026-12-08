# Release checklist

The repo is prepared. The flip is the operator's call.

## Before the flip

```bash
./scripts/preflight.sh     # paths, credentials, env files, large files, gate fuzzer
./run.sh test              # 800 gate-fuzz cases, no models needed
git log --oneline          # one curated initial commit
```

There is no CI and none is required. `./run.sh test` is the gate: deterministic, offline, zero dependencies.

Optional, needs both engines:

```bash
./run.sh gates
./run.sh cycle
./run.sh bench
./run.sh calibrate
```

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

The repo is private until the flip. Fix, force-push the single commit, re-run preflight. There is no history to rewrite beyond that one commit.
