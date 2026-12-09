# Public flip

What goes public, what stays private, and what was checked before the flip.

Status: prepared on branch `public-readiness`. Not flipped. The flip waits on operator approval of `docs/DUO-REPORT.md` and on the MTP controlled re-test result.

## What goes public

| Path | Why it is public |
|---|---|
| `teamloop.py`, `run.sh` | The loop. The claim is the procedure, so the procedure ships. |
| `bench.py`, `calibrate.py` | The two instruments, so a reader can rerun them. |
| `properties.py` | Acceptance probes. Evidence, not decoration. |
| `duo_mcp.py`, `dashboard.py`, `build.py` | Surfaces around the loop. |
| `tests/fuzz_gates.py` | The offline gate fuzzer, 800 cases. |
| `examples/` | Runnable task files, including the bench trio and the rung chain. |
| `docs/ARCHITECTURE.md` | The contract in full. |
| `docs/LIMITS.md` | The failure modes. This is the most important file in the repo. |
| `docs/evidence/` | Bench CSV and snapshots, calibration snapshots, battle ladder, MTP JSONL. |
| `docs/DUO-REPORT.md` | The narrative with every number tied to a file. |
| `README.md`, `LICENSE`, `NOTICE` | Entry point and terms. |

## What stays private

| Path | Why |
|---|---|
| `state/` | Ledger, library, per-task specs, verdicts, reports. Operator working data, and it names real tasks. |
| `queue/*.task` | The live work queue. Not evidence, and it changes hourly. |
| `sandbox/` | Task scratch. Disposable by design. |
| Model weights | 40.6 GB. Never in git. Upstream licences apply. |
| Keys and env files | Read at runtime. Never written by this repo. |

`.gitignore` already excludes all of these. The check is not "add rules", it is "confirm nothing tracked leaks". Today nothing does: `git ls-files` contains no file under `state/`, `queue/`, or `sandbox/`.

## Secrets check

Run before the flip, and rerun on the merged tree.

```bash
./scripts/preflight.sh
git grep -nE "/Users/[A-Za-z0-9._-]+" -- .
PAT=$(grep -oE "PAT='[^']+'" scripts/preflight.sh | cut -d\' -f2)
git log -p --all | grep -nE "$PAT"
```

The credential pattern list lives in `preflight.sh` and is reused here rather than copied, so this document never carries a credential-shaped string of its own.

Findings on 2026-12-09:

- `scripts/preflight.sh`: all five checks pass. No absolute home path, no credential pattern, no env file, no tracked file over 2 MB, 800 fuzz cases clean.
- Working tree: no email address, no hardcoded non-loopback IP, no key material.
- Full history, both commits: the only credential-shaped string is the detection pattern inside `preflight.sh` itself.
- Local paths appear in `docs/LIMITS.md` as `~/models/...` and `~/.omlx/...`. Home-relative, no username. Safe to publish and useful to a reader.

Nothing was found that must be scrubbed. No file was edited to hide a finding, because there was no finding to hide.

## Licence

`LICENSE` is Apache 2.0. `NOTICE` names Will Patterson, copyright 2026, and states that model weights are not distributed and remain under upstream licences. GitHub reports the repository licence as `apache-2.0`.

Recommendation: keep Apache 2.0. It is permissive, carries a patent grant, and does not reach through to artifacts a user builds with the harness. The earlier note about GPL-3 "to match CHHK" is dropped: CHHK's GPL-3 covers its firmware only, with CERN-OHL-S v2 for hardware and CC-BY-SA-4.0 for prose, and a harness that ran the build inherits none of them.

Open item, not changed here: CHHK has no root `LICENSE`. `cookbook/LICENSE.md` covers the kits, but the protocol code under `chhk/` defaults to all rights reserved until a root licence is added. That is the operator's decision.

## Public README outline

The current README already follows this shape. The outline is the contract for the rewrite, so the public page does not drift into a demo page.

1. Title and one paragraph: two local models, one gated factory, the bet on contract over model size.
2. The two engines. Table: role, model, server, port. One machine, sequential phases.
3. The loop. Seven phases in a code block. Three rules: pre-made calls, STAKES manifest, audit precedence.
4. Evidence. The ladder table with the honest frame: it tested CHHK, an artifact Duo built, not the harness in the abstract.
5. Quickstart. `./run.sh test` first, with no models. Then engine start commands, then `gates`, `cycle`, `bench`, `calibrate`, `report`, `dashboard`.
6. Task format. One YAML example, acceptance vocabulary.
7. Layout. One line per file.
8. What this is not. No model, no fine-tune, no cloud, no autonomy on high-risk work.
9. Limits. Link `docs/LIMITS.md` and say to read it before trusting a number.
10. Licence. Apache 2.0. Weights excluded.

Rules for the public page:

- No benchmark number without its file.
- No superlative without a number.
- Every wall-clock figure carries the variance caveat.
- The six build receipts link to evidence, and the device line says one kit assembled, two rendered.

## Flip sequence

1. Operator reads `docs/DUO-REPORT.md` and approves.
2. MTP controlled re-test lands and is reconciled with `docs/LIMITS.md`.
3. Merge `public-readiness` to `main`, push.
4. Clean clone, `./run.sh test`, 800 clean cases.
5. `gh repo edit --visibility public`.
6. Verify README and links on the public page.
7. Portfolio entry the same day. Announce after the CHHK post.
