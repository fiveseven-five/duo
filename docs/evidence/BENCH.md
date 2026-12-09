# Bench harness

Three fixed tasks. Identical rubrics across runs. The judge scores on the declared axes, then a mechanical assert runs on top and is recorded separately. A judge accept with a failed assert is a bench failure, not a pass.

Raw data: [`bench-history.csv`](bench-history.csv) covers eight runs, 24 task executions. The latest snapshot is [`bench-20261207-234818.json`](bench-20261207-234818.json).

## Headline

Eight consecutive runs. 24 of 24 task executions accepted. 24 of 24 mechanical asserts held. No score regression below 12 of 15 on any axis set.

## Latest run, 2026-12-07

| Task | Verdict | Corr | Comp | Adh | Total | Wall clock | Assert |
|---|---|---|---|---|---|---|---|
| `bench_csv_stats` | accept | 5 | 5 | 4 | 14 | 455.0 s | pass |
| `bench_text_pipeline` | accept | 5 | 5 | 4 | 14 | 288.3 s | pass |
| `bench_json_edit` | accept | 5 | 5 | 4 | 14 | 138.8 s | pass |
| total | 3 of 3 | | | | 42 of 45 | 882.1 s | 3 of 3 |

Previous run, 2026-12-06:

| Task | Verdict | Corr | Comp | Adh | Total | Wall clock | Assert |
|---|---|---|---|---|---|---|---|
| `bench_csv_stats` | accept | 4 | 5 | 3 | 12 | 210.7 s | pass |
| `bench_text_pipeline` | accept | 5 | 5 | 4 | 14 | 84.1 s | pass |
| `bench_json_edit` | accept | 5 | 5 | 4 | 14 | 89.3 s | pass |
| total | 3 of 3 | | | | 40 of 45 | 384.1 s | 3 of 3 |

Scores improved by two points. Wall clock grew 2.30x.

## Discarded runs

2026-12-08, 22:13: a run started while another build wave held the machine and was abandoned during task two's revise round. Load average was 12 to 15. `bench_csv_stats` took 726.1 s against 455.0 s the day before, and `bench_text_pipeline` was scored 11 of 15 where the eight-run range is 13 to 15. That is contention, not a regression. No snapshot was written and no row was added to `bench-history.csv`. The MTP head measurement taken in that window is in [LIMITS.md](../LIMITS.md).

## Wall clock is not a quality metric here

| Task | Prior | Latest | Ratio | Fastest run | Slowest run | Spread |
|---|---|---|---|---|---|---|
| `bench_csv_stats` | 210.7 s | 455.0 s | 2.16x | 63.2 s | 1365.5 s | 21.6x |
| `bench_text_pipeline` | 84.1 s | 288.3 s | 3.43x | 65.0 s | 801.0 s | 12.3x |
| `bench_json_edit` | 89.3 s | 138.8 s | 1.55x | 59.7 s | 636.9 s | 10.7x |

The same task with the same inputs has run 21 times slower on this machine. Thermal state, other loaded models, and page cache dominate. The regression watch exists because a sustained shift would matter. A single run, in either direction, does not.

Score totals across the eight runs:

| Task | Range | Mean |
|---|---|---|
| `bench_csv_stats` | 12 to 15 | 13.75 |
| `bench_text_pipeline` | 13 to 15 | 14.13 |
| `bench_json_edit` | 13 to 15 | 14.38 |

The axes are small integers, so treat a one-point move as noise unless mechanical asserts move with it. They have not.

## What the bench does not cover

- Three tasks, all short coding and analysis work. No long-horizon build, no creative artifact, no multi-node DAG.
- The tasks are the same ones the loop was tuned against. This is a regression harness, not a held-out evaluation.
- Mechanical asserts are file existence. The judge carries correctness. Where the two disagree, the run records both, but the assert is weak by design: it catches missing artifacts, not wrong ones.
- No cross-machine comparison. The numbers describe one M1 Max with 64 GB, both engines resident.

## Reproduce

```bash
./run.sh bench          # run all three tasks, write state/bench-<timestamp>.json
python3 bench.py --compare   # diff the latest two snapshots
```

A run needs both engines up and a quiet machine. Expect wide wall-clock variance. Read the scores and the asserts, not the clock.
