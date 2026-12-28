# Onboarding tool v1.1 verification

Run date: 2026-12-28 (machine: Apple M1 Max, 64 GB unified, macOS arm64).

Both loops below ran with the MLX Python
(`~/.hermes/tools/python-3.14.9+20261021-darwin-arm64/bin/python3`).
Local weights were pre-staged as cached symlinks under `~/.duo/models/`
(pointed at `~/models/...`) so the serve test exercised loading and
smoke, not a weight download. The pre-existing judge process on 8909 was
reaped before the serve test so `onboard.py` served all three seats
itself.

Unit tests (`python3 -m pytest tests/test_onboard.py -q`): 10 passed.
The connection-refused retry path is covered by a unit test; this live
run did not need a retry (all three seats answered on the first smoke).

## Dry run (no `--serve`)

Command: `python3 onboard.py`

```text
# Duo onboarding report

Machine: Apple M1 Max | 64.0 GB unified | 162.7 GB free | MLX 0.33.0 | backend ready: True

## Seat matrix
| Budget | GB |
|---|---|
| orch max (60%) | 38.4 |
| exec max (25%) | 16.0 |
| judge max (25%) | 16.0 |

wake on demand: True

## Seat roster
| Seat | Model | Mem | Draft | Smoke | tok/s | Retry |
|---|---|---|---|---|---|---|
| orch | Muse-Glimmer-1.5-30B-orch-sft-merged-v2 | 15 GB | Muse-Glimmer-1.5-30B-DFlash2-MLX-4bit | not served | - | - |
| exec | Qwen3-8B-4bit | 5 GB | arbora-qwen3-8b-dflash2-drafter | not served | - | - |
| judge | Qwen4-35B-A3B-judge-t22c | 10 GB | - | not served | - | - |

## Next moves
- Train or swap: the pass-runner and gate-runner live in duo-internal
- Re-run anytime: `python3 onboard.py --yes`
report: /Users/willpatterson/.duo/onboarding-report.md
```

## Full serve test (`--serve --yes`)

Command: `python3 onboard.py --serve --yes`

```text
# Duo onboarding report

Machine: Apple M1 Max | 64.0 GB unified | 162.7 GB free | MLX 0.33.0 | backend ready: True

## Seat matrix
| Budget | GB |
|---|---|
| orch max (60%) | 38.4 |
| exec max (25%) | 16.0 |
| judge max (25%) | 16.0 |

wake on demand: True

## Seat roster
| Seat | Model | Mem | Draft | Smoke | tok/s | Retry |
|---|---|---|---|---|---|---|
| orch | Muse-Glimmer-1.5-30B-orch-sft-merged-v2 | 15 GB | Muse-Glimmer-1.5-30B-DFlash2-MLX-4bit | READY | 0.2 | no |
| exec | Qwen3-8B-4bit | 5 GB | arbora-qwen3-8b-dflash2-drafter | READY | 3.1 | no |
| judge | Qwen4-35B-A3B-judge-t22c | 10 GB | - | READY | 1.3 | no |

## Next moves
- Train or swap: the pass-runner and gate-runner live in duo-internal
- Re-run anytime: `python3 onboard.py --yes`
report: /Users/willpatterson/.duo/onboarding-report.md
EXIT:0
```

Note on the tok/s column: the smoke asks for a one-token reply ("READY",
`max_tokens` 20), so `tokens / wall_seconds` is dominated by first-token
latency, not sustained decode. The column is the measured smoke value,
reported as measured; sustained per-seat numbers live in `docs/evidence/BENCH.md`.
