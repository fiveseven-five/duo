# Limits

Numbers without their failure modes are marketing. This file lists what broke, what is unproven, and what Duo does not do.

## The MTP head, benched on 2026-12-08

The orchestrator is a Qwen4-35B-A3B quant with a multi-token-prediction head. The weights pulled on 2026-12-04 predate the upstream head fix of 2026-12-07 (`e45bb952`, "Update MTP weights (1207)"). Earlier experiments with speculative depth above 1 regressed and were reverted. That verdict was suspect: the old head was broken.

Two heads were measured on the same three prompts, temperature 0, 700, 700 and 398 completion tokens. The old-head leg is two runs per prompt, the 1207-head leg is three. Medians (raw per-request records, including the MTP depth histogram and cycle timing: [`evidence/mtp-head-20261208.jsonl`](evidence/mtp-head-20261208.jsonl)):

| Prompt | depth-2 accept, old | depth-2 accept, 1207 | tokens per cycle, old | tokens per cycle, 1207 |
|---|---|---|---|---|
| code (700 tok) | 66.6% | 84.8% | 2.36 | 2.70 (+14%) |
| prose (700 tok) | 41.1% | 73.1% | 1.81 | 1.69 (-7%) |
| json (398 tok) | 67.5% | 91.2% | 2.62 | 2.87 (+10%) |

Overall draft acceptance rose from 74.9, 56.6 and 78.4 percent to 84.9, 60.7 and 92.2 percent. The MTP pass fell from 7.5-8.7 percent of cycle time to 3.1-3.6 percent, because fewer drafts are wasted.

So the head fix is real at the draft layer. It lifts the second chained token by 18 to 32 points: code 66.6 to 84.8, json 67.5 to 91.2, prose 41.1 to 73.1. It does not lift tokens per cycle on prose, where the model's own uncertainty dominates.

Three corrections to the earlier text, all measured:

1. The staged head sat in the pull directory (`~/models/...`), not in the directory oMLX serves (`~/.omlx/models/bulletshimeji/...`). The two are separate copies, not hardlinks. Repointing the index in the pull copy changed nothing oMLX would load. The swap has to copy `model-mtp-1207.safetensors` into the served directory and repoint that index. That is now done, with the old index kept at `model.safetensors.index.json.prebench-bak`.
2. `mtp_fixed_depth` in `~/.omlx/model_settings.json` does not take effect on a live server. The server holds per-model settings in memory from process start. A model reload re-reads the weights and the index, not the settings file. Depth cannot be A/B'd by editing the file and calling `/v1/models/<id>/unload` then `/load`.
3. The running default is not depth 1. It is the adaptive controller with a ceiling of 3, and it reaches depths 2 and 3 on its own. Every number above is the adaptive controller's behavior, not a fixed-depth setting.

What this repo claims: the 1207 head raises speculative acceptance at depth 2 by 18 to 32 points on identical prompts, and raises tokens per verify cycle by 10 to 14 percent on code and JSON output. What it does not claim: any end-to-end wall-clock speedup. The old-head leg ran while another build wave held the machine at load average 12 to 15, so its 5 to 21 tokens per second cannot be compared with the 30 to 54 measured after that wave ended. The bench battery itself was aborted in that window, see the bench note below.

Next step for a depth claim: stop the server, set `mtp_fixed_depth` to 1, start it, and repeat the same three prompts, then repeat at 2. The setting is read at model load, so a server restart is the only way to exercise it. Use the app, or `~/.omlx/bin/omlx stop` and `start`, which drive the server over `~/.omlx/control.sock`. Killing the server process and relaunching `python -m omlx.server` by hand does not work: the app's bundled interpreter needs its own environment, and the import fails. Note the engine's own warning: at depth 2 and above, verify forwards route through the verify-shape qmm kernels, whose numerics can differ from the unrouted path at bf16 tail-ULP level.

## Worker-A 3a: the consolidation that did not land

One delegate was given a 64K context and asked to author a multi-file keeper sheet in a single call. It burned roughly 31K tokens on reasoning, then truncated at the provider's 32K completion cap regardless of `max_tokens=64000`. Both attempts cut mid-file-tree. The consolidation node produced 107K characters of thinking and zero content characters. A sibling node in the same brief shipped cleanly, which isolated the cause: not the task, the call shape.

The fix was to split the brief into per-item calls, one file per heading, with a minimal-reasoning instruction. Every item then landed.

The lesson is in the harness now. A large context window is not a large output budget. Scope belongs per call, not per brief. The same reasoning sets the 16-step and 1,600-character limits in the spec gate.

## Bench wall time

The latest bench run is 2.3x slower in total wall clock than the run before it: 882 seconds versus 384. Per task: CSV 455.0 versus 210.7 (2.16x), text pipeline 288.3 versus 84.1 (3.43x), JSON edit 138.8 versus 89.3 (1.55x).

Scores did not move. All three tasks were accepted with 14 of 15 axis points in both runs.

Wall clock on one loaded machine is not a stable metric. Across eight runs the same CSV task ranged from 63.2 to 1,365.5 seconds, a 21x spread with identical inputs. Thermal state, background models, and page cache dominate. Single-run deltas as small as 0.7x mean nothing. The number is tracked because a sustained shift would matter, not because any one run does.

## What the evidence covers

The L1, L2, and L5 reports test CHHK, a signed mesh protocol that Duo built. They prove the factory can produce an artifact that survives property fuzzing, a 12-node chaos battle, and a fresh red team. They do not prove the harness is correct in the abstract.

The ladder is also incomplete. L3 (real radio) and L4 (field weekend) have not run. L6 (ten cold users) is pending. L7 (public canary) has not started. Any claim about hardware range, weather, or strangers on the internet is out of scope.

## What the calibration numbers mean

The judge calibration battery has five gold artifacts. Five of five agreement and a mean spread of 0.0 (the run before it: 0.4) is a useful smoke test. It is not a statistical guarantee. One judge instance, one rubric family, one afternoon.

The headline self-prediction result, Duo mean error 1.85 against Opus raw mean error 11.0, comes from two scored concepts in one round. It is a first reading, not a constant. The comparison also has an honest wrinkle: Opus's normalized prediction on the leader was 0.25 off, better than anything else in the table. Raw prediction error and normalized prediction error are different instruments. Do not quote 1.85 versus 11 as a general capability gap.

## The sandbox is a path jail, not a VM

Writes are confined to `sandbox/<task>/` by `realpath` prefix. Dangerous command patterns are blocked by regex. Acceptance checks cannot escape via `../` or absolute paths.

That is containment, not isolation. Commands run as the local user with that user's network and filesystem reach. A crafted spec that avoids the regex can still read world-readable files, make outbound connections, or consume CPU. There is no container, no seccomp, no network namespace. Do not run untrusted third-party specs on a machine you care about.

## What Duo does not do

- It does not train or fine-tune models. The learning is prompt-level: few-shot retrieval and a lessons checklist.
- It does not guarantee quality. It guarantees that declared checks ran and that their results outrank the judge.
- It does not approve high-risk work. That requires a human writing an approval file.
- It does not replace review of subjective work. The judge grades against a rubric a human froze; the rubric is the ceiling.
- It does not bundle weights. Model licenses are upstream and unverified here.
- It does not run multi-tenant. One operator, one machine, one queue.
- It does not make two small models into frontier models. It makes a small model reliable inside a narrow contract. Outside that contract, capability still tracks model size.


## The controlled re-test, 2026-12-09

The 2026-12-08 night cycle flagged four spec-path anomalies after the 23:05
MTP-1207 head reload. The controlled re-test (four bench runs on an idle
machine, 12 task executions) found and fixed the actual cause before the
battery: two code defects in the spec path — an off-task gate that tested
shell syntax instead of deliverable coverage and rejected the hand-authored
reference spec, and a repair prompt that carried no task and an invalid-JSON
example. Neither defect is the head's work; the head's terser JSON exposed
them. After the patch: zero spec-path failures across twelve executions.

The battery's own result: text_pipeline accepted 4/4 (14-15/15). json_edit
3/4 accepted (13-14/15), one park on variance. csv_stats parked 4/4 (7-9/15)
with adherence 2-3 every run and, in the final run, an explicitly wrong
computed total — a systematic csv-specific executor failure, not variance,
not gate-related. It is the next defect on the list.

Wall-clock legs of the planned depth A/B were confounded by concurrent build
work (load average 10 during leg A run 2) and are not comparable; the
spec-parse rate is load-independent and is the record's basis. The MTP head
stays active: no speedup claimed, no stability regression attributable to it
after the gate fix.
