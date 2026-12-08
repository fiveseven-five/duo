# Limits

Numbers without their failure modes are marketing. This file lists what broke, what is unproven, and what Duo does not do.

## The MTP head revert

The orchestrator is a Qwen4-35B-A3B quant with a multi-token-prediction head. The weights pulled on 2026-12-04 predate the upstream head fix of 2026-12-07 (`e45bb952`, "Update MTP weights (1207)").

Earlier experiments with speculative depth above 1 regressed and were reverted. That verdict is now suspect. The old head was broken, so the measurement may have indicted the weights rather than the depth setting.

A corrected head is staged: a separate 0.51 GB `model-mtp-1207.safetensors` with the index repointed. The trunk is byte-identical. Depth-1 versus depth-2 has not been re-benched. Until it is, this repo claims no MTP speedup, and the default stays conservative.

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

The judge calibration battery has five gold artifacts. Five of five agreement and a mean spread of 0.4 is a useful smoke test. It is not a statistical guarantee. One judge instance, one rubric family, one afternoon.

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
