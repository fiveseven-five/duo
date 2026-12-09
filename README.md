# Duo

Two local models on one machine. A 35B orchestrator writes the spec and grades the work. A 27B executor runs it inside a sandbox. Every phase passes a machine gate. Every phase lands in a ledger.

The bet: execution quality comes from the contract, not from model size. Give a small model exact commands, exact acceptance checks, and a mechanical verifier, and it ships. Give a larger model a paragraph of intent, and it drifts.

This repo is the harness, the evidence, and the honest limits.

## The two engines

| Role | Model | Server | Port |
|---|---|---|---|
| Orchestrator | Qwen4-35B-A3B (oQ4e, MTP head) | oMLX | 8000 |
| Executor | Ternary-Bonsai 2.5 27B (PQ2_0 GGUF) | llama-server | 9931 |

One Apple Silicon machine, 64 GB unified memory. Both engines stay loaded. Phases run sequentially because there is one GPU.

Model weights are not in this repo. Point the harness at any OpenAI-compatible server with `DUO_ORCH_BASE`, `DUO_ORCH_MODEL`, `DUO_EXEC_BASE`, `DUO_EXEC_MODEL`.

## The loop

```
P0 SPEC      orchestrator emits strict JSON: goal, steps, files, acceptance, risk
P1 SPECGATE  schema valid? commands sandbox-safe? seeded inputs present? (one revise)
P2 EXECUTE   executor runs the spec inside sandbox/<task>/ through a tool loop
P3 VERIFY    acceptance checks execute mechanically: exit codes, output needles,
             file existence, property probes
P4 REVIEW    orchestrator grades against the rubric declared before work began
P5 REVISE    mechanical failures become fix instructions (max two rounds, then park)
P6 RECORD    ledger + report; spec/verdict pair enters the few-shot library
```

Three rules make this work.

**Pre-made calls.** The orchestrator emits the literal commands. The executor does not interpret intent; it transcribes and runs. This came from failure. An abstract creative directive produced an empty turn. The same task rewritten as exact commands shipped on the first try.

**STAKES manifest.** Before executing, the executor predicts pass or fail for every acceptance check, the turn count, and the needle risk. The manifest travels with the work to the judge. After verification, `prediction_error` is recorded. The executor is betting on itself, and the bet is scored.

**Audit precedence.** A mechanical check failure outranks any judge opinion. A judge may find the work impressive. A failed check still means revise. Frozen rubrics plus fixed precedence are what make self-prediction meaningful: a stable instrument is a predictable target.

Safety rails: `risk: high` specs park at `awaiting_approval` and never self-approve. Spec commands are checked against a dangerous-command list. File writes are confined to the sandbox by realpath prefix. The MCP surface (`duo_mcp.py`) submits through the same gates, with the same approval rule.

## Evidence

The ladder below tested artifacts Duo built. It tested CHHK, a signed mesh-messaging protocol, not the harness itself. That is the honest framing: the evidence shows what the factory produced under adversarial test.

| Rung | What ran | Result |
|---|---|---|
| L1 simulation chaos | Hypothesis property tests plus in-process relay chaos | 4 defects found and fixed. 131 tests green |
| L2 LAN battle | 12-node mesh, per-link UDP chaos, 2 relay kills, partition and heal, 100 signed envelopes, 60,000 B voice mail, one MCP agent | 13 of 13 battle checks green |
| L5 red team | Fresh adversarial pass against the public claims | 8 exploitable findings closed. 169 tests green, 34 new attack cases |
| Bench | 8 regression runs over 3 fixed tasks | 24 of 24 task runs accepted. 24 of 24 mechanical asserts held |
| Judge calibration | Gold artifacts with known verdicts, graded blind | 5 of 5 agreement. Mean axis spread 0.0, best on record (0.4 on the run before) |
| Self-prediction | Teams predict their own formal scores before scoring | Duo mean error 1.85 points. Opus raw mean error 11.0 |

Details and the underlying reports:

- [`docs/evidence/BATTLETESTS.md`](docs/evidence/BATTLETESTS.md): the ladder, each defect, each check
- [`docs/evidence/CALIBRATION.md`](docs/evidence/CALIBRATION.md): the instrument, the prediction tables, the turn-bias data
- [`docs/evidence/BENCH.md`](docs/evidence/BENCH.md): the bench line, wall-clock variance, history CSV
- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md): the contract in full
- [`docs/LIMITS.md`](docs/LIMITS.md): what broke, what is unproven, what this does not do
- [`docs/DUO-REPORT.md`](docs/DUO-REPORT.md): the whole story with every number and its file

## Quickstart

Requirements: the reference rig is macOS on Apple Silicon with 64 GB or more. The harness itself is plain Python 3.10+ and runs against any OpenAI-compatible server.

```bash
git clone https://github.com/fiveseven-five/duo.git
cd duo

# Works with no models and no network. Fuzzes the spec gates with 800 cases.
./run.sh test
```

To run a real cycle, start the engines first.

```bash
# orchestrator on :8000. oMLX serves every model directory under ~/.omlx/models;
# the harness picks one per request with DUO_ORCH_MODEL.
omlx serve --port 8000

# executor on :9931
llama-server -m ~/models/Ternary-Bonsai-2.5-27B-PQ2_0-mtp.gguf \
  --port 9931 --api-key "$DUO_EXEC_API_KEY" --spec-type draft-mtp

# then
./run.sh gates        # both engines reachable, sandbox writable, keys present
./run.sh cycle        # one full pass over queue/*.task
./run.sh bench        # 3 fixed tasks, scored on identical rubrics
./run.sh calibrate    # judge vs gold artifacts with known verdicts
./run.sh report       # render state/report.md from the ledger
./run.sh dashboard    # read-only local UI on :8091
```

Keys are read at runtime. The orchestrator key comes from `~/.omlx/settings.json` or `DUO_ORCH_API_KEY`. The executor key comes from the live `llama-server` process arguments or `DUO_EXEC_API_KEY`. No key is written to disk by this repo. On a single-user loopback box, omit `--api-key` entirely; the harness sends one only if it finds one.

Copy `examples/queue/*.task` into `queue/` to start. Task format:

```yaml
goal: What the team must accomplish
tag: coding
rubric: |
  The rubric the orchestrator must grade against. Declared before work begins.
acceptance: [{"check": "...", "type": "output_contains", "value": "...", "needle": "..."}]
sandbox_files:
  - name: input.csv
    content: |
      ...
```

## duo-mcp — the factory over MCP

`duo_mcp.py` exposes the loop to any MCP client. Four tools:

- `duo_status` — factory status: queue state, gate health, last bench + calibration.
- `duo_submit_task` — submit a task. Validated behind ALL gates; remote submissions cap at **medium** risk; `high` parks at `awaiting_approval` for the operator.
- `duo_watch_task` — a task's full lifecycle from the ledger: spec, execute turns, verify, review, verdict.
- `duo_report` — the full factory report (per-task verdicts, timings).

Register in an MCP client:

```json
{"mcpServers": {"duo": {"command": "python3", "args": ["/path/to/teamloop/duo_mcp.py"]}}}
```

Safety invariants: the loop's existing gates ARE the boundary; the lockf single-instance lock is respected for GPU-heavy operations; nothing exposes run_task internals, sandbox paths, or approve-file writing.

## Layout

```
teamloop.py      core loop: spec, gates, execute, verify, review, revise, record
properties.py    property probes used as acceptance checks
bench.py         fixed regression battery
calibrate.py     judge calibration against gold artifacts
duo_mcp.py       MCP surface: status, queue, submit, results
dashboard.py     read-only local dashboard
build.py         multi-node build DAG intake
run.sh           single entry point
tests/           offline gate fuzzer
docs/            architecture, limits, evidence
examples/queue/  runnable task files
```

## What this is not

Not a model. Not a fine-tune. Not a cloud service. Not autonomous on high-risk work. Not a claim that two small models beat frontier models at everything. It is a harness that turns one machine into a gated production line, with a ledger you can audit.

Read [`docs/LIMITS.md`](docs/LIMITS.md) before trusting any number here.

## License

Apache 2.0. See [`LICENSE`](LICENSE). Model weights carry their own upstream licenses and are not distributed here.
