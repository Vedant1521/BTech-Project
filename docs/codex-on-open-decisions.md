# Should we freeze the overlap study on 17 January 2027?

**Only after three repairs and a human check.** Keep the prospective experiment. Its strongest question is whether solo runs help a tester spend a limited test budget. A correct average alone cannot answer that question.

Line references use revision `8eb9bc9`. **R** = [rules draft](order-study-rules-draft.md), **P** = [program](order-study-program.md), **M** = [invented outcomes](made-up-results.md), **T** = [live trial](live-trial-protocol.md). A–G below are hypothetical (M11–29). I recorded my choices before reading M111–135 (`runs/codex/choices-before-comparison.md:1–15`).

## Decisions

| Question | My choice | Confidence | What would change my mind |
|---|---|---|---|
| 1. Mean agreement only | Limit the claim to the mean | High | Better held-out pair scores |
| 2. Passes only before Holm | Inconclusive | High | A different family justified before data |
| 3. Misses among 200 | One refutes complete detection | High | A representative recall study for a weaker claim |
| 4. Refusals worth paying for | No universal limit | High | A user's explicit costs |
| 5. Checks increase damage | Test both directions | High | A separate prespecified safety test |
| 6. ICSE or EMSE | Extend D and G first | Medium | Replicated, decision-relevant evidence |
| 7. Ten points | Coarse agreement only | Medium | Evidence that a tester tolerates that loss |
| 8. Ties a simple filter | Measurement can stand alone | Medium | Only an unaudited aggregate remains |
| 9. Judge disagreements | Pause at two flags or one severe miss | Medium | A costed validation plan |
| 10. Nemotron | Replicate all WorkBench stages | Medium | Insufficient hours after Qwen |
| 11. Customer and limits | Scripted customer, keep caps | Medium | Frequent truncation or misleading consent |
| 12. Other blockers | Sampling, replay, sessions | High | Corrected code and coverage checks |

## Proposed rule text

Each quoted sentence is my proposed wording. The other text explains the trade-off.

**1. Mean versus pair.** Opposite errors cancel. Mock C even loses to the constant (M54). A mean still helps capacity planning. The current constant averages the forecasts (`scripts/study_together.py:749–766`).
“Report mean agreement separately and describe better pair probabilities only when the paired Brier improvement over the frozen constant has a positive lower 95% limit on held-out runs, labelled secondary.”

**2. Multiplicity.** Adjustment loses power, especially if L2 is unavailable. Changing the family after seeing results would make the claimed protection unreliable (R88,116).
“Test the two prespecified claims using Holm at 5%, first at 2.5% and then at 5% only if the first passes, assigning unavailable tests p = 1 and calling nominal-only findings inconclusive.”

**3. Misses.** Five misses could come from one pair or five. Even zero affected pairs in 20 gives a one-sided 95% upper limit of 13.9% under independent representative pair sampling. The greedy task exclusions complicate that assumption (R99, `scripts/study_together.py:93–118`). One miss can still coexist with useful prioritization.
“Report missed silent errors and affected pairs separately by predicted-news stratum, withdraw any complete-detection claim at the first verified miss and infer no population recall from zero misses.”

**4. Cost.** A cap simplifies adoption, but costs differ. Mock A implies about 28.3 needlessly refused runs per net damaged run avoided (107.4/3.8, M68). Count each refused run once (P295–298).
“Report prevented and newly damaged runs, needless refusals and extra replies per 100,000, giving the break-even ratio only for a positive net reduction and making no deployment recommendation without declared costs.”

**5. Harm.** A two-sided test costs some sensitivity to benefit. The implementation currently tests help only (`scripts/study_checks.py:158–159,206` and `scripts/run_order_study.py:537–546`).
“Use one two-sided L3 test in Holm, calling checked minus unchecked damage harmful above zero, beneficial below zero and unresolved otherwise by the adjusted interval, and report new damage regardless of significance.”

**6. Venue.** A negative result can be useful. Weak measurement remains weak in a journal. My judgment assumes sound validation (M13–21,36–42,52–58,68–74).
“Target ICSE for A or B, C with robust mitigation, E with a replicated explanation, or F with a demonstrated trade-off, and extend D, G and the remaining weak versions before considering EMSE.”

**7. Tolerance.** A ten-point tolerance permits one more failure per ten tests. Five is my proposed practical target, without user cost data. Tightening the main test would sacrifice power. Under the planning assumptions below, even doubling repetitions at 20 pairs gives only about 1.7% power for five points.
“Keep 1,000 overlaps and 1,200 fresh solos, call a Holm pass inside ±10 points coarse mean agreement only, show ±5 as sensitivity and withhold practical accuracy claims unless that tighter interval criterion holds.”

**8. Simple filter.** A cheap tie weakens the added-value argument. A verified measurement of damage after news or the cost of prevention can still guide engineering (R31–33,43–45).
“Within L2, rank the same pairs by the forecast and by how often a solo write touches the other task’s reads or writes, break ties with a frozen seed, compare silent errors found in the top half at equal budgets and, on a tie, lead only with replicated, human-checked measurement against both turns.”

**9. Human validation.** Twenty readings can expose a broken judge but provide little precision (P487–518). My conservative threshold can trigger extra work.
“Lock two blind human readings, reconcile before unblinding with a third blind reader if needed, investigate every discrepancy and pause at two mismatches or unresolved cases combined in 20, or one clear harm accepted by the judge, pending a rubric and code audit, recomputation and a fresh blinded check of 20.”
If a repeat is unavailable, defer validated-harm claims. This is the prospective rule (`runs/codex/case-rules.md:9`).

**10. Second model.** Broader coverage is attractive, but WorkBench supports the joint judge (R42–45). Use descriptive replication, keeping the confirmatory family on Qwen.
“After Qwen, run Nemotron on WorkBench with 40 service requests, 3 × 631 solos, 20 controls, all-pair forecasting, 1,000 news continuations and 100 silent-error turn checks, reuse the 1,000 plus 100 and 500 refusal draws for L3, then independently select 8–20 pairs for five sessions totalling at least 1,200 fresh solos, 1,000 overlaps, 40 × 5 zero-forecast runs and 1,200 turns, skipping L2 below eight pairs.”
Use nonempty strata and round to full sessions (R52–62,99–100, `scripts/study_together.py:121–123,151–162`).

**11. Customer.** A live customer would be more realistic. A script is reproducible but can grant consent too freely. This is an adapted benchmark (P475–476, `src/order_study/databases.py:89–91,114–115,145–148`).
“Use the τ² customer notes and one fixed confirmation after the first readable reply without a tool call, flag reliance on that confirmation, cap assistant replies at 20 for WorkBench, 16 for AgentDojo and 40 for τ², and report cap hits and a sensitivity analysis excluding confirmation-dependent jobs.”
Score final records at the cap. Retain stopped runs in the all-attempt denominator.

**12. Three blockers, in order.** These changes reduce precision or comparability, but current uncertainty, labels and clocks can mislead. See the [proof check](codex-proof-check.md), especially the sampling counterexample and rule audit.
“Before freezing, (1) draw continuations independently with replacement, validate paired intervals and anchor L3 levels to strict L1 damage, (2) make literal observations primary and specify shared randomness across turns and checks, and (3) require both pair and session intervals to support L2 agreement at the applicable level.”
P354–355 shows the last condition trades power for fewer false passes under a shared shift.

## Feasibility and disagreement with Claude

**Sizing is a scenario, not a guarantee.** Assume independent normal pair gaps, true mean zero, between-pair standard deviation ten points, no session shock, five sessions, 50 overlaps and 30 solos per task per pair. At 80% power for ±5 the pair-only calculation needs about **72 pairs, 3,600 overlaps and 4,320 solos** at 95%, or **85 pairs, 4,250 overlaps and 5,100 solos** at 97.5%. Both exceed R60's cap. I integrated the t-interval acceptance condition over the sample variance using the trial noise estimates (`scripts/size_forecast_own_times.py:149–156`, `runs/order-study-sizing/forecast-own-times.json:3562–3566`, private `runs/codex/sizing.py:1–32` and `sizing.json:38–67`). This omits the session gate and selection.

**Budget.** On the team's assumption of 30 hours a week for eight weeks, one account offers a nominal 240 hours. Even two full studies are estimated at 156, leaving 84 before overhead (R134–151,191). I counted 631 tasks using `src/order_study/databases.py:120–148`. A Nemotron L2 session projects to about 7.7 hours at seven seconds per request (R141–144,151). Reserve a fresh session for each, since the six-hour start threshold may be too short (P380–389). Protect Qwen first. If time ends, report only complete secondary stages and log attrition.

**Where I differ.** I agree with Claude on mean-only claims, Holm and no universal refusal price (M127–130). I reject the five-miss cutoff because screening probability and population recall answer different questions. I require an adjusted harm decision in code (M131). F could support a strong negative result, although the invented F alone does not establish one (M120,132). E does not make old forecasts mathematical lower bounds under different timings (M119, P335). G's interval endpoint is no hard ceiling (M42,121). Even mock A has 11.0 of 15.4 damage units after news (M36). A tester still needs continuations.

## Independent recount of the ten live-trial pairs

I knew the headline numbers from earlier work. I saved a separate WorkBench replay before comparing reports in this pass. E/N/R gives silent errors, runs with news and correct final records, each out of 24. The last two can overlap. Forecast columns count error cells out of 600 (25 solo combinations × 24 clocks). C, P, R and M in task IDs mean calendar, project management, CRM and multi-domain.

| Pair | My E/N/R | Team E/N/R | My forecast | Team forecast |
|---|---:|---:|---:|---:|
| P71 / P73 | 23/1/0 | 23/1/0 | 480 | 480 |
| C26 / C29 | 20/3/1 | 20/3/1 | 545 | 545 |
| P3 / P40 | 14/10/1 | 14/10/1 | 320 | 320 |
| C16 / C98 | 4/18/15 | 4/18/15 | 99 | 104 |
| C14 / C43 | 0/4/24 | 0/4/24 | 0 | 0 |
| P2 / P42 | 21/3/2 | 21/3/2 | 343 | 344 |
| C72 / M151 | 0/15/22 | 0/15/22 | 18 | 30 |
| R36 / R55 | 8/11/15 | 8/11/15 | 200 | 200 |
| R3 / R72 | 1/19/18 | 1/19/18 | 10 | 10 |
| R70 / R9 | 12/12/7 | 12/12/7 | 180 | 180 |
| **Totals** | **103/96/105** | **103/96/105** | **2,195** | **2,213** |

| Calculation | Observed | Forecast | Observed minus forecast | Paired 95% interval |
|---|---:|---:|---:|---:|
| Independent | 42.92% | 36.58% | +6.33 points | −2.15 to +14.82 |
| Team | 42.92% | 36.88% | +6.03 points | −2.60 to +14.66 |

The interval is the mean of ten pair gaps ± t₀.₉₇₅,₉ × their sample standard deviation / √10. **Both verdicts are inconclusive** (T39–42,81–92). This trial borrowed live clocks. The new study saves forecasts first (R61).

**All differences explained.** I sampled a replacement wait for each missing reply within each successful combination using seed 731. The team pools waits in recorded action order and reuses a seeded draw by run, agent and reply index across combinations. The three input files and T34 did not specify this convention. Changing only the fill procedure added 5, 1 and 12 cells respectively in table order. Changing within-batch tool delays alone changed no counts. The team's numbers are correct for its implementation. Both fill procedures satisfy the written instruction. Freeze the exact convention for diagnostic reuse.

Sources are `runs/live-trial/live/report.json:8–278,731–742`, T97–110, `scripts/run_live_trial.py:63,225–236`, `scripts/study_together.py:368–397,499–511` and `scripts/study_orders.py:342–355,406–419`. Private evidence is in `runs/codex/recount.py:26–203`, `recount.json:1–401`, `bridge.py:1–51` and `bridge.json:1–192`. The locked replay uses the original tools and regenerated reference programs. It compares structural fields for new records in the joint grade. Matching counts do not validate every possible grade.

## Human sign-off before 17 January

Two people must complete the blind readings. An independent person must reproduce the trial with their own code (R92–93), and a researcher should check the corrected proofs, sampling design and coverage. The supervisor and team should sign off on the tolerances, cost interpretation, secondary study and stopping rules. Rehearse the revised program with known answers and forced restarts, then reconcile the code with the written rules. **Defer the freeze if any of these checks remains open.**
