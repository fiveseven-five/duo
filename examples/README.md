# Example tasks

Copy any file into `queue/` and run `./run.sh cycle`.

```bash
mkdir -p queue
cp examples/queue/rung1_poem.task queue/
./run.sh cycle
```

Task format is flat `key: value`, with structured fields as single-line JSON:

```yaml
goal: What the team must accomplish
tag: coding
rubric: |
  Rubric the orchestrator grades against. Fixed before execution.
acceptance: [{"check": "out.txt exists", "type": "file_exists", "value": "out.txt"}]
sandbox_files:
  - name: input.csv
    content: |
      a,b
      1,2
after: rung1_poem      # optional: hold this task until another .done exists
```

Acceptance types: `exit_zero`, `output_contains` (needs `needle`), `file_exists`, `property` (needs `module`), `seeded_content`.

The `bench_*` files are the regression battery, also run by `./run.sh bench`. The `rung*` files are a dependency chain: each declares `after:` the previous one, so a single `cycle` runs them in order.
