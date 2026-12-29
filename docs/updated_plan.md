# Updated plan: from working prototype to a top-tier paper

**Date:** 23 December 2026 · **Code audited:** `main` at `bc47d97` · **Status:** proposal, needs team and supervisor sign-off. Corrections made the same day are marked in section 3

> **Where this plan stands on 29 December 2026.** The code is repaired (phase P0), and the tests of phase P1 have decided: the idea recommended below (points 4 to 6) did not pass. By the [rule agreed beforehand](#how-k1-and-k2-decide-together) we now follow Fallback A, which has a [study plan](order-study-plan.md) and [rules](order-study-rules-draft.md) of its own. The team confirmed this on 29 December. ICSE's official dates are 23 and 30 June 2027, not 2 July. Every step, done or open, is in the [checklist](progress-checklist.md). The text below keeps the state of 23 December, with notes where something has changed since.

This plan replaces the forward-looking parts of [updated_plan_vedant.md](updated_plan_vedant.md). [plan.md](plan.md) stays the reference for the execution model and correctness rules. [What was checked](#11-what-was-checked-and-what-was-not) lists the limits of this audit.

## 1. Short version

1. **The engineering is real, but the current headline is not publishable at a top venue.** The strongest parts are the independent oracle, replay checks, and two DPOR bugs the team found and fixed. (24 December: five more were found and fixed, see the [correction](soundness-theorem.md#correction--24-december-2026).) The weak parts are tiny team-written workflows, scripted agents that branch on the field being tested, and no win over the closest baseline.
2. **Four statements in the draft were wrong. Three are now fixed.** The most serious was the U3 "null result", which came from a monitor that could not see the state it checks. The conflict between the draft and the BTech report is still open. See [section 3](#3-corrections-needed-before-anything-else).
3. **The premise needs to change.** With a decision cache, DPOR saves no LLM calls. On seven staged workflows it cut up to 23,279,256 schedules to between 1 and 12, yet needed *exactly the same set* of distinct LLM requests as exhaustive search. See [section 4](#4-the-finding-that-changes-the-paper).
4. **That finding points to a sharper idea.** Existing DPOR treats two orders as different when an agent *sees* something different. For LLM agents, what matters is whether it *decides* something different. I found no paper that builds partial-order reduction on this.
5. **Recommended paper:** *decision-centric partial-order reduction for LLM agents*, with a proved error bound, live models, and cost measured in LLM calls. The reply-field work becomes the mechanism, and schedule reuse becomes an application.
6. **Run cheap kill tests first.** On our toy workflows the possible saving is only 1.0× to 2.0×. The six larger workflows, still with scripted agents, have a median of 1.96×. If larger live workflows do not show at least 3×, switch to the fallback in [section 8](#8-kill-tests-and-fallbacks).
7. **Target ICSE 2028** (listed deadline 2 July 2027). Do not rush ISSTA 2027 (11 January) or CAV 2027 (20 January).

## 2. What is complete

### By milestone

| Milestone | State | What exists | What is missing for a top venue |
| --- | --- | --- | --- |
| M01–M05 design | Done | Claim, novelty screen, incident trace, case selection, pilot model | The claim needs restating (section 5) |
| M06 exhaustive reference | **Done, strong** | Import-isolated enumerator in `src/exhaustive_ref/` | Nothing major |
| M07 replay fidelity | **Done, strong** | Snapshot restore with negative controls | Parallel tool calls in live runs |
| M08 swap certification | Done, bounded | Five obligations plus the indirect-disable guard check | It certifies by visiting the whole reachable state space, so it costs more than solving the problem directly |
| M09 baselines | Mostly done | Persistent, Source, Optimal, observer and Albert-style modes | The Albert comparator is our own port. Nidhugg was exported to but never run |
| M10 pilot | Done | Routing pilot and response arms | — |
| M11 external case | Partial | PASC trace qualification, Sieve-derived adapters | No independently written concurrent workflow is explored end to end |
| M12 frozen protocol | Done, weak | Protocol v2.1 | The corpus was written by the same team, and parity tests on it were in the freeze commit itself |
| M13 coverage and cost | Done, small | 15 configurations, 0 missed violations | Cases have 3 to 120 schedules. Among the correct searches, plain exhaustive search is the fastest in 10 of the 15, and in 12 if the time for the certificates counts |
| M14 field effects | Partial | Six response arms, five-stage funnel | Scripted policies. U3 and the utility counters are now fixed |
| M15 caching | Done | Persistent certificate cache | Breaks even after 34–35 runs on the computer of December and after 6 in the [repeat](protocol-v2.2.md), never on `product` |
| M16 shared Git transfer | Partial | Git backend | 0% reduction in the committed runs |
| M17 live agents | **Not established** | Working harness and statistics code | Committed run is a mock. The report's live numbers have no committed artifact |
| M18 ranking | Done, null | Average precision 0.50 | Drop it |
| M19 claim decision | Done | Retreat rule was triggered and honoured | The false "exact tie" claim is now corrected |
| M20 independent reproduction | Partial | Manifest verifier passes | No reproduction by someone outside the implementation |
| M21 manuscript | Drafted twice | `paper_prewrite/main.tex` and `project_V3.tex` | The two disagree (section 3) |

### By research question

| Question in `plan.md` | Honest answer today |
| --- | --- |
| RQ1. Does reduction preserve the bug set? | Yes on every bounded case tested. The proof is a sketch, and the random corpus barely separates the algorithms: four modes report 29,611 schedules and two report 28,807. |
| RQ2. Which reply fields change the consequence of an order? | Shown only for scripted agents coded to react to the field. Not shown for LLMs. |
| RQ3. When do tool-specific rules pay off? | Not in these experiments. Certified rules never explore fewer schedules than the Albert-style mode. |
| RQ4. Does ranking help? | No. |

### Worth keeping

- The oracle and its import isolation. This is better practice than most papers in this area.
- The indirect-disable bug, and the Source-DPOR prefix-reopening bug that appears in 6 of 3,000 seeds. Both are good material for a correctness section.
- The ablation showing that ignoring replies loses real violations: 4 of 13 pilot cases and 2 of 15 later cases.
- Content-hashed manifests and witness replay.
- The culture of reporting negative results. The new plan depends on it.

## 3. Corrections needed before anything else

Rows 1–4 are errors in stated results. The rest would be raised by a careful reviewer.

**Status on 23 December, on branch `fix/u3-monitor-and-claims`:** rows 1, 2, 5, 6, 7 and 10 are fixed. Row 3 is closed: the old baseline is relabelled, and the published algorithm now runs (iteration 2). Rows 8 and 9 are closed by the stateful baseline (iteration 1). **Row 4 is open and needs the team.** Row 11 is disclosed in the draft's threats section. Corrected numbers are in [m19-claim-decision.md](m19-claim-decision.md#3-corrections-after-the-frozen-run). The evidence column describes `bc47d97`.

| # | Problem | Evidence | Fix |
| --- | --- | --- | --- |
| 1 | **The U3 null result is a bug.** `MCPStagedBackend` returns a world containing only `applied_calls`. The monitor looks for `tier` and the mutator looks for `epoch`. Neither is there, so no violation can fire and the added field always reads 1. The monitor also tested for a plain `dict`, which the engine never passes, and its reads used different key names from the tools' writes. With the old names, DPOR misses the bug under 3 of 6 actor orders. | I replayed the 128 seeds. The monitor flagged 0, but the payout followed the fraud hold in **119 of 128** runs, in both arms. [staged_backends.py](../src/real_systems/staged_backends.py), [unseen.py](../src/workflow_specs/unseen.py), `main.tex:346` | Export the adapter's state into the world, add a test that each monitor *can* fire, rerun, and withdraw the "guarded invariant null" wording. **Done:** violations are 119/128 without the field and 57/128 with it |
| 2 | **"Exact schedule tie across U1–U4" is false.** | `unseen-confirmatory.json`: 13 ties and **2 losses**. Albert explores 5 and certified explores 6 on both `u2:…:commit_bound` cases. Stated wrongly at `main.tex:313` and in [m19-claim-decision.md](m19-claim-decision.md) | Correct the text. Record losses as well as wins in `m19-gate.json` |
| 3 | **The "RECONTEST" baseline is not RECONTEST.** It replays old schedules from one tie-break order, so it cannot find more than plain reuse does under that order. | [intervention.py](../src/workflow_specs/intervention.py). The published method analyses a trace of the *new* version and searches interleavings containing an impacted access | Implement the published algorithm or rename the baseline |
| 4 | **The draft and the BTech report contradict each other.** The draft says live runs are mocks and real backends get 0% reduction on every routing, Git and Kubernetes case. The report gives live Groq and Gemini results and a 2.192× speedup over 12 backends. | `main.tex:576` against `project_V3.tex:6255`–`6256` and `6950`. Only the draft's numbers have committed artifacts | One evidence base. Recover and commit the live logs, or remove the numbers. **27 December:** the two real-backend results come from [two versions of our code](btech-report-check.md#2-on-the-real-backends-only-one-case-saves-orders-today), and the draft's is the current one |
| 5 | Utility counters match on substrings. `"review"` matches `read_review`, and `"reconcile"` matches `reconcile_cutover`, so U2 records 128 "required reviews" even in the minimal arm, and U1 records 128 "refreshes" in all six arms. | [intervention.py](../src/workflow_specs/intervention.py) | Match exact tool names |
| 6 | `truthful_checks_passed` never tests truthfulness. The variable is set to true and never changed. | Same file | Compare the reply value with backend state |
| 7 | "Uniform" sampling is a random walk over enabled actions, which is not uniform over schedules. The 128 runs are also samples of one deterministic workflow, not 128 independent units. | Same function | Rename it, or use a sampler with a stated distribution. Report by workflow |
| 8 | **Exhaustive search is faster than certified DPOR on all 15 cases**, whether the certificate cache is cold or warm. It takes under 5 ms, against about 20 ms for cold certification alone. | `unseen-confirmatory.json` | Say so. Do not claim a time benefit at this scale |
| 9 | The 30-second "timeout" case has a tiny state space. Exhaustive mode visited 686,430 schedules but only 769 distinct states. | Same file, `timeout_control` | Add a baseline that merges repeated states |
| 10 | Protocol deviations are not declared. The protocol names `/observed_generation` for U1 and `tested_files_sha` for U2. The code uses `/generation` and `tested_commit`. | [protocol-v2.1.md](protocol-v2.1.md) | Declare them |
| 11 | "Unseen" overstates it. The same authors wrote U1–U4 after building the method. | Commit `e30d316` | Call it "team-authored held-out" |

## 4. The finding that changes the paper

The usual argument is that LLM calls are expensive, so exploring fewer schedules saves money. This is wrong once a decision cache is used, and this repository already has one (`LazyDecisionBank`).

**Why.** Our independence rule requires that swapping two actions leaves every agent's observations unchanged. If the observations are the same, the request sent to the model is the same. So every schedule DPOR skips would have been answered from the cache anyway.

**Measurement.** I recorded each distinct model-visible request over *all* reachable states, and again during one reduced run.

| Staged workflow | All schedules | Schedules, Albert-style DPOR | Distinct LLM requests, exhaustive | Distinct LLM requests, DPOR | Distinct decisions |
| --- | ---: | ---: | ---: | ---: | ---: |
| U1 minimal | 23,279,256 | 4 | 9 | 9 | 7 |
| U1 rich | 23,279,256 | 6 | 13 | 13 | 8 |
| U2 minimal | 23,279,256 | 10 | 16 | 16 | 8 |
| U2 rich | 23,279,256 | 10 | 18 | 18 | 9 |
| U3 rich (after the fix) | 23,279,256 | 3 | 9 | 9 | 8 |
| U4 minimal | 756,756 | 1 | 6 | 6 | 6 |
| U4 rich | 18,936,666 | 2 | 8 | 8 | 8 |

The request sets were identical, not just equal in size. The field-level mode gave the same result with 1 to 12 schedules. "Distinct decisions" counts distinct (agent, turn, output) triples.

**What follows**

- DPOR does save other costs. Against stateful search on the eight staged workflows (U1–U4, both arms) field-level DPOR ran 4 to 36 times fewer tool calls and took 6 to 26 times less time. Without a decision cache it also made 14 to 56 times fewer model calls. The Albert-style mode repeats tool runs while probing, so its tool saving can be as low as 2.6 times. These are honest claims for DPOR, and they hold for tools that are slow or hard to reset.
- With a cache, the model-call count is an exact tie in all eight. So for **LLM cost** the baseline to beat is **stateful search plus a decision cache**, not plain exhaustive search. It handles these workflows in about 200 to 1,050 states.
- On the finite models, stateful search is fastest on 13 of the 15 v2.1 cases. Reduction wins as writers are added: with 8 writers and an auditor, certified DPOR took 25 ms, stateful search 100 ms and the Albert-style mode 131 ms. Certified DPOR relies on declared operation templates there, which the other two do not use.
- Evidence: [`search-cost.json`](../runs/p0-search-baseline/search-cost.json), from `scripts/measure_search_cost.py`.
- To reduce LLM cost, two *different* requests must be treated as equivalent. That is the last column, and it is where the new idea sits.
- Richer replies make this worse. Adding one version field moved U1 from 9 to 13 requests and from 4 to 6 schedules. Timestamps, trace IDs and counters in real tool replies would make almost every pair of calls look dependent.

## 5. The recommended paper

> **Working title:** *Same Decision, Different Reply: Decision-Centric Partial-Order Reduction for LLM Agents*
>
> **Thesis:** For LLM agents, two tool-call orders should count as equivalent when they lead to the same *decisions*, not the same *observations*. This cuts LLM calls that no observation-preserving reduction can cut, with a bounded and measured risk of missing a violation.

### Example

A routing agent reads `{"eligible": ["S1","S2"], "generation": 7, "trace_id": "ab3"}`. If a maintenance agent touches an unrelated server first, the reply has generation 8 and a new trace ID. Every existing method calls these orders dependent and explores both. If the agent's choice depends only on `eligible`, one is enough. If a policy tells the agent to check `generation`, both are needed. **Which fields matter is a property of the agent and can be measured.**

### Definitions

- **Request:** everything the model sees at a decision.
- **Projection ρ:** a function that masks chosen reply fields in a request.
- **ε-sufficient:** ρ is ε-sufficient for an agent if any two reachable requests with the same projection give decision distributions within total variation distance ε.
- **ρ-independent:** two actions are ρ-independent if both orders keep each other enabled, reach the same world and pending work, trigger the same monitor events, and give every agent the same *projected* history.

### Results to prove

| | Statement | Difficulty |
| --- | --- | --- |
| **T1. Request invariance** | If independence preserves each agent's ordered observations, and a search covers every equivalence class, then it issues the same set of distinct requests as exhaustive search. | Low. It is short, and it reframes the area |
| **T2. Bounded loss** | If ρ is ε-sufficient, then two ρ-equivalent schedules have violation probabilities that differ by at most ε·D, where D is the number of decisions after they first differ. | Medium. The plan is to couple the two runs decision by decision. Equal projections are transitive, so the bound should not grow with the number of swaps |
| **T3. Coverage** | Exploring one schedule per ρ-class finds the worst-case violation probability to within ε·D. | High. Agents are random, so schedules must react to outcomes. Reduction for Markov decision processes needs an extra branching condition, and we must adapt it |
| **T4. Contract change** | Adding a truthful reply field can only remove independence, and only between that tool and writers of the field's source data. This gives a sound set of orders to re-test. | Medium. It covers the current reuse study |

T2 assumes deterministic tool effects, a finite horizon, a scheduler that sees only projected state, and a property defined over the world and tool calls. State these openly.

**The hardest open problem** is that ε-sufficiency is a claim about *all* reachable requests, while we can only sample. Testing every request would remove the saving. The practical answer is to sample a representative of each class, audit a random fraction of the rest, and stop merging where the audit fails. This gives an *average-case* guarantee over the audited requests, not a worst-case one. The paper must say so.

### Algorithm

1. Start with ρ as the identity. This is ordinary observer-aware DPOR and is always the safe fallback.
2. Propose fields to mask, using their data source and a small live ablation.
3. Test each proposal with repeated draws, against same-request repeats as the noise level.
4. Explore with ρ-independence. Reuse a class representative's decisions for the other members.
5. Audit a random share of merged requests. When one fails, unmask the field and re-explore the affected classes.
6. Report the violations, a confidence interval for each, and the bound from T2.

Steps 1, 4 and the oracle reuse existing code. The six response arms become step 3.

## 6. Novelty analysis

> **The up-to-date version is [related-work.md](related-work.md).** This section shows what we knew on 23 December 2026, before the order study.

### Closest work

"Read" says how much of each source I could open. Entries marked *partial* or *abstract* need a full reading by a team member before submission.

| Work | What it already does | What it leaves open | Read |
| --- | --- | --- | --- |
| [CoAgent](https://arxiv.org/abs/2606.15376) (June 2026, v2 on 15 Dec) | Serialisable concurrency control for agents. **v2 checks every interleaving of three-task programs, about 4.8 million executions,** with ideal deterministic agents | No reduction mentioned, no live LLM in the explorer, no role for reply content | Partial |
| [Khan](https://arxiv.org/abs/2606.17182) (June 2026) | Verified detectors for concurrency anomalies. Bounded model checking of the protocol | Detects at run time. Compares replies by string equality. Assumes deterministic generation | Partial |
| [TMerge](https://arxiv.org/abs/2612.14219) (Dec 2026) | Reuses a model reply when the rebuilt request is *identical* | Any visible difference forces a new call. This is exactly the gap we target | Partial |
| [Selective revalidation](https://arxiv.org/abs/2609.08015) (Sept 2026) | Rechecks a decision only if a recorded premise changed | Premises are written by developers. No LLM, no schedule search | Full text |
| [ChronosAttack](https://arxiv.org/abs/2609.27857) (2026) | Shows tool-result order changes LLM decisions. **Separates order effects from same-order noise.** Tries all 24 orders of four tools | One agent, no shared state, no reduction, no field changes | Partial |
| [Hidden Retriever](https://arxiv.org/abs/2610.26310) (Oct 2026) | Same noise correction for search agents. Restores order-invariance by design | One agent, sampled orders | Partial |
| [TraceFix](https://arxiv.org/abs/2605.07935) (CAIS 2026) | Model-checks agent coordination protocols in TLA+ and repairs them | Checks the protocol, not the LLM's reaction to replies | Partial |
| [AgentCheck](https://arxiv.org/abs/2607.11098), [Chronicle](https://arxiv.org/abs/2609.20625) (2026) | Replay with changed tool responses, and regression tests by cut-point replay | No concurrent schedules. Chronicle states parallel calls are not captured | Partial |
| [Agent–tool boundary anomalies](https://arxiv.org/abs/2609.15397) (NeurIPS 2026 workshop) | Catalogue of effect anomalies. Census of 98,291 MCP tools | No exploration | Abstract |
| [ODPOR with observers](https://link.springer.com/chapter/10.1007/978-3-319-89963-3_14) (TACAS 2018), [with context sensitivity](https://docta.ucm.es/entities/publication/7b979ee4-44d9-42e1-b9d2-c5d9e05e8369/full) (Albert et al.) | Dependence that exists only if someone observes it | Observation is the finest thing they look at | Abstract |
| [Value-centric](https://arxiv.org/abs/1909.00989) and [reads-value-from](https://arxiv.org/abs/2105.06424) DPOR | Coarser equivalence based on values read | Exact values, deterministic programs | Abstract |
| [Approximate POR](https://arxiv.org/abs/1610.06317) (FM 2018) | ε-independence for actions that nearly commute | Continuous state distance, not decision distributions | Abstract |
| [POR for Markov decision processes](https://iccl.inf.tu-dresden.de/web/Inproceedings3251558530) (QEST 2004) | Reduction that preserves properties of probabilistic systems | Exact independence with known probabilities | Abstract |
| [RECONTEST](https://valerio-terragni.github.io/assets/pdf/terragni-icse-2015.pdf) (ICSE 2015), [regression model checking](https://digitalcommons.unl.edu/cseconfwork/130/) (ICSM 2009) | Re-test only what a change can affect | Code changes, not reply contracts or model behaviour | Main sections / abstract |

### What is ours, what is shared, what is taken

| Claim | Verdict |
| --- | --- |
| Concurrent agents have race conditions | **Taken.** Several 2026 papers |
| Exhaustive interleaving checks for agent programs | **Taken** by CoAgent v2 |
| Tool-result order changes LLM decisions, corrected for noise | **Taken** by ChronosAttack and Hidden Retriever for one agent |
| First DPOR applied to LLM agents | **Appears open, but weak.** "Known method, new domain" does not carry a top-tier paper |
| Observer-aware or certified independence | **Taken.** We lose to Albert-style on two cases |
| Changing one reply field while holding all else fixed | **Partly taken.** AgentCheck perturbs responses. Doing it across two legal orders of concurrent agents appears open |
| Old schedules can miss bugs in a new version | **Idea taken** by RECONTEST. The reply-contract version appears open but is thin alone |
| Observation-preserving reduction cannot lower LLM cost under caching (T1) | **Appears open** |
| Equivalence defined by an LLM's decision distribution, with a tested bound (T2, T3) | **Appears open.** This is the core claim |

"Appears open" means my searches found nothing. It is not proof. Repeat the search at each gate.

### Where the novelty is most at risk

1. **A reviewer calls it "value-centric DPOR plus approximate POR".** This is the most likely objection. Answer it with T3, which neither covers, and with field-level projections learned from a black-box model. If T3 fails, the theory contribution is modest.
2. **CoAgent's authors add reduction.** They published an exhaustive explorer eight days ago. A preprint of T1 with the measurement protects priority. Aim for March.
3. **TMerge moves from identical to similar requests.** It is the nearest systems route to the same idea.
4. **T1 looks obvious afterwards.** Present it as motivation, not as the main theorem.
5. **LLM decisions turn out to depend on everything.** Then ε is large and nothing merges. The kill tests exist to catch this early.

## 7. Evaluation that would convince reviewers

### Questions

| | Question | Main measure |
| --- | --- | --- |
| E1 | How many distinct requests lead to the same decision in live agents, and for which kinds of field? | Requests per decision class. Decision distance by field type |
| E2 | At equal LLM budget, does the method find more order-dependent violations? | Distinct violations against LLM calls |
| E3 | Is the bound honest? | Observed loss against ε·D, checked where exhaustive search is possible |
| E4 | After a reply-contract change, how much must be re-tested? | New LLM calls against a full cached rerun |
| E5 | Does it find real bugs? | Confirmed reports in projects we did not write |

### Baselines, all sharing the same cache

1. Stateful exhaustive search. **This is the one that matters most.**
2. Observer-aware DPOR and the Albert-style mode.
3. Random walk, and one modern sampler such as [SURW](https://www.comp.nus.edu.sg/~umathur/publications/2025-asplos-zhao-surw-concurrency-testing/) (ASPLOS 2025).
4. RECONTEST as published, for E4.
5. Our method with auditing off, to show auditing matters.

Validate the DPOR modes against real Nidhugg on the exported models. Reviewers will not accept only our own port.

### Workloads

At least **12 workflows from 4 or more independent sources**, and no more than a third written by us. Each needs three or more agents or four or more turns.

- Conflicting task pairs on AppWorld, WorkBench and AIOpsLab. CoAgent used these suites, but I found no statement that its pairs are public. Someone who does not know the method should write ours.
- PASC shared-Git runs. These are already qualified in this repository and have a public replication package.
- LangGraph parallel tool calls, where Khan reproduced a real reordering.
- Open-source multi-agent projects, for E5.
- Keep H1–H3b and U1–U4 as unit tests only.

### Statistics

- **The workflow is the unit, not the schedule or the sample.** The report's live study had four families, and with four pairs the smallest possible two-sided p-value is 0.125. Six give 0.031. Twelve give 0.0005.
- Always compare across-order change with same-order repeats, as ChronosAttack does.
- With four possible decisions, 100 draws estimate a distribution to an expected distance of at most about 0.10. Small ε is expensive, so report the ε we can afford.
- Use three model families, including one open-weight model with pinned weights that we host. Hosted models change without notice.
- Fix hypotheses, thresholds and exclusions before the main run. Someone who did not write the method should hold the final workloads.

**Call budget:** workflows × distinct requests × draws × models. For example, 12 × 300 × 20 × 3 = 216,000 calls. Measure the real request count in the pilot and price it before committing. Stop sampling early where decisions are unanimous.

## 8. Kill tests and fallbacks

Run these before building the algorithm.

| Test | Continue if | Otherwise |
| --- | --- | --- |
| **K1. Is there room?** Six larger workflows, one live model. Count distinct requests per distinct decision. | Median of at least **3×**. Toy cases gave 1.0× to 2.0× | Fallback A |
| **K2. Are fields really ignorable?** Mask timestamps, IDs and counters. Compare the decision change with same-request noise. | Most such fields stay within noise in at least two model families | Fallback A |
| **K3. Do violations survive?** Merge on the K2 fields where the full answer is known. | Loss is within the T2 bound | Narrow to fields where it holds, or Fallback B |
| **K4. Does T3 hold on paper?** Two-agent case with random decisions, checked by the supervisor. | Proof or a clear extra condition | Publish T1 and T2 with a weaker coverage claim |

The 3× threshold is my judgement. Agree on it before seeing the data.

**Early warning on K1 (iteration 5, scripted agents).** The six ported workflows give a median of 1.96 requests per decision. With the same calls, the best any agent could reach is a median of 2.0. K1 passes only if live agents make different calls that create more distinct requests. Do not lower the threshold or swap workflows because of this result. Run K1 live as early as possible, and prepare Fallback A alongside it.

### How K1 and K2 decide together

**Agreed on 24 December 2026, before K1 had a result.** K1 alone does not decide. Its replies carry no timestamps, IDs or revision numbers, and those are what the main idea would merge. With one such number added, the scripted workflows go from a median of 1.96 requests per decision to 3.6 (a revision) or 11.7 (a number that changes on every call). See iteration 8 in the [research log](research-log.md).

1. Finish K1 and report its result against 3×, whatever it is.
2. Survey the replies of real tool servers by the rule in [reply-survey.md](reply-survey.md), which was fixed before looking at any of them.
3. Run [K2](k2-protocol.md) to see whether live agents ignore such fields.

| K1 | K2 | Survey | Then |
| --- | --- | --- | --- |
| At least 3× | Passes | Any | Continue with the main idea |
| Below 3× | Passes | At least half of the servers | Continue, and limit the claim to tools with such replies |
| Below 3× | Passes | Fewer than half | Fallback A |
| Any | Does not pass | Any | Fallback A |

**The strongest objection to this:** anyone can strip a timestamp by hand. The paper must therefore also show fields where a hand-written mask is wrong, such as a revision that some agents are told to check, and that the audit catches them. Without that, the contribution is thin.

**Survey result (24 December 2026):** 10 of 20 servers return such a field, exactly half. All ten return a time that belongs to the record, in eight cases when it was last changed. None returns a store-wide revision or a number that changes on every call, so the 3.6 and 11.7 above do not describe them. With last-changed times, the scripted workflows give a median of 2.96. The saving to expect is therefore about 3×, not 10×. Details are in [reply-survey.md](reply-survey.md#result).

**K2 now tests the last-changed time too.** Decided by the user on 24 December 2026, before any K2 call and before K1 had a result. A model passes only if it ignores this field and at least two of the other three. This makes K2 harder to pass, but it tests what real servers return.

**Outcome (24 December 2026): K2 does not pass, so the rule gives Fallback A.** The first of the two planned model families is shown to ignore the last-changed time and one other field, but not the third one it needs. The model is too noisy to tell, rather than clearly sensitive to these fields ([result](k2-protocol.md#result-of-the-first-family)). K1 has no official result yet. Its first run gave 1.28 against 3, and could have reached 1.54 at best. The main idea stays useful as theory (T1), and as a question for later with steadier models.

- **Fallback A: an empirical paper.** "How schedule-sensitive are live multi-agent systems?" Use the same workloads, live models, noise correction and an open benchmark, plus T1. Suits ASE, ISSTA or EMSE. A null result is still useful here.
  - **Drafted on 24 December 2026** in [order-study-plan.md](order-study-plan.md), before K1 or K2 had a result. It covers the closest papers, measures, sample size, go/no-go points and dates.
  - **Narrower than first thought.** CoAgent already shows that overlapping agents go wrong on tasks written to conflict, and TMerge measured, on 36 randomly picked task groups, how often one task changes what a later one sees. What is open is how often the result is wrong for ordinary tasks, and how much of the difference is only the model's randomness.
  - **First signs:** two benchmark tasks write the same record in 0.6% to 2.1% of pairs. In the first live run, no order gave final records that taking turns could not give. With scripted agents, 1 of 18 pairs did.
  - **On the original τ²-bench tools (iteration 13):** with the reference answers, order can matter for 107 of 7,434 pairs of tasks. Only 3 can end in records that taking turns never gives, and then a tool always refuses a call.
  - **On the original WorkBench tools (iteration 15):** scripted agents that look before they write can clash in 2,549 of 237,633 pairs, about as rarely. But 1,513 of these can end in records that taking turns never gives, mostly double bookings, and almost never does a tool complain. So the likely result is no longer "rarely wrong" for every benchmark. It may be "wrong where the tools do not check".
  - **With live agents (iteration 16):** a small [pilot](live-pilot-protocol.md#result) on pairs that we had picked as risky. Live agents overwrite each other's changes too, and no tool complained in the pairs that finished. In nearly all of these runs, no tool reply had shown the agent the other one's change. **Correction:** 1,272 of the 1,513 pairs above are double bookings, and WorkBench's own search causes those even when agents take turns. So they do not count as damage from overlap.
- **Fallback B: a regression-testing paper.** T4 plus a real RECONTEST comparison. First check that it beats a full cached rerun. A changed field alters every later request of the agent that reads it, so the saving may be small.
  - **Weaker after iteration 2.** On our six reuse pairs, published RECONTEST misses the bug from half of the agent orders in the three pairs whose new version can fail in a new way. One extra pattern, reversing a conflicting pair, removes every miss and needs no more runs than fresh DPOR. These pairs therefore cannot support a claim over RECONTEST-style methods.
  - **What is left:** bugs that need two reversals. The second conflict appears only after the first is reversed, so one observed trace cannot suggest it. A synthetic test shows this. The fallback needs real workflows with that shape.

## 9. Work plan

Owners are suggestions based on who built what. Change them as needed.

| Phase | Dates | Work | Done when | Suggested owner |
| --- | --- | --- | --- | --- |
| **P0. Repair** | 24 Dec – 10 Jan | Close the open rows in section 3. Rerun everything in the pinned environment and issue a v2.2 manifest. Merge the draft and report onto one evidence base | Every number in both documents traces to a committed file | Vedant (code), Utkarsh (documents) |
| **P1. Kill tests** | 11 Jan – 7 Feb | Port six larger workflows. Run K1 and K2 live. Attempt K4 on paper | Gate review on **8 February** with written go or no-go | Virat (workflows), Vedant (live runs), Utkarsh (K4) |
| **P2. Theory and algorithm** | 8 Feb – 28 Mar | Full proofs of T1 and T2, then T3. Add projections and auditing to the explorer. K3. Preprint of T1 and the measurement | Zero loss at ε = 0 against the oracle. Proofs read by someone outside the team | Utkarsh and Vedant |
| **P3. Workloads and baselines** | 22 Feb – 18 Apr | Reach 12 or more workflows. Real Nidhugg. SURW. Published RECONTEST (done early). Independent authors for held-out cases | Every baseline passes the oracle on small cases | Virat |
| **P4. Main experiment** | 19 Apr – 23 May | Freeze the protocol. Run E1–E5. Report bugs upstream | All runs in hashed manifests, deviations listed | Vedant |
| **P5. Reproduce and write** | 24 May – 2 Jul | Clean-machine reproduction by someone who did not write the code. Paper and artifact | Supervisor sign-off | All |

**Since 24 December, parts 4 and 5 of the [checklist](progress-checklist.md#part-4-the-study) replace phases P2 to P5.** Most of P2 to P4 belongs to the first idea, which is set aside.

**P0 on 23 December: the code repairs are done.** Each one is tested and logged in [research-log.md](research-log.md). What remains, in order:

1. ~~Install the pinned environment and repeat the results in it.~~ **Done** (iteration 4). ~~Restore the `PASC/` checkout (`ae1ee63`), which one test needs.~~ **Done** on 26 December (step 2.11 of the [checklist](progress-checklist.md)). ~~Run the full confirmatory suite and issue the v2.2 manifest.~~ **Done** on 27 December ([result](protocol-v2.2.md#result)).
2. Settle row 4: either commit the raw logs behind the report's live-model numbers or remove those numbers. Then rebuild `main.pdf`.
3. ~~Start P1 by porting the six larger workflows.~~ **Done** (iteration 5). Still open: a teammate checks the ports against the pinned sources.
4. ~~Build the live K1 run with the upstream task texts and a spending limit.~~ **Done** (iteration 6), and rehearsed with scripted agents. The live run with `gemini-helium` started on 24 December (iteration 8) and stopped after 12 replies, because a free key allows only 20 requests a day. It then moved to NVIDIA's free service. The first complete run, with Nemotron 3.5 Lightning, does not count, because only 11 of 18 agents did their task (iteration 11). The fallback model, Nemotron Ultra, has done two of six workflows and is not being served at the moment. K2 on Lightning is complete and does not pass ([K1](k1-protocol.md), [K2](k2-protocol.md)).
5. Have a teammate review the explorer fixes of iteration 6, then extend the proof of Theorem 2 to agents with several open calls and to guards that close and reopen. The old 10,000-seed evidence did not test the DPOR code. See the [correction](soundness-theorem.md#correction--24-december-2026).

### Files expected to change

| Area | Change |
| --- | --- |
| `src/workflow_specs/recontest.py` | Published RECONTEST algorithm. **Done** (iteration 2) |
| `src/real_systems/staged_backends.py` | Pass on violations that an adapter reports itself. **Done** (iteration 3) |
| `src/dpor_explorer/projection.py` *(new)* | Projections, class membership, audit |
| `src/dpor_explorer/explorer.py` | Accept a projection in the independence check. Identity must reproduce today's results exactly |
| `src/exhaustive_ref/` | Stateful cached baseline, **done** (iteration 1). Exact violation probabilities still to add. Both kept import-isolated |
| `src/live_agents/` | Repeated draws per request, raw logs committed without keys |

### Stop doing

- M18 ranking, more certificate caching, and schedule-count comparisons on toy cases.
- Adding more team-written workflows as evidence.
- Claims of "production-grade", "exact" or "unseen" that the data does not support.

## 10. Venue

| Venue | Deadline (AoE) | Advice |
| --- | --- | --- |
| [ISSTA 2027](https://conf.researchr.org/track/issta-2027/issta-2027-research-papers) | Abstract 8 Jan, paper 11 Jan 2027 | **Skip.** Not enough time to fix section 3 properly |
| [CAV 2027](https://conferences.i-cav.org/2027/cfp/) | 20 Jan 2027 | **Skip.** Proofs are not ready |
| [ASE 2027](https://conf.researchr.org/track/ase-2027/ase-2027-research-track) | Abstract 4 Mar, paper 10 Mar 2027 | Only for Fallback A, and probably too early for it. See [its plan](order-study-plan.md#dates) |
| [OOPSLA 2027, round 2](https://2027.splashcon.org/track/splashoopsla2027) | 7 Apr 2027 | Best fit for the theory. Realistic only if T3 is proved by early March |
| **ICSE 2028** | Abstract 24 Jun, paper 2 Jul 2027 ([community tracker](https://se-deadlines.github.io/)) | **Main target.** Confirm on the official call when it appears |

FSE 2027 has closed. EMSE and STVR remain sensible journal routes for either fallback.

## 11. What was checked, and what was not

**Checked**

- Read `plan.md`, the ideation document, research log, protocol v2.1, claim decision, soundness notes, findings and the paper draft in full. Read most of the report's method, results and conclusion.
- Read the explorer, certifier, cache, staged engine, U1–U4 models, intervention code and confirmatory runner.
- Ran all 31 test modules on Python 3.15 without project dependencies. Every failure was a missing package. With a minimal local stand-in for `jsonschema`, four more modules passed. The remaining errors need `httpx`, `fastapi` or the PASC checkout.
- The manifest verifier passed with the published digest.
- My U1 and U2 reruns matched the published counts exactly (118 to 52, and 28 to 3), so the stand-in does not explain the U3 result.

**Not checked**

- The full 122-test claim, live providers, CBMC and Nidhugg were not run here.
- The three PDFs were not opened. The report was read from `project_V3.tex`, and its first three chapters only in part.
- Parts of `live_agents/`, the individual backends and the older runners were only skimmed.
- Several papers were read in part, as marked in section 6. Other 2026 papers cited in this repository were not re-verified.
- T1 to T4 are proposals. None is proved.

## Appendix. Reproduce the two main audit findings

Run in the project environment from the repository root with `PYTHONPATH=src`. At `bc47d97` the first line reads `flagged 0 | payouts after hold 119`, which is the bug. With the fix, the monitor and the call log agree:

```text
U3 monitor flagged 57 | payouts after hold 57 | runs 128
U2 states 963 | DPOR schedules 10 | requests 18 vs 18 | same set True
```

```python
import json, random
from collections import deque
from dataclasses import asdict
from dpor_explorer.explorer import ExplorerMode, explore_workflow
from workflow_specs.unseen import build_unseen_git_staged, build_unseen_mcp_staged

# A. U3: compare what the monitor reports with what the call log shows.
wf = build_unseen_mcp_staged(arm="rich")[-1]
flagged = actual = 0
for seed in range(128):
    rng, st, bad = random.Random(seed), wf.initial_state(), False
    while en := sorted(wf.enabled_actions(st)):
        st, _, v, _ = wf.step_with_footprint(st, *rng.choice(en))
        bad |= bool(v)
    calls = json.loads(st)["world"]["applied_calls"]
    names = [c[1] for c in calls]
    pay = names.index("settle_payout")
    flagged += bad
    actual += calls[pay][2]["mode"] == "finalize_payout" and "escalate_hold" in names[:pay]
print("U3 monitor flagged", flagged, "| payouts after hold", actual, "| runs 128")

# B. Distinct model-visible requests: all reachable states vs one DPOR run.
def recorded(wf):
    seen = set()
    for actor, policy in list(wf.policies.items()):
        def ask(req, policy=policy):
            d = asdict(req) if not isinstance(req, dict) else req
            seen.add(json.dumps([d[k] for k in ("system", "actor", "messages", "tool_schemas")], sort_keys=True))
            return policy(req)
        wf.policies[actor] = ask
    return seen

full = build_unseen_git_staged(arm="rich")[-1]
all_requests = recorded(full)
todo = deque([full.initial_state()])
states = set(todo)
while todo:
    s = todo.popleft()
    for a in full.enabled_actions(s):
        n = full.step_with_footprint(s, *a)[0]
        if n not in states:
            states.add(n)
            todo.append(n)
red = build_unseen_git_staged(arm="rich")[-1]
dpor_requests = recorded(red)
r = explore_workflow(red, ExplorerMode.ALBERT_ODPOR_CS_OB, auto_certify=False)
print("U2 states", len(states), "| DPOR schedules", r.schedules_explored,
      "| requests", len(all_requests), "vs", len(dpor_requests),
      "| same set", all_requests == dpor_requests)
```
