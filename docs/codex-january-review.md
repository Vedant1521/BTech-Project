# Should the team freeze the live study in January?

**Codex review of step 4.16 at `7ba50c7`, 1 January 2027.** These recommendations concern the [draft rules](order-study-rules-draft.md) and the [remaining human checks](progress-checklist.md#L154). The team and supervisor have yet to decide. This public version omits the private pilot material and trial answer key.

**My decision.** Keep one empirical paper on concurrent tool use. Lead with how often simultaneous work produces wrong records that neither serial ordering would leave, and what changes when tools reject stale actions. Make prospective forecasting a separately falsifiable result. I would continue aiming at ICSE, but I would withhold a submission based only on rare benchmark anomalies, two AI readings and a mean calibration test.

## Why this particular paper

[ACIDRain](https://www.bailis.org/papers/acidrain-sigmod2017.pdf#page=4) analyzes traces for possible interleavings. [Snowboard](https://research.google/pubs/snowboard-finding-kernel-concurrency-bugs-through-systematic-inter-thread-communication-analysis/) uses sequential tests to prioritize concurrency tests. [TMerge](https://arxiv.org/pdf/2612.14219#page=5) already reuses model responses while revalidating inputs during a merge and [evaluates shared assistant workloads](https://arxiv.org/pdf/2612.14219#page=8). This is the closest mechanism I found. [CoAgent](https://arxiv.org/pdf/2606.15376#page=10) evaluates concurrent execution with deliberately constructed conflicts. [Khan](https://arxiv.org/abs/2606.17182) formalizes concurrency anomalies and detection, and [S-Bus](https://arxiv.org/abs/2605.17076) reconstructs read sets. [DIVERT](https://arxiv.org/abs/2604.21480) and [Chronicle](https://arxiv.org/abs/2609.20625) also make broad claims of novelty for prefix reuse precarious.

The gap I would defend is **how much risk survives a two-order comparison on ordinary task pairs, how much is observable before feedback changes, and what a tester or tool designer gains per unit of effort**. I did not establish priority. I found no work in this search that demonstrated that entire comparison. Treat the listed arXiv works as relevant research regardless of publication status. Avoid a first-ever claim. Keep DPOR as infrastructure, with the proof and cost comparison in an appendix if needed.

Use the [corrected public-run table](recorded-runs.md#L151). The latest [audit](research-log.md#L2352) recovered 68 Workspace recordings, left WorkBench unchanged and invalidated an earlier general DPOR cost advantage. The current table sums to **19,706 listed, 19,252 usable** across the included model/database rows. WorkBench contributes 14,943 usable. The [generated total](../paper/generated/table-runs.tex#L18) rose by 87 because the eligible set also expanded from 21 to 22 Workspace models. The small WorkBench at-risk fraction describes an existential interleaving over the recorded successful pairs. It is neither a production incident rate nor strict damage. Only [26 of 69 templates](recorded-runs.md#L141) participate in those cases. Show concentration, template deletion sensitivity, results with and without double bookings, and which affected templates transfer to a second model.

## 1 · The judge

Two AI readers from the same model family took part in a rehearsal. Both human reviews remain open. Give the readers only the unlabelled sheet and neutral instructions until they have locked their forms.

Before seeing the human comparison, ask them to sign a rule for review. My suggested trigger is at least two distinct disputed or unresolved cases out of twenty, or any accepted result with confirmed clear harm. Investigate every discrepancy even below that threshold. Lock raw judgments, reconcile interpretations and uncertainty, then compare to the key. Preserve original and adjudicated labels, and distinguish ambiguity in a task from a defect in implementation. A targeted sample of twenty can expose failure modes. It cannot establish a low error rate across the benchmark. If the rubric or grader changes, use a fresh blind validation sample.

**Keep three columns separate.** The team-built pair judge compares against two reference programs. Strict damage also asks whether the overlapping records differ from both actual serial endpoints under the specified coupling. User harm requires a separate assessment. A benchmark rejection, a changed observation and personal harm answer different questions. WorkBench supplies single-task references. Credit the pair judge to the team. AgentDojo and τ²-bench have weaker endpoints and need separate tables.

## 2 · Proof decision

[Line-by-line comments and suggested repairs](codex-january-proofs.md). Literal T5 works. T7 needs the coupled timing argument and a measurable no-news outcome. T10 needs fresh innovations for each request occurrence and explicit sharing across the compared histories. **The most important correction is that L2 measures silent errors, while L1 and L3 measure strict damage.** L2 alone does not validate resumed behavior after news or identify the damage fraction. The human proof check remains open.

## 3 · My answers to the supervisor questions

### When would a tester act differently?

**Five points can change the decision, and even one point can matter near a threshold.** Suppose a tester wants a 95% chance to see at least one failure in independent repetitions of a fixed pair with stable per-run risk p. The smallest budget is ceil(log(0.05)/log(1−p)). The following is an illustration, separate from the study results.

| Assumed pair risk | 19% | 29% | 34% | 39% |
| --- | ---: | ---: | ---: | ---: |
| Runs needed | 15 | 9 | 8 | 7 |

Eight runs require p ≥ 31.23%. A forecast of 29% and reality of 34% land on opposite sides. These calculations require independent repeats. A pooled mean cannot supply that guarantee per pair.

**Retain ±10 points as a coarse equivalence claim for the selected panel's mean.** Display the estimate and adjusted decision first, the ±5 sensitivity beside it, and every pair's observed denominator and forecast. The often-cited 72 pairs comes from [one power scenario](codex-on-open-decisions.md#L70) assuming particular noise, pair spread, five sessions and a single 95% interval. Re-size under the final test. For a claim about which pair to test, compare distinct failing pairs found per fixed test budget, report repeat failures separately and charge the cost of generating the solo bank. Also give performance when the bank already exists. Use Brier scores against a constant fixed before the first evaluation run and general timings as diagnostics.

### Is measurement alone enough if a simple filter ties or wins?

**Potentially yes.** The result must resolve a real engineering decision. Show absolute strict damage under the declared timing and task distribution, how much occurs after changed feedback, and net benefit or harm of the checks with refusal and model-call costs. If the filters do as well, recommend the simpler procedure for triage in the tested setting. An efficient estimator of risk can still be valuable. Quantify its requests and uncertainty against direct sampling at equal cost. I would want a human-audited judge, timing sensitivity and at least a targeted replication on another model. A rare point estimate with broad uncertainty and no evidence about consequences is too weak.

## 4 · Claims to agree on before results

Letters follow the [hypothetical outcomes](made-up-results.md). None is an observation.

| Outcome | Permissible conclusion | My decision |
| --- | --- | --- |
| A | Coarse mean agreement on the selected panel and reduced WorkBench damage if both adjusted decisions hold. | Proceed. Claim useful targeting only with independent evidence of yield. |
| B | Substantial residual damage after changed feedback. This alone does not prove that giving feedback caused or failed to prevent it. | Strong measurement candidate. Silent errors lower-bound ordinary error. They do not generally lower-bound strict damage. |
| C | Agreement in the mean can coexist with worse pair predictions than a constant. | Pair prediction failed against that comparator. Retain measurement and any supported intervention result. |
| D | Both confirmatory questions remain unresolved after adjustment. | Publish the estimates transparently. Further data require a separate prespecified replication. |
| E | The panel underestimates errors under the tested conditions if the full interval exceeds the margin. | Diagnose queueing, timing, selection and behavior. Replicated failure can be a strong result. Do not transfer a live lower bound to other model families. |
| F | Both confirmatory claims remain unresolved. | An inconclusive net effect establishes neither cancellation nor safety. Show prevented and newly caused damage separately. |
| G | The eligibility gate failed. L2 was never tested. | Give the supported finite-benchmark range. Avoid claims about general safety. Reconsider the workload before another study. |

**Six votes for the discussion.**

1. **No** to claiming useful pair prediction in C. Mean calibration, probability scoring and test prioritization are distinct.
2. **No** to counting a result that passes only the unadjusted threshold. Report the nominal interval and the family decision together.
3. **One verified live silent miss** rules out perfect empirical coverage under that screening rule. A measured zero in the small sample cannot establish completeness. Report runs, unique pairs and denominators by stratum. A control with a zero screen score may have nonzero true risk.
4. **No universal exchange rate.** Report needless-refusal runs, actual refusal events, extra replies and new damage per fixed number of eligible runs. Divide costs by net damage prevented only for a positive net benefit. If its interval crosses zero, the ratio can be unstable or unbounded. Provide a break-even calculation by severity.
5. **Yes, call harm** when checked minus unchecked damage is positive under the adjusted two-sided decision. Always report adverse cases and uncertainty even when the net result is inconclusive.
6. **ICSE depends on what was learned.** A, B and C can support a submission on different evidence. E could be more informative if a mechanism replicates. I would strengthen D, F and G as described before submitting. EMSE also needs a convincing contribution. Avoid routing a paper by significance alone.

## 5 · Six design votes

| Proposal | Vote | Condition for my vote |
| --- | --- | --- |
| 1. Ten sessions and two intervals | **Yes, conditional** | Use ten genuinely separated blocks as far as possible, each with fresh solo and live runs. Record machine, day and restarts. Rehearse balanced counts and dependence before committing. A server restart is insufficient evidence of independence. |
| 2. 300 changed-ID continuations | **Yes** | Define a disjoint group by the *first literal difference* being ID only. Follow the changed path through all later news. Recompute weights, serial comparisons, check branches and the L2 label consistently. Show exact and normalized rates. To study ID sensitivity compare matched original and renamed requests. Sampling these continuations cannot prove A6. |
| 3. ±10 plus ±5 | **Yes** | Coarse selected-panel mean only. Give ±5 as sensitivity without another test. Freeze how to handle conflicting intervals, low forecasts, missing blocks and no L2. |
| 4. Scripted customer and 20/16/40 reply caps | **Yes** | WorkBench 20, AgentDojo 16, τ²-bench 40. Record cap hits and scripted confirmations. Label τ² as an adaptation with one scripted affirmative. Avoid native-user or policy-compliance claims. |
| 5. More demanding filter | **Yes, conditional** | Reserve ten zero-screen pairs with both writing the same record, ten other shared-record pairs and twenty others with only predicted feedback changes. Preserve stratum labels and denominators. Freeze shortage handling. Use the baseline safeguards below. |
| 6. Only L2 and L3 confirmatory | **Yes** | Keep Holm with an unavailable test assigned 1. Keep filter comparisons and Brier gains secondary. Freeze the second model as a replication with prespecified scope. |

### What must change for those votes to work

**Run counts.** The current [parameters](../scripts/run_order_study.py#L112) and [rounding function](../scripts/study_together.py#L132) round every control up to a whole number of sessions [at selection](../scripts/study_together.py#L173). The [execution loop](../scripts/study_together.py#L602) assumes equal per-pair counts every session. A one-line switch to ten would take 40 × 10 control runs. With full strata and 20 selected pairs that adds roughly 1,900 requests using the [draft's own estimate](order-study-rules-draft.md#L146). With the separate ID proposal the nominal 49,300 becomes about 51,900 before other rounding or retries. Even at 8 pairs it would allocate 1,040 live and 1,280 solo runs. At 19 it would allocate 1,140 and 1,520.

An offline allocation check passed for all sizes 8 through 20 with **100 selected-pair overlaps, 120 solo runs and 20 controls per block**. Rotate 5/5/10 controls across the strata, each pair appearing in five blocks. Balance remaining live and solo slots separately. Use equal pair and block weight for the two projections of the same block-by-pair gap matrix. Update draw IDs, checkpoint recovery, forecast hashes, result aggregation, per-session turns and merge tests together. For a reproducible allocation, cycle through a fixed shuffled list of pairs, taking 100 slots per block for overlaps. Cycle independently for 60 paired solo slots per block. Within each pair of adjacent blocks, shuffle each control stratum and assign half to each block. This assumes all controls exist. This is a feasibility check. The production scheduler is unchanged.

**Uncertainty.** Requiring both intervals to fit is a useful safeguard. It does not create a general two-way confidence interval. For an equivalence-only L2 claim use the larger of the two criterion p-values in Holm, with an explicit gate for eligibility. Freeze the nominal and family-adjusted output. The [current family test](../scripts/run_order_study.py#L541) covers equivalence and a two-sided L3 change. The [table code](../scripts/result_tables.py#L83) can print “wrong” from the ordinary L2 interval alone. Label that as descriptive evidence outside the margin, or prespecify an adjusted procedure for that separate claim.

I [simulated](#reproducing-the-session-example) a counterexample with 20 fixed pairs, 10 blocks, three solo draws per task and five live repeats per block. Each agent independently takes a susceptible path with probability 0.5 or 0.6 respectively. Their forecast is the product of sample proportions. Live risk is 0.30 plus the nominated gap and an equally likely ±0.05 shift. Across 50,000 simulated studies per condition, when the **expected gap over new environments was exactly +10 points**, both nominal 95% intervals passed the ±10 rule in **1.89%** with ten independent shifts, **3.80%** with five shifts shared across adjacent blocks, and **21.62%** with one shift shared by all blocks. These illustrative results concern the target across environments. They are neither estimates of Kaggle behavior nor the full Holm decision. If only one environment is available, limit the target to it and show dependence sensitivity. Simulate the final two-test procedure with plausible pair heterogeneity, common shifts and failures.

**Filter comparison.** The [estimator](../scripts/study_together.py#L680) assigns all positive-screen filter pairs the live rate of selected top pairs. That assumption can favor either side if the forecast misranks them. The [greedy no-reuse rule](../scripts/study_together.py#L113) also changes sampling probabilities. The proposed 10/10 split further requires stratum weights for an estimate over all shared-record pairs. A pooled Welch interval cannot fix these design problems.

My preferred test is to freeze the common eligible pool, run each selection policy independently of the outcomes, and evaluate the union of the chosen lists at equal test effort. Count shared pairs for both policies and quantify uncertainty at the pair and environment levels. If the budget precludes this, keep the planned controls as a miss audit, give within-stratum results, and bound the unmeasured portion. For example, if unobserved positives make up fraction u of a filter's pool, their contribution lies in [0,u] before any modeling assumptions. Show the imputed result as a sensitivity analysis. A comparison restricted to top L2 pairs cannot measure the filter's overall yield either.

**ID handling.** If IDs are treated as literal news, check consistency of the [rule 3 controls](../scripts/study_after_news.py#L250) and [ID mapping](../scripts/study_orders.py#L87). A shared allocator can change an ID without a shared business record. Decide whether it is an instrumented dependency or a separate stratum before the no-news control can stop the run.

## 6 · Recount and next actions

The AI recount used prior knowledge of the timing convention. An independent human recount is still required. Give the programmer the [answer-free timing specification](live-trial-recount-timing.md) and the allowed inputs only. Keep comparison targets and analyses separate until the programmer has saved their own results.

| When | Owner and action |
| --- | --- |
| Now | **Team lead** assigns two unexposed readers, a proof owner and a trial recounter. Give blind readers only the official exercise. Do not send them this review beforehand. |
| By 10 January 2027 | **Humans** lock and reconcile the forms, ratify the harm rubric and review the judge. One member defends T5/T7/T10. Supervisor and team sign off on the use case, margin and fallback claim. Start the independent recount early. |
| Before the vote | Engineering can prepare a draft change set and offline tests for the six proposals, including a fresh allocation and power table. Preserve the prior protocol and trial. Resolve the scope of the Nemotron replication and resource cut order before seeing Qwen results. My preference is WorkBench L1 with serial comparisons first, then an independent replication of the central live claim if affordable. |
| 14–16 January | **Team** records decisions for A–G and six votes. **Human programmer** locks the raw recount, then compares every discrepancy. The [checklist](progress-checklist.md#L158) and artifact use this window, while an older [response](response-to-codex-decisions.md#L174) says 10 January. Use the earlier date as an internal target. |
| 17 January | **Team** checks the [go/no-go list](progress-checklist.md#L162), including account readiness, forced-stop recovery under the changed allocator, named block ownership and the scope of release. Only then freeze and tag the exact protocol, code, fixed settings, seeds and tasks together. Move the start if any check is open. No retrospective sample enlargement. |

**Verification and scope.** Five relevant suites passed with 184 tests and 27 subtests. The 219 warnings concerned deprecated APIs in metadata and the external WorkBench code. The review used offline checks only. The production implementation, rules and human sign-offs are unchanged.

## Reproducing the session example

This synthetic sensitivity check uses NumPy and SciPy. The first dimension indexes simulated studies, the second pairs and the third blocks. The two intervals use the same differences averaged first over blocks or first over pairs. Each output is the fraction of studies passing both nominal intervals and the minimum forecast gate. The zero-gap cases run first to reproduce the random stream.

```python
import numpy as np
from scipy.stats import t

rng = np.random.default_rng(81036)
pairs, blocks, studies = 20, 10, 50_000
for gap in (0.0, 0.10):
    for independent_shifts in (10, 5, 1):
        passed = 0
        for _ in range(studies // 500):
            shape = (500, pairs, blocks)
            forecast = rng.binomial(3, 0.5, shape) * rng.binomial(3, 0.6, shape) / 9
            shifts = rng.choice([-0.05, 0.05], size=(500, 1, independent_shifts))
            shifts = shifts.repeat(blocks // independent_shifts, axis=2)
            observed = rng.binomial(5, 0.30 + gap + shifts, size=shape) / 5
            diff = observed - forecast
            center = np.abs(diff.mean(axis=(1, 2)))
            eligible = forecast.mean(axis=(1, 2)) >= 0.05
            pair_se = diff.mean(axis=2).std(axis=1, ddof=1) / np.sqrt(pairs)
            block_se = diff.mean(axis=1).std(axis=1, ddof=1) / np.sqrt(blocks)
            pair_width = t.ppf(0.975, pairs - 1) * pair_se
            block_width = t.ppf(0.975, blocks - 1) * block_se
            passed += np.sum(eligible & (center + np.maximum(pair_width, block_width) < 0.10))
        print(gap, independent_shifts, passed / studies)
```
