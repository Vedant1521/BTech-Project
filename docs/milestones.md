# Milestones for testing concurrent LLM-agent workflows

> **Which of them are done** is in [part 1 of the checklist](progress-checklist.md#part-1-first-version). This page is the plan of 28 November 2026.

**Current stage, 28 November 2026.** This is a planning document. The counts and decisions in the worked examples are predictions. M01–M05 can all be reviewed before writing code. The question that connects the milestones is whether a tester can skip legal orders while retaining every reachable safety violation in a bounded workflow, and how the information returned to an agent affects that trade-off. [Technical plan](plan.md)

Use one research meeting for a milestone that raises a design decision. An experiment may need several working sessions between meetings. Reserve a full review after M05, M10, M14 and M19. At each review, keep the current claim, a counterexample that would change it, the decision taken and the earlier results that must be repeated. Freeze a new version when a change affects the legal schedules, observed input, oracle or primary endpoint. This lets the question evolve while preserving a fair comparison with the earlier version.

| Paper question | Where it is designed | Where it is tested | Evidence to bring to the paper |
| --- | --- | --- | --- |
| RQ1 · Bounded bug preservation | M03, M05, M06 | M07–M09, M13 | Per-instance reference and recovered signature sets, replayed witnesses, and any discrepancy |
| RQ2 · Effect of an agent-visible reply | M03, M05, M10 | M12, M14, with M16–M17 for transfer and live claims | A legal pair, the target’s two inputs and decisions, and the later property outcomes |
| RQ3 · Cost and usefulness | M02, M04, M09, M12 | M13–M16 | Matched costs across sound baselines, task utility, one case with overhead, and the cost of establishing a rule |
| RQ2–RQ3 · Reusing an old schedule suite | M02, M10 | If retained, M12–M14 | Old-suite coverage on the new contract, missed signatures, inapplicable schedules, comparison with fresh tests and replay costs. [Plan §4, schedule reuse](plan.md#reusing-a-schedule-suite-after-a-reply-changes) |
| RQ4 · Budgeted discovery, optional | M12 after the pilot | M18 | Distinct replay-confirmed defects over time and compute budget, with scoring overhead included |

## Scope and paper design

### M01. State the claim

Write a one-paragraph problem statement for a test engineer reviewing a change to an incident-response workflow. Name the three owners, what evidence can expire between reading and publishing, and the decision the engineer needs to make. Keep one question about bounded coverage and one about the field in a receipt. The old fest exercise can teach the mechanics in a few minutes.

**Review output.** Bring a claim that could fail. For example, a service-wide count might change the maintenance agent’s choice while an operation-specific receipt leaves both orders interchangeable under a specified monitor. If the proposed contribution boils down to “agents sometimes race”, return to the decision the reader would make with the results. [Plan §1](plan.md#1-the-contribution-worth-testing)

### M02. Challenge the novelty claim

Start with the strongest challenge to each part. CoAgent already changes an agent’s view and asks it to repair stale work. AIR already monitors incidents and evaluates recovery. PASC already changes peer visibility and measures outcomes. Sieve and Kivi already test cloud controllers. Return-sensitive commutativity and observer-aware DPOR already have formal treatments. For each, record the exact section, controlled variable, who makes the next decision, property, denominator and artifact. Compare them with the proposed four-cell experiment. For the schedule-reuse question, compare ParallACT’s order and visibility treatments with RECONTEST and CONDIFF’s cross-version concurrency tests. [Extended overlap review](research-ideation.md#what-the-closest-work-already-establishes)

**Review output.** Bring the closest matching experiment and a sentence giving the exact remaining measurement. If that experiment already exists, decide what would count as an independent replication or a substantive extension. Reopen this comparison after the pilot and before submission. [Plan §2](plan.md#2-prior-work-and-the-remaining-claim)

### M03. Trace the incident on paper

Use only R (read eligibility), D (drain S3) and P (publish the saved route). Walk through all orders that preserve R before P. At each step record the eligible set, the traffic agent’s saved targets, the accepted publication and the monitor. Repeat the stale order with an idempotent publisher, a guard on the route object, and a gateway that atomically validates eligibility when it commits.

**Review output.** The unchecked fixture has three legal orders and exactly one stale publication. An idempotent call can fail the freshness property on its first execution. Draw the accepted fresh path through the repaired workflow, including a refresh when necessary. If the assertion fires on drain after a previously valid publication, rewrite the assertion or explicitly introduce a new-request event and test that as a different property. [Plan §1, routing witness](plan.md#a-routing-update-can-outlive-its-evidence)

### M04. Select independently sourced cases

Inspect one concrete operations source, such as the Sieve RabbitMQ example or a SWEOps-Bench incident. Identify the original failure trigger, oracle and affected version. Separately inspect PASC’s two-worker execution and the shared-workspace lock. Determine whether any author artifact provides the recipient inputs and order information needed for a fork, and what would require a new instrumented run. Look for genuinely co-enabled agent roles in any multi-agent orchestration selected.

**Review output.** For each candidate, give its provenance, available evidence, expected effort and conditions that disqualify it. Classify the upstream controller trace, any adapted agent fixture and any native multi-agent task separately. Retain at least one documented rejection reason, if applicable. A public benchmark name by itself cannot support an external-validity claim. [Plan §5](plan.md#5-workloads-and-independent-checks)

### M05. Freeze the pilot model

Specify the atomic actions, per-agent order, read and commit points, recipient of each return, mailbox discipline, timeout choices, stops and bound. Define the operational assertion and a separate task-completion obligation so that rejecting everything cannot pass as a useful repair. Fix the target agent’s policy for present and absent reply fields. Trace both D and C orders by hand, with and without the count. Name a third-party observation or transient violation that would invalidate an otherwise attractive swap.

**Review output.** Bring the legal-event diagram, reference predictions, observable state and one concrete reason to reject a swap. Decide which assumptions represent the gateway and which need upstream confirmation. At the **first design review**, revise the model here while changes are inexpensive. Begin later implementation milestones only once the proposed experiment can distinguish a checker defect, a bad workflow and a harmless change of decision. [Plan §3](plan.md#3-what-the-checker-executes) · [Plan §4](plan.md#4-the-paired-tool-response-experiment)

## Pilot and correctness

### M06. Establish the exhaustive reference

After the design review, independently specify and enumerate every enabled successor on the smallest finite cases. Give the reference its own successor and property logic. Test its results against the three routing orders, the four receipt cells, the six dispatch schedules with three faulty witnesses, and the repaired controls. Include a known transient violation, a real terminal deadlock with unfinished work, and a prefix that only reaches the bound.

**Review output.** A table of legal schedules, signatures, terminal reasons and one hand-checked witness per signature. Confirm that changing one assertion or enabling condition produces the expected discrepancy. If the independent reference and the hand analysis disagree, resolve them before using either as ground truth. [Plan §1](plan.md#1-the-contribution-worth-testing) · [Plan §5](plan.md#5-workloads-and-independent-checks)

### M07. Verify checkpoint fidelity

At several reachable prefixes, run the original path uninterrupted. Restore the checkpoint, make the same choices, and compare step by step. Compare business state, queued and delivered messages, per-agent request bytes, enabled actions, clock and random state, pending effects and the monitor. Compare the decision-bank key against its full serialized request. Include a change that leaves the rendered reply identical but changes the underlying resource.

**Review output.** Give successful exact restores over attempts in each deterministic mode and the first mismatching component for each failure. Demonstrate that deliberately omitting inbox order or a pending effect is detectable. Keep missing policy entries as open frontiers until a separately collected bank is frozen and every method rerun. A matched final task verdict alone is insufficient for a fork experiment. [Plan §3](plan.md#3-what-the-checker-executes) · [Replay limits in §7](plan.md#edge-cases-that-can-invalidate-a-result)

### M08. Certify each proposed swap

For each pair of distinct agents’ action labels, describe the domain over which a swap is claimed. Check both orders, preservation of enabledness, business and private state, ordered per-recipient observations, monitor state and future choices. Challenge the rule with aliases, collection membership, a third reader between writes, a shared history and a temporary violation followed by recovery. Record why D and C can have identical effects on membership yet their returned counts can differ.

**Review output.** Produce a justified reusable rule or a minimal counterexample for each candidate. Give an uninstrumented action the conservative dependency treatment. A rule with a counterexample goes back to M05 or stays out of the sound comparison. A test covering one reachable prefix supplies a witness, while certification covers the whole declared domain. [Plan §3, independence](plan.md#independence-rules-and-bounded-correctness)

### M09. Compare the baseline explorers

Match every explorer on fixtures, event boundaries, schemas, response banks, bounds, hardware and properties. Establish a resource-level baseline, a field-level read/write baseline and a faithful observer-aware or semantic comparator. Provide the strong comparator the same return, message and monitor information as the proposed rules. Check backtracking on a case where the alternate order becomes possible at an earlier prefix. Keep a deliberately lossy state-only comparison as a diagnostic.

**Review output.** For each method, give exact signature differences, schedules, prefixes, run status and wall time on the tiny suite. Replay unexpected signatures independently. If the published observer-aware method cannot represent an event, specify the translation limit, validate the common subset and narrow the comparative claim. A result against the coarse baseline alone is insufficient for a methods claim. [Plan §5, baseline design](plan.md#baselines-on-matching-semantics)

### M10. Run the paired response pilot

Cross D-before-C and C-before-D with a stable operation receipt and that receipt plus the service-wide count. Keep the underlying effects, other actor’s return, instructions and measurement point fixed. Verify the expected counts of two and three in the rich arm and the same post-effect eligibility set in all four cells. Add an unchanged reply, a length-matched irrelevant field, a known field-sensitive policy and a fixed workflow. Record a pair where a different next action is harmless.

For the schedule-reuse pilot, use the dataset-release fixture to try each of the two possible old representatives in turn. Let the release agent choose its next operation from its new receipt. Check each retained schedule against the new exhaustive reference. Decide whether an external case could test the observed difference, and record a null result if both selections perform alike. [Plan §4, schedule reuse](plan.md#reusing-a-schedule-suite-after-a-reply-changes)

**Review output.** Bring all four receipt-to-decision traces and the fresh/stale publication outcomes from the saved-route extension. Show how a single signature can survive under both interfaces even when different numbers of orders expose it. At the **second design review**, if business state, delivery or another prompt field also moved, label the bundle or redesign the intervention. If the result exists only in the hand-authored branch, M11 must look for the same mechanism independently. [Plan §4](plan.md#4-the-paired-tool-response-experiment)

## External evidence and main comparisons

### M11. Qualify an external workflow

Use the candidate materials from M04 to replay one upstream trace in its original execution model. Record original actors, barriers or locks, effect order, recipient order and first externally visible failure. For an agent adaptation, replay the corresponding order from the same initial conditions and document every additional role, return field and injected defect. If an upstream artifact contains only final outcomes, collect a new native trace or record the limitation.

**Review output.** Bring a native/adapted comparison with a reproducible prefix or an explicit failed admission. An operator bug grounds the cloud semantics. Actual multi-agent evidence requires independent decision makers with at least two feasible orders. If the first source cannot yield a legal pair, revisit M04 or narrow the empirical scope. [Plan §5, admission and provenance](plan.md#5-workloads-and-independent-checks)

### M12. Freeze the confirmatory protocol

Use the pilot to estimate how many independent tasks, discordant forks and unchanged-order repeats are feasible. Partition by independent workflow family or repository before tuning. Keep renamed fixtures, repaired twins and siblings of a prefix together. Record endpoints, normalization of meaningful action arguments, exclusions, sampling of legal forks, time and cost caps, practical effect threshold, and how incomplete runs will be reported. Reserve fresh cases for confirmatory results. If M10 retains schedule reuse, freeze how old representatives are chosen, how a replay that becomes inapplicable is counted, and how new-version random and freshly reduced suites are matched on schedule count or time.

**Review output.** Produce a dated protocol with a fixed comparison matrix and a clear boundary around pilot observations. Predeclare how to interpret zero defects, few independent families or inadequate live-model budget. Date and explain revisions and use fresh evidence for a changed hypothesis. A versioned local record suffices for the project review. [Plan §7](plan.md#7-analysis-and-failure-modes) · [Compute choices in §9](plan.md#9-compute-and-api-options) · [Center for Open Science guidance](https://www.cos.io/initiatives/prereg)

### M13. Measure bounded coverage and verification cost

For each closed instance and contract, record the exhaustive signature set and a replayable witness per signature. Run every sound search on the same inputs. Vary one of contention, number of workers, independent keys or bound at a time. Include a sequential case, many independent operations, and an all-contended case. On larger instances record the explored frontier at cutoff and the time to a confirmed witness.

**Review output.** Put missing and unexpected signatures beside raw schedule counts, reduction, total elapsed time, memory and tool calls. Compare against exhaustive and observer-aware search separately. Preserve a case where reduction costs time. A missing signature from a fresh explorer claiming complete bounded coverage reopens M06–M09. For retained schedule-reuse experiments, list signatures missed by the old suite separately from those newly reachable after the field change. At M14, explain a miss or preserved case from the recipient’s trace. An incomplete reference supports budgeted discovery results only for the explored region. [Plan §5](plan.md#baselines-on-matching-semantics) · [Plan §7](plan.md#7-analysis-and-failure-modes)

### M14. Trace field effects into agent decisions

Build the fork list independently of the reduced explorer. Pair arms by common pre-intervention history. For each target, record which fields differ, the next meaningful action, whether the task succeeds, and which property outcome changes before the shared horizon. Count opportunities excluded because only one order is legal or because the earlier receipt already changed the history. Include a required-review case so that a quiet interface cannot appear superior merely by suppressing a justified action.

**Review output.** Show raw paired counts and the order-by-interface effect for each family. Report changed action with unchanged outcome, unchanged next action with a later violation, and unchanged observations where available. At the **third design review**, take the most plausible field-specific explanation and the strongest counterexample to a fresh workflow. If no field effect transfers, retain the measured limit and reconsider the paper’s central claim. [Plan §4](plan.md#4-the-paired-tool-response-experiment) · [Plan §7](plan.md#7-analysis-and-failure-modes)

## Conditional extensions

Choose these according to the evidence and available time. M15 and M16 can clarify RQ3. M17 is needed for claims about live model behaviour. M18 is optional for the first paper and has no role in certifying a swap.

### M15. Measure one optimization

Profile an expensive case before choosing an optimization. A candidate is reuse of a previously checked rule across workflows that share its declared domain. Compare the same explorer without reuse, with a cold cache and with a warm cache. Change a schema, serializer, monitor or effect contract in a control and verify invalidation. Measure rule construction, retained memory and replay or lookup overhead.

**Review output.** Identify how many independent runs recover the setup cost, or show that the optimization never breaks even in the tested range. Recheck exact signature equality in all closed cases, and separate the cost of using a certificate from the cost of deriving it. A method that saves schedules but exceeds the time or memory budget has a reportable boundary. [Plan §7, optimization experiment](plan.md#7-analysis-and-failure-modes)

### M16. Test transfer to a shared Git workspace

Use the two-agent PASC source selected in M04 on a bounded task. Preserve the lock around a shell action and its auto-commit, and distinguish when a test ran from when a peer saw its result. In an explicitly adapted review task, compare evidence tied to tested content with a “latest result” field. Include a fresh review that ought to be accepted. Check whether a legal order lets an old result approve changed content.

**Review output.** Present an upstream trace, a ledger of adaptations and the same cost, coverage and field-effect measures used for cloud. Keep the split by repository. If only reconstructed policies are feasible, report transfer to those adaptations. A repeat of PASC’s patch pass-rate comparison would answer a question PASC has already tested. [Plan §2](plan.md#2-prior-work-and-the-remaining-claim) · [Plan §5](plan.md#5-workloads-and-independent-checks) · [PASC replication package](https://github.com/hasenoz/PASC)

### M17. Test whether live agents follow the same branches

Sample eligible, held-out forks before seeing the live outcomes. Restore each prefix and compare independent identical-order repeats with between-order continuations. Randomize arm execution order, record provider revision and settings, and keep the agent’s actual observations. Include ordinary success, explicit stop, failed restore, timeout and missing continuation as distinct outcomes.

**Review output.** Report within-order and between-order disagreement, action and violation frequencies, successful restores, uncertainty at the task level and inference cost. If ordinary repeat variation is comparable to the order effect, report how precisely the experiment can resolve it. Retain a bounded verification claim for the closed model, and describe the live trials as sampled observations. [Plan §3](plan.md#3-what-the-checker-executes) · [Plan §4](plan.md#4-the-paired-tool-response-experiment)

### M18. Evaluate budgeted test ranking

Proceed if enough held-out forks and distinct labels remain after M12. Rank identical eligible choices using deterministic and random orders, a conflict heuristic, logistic regression and optionally Jev. Give each method only information available before either fork runs. Keep bug identifiers, future tool results, fault-revealing names and related training cases out of the inputs. Keep all required DPOR alternatives eligible.

**Review output.** Plot cumulative distinct defects versus both elapsed time and explored schedules. Include scoring, cache and API costs, failures to score, censored runs and a shuffled-score control. Report divergence classification and calibration separately from early bug finding. If the heuristic finds the same witnesses sooner, report the simpler result and leave RQ4 out of the paper’s headline. [Plan §6](plan.md#6-where-jev-earns-its-place) · [Plan §9](plan.md#9-compute-and-api-options)

## Interpretation, reproduction and writing

### M19. Decide what the paper can claim

Review the full matrix, including exclusions, ties, slow cases and differences in task utility. A methods claim needs bounded set preservation and a reproducible practical gain over the strong comparator. An empirical claim could explain a replicated effect of one field even when existing DPOR performs equally well. A calibration paper is possible if independently sourced evidence shows when fixed-call replay loses witnesses that closed reactive replay retains. If no distinction holds up, a replication or bounded technical report is an honest outcome.

**Review output.** Write one claim, its scope, its strongest counterexample and the result that would overturn it. At the **fourth design review**, choose at most one follow-up mechanism for the next cycle. A commit-then-timeout requires split commit and reply events. An inbox-order question needs a transport fidelity check. An API improvement needs a task that actually uses the information. Each change returns to M02, M05 and M12 before a new main run. [Plan §2](plan.md#2-prior-work-and-the-remaining-claim) · [Plan §8](plan.md#8-deliverables-and-decision-points)

### M20. Reproduce the evidence independently

Have someone outside the implementation start from a clean checkout and the declared inputs. They should recover the one stale routing publication, the dispatch counts, a repaired passing control and the main bounded coverage/cost table. For an adapted case, they should also identify the upstream version, every change to its semantics, and the first diverging event. Provide a local path to the main evidence if paid model access or redistribution is restricted.

**Review output.** Record the actual reproduction attempt, time, discrepancies, fixes and residual limits. Check license and data provenance for each reused artifact, including the different terms that may cover code and evaluation outputs. Regenerate figures from raw per-run data. Return any unexplained mismatch to the milestone that produced the evidence. [Plan §10](plan.md#10-publication-and-originality) · [ACM SIGSOFT replication guidance](https://www2.sigsoft.org/EmpiricalStandards/docs/standards?standard=Replication)

### M21. Write and audit the manuscript

Write methods and results from the verified records. Open with the routing witness, explain the first changed receipt in a paired trace and show at least one case where a safe rule is too expensive. Put exact signature agreement and end-to-end cost in the same results table. Label each figure with its evidence mode and workload origin. Return to the M02 comparison with current versions of the closest papers and check each contribution sentence against a specific result.

**Review output.** The paper, when written, should let a reviewer distinguish borrowed methods, independently reproduced observations and the new result. Credit the original algorithm, task and repair in place. Inspect individual similarity matches, verify the intended venue’s current requirements, and select the venue after the evidence is clear. End this cycle with either a submission-ready claim or a named unresolved question that warrants another iteration. [Plan §10](plan.md#10-publication-and-originality) · [Research writing and setup guide](research-writing-guide.md) · [Crossref similarity guidance](https://www.crossref.org/documentation/similarity-check/similarity-report-understand/)

