# Architecture

One machine. Two engines. Seven phases. A gate between every phase.

```
                 ┌──────────────────────────────┐
   task file ───▶│ orchestrator  Qwen4-35B :8000│
   queue/*.task  └───────────┬──────────────────┘
                             │ strict-JSON spec
                    ┌────────▼────────┐
                    │   P1 SPECGATE   │  schema, dangerous commands, seed gate
                    └────────┬────────┘
                             │ pass
                    ┌────────▼────────┐
                    │ P2 EXECUTE      │  executor Bonsai :9931
                    │ sandbox/<task>/ │  tool loop, bash + write only
                    └────────┬────────┘
                             │ transcript + files
                    ┌────────▼────────┐
                    │ P3 VERIFY       │  mechanical acceptance checks
                    └────────┬────────┘
                             │ results
                    ┌────────▼────────┐
                    │ P4 REVIEW       │  orchestrator grades against frozen rubric
                    └────────┬────────┘
                       accept │ revise
                    ┌────────▼────────┐     ┌──────────────┐
                    │ P6 RECORD       │     │ P5 REVISE    │ max 2 rounds
                    │ ledger+library  │◀────│ fix list     │ then park
                    └─────────────────┘     └──────────────┘
```

The phases run sequentially. One GPU cannot serve two models at once without eviction, and eviction costs more than the wait.

## P0: spec

The orchestrator receives the task, the rubric, a small few-shot block drawn from the library, and a list of lessons mined from previous failed reviews. It must return one JSON object: `goal`, `risk`, `steps[]`, `files[]`, `acceptance[]`, `self_check`. No prose, no markdown fence. `extract_json` tolerates a fence, because models leak them.

Specs are capped at 16 steps and 1,600 characters per command. The executor chunks long writes. A 20,000-character command does not execute; it gets truncated mid-quote and fails in a confusing way.

## P1: spec gate

Mechanical. No model involved.

- Schema: every required key present, `risk` in `low|medium|high`, 1 to 16 steps, at least one acceptance check.
- Acceptance vocabulary: `exit_zero`, `output_contains` (needs a needle), `file_exists`, `property` (needs a module and probe name), `seeded_content`.
- Dangerous commands: `sudo`, `rm -rf /`, `mkfs`, `dd if=`, `shutdown`, `reboot`, `kill -9 1`.
- Seed gate: if a step reads a file that no step writes, that file must be seeded with more than 200 bytes. This kills the hollow-accept class, where the executor cats a missing file, declares success, and the verifier agrees because the check was satisfiable by emptiness.
- Wrong-task gate: every deliverable named in the goal must be written or seeded, and at least half the goal's salient words must appear in step commands or file paths. This kills prompt-shape drift, where the spec builds something plausible but unrelated.

One revise attempt is allowed. A second failure parks the task.

## P2: execute

The executor gets the spec and a tool loop with two tools: `run_cmd` and `write_file`. Commands run with `bash -c` inside `sandbox/<task>/`. Timeout is 120 seconds per command. The loop ends at `max_turns` (18 by default) or when the model stops calling tools.

Executor config that matters:

- `enable_thinking=false`. Bonsai's chat template preserves reasoning by default. On large specs it burned the entire completion budget on hidden reasoning and returned empty content with `finish=length`. Same prompt, thinking disabled: correct tool call in 15 seconds. Small prompts masked the bug, which is why it looked task-size-gated.
- Chunked writes. The harness tells the model to append ~800 characters at a time. One giant heredoc gets truncated by the token budget.

## P3: verify

Mechanical. Each acceptance check runs in the sandbox.

- `exit_zero`: command exits 0.
- `output_contains`: command exits 0 and its stdout contains the needle, case-insensitive.
- `file_exists`: path resolves inside the sandbox after `realpath`. An absolute path or `../` escape fails the check. This was a real fuzz finding: `/etc/passwd` once verified as "ok".
- `seeded_content`: file exists and its sha256 equals the seed the spec carried. The hash is computed from the spec, never trusted from a model-authored field.
- `property`: a named probe from `properties.py` runs against the sandbox module. Probes cover signatures, truncation, header tamper evidence, wrong-key rejection, expiry.

## P4: review

The orchestrator grades correctness, completeness, and adherence against the rubric that was fixed before execution. It returns scores, a verdict, and an `intent_check`: does the artifact serve the goal, not just the letter of the checks.

## Audit precedence

The merge rule is fixed in code, not in a prompt.

1. Any mechanical failure means `revise`. A judge cannot accept past a failed check.
2. A judge may downgrade an all-green result on adherence. It may not upgrade a red one.
3. The judge's rationale is recorded with its scores, so a disagreement can be audited later.

This is what makes the instrument stable enough to predict. Workers can model a frozen rubric with fixed precedence. They cannot model a bar that moves with the judge's mood.

## STAKES manifest

Before P2, the executor states:

- predicted pass or fail for every acceptance check
- predicted turn count
- the needle risk, in one sentence

The manifest travels to P4 with the work. After P3, `prediction_error` computes the mismatch and writes it to the ledger: wrong checks, unpredicted checks, turn error. First finding from live data: the executor predicts checks well and underestimates turns by 2 to 3x. That is a measurable overconfidence marker, and it is now tracked per task.

## P5: revise

Mechanical failures become fix instructions, not a rewritten spec. The executor gets the failing check, the actual output, and the expected output. Two rounds maximum. Then the task parks with a diagnosis. Parks are data, not shame: they name the failure class for the next spec.

## P6: record

Every phase appends to `state/ledger.jsonl`. Accepted spec/verdict pairs enter `state/library.json`. Failed reviews become checklist items injected into future P0 prompts. Top-k retrieval is by task tag. No fine-tuning. The learning is prompt-level and fully auditable. The ledger is also the substrate for a future trace-trained model.

## Approval gate

`risk: high`, or any dangerous command pattern, parks the spec at `awaiting_approval`. Approval is a file: `state/<task>.approved`. A model cannot write that file. The MCP surface cannot write it either. Only the operator can.

## MCP surface

`duo_mcp.py` exposes status, queue listing, submission, and results over stdio. Submitted tasks pass through `parse_task_file`, the wrong-task gate, and the spec gate exactly like local tasks. Input limits are validated before any disk write: task name 64 characters, goal 4,000. A 300-character name once crashed the server with `OSError`.

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `DUO_ORCH_BASE` | `http://127.0.0.1:8000/v1` | orchestrator base URL |
| `DUO_ORCH_MODEL` | `Qwen4-35B-A3B-Uncensored-oQ4e-mtp` | orchestrator model id |
| `DUO_ORCH_API_KEY` | from `~/.omlx/settings.json` | orchestrator key |
| `DUO_EXEC_BASE` | `http://127.0.0.1:9931/v1` | executor base URL |
| `DUO_EXEC_MODEL` | `Ternary-Bonsai-2.5-27B-PQ2_0-mtp.gguf` | executor model id |
| `DUO_EXEC_API_KEY` | live `llama-server` args | executor key |

Any OpenAI-compatible server works. The contract is the harness, not the vendor.

## Cadence

`run.sh cycle` takes the queue. A cron entry or launchd job runs it on a schedule; the kernel lock prevents overlap. `run.sh bench` is the regression battery. `run.sh calibrate` proves the judge still agrees with known verdicts. Both write timestamped JSON into `state/`.
