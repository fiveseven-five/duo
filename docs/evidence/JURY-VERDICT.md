# Duo identity. Blind jury verdict.

Three judges. Three candidates. One rubric each. No version history in the scoring pass.

Artifacts judged as rendered, on #0C0E0C, at 620, 48 and 21 px:

- A. `round3-parametric/duo-mark-connected.svg`, the connected script lockup. One stroke, G1 at eight joins, o closes tangent-matched.
- B. `round3-parametric/duo-mark.svg`, the v13 pen-lift wordmark. Printed d to -700, plain u, o entered at 9 o'clock.
- C. `round2/marks2/o-binary.svg` plus the panel-1 Geist Medium lockup from `binary-lockups.html`.

Renders: `/tmp/jury-A.png`, `/tmp/jury-B.png`, `/tmp/jury-C.png`, `/tmp/jury-C-ladder.png`.

## Scores

Weighted per rubric. Judge 1 type: craft 40, distinctiveness 30, scalability 30. Judge 2 brand: ownability 40, story fit 30, versatility 30. Judge 3 product: legibility 35, UI applicability 35, Geist/chhk coherence 30.

| Candidate | Judge 1 type | Judge 2 brand | Judge 3 product | Mean |
|---|---|---|---|---|
| A connected script | 68 | 62 | 55 | 61.7 |
| B v13 pen-lift | 79 | 78 | 71 | 76.0 |
| C Binary + Geist | 62 | 72 | 73 | 69.0 |

Subscores:

| Candidate | Craft / own / legib | Distinct / story / UI | Scale / vers / cohere |
|---|---|---|---|
| A | 58 / 66 / 45 | 78 / 62 / 52 | 70 / 55 / 70 |
| B | 86 / 78 / 62 | 74 / 82 / 70 | 76 / 74 / 84 |
| C | 66 / 58 / 54 | 62 / 74 / 86 | 58 / 88 / 80 |

Weighted means checked in code. Order: B, then C, then A.
Judge totals are rounded to integers from the weighted subscores. A's Judge 2 total is 61.5 before rounding. A's 61.7 mean uses the rounded judge totals.

## How each judge read it

Judge 1, type director.

- A. The build is immaculate and the drawing is wrong. Eight joins at 0.000 degrees, then the d's stem rises collinear with the bowl's right extreme and the arch reads as an l. A blind read at 620 px returned "olo". Mechanical G1 is not typographic correctness.
- B. The only candidate that reads as its own name at first glance. Correct monoline stress, a real ascender on the d, the u to o transition carried by one stem. The u's left arm is a one x-height stub and the o's closure kinks slightly at 9 o'clock. Small deductions, not failures.
- C. Clean geometry, incoherent weight language. A 3.36 px hairline ring next to an 8.9 px Geist Medium stem and 23 px discs. Three weights in one lockup with nothing to reconcile them. The icon is 112 px tall against a 57.3 px ascender.

Judge 2, brand strategist.

- A. Ownable as a gesture, unownable as a name. A single continuous stroke argues for one hand, one process. It does not say two models, and it cannot be reduced to an icon.
- B. The strongest story in the set. The pen lifts between letters, the second model picks up the stroke. The pen-up cap sits where the operator's own annotation sat. That is a mark that could only come from this factory.
- C. The best surface coverage and the weakest metaphor. Orbit plus two nodes is the stock drawing of "sync". The unequal 35:27 bodies are the honest twist, but the idea is borrowed before it is owned.

Judge 3, product designer.

- A. Fails at the size the product actually uses. At 21 px the arch and trough collapse into a wave. No square icon, no favicon, and the viewBox is flush to the ink on both horizontal edges, so it cannot be padded without editing the file.
- B. Holds at 48. At 21 the d to u gap is 19 units, 0.49 px, and the u melts into the o. Reads "d o", not "duo". Set on Geist metrics, x-height 532, stem 106, so it is literally the typeface it sits beside.
- C. The only candidate built for UI. Baseline, stacked, rule, all-caps, 96/48/21 ladder. Three defects. The lower disc floats 15.9 px above the type baseline, 0.36 of the x-height, so the stated rule is not executed. The lockup gap is 0.67 x-height, loose. At 16 px the ring stroke goes sub-pixel and breaks into gaps.

## Winner

B. 76.0. Seven points over C, fourteen over A.

## Where the winner is weak

- 21 px. The d to u gap is half a pixel at that height. The u dissolves. B is a wordmark, not an icon, and it has no sub-21 regime except the o ring borrowed from A.
- File defect. B's viewBox ends at x 1215.6. The o's ink ends at 1268.6, path 1215.6 plus 53 of stroke. The right half-stroke of the o is clipped in every placement, including the identity sheet. Fix the viewBox to 1268.6 plus padding before this ships.
- The u's left arm is a stub at x-height. At 48 px it reads as a nub rather than a drawn arm.
- No lockup system. B has one arrangement. C has five.

## Self-predictions against result

| Candidate | Self-claim on record | Self band | Jury mean | Delta |
|---|---|---|---|---|
| A | v5 "the pen lift reads"; connected build "vision QA: FINAL", G1 0.0 deg at 8 joins | 90 | 61.7 | -28.3 |
| B | v11 "vision QA FINAL at hero/48/21"; v13 "wordmark is locked" | 88 | 76.0 | -12.0 |
| C | Round-2 Binary gate PASS; identity sheet "passes 16px unmodified" | 86 | 69.0 | -17.0 |

Self bands are inferred from the strength of each claim. None of the three recorded a number.

Two of the three self-claims are contradicted by artifacts on disk.

C's round-2 gate record says PARTIAL, not PASS. `marks2.json`, Binary: "At 21 px the ellipse survives and the near body reads. The far body merges into the curve". Lens is the only PASS in that round. The identity sheet's "passes 16px unmodified" is also false. Rendered at 16 px the ring stroke is sub-pixel and the top arc breaks into gaps.

A's stated self-prediction does not attach to the artifact. The v5 line in the git record is the dropped-d study. The connected mark's own claim is "vision QA: FINAL". Both predicted a finished mark. The blind read did not find one.

B is the best calibrated. It predicted final, delivered a strong wordmark with a known 21 px limit, and the jury found exactly that limit.

## Operator's choice against the jury

Match. B canonical, C as the icon system, A archived. The jury agrees on all three placements.

The agreement is not a rubber stamp. It comes from a split the operator's hybrid already resolves. B wins the brand and type axes. C wins the product axis, 73 to 71, the only axis C takes. A loses on the one thing a wordmark cannot lose, letter identification.

The hybrid is the correct synthesis, not a compromise. B is the mark for headers and hero. C is the mark for favicon, avatar, app tile and dense UI. Neither covers the other's surfaces. The failure mode to avoid is promoting either one to do both jobs.

## If the jury disagreed with the operator

It does not, so this is the nearest honest disagreement. If B's clipped o ships unfixed, the jury's 76 is optimistic. The clip is a half-stroke shear on the mark's most-observed curve, visible at every size, and it is the kind of defect a careful reviewer reads as carelessness rather than style. Fix the viewBox and the score stands. Leave it and the mark loses its right flank in the one place the eye goes first, the o.

## Limits

The judges were blind to version history in the scoring pass. They were not blind to the operator's status labels, which the brief supplied before scoring. Procedural blindness, not true blindness. The match finding is therefore weak evidence of independent agreement.

All three judges are one model in three passes. Independence is by instruction and separate passes, not by separate models.

At 21 px the letter-identification reads are noisy. Only the 620 px reads are treated as evidence. Letter identification at hero size was the single heaviest fact in Judge 1's scoring, and it is the one fact that most cleanly separates the three candidates.
