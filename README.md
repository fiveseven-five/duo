# Duo

Two-plus local models on one machine. A fine-tuned 30B orchestrator writes the spec and grades the work. A 8B executor runs it inside a sandbox. Every phase passes a machine gate. Every phase lands in a ledger.

The bet: execution quality comes from the contract, not from model size. Give a small model exact commands, exact acceptance checks, and a mechanical verifier, and it ships. Give a larger model a paragraph of intent, and it drifts.

This repo is the harness, the evidence, and the honest limits.

## The engines (2026-12-28)

| Role | Model | Server | Port |
|---|---|---|---|
| Orchestrator | Glimmer-1.5-30B (orch-SFT-merged, MLX-4bit + DFlash2 draft) | oxil | 8000 |
| Executor | Qwen3-8B (4-bit + Arbora DFlash2 draft) | oxil | 8910 |
| Judge | Qwen4-35B-A3B (judge-t22c LoRA-merged) | oxil | 8909 |

One Apple Silicon machine, 64 GB unified memory. Seats wake on demand; the oxil fleet lifecycle reaps idle seats.

The story so far, in receipts:
- **Exec fair run 3-0**: the 8B challenger passed all three tasks where the prior 27B executor failed identically three ways. Smaller won because the harness contract, not the parameter count, is the load-bearing part.
- **Judge swap**: a Qwen4-35B-A3B fine-tune matched the incumbent judge's verdicts 18/18 at 2.5x less memory, and took over the seat.
- **Orch SFT**: three training passes, $3 total. Pass 1 (merge clean), pass 2 taught the data lesson (37 exemplars = memorization), pass 3 (375 machine-gated diverse format exemplars) generalized: novel-format compliance up, token count down 15% versus pre-SFT.
- **Speculative drafting for free**: Apache-2.0 DFlash2 drafters dropped into oxil's loader with zero patches; the exec seat went 47.5 -> 52.3 tok/s sustained.

Model weights are not in this repo. Point the harness at any OpenAI-compatible endpoint.

## Try it (one loop, no tribal knowledge)

```bash
git clone https://github.com/fiveseven-five/duo.git
cd duo
python3 onboard.py          # scan your machine, print your roster
python3 onboard.py --serve --yes   # download weights, serve all three seats, smoke them
```

`onboard.py` measures your machine, applies the seat budget (orch at most 60%
of unified memory, exec and judge 25% each, wake-on-demand), picks the
best-performing oxil-compatible models from a dated curated manifest, serves
them, and writes `~/.duo/onboarding-report.md` with receipts. Training and
seat-swapping live in the internal harness; this tool gets you into the flow.
