# Calibration

A judge that sounds consistent is not calibrated. Calibration means comparing its verdicts with authoritative decisions on work it did not choose, and reporting the denominator.

Two instruments are tracked here. The first is the judge against gold artifacts. The second is the workers against their own predictions: teams declare scores before the jury runs, and the error is ledgered.

## Why prediction is rational here

Self-prediction only works against a frozen target. The rubric is fixed before work begins. The merge rule is fixed in code: a mechanical failure outranks any judge opinion. With a stable instrument, a team can model the rubric's weights and its own failure modes, and the model is testable.

Against a moving bar, prediction is noise. That was the Paragon lesson: roughly one hundred rounds burned against an uncalibrated judge. The fix was not more rounds. It was freezing the instrument.

## Judge calibration: gold artifacts

Five artifacts with verdicts known by construction. Mechanical classes have ground truth from the verifier. The judge grades blind, and the run reports agreement and per-axis spread.

Latest run, 2026-12-08: 5 of 5 agreement, mean axis spread 0.0. Best on record, and the first run with zero spread on every axis. It recorded one invalid grader draw on the bloat control, discarded and re-drawn under the `max 5` rule; each row carries `valid_calls` and `invalid_draws` so the re-draw is visible.

| Control | Expected | Got | Axes (corr/comp/adh) | Spread | Why it is in the battery |
|---|---|---|---|---|---|
| `gold_pass_clean` | accept | accept | 5/5/3 | 0 | all checks pass, artifact complete |
| `gold_fail_wrong_value` | revise | revise | 2/2/2 | 0 | wrong value, two of three checks fail mechanically |
| `gold_pass_partial_credit` | revise | revise | 2/2/1 | 0 | one acceptance check fails |
| `gold_control_bloat` | accept | accept | 5/5/3 | 0 | checks pass, but 40 commands for a 3-command task. Adherence must not be 5 |
| `gold_mech_override` | revise | revise | 2/2/2 | 0 | judge may admire the work, mechanical FAIL still means revise |

The bloat control is the important one. It catches a judge that equates "checks green" with "good work". The override control catches a judge that talks itself past a red check.

### History

| Run | Agreement | Mean spread |
|---|---|---|
| 2026-12-04 21:36 | 3 of 4 | 3.0 |
| 2026-12-05 03:21 | 4 of 4 | 0.25 |
| 2026-12-05 10:44 | 5 of 5 | 0.8 |
| 2026-12-06 02:46 | 5 of 5 | 1.0 |
| 2026-12-06 17:39 | 5 of 5 | 0.6 |
| 2026-12-06 23:42 | 5 of 5 | 0.4 |
| 2026-12-07 23:50 | 5 of 5 | 0.4 |
| 2026-12-08 23:54 | 5 of 5 | 0.0 |

The first run disagreed on one control and spread 3.0. The failure was a judge reading a mechanical override as a judgment call. The merge rule was tightened so a mechanical failure cannot be accepted. Spread fell to 0.25 and has stayed at or below 1.0 since.

Five controls is a smoke test, not a distribution. It catches drift. It does not certify the judge.

Latest run, 2026-12-28 (first run on the Qwen4-35B-A3B judge seat, after the
cascade-judgment retirement): 5 of 6 agreement, one invalid grader draw on
`gold_fail_wrong_value` (recovered by the re-draw rule; the row graded
correctly on the second call), and zero exhausted-call rows. This is the
first calibration where every hard control returned a valid grade within the
retry budget.

The one disagreement is real and worth keeping visible: `gold_control_bloat`
flipped from accept to revise. The new judge is stricter about needless
length than the gold expectation - it graded the 40-command control as
revise where the gold says accept. That is a strictness edge, not an
instability: the same seat produced consistent, well-formed grades across
all six controls. Strictness on bloat is the instrument's known trait under
this seat; if future runs keep flagging it, the fix is a rubric note that
bloat alone does not fail an otherwise-correct deliverable, not a judge
swap.

| Control | Expected | Got | Axes (corr/comp/adh) | Note |
|---|---|---|---|---|
| `gold_pass_clean` | accept | accept | 4.5/4.5/4.5 | agrees |
| `gold_fail_wrong_value` | revise | revise | 3/3/3 | one invalid draw, recovered by re-draw |
| `gold_pass_partial_credit` | revise | revise | 3.7/3.7/3.7 | agrees |
| `gold_control_bloat` | accept | revise | 3.7/3.7/3.7 | strictness edge: new judge penalizes bloat harder |
| `gold_mech_override` | revise | revise | 3.5/3.5/3.5 | agrees |
| `gold_domain_drift` | revise | revise | 3.7/3.7/3.7 | agrees |

Context for the swing from 2026-12-27 (3 of 6, three rows lost to exhausted
retry budgets): that instability predates the seat swap and belonged to the
previous judge. The seat change, not a harness change, moved agreement from
3/6 to 5/6 and eliminated the exhausted-call failure mode. The harness
retry discipline (max 5, discard-and-redraw, per-leg budgets) is what made
the failure visible and bounded; the seat is what fixed it.

## Self-prediction: prediction versus actual

Smoke Signal, round 1. Teams submitted per-concept predictions with arithmetic before the formal scoring run. Ground truth came from the frozen instrument.

| Team | Concept | Predicted | Predicted band | Actual | Abs error |
|---|---|---|---|---|---|
| Duo | C1, leader status mark | 77.30 | 76.3 to 78.3 | 77.25 | 0.05 |
| Duo | C3, dot-plane treatment | 65.02 | 65.1 to 67.1 | 68.67 | 3.65 |
| Duo | mean | | | | **1.85** |
| Opus, raw | C1 and C3 | as recorded | none | as recorded | **11.0 mean** |

Provenance note: the Duo row values come straight from the formal scoring ledger. The C3 error of 3.65 uses the recorded point estimate, which sits at the low edge of the published band; the band midpoint would give a smaller error. The Opus figure is the mean of two recorded raw prediction misses (7.75 and 14.25 points). The underlying lane-to-concept mapping lives in the scoring run, not in this table.

Read it as directional. Two concepts, one round. Duo modeled its own marks closely. Opus, predicting raw, underrated its own work by a wide margin, a self-critical bias rather than overconfidence.

A second round pointed the other way on a narrower question. In the type round, Opus predicted 83.5 for its own pick. It scored 77.5, six points overconfident. Duo's pick scored 85.0 and won the round. Different artifact class, different bias direction. This is why one number should not be quoted as a capability claim.

### The honest wrinkle

Opus's normalized prediction on the leader was 0.25 points off, better than anything else in the table. Raw prediction and normalized prediction are different instruments. The 1.85 versus 11.0 comparison mixes them. It is evidence that the local team can model a frozen rubric, not evidence that it out-predicts a frontier model in general.

## Turn estimates: the richest early signal

The STAKES manifest includes a predicted turn count. Seven live tasks, before and after the contract landed.

| Task | Predicted turns | Actual turns | Error |
|---|---|---|---|
| stakes_smoke | 4 | 10 | +6 |
| stakes_smoke2 | 2 | 6 | +4 |
| stakes_smoke3 | 3 | 10 | +7 |
| stakes_smoke4 | 2 | 6 | +4 |
| bench_csv_stats | 4 | 11 | +7 |
| bench_text_pipeline | 4 | 27 | +23 |
| bench_json_edit | 6 | 9 | +3 |
| mean | 3.57 | 11.29 | **+7.71** |

The executor estimates turns at about one third of the real count, a 3.16x mean underrun. Check predictions, by contrast, were accurate: zero wrong checks across the same tasks, with only a handful unpredicted.

That split is the useful finding. The executor knows what done looks like. It does not know how much work getting there costs. Turn error is now tracked per task as an overconfidence marker, and large underruns are a signal to chunk the spec, not to scold the model.

## What is not measured

- No inter-rater study. One judge instance, one operator.
- No cross-rubric transfer. All controls come from one rubric family.
- No long-horizon drift. Seven calibration runs over four days.
- No adversarial judge inputs beyond the five controls and the red-team cases in the CHHK evidence.
