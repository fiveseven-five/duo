# Duo. The report.

Status: pre-flip. The operator approves this document before the repository goes public. The MTP controlled re-test is running now; its result lands before the flip.

Repo: `github.com/fiveseven-five/duo` (private until approval). Evidence paths below resolve there on `main`.

## 1. What Duo is

Two local models on one machine. The 35B orchestrator writes the contract. The 27B executor builds to it. A mechanical gate decides what ships.

The bet is narrow and testable: execution quality comes from the contract, not from model size. Give a small model exact commands, exact acceptance checks, and a verifier it cannot argue with, and it ships. Give a larger model a paragraph of intent, and it drifts.

| Role | Model | Server | Port |
|---|---|---|---|
| Orchestrator | Qwen4-35B-A3B (oQ4e, MTP head) | oMLX | 8000 |
| Executor | Ternary-Bonsai 2.5 27B (PQ2_0 GGUF) | llama-server | 9931 |

Seven phases. A gate between every phase. One GPU, so phases run in sequence.

```
P0 SPEC      orchestrator emits strict JSON: goal, steps, files, acceptance, risk
P1 SPECGATE  schema, dangerous commands, seed gate, wrong-task gate. One revise.
P2 EXECUTE   executor runs the spec in sandbox/<task>/ through a two-tool loop
P3 VERIFY    acceptance checks execute mechanically: exit code, needle, file, hash, property
P4 REVIEW    orchestrator grades against the rubric frozen before work began
P5 REVISE    mechanical failures become fix instructions. Two rounds, then park.
P6 RECORD    ledger + report; spec/verdict pair enters the few-shot library
```

Limits that are code, not advice: 16 steps per spec, 1,600 characters per command, 18 executor turns, 120 seconds per command, 2 revise rounds. High-risk specs park at `awaiting_approval` and only an operator-written file releases them.

The three rules that make it work:

- Pre-made calls. The orchestrator emits literal commands. The executor transcribes and runs. This came from a failure: an abstract creative directive produced an empty turn; the same task as exact commands shipped first try.
- STAKES manifest. The executor predicts pass or fail for every check and the turn count before it starts. The prediction travels with the work and is scored after verification.
- Audit precedence. A mechanical failure outranks any judge opinion. The merge rule is code, not a prompt. A judge may downgrade green work. It may not upgrade red work.

Read: [`docs/ARCHITECTURE.md`](https://github.com/fiveseven-five/duo/blob/main/docs/ARCHITECTURE.md).

## 2. What it built

Six artifacts. Five were built inside the loop. The sixth is the instrument that grades the loop.

| Artifact | What shipped | Numbers | Evidence |
|---|---|---|---|
| CHHK protocol | Signed, store-and-forward mesh mail for networks that lose packets | 169 tests green, 13 of 13 mesh checks on 12 nodes, 8 of 8 red-team findings closed, 34 new attack cases, 100 envelopes and 150 voice chunks in the full-shape run | [`docs/evidence/BATTLETESTS.md`](https://github.com/fiveseven-five/duo/blob/main/docs/evidence/BATTLETESTS.md) |
| Geist Pixel Square | A pixel face drawn on the device's own 128 by 64 grid, three cuts, OFL | 3 cuts, 1 OFL licence, integer scales only | [`chhk/sitev2/fonts`](https://github.com/fiveseven-five/chhk/tree/main/sitev2/fonts) |
| Three devices | Hail, T3, Field. One parametric Python generator, three sizes, one photography recipe | $19.24 to $25.04 per kit with voice ($20.60 to $26.40 all in), 3 of 3 renders pass QA, 1 kit assembled, 2 rendered | [`chhk/cookbook`](https://github.com/fiveseven-five/chhk/blob/main/cookbook/VOICE-KIT.md) |
| The site | One static page, brand kit, working cohort form on D1 | 360 to 1440 px, no horizontal scroll, form writes to D1 | [`chhk/sitev2`](https://github.com/fiveseven-five/chhk/tree/main/sitev2) |
| Voice | A 40 second note chunked, signed per chunk, reassembled over a lossy mesh | 150 chunks, 150 of 150 delivered, 0 corrupt accepted, 60,000 B | [`chhk/docs/VOICE.md`](https://github.com/fiveseven-five/chhk/blob/main/docs/VOICE.md) |
| Calibration instrument | Five gold artifacts with known verdicts, graded blind, plus self-prediction scoring | 8 runs, latest 5 of 5 agreement at 0.0 spread | [`docs/evidence/CALIBRATION.md`](https://github.com/fiveseven-five/duo/blob/main/docs/evidence/CALIBRATION.md) |

The typeface is the clearest single result. The executor drew letterforms for a screen with 1,024 pixels and read the grid constraint better than the brief did. In the type round it predicted 84 to 86 for its own pick and scored 85.0. Opus predicted 83.5 for its pick and scored 77.5. One round, one artifact class. Directional, not general.

The devices are three renders, not three products. One kit has been assembled. The other two are specified and rendered. That distinction is in every place the devices are named.

## 3. The receipts

### Bench

Eight runs over three fixed tasks, identical rubrics, a mechanical assert on top of every judge verdict.

| Task | Runs | Score range | Mean | Latest wall clock |
|---|---|---|---|---|
| `bench_csv_stats` | 8 | 12 to 15 | 13.75 | 455.0 s |
| `bench_text_pipeline` | 8 | 13 to 15 | 14.13 | 288.3 s |
| `bench_json_edit` | 8 | 13 to 15 | 14.38 | 138.8 s |

24 of 24 task executions accepted. 24 of 24 mechanical asserts held. Total measured wall clock across the 24 executions: 6,450.7 s, or 1.79 hours.

Wall clock is not a quality metric here. The same CSV task with the same inputs has ranged from 63.2 s to 1,365.5 s across the history, a 21.6x spread. Thermal state, co-resident models, and page cache dominate.

Evidence: [`docs/evidence/BENCH.md`](https://github.com/fiveseven-five/duo/blob/main/docs/evidence/BENCH.md), raw rows in [`bench-history.csv`](https://github.com/fiveseven-five/duo/blob/main/docs/evidence/bench-history.csv).

### Calibration

A judge that sounds consistent is not calibrated. The battery grades five gold artifacts blind and compares to verdicts known by construction.

| Run | Agreement | Mean axis spread |
|---|---|---|
| 2026-12-04 21:36 | 3 of 4 | 3.0 |
| 2026-12-05 03:21 | 4 of 4 | 0.25 |
| 2026-12-05 10:44 | 5 of 5 | 0.8 |
| 2026-12-06 02:46 | 5 of 5 | 1.0 |
| 2026-12-06 17:39 | 5 of 5 | 0.6 |
| 2026-12-06 23:42 | 5 of 5 | 0.4 |
| 2026-12-07 23:50 | 5 of 5 | 0.4 |
| 2026-12-08 23:54 | 5 of 5 | 0.0 |

The 0.0 run is the best on record and the first with zero spread on every axis. It also recorded one invalid grader draw on the bloat control, discarded and re-drawn; the snapshot carries `valid_calls` and `invalid_draws` per row, so the re-draw is visible rather than hidden.

Five controls is a smoke test. It catches drift. It does not certify the judge.

Evidence: [`docs/evidence/CALIBRATION.md`](https://github.com/fiveseven-five/duo/blob/main/docs/evidence/CALIBRATION.md), snapshot [`calibration-20261208-235444.json`](https://github.com/fiveseven-five/duo/blob/main/docs/evidence/calibration-20261208-235444.json).

### The MTP experiment

The orchestrator has a multi-token-prediction head. The weights pulled on 2026-12-04 predate the upstream fix of 2026-12-07 (`e45bb952`, "Update MTP weights (1207)"). Earlier depth-above-1 experiments regressed, and that verdict was suspect: the old head was broken.

Two heads, three prompts, temperature 0, 700, 700 and 398 completion tokens.

| Prompt | Draft accept, old | Draft accept, 1207 | Tokens per cycle, old | Tokens per cycle, 1207 |
|---|---|---|---|---|
| code (700 tok) | 66.6% | 84.8% | 2.36 | 2.70 (+14%) |
| prose (700 tok) | 41.1% | 73.1% | 1.81 | 1.69 (-7%) |
| json (398 tok) | 67.5% | 91.2% | 2.62 | 2.87 (+10%) |

Draft acceptance rose 18 to 32 points at depth 2: code +18.2, json +23.7, prose +32.0. MTP pass time fell from 7.5 to 8.7 percent of cycle time to 3.1 to 3.6 percent, because fewer drafts are wasted.

What is claimed: the fix is real at the draft layer, and tokens per verify cycle rise 10 to 14 percent on code and JSON.

What is not claimed: any end-to-end wall-clock speedup. The old-head leg ran while another build wave held the machine at load average 12 to 15, so its 5 to 21 tokens per second cannot be compared with the 30 to 54 measured after the wave ended. That leg is discarded as confounded. The bench battery itself was aborted in that window: one task at 726.1 s against 455.0 s the day before, one at 11 of 15 where the eight-run range is 13 to 15. Contention, not regression. No snapshot, no CSV row.

Evidence: [`docs/LIMITS.md`](https://github.com/fiveseven-five/duo/blob/main/docs/LIMITS.md), raw per-request records in [`mtp-head-20261208.jsonl`](https://github.com/fiveseven-five/duo/blob/main/docs/evidence/mtp-head-20261208.jsonl).

### Self-prediction

Both systems wrote a score for their own work before the judge ran. Same rubric, same five controls.

| Team | Concept | Predicted | Actual | Absolute error |
|---|---|---|---|---|
| Duo | C1 leader mark | 77.30 | 77.25 | 0.05 |
| Duo | C3 dot-plane | 65.02 | 68.67 | 3.65 |
| Duo | mean | | | 1.85 |
| Opus, raw | C1 and C3 | as recorded | as recorded | 11.0 mean |

Two concepts, one round. Read it as directional.

Turn prediction is the richer signal. Seven live tasks: mean predicted 3.57 turns, mean actual 11.29, a 3.16x underrun. Check prediction was accurate over the same tasks, zero wrong checks. The executor knows what done looks like. It does not know what getting there costs. Turn error is now a per-task overconfidence marker.

Evidence: [`docs/evidence/CALIBRATION.md`](https://github.com/fiveseven-five/duo/blob/main/docs/evidence/CALIBRATION.md).

## 4. The honesty spine

Three rules govern every number in this report.

1. Prediction before result. A band is recorded, then the run happens, then the error is published, win or lose. The MTP table above exists because the earlier verdict was published and then contradicted by better data.
2. Negative results stay. The old MTP head stayed in the table as the comparison leg. The fused-into-curve Binary mark stayed in its own geometry sheet as a PARTIAL gate. The Worker-A consolidation failure stayed in LIMITS with its token counts: roughly 31K reasoning tokens, 107K characters of thinking, zero content characters. The fix, per-item calls, is in the harness.
3. Scope is named. The battle ladder tests CHHK, an artifact Duo built. It does not prove the harness correct in the abstract. L3 real radio, L4 field weekend, L6 ten cold users, and L7 public canary have not run. The mesh ran on loopback UDP. No antenna claim appears anywhere.

Known weaknesses, stated plainly:

- The sandbox is a path jail, not a VM. No container, no seccomp, no network namespace. A spec that avoids the regex can still read world-readable files.
- The judge has one instance, one rubric family, five controls, eight runs over five days. No inter-rater study, no cross-rubric transfer.
- The 1.85 versus 11.0 comparison mixes raw and normalized predictions. Opus's normalized miss on the leader was 0.25 points, better than anything in the table. The number is evidence that a local team can model a frozen rubric, not a general capability gap.
- Bench tasks are the ones the loop was tuned against. This is a regression harness, not a held-out evaluation.
- Mechanical asserts are file existence. The judge carries correctness.

Read: [`docs/LIMITS.md`](https://github.com/fiveseven-five/duo/blob/main/docs/LIMITS.md).


### The wobble the gate caught (2026-12-08/09)

The MTP-1207 head went in at 23:05. The night cycle then logged four spec-path
anomalies. A controlled re-test was queued; on an idle machine, its own spec
run failed the same way: the off-task gate fired on the deliverable, and the
repair round returned output that could not be parsed.

The diagnosis found two code defects, not a model problem. The off-task gate
tested shell redirection syntax instead of deliverable coverage, and its
threshold was sized for short goals: it rejected the hand-authored reference
spec for its own re-test. The repair prompt carried no task, no failing spec,
and a schema example that was itself invalid JSON. The 1207 head did not create
either defect. It exposed them: the new head emits terser JSON, and terse specs
fail a gate that rewards prose.

The patch: the gate now tests mention, not redirection; the coverage threshold
is capped; the repair prompt carries the task, the failed spec, the reasons, and
one literal valid example; nothing parks — every failure recovers to the
mechanical fallback. The gate caught the factory's own tooling failing. The
factory diagnosed its own gate. The receipts stay clean because the failure and
the fix are both in the record: `docs/LIMITS.md`, `state/spec-wobble-diagnosis.md`.

The parse wobble itself stays head-correlated by observation (four anomalies
post-reload, none before), stated as correlation: four runs is evidence, not
proof, and no A/B was possible before the fix.

## 5. The identity

The mark is Binary. One ellipse, two bodies, half a turn apart.

| Parameter | Value |
|---|---|
| Orbit | rx 44, ry 26, stroke 17 |
| Stations | -58 degrees, 122 degrees (antipodal) |
| Disc radii | 28.0 and 21.63 |
| Body ratio | 35:27 = 1.2963, the models' own parameter ratio |
| Mass center | (+14.1, -22.6), compensation -0.55x, translate (-7.8, +12.4) |
| 21 px gate | PARTIAL. The far body merges into the curve. |

The ring breaks behind each body, never between them. The path reads as shared, not severed. The disc ratio is not taste. It is the two models that built everything else on this machine.

Type is Geist Medium, wght 500, tracking -3 percent. Prose and interface in Geist, figures in Geist Mono, the device in Geist Pixel Square.

Palette is Orbit, locked 2026-12-08. Space `#0B0C10`, panel `#15161C`, ink `#E8E6E1`, amber `#E5A44C` at 9.07:1 on space, echo `#8FB8D8` at 9.32:1. The two accents are the two bodies: amber for the orchestrator and the primary verdict, echo for the executor and distant signals. Accents are rationed to 3 to 15 percent of surface. Duo never uses CHHK's lime. CHHK never uses amber or echo.

### The jury, and the override

A blind three judge panel scored three candidates on 2026-12-08:

| Candidate | Judge 1 type | Judge 2 brand | Judge 3 product | Mean |
|---|---|---|---|---|
| B, v13 pen-lift wordmark | 79 | 78 | 71 | 76.0 |
| C, Binary plus Geist | 62 | 72 | 73 | 69.0 |
| A, connected script | 68 | 62 | 55 | 61.7 |

The jury put the script wordmark first at 76.0. That wordmark is not the identity. The operator locked Binary plus Geist Medium, and archived the script after seven iterations.

The override is recorded because it is a real disagreement, not a refinement.

- The wordmark wins brand and type. It loses the one thing a mark cannot lose: at 21 px the d to u gap is 0.49 px and the letters melt. It also has no icon. There is no favicon, no avatar, no app tile in a wordmark.
- Binary wins the product axis, 73 to 71, the only axis it takes. It reduces to an icon at any size, and its geometry comes from the models' own ratio.
- Binary is not clean either. Its own 21 px gate is PARTIAL, the far body merging into the curve. The operator shipped a documented partial rather than an undocumented clip.

The jury also caught a file defect the earlier self-review missed: the winning wordmark's viewBox ended at x 1215.6 while its ink ran to 1268.6, clipping the o's right half stroke in every placement. That finding is the strongest argument for the panel. Self-claims of "vision QA FINAL" are not evidence.

Lessons carried out of the archive:

- Mechanical G1 joins at 0.000 degrees do not prove letter identification. A blind read at 620 px returned "olo".
- A continuous stroke argues for one hand. It does not say two models, and it cannot become an icon.
- Seven iterations of craft do not fix a size regime the form cannot serve.
- The pen-lift metaphor was the best story in the set. It still did not survive the 21 px gate. Story is not a shipping criterion.

Evidence: [`JURY-VERDICT.md`](https://github.com/fiveseven-five/duo/blob/main/docs/evidence/JURY-VERDICT.md), copied into the evidence pack; the brand source (identity sheet, geometry sheet, palette tokens) is held in the internal repo. The archived build logs sit under `brand/duo/archive/wordmark-script/`.

## 6. What it costs

Hardware. One MacBook Pro 16, M1 Max, 10 core CPU, 32 core GPU, 64 GB unified memory, 1 TB SSD (MacBookPro18,2). Launch list price for that configuration in October 2021: $3,899. Today's used market for the same configuration is roughly $1,300 to $1,500. No cluster, no rental, no fine-tune.

Storage. Orchestrator weights: 33 GB on disk, including the 486 MB 1207 MTP head and the pre-fix index kept as a backup. Executor weights: 7.6 GB, a 7.0 GB PQ2_0 GGUF plus a 600 MB mmproj. Total: 40.6 GB of local weights.

Power. Not metered at the wall. The estimate uses the published whole-system load average for this exact machine, 94 W, and the published idle of 16.4 W. At 94 W, the 24 bench executions (6,450.7 s) consumed 0.168 kWh. At the US average residential rate of about $0.17 per kWh, the entire bench history cost about 3 cents of electricity. An hour of loaded work is 0.094 kWh. A peak stress draw of 135 W is possible; the 140 W adapter covers it.

Time. The ledger opens 2026-12-04 20:31 and the last recorded event is 2026-12-09 09:13, so 4.5 calendar days. Inside that window: 125 task starts, 77 executions, 35 revise rounds, 17 parks, 24 bench executions, 8 calibration runs. The harness ran while the brand work was being drawn, so calendar time overstates machine time. Measured machine time in the bench alone is 1.79 hours.

The real cost is not compute. It is the contract authoring and the gate tuning, which happened inside the same 4.5 days and produced 17 parks. Parks are where the harness learned.

## 7. Licence

What the repository actually carries: Apache License 2.0, full text in `LICENSE`, plus a `NOTICE` naming Will Patterson, copyright 2026. GitHub reports the repository licence as `apache-2.0`. Nothing needs to be applied.

Recommendation: keep Apache 2.0. It is permissive, patent-granting, and compatible with the way this harness is meant to be used, which is pointing it at any OpenAI-compatible server and reading the evidence. It also avoids implying that the harness imposes a licence on artifacts a user builds with it.

Two honest notes:

- An earlier planning document suggested GPL-3 "to match CHHK". CHHK's GPL-3 covers its firmware only; its hardware is CERN-OHL-S v2 and its prose CC-BY-SA-4.0, stacked in `cookbook/LICENSE.md`. None of those reach a harness that ran the build, so there is nothing to match.
- The weights are not distributed and carry their own upstream licences. `NOTICE` says so. Geist and Geist Pixel Square are SIL Open Font License 1.1; the OFL text sits beside the fonts in the CHHK repo.

The root licence question is separate. CHHK has no root `LICENSE`, so GitHub reports no licence for that repository even though `cookbook/LICENSE.md` stacks CERN-OHL-S v2, GPL-3.0, and CC-BY-SA-4.0 for the kits. The protocol code under `chhk/` defaults to all rights reserved until a root licence says otherwise. That is the operator's call, and it is not changed here.

## 8. Public flip status

Branch `public-readiness` carries the tidy, the licence check, the secrets scan, and this report. It merges to `main` after operator approval and after the MTP re-test result lands.

What goes public: the harness (`teamloop.py`, `bench.py`, `calibrate.py`, `dashboard.py`, `duo_mcp.py`, `build.py`, `properties.py`, `run.sh`), `tests/`, `examples/`, and all of `docs/` including the evidence pack and raw JSONL. Licence and NOTICE travel with it.

What stays private: `state/` (ledger, library, per-task specs and verdicts, reports), `queue/*.task` (the operator's work queue), `sandbox/` (task scratch), model weights, keys, and any client material. `.gitignore` already excludes all of these. Nothing tracked today is runtime noise.

Secrets check: `scripts/preflight.sh` passes all five checks. A manual scan of the working tree and of every commit in history found no key, token, private key block, email address, or hardcoded IP. Paths in `LIMITS.md` are home-relative (`~/models`, `~/.omlx`), never absolute with a username. The only credential-shaped string in the repository is the detection pattern inside `preflight.sh` itself.

Gates still open before the flip:

- Operator approval of this report.
- The MTP controlled re-test result. If it contradicts the 18 to 32 point acceptance gain, section 3 changes before anything ships.
- A clean clone plus `./run.sh test` on the public tree, which must print 800 clean cases with no models and no network. It does today on this tree.
- `gh repo edit` is the last step, and only the operator runs it.

Details: [`docs/PUBLIC-FLIP.md`](https://github.com/fiveseven-five/duo/blob/main/docs/PUBLIC-FLIP.md), [`docs/RELEASE-CHECKLIST.md`](https://github.com/fiveseven-five/duo/blob/main/docs/RELEASE-CHECKLIST.md).

## Evidence index

| Claim | File |
|---|---|
| Loop design, phases, limits | `docs/ARCHITECTURE.md` |
| Bench line, wall clock, history | `docs/evidence/BENCH.md`, `docs/evidence/bench-history.csv` |
| Judge calibration, self-prediction, turns | `docs/evidence/CALIBRATION.md` |
| Calibration snapshot, 2026-12-08 | `docs/evidence/calibration-20261208-235444.json` |
| Battle ladder, fuzz, red team | `docs/evidence/BATTLETESTS.md` |
| MTP measurement, raw records | `docs/LIMITS.md`, `docs/evidence/mtp-head-20261208.jsonl` |
| Failure modes and scope | `docs/LIMITS.md` |
| Identity, geometry, jury | `docs/evidence/JURY-VERDICT.md`; brand sources `brand/duo/identity-sheet.html`, `brand/duo/binary-geometry.html` (internal repo) |
| Palette | `docs/evidence/orbit-tokens.json` |
| Script archive and build logs | `brand/duo/archive/wordmark-script/` (internal repo) |

One rule for reading this document: every number has a file behind it, and every file has a date. If a number here disagrees with its file, the file wins.
