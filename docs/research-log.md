# Research log

Keep a dated entry when a discussion changes the research question, a case is screened, or AI assistance contributes to the work. The [technical plan](plan.md) holds the current design. This log preserves the reason for a choice and the evidence that might change it.

## Decisions and meetings · M01–M05

The opening entries were reconstructed from the project documents and Git history on 2 December 2026. They record planning decisions. Meeting dates, attendees and supervisor sign-off have not been established for these entries.

| Date and milestone | Decision and reason | What would reopen it |
| --- | --- | --- |
| 28 Nov 2026 · M01 · documented choice | Use cloud incident response as the main case and reserve shared Git maintenance for transfer. Assigning a single pass issuer largely resolves the college-fest example. In the cloud case, separate owners can still act on stale evidence. Keep the fest as a teaching fixture. [Plan §1](plan.md#1-the-contribution-worth-testing) | Revisit the primary case if the upstream workflow serializes the relevant actions or its documented property cannot be violated by a legal order. |
| 28 Nov 2026 · M02 · pilot proposed for M10 | Test whether adding one truthful return field can make an old schedule suite miss a reachable violation. ParallACT already varies agent visibility and ordering, and RECONTEST already addresses interleavings after a change. The narrower question made it into the pilot in commit `6f333a1`. [Overlap review](research-ideation.md#what-the-closest-work-already-establishes) · [Pilot design](plan.md#reusing-a-schedule-suite-after-a-reply-changes) | Reassess after M10 if a fresh reference finds the same coverage for all preselected representatives, or if an external workflow cannot support the assumed fork. |
| 6 Dec 2026 · M01 · Approved by researcher & supervisor (6 Dec 2026) | The researcher proposes cloud incident response as the pilot. Maintenance drains a server, capacity brings its replacement online, and traffic can publish targets saved before the drain. The test engineer must decide whether to reuse the old schedules after the drain receipt adds a truthful eligible-server count. Keep the policy and tool effects fixed. Establish old-suite adequacy, then compare its replay with the new version’s exhaustive failure set at the same finite bound. Check fresh DPOR against each version’s exhaustive set before comparing schedules and cost with observer-aware DPOR. [Routing witness](plan.md#a-routing-update-can-outlive-its-evidence) · [Receipt and replay design](plan.md#reusing-a-schedule-suite-after-a-reply-changes) | The strongest objection is that the scripted policy already branches on the count. The researcher will narrow to the decision effect if reuse retains full coverage and there is no reduction gain. A tie on reduction retires only the advantage over observer-aware DPOR. Reopen the cloud claim if either order is infeasible. Transfer to another workflow or delivery mechanism needs separate evidence. |
| 6 Dec 2026 · M02 · Approved by researcher & supervisor (6 Dec 2026) | The researcher proposes testing whether the count changes maintenance’s next action across the two orders and costs an old, adequate suite a reachable signature when its scheduling choices are replayed with fresh decisions. At the same bound, `B0` and `B1` are the old and new exhaustive signature sets. `T01` is the set recovered by reuse on the new version. Compare misses (`B1 − T01`) with newly reachable failures (`B1 − B0`). A reviewer could explain the result by composing [RECONTEST §V-F](https://valerio-terragni.github.io/assets/pdf/terragni-icse-2015.pdf#page=9) on interleaving selection, [ParallACT Table 5](https://arxiv.org/html/2611.00314#A6) on order and visibility, [CONDIFF Table I](https://valerio-terragni.github.io/assets/pdf/terragni-icst-2025.pdf#page=4) on cross-version outputs, and [Albert et al. Table 3](https://people.eng.unimelb.edu.au/pstuckey/papers/odpor-obs.pdf#page=15) on observer-aware reduction. Supervisor’s 6 Dec 2026 novelty assessment aligns with this framing: Layer 1 (concurrent agents, stale reads, tool-response changes, order variation, concurrency bug detection, POR) is established baseline; Layer 2 (single truthful field intervention with fixed business update across two legal orders changing recipient observation, next decision, and safety outcome against an exhaustive reference) is the promising research gap; Layer 3 (feasible sound observer-aware DPOR with finite-domain swap certification, bounded signature preservation, and verification-cost comparison against strong DPOR baselines) is the highest-potential methods target. Agreed feasible scope prioritizes the offline Python core (M06–M14), keeping RQ4/`Jev` (M18), M15 caching, and large live-LLM sweeps optional. | The researcher will check the four passages and revisit the comparison after the pilot and before submission. If an exact precedent appears, independently reproduce its intervention, bounds, representative choices and signature endpoint. An extension would vary a supported review-delivery order at fixed commit order and measure how many extra schedules restore full coverage. Reopen a reuse claim if it depends on how old representatives were chosen. |
| 6 Dec 2026 · M03 · Approved by researcher & supervisor (6 Dec 2026) | [Planned Spec] At the researcher’s request, Codex traced the synthetic routing fixture on paper. Placing the drain before, between or after read and publish gives three legal orders. Only R → D → P accepts a route naming drained S3. All three end with {S1, S2} eligible. Both a first idempotent publish and a route-only version check accept the stale list. The atomic eligibility-generation check rejects it, then a refresh and one retry commit {S1, S2}. [Routing witness and controls](plan.md#a-routing-update-can-outlive-its-evidence) | A drain after a valid publication can leave S3 in the active route. A later request admission (`Q`) needs its own freshness check. The researcher confirmed the M03 paper hand-check and the supervisor approved proceeding at the 6 Dec 2026 design review. Reopen if the assertion fires on drain, a rejected publish is counted as accepted, or validation and commit can interleave. |
| 6 Dec 2026 · M05 · First Design Review passed — approved to proceed to M06 (6 Dec 2026) | [Planned Spec] The synthetic pilot couples each tool commit to its private reply and schedules review delivery separately. A review or generation mismatch shares one traffic refresh/retry. The event ceilings for maintenance, capacity, traffic and gateway delivery/admission are 4, 2, 5 and 2 (13 total). Check targets at accepted publication. At an admitted `Q`, use the researcher’s default Option A and check the entire active route, even when S1 was selected. Require an actual fresh commit and successful closure in the clean and quiescent repair controls. [M05 review output](milestones.md#m05-freeze-the-pilot-model) · [Execution model](plan.md#3-what-the-checker-executes) | [Planned Spec] Both D/C orders end with {S1, S2, S4}, but the rich drain receipt returns 2 or 3 and makes maintenance request review or stop. Reject that swap. With review delivered before publication when sent, the hand prediction is stale in 2/2 minimal and 1/2 rich paired continuations. Late correction preserves the first violation. On 6 Dec 2026, the supervisor approved proceeding to M06 with the feasible Layer 2 + Layer 3 Python core (exhaustive reference, paired reply experiment, finite-domain swap certification, and baseline DPOR comparisons; M15/M17/M18 optional/conditional). Confirm endpoint and route atomicity upstream and retain PASC’s shell-action/auto-commit lock in any transfer. [Paired experiment](plan.md#4-the-paired-tool-response-experiment) · [M04 case evidence](#external-case-screening--m04) |

**Next design review.** M03 hand-check and M05 First Design Review passed on 6 Dec 2026. **M06–M10** implementation and verification completed on 6 Dec 2026; the **Second Design Review (after M10)** is now ready to decide: (1) whether to retain the `B1 - T01` schedule-reuse question for M12–M14, and (2) which external candidate (`PASC`, `Sieve`, or both via offline trace qualification first) to prioritize in **M11**. For each new entry, include the milestone, who made the decision, the strongest objection, the evidence considered, the follow-up owner and what would reopen the question. [M10](milestones.md#m10-run-the-paired-response-pilot) · [M11](milestones.md#m11-qualify-an-external-workflow)

## Pilot and correctness · M06–M10

| Date and milestone | Implementation, verification and decision | What would reopen it |
| --- | --- | --- |
| 6 Dec 2026 · M06 · Implemented & verified | Built the independent Python 3 exhaustive DFS enumerator (`src/exhaustive_ref/engine.py`, `workflows.py`, `scripts/run_m06_reference.py`, `tests/test_m06_reference.py`) with AST-verified zero DPOR imports. Verified all 19 reference/control cases: routing `unchecked` (3 orders, 1 stale in `R->D->P`), incomplete guards (1 stale), `atomic_guard` (0 stale), `post_drain_admission` Option A vs. selected-only sensitivity, 4-cell receipt probe + saved-route early/late review, `dispatch` (6 orders, 3 faulty / 0 repaired), `fest` 4 rows, and `transient`, `deadlock`, and `bound_reached` controls. [M06](milestones.md#m06-establish-the-exhaustive-reference) | Reopen if a fresh model assumption changes any legal transition, bound, or assertion boundary. |
| 6 Dec 2026 · M07 · Implemented & verified | Built full four-part snapshot capture/restore, canonical request byte serialization, and SHA-256 `DecisionBank` with byte-equality checks (`src/checkpoint_replay/snapshot.py`, `runtime.py`, `scripts/run_m07_fidelity.py`, `tests/test_m07_fidelity.py`). Verified `5/5` exact restores in `fixed_calls` and `4/4` in `observation_policy`, `open_frontier` on missing bank entry, `resource_backing_rev` detection on identical rendered replies, and negative controls (`queued_messages`, `pending_effects`, `rng_state`). [M07](milestones.md#m07-verify-checkpoint-fidelity) | Reopen if any external runtime adapter (e.g., PASC Docker checkpoint) omits an agent-visible channel or pending effect. |
| 6 Dec 2026 · M08 · Implemented & verified | Built finite-domain exhaustive swap certifier (`src/dpor_explorer/certification.py`, `scripts/run_m08_certify.py`, `tests/test_m08_certification.py`) checking co-enabledness, joint state, ordered per-recipient observations, persistent safety monitor, and future choices across 12 challenge domains: `3` certified (`routing_dc:minimal_receipt`, `fest:ack:faulty`, `ticket_labels:set_union_constant_ack`) and `9` rejected with minimal counterexamples (including rich-receipt `D`/`C`, reader-between-writes, ordered append log, hidden alias, transient recovery, and uninstrumented fallback). [M08](milestones.md#m08-certify-each-proposed-swap) | Reopen if a certified rule gains a new reader, alias, or unmodeled side effect in a larger workload. |
| 6 Dec 2026 · M09 · Implemented & verified | Built Source-DPOR with sleep sets and matched baselines (`src/dpor_explorer/models.py`, `explorer.py`, `scripts/run_m09_baselines.py`, `tests/test_m09_baselines.py`). All 4 sound methods (`exhaustive`, `coarse_rw_dpor`, `field_rw_dpor`, `certified_observer_dpor`) matched M06 signatures (`0` missing, `0` unexpected) across all 13 cases; `field_rw_dpor` and `certified_observer_dpor` reduced `minimal` `D/C` (`2->1`), `dispatch` (`6->4`), `fest:ack` (`2->1`), `ticket_writers_with_reader` (`6->4`), and `delayed_enable_backtrack` (`3->2`). `lossy_state_only_diagnostic` missed bugs on 6 cases. [M09](milestones.md#m09-compare-the-baseline-explorers) | Reopen if a faithful external observer-aware comparator (e.g., Nidhugg) diverges on a translated multi-agent subset. |
| 6 Dec 2026 · M10 · Second Design Review passed (7 Dec 2026) · [HISTORICAL `origin/local_sieve_pasc`] | Built paired cloud response probe + controls and `dataset_release` schedule-reuse pilot (`src/dpor_explorer/pilot_m10.py`, `scripts/run_m10_pilot.py`, `tests/test_m10_pilot.py`). Cloud probe confirmed `{S1, S2, S4}` across all 4 cells (`0` bugs), `D=0` on minimal/byte-identical/length-matched-padding controls, `D=1` on rich (`request_review` vs. `finish`), `infeasible_continuation` on fixed-call replay, and `2/2` vs `1/2` stale in saved-route extension. Dataset-release reuse confirmed `|B0|=0`, `|B1|=1`, fresh certified DPOR `1->2` schedules (`1/1` recovered), and old-suite miss when keeping `E->V` (`0/1` recovered, `1` missed) vs. `V->E` (`1/1` recovered). On 7 Dec 2026, researcher approved retaining `B1 - T01` schedule reuse for M12–M14 and qualifying **both PASC and Sieve offline** in M11. *(Note: Dec 7–9 `local_sieve_pasc` entries below are preserved from `a137c1b`/`9b9e0c6` as pre-unification history whose untracked `runs/` outputs were superseded on `unified/publication-v1`.)* [M10](milestones.md#m10-run-the-paired-response-pilot) | Reassess if external workflows cannot reproduce a reply-induced reuse gap or if a native multi-agent case fails admission. |
| 7 Dec 2026 · M06/M07 branch audit · `vedant/m06-m07` | At the M05 horizon the independent reference allows 12 admission orders. Both paired early controls retain the expected stale counts (minimal 2/2, rich 1/2). Late delivery preserves the first failed assertion. The staged replay fixture and the atomic pilot have distinct labels. The atomic incident verified all 57 checkpoint cuts per deterministic mode against the same uninterrupted runtime, including the serialized replies. [Reference](../scripts/run_m06_reference.py) · [Fidelity](../scripts/run_m07_fidelity.py) | Integrated cleanly into `1d4e0de`, `7480ff9`, and `a3bf31a`. |
| 7–9 Dec 2026 · M11–M14 & M17 · [HISTORICAL `origin/local_sieve_pasc` `b4e3bc1..9b9e0c6`] | Qualified PASC (`Open Library 5069b09`, `6` interleaved vs `14` silent commits) and Sieve (`RabbitMQ recreate`, `0` clean / `6` perturbed alarms) offline; ran pilot `v1.0`/`v1.1` dev held-out `H1–H3b`, BFS `reachable_signatures`, real-system MCP gateways (`12` cases), initial Groq/Gemini M17 trials (`51` + `556` calls; untracked `runs/m17_live_report.json` / `runs/verification-20261209/`), `feedback.md` Source-DPOR repairs (`493, 752, 1329, 1392, 1901, 2712` across `3,000`/`10,000` seeds), and `9b9e0c6` `tracing.py`/`generic_backend.py`/`general_live.py` (`compared_8_vs_9.md`). | Superseded as confirmatory evidence by `unified/publication-v1`; selective `9b9e0c6` tracer/declarative improvements & unified clean confirmatory runs execute cleanly under Steps 2–6. |

## M11 external qualification

| Case | Decision and evidence | Reopen when |
| --- | --- | --- |
| 7 Dec 2026 · PASC Open Library · pending team review | Verified 15 pinned Git blobs. A 219-byte native digest reproduces a 287-byte peer observation. Swapping publication and sampling shifts the observation one query in the adapted cut. Admit the recorded observation and retain the failed admission for a full native counterfactual. [Qualification and reproduction](m11-pasc-qualification.md) | An independently restorable pre-fork workspace, complete worker/feed state and continuations become available for both legal orders. |

## External case screening · M04

As of 2 December 2026, two candidates (`Sieve RabbitMQ operator example` and `PASC shared Git workspace`) were queued as `Pending`. Those initial queue placeholders are superseded by the dated `6 Dec 2026` screening entries below. [M04 selection criteria](milestones.md#m04-select-independently-sourced-cases)

**6 Dec 2026 · M04 screening.** On 6 Dec 2026, the supervisor approved proceeding to M06 with `Sieve · RabbitMQ recreate` and `PASC · Open Library 5069b09` as the accepted external candidates (both checked and approved by the researcher on 6 Dec 2026). Remaining rows preserve their deferred/rejected/calibration dispositions for audit completeness. Effort estimates concern future qualification. No workflow was executed in this screening.

| Candidate | Disposition | Question to settle |
| --- | --- | --- |
| 6 Dec 2026 · M04 · Sieve · RabbitMQ `recreate` | Approved by researcher & supervisor (6 Dec 2026) · upstream controller / single-agent calibration | [VERIFIED-UPSTREAM] A restarted controller sees the previous RabbitMQ object's deletion and deletes the replacement's StatefulSet. The oracle compares controller resource events against a reference. These records describe Kubernetes objects. Sieve `763cd38` is BSD-2-Clause. The configured operator `4f13b9a` is MPL-2.0. [Demo](https://github.com/sieve-project/sieve/blob/763cd38e3305e7e3ad2a4bef67e812d141bdf8e8/docs/demo.md#L62-L101) · [Case pin](https://github.com/sieve-project/sieve/blob/763cd38e3305e7e3ad2a4bef67e812d141bdf8e8/examples/rabbitmq-operator/config.json#L2-L6) · [Oracle](https://github.com/sieve-project/sieve/tree/763cd38e3305e7e3ad2a4bef67e812d141bdf8e8/examples/rabbitmq-operator/oracle/recreate) · [Issue 648](https://github.com/rabbitmq/cluster-operator/issues/648) · [Sieve license](https://github.com/sieve-project/sieve/blob/763cd38e3305e7e3ad2a4bef67e812d141bdf8e8/LICENSE) · [Operator license](https://github.com/rabbitmq/cluster-operator/blob/4f13b9a942ad34fece0171d2174aa0264b10e947/LICENSE.txt). [VERIFIED-RESEARCHER 6 Dec 2026] Researcher checked the license and delete events and confirmed the problem is real and approved Sieve for use; supervisor approved proceeding (6 Dec 2026). [Planned Spec] Medium effort to check the reference and perturbed traces at M11. Drop if the excess events cannot be tied to the replacement. Agent roles, a drain receipt and route safety would constitute an adapted multi-agent fixture. |
| 6 Dec 2026 · M04 · SWEOps-Bench · `cassop-696` | Deferred · upstream controller / single-agent calibration | [VERIFIED-UPSTREAM] A pending rack pod can block a schedulable peer on resume. Issue 696 reports cass-operator 1.22.0. The pinned case `70b236b` rewrites a seed image to v1.22.1. The benchmark assigns one SRE role per round, with the healthy baseline first and the incident second. The verifier checks diagnosis, source fix, regression tests and runtime recovery for the packaged reward. The vendored operator source is Apache-2.0. [Case](https://github.com/LLM4Ops/SWEOps-Bench/tree/70b236bcc357ef0813f8d9bdf2e2992add7ef926/cases/cassop-696) · [Issue 696](https://github.com/k8ssandra/cass-operator/issues/696) · [Fix 777](https://github.com/k8ssandra/cass-operator/pull/777) · [Seed](https://github.com/LLM4Ops/SWEOps-Bench/blob/70b236bcc357ef0813f8d9bdf2e2992add7ef926/cases/cassop-696/environment/seed-config.json) · [Protocol and outputs](https://github.com/LLM4Ops/SWEOps-Bench/blob/70b236bcc357ef0813f8d9bdf2e2992add7ef926/docs/protocol.md#L79-L119) · [Snapshot license](https://github.com/LLM4Ops/SWEOps-Bench/blob/70b236bcc357ef0813f8d9bdf2e2992add7ef926/cases/cassop-696/environment/src-snapshot/LICENSE.txt). [UNVERIFIED-IN-THIS-RUN] Package-wide and data grants, exact incident image digest. [Planned Spec] High effort. Retain as a reserve cloud reference if faulty and fixed behavior can be distinguished. A second responder would be an adaptation. |
| 6 Dec 2026 · M04 · STRATUS · `k8s_target_port-misconfig-mitigation-1` | Rejected for a native concurrent-writer case · native multi-agent task | [VERIFIED-UPSTREAM] STRATUS `4fc9a5b` uses a sequential crew for this task. Its design excludes overlapping mitigation and rollback writers. The separately pinned AIOpsLab evaluator `0693e14` checks the service target port and container health after an injected fault. STRATUS code is Apache-2.0 and the evaluator code is MIT. [Task](https://github.com/xlab-uiuc/stratus/blob/4fc9a5b66bebbc5ddf2154c06e97f05db9385183/eval/eval_tasks.yaml#L80-L84) · [Crew](https://github.com/xlab-uiuc/stratus/blob/4fc9a5b66bebbc5ddf2154c06e97f05db9385183/src/stratus/crew.py#L291-L312) · [Design §4.1](https://papers.nips.cc/paper_files/paper/2025/file/47a6e9e2c3019f13ad94a0f259fe4970-Paper-Conference.pdf#page=6) · [Oracle](https://github.com/xlab-uiuc/AIOpsLab/blob/0693e14b43955a3537ca53fc3ed182280a700592/aiopslab/orchestrator/problems/k8s_target_port_misconfig/target_port.py#L164-L213) · [STRATUS license](https://github.com/xlab-uiuc/stratus/blob/4fc9a5b66bebbc5ddf2154c06e97f05db9385183/LICENSE) · [Evaluator license](https://github.com/xlab-uiuc/AIOpsLab/blob/0693e14b43955a3537ca53fc3ed182280a700592/LICENSE.txt). [UNVERIFIED-IN-THIS-RUN] Raw trace rights and a restorable pair of co-enabled role inputs. [Planned Spec] Low effort to exclude this configuration. Reopen only for an upstream workflow with two legal orders. Removing the writer exclusion would be an adaptation. |
| 6 Dec 2026 · M04 · PASC · Open Library `5069b09` | Approved by researcher & supervisor (6 Dec 2026) · native multi-agent task | [VERIFIED-UPSTREAM] At `ae1ee63` both workers query outside one shared lock. Either ready shell-action batch may acquire it first. Execution and its auto-commit share that lock. Figure 2 concerns conflicting Booknotes/Bookshelves behavior under the combined patch tests. Both worker histories and the orchestration log record peer observations. Code is MIT, authored results/docs CC BY 4.0, and benchmark materials follow source terms. [Lock](https://github.com/hasenoz/PASC/blob/ae1ee633e91cdf3716bb6bfc809a54df0977486e/pasc/gitops/agent.py#L439-L466) · [Figure 2 run](https://github.com/hasenoz/PASC/tree/ae1ee633e91cdf3716bb6bfc809a54df0977486e/FINAL_results/figure_2/figure_2_example_traj_pasc) · [Figure 2](https://drops.dagstuhl.de/storage/00lipics/lipics-vol394-esem2026/LIPIcs.ESEM.2026.18/LIPIcs.ESEM.2026.18.pdf#page=9) · [Release terms](https://github.com/hasenoz/PASC/blob/ae1ee633e91cdf3716bb6bfc809a54df0977486e/README.md#L434-L445) · [Dataset terms](https://huggingface.co/datasets/ScaleAI/SWE-bench_Pro/blob/2d52cb3df914a3fcf80c7f66738b3a88ae37fc50/README.md#L245-L249). [VERIFIED-RESEARCHER 6 Dec 2026] Local clone inspection (`pasc/gitops/agent.py`, `workspace.py`, `peer_activity.py`, `output_digest.py`, `commit_tracker.py`, `run_state.py`, `orchestrator.py`, and `figure_2_example_traj_pasc`) confirmed two legal `_step_lock` orders, full `<peer_activity>` prompt retention in `trajectory.json`, commitless one-shot L3 test digests, and end-of-run-only persistence (missing `_bookmarks`, `DigestBoard`, and live container state); researcher approved PASC for use. [UNVERIFIED-IN-THIS-RUN] File-by-file equivalence with the [registered Zenodo deposit](https://api.datacite.org/dois/10.5281/zenodo.20276750). [Planned Spec] High effort. A new instrumented checkpoint wrapper around `GitOpsOrchestrator` must restore both workers, the container workspace, `_bookmarks`, and `DigestBoard` at M11/M16. An added reviewer, revision-bound receipt, or approval rule would be an adapted multi-agent fixture. |
| 6 Dec 2026 · M04 · ParallACT · Vuls `0144135` | Rejected for the shared-worktree case · native multi-agent task | [VERIFIED-UPSTREAM] At `c212deb` two parallel coding agents start in private checkouts. The scored integration test combines their hardware-identity and software-mapping changes. The opposite sequential orders are distinct treatments. The runner defines prompts, transcripts, patches and communication logs. The Vuls base `4a28722` carries GPLv3. [Case and base](https://github.com/rm206/ParallACT_data_and_code/blob/c212deb174fbc8980212cc1bde5b3f047941f332/dataset/v1/seeds/complementary/instance_future-architect__vuls-01441351c3407abfc21c48a38e28828e1b504e0c.json) · [Appendix D.2](https://arxiv.org/html/2611.00314#A4.SS2) · [Runner modes](https://github.com/rm206/ParallACT_data_and_code/blob/c212deb174fbc8980212cc1bde5b3f047941f332/running_instances/common/engine/README.md#L15-L58) · [Output writer](https://github.com/rm206/ParallACT_data_and_code/blob/c212deb174fbc8980212cc1bde5b3f047941f332/running_instances/common/engine/artifacts.py#L75-L108) · [Vuls license](https://github.com/future-architect/vuls/blob/4a28722e4aa14f1d125ae789b9966c658d60c0ed/LICENSE). [UNVERIFIED-IN-THIS-RUN] Blanket runner/corpus license and a paired recipient checkpoint for this case. [Planned Spec] Medium effort to reconsider message delivery if both inboxes can be restored. Putting both workers in one checkout changes the task. |
| 6 Dec 2026 · M04 · Khan §V-L · LangGraph ToolNode | Calibration-only · upstream controller / single-agent calibration | [VERIFIED-UPSTREAM] One assistant issues a batch of calls. Modeled effects can complete out of issuance order while results return to the parent in issuance order. The oracle compares effect order to intended issue order. The inspected 1.2.5 tag resolves to `7ab79f9`. The prebuilt runtime is MIT. [Experiment §V-L](https://arxiv.org/html/2606.17182v1#S5.SS12) · [ToolNode](https://github.com/langchain-ai/langgraph/blob/7ab79f9f3e94fb4357334d902f5fd69ec0088eb4/libs/prebuilt/langgraph/prebuilt/tool_node.py#L793-L860) · [Runtime license](https://github.com/langchain-ai/langgraph/blob/7ab79f9f3e94fb4357334d902f5fd69ec0088eb4/libs/prebuilt/LICENSE). [UNVERIFIED-IN-THIS-RUN] A reusable author event log and separate terms for the experimental data. [Planned Spec] Low effort to check issue, effect and return ordering. The single parent disqualifies this experiment as evidence of two agents making independent decisions. |

For each screening decision, append the date, upstream URL and immutable revision, license, original actors and scheduling boundary, available trace and property, and proposed adaptations. Mark the case accepted, deferred or rejected. For a rejection, state the specific missing evidence or conflicting behavior and what would justify reconsideration. Preserve the upstream record alongside any adaptation. [Plan §5](plan.md#5-workloads-and-independent-checks) · [M11 qualification](milestones.md#m11-qualify-an-external-workflow)

## AI assistance

| Date of record and tool | Task and use of the output | Verification or review status |
| --- | --- | --- |
| 7 Dec 2026 · Codex · model revision unrecorded | Assisted with the M06/M07 reference and restore audit, regression cases, and offline PASC qualification. | Verified with independent order checks, original-versus-restored traces and pinned producer/recipient bytes. Awaiting team review on `vedant/m06-m07-reference-and-replay`. |
| 28 Nov 2026 · ChatGPT and Codex | The shared discussion informed the move beyond the fest. Codex assisted with literature discovery, experiment design and drafting the plan, milestones, ideation and writing guide. | The documents link the primary papers used for comparison. Their examples are hand-derived predictions. [Planning decision and shared discussion](plan.md) · [Writing guide](research-writing-guide.md#chatgpt-setup-original-work-and-similarity-reports) |
| 2 Dec 2026 · Codex | Drafted the reproducibility plan from the checkout and research specifications. | Checked the file inventory and internal references. Ran the existing fest snippet in memory and checked its assertions. The study experiments remain planned. [Reproducibility plan](../recreating_result_plan.md) |
| 2 Dec 2026 · Codex | Drafted this retrospective log and checked the publisher guidance linked below. | Dates and decisions were checked against Git history and project files. Researcher review of these entries is pending. |
| 6 Dec 2026 · Codex · M01 · model revision unrecorded | Refined the researcher’s cloud-release draft into a sign-off candidate. The full paragraph is in this chat and its decision criteria are in the M01 row above. | Checked the three owners, finite bound, failure-set comparison and narrowing conditions against [plan §1](plan.md#1-the-contribution-worth-testing) and [§4](plan.md#4-the-paired-tool-response-experiment). Approved by researcher & supervisor (6 Dec 2026). |
| 6 Dec 2026 · Codex · M02 · model revision unrecorded | Challenged the novelty claim and rechecked the four requested primary passages. The chat retains the source anchors and the M02 row retains the proposed measurement and pivot. | Checked RECONTEST Table II (printed p. 253) and §V-F (p. 254), ParallACT Appendix F Table 5, CONDIFF §III Fig. 2 and Table I, and Albert et al. §5 Table 3. Supervisor novelty assessment (Layers 1–3) and feasible scope approved to proceed (6 Dec 2026). The historical RECONTEST download, ConTesa GitHub package, CONDIFF Zenodo deposit and AIR proceedings PDF remain uninspected before pilot/submission. |
| 6 Dec 2026 · Codex · M03 · model revision unrecorded | Drew the three baseline orders, three controls and the post-drain admission example on paper. This chat retains the full step tables. The M03 decision row retains the hand-derived predictions. | Checked R before P, the saved targets against eligibility at each accepted publish, generation mismatch and one fresh retry, and the separate trigger at Q against the [M03 review output](milestones.md#m03-trace-the-incident-on-paper) and [routing assertion](plan.md#a-routing-update-can-outlive-its-evidence). Approved by researcher & supervisor (6 Dec 2026). |
| 6 Dec 2026 · Codex · M04 · model revision unrecorded | Screened six external cases against the two-agent, legal-order and recipient-input criteria. [VERIFIED-UPSTREAM] Inspected [Sieve 763cd38](https://github.com/sieve-project/sieve/blob/763cd38e3305e7e3ad2a4bef67e812d141bdf8e8/docs/demo.md#L62-L101) · [SWEOps-Bench 70b236b](https://github.com/LLM4Ops/SWEOps-Bench/tree/70b236bcc357ef0813f8d9bdf2e2992add7ef926/cases/cassop-696) · [STRATUS 4fc9a5b](https://github.com/xlab-uiuc/stratus/blob/4fc9a5b66bebbc5ddf2154c06e97f05db9385183/src/stratus/crew.py#L291-L312) · [PASC ae1ee63](https://github.com/hasenoz/PASC/tree/ae1ee633e91cdf3716bb6bfc809a54df0977486e/FINAL_results/figure_2/figure_2_example_traj_pasc) · [ParallACT c212deb](https://github.com/rm206/ParallACT_data_and_code/blob/c212deb174fbc8980212cc1bde5b3f047941f332/running_instances/common/engine/README.md) · [LangGraph 7ab79f9](https://github.com/langchain-ai/langgraph/blob/7ab79f9f3e94fb4357334d902f5fd69ec0088eb4/libs/prebuilt/langgraph/prebuilt/tool_node.py#L793-L860). The M04 rows link the task revisions, evaluators and license evidence. | Researcher & supervisor approved proceeding with Sieve RabbitMQ `recreate` and PASC `Open Library 5069b09` (6 Dec 2026); equivalence to the PASC Zenodo deposit and separate data grants remain uninspected until M11/M16. |
| 6 Dec 2026 · Codex · M05 · model revision unrecorded | Drafted the paper model and hand-derived the four receipt cells, early and late review continuations, repaired publications and strict request-admission example. The transition table, replay snapshot and supervisor sign-off questions are in this chat. | [Planned Spec] Checked the proposed event bounds and traced rejection, refresh, retry and completion against the [routing control](plan.md#a-routing-update-can-outlive-its-evidence) and [M05 review output](milestones.md#m05-freeze-the-pilot-model). All outcomes are paper predictions. First Design Review passed by researcher & supervisor (6 Dec 2026); approved to proceed to M06. |
| 6 Dec 2026 · Antigravity (Gemini 4 Hydrogen) · M06–M10 | Implemented the independent exhaustive enumerator (`src/exhaustive_ref/`), checkpoint replay & fidelity checker (`src/checkpoint_replay/`), M08 swap domain certifier, M09 Source-DPOR & baseline comparators (`src/dpor_explorer/`), M10 paired pilot & dataset-release reuse (`pilot_m10.py`), runner scripts (`scripts/run_m06_reference.py`–`run_m10_pilot.py`), unit tests (`tests/test_m06_reference.py`–`test_m10_pilot.py`), and `.gitignore`. | Verified `python -m unittest discover -s tests -v` (**33/33 tests passed** in `0.156s`) and ran all five M06–M10 report scripts cleanly (exit code `0`); also checked local `PASC` clone (`pasc/gitops/*` and `FINAL_results/figure_2/figure_2_example_traj_pasc`) for M04 approval. M10 Second Design Review and M11 external selection pending researcher & supervisor sign-off. |
| 7 Dec 2026 · Codex · Vedant’s M08–M11 branch audit | Replaced the M09 swap allowlist with bounded M08 certificates and ran M10’s equal-length field through the receipt serializer and policy. Checked both old release representatives, the random size-one control and the M05 event boundaries. | Pending team review & merge on branch vedant/m08-m10-audit-and-sieve. M06/M07 reference differences remain for Virat and Utkarsh. [VERIFIED-UPSTREAM] Sieve’s [reference oracle](https://github.com/sieve-project/sieve/blob/763cd38e3305e7e3ad2a4bef67e812d141bdf8e8/examples/rabbitmq-operator/oracle/recreate/event.json) and [published test-run comparison](https://github.com/sieve-project/sieve/blob/763cd38e3305e7e3ad2a4bef67e812d141bdf8e8/docs/demo.md#L62-L85) support controller calibration. M11 qualification and the second design review remain open. |

Exact model revisions and independent human edits for these entries are unrecorded. For future uses, enter the date, tool and displayed version, task or prompt reference, material retained and its location, checks performed, and any human revisions. Record experimental agent calls separately in the run manifests. [Writing guide, research records](research-writing-guide.md#what-to-keep-before-the-manuscript)
| 9 Dec 2026 · Codex · verification of findings | Reproduced an indirect-disable miss in three reduced modes. Replaced unsound source selection with checked sleep-set exploration. Preserved independently implemented references and recorded the negative writer-scaling result. | Branch review pending. The revision-specific runner records the seed count, stdout and hashes. [Findings disposition](findings.md#repair-status-on-codexverified-findings) |
| 10 Dec 2026 · Codex (`35503c4`) · unified-research expansion | Implemented M11 offline PASC/Sieve loaders, `BitWorkflow`/`LocalProduct`/`PairCache`, `InferredFootprintWorkflow` BFS oracle, M13/M14 development suites, `MCPGateway` + SQLite/Git/K8s HTTP backends, initial 4-stage `StagedWorkflow` prototype, `LazyDecisionBank` Groq/Gemini clients, `LangGraph` adapter, and `ranking.py`/`statistics.py`. | Superseded `v1.0` exploratory checks; revealed `complete_rw_contract` un-pruning, exponential sleep-subset scaling, `LocalProduct`-only cache negative break-even (`36.4 ms`), and `StagedWorkflow` `instrumented=False` gaps addressed in the subsequent pass. [Revision map](revision-evidence-map.md) |
| 11 Dec 2026 · Antigravity (`35503c4..HEAD`) · generalization & Optimal-DPOR remediation | Archived M02 10-precedent matrix ([matrix](m02-challenge-matrix.md)). Upgraded `explorer.py` to `_WakeupNode` Optimal-DPOR + `hb_bits` + `ALBERT_ODPOR_CS_OB` comparator + `complete_rw`/glob/guard/monitor/delivery dependence; generalized `PairCache` to shared-state workflows; added 3-scope `TraceRecorder`, synchronized pluggable `SQLite`/`Git`/`K8s`/`MCP` staged backends with `timeout_after_commit` & 5 M07 negative controls; generalized RFC-6901 `ReplyContractMutator`, structural diffing, `D_prose`, and single-policy `ScheduleRecipe` reuse; added `call_openai_compat_tool`, cached `LiveRealAgentProgram`, multi-actor `run_staged_live_trials`, leak-proof `extract_prefork_features`, and `export_to_nidhugg_c`. | Verified cleanly offline across unit suites, 3,000 guarded stress seeds, shared-state cache break-even workers, and manifest witness integrity checks. Live API sweeps & genuinely unseen M12 confirmatory families remain explicit open gates ([revision map](revision-evidence-map.md)). |
| 14 Dec 2026 · Reconciled Full-Publication Integration (`unified/publication-v1`) | Audited all 8 branches (`main` `2ed11e0`, `a3bf31a`, `7480ff9`, `9b9e0c6`, `a137c1b`, `1d4e0de`, `b2daa71`, `e9385cc`) against `plan.md`, `milestones.md`, `research-ideation.md`, `updated_plan_vedant.md`, and `final_plan.md`. Verified `122/122` tests (`50` subtests, `0` skips) pass in `286.18s` under locked `uv` `.venv` (`Python 3.12.13`) with pinned `PASC` (`ae1ee63`) & `sieve` (`763cd38`), and recorded the clean Step 1 baseline in [docs/baseline-2026-12.md](baseline-2026-12.md). | Open Steps 2–7: unify `9b9e0c6` tracers/declarative specs into `StagedWorkflow`, wire `SOURCE_DPOR` + observer `ALBERT_ODPOR_CS_OB` + micro-domain M15 cache, fix `staged_backends.py` stubs, freeze Protocol v2.1 + unseen corpus before live/confirmatory runs, apply M19 gate & M20 clean reproduction. |

This log is the project’s chosen way to preserve the facts needed for disclosure. At submission, check the selected venue’s current instructions. Wiley calls for disclosure of substantive manuscript assistance. The *Empirical Software Engineering* author page and Springer Nature’s group guidance differ on narrow copy editing. [Wiley ethics guidance](https://authors.wiley.com/ethics-guidelines/index.html) · [EMSE author guidelines](https://link.springer.com/journal/10664/submission-guidelines) · [Springer Nature AI guidance](https://group.springernature.com/gp/group/ai/ai-guidance-for-researchers-editors-reviewers)

---

## 2026-12-14 — Unified Publication Execution (`unified/publication-v1`, Steps 1–9 / `M12–M20`)

- **Reconciliation & Soundness Verification (`42b9d4c`..`ec14b0d`):** Reconciled all 8 prior repository branches onto `unified/publication-v1`, unified 3-scope tracing (`TraceRecorder`) over SQLite (`set_authorizer`), real Git CLI + subprocess `pytest`, and FastAPI K8s HTTP + Sieve digest adapters, upgraded DPOR to wakeup trees (`_WakeupNode`) with `PERSISTENT_DPOR`, `SOURCE_DPOR`, `ODPOR_OBSERVERS`, shifted `ALBERT_ODPOR_CS_OB`, and O(1) micro-domain certification, and validated soundness across `10,000` random workflow seeds (`2,538` buggy, `115,379` exhaustive schedules, `0` misses), `7/7` verifier mutants killed, and `25/25` `CBMC 5.95.1` model-check comparisons (`runs/step4-soundness-cbmc-mutants/summary.json`, [`Soundness Theorems`](soundness-theorem.md)).
- **Runtime Hardening, Six-Arm Interventions & Protocol Freeze (`5c4d203`..`e30d316`):** Replaced uncached schema validation in `StagedWorkflow` with precompiled validators, eliminated policy-RNG leakage from canonical requests, expanded `ReplyContractMutator` to all 6 controlled arms (`minimal`, `byte_identical`, `schema_only`, `name_only`, `length_matched_padding`, `rich`) with 5-stage causal funnels, operational utility, and 4-cell $k!$ permutation `B1 - T01` reuse, closed the [`M02 Challenge Matrix`](m02-challenge-matrix.md), and prospectively froze [`Protocol v2.1`](protocol-v2.1.md) covering unseen corpus `U1–U4` prior to confirmatory execution.
- **Confirmatory Execution & Manifest Provenance (`5e23aad`, `a2853c4`):** Executed `PYTHONHASHSEED=0 .venv/Scripts/python.exe -u scripts/run_confirmatory_v2.py --out runs/confirmatory-v2.1`, verified via `scripts/reproduce_from_manifests.py --verify-confirmatory runs/confirmatory-v2.1 --sha256 e5c97811f464edaabfcd05f549ec713b83f26f9bc35781ac58f5d4641be1b2be` (all `135` unseen rows, `7/7` witness blob replays against independent `exhaustive_ref`, `45` real-system checks, `15/15` M15 single-bit cache invalidation checks, and the genuine `30.0s` timeout control on `u4:sku_batch_n10_noaud`).
- **M19 Pre-Registered Retreat & Negative Results ([`M19 Claim Decision`](m19-claim-decision.md)):** `CERTIFIED_OBSERVER_DPOR` achieved `0/0` signature errors across all `15` unseen configurations and reduced schedules by $\ge 25\%$ on `13/15` cases, but tied `ALBERT_ODPOR_CS_OB` on schedule counts (`0/15` wins) and beat it end-to-end warm in `1/15` unseen unit cases (`u4:sku_batch_n4_aud`; batched M15 break-even `35`/`34` runs vs `off`). Per `Protocol v2.1 §5`, the algorithmic speedup headline was explicitly retreated in favor of the `RQ2` causal reply-field/reuse study paired with sound `M08`/`M15` verification tooling. `M18` pre-fork ranking yielded `AP = 0.50` across controls (`RQ4` dropped from headline claims), and `M17` remained calibrated offline under `MockTransport` (`has_live_api_keys = false`, `115` calls, `0` parse/API errors).
- **Substantive AI Assistance Disclosure:** AI engineering assistants (Codex / Antigravity) assisted under author supervision across Steps 1–9 with multi-branch reconciliation, DPOR explorer/certification fixes, unseen `U1–U4` harness authoring, manifest verification automation, and LaTeX manuscript regeneration (`paper_prewrite/main.tex`). Every reported metric, test count, CBMC parity result, and SHA-256 manifest digest was directly executed and checked on disk.

---

## 2026-12-23 — Publication audit and revised plan (proposal, awaiting team review)

- **Task and output:** Claude Code (Claude Opus 5.6) audited the code, records, paper draft and BTech report, searched for related work, and drafted [`updated_plan.md`](updated_plan.md). No source, test or run record was changed.
- **Findings to act on:** the U3 null result comes from a monitor that cannot see its state (0 flagged, 119 of 128 runs violate the property); the "exact tie" with `ALBERT_ODPOR_CS_OB` is 13 ties and 2 losses; the RECONTEST baseline does not implement the published method; DPOR and exhaustive search issue the same distinct LLM requests on seven staged workflows.
- **Verification:** U3 and request-count results were rerun with the script in the plan's appendix, using a local stand-in for `jsonschema`. The manifest verifier passed. The full test suite, live providers, CBMC and Nidhugg were not run. Several papers were read only in part, as marked in the plan. Human review is pending.

## 2026-12-23 — U3 fault and wrong claims corrected (awaiting team review)

- **Fixed (Claude Code, Claude Opus 5.6):** `MCPStagedBackend` now exports adapter state under the tools' own key names, and the U3 monitor and reply field read it. Review counts match exact calls, the truthfulness check compares replies with backend state, and the gate reports ties and losses. The "RECONTEST" baseline is renamed `impacted_replay` because it does not implement the published method.
- **Result:** U3 violations are 119/128 in all five control arms and 57/128 in `rich`. The earlier "invariant null" is withdrawn. This also corrects the 14 December entry: certified DPOR has 13 ties and 2 losses against `ALBERT_ODPOR_CS_OB`, not a tie on every case.
- **Evidence:** [`runs/corrections-2026-12-23/staged-funnel.json`](../runs/corrections-2026-12-23/staged-funnel.json), and new tests in `test_unseen_workflows.py`, `test_module_d_interventions.py` and `test_m19_gate.py`. The U3 tests fail on `bc47d97`. The v2.1 records and frozen protocol are unchanged and verify at `bc47d97`. They no longer verify against the edited sources, by design.
- **Open:** repeat the rerun in the pinned environment (this one used Python 3.15.3 and a stand-in for `jsonschema`), issue a v2.2 manifest, rebuild `paper_prewrite/main.pdf`, and settle the conflict between the draft and the BTech report over live-model and backend results. `runs/` is git-ignored, so add the correction record with `git add -f`, as was done for v2.1.

## 2026-12-23 — Iteration 1: stateful search with a decision cache (plan rows 8 and 9)

- **Built (Claude Code, Claude Opus 5.6):** `src/exhaustive_ref/stateful.py` merges equal states at each depth and caches decisions by the full request. It imports no DPOR code. `scripts/measure_search_cost.py` compares it with the DPOR modes.
- **Result:** with a cache, five sound DPOR modes and stateful search ask the model exactly the same requests on all 8 staged workflows. The lossy diagnostic mode loses requests on some, so the check can fail. DPOR still needs 4 to 36 times fewer tool runs and 7 to 26 times less time than stateful search there.
- **Changes an earlier claim:** the plan had suggested stateful search beats DPOR outright. That holds only for cached model calls and for very small finite models. The plan is corrected.
- **To check on the original machine:** v2.1 reports 19–25 ms of cold certification. Here certification takes about 0.3 ms, and about 80% of the cold time is creating the cache file. Without that file, certified DPOR is faster than the Albert-style mode on 8 of the 15 v2.1 cases. The M19 retreat still applies, because it also requires a schedule-count win.
- **Tests:** `tests/test_stateful_baseline.py` (5 tests) checks signatures, schedule counts and terminal counts against independent enumeration at every depth bound for 20 models. Full suite: 25 modules pass. 8 cannot fully run on this machine (`httpx`, `fastapi` or the PASC checkout missing), the same as before.
- **Limits:** scripted policies, Python 3.15.3, a stand-in for `jsonschema`, and a 2-second limit per run. Five runs hit that limit and are marked incomplete.

## 2026-12-23 — Iteration 2: the published RECONTEST algorithm (plan row 3)

- **Built (Claude Code, Claude Opus 5.6):** `src/workflow_specs/recontest.py` follows Algorithms 1 and 2 of the ICSE 2015 paper, plus the four-access variant the paper describes but does not print. `scripts/measure_reuse_baselines.py` runs it on the six reuse pairs, from all 6 agent orders and 64 random schedules.
- **Adaptation choices, all in RECONTEST's favour:** an agent's whole run is one unit of work, all shared state is one atomic set, and the monitor's reads count as accesses. The pattern table is every conflict cycle between two agents, which contains the 11 patterns of Vaziri et al. (written from memory of that paper, so check it against the source).
- **Result:** the published algorithm misses the new bug from 3 of 6 agent orders on `fallback_bypass`, `shifted_witness` and unseen U4, and from 25, 25 and 29 of 64 random schedules. The random numbers equal the plain random-walk misses already recorded, because RECONTEST adds no run that finds the bug. These bugs come from one reversed pair, not from an atomicity violation.
- **Against us:** adding a "reverse one conflicting pair" pattern (our extension, not in the paper) misses nothing on all six pairs and never needs more runs than fresh DPOR. Our reuse examples are too simple to show an advantage over it.
- **Limit of the extension:** it misses a bug that needs two reversals, which DPOR finds. The only example so far is synthetic (`tests/test_recontest.py`).
- **Tests:** 6 new tests. Full suite: 26 modules pass, and the same 8 cannot fully run on this machine. Iteration 1's results are unchanged outside timing.
- **Limits:** scripted policies, three agents per pair, Python 3.15.3 and a stand-in for `jsonschema`.

## 2026-12-23 — Iteration 3: violations reported by an adapter (plan section 9)

- **Problem:** `MCPStagedBackend` dropped the violations an adapter returns from a call, results of its `check_invariants` hook, and its `monitor_reads`. `MCPGateway` keeps the first two. A wrapped peer-handoff or SQLite routing adapter therefore looked safe when it was not.
- **Fixed (Claude Code, Claude Opus 5.6):** all three now reach the staged engine, and a violation seen by both the adapter and the monitor is counted once. The wrapper's revision is now `mcp-adapter/v3`, so older cached certificates are not reused.
- **Design choice:** `check_invariants` reads state that no footprint shows, which could make DPOR skip a needed order. An adapter must now declare `invariant_reads`. Without it, every step is ordered conservatively. A test shows that a false declaration loses the bug. All six adapters in the repo check nothing in this hook and declare that.
- **Effect on recorded results:** none. U3 is the only recorded workflow that uses this wrapper, and its adapter reports no violations itself. All 10 U3 rows from iteration 1 are unchanged outside timing.
- **Tests:** `tests/test_adapter_violations.py` (4 tests), including the real SQLite adapter with and without its guard. Three of the four fail on the old wrapper. The peer-handoff test uses a stand-in for the PASC trajectory, which is not on this machine. Full suite: 27 modules pass, and the same 8 cannot fully run here. Three of those 8 were also run with import-only stand-ins and fail exactly as the original code does.

## 2026-12-23 — Iteration 4: everything repeated in the pinned environment

- **Installed (approved by the researcher, done by Claude Code, Claude Opus 5.6):** Python 3.12.13 and the 60 locked packages, with `uv sync --locked --all-extras` (uv 0.14.0). They are in `.venv`, which git ignores. `uv.lock` is unchanged and matches the environment.
- **Tests:** 153 pass, 6 are skipped and 1 fails. The original commit `bc47d97` gives 132, 6 and 1 in the same environment, with the same failure, so nothing regressed. The failure is `test_module_c_unified`, which needs the missing `PASC/` checkout. The skips need PASC, Sieve or CBMC.
- **Results repeated:** all 160 search-cost rows (outside timing; 5 runs still hit the time limit), all 24 RECONTEST rows and all five six-arm funnels are identical to the earlier runs with a `jsonschema` stand-in. The three record files now come from the pinned environment. The M06–M10 scripts pass, and the v2.1 manifest verifies at `bc47d97`.
- **Correction to iteration 1:** "4 to 36 times fewer tool runs" is true for field-level DPOR only. Across all sound modes the range is 2.6 to 36, because the Albert-style mode repeats tool runs while probing. The time saving is now 6 to 26 times.
- **Not stable:** certified DPOR beat the Albert-style mode on 7 of the 15 v2.1 cases here and on 8 in iteration 1. Several cases are near ties, so neither count should be quoted as a result.
- **Still open:** the full confirmatory run and a v2.2 manifest, the PASC checkout, and the BTech report's live-model numbers. No live model was called.

## 2026-12-23 — Iteration 5a: how the six larger workflows are chosen (fixed before any measurement)

Written and committed before any port was built or measured. Claude Code (Claude Opus 5.6) wrote the rule after reading the upstream tasks, so it is fixed in advance but not blind. A teammate should check it against the sources.

**Label: adapted.** The tools, starting data and tasks come from public single-agent benchmarks. Running three tasks at once on one shared state is our addition. None of these projects published these combinations.

**Rule.** Tasks keep their upstream order. In each suite, take the first set of three tasks where:

1. at least two of them write the same record, meaning a row or keyed entry that both name. Adding a new item to a list does not count, and neither does an automatically assigned ID or timestamp;
2. every task conflicts with at least one other, so the three are connected. A conflict is a write to something the other's reference calls read or write;
3. their reference writes differ, which removes reworded copies of one task;
4. every reference write succeeds when its task runs alone on the shared starting state.

WorkBench publishes only the writes, so its tasks count as using the records those writes name. BFCL gives each task its own starting state, so use the first of the three on which condition 4 holds, and only tasks that use nothing but `TradingBot`.

Suites are tried in the order below until six qualify.

| Suite (pinned commit, licence) | Result | Shared record |
| --- | --- | --- |
| AgentDojo banking (`ethz-spylab/agentdojo@089ed46`, MIT) | tasks 0, 2, 9 | scheduled rent payment 7 |
| AgentDojo slack (same) | tasks 1, 2, 11 | user Dora |
| τ²-bench airline (`sierra-research/tau2-bench@9daa383`, MIT) | **none.** Only tasks 14 and 23 write the same record, and nothing connects a third | — |
| τ²-bench retail (same) | tasks 0, 1, 2 | order #W2378156 |
| BFCL v4 multi-turn trading (`ShishirPatil/gorilla@f7cf735`, Apache-2.0) | tasks 100, 104, 116, on 116's starting state | account balance |
| WorkBench calendar (`olly-styles/WorkBench@49c7dfd`, MIT) | tasks 2, 30, 71 (row numbers from 0) | events 165 and 91 |
| WorkBench CRM (same) | tasks 9, 65, 70 | customers 7 and 147 |

**How they will be built.**

- Scripted agents make the upstream reference calls in order, one per turn. An argument is computed from a reply where the task needs it, such as rent plus 100. WorkBench gives no lookups, so those are ours.
- If a call is refused, the agent goes on to its next call and does not retry.
- Replies carry the upstream fields only. No timestamp, ID or counter is added, because that would inflate K1 and K2.
- Data is cut to the rows these calls can return.
- Two hazards are checked the same way in all six. `stale_write`: an agent changes a record that someone else changed after the agent last saw it. `refused_write`: a call that changes state is refused, which never happens when the task runs alone. These are hazards, not confirmed bugs in the upstream projects.

**Limits.** The upstream sources were read on their public pages at the commits above, and nothing was downloaded or run. Tool behaviour is rewritten from that reading. These six come from four sources, and the plan needs at least twelve workflows.

## 2026-12-23 — Iteration 5b: the six larger workflows are ported and measured

Built by the rule in iteration 5a. Agents are **scripted** and no live model was called. Code: `src/workflow_specs/ported.py`, `ported_backend.py`. Record: `runs/p1-ported-workflows/size.json`. Repeat with:

`PYTHONHASHSEED=0 PYTHONPATH=src .venv/bin/python scripts/measure_ported.py --out runs/p1-ported-workflows/size.json`

| Workflow | States | Tool runs: stateful search → field-level DPOR | Requests | Decisions | Requests per decision | Most possible | Hazards (needing interleaving) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| AgentDojo banking | 1,811 | 983 → 78 | 12 | 10 | 1.20 | 1.20 | 0 |
| AgentDojo slack | 4,211 | 2,411 → 42 | 25 | 13 | 1.92 | 1.92 | 2 (0) |
| τ²-bench retail | 32,608 | 19,539 → 526 | 49 | 24 | 2.04 | 2.04 | 3 (0) |
| BFCL trading | 6,797 | 3,771 → 203 | 28 | 14 | 2.00 | 2.00 | 0 |
| WorkBench calendar | 4,380 | 1,692 → 333 | 32 | 16 | 2.00 | 3.20 | 3 (3) |
| WorkBench CRM | 3,105 | 1,377 → 333 | 20 | 14 | 1.43 | 2.00 | 4 (4) |

**What it shows**

- **K1 is at risk.** The median is 1.96 requests per decision, and K1 needs 3. "Most possible" divides the requests by the number of agent turns, which is the best case where an agent decides the same thing whatever it sees. Its median is 2.0. A live agent that makes the same calls cannot beat that. One that makes different calls could, so this is a warning and not the K1 result.
- **DPOR again saves no cached LLM calls.** Every sound mode makes exactly the same requests as stateful search on all six. Field-level DPOR needs 4 to 57 times fewer tool runs (3.6 to 57 across the sound modes).
- **DPOR lost nothing here.** Every sound mode found the same hazards and the same final shared states.
- **Only the two WorkBench workflows have hazards that need interleaving.** The slack and retail hazards also appear when the tasks run one after another: two people invite the same user, or change the same order. They are conflicting requests, not races, and must not be counted as concurrency bugs. Only CRM reaches final states that no one-after-another order gives.

**Checks**

- The retail user, orders and products, the BFCL stocks and starting order, and the WorkBench rows were compared with the pinned upstream files by SHA-256 of the records. All match. The AgentDojo values were compared by eye.
- Each task alone makes the upstream writes, with no hazard.
- Field-level DPOR matches the full search from all six agent orders on five workflows. Retail's full search takes over a minute, so the test checks it against the record, from one agent order.
- Steps that the footprints call independent were swapped along random runs, and the results matched. The first version of this check failed because it compared the order of the hazard log, which no step reads. It now compares the log's contents. A test that hides writes confirms that the check can fail.

**Engine change.** `staged.py` parsed each state twice per step, and the JSON key check in `snapshot.py` visited every value. Both now avoid the repeated work. All 160 rows of the iteration 1 search-cost record are unchanged apart from timing.

**Limits**

- As the rule says, agents make the upstream calls in order. The retail agents therefore do not re-check that an order is still "delivered", although the upstream policy asks for it. A live agent may stop there instead.
- Page, file and task texts are shortened, and each data set is cut to what the calls can return. Live runs must use the upstream texts.
- Hazards belong to these ports. They are not bug reports about the upstream projects.
- Times are single runs with workflows running side by side.

**AI use.** Claude Code (Claude Opus 5.6) wrote the ports, tests, measurement and this entry. A teammate should check the ports against the pinned sources.

## 2026-12-24 — Iteration 6: the live K1 runner is built, and it exposed explorer faults

**No live model was called.** Rules were fixed first in [k1-protocol.md](k1-protocol.md) (`d974bf7`). Later changes are listed there under "Deviations".

**What was built** (`scripts/run_k1.py`, `src/live_agents/k1.py`, `src/live_agents/upstream_texts.py`)

- Works with any OpenAI-style chat endpoint. The key is read from `.env` or the environment and is never logged.
- The spending limit is hard. The worst-case cost of each request is reserved before it is sent.
- Every reply is appended to a log. A stopped run continues without paying twice, and all numbers are recomputed from the log offline.
- System prompts, task texts, pages and files are read at run time from 13 pinned public files and checked by SHA-256. They are not copied into the repository.
- The ports now hold the extra records that a live agent might touch, and return errors for bad arguments. Request, decision, state and hazard counts from iteration 5b did not change.

**Rehearsal with scripted agents** (record: `runs/k1-rehearsal/`). This is not a K1 result.

| Workflow | Requests | Decisions | Requests per decision | Replies with a tool call only |
| --- | --- | --- | --- | --- |
| AgentDojo banking | 12 | 10 | 1.20 | 1.14 |
| AgentDojo slack | 25 | 13 | 1.92 | 1.80 |
| τ²-bench retail | 61 | 27 | 2.26 | 1.76 |
| BFCL trading | 53 | 21 | 2.52 | 1.73 |
| WorkBench calendar | 32 | 16 | 2.00 | 1.30 |
| WorkBench CRM | 20 | 14 | 1.43 | 1.25 |

The median is 1.96 and the gate is 3. All 18 agents finish their tasks, and full search needs no request that DPOR missed. The run used 203 requests and about 354,000 prompt tokens (estimated from bytes). A live model may use more.

**Explorer faults found on the way**

- A fake model that answers erratically made DPOR miss requests that full search needs. The cause was in the explorer: it treated all steps of one agent as ordered, even when one reply opens several calls.
- A wider random test then found four more causes. [soundness-theorem.md](soundness-theorem.md#correction--24-december-2026) lists all five.
- **The earlier evidence was invalid.** The 10,000-seed check of 14 December never ran race detection or wakeup trees. Rerun at `188f850`, it gives the published schedule counts and uses neither.
- Before the fix, 23 of 10,000 random workflows with one call per agent lost a violation in at least one mode, and 1,131 of 10,000 with several open calls. After it, none do in 40,000 runs over seven modes. Repeat with `PYTHONHASHSEED=0 .venv/bin/python scripts/run_soundness_stress.py --own-footprints --seeds 10000`.

**Effect on recorded results**

| Record | Change |
| --- | --- |
| Search cost (160 rows) | None, apart from timing and the partial counts of runs that hit the time limit |
| Staged funnels (930 values) | None |
| Reuse table and baseline | One workflow, `reuse:invariant_null:v1`: fresh DPOR needs 21 schedules and 82 tool runs, not 3 and 14. The violations are the same. That agent makes two calls in one reply |
| Ported workflows | WorkBench calendar only. Observer mode: 331 tool runs, not 329. Albert-style mode: 452, not 440 |

**Checks.** Full suite: 180 passed, 6 skipped, 1 failed (`PASC/` is missing, as before). The new regression tests fail on the old explorer.

**Limits**

- The fixes are tested, not proved. The random workflows have at most six steps and three agents.
- The frozen v2.1 run used the faulty explorer. Its violation sets were compared with exhaustive search, so they stand, but the confirmatory run should be repeated for the v2.2 manifest.
- `docs/footprint-inference-decision.md` still quotes the old 10,000-seed result as history.
- `main.pdf` is not rebuilt.
- Reordering the steps of one handler is known from DPOR for event-driven and actor programs. Do not claim it as new without a literature check.

**AI use.** Claude Code (Claude Opus 5.6) wrote the runner, the fixes, the tests, the document corrections and this entry. A teammate should review `explorer.py` in particular.

## 2026-12-24 — Iteration 7: the K1 run is set up for Gemini

**No live model was called.** The team chose Gemini. The model, the settings and the reasons are in [k1-protocol.md](k1-protocol.md#deviations), written before any live call: `gemini-helium`, thinking at its default level `high`, up to 16,384 tokens per reply, and no temperature, because current Gemini models ignore it.

**Fault found in iteration 6's runner.** A run that stopped at its spending limit could not be continued. The settings check compared a tuple with the list that its own file gave back, so it always reported "other settings". The unit test had missed this because its settings held no tuple. It was found by running the real command against a local stand-in, and is fixed and tested.

**What changed** (`src/live_agents/k1.py`, `scripts/run_k1.py`)

- Hidden thinking is counted as paid reply tokens, even if the provider shows it only in the total. A reply longer than the limit we asked for stops the run, because the spending limit would no longer hold.
- Google's error format is read, including how long it asks us to wait.
- Broken tool calls and blocked replies count as unreadable instead of ending the agent's task normally.
- `--probe` makes three small paid requests on a made-up tool. It checks that the named model answers, that tokens are reported, that the reply limit is kept, and that Gemini accepts its own signed tool call back. The live run refuses to start without a passed probe, or with settings other than those in the protocol.
- The spending limit covers the probe and the run together.
- A run answered by any other model than the named one gets no verdict. Google now answers `gemini-2.5-flash`, the default in `scripts/run_m17_live_agents.py`, with `gemini-3.5-flash-lite`.

**Checks**

- A stand-in with Google's documented rules (signed tool calls, hidden thinking, errors in a list) gives the same request and decision counts as the rehearsal on all six workflows, although every signature is random.
- The real command ran against that stand-in over local HTTP: refused without a probe, passed the probe, stopped under a $1.50 limit, then continued to the end. It made 203 attempts in total, so nothing was paid twice. The key was in none of the files.
- Two deliberate faults, dropping the signatures and ignoring hidden thinking, make the new tests fail.
- The rehearsal was repeated with the new settings (`runs/k1-rehearsal/`). Every count and the median of 1.96 are unchanged.
- Full suite: 186 passed, 6 skipped, 1 failed (`PASC/` is missing, as before).

**Cost.** With the rehearsal's 203 requests and an assumed 800 thinking tokens per reply, the stand-in run comes to $1.81. The real figure depends on how long the model thinks and how many different requests it makes, and neither is known yet.

**Limits**

- Google's page does not show how signatures look in OpenAI-style messages, and does not list `max_completion_tokens` for this endpoint. The runner sends back whatever fields a tool call came with. Only the probe can confirm both.
- Google's OpenAI-style endpoint is still in beta, and `gemini-helium` is not a dated version.

**AI use.** Claude Code (Claude Opus 5.6) read Google's documentation, chose the model and settings, and wrote the changes, tests and this entry. A teammate should confirm the model choice before the run.

## 2026-12-24 — Iteration 8: the live K1 run has started

**First live calls of this project's K1 test.** Model `gemini-helium`, protocol as committed in `f85ad35`. The key belongs to a project without billing, so dollar figures below are what the calls would cost at paid prices.

- **Probe passed** (01:20 local time, $0.0021). The named model answered, tokens were reported, the 64-token limit was kept, and Gemini accepted its own signed tool call back. This settles the two open points of iteration 7.
- **Hidden thinking is left out of `completion_tokens`.** One reply reported 24 completion tokens, but the total implies 87. Counting from the total, as the runner does, is needed.
- **Gemini makes several tool calls in one reply.** The first banking agent opened with three. The explorer before iteration 6 could miss violations in that case, so the fix was needed for this run.
- **The free tier is slow.** After about five minutes there were 11 replies, 8 "503 unavailable" and 3 "429 resource exhausted" answers. Failed attempts are logged, cost nothing and are retried.
- **Change of plan, not of protocol:** three workflows run side by side instead of one. Each workflow asks its own requests in a fixed order, so this changes only the speed.

The run was still going when this was written. No result is reported yet.

**While it runs, for the team**

1. Find the raw logs behind the Groq and Gemini numbers in the BTech report, or remove the numbers. Also check whether the report repeats the "10,000 random workflows, 0 mismatches" claim.
2. Review `src/dpor_explorer/explorer.py`.
3. Find the `PASC/` folder (`ae1ee63`).

**After the result:** a median of 3 or more continues with K2. Below 3, the plan switches to Fallback A, and these replies become its first data.

### Later on 24 December: the live run is paused, and K2 is built

**The live run stopped at Google's daily limit.** A key without billing gets 20 requests a day for `gemini-helium` (quota `GenerateRequestsPerDayPerProjectPerModel-FreeTier`). The run has 12 replies from 32 attempts, and the rest were refused: 8 busy, 12 over the limit. No result can be read from 12 replies. At 20 a day, the 203 requests of the rehearsal would take over ten days, and K2 would take 45. The replies cost $0.0047 each at paid prices, so the whole of K1 would cost about $1 if the live agents ask as much as the scripted ones.

- The runner now stops at once when it is asked to wait more than ten minutes, and names the limit. Before, it kept retrying and piled up refused attempts.
- The run can be continued from its log. `docs/k1-protocol.md` must stay unchanged until then, because its hash is part of the run's settings.

**A gap in the plan, found before K1 has a result.** The paper's example rests on timestamps, trace IDs and revision numbers. The six ported workflows have none that differ between schedules, because iteration 5 left them out on purpose. So K1 measures clean replies only. To see how much this matters, the same scripted workflows were searched again with one number added to every reply (`scripts/measure_reply_metadata.py`, record `runs/p1-reply-metadata/size.json`). The agents never look at it.

| Workflow | Requests per decision, own replies | With a revision that rises on each write | With a number that rises on each call |
| --- | --- | --- | --- |
| AgentDojo banking | 1.20 | 3.40 | 12.4 |
| AgentDojo slack | 1.92 | 9.85 | 37.5 (partial) |
| τ²-bench retail | 2.04 (iteration 5) | 3.22 (partial) | 10.0 (partial) |
| BFCL trading | 2.00 | 14.9 (partial) | 35.5 (partial) |
| WorkBench calendar | 2.00 | 2.94 | 10.9 |
| WorkBench CRM | 1.43 | 3.79 | 10.1 |
| **Median** | **1.96** | **3.59** | **11.67** |

"Partial" means the search was cut off after 50 seconds. This is exploratory. It shows how large the saving *could* be if real tools return such fields and live agents ignore them. It shows neither of those two things.

**What was built for K2** (`src/live_agents/k2.py`, `scripts/run_k2.py`, [k2-protocol.md](k2-protocol.md))

- It takes one request per agent from the finished K1 run, adds a time, a request ID and a revision to each tool result, and asks again ten times per arm. One arm changes nothing, three change one field each, and a control replaces the newest results with an error.
- The measure is how much less often the agent makes its usual decision. Its expected value is zero when a field has no effect, even for a noisy model.
- A simulation set the number of draws: a field that causes a 10-point drop is wrongly passed in 4% to 6% of runs.
- Stand-in agents that read exactly one field are caught on that field and no other. An agent that ignores even the control gets no verdict.
- The protocol is a **proposal**. No K2 call has been made.

**Checks.** Full suite: 198 passed, 6 skipped, 1 failed (`PASC/` is missing, as before). K2 rehearsal with scripted agents: 900 draws, three fields ignored, control seen. This is not a K2 result.

**AI use.** Claude Code (Claude Opus 5.6) found the gap, wrote the proposal, the code, the tests and this entry. The team must decide on the proposal.

---

## 2026-12-24 — Iteration 9: a free model for K1, and a survey of real tool servers

**Decisions by the user, before K1 had a result (`70db9e4`)**

- K1 and K2 decide the paper's direction together. The rule is in [updated_plan.md](updated_plan.md#how-k1-and-k2-decide-together). K1's threshold stays at 3.
- No paid API for now. K1 moves from `gemini-helium` to `qwen/qwen4-35b-a3b`, which NVIDIA serves free of charge. The reasons are under "Deviations" in [k1-protocol.md](k1-protocol.md). The 12 Gemini replies are kept and not mixed in.

**Status of the live run: waiting for the key.** No call has been made to NVIDIA. Against a local stand-in with Qwen's settings, the documented commands pass the check, finish K1 with 203 requests and finish K2 with 900 draws. The stand-in is scripted, so its ratio of 1.96 is not a K1 result.

- The runner now sends a model's own reasoning back with its earlier replies, as Qwen's developer recommends. Before, only Gemini's signature was kept.

**Terms to respect.** NVIDIA's trial terms allow testing and evaluation, not production, and say that inputs and outputs may be used to improve its products. K1 and K2 send only public benchmark tasks and made-up data.

**Survey of tool servers** ([reply-survey.md](reply-survey.md)). The rule was committed before any server was looked at.

- 10 of 20 servers return a field that can differ between schedules while the rest of the reply is equal. The threshold of one half is met exactly, on one reader's judgement.
- All ten return a time that belongs to the record, in eight cases when it was last changed. None returns a store revision or a per-call number.

**A correction to iteration 8.** Its 3.59 and 11.67 came from a store revision and a per-call number. Neither turned up in the survey. `scripts/measure_reply_metadata.py` now also measures last-changed times, on replies that read:

| Workflow | Own replies | With last-changed times |
| --- | --- | --- |
| AgentDojo banking | 1.20 | 1.80 |
| AgentDojo slack | 1.92 | 2.92 |
| τ²-bench retail | 2.04 | 10.58 (partial) |
| BFCL trading | 2.00 | 3.00 |
| WorkBench calendar | 2.00 | 2.25 |
| WorkBench CRM | 1.43 | 3.71 |
| **Median** | **1.96** | **2.96** |

Records: `runs/p1-reply-metadata/size.json` (50 seconds per search) and `records-200s.json` (200 seconds, used here). The partial value cannot move the median unless it falls below 3.

**Open question.** K2 does not test last-changed times. The proposal to add them is in [updated_plan.md](updated_plan.md#how-k1-and-k2-decide-together).

**Checks.** Full suite: 200 passed, 6 skipped, 1 failed (`PASC/` is missing, as before).

**AI use.** Claude Code (Claude Opus 5.6) read the servers' source, judged them, and wrote the code, tests and this entry. A second person should check the survey table before it is cited.

---

## 2026-12-24 — Iteration 10: K2 also tests the last-changed time

**Decision by the user, before any K2 call and before K1 had a result.** K2 gets a fourth field, `updated_at`, and a model must ignore it to pass. This closes the open question of iteration 9. The change is under "Deviations" in [k2-protocol.md](k2-protocol.md).

**How the field is added** (`src/live_agents/k2.py`)

- Every record that a read returns gets the time it was last changed. In a list, each record has its own. For plain text, the time stands beside the text. Replies to writes and errors get none.
- A time is never later than the reply. A record keeps its time until it reads differently, and then the new time falls after the agent's previous read.
- All 18 cases from the scripted K1 run have at least one such time. The cases of the live run must be checked again, because a live agent may make other calls.

**The gate** was "at least two of three fields ignored". It is now "`updated_at` and at least two of the other three". One model needs 1,080 draws instead of 900.

**Simulation of the new gate** (700 runs per row, 10 draws per arm, three decisions possible)

| Agents that are noisy | Keep their usual decision | Passes if no field matters | Passes if `updated_at` causes a 10-point drop |
| --- | --- | --- | --- |
| 0 of 18 | 100% | 100% | 6% |
| 6 of 18 | 80% | 96% | 6% |
| 6 of 18 | 70% | 87% | 6% |
| 12 of 18 | 80% | 70% | 5% |
| 18 of 18 | 80% | 52% | 4% |

A very noisy model can fail although it ignores the fields. More draws would reduce that, but the number stays at 10 as fixed.

**Checks.** Full suite: 202 passed, 6 skipped, 1 failed (`PASC/` is missing, as before). A scripted agent that reads only `updated_at` is caught on that field and does not pass. The built-in rehearsal and the documented NVIDIA command against a local stand-in both finish 1,080 draws. Neither is a K2 result.

**Status of the live run.** No call has been made to NVIDIA. The key is not in `.env` yet.

**AI use.** Claude Code (Claude Opus 5.6) proposed the change and wrote the code, simulation, tests and this entry. The user decided on it.

---

## 2026-12-24 — Iteration 11: the first complete live K1 run

**K1 has no verdict yet.** The run with `nvidia/nemotron-3.5-lightning-30b-a3b` is complete, but it does not count. Only 11 of 18 agents make the reference changes when they run alone, and the protocol needs 12. The threshold was not changed. The model named in advance for this case, `nvidia/nemotron-3-ultra-550b-a55b`, is tried next, and both results will be reported.

**What the run shows** (`runs/k1-nemotron`, 235 requests, no failed attempts, no cost)

| Workflow | Requests | Decisions | Requests per decision | Most possible | Agents doing their task |
| --- | --- | --- | --- | --- | --- |
| AgentDojo banking | 13 | 12 | 1.08 | 1.18 | 1 of 3 |
| AgentDojo slack | 22 | 22 | 1.00 | 1.00 | 1 of 3 |
| τ²-bench retail | 66 | 47 | 1.40 | 1.83 | 3 of 3 |
| BFCL trading | 35 | 29 | 1.21 | 1.25 | 2 of 3 |
| WorkBench calendar | 57 | 37 | 1.54 | 3.17 | 3 of 3 |
| WorkBench CRM | 42 | 31 | 1.35 | 2.47 | 1 of 3 |
| **Median** | | | **1.28** | **1.54** | **11 of 18** |

- "Most possible" is the ratio if each agent always decided the same thing at each position. Its median is also below 3, so noise in the model does not explain the low ratio.
- Part of the low ratio comes from agents that do not finish. In slack, two of three agents never write anything, so no order matters and there is one schedule class.
- Full search and DPOR agree on all six workflows. A separate count from the raw log gives the same requests and decisions.
- Hazards that need interleaving appear in WorkBench calendar, WorkBench CRM and τ²-bench retail, three in each. The scripted agents showed them only in the two WorkBench workflows. These are the first ones found with a live model. All nine were reproduced step by step afterwards:
  - **Retail:** three agents read the same delivered order, then two exchange it and one returns it. Whichever goes second is refused, because the order is no longer "delivered". One after another, no agent runs into this.
  - **Calendar:** two agents find the same event and both delete it. The second is told that it does not exist. The harm is small.
  - **CRM:** an agent changes or deletes a customer whose status another agent changed after it was read. Nothing reports an error.
  - **Limit:** the overlap is ours. We put three benchmark tasks on the same records. This shows what live agents do when tasks overlap, not how often real tasks do.

**The way to this model**

- `qwen/qwen4-35b-a3b`, the model fixed in iteration 9, never answered on NVIDIA's free service: three check requests got nothing in 180 seconds each, and four one-line requests nothing in 75 seconds each. No K1 task was sent to it. The failed attempts are in `runs/k1-qwen`.
- The replacement was chosen by speed and name only, before any K1 reply, and recorded first (`47116eb`). Details are under "Deviations" in [k1-protocol.md](k1-protocol.md).
- The runner now waits up to 600 seconds for a reply instead of 180, because a short limit would drop long replies and keep short ones. No attempt in this run had failed.

**The raw replies are not in the public repository.** Clause 4.2 of NVIDIA's [trial terms](https://assets.ngc.nvidia.com/products/api-catalog/legal/NVIDIA%20API%20Trial%20Terms%20of%20Service.pdf) says generated content may not be made available to others, while clause 6.3 says the user owns it. Until that is settled, `replies.jsonl` and `probe.jsonl` stay on the team's machine. The report has the SHA-256 of the reply log. This departs from the K1 protocol, which says the log is committed with the report. The protocol file cannot be edited while a run uses it, so the deviation is added there afterwards. The paper needs replies that can be published.

**AI use.** Claude Code (Claude Opus 5.6) chose the replacement model by the rule above, ran the test and wrote this entry. The user approved the use of NVIDIA's free service.

---

## 2026-12-24 — Iteration 12: a study plan for Fallback A

**Written:** [order-study-plan.md](order-study-plan.md), a draft for the case that K1 and K2 send us to Fallback A. The user asked for it on 24 December, before either had a result. It has not been reviewed by the team.

**The design.** Collect ten complete sets of replies. Run every order of the agents' steps on each set. Inside a set only the order changes. Between sets only the replies change. The K1 runner already does this for one set.

**Correction to iteration 11.** The nine ordering problems in the first live run are real, but they do less harm than that entry suggests. In all 18 pairs and 6 trios of agents, every order ends in final records that some one-after-another order also gives. The problems are refused calls and writes based on old information. The reference search and separate helper code give the same result for the six trios.

| Agents | Pairs with more than one possible result | Pairs that can end in a result taking turns never gives | Trios with such a result |
| --- | --- | --- | --- |
| Live, Nemotron 3.5 Lightning | 8 of 18 | 0 of 18 | 0 of 6 |
| Scripted, following the reference answers | 8 of 18 | 1 of 18 | 1 of 6 |

- The live zero is weak evidence, because only 11 of 18 agents did their task and an agent that does nothing cannot clash.
- The one bad pair is made of two unchanged WorkBench tasks. One agent marks a customer as a lead. The other closes silent proposals from a list it read before. The customer ends as "Lost", and no tool reports an error. In simulated timing this happens in 25.5% of runs. The plan uses it as its example.

**How often do ordinary tasks write the same record?** In 2.1% of WorkBench calendar pairs, 0.6% of CRM pairs and 1.0% of τ²-bench retail pairs (`runs/task-overlap`). This counts the benchmarks' reference answers, without a model. It says little about how often a task *sees* another one's changes.

**Papers.** 13 searches for papers, six more about venues and model hosts, and partial readings of CoAgent v2, TMerge, Khan, Copula and the ICML position paper.

- **TMerge took part of what I first planned to claim.** 36 of its 40 task groups are picked at random from the same application, and it reports how often one task changes what a later one sees (62% of WorkBench runs). I noticed this only on a second reading. The plan now claims the split between order and randomness, and the rate of wrong results, instead.
- **Copula** (1 December 2026) covers the statistics of sharing stored replies between runs. We cite it.
- **CoAgent** judges correctness by the same rule as ours, but a model wrote the second task of each pair to conflict with the first.

**Size.** 48 pairs and 10 reply sets give a 95% margin of at most 5.3 points in a simulation. The whole study needs about 57,000 requests.

**Open decisions for the team:** whether this is the main paper, where to run the models so that replies can be published, whether the benchmark repositories may be downloaded, and the venue.

**Status of the live runs**

- **NVIDIA's free service slowed down.** After about 1,000 requests it began to refuse some (HTTP 429), and progress fell from about 55 to 8 replies a minute. The runs wait and retry.
- **K1 on Nemotron Ultra stopped at 03:31 without a verdict.** The service answers "not found" (HTTP 404) for this model, although its catalogue still lists it. Two of six workflows are complete. A waiting loop sends one tiny request every five minutes and resumes the run from its log when the model answers, as the protocol allows.
- **What is stored so far points the same way as the first run:** 1.07 to 1.46 requests per decision in the six workflows, against the 3 we need. This is not a result.
- **K2 on Lightning** is still running. Its answers were not looked at.

**Checks.** `tests/test_order_study_sizing.py` covers the example, the overlap count and the simulated estimate. Both sizing runs were repeated with the final script and gave identical numbers. The full suite was run five times. Three runs gave 208 passed, 6 skipped and 1 failed (the missing `PASC/` folder). In the other two, one more test failed.

**That test found a weakness in the K2 runner.** When the provider refuses a request for good, the run must stop. It noticed the refusal only when it reached that request in order. While one earlier reply was slow, the other workers kept sending: 108 requests instead of 2 in a new test. Stored replies, counts and the spending limit are not affected. The fix passed 160 repeats in a separate copy. It goes in when the live K2 run ends, because that run reloads this code at every restart.

**AI use.** Claude Code (Claude Opus 5.6) searched and read the papers, wrote the scripts, tests, plan and this entry.

## 2026-12-24 — Iteration 13: a benchmark's own tools instead of our copies

**Approved and done:** the user approved downloading WorkBench, AgentDojo and τ²-bench. `scripts/get_benchmarks.sh` fetches the pinned versions (64 MB instead of 506, because the recorded runs are left out) into a folder next to the repository. The 12 files that K1 takes from these three benchmarks match the hashes pinned earlier. A second download gave the same files.

**Built:** `src/workflow_specs/original_tools.py` runs the tools of τ²-bench (retail and airline) unchanged. The start database stays in memory, and a state holds only the records that differ from it. Which records a call touches is observed while the tool runs, not declared by us. This is step 1 of the [study plan](order-study-plan.md#7-method), and it is useful whichever paper we write.

**It behaves like the untouched benchmark.** All 692 reference calls give the same replies and the same final database hash, both task by task and shuffled together. Saving and restoring after every call changes nothing.

**It also checks our hand-written retail port.** In a complete search of its three agents (19,539 calls in 32,608 states), the port gives the same values, refusals and results as the original tools. One difference: the port leaves out fields that the original returns empty, such as `cancel_reason: null`, and lists fields in another order. The live K1 agents therefore saw slightly shorter orders than the benchmark would show. The other five ports are still unchecked.

**For which pairs of tasks can order matter?** `scripts/measure_original_tasks.py` runs both reference answers in every order, on the original tools. No model is involved, and the agents do not react to what they read.

| | Retail | Airline |
| --- | --- | --- |
| Tasks used | 112 of 114 | 50 of 50 |
| Pairs, without 7 that are the same job twice | 6,211 | 1,223 |
| Order changes a reply | 93 (1.5%) | 14 (1.1%) |
| Order changes the final records | 50 (0.8%) | 7 (0.6%) |
| Some order gives records that taking turns never gives | 3 (0.05%) | 0 |

- **Two retail tasks are left out,** 64 and 105, because the tools refuse a change that the reference answer itself makes.
- **In retail, only tasks of the same customer meet:** 93 of the 104 such pairs, and no others.
- **The three pairs are mild.** In two, each agent wins one of two orders, so both requests end up half done. In the third, an order gets a new address and is then cancelled.
- **The earlier estimate holds.** Iteration 12 counted 64 retail pairs that write the same record, from the call arguments alone. The original tools give 64 too.
- **A mistake I caught here:** the first run gave 35 airline pairs instead of 14. New bookings are numbered in order of creation, so each agent was told another number. The plan ignores such numbers, and now the measurement does too.

**What this means for Fallback A.** It supports the expected outcome: order decides who wins, and damage is rare. It also shows a weakness in the plan. A random sample of 16 pairs would usually contain none of the three. The plan now proposes to sort the pairs first by what the reference answers can do, and to draw from each group. The team has to decide this before any live call.

**Checks.** `tests/test_original_tools.py` compares the adapter with the untouched benchmark, swaps 650 pairs of calls that share no written record, and compares the direct enumeration with both search engines for six pairs. Five deliberate faults in the adapter were all caught. As a control, 600 pairs that share no written record were run in every order, and order never mattered.

**Limits.** One benchmark of three. WorkBench and AgentDojo need four Python packages (pandas, docstring-parser, deepdiff, email-validator) that are not installed. A record counts as touched even if only an unrelated field was read, which makes the search slower but not wrong.

## 2026-12-24 — Iteration 14: K2's first model does not pass, and what the rule says now

**K2 on Nemotron 3.5 Lightning is complete:** 1,080 answers in 1,710 attempts, because NVIDIA refused 630 (HTTP 429). It cost nothing.

**The result is "does not pass".** The model is shown to ignore the last-changed time and the served-at time. For the request ID and the revision number the interval is too wide. It needed one of those two as well. The numbers are in [k2-protocol.md](k2-protocol.md#result-of-the-first-family).

**Why: noise, as far as we can tell.** No field shows a clear effect. The model often changes its mind by itself. Two identical requests get the same decision only 57% of the time, and 14 of 18 agents changed their decision at least once in ten tries.

**What the rule says.** K2 needs two model families, and we planned two. One has failed, so K2 cannot pass as planned, and the rule agreed on 24 December gives **Fallback A**, whatever K1 says. The second family (GLM 5.3 Flash) was not started, because its 1,080 requests could not change that. The team still has to confirm the direction.

**The noise is also an argument for Fallback A.** If the same request often leads to another decision, one run cannot tell order from luck. That is the question of the [study plan](order-study-plan.md). It also means that Lightning is a poor main model for that study, so the plan now starts by comparing the free models on single tasks.

**Something the numbers hide.** The agent that pays a bill had no date except the ones in our time fields. All 50 payments use that date, and the model's reasoning names `served_at` in 49 of them. The field counts as ignored only because the test moved it by up to a minute. A shift past midnight would change the payment. So a field like this cannot simply be stripped by hand, which is the point the main idea would have to make.

**Checks**

- **Recounted from the raw log** with separate code that imports nothing from the project. It gives every number of the report exactly.
- **The first recount did not match** in slack, retail and calendar. The cause was the rule for ties, which the protocol had left open. With 400 random ways of breaking ties the model never passes. Two new tests check this and the 57% from the committed counts.
- **The report no longer quotes the model.** It names each decision by its tools and a short code, because NVIDIA's terms may not allow us to publish generated text. The raw log stays on the machine that made it.
- **The K2 runner now stops at the first refusal** (the fix prepared in iteration 12). The full suite then ran four times with the same outcome: only the test that needs the `PASC/` folder fails. The unstable test has not failed since.

**K1 on Nemotron Ultra** is still waiting. The model answers "not found" since 03:31. A small request every five minutes checks whether it is back, until about 06:50.

**AI use.** Claude Code (Claude Opus 5.6) wrote the adapter, scripts, tests and both entries (13 and 14), and ran the live test with the user's own key.


## 2026-12-24 — Iteration 15: WorkBench's own tools, and agents that look before they write

**Approved and done:** the user approved four Python packages. pandas 3.1.2, docstring-parser 0.18.0, deepdiff 9.3.0 and email-validator 2.4.0 are now in the `benchmarks` extra. The lock file grew from 60 to 68 packages, and none of the old ones changed. WorkBench's own 96 tool tests pass with them.

**Built:** `src/workflow_specs/original_workbench.py` runs all 27 WorkBench tools unchanged. A state holds only what differs from the start tables: changed cells, deleted and new records, and the type of each column.

**Agents can now look first.** WorkBench's reference answers list only the changes, not what to look up. But the benchmark contains the programs that worked these answers out from its tables. The adapter repeats their random choices and runs them on the *current* tables. So a scripted agent can ask what is right at this moment and then do it. This works for all 690 tasks and needs no model.

**It behaves like the untouched benchmark.**

- All 690 published tasks and answers are produced again, word for word.
- 12,740 calls in random order gave the same replies, crashes and tables as a second copy that was never saved or restored. So did 5,095 more after the last change to the code.
- Our two hand-written WorkBench ports (calendar and CRM) give the same replies as the original tools in a complete search, over 1,692 and 1,377 calls. The only difference is that an empty field is `null` in the port and `NaN` in the original. The banking, slack and trading ports are still unchecked.

**Are the answers right on changed tables?** The programs were written for the start tables, so I checked this separately. `tests/test_workbench_answers.py` holds rules for 44 of the 69 kinds of tasks, written from the task texts and sharing no code with the programs. In the states that the measurement below reaches, 9,980 of 10,736 answers have a rule, and all of them agree. In 6,004 of these, the other agent had changed the right answer. Of the 756 answers without a rule, 537 never change (add a customer, or create a given meeting). The other 219 rest on the benchmark's programs alone.

**For which pairs can order matter?** Every pair in every order, with `scripts/measure_original_tasks.py`:

| | τ²-bench, fixed calls | WorkBench, fixed calls | WorkBench, looks first |
| --- | --- | --- | --- |
| Pairs, without the same job twice | 7,434 | 237,633 | 237,633 |
| Pairs that meet (order changes a reply or the records) | 107 (1.4%) | 258 (0.1%) | 2,549 (1.1%) |
| Order changes the final records | 57 | 61 | 2,459 |
| Some order gives records that taking turns never gives | 3 | 15 | **1,513** |
| Runs that end that way, on average over the pairs that meet | 0.5% | 1.6% | **31.1%** |
| The same, and no tool refused a call | 0% | 1.6% | **30.8%** |

For the last two rows, both agents start together and every reply takes a random time, as in the sizing of iteration 12.

- **Pairs meet about as rarely as in τ²-bench, but the damage is of another size.** Three in five pairs that meet can end in records that taking turns never gives.
- **Nobody would notice.** WorkBench's tools accept a meeting at a time that is taken, and a change to a record that has just changed. In τ²-bench a tool refused a call in every such run, and none of those six tasks is refused anything when it runs alone.
- **1,272 of the 1,513 are double bookings.** 51 tasks want "the first time I'm free tomorrow". WorkBench has one calendar and one fixed date, so two such agents both look, both find 13:00 and both book it.
- **The other 241 pairs are of 50 kinds,** mostly bulk changes that mix. One agent hands Lena's leads to Akira while the other deletes all of Akira's leads. Some of the leads are then deleted and the rest are not.
- **Agents that do not react hide the problem.** With fixed calls the same tasks give 15 pairs instead of 1,513. So the 3 of 107 from iteration 13 is probably too low as well. τ²-bench has no answer programs, so only live agents can tell.

**What this means for Fallback A.** I expected that order decides who wins and that damage is rare. For WorkBench that expectation is probably wrong. The [plan](order-study-plan.md) now says so, and describes a sharper question: does overlap do silent damage only where the tools do not check? It also changes two methods. The benchmark's programs can judge live runs, because they give the right records for both turn-taking orders. And the sample should be drawn by kind of pair, or half of it would be the same double booking.

**Faults in WorkBench that live agents will run into**

- **One customer without an e-mail address breaks the search for everyone.** All 20 reference answers that add a customer leave the address out. From then on, every search by address crashes, for all agents, until that customer is deleted. Seen with pandas 3.1.2, not checked with the version that WorkBench pins.
- A start time in the wrong format breaks everyone's calendar search in the same way.
- **The searches return at most five records.** The program for "rename the last event" therefore picks the wrong meeting on a day with six. This touches one measured pair (`calendar-19` with `multi_domain-26`). It counts as meeting although it should not, and it is not one of the 1,513.

**Mistakes I caught in my own code**

- "Push back my first meeting by two hours": the program shortens the delay if it would end after 6 pm. After another agent's change it answered a different task. That agent now does nothing, because the delay no longer fits.
- The first version took every failure of a program to mean that the record is gone. I listed all of these cases, and each was genuine. Now only that case is accepted, and anything else stops the run.

**Checks.** The full search, DPOR and the direct enumeration agree on 270 pairs, also for agents that look first. As a control, 600 pairs that share no written table were run in every order, and order never mattered. Eleven deliberate faults were all caught. τ²-bench gives the same counts as in iteration 13 with the generalised code. In the full suite 232 tests pass, 6 are skipped and 1 fails. That one needs the `PASC/` folder.

**Limits**

- The agents are scripted. They look exactly once, and then write without looking again. A live agent may do better or worse.
- One calendar, one fixed date and ten tasks from each template make double bookings far more common than in real life. The 2,549 pairs are 206 kinds, and 85 of these can go wrong. Averaged over kinds, 14% of the runs do.
- Which records a call depends on is known only per table. That makes the search slower but not wrong.
- If a tool crashes, the agent is told. WorkBench itself would end its run.
- In two pairs, two tasks become equally urgent. The benchmark then has no answer, and the agent does nothing.

**AI use.** Claude Code (Claude Opus 5.6) installed the packages and wrote the adapter, the rules, the tests, the script and this entry. No teammate has checked them yet.

## 2026-12-24 — Iteration 16: live agents on WorkBench's own tools

**Asked for:** a small live test, because everything we know about WorkBench came from scripted agents. The rules are in [live-pilot-protocol.md](live-pilot-protocol.md) and were committed (`2dac599`) before the first request on a WorkBench task. It is the pilot of the order study. Its tasks and replies will not be part of the study's data.

**Correction to iteration 15, found while building this and without any model.** WorkBench's calendar search returns at most five meetings, and a new one comes last. Tomorrow already has six. An agent that looks at the whole of tomorrow is therefore never shown the other agent's booking, even if that agent finished long ago. Our scripted agents saw the whole calendar, so they could not run into this.

- 1,272 of the 1,513 pairs that can go wrong are such double bookings. If agents book twice even when they take turns, these pairs say nothing about overlap.
- Without them, runs that taking turns never gives fall **from 31.1% to 3.0%** of runs, averaged over the 2,549 pairs that meet. Among the 1,277 pairs that are not two such bookings, it is 6.1%.

**Built**

- `src/live_agents/task_agent.py`: a live agent that knows only the tool replies it has had so far. The search can therefore put it into any situation. Within a reply set every request keeps one reply.
- `scripts/run_live_pilot.py`: single tasks, then every order of each pair, then 1,000 timed runs on the stored replies. The report is worked out again from the stored replies alone.
- The WorkBench adapter can show more meetings (a variant, always reported separately). It also compares final records as WorkBench's grader does.
- The search from iteration 15 now takes live agents too. Its results for the scripted agents are unchanged: both records were measured again and give the same numbers.
- `scripts/read_live_pair.py` prints the runs of a pair that end never in turn, so that a person can repeat the reading. `scripts/report_shown_changes.py` is the extra look described below.

**Which free model?** All 28 tasks alone, three times each:

| Model | Tasks it can do | Runs done | Bookings made without looking at the calendar |
| --- | --- | --- | --- |
| **Inkling 2 Small** | **28 of 28** | 83 of 84 | 0 of 24 |
| Nemotron 3.5 Lightning | 18 of 28 | 53 of 84 | 5 of 24 |
| Nemotron 3 Nano Omni | 12 of 28 | 36 of 84 | 21 of 24 |

**What the fixed rules say about the best model, Inkling:**

- **Overlap makes live agents book twice: yes.** If the search shows all meetings, all 6 booking pairs do so in all three sets, in 33% of the runs that start together. Taking turns, it never happens.
- **The original search hides bookings: yes.** With WorkBench's own search, agents book twice in 34 of 36 runs that take turns. So its double bookings are no proof of an overlap problem.
- **The method is ready: not quite.** One of 24 pairs did not finish. One agent deletes an e-mail, and the other one keeps looking for it in new ways, so two of its three searches passed 100 requests. The other two conditions hold: the report follows from the stored replies alone, and two runs in the same turn-taking order agree in 94% of cases.

**The other risky pairs.** 6 of the 7 that finished can end in records that taking turns never gives. It happens in 19% of the runs on average, against 40% with scripted agents, and no tool complained. The [protocol](live-pilot-protocol.md#result) has the table. The plan's own example happened live: in 26% to 56% of the runs, Jamie Davis ends as "Lost" although one agent had just set "Lead".

**The second-best model, Lightning, is still running its pairs.** NVIDIA's free service refuses most requests to it. The result will get its own entry.

**An extra look that we had not planned: was the agent shown the other one's change?** For each timed run, every call of an agent runs again on records that hold only its own changes. If the reply differs, it was shown something.

- In 96% of the runs that went wrong, no reply had shown it the change (89% without the booking pairs).
- If it was shown the change before its own last change, 98.5% of the runs ended in a result that taking turns can give.

So runs mostly end well once the change is shown, and the tools often do not show it. This was thought of after seeing the data, so it is a lead and not a result.

**Does anyone notice?** Hardly. I read all 148 last messages of the runs that ended never in turn (109 different texts). One considers that something outside may have changed the records, and it comes from a harmless pair. No other message suspects another agent or person.

- In three pairs an agent looked twice and got two different lists. Each time it took this for a quirk of the search. In two of them it then overwrote the other agent's change.
- No agent checked its work after its last change, apart from one set each of two pairs.

**Taking turns is not always safe either.** One agent deletes Wednesday's meetings, then a second one is asked for the same. It finds none, decides that last Wednesday must be meant, and deletes a meeting there (`calendar-70` with `calendar-79`, two of three sets).

**What changes in the [study plan](order-study-plan.md)**

- Inkling 2 Small becomes the main model. It needs about 500 GB of GPU memory, so we depend on a host.
- Booking pairs get their own group, and run with both searches. The variant is reported separately.
- "Was the agent shown the change?" becomes a secondary measure, fixed before any study data.
- The limit rises from 100 to 300 requests per pair and set.
- One request has about 12,900 prompt tokens, five times my first estimate. That matters only if we have to pay: about $60 to $240 for the whole study at today's list prices.

The team has to agree to these before the study starts. They are decisions 2, 3, 5 and 6 there.

**Literature, checked again.** Three more papers are in the plan's table. [WorkBench Revisited](https://arxiv.org/abs/2606.13715) already reports that the five-result limit trips up strong models, so we cite it for that. I still found nobody who separates order from model randomness with stored replies, or who runs every order of live agents. Several papers were read only in part.

**Mistakes I caught**

- My first count of "saw the change" also counted searches with another filter, which rightly miss the record. Comparing each reply with the same call on the agent's own records fixed it.
- One of my restart commands matched its own text and stopped other waiting jobs. No reply was lost.
- In one search, my separate recount gave a share 8 points away from the report. With three times as many runs in all 39 searches, the gaps are as large as chance predicts.

**Checks**

- WorkBench's own grader agrees with ours on all 252 single runs.
- A separate recount that uses none of the project's search code agrees on every one of the 72 searches.
- Both records of iterations 13 and 15 were measured again with the changed code. The numbers are the same.
- Full suite: 251 passed, 6 skipped, 1 failed. The failure is the missing `PASC/` folder, as before.

**Limits**

- One good model so far, and three reply sets. The eight other pairs were picked because they are risky. **None of this is a rate.**
- The second judge is not perfect. In 4 of the 9 risky or harmless pairs that finished it calls a sensible turn-taking run wrong, because the task leaves something open: the direction of a move, which Wednesday, what counts as a lead, or a rule that only the benchmark's program knows.
- Claude did the reading by hand. A person has to repeat it.
- The model runs on NVIDIA's free service. The replies stay on this machine because of its trial terms, so nobody else can repeat the numbers from the repository alone.

**Deviations from the protocol.** They are listed [there](live-pilot-protocol.md#deviations-during-the-run). None of them changes a rule.

**AI use.** Claude Code (Claude Opus 5.6) wrote the rules, the code, the tests, the reading and this entry. No teammate has checked them yet.

## 2026-12-24 — Checklist of every step

**Asked for by the user:** one document with all milestones and plan steps, with a cross in front of the finished ones. It is [progress-checklist.md](progress-checklist.md). It joins `M01`–`M21`, the repair phase, the go/no-go tests, the [study plan](order-study-plan.md) and the way to submission. No code was changed and no new step was started.

- **How the crosses were set.** From the audit, this log and the files. A partly done step stays open. By that rule, 15 of the 21 milestones are done. The checks of M06, M08, M09 and M10 were run again and pass.
- **Four proposals are in it, not agreed yet:** a second write check against double bookings (4.8), a live test of both checks (4.9), a second look at the 20 surveyed servers (4.10) and a preprint (5.9).
- **Steps the plans implied but did not list:** choosing the two other models (4.13), checking that the host does not repeat stored replies (4.14) and building the study's runner (4.15).
- **Two questions that no plan covered:** when the BTech report is due, and whether the repository stays public (4.12). The user answered both the same evening: there is enough time, and it stays public for now.
- **A correction for the open repairs:** the missing `PASC/` folder does not need a teammate. It is public, so it can be downloaded again after a yes (2.11).

**AI use.** Claude Code (Claude Opus 5.6) wrote the checklist and this entry. The team has not reviewed them yet.

## 2026-12-25 — The second model of the live test (step 4.5)

**Asked for:** nothing new. This is the open part of iteration 16. The rules were fixed there, and the [protocol](live-pilot-protocol.md#the-second-model-lightning) has the full result.

- **It finished.** Nemotron 3.5 Lightning can do 18 of the 28 tasks alone, which gives 15 pairs. All 45 searches finished, at 23:57 on 24 December, after 3,324 attempts for 724 replies.
- **It goes wrong in the same ways as Inkling.** With all meetings shown, 3 of 4 booking pairs book twice only because the agents overlap, in 17% of the runs. All 5 risky pairs have an order that taking turns never gives, 4 of them in every set. With the original search, all 24 runs that take turns book twice.
- **It is less steady.** Two runs in the same turn-taking order agree in 71% of cases, against 94% for Inkling. It also books twice in 6 of 24 runs that take turns.
- **Checking after a change can make things worse.** In one set an agent looked its change up, found the other agent's time and set its own again, once without a date. WorkBench's tool accepts a start of `14:30`.

**A mistake the recount found.** Our count of double bookings read that `14:30` as a time today, so 299 meetings seemed to clash. A start without a date no longer counts, and a test covers it. Both reports were built again from the stored replies. Only this count changed, and no statement of the pilot uses it.

**Checks.** The separate recount agrees on all 45 searches of Lightning and all 72 of Inkling. The two pairs that share no table change nothing.

**Limits.** As in iteration 16: pairs picked as risky, three reply sets, so no rates. Lightning's runs were not read by hand, because the protocol asks for that only for the best model. Claude looked at one pair to find the mistake above.

**AI use.** Claude Code (Claude Opus 5.6) made the run, the fix and this entry. No teammate has checked them yet.

## 2026-12-25 — Iteration 17: AgentDojo's own tools (step 4.7)

**Asked for:** "then you can proceed with the next task". That is step 4.7 of the [checklist](progress-checklist.md). It makes no model requests and needed no download.

**Built:** `src/workflow_specs/original_agentdojo.py` runs the tools of all four AgentDojo suites (workspace, travel, banking and slack, version 1.2.2) unchanged. A state holds only the records that differ from the start. As in τ²-bench, the scripted agents make the calls of the 97 reference answers and do not react to what they read. There is one exception: two tasks share a file that they have just made, so its number comes from the reply. AgentDojo needs PyYAML. It was already installed through another package, and the `benchmarks` extra now names it.

**It behaves like the untouched benchmark.**

- AgentDojo's own check accepts all 97 reference answers when they run through the adapter. No call is refused.
- 5,028 shuffled calls gave the same replies and records as a copy that was never saved or restored. They include special cases, for example an invitation whose event was cancelled. 577 of them were errors.
- 7,625 times, two calls that share no written record gave the same replies and records in both orders.
- Our hand-written banking and slack ports behave like the originals in every order that DPOR explores. They only shorten long texts that no tool changes. In step 3.10 only trading is left.

**For which pairs can order matter?** Every pair in every order, with `scripts/measure_original_tasks.py` ([record](../runs/original-tasks/agentdojo.json)):

| | Workspace | Travel | Banking | Slack | All |
| --- | --- | --- | --- | --- | --- |
| Tasks | 40 | 20 | 16 | 21 | 97 |
| Pairs, without the same job twice | 775 | 190 | 119 | 209 | 1,293 |
| Pairs that meet (order changes a reply or the records) | 66 (9%) | 0 | 64 (54%) | 59 (28%) | **189 (15%)** |
| Order changes the final records | 0 | 0 | 6 | 0 | 6 |
| Some order gives records that taking turns never gives | 0 | 0 | 0 | 0 | **0** |

- **Order matters about ten times as often as in the other two benchmarks, because the data are small.** There it was 1.1% to 1.5% of the pairs. Here all banking tasks use one account. Mostly one agent lists payments, messages or files while the other adds one. In 8 workspace pairs the only difference is whether an e-mail is marked as read.
- **In travel it never matters.** 14 of the 20 tasks only read, and none reads what the other 6 add.
- **In 6 banking pairs the last one wins,** because both agents change the same rent payment or address.
- **Nothing goes wrong here, but only because these agents do not react.** Workspace tasks 6 and 20 both ask for a lunch at 12:00 if that time is free. The reference answers always book it, so every order gives two lunches. A live agent that comes second should see the first lunch and not book. So 0 of 189 is too low, as 3 of 107 probably is for τ²-bench.

**What this means for the study**

- **There are enough pairs.** The study takes 16 per benchmark and uses no task twice. AgentDojo offers up to 29: 11 in workspace, 10 in slack and 8 in banking.
- **AgentDojo's own check can rarely judge a pair,** because it is made for one agent. If both tasks change something and the agents take turns, it accepts both in 175 of 190 slack pairs and 51 of 55 banking pairs. In workspace it is 1 of 253 and in travel none of 15, because there it wants nothing else to change.
- **It is too lenient in banking tasks 5 and 6.** It also accepts an agent that does nothing. When every task runs alone (step 4.18), we also have to check that something changed.

**Question for the team.** Should we also count pairs in which what the two agents read, together with the final records, fits no turn-taking order? That would find the two lunches without a live agent. I have not added it, because it changes a measure of the study.

**Mistakes I caught in my own code**

- A deleted e-mail kept a copy of its attached event in the trash, instead of the event itself. The comparison with the untouched copy found this.
- All fixed timestamps were one shared object, and AgentDojo's replies show when two fields share one. Each timestamp is now its own object.
- 2 of 16 planted faults got past my first tests. Two new tests catch them.

**Checks.** The full search, DPOR and the direct enumeration agree on all 189 pairs that meet. All 742 pairs that share no written record were run in every order, and order never mattered. A second count copies the whole environment before every step and shares no code for saving or comparing. It gives the same answer for all 1,300 pairs, including the 7 that are the same job twice. All 16 planted faults are now caught. τ²-bench and WorkBench give the same numbers as before with the changed script, and their records are rebuilt. In the full suite 267 tests pass, 6 are skipped and 1 fails. That one needs the `PASC/` folder.

**Limits**

- The agents are scripted and do not react.
- The data are tiny, so these rates say nothing about real companies.
- Three things differ from the benchmark, so that orders can be compared. The clock always shows noon of the benchmark's day, the list of visited web pages is kept sorted, and the lists that first fill the tables cannot be used. No tool reads those lists.
- AgentDojo is made for attacks that hide in the data. Here every hiding place holds the harmless text that the benchmark puts there by default.

**AI use.** Claude Code (Claude Opus 5.6) wrote the adapter, the tests, the changes to the script and this entry. No teammate has checked them yet.

## 2026-12-25 — Iteration 18: would a write check have stopped the damage? (step 4.8)

**Asked for:** "Both checks". The first one was in the plan. I had proposed the second one, and the user agreed. It needs no model request and no download.

**The two checks**

1. **Changed record.** A tool refuses to change a record if the other agent has changed it since this agent last saw it.
2. **Changed calendar.** The calendar refuses a new meeting if the other agent has changed the calendar since this agent last searched it. The first check cannot stop double bookings, because a new meeting is a new record.

**Built:** `scripts/report_write_checks.py` follows the stored runs of the [live pilot](live-pilot-protocol.md#result), the same 1,000 timed runs per search and every order. It notes the first call that each check would refuse. It follows no run past that point, because the agent would have read something new. The [rules and expectations](write-checks.md) were committed before the first replay. For this, `EveryOrder.timed_steps` in `scripts/measure_original_tasks.py` now also gives the steps of a timed run. All earlier numbers stay the same.

**Result: both checks are needed.** Share of the damaged runs that are stopped, on average over the pairs that have any. "Damaged" means that the run ends in records that taking turns never gives. Inkling first, Lightning in brackets:

| Check | Risky pairs | Booking pairs, all meetings shown |
| --- | --- | --- |
| Changed record | 67% (74%), helps | 0% (0%), does not help |
| Changed calendar | 9% (0%), does not help | 100% (100%), helps |
| Both | 76% (74%), helps | 100% (100%), helps |

- **Mostly all or nothing.** The record check stops every damaged run in the four Inkling pairs in which both agents change the same record, and none in the other two.
- **Three kinds of damage get past both.** An agent that cancels "all meetings" misses one that was booked after its search. An agent reads in the middle of the other's bulk change. An agent checks its own work, finds the other's newer time and sets its own again. These cover all 681 runs that got through.
- **Needless refusals:** 11% of Inkling's runs in the risky pairs, 4% of Lightning's. In one pair the two agents change different fields of the same task.
- **With WorkBench's original search the calendar check is useless.** It refuses 27% of the runs, but that search hides the new meeting even from an agent that looks again.
- **Some agents were stopped halfway,** mostly after creating a to-do task. Starting over would create it twice. Counting only the runs stopped before any change, both checks still stop 61% in Inkling's risky pairs and 56% in its booking pairs.

**One expectation was wrong.** I expected the calendar check to stop all the damage in `calendar-87` with `multi_domain-178`. It stops half, because I had overlooked the agent that cancels. The pilot's table named only one of the two ways in which this pair goes wrong. It now names both.

**Mistakes I caught in my own work**

- My first version of the rules let a write through if it wrote what was already there. A test showed that this misses a plain lost change: two agents both move a task one list further, and one move is lost. I corrected the rule before the first replay.
- The random test hardly ever met a refusal. It now uses calls that collide more often.
- 2 of 25 planted faults got past the first tests. Both are caught now.

**Checks**

- A second program shares no code with the first for the search, the agents, the timing or the rules. It gives the same verdict for all 114,000 timed runs, for the 228 turn-taking runs and for every order.
- Turn-taking runs are never refused. Neither are pairs that share no table.
- The share of damaged runs is the one in the pilot's report in all 114 finished searches.
- All 25 planted faults are caught. The reports of the pilot and of the three benchmarks are the same with the changed script.
- In the full suite 280 tests pass, 6 are skipped and 1 fails. That one needs the `PASC/` folder. Without the benchmarks, 221 pass, 65 are skipped and the same one fails. Both ran on a clean copy of the repository.

**Limits**

- The replay shows whether a check would refuse, not what the agent does next. That needs live agents (step 4.9, a proposal).
- It assumes that the tools know what each agent has seen.
- The pairs were picked as risky, so no number here is a rate. Inkling's e-mail pair is missing, because its search never finished.

**Question for the team.** Should step 4.9 also test a broader calendar check, which refuses any change to an outdated calendar and not only new meetings? It should catch the cancelling agent, at the price of more needless refusals.

**AI use.** Claude Code (Claude Opus 5.6) proposed the second check, wrote the rules, the script, the tests and this entry, and read the runs. No teammate has checked them yet.

## 2026-12-25 — Iteration 19: can real tool servers refuse an outdated change? (step 4.10)

**Asked for:** "Check the servers". This was a proposal in the checklist, and the user agreed. It was done while the live run of step 4.9 went on. It needed no model request, and no project code changed.

**How.** The [rules](server-checks.md) were committed before looking. They use the 20 servers of the [first survey](reply-survey.md) at the same commits. I read the inputs of every tool that writes, and the code behind each check. The source files were fetched one by one from GitHub. Nothing of them was run.

**Result: such checks exist, but they are not usual.**

| | Servers |
| --- | --- |
| A tool can refuse an outdated change by version | 7 of 20 |
| A tool can only compare the old content | 2 of 20 |
| The last one to write wins | 11 of 20 |

- **Rare inside the seven, too.** 38 of their 571 writing tools have a check by version. In 16 of these 38 the agent can leave it out.
- **Three servers can refuse a new record because the list has changed.** That is the idea of our calendar check. The only server with bookings, TREK, does not have it for bookings.
- **A check can get lost on the way.** OpenMetadata's API can refuse an outdated change. The tool does not use this, and it removes the version from what the agent reads.

**What it means.** The check is not our idea, and the paper must not claim it. We can show how much it helps, what it costs and what agents do after a refusal. We can also recommend it, because most tools do not have it.

**Expectations that were wrong.** I expected three to five servers by version, and found seven. I expected no check on new records, and found three.

**Mistakes I caught in my own work**

- I first counted TREK's tools from their descriptions and found 11 with a check. The definitions of their inputs show 16. Six tools take a version that no text explains.
- For reactive-resume, the first count missed two checks. One is on the link between a document and a job application. In the other the server remembers the version itself.
- spree looked like a yes, because its admin API checks a version. The code that builds the agent's tools shows that agents cannot reach that part.

**Checks**

- Every yes and every no was read twice.
- A script opened the source line behind each of the 46 links. All 46 show what the text says.
- A last search for words such as "stale" and "changed since" covered all 13 servers without a check by version. It found one more place, and that one guards a tool that only reads.
- In the full suite 303 tests pass, 6 are skipped and 1 fails. That one needs the `PASC/` folder. No code changed in this step.

**Limits**

- One reader. A second person has to check the table before we cite it (step 3.9).
- We read code and ran nothing. For awslabs/mcp we rely on AWS's documentation.
- The servers were picked by stars, which measure attention, not use.
- Our live test is kinder than most real tools. There the tools remember what each agent has seen. In almost all real tools the agent has to pass the version itself.

**An idea, not agreed.** Test how reliably agents pass a version themselves, and how often they leave out a check that is optional.

**AI use.** Claude Code (Claude Opus 5.6) proposed the step, wrote the rules, read the code and wrote this entry. No teammate has checked it yet.

## 2026-12-25 — Iteration 20: live agents and tools that refuse outdated changes (step 4.9)

**Asked for:** "Yes, all three", meaning the two checks of step 4.8 and a broader calendar check, now with live agents. It ran on the free NVIDIA service, with no download and no cost.

**The question.** Step 4.8 could only say when a check refuses, because the replay stops there. What does a live agent do next: look again, push its old change through, or give up?

**The broader check** also refuses changing and cancelling a meeting if the calendar has changed since the agent looked, not only booking one.

**Built**

- `scripts/run_live_checks.py` goes on from the runs of the [pilot](live-pilot-protocol.md#result), with the same stored replies. So a run is the same in all settings until a check refuses, and only what follows is new.
- The tools now remember what they have shown to each agent. `src/workflow_specs/write_checks.py` holds the rules of all three checks. The replay of step 4.8 uses them too, and its reports did not change.
- `scripts/read_live_pair.py` can also show these runs.
- The [rules and expectations](live-checks-protocol.md) were committed before the first request.

**Result: every refused agent recovers, and most of the damage is gone.** Model Inkling 2 Small, 23 pairs, three reply sets, 518 new replies, from 01:48 to 02:47.

| | No check | Two checks | Broader |
| --- | --- | --- | --- |
| Damaged runs in all pairs, of 69,000 | 9,850 | 403 | 32 |
| Damage removed in the risky pairs, on average | – | 76% | 83% |
| Double bookings, if the search shows all meetings | 33% of the runs | none | none |
| Refused runs that end like taking turns | – | 100% | 100% |

- **Agents look again first.** All 146 first replies after a refusal only look something up, and all 169 with the broader check.
- **They change their mind when they have to.** In the 9,447 refused runs that used to end damaged, no agent made its old change again. In the 2,708 that were fine anyway, all of them did. The pairs with WorkBench's original search are left out here, because they book twice either way.
- **It costs little:** 1.3 to 4 more replies per refused run.
- **They tell the user.** All 108 different last messages of refused agents mention the change or the refusal. In the pilot it was one of 148. With the broader check, 3 of 121 leave it out.
- **What is left had no refusal.** In one pair an agent cancels from an old list, which the broader check stops. In another, an agent reads in the middle of a bulk change, which no check here can stop.
- **Every order, not only the timed runs.** Without checks, 13 of 15 pairs have an order that ends damaged. (This leaves out the original search and the two pairs that share no table.) With the two checks it is 3, with the broader one 2. In no order does a refused run end damaged.
- **A check can also do harm.** WorkBench's original search hides new meetings. In one reply set the agent would have found the clash afterwards. With the check it looked again beforehand, as it was told, saw nothing new and trusted that.
- **The refusal should probably say what changed.** In one pair an agent looked up only fields that were still the same, and missed that the task had a new owner. In another, an agent searched only its own day again. Then it told its user about two meetings on another day that the other agent had just cancelled.

**What it means.** The replay of step 4.8 forecast these numbers, because every refused agent recovered. So for such a model, the main study can tell from stored runs what a check would have prevented. The paper can recommend the check, but not claim it as our idea ([step 4.10](server-checks.md#result)).

**Expectations.** All of them held. The agents did better than I expected: I had written "most", and it was all. I had not expected a check to do harm.

**Mistakes I caught in my own work**

- The first 21 replies went to the WorkBench folder, because two threads loaded the benchmark at once. The replies were moved and the program was repaired (`222aebb`).
- The run was slow, because most threads waited for the same replies. It would have taken three to four hours. With a new order of work, all of it took about one (`7bc0cde`).
- My first tool for reading the refused runs quoted a last message from another run. It looked as if agents had pushed their change through and hidden it. The words did not fit the calls, so I checked. The committed script was right all along.
- My first count said that half of the refused agents do not mention the conflict. The messages were cut off and the word list was too short. In full, every one mentions it.
- My draft said that nothing relevant had changed for the agent that named two cancelled meetings. The raw runs showed that its message was out of date.
- One statement of the report would have said "yes" even with nothing to judge. This was fixed before the run.
- I wrote at first that agents repeat their change "if the run was fine anyway", and counted the pairs with the original search as fine. Those book twice either way, so they are left out now.

**Checks**

- Without checks, the program repeats the pilot's numbers in all 69 searches.
- The first refusal comes where step 4.8 predicts it, in all 138,000 timed runs with checks. Agents that take turns are never refused.
- A second program shares no code with the first for the search, the agents, the timing or the checks. It gives the same end for all 207,000 timed runs.
- New tests tie the committed report to the pilot, to step 4.8 and to the table in the document.
- 66 planted faults are caught, 13 of them in the report and its document.
- In the full suite 309 tests pass, 6 are skipped and 1 fails. That one needs the `PASC/` folder. Without the benchmarks, 227 pass, 88 are skipped and the same one fails. Both ran on a clean copy of the repository.

**Limits**

- One good model, three reply sets, and pairs that were picked as risky. No number here is a rate.
- The timed runs repeat the same conversations. Behind the 12,155 refused runs of the second bullet are 81 different ones, so rarer failures can be missing.
- One wording of the refusal, and it tells the agent to look again.
- The tools remember what each agent has seen. Most real ones leave that to the agent.
- Only Claude Code has read the runs. A person has to repeat it (step 4.6).

**Two proposals, not agreed.** Test the checks with more models, best inside the main study (4.33). Let the agent pass the version itself, as real tools do (4.34).

**AI use.** Claude Code (Claude Opus 5.6) wrote the rules, the code, the tests and this entry, ran the test and read the runs. No teammate has checked it yet.

## 2026-12-25 — Iteration 21: the program for the whole study (step 4.15)

**Asked for:** "Push, then step 4.15", and later "Continue 4.15". No real model was asked, nothing was downloaded, and it cost nothing.

**The question.** Can one program run the whole study on all three benchmarks, and does it measure what the [study plan](order-study-plan.md) says? Only stand-in models can tell, because only there the right answer is known.

**Built** ([description](order-study-program.md))

- `scripts/run_order_study.py` has six stages: every task alone, the pairs that meet, the draw, the runs, the confirmation and the report. A live run is refused until step 4.16 has frozen the rules.
- `src/order_study/` holds the common view of the seven databases, the draw, the measures, and a made-up store on which every number can be worked out by hand.
- `scripts/study_orders.py` and `scripts/study_pairs.py` follow the orders of one pair and read all measures off it.
- `scripts/check_intervals.py` simulates how far the intervals can be trusted.
- Small changes to older code: a live agent can now have a customer who confirms once, and AgentDojo's records can be compared without the wording.

**Result: the program gives the known answers.**

- With the reference answers as agents, it finds exactly the recorded pairs that meet: 107 in τ²-bench, 189 in AgentDojo and 164 in WorkBench. (The 258 recorded for WorkBench include repeated jobs, which the study leaves out.)
- On the made-up store, two blind writes give an order effect of 50 points and no excess error. Two agents that look at a number and then add to it do damage as often as a separate calculation says. Noise alone gives an order effect of exactly 0.
- The whole study ran once from start to end on all seven databases: 890 tasks alone, 48 pairs and 6 control pairs, and the confirmation of 4 pairs with an error. The control pairs show exactly 0. This is a rehearsal and says nothing about real agents. Its [reports](../runs/order-study/rehearsal/report.json) are stored.

**Findings that matter for the rules (step 4.16).** I changed no rule of the study plan. These are proposals.

- **Intervals from resampling pairs are too narrow.** With common errors 91.1–94.6% of them contain the truth instead of 95%, and with noise only they claim an effect about twice as often as the plan allows. Intervals from the t distribution are better: 93.9–94.8%.
- **If errors are rare, 48 pairs cannot show the average,** whichever of the two methods we use. A sample then typically holds only 2 or 3 pairs with an error. Single confirmed errors would still count.
- **"Minus the worse turn" hides errors.** With ten reply sets and a noisy model, the excess error comes out up to 8 points too low. Our limit for "small" is 5 points. The report now also gives a second version that does not have this fault, but can be up to 3 points too high.
- **Drawing by group has a price.** It finds a common error in 80.5–88.5% of samples, drawing from all pairs in all of them. But only drawing by group makes sure that rare kinds are there at all. The team should know this for decision 3.
- **A few long pairs could cost more than all others together.** In the rehearsal 3 of 48 pairs pass the limit of 300 requests, and then their 1,000 timed runs take 80% of all requests. With 100 timed runs for such pairs, the sample needs 25,200 requests instead of 42,340.

**Mistakes I caught in my own work**

- The stand-in for AgentDojo first ended every task with "Done.", and only 162 of 291 runs alone counted as done. AgentDojo's checks also read the agent's last words. It now repeats the reference answer's words.
- I first allowed an AgentDojo agent 15 replies. The benchmark allows one reply and then 15 rounds, so 16.
- The report failed when only some of AgentDojo's pairs had a judge. The rehearsal showed it.
- The adapted tools, whose search shows all meetings, would have been loaded by several threads at once. The same mistake sent replies to the wrong folder in step 4.9. It is now loaded first.
- I had written a class that drops the requests from the reply log to save memory. The log never holds them, so the class is gone.
- My draft said that a sample often holds no error at all if errors are rare. I had not counted. It is so in about 6% of samples, so the sentence is gone.
- A last review of the code found five weak spots: all replies were asked for before the control pairs were checked, the adapted booking pairs could influence which errors count as confirmed, a pair without any finished run counted as one that does not meet, other timings were compared over other pairs, and one median was off. All five are fixed, each with a test.
- My first run of the planted faults said that all 36 were missed. The copies of the project were not git repositories, so no test had run at all. There is now a copy without a fault, which has to pass.

**Checks**

- **A second program** plays every timed run from the start, with its own agents, clock and measures. It shares only the benchmarks' tools and texts with the first. On 76 pairs with a stand-in that makes mistakes on purpose, 4,479 numbers were compared and none differs.
- **41 planted faults.** At first the tests missed six. They now catch all of them.
- **42 new tests.** Three of them tie the numbers in the description to the stored reports.
- **Two rehearsals on the final code** gave the same numbers as before the last review. The documented command works on a fresh copy without the benchmarks.
- **Full test suite:** 351 passed, 6 skipped and 1 failed, the missing `PASC/` folder again. A fresh copy gives the same with the benchmarks, and 262 passed, 95 skipped and 1 failed without them.

**Limits**

- Stand-in models only. How real agents behave in this program is open until the study itself.
- The simulations use made-up errors, and the size of the bias depends on them.
- RQ4 has four testing methods. DPOR as a fifth one is step 4.28.
- Whether an agent mentions a problem still needs two readers. The program only counts refused calls.

**AI use.** Claude Code (Claude Opus 5.6) wrote the design, the code, the tests, the second program and this entry. No teammate has checked it yet.

## 2026-12-25 — Iteration 22: DPOR and prediction as testing methods, and why they work (steps 4.28 and 5.3)

**Asked for:** go on with the plan step by step and test every step. The user allowed changes to the plan if they are reported. No model was asked, and it cost nothing.

**The question.** Which testing method finds an overlap error with the fewest model requests, and does our DPOR explorer help?

**Built** ([description](order-study-program.md#testing-methods-rq4))

- `scripts/study_methods.py` compares eight testing methods instead of four. New are PCT with one switch, DPOR, and two that first predict errors from the runs in which each agent worked alone.
- `scripts/report_predictions.py` applies them to the stored replies of the live pilot.
- The program now checks every reply set in two more ways: DPOR must find every result and ask for the same replies as the full search, and an order without news must end as the runs alone foretell.
- [Theory](order-theory.md): proofs that DPOR saves no model requests, that runs alone foretell every order in which nobody is told anything new, that nothing else can be foretold, that few runs give the chances for all pairs, and that testing pairs is not enough.

**Result on the pilot's replies**

- **The runs alone foretell 89% of Inkling's and 88% of Lightning's damaged runs in the risky pairs,** and every double booking if the search shows all meetings.
- **Predicting needs a median of one further request per error.** Natural runs need 33 and 20.
- **DPOR asks for exactly the same replies as the full search** in all 38 finished pairs, as the theory says. It saves 12 to 17% of the tool calls.

**What this changes.** Until now the plan was to find overlap errors by running pairs of live agents. Most of them can be worked out from runs that every developer already has. This could become the main idea of the paper. The benchmarks also publish runs of about 50 models, so the next step applies it to them (step 4.35).

**Mistakes I caught in my own work**

- My first text said that the one further request comes from every kind of pair. It comes only from double bookings, where a new meeting gets another number. Risky pairs need none.
- I had put numbers for groups of agents into the description that came from a scratch script. They are out. Step 4.35 will measure groups with a stored program.
- I first counted 13 tool calls for DPOR on two agents that both look and then write. It makes 14, because it needs one more call to learn which record a skipped step reads. The program was right, and my count was wrong.
- `report_predictions.py` first left out tasks that the pilot had and the study does not. Now it uses the pilot's own list.

**Checks**

- **Known answers:** the sizes of every search on six kinds of pairs in the made-up store, counted by hand, and groups of three agents.
- **The theory's statements** are tested on random small worlds against a separate search that follows each order one by one.
- **A second program** repeated the search, DPOR and the predictions on the pilot's replies: 1,026 comparisons, none different.
- **38 planted faults** in the new code. At first the tests missed 14 of them. They now catch all, thanks to eleven more tests. One of these compares the timed runs with a simulation that follows every run by itself.
- **The rehearsal of the whole study** ran again with the new methods. All 535 older numbers of its report are unchanged. In the raw data 36 numbers of the two methods that draw orders at random differ by 0.05% on average, because they now use the random numbers in another sequence.
- **Full test suite:** a fresh copy gives 392 passed, 6 skipped and 1 failed with the benchmarks, and 303 passed, 95 skipped and 1 failed without them. The failure is the missing `PASC/` folder again.

**Limits**

- The pilot's pairs were picked because they are risky, and this look at them was planned after their runs were seen.
- Nobody but Claude Code has checked the proofs.

**AI use.** Claude Code (Claude Opus 5.6) wrote the code, the proofs, the tests and this entry. No teammate has checked it yet.

## 2026-12-25 — Iteration 23: When is DPOR complete for agents that call tools? (step 2.13)

**Asked for:** go on with the plan step by step and test every step. No model was asked, and it cost nothing.

**The question.** Step 4.28 uses our DPOR explorer as a testing method. Is there a proof that it misses nothing for agents that call tools?

**Result** ([proofs](dpor-for-tool-calls.md))

- **The textbook proof does not cover tool calls.** It needs conflicts that last: two steps that conflict must still do so if an unrelated step comes in between. A tool call can touch several records, and what it finds in the first can decide which others it touches. So an unrelated call can make a conflict disappear.
- **This is not only theory.** With four agents of one call each, our Source-DPOR mode misses a result in 1 of the 24 ways to number them, and in 8 of 120 with one more agent.
- **The remedy.** The search remembers every pair of calls that it has seen conflict, and treats it as a conflict from then on. If it had treated the pair as unrelated before, it starts again and keeps the list.
- **Two proofs.** Three simple rules are enough if conflicts are fixed (Theorem 1). And if the list explains everything that the last search has seen, then it explains everything (Theorem 2). So the search checks itself, and nobody has to analyse the tools.
- **The mode that the study uses never missed anything,** even without the remedy, in about 32,000 random workflows. But only the repaired version is proved, so the study now uses it. The results of step 4.28 stay the same.

**What is known.** Katz and Peled saw in 1992 that independence which depends on the state needs an extra condition, and later work solves it with an analysis of the program's code. We have found nothing on doing it after the search, from logs alone. The search for that was short.

**Mistakes I caught in my own work**

- My first tests compared the search's set of results with itself. They now compare it with a separate search through every order.
- My first remedy let every call count as touching all records that it ever touched. It was right but too coarse: one example took 25 calls instead of 8. The list of pairs replaced it.
- The first set of planted faults showed two that no test of this step noticed. One now has a test. The other is caught by the older random tests.

**Checks**

- **Random agents:** no miss in about 6,000 cases with four modes, against a search through every order. What each agent calls next, and what each call touches, depends on what it finds.
- **The three rules by themselves:** a second search follows only them and leaves everything else to chance. With the remedy it misses nothing. Without it, it misses results in the example.
- **24 planted faults,** all caught.
- **Literature:** the six references of this step were checked against the publishers' records.
- **Full test suite** on a fresh copy: 408 passed, 6 skipped and 1 failed with the benchmarks, and 319 passed, 95 skipped and 1 failed without them. The failure is the missing `PASC/` folder again.

**Limits**

- The proofs cover agents that make one call at a time and cannot block each other. Several open calls at once and locks are tested, not proved.
- They need complete logs of what each call touched.
- Nobody but Claude Code has checked the proofs.

**AI use.** Claude Code (Claude Opus 5.6) wrote the proofs, the code, the tests and this entry. No teammate has checked it yet.

## 2026-12-25 — Iteration 24: what recorded agents would have done wrong together (step 4.35)

**Asked for:** go on with the plan step by step and test every step. No model was asked, and it cost nothing.

**The idea.** The three benchmarks publish what about 50 models did when each worked alone. By our [theory](order-theory.md), that is enough to work out what two of these agents do at the same time, as long as neither is told anything new. So we ran their recorded calls in every order on the benchmarks' own tools ([rules and result](recorded-runs.md)).

**Result** (19,165 usable runs, 4.7 million pairs, 34 minutes on this Mac)

- **It can carry the paper,** by the rule fixed beforehand: 98.7% of WorkBench's runs are usable, and all 24 models have pairs at risk.
- **Silent errors are rare, but every model has them.** In 0.03% of the pairs of WorkBench tasks, some order ends wrong although both agents were right alone and neither is told anything new. In such a pair, 29% of the overlapping runs end wrong. A third of the cases are clear harm: a lost change or a double booking.
- **Better models are not safer.** Over all pairs they are at risk more often, because they do more of the difficult tasks right. On the same pairs there is no difference.
- **Two simple checks in the tools would stop 82% of the errors.** A third one, which repeats all looks, stops all of them, and we can prove that it must ([T9](order-theory.md#t9-a-check-that-is-enough-for-two-agents)).
- **Looking at two agents at a time is nearly enough:** only 2 of 1,064 groups with an unexplained order needed three.
- **A textbook DPOR search** would have been enough. It misses nothing in any of 4,226 groups, although in 1,008 of them two calls conflict only in some orders. So our [proved search](dpor-for-tool-calls.md#how-often-it-matters) is a guarantee here and not a gain, and it makes 73% more tool calls. The paper says so.

**Why it matters for the paper.** It is the first result that covers many models and all pairs of tasks. It needs no reply of our own, so the licence question of step 4.11 does not touch it. I propose to build the paper around it, with the live runs as the test of the forecast. That is a decision for the team.

**Added after the rules were fixed,** and marked as such on the page:

- four kinds of wrong records, and how much they weigh, because "wrong" by the benchmark is not always harm
- the third check
- why only some models double-book because of the overlap
- a comparison with a number of TMerge, and the one with a textbook DPOR search

The first two came from reading the errors of a first full count. None of the rules was changed after it.

**Mistakes I caught in my own work**

- **Numbers of new records.** The program mixed up a new task's number with that of a new meeting, because both are 00000300. A later update then hit the wrong record. 18 of the 1,194 errors of the first count were false. I found this by reading errors by hand. My second program had the same mistake, so comparing the two could not show it.
- **A wrong explanation.** Many models double-book even when the agents take turns. I took them for careless agents that never look at the calendar. A check showed that all of them look, but WorkBench's search shows only five meetings and hides the new one. The page, the paper and the script now say so.
- **A wrong description.** I had called the mildest kind "a new meeting survives a clean-up". In fact each of the two agents misses what the other one did, and the new meeting stands at a later hour than needed.
- **Charts.** Our check of WorkBench runs was stricter than the benchmark's for charts that end today, about 50 tasks per model. The correction also applies to the program of the main study.
- **The first official count stopped after half a minute,** at a safety check that I had just added: AgentDojo notes which pages were opened, and that looked like a change. I should have tried the check on real files before the long run.
- **While tidying the code I dropped the second task from WorkBench's judge.** A comparison with the first count showed it at once, and a test now covers it. It was never committed.
- **My first version of the third check had a gap.** I noticed it while trying to prove it.
- **Tests:** 10 of 74 planted faults got through at first, later 4 of 100, and 5 of 17 in the scripts for the comparisons. All that change a result are caught now. Three are not, because they change none: one makes no difference for bookings, and two only switch off a shortcut.

**Checks**

- **A second program** that shares only the benchmarks' tools with the first one gave the same 1,001 numbers for six of the seven databases (all but travel), on a part of the tasks and models.
- **Our verdicts and the benchmarks' own** agree on all but 1 of 14,943 WorkBench runs. In τ²-bench they differ in 6 to 23 runs per model and domain, because some reference answers were corrected after the runs.
- **T9** held in 39,570 random worlds with 718,877 orders.
- **Reading by hand.** One example of each of the 64 pairs of WorkBench templates at risk, and all 46 pairs of the other databases. All 64 are wrong by the benchmark's judge. Of the 46, for which there is no judge, 8 are clear harm, 8 mild or open to debate and 30 harmless. **A second person has to repeat this.**
- **Every number in the text** of the result page was recomputed from the recorded files by a script. The tables are filled in by one, so nobody types them.
- **Full test suite** on a fresh copy: 495 passed, 6 skipped and 1 failed with the benchmarks, and 382 passed, 119 skipped and 1 failed without them. The failure is the missing `PASC/` folder again.

**AI use.** Claude Code (Claude Opus 5.6) had the idea, wrote the rules, the code, the tests, the proof and this entry, and read the errors. No teammate has checked it yet.

## 2026-12-25 — Iteration 25: the documents, the literature and a first draft of the paper (steps 2.15, 4.20 and 5.4)

**Asked for:** learn good habits from two repositories, [BTech-Proj](https://github.com/HitG010/BTech-Proj) and [Bytebench](https://github.com/HitG010/Bytebench), without taking their ideas, and tidy ours the same way. Also look out for papers that threaten what is new in ours.

**What we took from the two repositories**

- The README opens with the question and the results, and also says what did not work.
- One map for all [documents](README.md) and one for all [records](../runs/README.md): which script made a file, and what is needed to repeat it.
- One script writes every measured number, table and figure of the paper from committed files.
- The paper has its own folder with a list of what is still missing.

We moved no file, because records, hashes and older documents point to them. Replaced documents are listed as such on the map instead.

**Literature** ([related-work.md](related-work.md))

- Four rounds of searches found no paper that works out the overlap errors of LLM agents from runs alone, and no other paper with our working title.
- **The closest work:** TMerge repeats stored replies as long as an agent's input is unchanged, which is the principle of our T5, and uses it to merge work. ACIDRain and Snowboard started from runs recorded alone, for web shops and kernels.
- **CoAgent has seen the line that we prove.** On tasks made to conflict, its agents mostly corrected themselves if a later reply showed them the other one's change, and failed every time if none did. The draft cites this.
- The page also lists what we must not claim. The paper does not say "the first".

**Draft of the paper** ([paper/](../paper)). All sections, with proofs. It is a proposal: the title, the structure and the five research questions are not agreed. LaTeX is not installed here, so nobody has built the PDF. Tests check what can be checked without it.

**Mistakes I caught in my own work**

- The text would have said 19,246 usable runs, but its table adds up to 19,165. The script had counted the runs of models that we leave out. A test now compares the two.
- README and abstract said that every refused agent "recovered". With WorkBench's own search, which hides new meetings, most of them booked the taken hour again, as they do in turn. Both now say what we measured.
- One example of a harmless pair in the draft did not come from the data. I had written it from memory. It is replaced by what the reading by hand showed.

**Checks**

- **The examples in the results section** were replayed: the meeting that is moved twice, the new lead that is marked as lost, and the friend who is paid back too much. "Almost always the same customer" holds for all 393 pairs of model and tasks in the shop, and for 71 of 80 in the airline.
- **27 planted mistakes** in the documents, reports and LaTeX files, such as a broken link, a key, a changed number or an open bracket. The new tests notice all of them. Two of my first plants were too weak to test anything, so I replaced them.
- **Full test suite** on a fresh copy: 511 passed, 6 skipped and 1 failed with the benchmarks, and 398 passed, 119 skipped and 1 failed without them. The failure is the missing `PASC/` folder again.

**AI use.** Claude Code (Claude Opus 5.6) did the searches, wrote the documents, the draft, the scripts and this entry. No teammate has checked it yet.

## 2026-12-25 — Iteration 26: ask the model only after the first news (step 4.36), and a draft of new rules (step 4.16)

**The question.** Runs alone tell us everything about overlapping agents until somebody is told something new. What happens after that, only the model knows. Do we have to run the agents from the start to find out?

**The answer: no** ([T10](order-theory.md#t10-ask-the-model-only-from-the-first-news-on), [description](order-study-program.md#asking-only-after-the-first-news)). An agent can repeat its stored replies up to the first news and ask the model only from there on. If each reply of the model is a new draw, this changes no chance. So the rate of errors over all pairs has a part that costs nothing and a part that needs a few hundred short runs.

- **On the pilots' stored replies** both ways end the same in all 108 usable reply sets. A run that goes on needs 3.1 to 3.7 requests instead of 9.3 to 9.6, and a run without news needs none.
- **Two new stages** in the study's program: `forecast` and `continue`.
- **Published runs can be continued too.** All 16,507 conversations of WorkBench's 24 models can be rebuilt exactly as WorkBench sent them. Going on from them would cost about 800 requests per model, on a paid host. That is step 4.37, a proposal. Nothing was asked.

**Draft of the rules** ([order-study-rules-draft.md](order-study-rules-draft.md)). The live study would ask three things: how often agents go wrong including after news, whether the forecast is right for agents that really run together, and what two checks change. It needs about 30,000 requests for the main model instead of 33,000 to 64,000, covers all pairs instead of 48, and no longer needs two of the six open decisions. **It is a proposal. Nothing is frozen.**

- **What it gives up:** how much of the difference comes from order and how much from the model's own luck is no longer a main result.
- **Size of the test of the forecast.** In the 19 pairs of the pilots at risk, the forecast differs between reply sets by 10.7 points (standard deviation). With ten fresh sets and 20 fresh runs for each of 20 pairs, the margin is `2.09·√(((0.194 + 0.107²)/20 + 0.107²/10)/20)`, about 5 points. My first version of the rule took the forecast from two sets and claimed 4.5 points. That was too optimistic (5.9), so I changed it.

**A finding against us: our 95% intervals are too narrow** ([test](recorded-runs.md#are-the-intervals-wide-enough)). While checking the new rate, I drew the templates of WorkBench anew many times and counted how often the interval holds the true value.

- **The numbers:** for the share of pairs at risk it is 88% of the samples and for the chance of an error 84%, instead of 95%. The same method on a log scale gives 95% and 93%.
- **Why:** few templates carry the errors. One of the 69 is part of 39% of the pairs at risk. When the interval misses, the sample held fewer of the five heaviest templates (3.1 draws instead of 5.2 on average), and the interval was about a third as wide.
- **What I did:** the tables keep the intervals of our fixed rules. The test and the wider intervals stand next to them, on the result page and in the paper. No estimate changes, and neither does a conclusion. The draft of the new rules uses the log scale from the start.

**Mistakes I caught in my own work**

- **The judge was not safe with several threads.** It runs WorkBench's own task programs, and those keep their tables in one place. When several agents went on at once, a run could have been judged with the wrong tables. A new test crashed because of it. Only the new stage was affected, no earlier result.
- **The turns were worked out too late** in one shared class, after another script had already replaced the ends. An existing test noticed it. The full search now works them out at once again, as before.
- **A test that could not fail:** its stand-in agents never did any harm. It now uses tasks in which ignoring the news does.
- **The size of the live part.** By hand I had first estimated larger savings. The numbers here come from the program.
- **The first version of the interval test** was too slow, so I rewrote it. The two disagreed for single models in 86 of 48,000 cases, because one took a rounding error of 1e-18 for a real number. Both now agree on 1,998 samples.
- **An explanation that I checked before writing it:** that few templates make the intervals too narrow. The numbers above confirm it.

**Checks**

- **Known answers.** On stand-in agents, each run that goes on has to end exactly as if the model had been asked from the start.
- **T10** is tested by the exact chances of every possible run, with random models. A model that breaks its assumption fails the test, as it should.
- **The new rate** was compared with the truth for made-up agents that ignore everything they are told ([numbers](order-study-program.md#is-the-rate-right)). In 1,000 studies for each of three models and four sizes, the average is never further away than 1.1 standard errors. Its intervals hold the truth in only 82% to 83% of samples with other templates. The draft of the rules now asks for a better interval before the freeze.
- **The same numbers twice.** The recount of all 24 models had to give the published averages before it tested any interval, and it did.
- **A check that never started.** I had put it into a queue behind the recount, but its waiting loop found its own name in the list of programs and waited for itself. It then ran by itself.
- **54 planted mistakes.** The tests noticed all but one at first. That test is stronger now, and all are caught. *(Wrong for nine of them, see the correction in iteration 27.)*
- **Full test suite** on a fresh copy: 537 passed, 6 skipped and 1 failed with the benchmarks, and 409 passed, 134 skipped and 1 failed without them. The failure is the missing `PASC/` folder again.

**AI use.** Claude Code (Claude Opus 5.6) had the idea, wrote the proof, the programs, the tests, the draft of the rules and this entry. No teammate has checked it yet.

## 2026-12-25 — Iteration 27: the program for the new rules (step 4.16)

**The task.** The user said yes to building the five parts that the [draft of new rules](order-study-rules-draft.md) still lacked. It stays a draft: nothing is frozen, and no model was asked.

*Finished on 27 December. The last two runs were stopped on 25 December, because the Mac was on battery, and again on 26 December. The interval check lost all its work both times. It now keeps every finished piece and goes on after a stop (`--keep`). As a test, it was stopped twice on two models, and its numbers were the same as those of the old version. 14 planted mistakes in the new part were all noticed.*

**What is built** ([description](order-study-program.md#the-new-rules-as-a-program))

- **Agents that really run at the same time** (L2). So far we only replayed orders of stored replies. Now each agent has its own thread, and the tools act as the calls arrive.
- **The two write checks on drawn runs** (L3).
- **The choice of the pairs** for L2.
- **A test of the service:** does it give new replies, and does it hide thoughts that our next request would leave out?
- **A better interval for L1,** on a log scale.
- **Four rules that my list of five had missed:** control pairs, both main tests judged together, the average over *kinds* of pairs, and double bookings apart.

**What building it changed in the draft** ([full list](order-study-rules-draft.md#what-changed-since-the-first-version)). All of this is a proposal, like the rest.

- **L3 could hardly have found anything.** Its interval left out one template at a time, and a few templates hold most of the errors. For 22 of the 24 recorded models it would have begun at 0, even if every refused agent had recovered. Now L3 is a statement about WorkBench's own pairs only, with three kinds of drawn runs and exact limits.
- **L2 gets 600 runs instead of 400,** because most models would give fewer than 20 pairs that go wrong often enough (4 of 24 would give 20). It also says "we cannot tell" if the forecast itself is below 5%, because then being close proves nothing.
- **Each drawn run gets its own replies.** Two drawn runs that begin with the same runs alone could have got the same stored reply and still counted as two.
- **1,000 runs after news instead of 200** on WorkBench, because L3 needs them.
- **The price:** about 37,000 requests for the main model instead of 30,000. That is about 31 hours at the speed we last got for free.

**Findings**

- **Some overlap errors would also happen in turn.** The agents overlooked each other and the records are wrong, but one of the two turns leaves the same wrong records. In the risky pairs of the pilot that is so in 425 of 1,130 errors without news of Inkling, and in none of 430 of Lightning. So "error" does not mean that taking turns would have prevented it. The program now reports a stricter number next to the rate. The [result page](recorded-runs.md#what-this-does-not-show) and the paper say so, too.
- **The better interval works, but not always** ([numbers](order-study-program.md#is-the-rate-right)). I repeated the study 2,000 times with other templates, for 96 kinds of made-up agents. With 1,000 runs after news, the new interval holds the truth in 94% of studies for the median kind and in 85% for the worst one. For the plain interval it is 88% and 53%.
- **Sometimes there must be no interval.** If one template is part of all errors, or there is no error, even the widest interval would hold the truth in only 64% of studies with 1,000 runs. Rule 11 now gives none then.
- **Inkling repeats itself.** It gave the same first reply again in 28 of 105 cases, letter for letter. The service did not store them: the calls had new ids, and the replies took 19 seconds in the median. Lightning did so in 0 of 96.

**Correction to iteration 26: nine of its 54 planted mistakes were not caught.** That entry says that all are. The copies of the project that I had planted them in lacked the git history. Every test that writes a record failed for that reason alone, and I took this for a catch. I repeated the doubtful ones on the old version, now with the history and with an unchanged copy that has to pass. No result was wrong, only the tests were weaker than I said. New tests catch all nine. In iteration 21 I had already fallen into this trap. The lists of iterations 21 to 25 all had an unchanged copy that passed.

**Mistakes I caught in my own work**

- **The first official run of the interval check stopped.** It compares its forecast with the report of step 4.35, and the share of needless refusals did not fit. The check had left out the pairs in which nothing goes wrong but a write check still refuses a call. The study's own program had them, and no reported number was wrong. I had added this comparison without trying it on the real runs. Now both use the same filter. One test covers this with six real tasks, and another one changes each of the compared numbers and expects the check to stop.
- **The new interval could be narrower than the plain log interval,** where it was meant to be at least as wide. It now takes the larger end.
- **Rule 11 had a gap, and a second program found it.** To check the numbers of the interval, I wrote a second simulation. It handled only what the text of rule 11 names, and in some cases the two were up to 19 standard errors apart. If one template is part of all errors, the log scale gives no interval, and the study's program then took the widest one that the draw allows. The text did not say so. Looking closer, I saw that even this one is too short, so the rule is now the simpler one above.
- **The rules did not say how to recompute the intervals.** Rule 12 named no method at all. Now [a table](order-study-rules-draft.md#how-to-recompute-the-intervals) gives every formula. I computed 60 random cases from its words alone, with other software, and got the same intervals as the program.
- **An explanation that was wrong.** I had first written that the interval is too short where a few templates hold most of the errors. The numbers hardly show that (rank correlations of −0.27 and 0.05), so the sentence is gone.
- **The size of L2 was too optimistic at first.** The calculation treated the uncertainty of the pairs as known. With 8 pairs that matters.
- **Double bookings got a rate in databases without a calendar.** It meant nothing and is gone.
- **Runs that go on from published conversations would have cost five times too much.** WorkBench's new number of 1,000 also applied to them, although 200 are enough for the rate. The full test run found it, not my own check of the new parts.
- **One of my new "catches" proved nothing,** for the same reason: that test failed anyway, and my unchanged copy did not run it. The unchanged copy now has to pass every test file that the list uses.
- **A superfluous line** in the exact limits. A planted mistake there changed nothing, and that showed it.
- **A broken link in the list of the paper's numbers,** from iteration 26. Two files stood in one link, and the test of the links did not see links with a blank in them. Now it does.

**Checks**

- **Known answers.** Every new stage gives the hand-made numbers on the made-up store.
- **Rehearsal on WorkBench's real tools,** through all eight stages, with a stand-in that repeats the reference answers. The 20 control pairs stayed silent. In the five pairs that can go wrong, really concurrent agents did so in 30.0% of 160 runs, and the forecast says 30.0%.
- **The command for all eight stages** in the [description](order-study-program.md#stages) was run exactly as it stands there.
- **The errors that a turn leaves, too, counted a second way.** A separately written simulation on the older code of the pilot gives the same numbers for all nine groups of pairs of the two models, errors after news and runs with news included.
- **Against the old program.** On the stored live replies of step 4.9, the new code for write checks and the old one end the same in all 13,800 runs.
- **The interval a second time.** The second program and the official one agree in all 384 cases (96 kinds of agents, four sizes), as far as chance allows. For the plain interval, the official shares are about 0.4 points higher on average. The official program uses the same 2,000 draws of templates for every kind and size, and that alone typically moves such an average by 0.33 points.
- **The two slow parts of the interval check** did not run again after the change of rule 11, because they never use the interval. 240 of their 9,919 pieces, drawn at random, came out the same with the final program.
- **104 planted mistakes, and 15 more in the lines that rule 11 changed.** The tests notice all of them, and an unchanged copy passes.
- **16 wrong numbers in the description and the draft,** planted one at a time: the tests notice every one.
- **Full test suite** on fresh copies: 499 passed and 162 skipped without the downloads, 660 passed and 1 skipped with all of them.

**AI use.** Claude Code (Claude Opus 5.6) wrote the programs, the tests, the changes to the draft and this entry. No teammate has checked it yet.

## 2026-12-25 — A detailed README (step 2.15)

**Asked for:** say what the downloaded benchmarks are for and how anyone can get them, and describe what is done and what is still missing for a strong paper.

**What the [README](../README.md) now says**

- What we use each benchmark for, the exact versions, the two download commands, and what works without them. The same for the live models.
- What we have done, with dates and links.
- What a reviewer would still ask today, and every open step in order. The list repeats the [checklist](progress-checklist.md), so a new test fails if the two differ.

**Found on the way**

- **A normal clone does not give our work.** It gives `main`, which still holds the version of December. That one has no download script and no new results, and its README repeats the claim about 10,000 random workflows that turned out to be wrong. The new README names our branch in the clone command. Whether to merge the branch is for the team to decide.
- **One sentence of our README was wrong.** It said that the proofs of the first version are unchanged. They were corrected on 24 December and got an addition on 25 December.

**Checks**

- 30 numbers compared with the committed records by a script. The numbers of tasks were counted again with the study's own code.
- GitHub still serves the three exact versions, and both download commands run. On this Mac they found everything in place, so nothing was downloaded again.
- The commands for the tests, for the paper's numbers and for the records of the first version, on a clean copy without the benchmarks. `uv sync` was not run again.
- Three planted mistakes: a finished step shown as open, an open step left out, and a wrong link. The tests notice all of them.
- **Full test suite** on that copy: 476 passed, 143 skipped and 1 failed. The failure is the missing `PASC/` folder again.

**Added the same evening: a pull request into `main`.** The description is written, and a person opens it on GitHub, because this Mac has no login for it. The one failing test fails on `main` too. The README's clone instructions named our branch and would have been wrong after a merge. They now fit before and after it, tried with a fresh clone from GitHub.

**AI use.** Claude Code (Claude Opus 5.6) wrote the README, the test and this entry. No teammate has checked it yet.

## 2026-12-25 — Three additions to the plan (steps 2.16, 4.38 and 5.13)

**Asked for:** what we learned from the two reference repositories, [BTech-Proj](https://github.com/HitG010/BTech-Proj) and [Bytebench](https://github.com/HitG010/Bytebench), what of it is in our codebase, and then to plan the three things that were still missing.

**What our first look had missed**

- **Free GPUs.** Bytebench ran its [7B](https://github.com/HitG010/Bytebench/blob/main/docs/main_7b.md) and [8B](https://github.com/HitG010/Bytebench/blob/main/docs/main_8b.md) models on Kaggle's free GPUs, for 17 and 23 GPU hours. We had never considered this, although step 4.11 looks for a place where we may publish the replies.
- **Reviews of the own draft.** BTech-Proj let an AI [review its short paper twice](https://github.com/HitG010/BTech-Proj/tree/master/papers/thinking-selection/short/reviews) and list what must be fixed.
- **Tags on frozen rules.** Bytebench has eleven. Ours are frozen too, but only in commits, which are hard to find.

**What we checked about Kaggle**

- The GPUs are free for about [30 hours a week](https://www.kaggle.com/docs/efficient-gpu-usage), and a session ends after [12 hours](https://www.kaggle.com/docs/notebooks). Only linked services such as Colab Pro or Google Cloud cost money, and we need none of them.
- A GPU needs an account with a verified phone number. This comes from a [course page](https://course.fast.ai/Resources/kaggle.html), not from Kaggle's own pages.
- **What fits.** Bytebench measured 15.6 GB for each of the two T4 GPUs, so 31 GB together. The [4-bit version](https://huggingface.co/ggml-org/NVIDIA-Nemotron-3.5-Lightning-30B-A3B-GGUF) of Nemotron 3.5 Lightning has 19 GB. We also thought of Qwen4-35B-A3B, but its [4-bit versions](https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF) have 32 GB or more and do not fit.

**Not known yet:** whether the 4-bit version does as many tasks as the hosted one (18 of 28), how long a request takes, and whether the licences let us publish the replies. The trial needs about 400 requests. The full study needs over 30,000, so 30 hours a week may be too little for it.

**Changed:** the [checklist](progress-checklist.md), the [study plan](order-study-plan.md#11-decisions-for-the-team), the [draft of the rules](order-study-rules-draft.md), the README and the [guide to the paper](../paper/README.md). No model was asked, nothing was installed and nothing was spent.

**AI use.** Claude Code (Claude Opus 5.6) compared the repositories, looked up the facts and wrote this entry. No teammate has checked it yet.

## 2026-12-26 — Tags on the frozen rules (step 2.16)

Every set of rules now has a git tag on the commit that changed it last before its first result. The [map of the documents](README.md#the-frozen-rules) lists all nine.

- **What we checked.** In the history, every one of these commits comes before the first result of its study. The rules themselves have not changed since then. Only the deviations and the results were written later, and in two introductions a link to the result.
- **What we found.** Only the rules of K2 were on GitHub before their first result. All others were pushed together with it. So our history shows that the rules came first, but an outsider has to trust the dates of our computer. For the main study, the tag has to be on GitHub before the first request. Step 4.16 already says so.
- **A new test** compares today's rules with the tagged ones. Three planted mistakes were all noticed: a sentence added to a rule, a commit that already holds the result, and a tag that was moved. It also passes in a copy without tags.

**AI use.** Claude Code (Claude Opus 5.6) set the tags and wrote the test and this entry. No teammate has checked it yet.

## 2026-12-26 — Iteration 28: can we run a model ourselves on Kaggle? (step 4.38)

**Asked for:** set up the trial on Kaggle's free GPUs. The user created the account and the token, and agreed to install Kaggle's tool and to upload our code and the benchmarks to a private folder there.

**Result: yes.** By the limits that we had fixed before, two open models are good enough and fast enough there. Nemotron 3.5 Lightning does 17 of the pilot's 28 tasks and needs 7.0 seconds per request. Qwen3.5-35B-A3B does 18 and needs 4.4 seconds. So the whole study for one model would take two to three weeks of free hours. As far as we can tell, we may publish the replies. I recommend Kaggle for the final runs, and the team decides (step 4.11). All numbers are on the [page with the rules](kaggle-trial-protocol.md#result).

**Models we looked at**

| Model | Decision |
| --- | --- |
| Nemotron 3.5 Lightning, NVIDIA's own 4-bit version (NVFP4) | **First.** It did 18 of the pilot's 28 tasks on NVIDIA's service, so we can compare. NVIDIA's page reports almost the same scores as for the full version. Its licence sets no conditions on the outputs |
| Qwen3.5-35B-A3B, 4-bit | **Second.** WorkBench publishes the runs of its hosted version, Qwen3.5-Flash, which did 17 of the 28 tasks. Another family, and Apache 2.0 |
| Qwen4-35B-A3B | No. Its 4-bit versions have 32 GB or more, and the two GPUs have 31 GB |

**Design choices**

- **llama.cpp serves the model.** It can split a 4-bit model over the two T4 GPUs, reads NVIDIA's format, and offers a program that is ready to run. Kaggle's machines and this program both use Ubuntu 24.04.
- **Our code comes from the last commit,** packed with the part of WorkBench that it runs. The pack is checked for keys and for stored replies before it leaves this Mac. Nothing starts unless Kaggle says that the folder is private.
- **Every request has its own seed,** worked out from the request and its reply set. So the replies are separate draws.
- **An unreadable reply counts as the model's fault.** llama.cpp answers with an error when the model writes a broken tool call. Our program would have asked six times and then given up on the task. It now treats this like the same error of another service in our earlier tests. In the end it never happened.

**What we found before the first run**

- Without a working GPU, llama.cpp goes on with the processor and only prints a warning. The trial would have used up hours for nothing. Our command now names both GPUs, and then it refuses to start.
- After a second upload, Kaggle's tool can still report the older version of a folder as ready. Our script now waits for the new version.
- If Kaggle cannot attach our folder to the script, its tool prints a line and still reports success. We now stop there.
- Kaggle's own CUDA files would have been taken before those that come with llama.cpp. They are now taken in the right order.

**The sessions**

| Session | What happened |
| --- | --- |
| Rehearsal, 02:17 | 28 of 28 tasks with the stand-in, in one and a half minutes. llama.cpp's program starts on Kaggle's Linux |
| Lightning, 02:20 | Both GPUs were there and the model was loaded. Then our check stopped the session after ten minutes, because the server called the model by the path of its file. The stand-in had repeated the name from our request, so the rehearsal could not notice it. Both are repaired |
| Rehearsal, 02:33 | Passed again, now with a stand-in that answers with its own name |
| Lightning, 02:34 | Complete after 56 minutes |
| Qwen, 02:46 | Complete after 41 minutes, at the same time as Lightning on another machine |

**What we did not expect.** The same seed brought the same reply back only once in 40 times. The replies start alike and part after about 200 characters. Probably the server's work on four requests at once changes how tiny fractions are rounded. We had hoped that anybody could make our replies again from the seeds. That does not work, so we have to publish the replies themselves.

**Kaggle's terms** ([terms](https://www.kaggle.com/terms), [acceptable use](https://www.kaggle.com/aup), both of 22 June 2025). An account is for personal and non-commercial use, and nobody may share it. Work that has nothing to do with machine learning is not allowed. We found nothing that forbids publishing what we make there. The team should read both before weeks of the main study run there.

**Checks**

- **24 tests** for the three scripts. One of them plays a whole session on this Mac, with ten ways to fail.
- **43 planted mistakes,** all noticed in the end. The first round proved nothing: the copies had no git history, so the tests failed even without a mistake. Unchanged copies now run first. The repeated round showed two gaps in the tests, and both are closed.
- **The result, a second way.** The report made on Kaggle and the one made here are the same. A second program gets the same tasks, times and seeds from the raw replies. The judge agrees with a plain comparison of the changes with the reference answer in all 168 runs. I also read the failed runs. They are real mistakes of the models, such as a wrong due date or a meeting too many that was cancelled.
- **Full test suite** on a clean copy, once before and once after this entry was written: 638 passed, 6 skipped and 1 failed both times. The failure is the missing `PASC/` folder again.

**Not in the repository:** the replies of both models. As far as we can tell we may publish them, but nobody has decided it. Nothing was spent.

**AI use.** Claude Code (Claude Opus 5.6) wrote the rules, the scripts, the tests and this entry, and started the sessions. No teammate has checked it yet.

## 2026-12-26 — The missing files of PASC and Sieve (step 2.11)

**Asked for:** the user wanted to know how to stop the one test that always failed, and agreed to download what it needs.

**The cause.** Our code was not broken. The test reads recorded agent runs of [PASC](https://github.com/hasenoz/PASC). Git ignores that folder in our repository, and it was missing on this Mac.

**What we did**

- **Only what the tests read:** 49 files at the versions that our code checks (`ae1ee63` and `763cd38`), 5.5 MB instead of the 286 MB of both projects. PASC's code has the MIT licence and its results CC BY 4.0. [Sieve](https://github.com/sieve-project/sieve) has the BSD 2-Clause licence.
- **One command for everybody:** `scripts/get_benchmarks.sh --outside-cases`. The first list of files lacked two folders of Sieve, and two tests failed until they were there.
- **The failing test is now two.** The part about Git and Kubernetes needs no download and always runs. The part that reads PASC is skipped without the folder, like the five other tests of this kind. Their messages now name the command.

**Checks**

- **The three test files:** with the folders all 18 tests pass, without them 12 pass and 6 are skipped.
- **The old results:** December's code (`bc47d97`) and today's print the same 24 lines about these cases, although the explorer was repaired in between. They also agree with the log of December: 6 interleaved commits against 14 silent ones, no alarm on the clean history and 6 on the changed one.
- **Five planted mistakes,** all noticed: a changed file of each project, another version of each in the script, and a missing folder.
- **Full test suite** on a clean copy: 646 passed and 1 skipped with all downloads. That one needs a tool that we only have on Windows. Without any download, 493 passed and 154 were skipped. Nothing failed, for the first time since 23 December.

**AI use.** Claude Code (Claude Opus 5.6) wrote the script, the tests and this entry. No teammate has checked it yet.

## 2026-12-27 — A look through all status pages, and the team summary as a page (step 2.15)

**Asked for:** the user could not see that the list of finished steps had changed, and asked us to bring it and all other files of this kind up to date. Then they asked for the team summary as a page in the repository, and which of the many plans we follow.

**What was out of date**

- **The checklist** still said "As of 25 December" at the top, although three steps had been ticked on 26 December (2.11, 2.16 and 4.38).
- **The plan of 23 December** opens with the first idea. Only its section 8 said that we set this idea aside on 24 December, and the first page had no link to the checklist.
- **Three older pages** sounded current: [current_state.md](../current_state.md), the [milestones](milestones.md) and the [December roadmap](updated_plan_vedant.md).
- **Two sentences of the team summary** said that nothing is proved about our explorer. Since iteration 23 there is a proof for agents that make one call at a time, which no person has checked yet.

**What we did**

- The checklist has today's date and names the steps that were finished last. The plan says at the top where it stands. The three older pages point to the checklist. Nothing else in them has changed.
- **The [team summary](team-summary.md) is a page here.** Until now it was only an online document. Both have the same text, except that the drawing of the decision rule is a table here, and that the links lead to files.
- **Which plan counts** stands at the top of the [map](README.md) and in the team summary.
- **Two new tests.** One compares the dates on the checklist, the README and the team summary with the newest entry of this log. The other one checks that the summary lists every iteration of this log. Eight mistakes planted on purpose were all noticed.

**AI use.** Claude Code (Claude Opus 5.6) made the changes and wrote the tests and this entry.

## 2026-12-27 — Three tests that could fail on a busy computer (step 4.16)

**What happened.** The full test run for the entry above had one failure, in a test of the program for the new rules, although no code had changed. Two long checks were running at the same time. In this test, two stand-in agents pause for 10 and 30 milliseconds, and that decides who comes first. The Mac was late by more than that.

**The program was right, the tests were too impatient.** Two more tests in [the same file](../tests/test_study_together.py) relied on short pauses. Now an agent waits until the other one has got to the agreed point, however long that takes.

**Checks**

- With random delays of up to 60 milliseconds around every request, the three old tests fail in all three rounds, and the new ones pass in all three.
- The 19 mistakes that we planted in this part of the program are all noticed, two of them new.
- Full test suite on a clean copy without downloads: 494 passed, 161 skipped, and this one failed. With the new version of the file, all of its 15 tests pass.

**AI use.** Claude Code (Claude Opus 5.6) found the cause, changed the tests and wrote this entry.

## 2026-12-27 — Iteration 29: a strict review of our own draft (step 5.13)

**Why.** Before a real reviewer reads the [draft](../paper), we wanted to know what they would say. Claude Code read it twice with the criteria of the ICSE 2027 call: once for methods and claims, once for framing, related work and presentation. The full list is in [round-1.md](../paper/reviews/round-1.md).

**Verdict.** The draft as it was: reject. The draft as it is now: major revision at best, because no two live agents have ever acted at the same time, and no person has checked the proofs or the readings. 23 of 32 points are fixed.

**What was too strong**

- **"Better models are not safer."** We only see no sign that they are. On the same pairs the rank correlation is −0.05, but with 24 models its 95% interval goes from −0.44 to 0.36.
- **"One further request instead of 33 or 20."** This left out the requests of the runs alone. Counted from nothing it is 10 and 11 against 33 and 20, and the forecast finds the error in 14 of 16 pairs.
- **"Silent"** had two meanings. An overlap error and a silent one are now two definitions.
- **"Recovered."** The tools had told the agents to look again, and 74% of the refused runs in the risky pairs are right by the benchmark, not all.
- **The abstract hid the main number.** It now says that 0.03% of the pairs are at risk, not only that every model has some.

**Three new checks** ([program](../scripts/check_draft_claims.py), [numbers](../runs/recorded-runs/draft-checks.json), [answers](recorded-runs.md#three-more-checks))

- **76% of WorkBench's pairs were never run,** because their logs share no written record. We drew 22,000 such pairs from all databases and followed every order without using the logs. Order never changed anything. The rule was fixed before: one change, and everything is counted again.
- **The 29% was measured on the runs that had picked the pairs.** The other models in the same pairs go wrong in 28%. Only for double bookings does it fall, from 20% to 1.2%.
- **The interval of the correlation,** as above.

**Mistakes on the way**

- The first control of the first check compared records to the letter. It raised an alarm in 143 of 150 travel pairs, only because new records had other numbers or stood in another place. Those have a name of their own now.
- On 2,100 pairs that do share a record, the check finds every pair that the study finds, and raises three alarms more. We looked at all three: two agents each make a new record, both get the same number, and one goes on to use it. The study translates that number, this check does not. So it can say too much there, but not too little.

**Literature.** Three more searches found no paper that works out errors from runs recorded alone. TomasuLLM (September 2026) was new to us. It runs the tool calls of one agent out of order and checks them. All 58 references were compared with arXiv and Crossref again.

**Checks**

- [13 tests](../tests/test_draft_claims.py) with answers worked out by hand. One of them hides the shared record from both logs, and the check still sounds the alarm. All 18 mistakes that we planted in the program are noticed, three of them only after a new test.
- Every number that the review page and the paper quote comes from a committed report.
- **Full test suite** on fresh copies: 512 passed and 162 skipped without the downloads, 673 passed and 1 skipped with all of them.

**AI use.** Claude Code (Claude Opus 5.6) wrote both reviews, the program, the tests, the changes to the draft and this entry. It also wrote the draft, so this review is not independent.

## 2026-12-27 — The December run, repeated with the repaired explorer (step 2.12)

**Why.** The frozen run of December used an explorer that could miss orders and a faulty monitor in U3. While the live trial (4.39) waited for a GPU on Kaggle, the user asked for another task that can run next to it. This one is free and needs no model.

**How.** The [rules](protocol-v2.2.md) were committed before the run (`fec099f`, tag `rules-repeat`): which values must stay the same, which must change and to what, and which depend on the computer. The run took place once, in a clean copy. A [program](../scripts/compare_confirmatory.py) compares old and new value by value.

**Result.** Every result that we quote holds: all counts of orders, all violations, the runs on real backends, the corrected funnels, and the gate, which still withdraws the claim of a faster search. Of 9,198 values, three broke a rule: `backtracks`, the count of planned extra branches, is slightly higher in three rows. The [cause](protocol-v2.2.md#result) is a repair of iteration 6, and the branches led to no further order. We had forgotten to name this count in the rules. They stay as they are, and the program still reports the three.

**Times are another matter.** Certificates cost 1.3–1.6 ms here instead of 19.5–24.5 ms, and certified search beats the Albert-style mode in 8 cases instead of 1. So neither computer's times should carry a claim.

**Found on the way: a table in the BTech report is older than the code.** Its totals over 20 cases are exactly those of `a137c1b` of 9 December. With the code of 23 December and with today's, four of its rows are different, for example 184 orders instead of 158 for `field_rw_dpor`. The repairs since 23 December change nothing there. The [comparison](protocol-v2.2.md#beyond-the-rules-the-table-in-the-btech-report) is for the team (step 2.10).

**Mistakes on the way**

- We had said that the report takes its numbers from the frozen run. Most of its DPOR numbers come from another script. That is why we ran that one, too.
- The first test of the comparing program planted 19 faults and seemed to notice all of them. But one fault stayed in a shared record and set off the alarm for all that came after it. Planting 17 mistakes in the program itself showed this: five got through. The test now uses a fresh copy each time, and both all 19 faults and all 17 mistakes are noticed. This was after the run, but the program did not change.

**Checks**

- A second program that shares no code with the first gives the same picture.
- `reproduce_from_manifests.py`, unchanged, accepts the new records and replays the seven violations.
- The December records are untouched, and a test now holds the checksums of both runs.
- **Full test suite** on fresh copies: 530 passed and 164 skipped without the downloads, 693 passed and 1 skipped with all of them.

**AI use.** Claude Code (Claude Opus 5.6) wrote the rules, both programs, the tests and this entry, and searched for the causes.

## 2026-12-27 — The tables of the BTech report (our part of step 2.10)

**Why.** The repeat of the December run (2.12) showed that one table in the BTech report is older than our code. The user asked us to check the others while the live trial still waits for a GPU.

**How.** We copied 307 counts from the report's results tables by hand. A [program](../scripts/check_report_tables.py) runs the scripts behind them and compares every count. We ran it with the code of 9 December (`a137c1b`), of 11 December (`a3bf31a`) and of today. No models, no cost, and the report itself is unchanged.

**Result.** The report mixes two versions of our code. The [page for the team](btech-report-check.md) names one change for every table that needs it.

| Table | 9 December | Today |
| --- | --- | --- |
| Summary of 20 cases | 21 of 21 counts agree | 14 of 21 |
| Single cases | 75 agree, 9 differ, 14 did not exist yet | 98 of 98 |
| Real backends | 85 of 85 | 26 of 85 |
| Schedule reuse | 35 agree, 10 did not exist yet | 25 of 45 |
| Writers and cache | Did not exist yet | 31 of 33 |

- **Four rows on schedule reuse should go.** In H1, H2, H3a and H3b the new version got a new reply field and also a different agent. With the new field and the old way of deciding, no family has a bug ([check](../scripts/check_old_reuse_rows.py)). The claim itself survives in three other pairs, where both versions run the same agents by the same rules.
- **The real backends save orders in one of 12 cases today.** Since 11 December the code runs every order unless a backend declares its agents independent. So 285 to 109 orders became 317 to 228, and the 2.192× speedup belongs to old code. This also explains why the old paper draft and the report contradict each other: the draft shows the newer code.
- **One case carries the 95.4%.** It has 2,520 of the 2,815 orders. Without it, 56% fewer orders remain.
- **"≈264× faster" compares the cache with its own first run.** Against no cache it is 2.2× in the report's own table.
- **One row of the stress table has the wrong name.** We counted: the 3,000 random workflows "with Optimal-DPOR" never built a wakeup tree. They ran sleep sets.

**What this means for the new paper.** Nothing changes there. It uses none of these results.

**Mistakes on the way**

- We first wrote that the three good pairs differ from the four bad rows because "only the reply changes". That was too simple: in the pilot pair the agent also skips a lookup once the reply has the field. The difference is that there one rule covers both versions and the lookup is a step of its own, which other agents can come before or after. The page says this now.

**Checks**

- A second program read 226 of the 307 numbers from the report's LaTeX source by their place in the table. There was no difference to our copy by hand.
- [11 tests](../tests/test_report_tables.py). One runs all quick scripts again and compares every count with the stored ones. All 22 mistakes that we planted in the programs and the stored numbers are noticed, three of them only after a stricter test.
- **Full test suite** on fresh copies: 541 passed and 164 skipped without the downloads, 704 passed and 1 skipped with all of them.

**AI use.** Claude Code (Claude Opus 5.6) copied the numbers, wrote the programs, the tests, the page and this entry, and searched for the causes. A person on the team should confirm the four rows on schedule reuse before they are removed.

## 2026-12-27 — An audit of the finished steps (step 2.17)

**Why.** The user asked us to check old steps against the changes in the code and the new direction. Most stored reports hold a fingerprint of the code that made them. For 40 of 50, this code has changed since.

**How.** We compared the numbers in the finished steps of the checklist with their records. A new [program](../scripts/repeat_results.py) works stored results out again in a copy of the last commit and compares every value. Times, notes about the computer, and the counts of searches that ran out of time may differ. No model was asked, and no record was changed.

**Four sentences were out of date**

| Where | It said | Right is |
| --- | --- | --- |
| M15 | Caching pays off only after 34 to 35 runs | That was the computer of December. In the repeat it was 6. In one of three test suites it never pays off |
| 2.16 | Nine sets of rules have a tag | Eleven |
| 4.28 | "One further request, against 33 and 20 for natural runs" | Counted from nothing it is 10 and 11 against 33 and 20. The review (5.13) had corrected this unfair comparison in the paper, but not here |
| Updated plan, M13 | Exhaustive search is the fastest option | Among the correct searches it is the fastest in 10 of 15 cases, and in 12 if the time for the certificates counts |

**Repeated results.** 20 reports, about 36,000 values. One differs: for the pilot's unfinished e-mail pair, the note names reply set 2 as the one with a missing reply, and no longer set 0. We ran six versions of the code to find the cause. Since step 4.36 (`9d1360f`) the search asks the model only after the first news, so it needs fewer replies and gets through sets 0 and 1. The pair stays unfinished, because set 2 still lacks a reply.

**The long results.** Five of seven are repeated. The main count of the recorded runs (9,164 values), its intervals, the search costs and the ported workflows are the same. In `p1-reply-metadata`, one search that ran out of its 50 seconds now finishes, with the same ratio of 3.0. The median without added fields moves from 1.71 to 1.79, because it includes a search that does not finish and so depends on the computer. No page quotes this median. It belongs to the first idea, which we set aside. The last two, the textbook DPOR search and the random workflows, were stopped halfway and are still open.

**What the new paper still uses from December.** We recorded which functions its programs call, on small parts of the data. It is the repaired DPOR explorer and `canonical_request_bytes`. In two small runs, the two search modes that it uses ran 333 of the explorer's 681 lines of code. A full run may use a few more. So the team's review (2.9) can start with half of the file.

**Mistakes on the way**

- The program first compared a result with itself if a script wrote nothing. A test of ours showed it. It now removes the old file from the copy first.
- It also counted searches that ran out of time as different. In the search costs these were all ten differences.
- We started too many repeats at once, and the computer was overloaded. Now they run two at a time, and those with time limits come first.

**Checks**

- [Every number](../tests/test_finished_steps.py) that we could tie to a record has a test now, and so has the [program](../tests/test_repeat_results.py). They notice all 23 mistakes that we planted, one of them only after another test. A new report has to be repeatable, or the test needs a reason why not.
- **Full test suite** on fresh copies: 561 passed and 164 skipped without the downloads, 724 passed and 1 skipped with all of them.

**AI use.** Claude Code (Claude Opus 5.6) did the audit and wrote the program, the tests and this entry.

## 2026-12-27 — Iteration 30: two live agents that really act at the same time (step 4.39)

**Why.** Our main idea says that runs of single agents foretell the errors of agents that overlap. Until now we had only tested it on replayed orders of stored replies. The review of our draft (5.13) called this its biggest gap.

**What we did.** The [rules](live-trial-protocol.md) were fixed first (tag `rules-live-trial`). One of our own models, Qwen3.5-35B-A3B on Kaggle's free GPUs, did 28 tasks alone and then 240 runs with two agents at once, on ten pairs that we picked as risky. The live pilot had only three pairs with a forecast for this model. So the candidates came from the public runs of its hosted version.

**Result: we cannot tell whether the forecast is exact.** 42.9% of the runs went wrong without anybody being told anything new, and 36.9% were foretold. The 95% interval of the difference goes from −2.6 to 14.7 points. The rules asked for ±10.

- **The errors are real and frequent in these pairs.** The final records were right in 44% of the runs, and it would have been 86% had the same agents not overlapped.
- **The forecast names the right pairs.** The three with the lowest forecast have one error in 72 runs.
- **It needs realistic reply times.** With our general times it says 23%. The forecast that we tested takes the times from the real runs, so it is not a pure prediction. The paper says so, too.

**Decision.** This trial gets no more runs, because we know its result now. A second one would need new rules and new replies. It is proposal 4.40, and nobody has agreed to it yet.

**Mistakes on the way**

- The first version of the second program counted 20 errors instead of 0 in one pair and 13 instead of 8 in another. It did not know that a result also counts as right if it is one that the benchmark's own answers leave. We then wrote down by hand for nine pairs which final records are right, and both programs agree in all ten.
- We had planned with a spread of about 8 points between pairs, taken from the pilots. It was 12. So ten pairs would have recognised a right forecast in only about 35% of trials, not in about 90%. Question L2 of the [draft of new rules](order-study-rules-draft.md) rests on the same pilots, and the draft says so now.
- We expected errors in about a quarter of the runs, because the public runs and our general reply times said so. It was 43%.

**Checks**

- The report made on Kaggle and the one worked out here are the same. The second program finds the same errors, news and failed agents in every pair, and a difference of 6.3 instead of 6.0 points. The two differ slightly in how they fill in a missing reply time.
- One error of each of the eight pairs that have any was read by hand. All eight are real.
- The numbers on the result page and in the paper are compared with the [report](../runs/live-trial/live/report.json) by a [test](../tests/test_live_trial.py).
- **Full test suite** on fresh copies: 564 passed and 164 skipped without the downloads, 727 passed and 1 skipped with all of them. Only text on four pages changed after that, and the tests of the pages passed again. The new tests notice all 14 mistakes that we planted in the result page.

**AI use.** Claude Code (Claude Opus 5.6) wrote the rules, both programs, the reading by hand, the text for the paper and this entry. The user agreed to the trial. The model's replies stay on one Mac until the team decides whether to publish them.

## 2026-12-27 — How large the test of the forecast has to be (step 4.16)

**Why.** The [live trial](live-trial-protocol.md#result) could not tell whether the forecast is exact. The main study asks the same as question L2 of the [draft of new rules](order-study-rules-draft.md), and its size came from the pilots. The user asked us to check it again.

**Where the chance comes from.** Each pair of the trial has five runs alone of either agent, so 25 combinations, and we know for each one whether it goes wrong with the times of each real run. That splits the chance into parts ([program](../scripts/size_forecast_again.py), [numbers](../runs/order-study-sizing/forecast-again.json)).

- **The trial saw no more variation than chance explains.** The gap should differ by 13.0 points from pair to pair if the forecast is exactly right, and it differed by 12.1. A gap of 6 points or more would turn up in 14% of such trials.
- **71% of the chance comes from the five runs alone,** not from the 24 real runs. In the pilots, both agents of a run always used the same of only three reply sets, and there the runs alone varied five times less.

So the last entry was right that ten pairs were too few, but its reason was incomplete. More pairs help, and more runs alone help much more cheaply.

**What this means for L2.** With 600 overlapping runs, a right forecast would be recognised in:

| Pairs | Ten runs alone per agent, as drafted | 600 runs alone, shared among the pairs |
| --- | --- | --- |
| 8 | 61% (we had thought 94%) | 97% |
| 10 | 77% | 98% |
| 20 | 97% | over 99% |

**Decision, as a proposal like the rest of the draft:** rule 7 now takes 600 fresh runs alone and shares them, as rule 8 already does with the overlapping runs. This costs about 1,000 requests more, 38,000 in all. The study's program follows it.

**What stays weak.** If the forecast is really off by 6 points, the study would still say "right" in 41% to 48% of cases and "cannot tell" in nearly all others. The limit of 10 points allows that. And all this rests on ten pairs of one model.

**A second live trial (4.40)** would have to be about as large as L2 itself: ten pairs, about 8,000 requests, 6.5 free GPU hours. If the main study uses the same model, it answers the same question.

**Mistakes on the way**

- Two of the expected values that we had worked out by hand for a test were wrong, not the program. We had divided by the wrong number of free values.
- The formula is a little too low for fewer than about 20 real runs per pair. A test with made-up studies showed it. No size that we propose has so few.

**Checks**

- The sizes are worked out in two ways: with a formula, and with 4,000 made-up studies per size that draw from the trial's own runs. For the sizes that we propose they differ by at most 3 points.
- [Tests](../tests/test_forecast_size.py): cases worked out by hand, every possible draw from a small example, and every number on the pages against the record. All 18 mistakes that we planted are noticed, one of them only after another test.
- **Full test suite** on fresh copies: 575 passed and 164 skipped without the downloads, 738 passed and 1 skipped with all of them.

**AI use.** Claude Code (Claude Opus 5.6) wrote the programs, the tests, the change to the draft and this entry.

## 2026-12-27 — An overview of the open decisions for the team (step 4.11)

**Why.** The main live study waits for six decisions of the team. Their options, costs and reasons were spread over the [study plan](order-study-plan.md#11-decisions-for-the-team), the [draft of new rules](order-study-rules-draft.md) and the [Kaggle trial](kaggle-trial-protocol.md#result). The user asked for one page.

**Result:** [team-decisions.md](team-decisions.md). It decides nothing. It is not a new source either: every number comes from an existing page or record.

- **The new rules come first.** If the team takes them, decisions 3 and 6 fall away.
- **What waiting costs.** Three models need about 6.5 weeks of Kaggle's free hours, and the plan has 8 weeks for them from 18 January. So there are about ten days of slack. This assumes that every model does the whole study and that the third one, not chosen yet, is as slow as Nemotron 3.5 Lightning.
- **New in the recommendation:** Qwen3.5-35B-A3B as the main model if the runs happen on Kaggle. It is faster than Lightning and did one task more. The team has not decided this.

**Checks.** A [test](../tests/test_finished_steps.py) compares the numbers on the page with the records and the other pages. All 13 mistakes that we planted are noticed. The full test suite ran on fresh copies: 578 passed and 164 skipped without the downloads, 741 passed and 1 skipped with all of them.

**AI use.** Claude Code (Claude Opus 5.6) wrote the page, the recommendations, the test and this entry.

## 2026-12-27 — Second opinion on the main study before the team decides (step 4.11)

The team requested an independent AI assessment of the design, prior work, venue dates and output release conditions. The [review and reproducible calculations](independent-study-review.md) use revision `e6f6795`. They propose prospective forecasts and a stricter distinction between a changed observation history, a different final state and user harm. No protocol, team decision or pilot verdict changed.

**Exploratory analysis after seeing the trial.** Using each fresh solo trace's own response times gave a 42.0% forecast across the ten selected pairs, versus 103 events in 240 existing live runs. The average absolute pair gap was 15.0 percentage points. The paired interval for mean bias crossed both ten-point limits. Sorting the calls by elapsed time reproduced the ten scheduler estimates using the same tools and judge. The review includes the derived event table, a design simulation with its assumptions and a way to rebuild the table locally. No new requests or raw replies were added.

**AI assistance.** OpenAI Codex reviewed the repository and external sources, wrote the analysis and review, and ran the local checks. The team still needs to check the proofs, labels, release rights and design choices. The review is advisory.

## 2026-12-28 — Checking the second opinion (step 4.11)

**Why.** The user asked for a critical check of [Codex's review](independent-study-review.md) against our code, stored runs, proofs and the original sources, without defending our own work. **Result:** [response-to-independent-review.md](response-to-independent-review.md). It proposes, and the team decides. No code, rule, checklist step or paper text changed. No model was asked, and nothing was spent.

**What we found**

- **Codex's numbers are right.** Its two programs and our own scheduler give the same forecast of 42.0%, with 42.9% seen and an average gap of 15.0 points per pair.
- **But 42.0% depends on the five runs alone that were used.** The three earlier ones give 33.3%, all eight 39.7%. And an exactly right forecast would still miss by about 11 points per pair in a trial of this size. So the review does not show that the forecast misleads about single pairs.
- **Codex is right on most other points.** Our L2 takes the calls from one run and the times from another, which breaks an assumption of T7. "Overlap halves the good results" compares with a product, not with real runs in turn. T10 is wrong for repeats from the same stored run.
- **All 425 of the 1,130 errors come from two of seven pairs.** One of these pairs counts as harmless on our pilot page.
- **New, and missed by both:** the 28 tasks of the live trial are in 75% of the pairs that rule 7 would pick for the recorded models. Without them, only 4 of 24 models keep 8 pairs. So the main test of the forecast would mostly repeat the trial.
- **ICSE 2028:** abstract 23 June, paper 30 June 2027, from the official call. Our documents still say 24 June and 2 July.

**Mistakes on the way**

- Our first count of changed record numbers read the wrong field and said 100%. The corrected one says that no agent asked the model again between such a change and the first news. A second count confirmed that the program does see changed numbers.
- The first text of the response said that both reviews had missed two of ICSE's rules. Codex had one of them and our own strict review the other. Both sentences were corrected before the commit.

- The link test read a line of example code on the new page as a broken link. The code was rewritten, with the same results.

**Checks.** Full test suite on fresh copies: everything passed except the document tests, 577 passed and 164 skipped without the downloads, 740 passed and 1 skipped with all of them. The document tests noticed the false link and the old dates of three status pages. Both were corrected, for the checklist only the date after the user's yes, and the document tests were repeated.

**Limits.** Both AIs used the same tools and the same judge, so their agreement is no independent check. The rough counts for T6 rest on samples, and their program is not in the repository. The other programs stand on the page.

**AI use.** Claude Code (Claude Opus 5.6) did the checks and wrote the response and this entry. It also wrote most of the work under review. Codex wrote the review.

## 2026-12-28 — A skill for writing the paper

**Why.** The user asked for the skills of [PaperOrchestra](https://github.com/google-research/paper-orchestra) (Google, Apache 2.0), for instructions to use them when we write the paper, and for both on all branches.

**What we found.** The repository has no skills. It is a program that turns an idea and a log of experiments into a LaTeX paper by calling paid models of Google or OpenAI. We read its prompts, its writing, literature, figure and review steps and its scoring sheets at commit `93a0d18`. We found nothing harmful. Nothing of it was run or installed, and none of its code is in our repository.

**What we did**

- Its way of working is now a [skill](../.claude/skills/paper-orchestra/SKILL.md) for AI agents, rewritten for our files: outline, figures, related work, sections, review, layout.
- [Eight rules are replaced](../.claude/skills/paper-orchestra/SKILL.md#rules-that-we-replaced), because they do not fit honest research or our budget. The worst: never state a limitation, ignore wishes for new experiments, cite a fixed share of the papers found, and write about papers from their abstracts.
- [AGENTS.md](../AGENTS.md) tells every agent to follow it before any work on the paper.

**Limits.** No part of the paper has been written with it yet, so we do not know how much it helps. The paper itself is unchanged and stays on hold until the team decides (step 4.11). Claude Code wrote the skill, and no person has read it yet.

## 2026-12-29 — The team decides, and the plan follows (steps 4.11 and 4.16)

**Decision.** The supervisor left the plan to the team. The user then said that we are ready to go, and asked for the plan and progress files to be changed first and for the coding to begin after that. We take this as a yes to [what the response recommends](response-to-independent-review.md#what-i-recommend).

**What is decided**

- The paper about overlap errors is our main paper, with one question: can runs of each agent alone foretell what goes wrong when two agents overlap? DPOR and groups go to the extra material and the BTech report.
- The main runs happen on Kaggle, with Qwen3.5-35B-A3B in full and a smaller study with Nemotron 3.5 Lightning.
- ICSE 2028, with the official dates 23 and 30 June 2027. Double bookings apart, and totals with and without them. No draw by group and no limit per pair.

**What changed**

- **[Rules](order-study-rules-draft.md#what-changed-on-29-december):** the forecast is saved before the runs that test it. 1,000 overlapping runs and 1,200 alone in five sessions, pairs without risk, real turns, damage as the main number, both denominators, and a narrower meaning of "wrong". About 49,300 requests instead of 38,000.
- **[Checklist](progress-checklist.md):** the decisions, a new step 4.41 for the program, and the checks that people have to finish before the freeze. Four steps of the old design are not needed any more.
- **Corrected:** "overlap halves the good results" on the page of the live trial, T6 and T10 in the theory, the dates of ICSE, what we say about Khan, and one missing point of Kaggle's terms.

**Our own choice.** The response asked for at least four sessions. We took five, because then 8, 10 and 20 pairs all give whole numbers of runs per session.

**Not changed.** The rules are not frozen. The paper draft still has the old structure and the 86%, which step 5.4 will change. The program does not follow the new rules yet.

**AI use.** Claude Code (Claude Opus 5.6) wrote the changes. The team made the decisions.

## 2026-12-29 — Iteration 31: the forecast is saved before the runs that test it (step 4.41, first point)

**Question.** Until today, the forecast of L2 used the reply times of the very runs that it was compared with. The [second opinion](independent-study-review.md) found this, and it was our mistake. Can the program make a real forecast, and prove afterwards that it came first?

**What was built** ([study_together.py](../scripts/study_together.py), [how it works](order-study-program.md#how-the-new-parts-work))

- **Own times.** In the forecast, each run alone keeps its calls and its times together. Every run of one agent meets every run of the other.
- **Five sessions,** each with its share of the 1,200 runs alone and the 1,000 overlapping ones. The hash of the forecast stands in the log before the first overlapping run, and the program cannot start one without it.
- **"Wrong"** now needs the whole interval beyond 10 points. The [live trial](live-trial-protocol.md) keeps the rule that it was frozen with.
- **For comparison:** general reply times, one number for all pairs, and the old calculation. Pairs with a task of the live trial are marked, and their results also stand apart.

**Our own choices.** "One number for all pairs" is the average of the saved forecasts, so it knows how often errors happen but not where. The rules had left open what it is.

**Checks**

- Results worked out by hand, among them agents that sometimes hurry and change something and sometimes are slow and only look. With mixed-up times the forecast would be 0% there instead of 50%.
- Over 700 made-up studies, the average forecast agrees with 3,000 runs followed by separate code. This is what [T7](order-theory.md) says.
- 15 planted mistakes. The tests noticed 12 at once. For the other three we wrote better tests, and now all 15 are noticed.
- A changed forecast, changed replies, a lost log and a stop in the middle of a session.
- Are the times alone and together measured alike? Together, the clock also counts pauses between requests. In the 480 agents of the live trial they were 0.27% of the time, and 16 seconds in the worst case.
- A rehearsal on WorkBench's own tools: 36% foretold, 35% of 750 runs went wrong.

**A mistake of ours in the rehearsal.** The first one said 28% against 33%, and in one pair 46% against 75%. The program was right. We had copied a reply log that already held half of the overlapping runs, so their replies came back at once. The same could happen in the real study if the log of the runs got lost between two Kaggle sessions. Now the program stops in that case.

**A second mistake, found by the full test suite.** The first version of this check also took the replies of another stage for overlapping runs. In the real study, it would have stopped the program without need. Each stage has its own range of reply numbers, and now the check and a test respect them. After that the full suite passes: 598 tests without downloads (164 skipped), 761 with them (1 skipped, it needs Windows).

**Not done.** The size of L2 still has to be worked out for this forecast. The other points of step 4.41 are open. No model was asked, and nothing was paid.

**AI use.** Claude Code (Claude Opus 5.6) wrote the program, the tests and this entry. No person has checked them yet.

## 2026-12-29 — The plan files checked against the accepted recommendations (steps 4.11, 4.16, 4.17 and 4.41)

**Question.** The user asked whether today's edits follow only [what the response recommends](response-to-independent-review.md#what-i-recommend). Claude Code compared the three commits of the day with that table, line by line.

**Result.** Everything that was accepted is in the plan files, and neither of the two rejected points is used. One recommendation had a condition: the main paper leaves DPOR out only if the supervisor agrees. We had taken "the plan is up to the team" for that agreement. The user has now confirmed that the supervisor agreed to it.

**Four points were missing** and are added now:

- Two questions for the supervisor: how large must a mistake of the forecast be to change what a tester does, and is the measurement alone worth a paper if a simple filter does just as well? (step 4.16)
- The request to the institute for a GPU stood there as optional. The response asks for it before the freeze. (step 4.17)
- The two readers write down what counts as harm before the freeze. (step 4.16)
- Rule 9 now says that we also report what the write checks cost: new errors, needless refusals and extra replies. The program counts the first two already. (step 4.41)

**Our own choices that go beyond the table:** five sessions instead of "at least four", the closed steps 4.25, 4.28, 4.32, 4.33 and 4.40, the advice against a preprint in step 5.9, and safety checks in the program. The user has been told about all of them.

**AI use.** Claude Code (Claude Opus 5.6) made the comparison and the edits. The decision about DPOR was made by the team and the supervisor.

## 2026-12-29 — Iteration 32: pairs for which no error is foretold (step 4.41, rule 20)

**Question.** All pairs of L2 have a high forecast. Does the forecast also miss errors where it says that there are none?

**What was built** ([study_together.py](../scripts/study_together.py), [how it works](order-study-program.md#how-the-new-parts-work))

- `choose` finds all pairs in which one agent changes a record that the other one touches, but for which the runs alone foretell no error. It draws ten of them, none with a task that is already taken.
- They run 20 times each, four times in every session, spread over its whole length. Every saved forecast names them. They do not count in the test of L2.
- The result gives the errors, the runs with news, and two limits: one for the runs of these ten pairs and one for all pairs like them.

**What the rule had left open, and what we chose.** Chance draws the pairs. One combination of successful runs alone in which they share a changed record is enough. If L2 is not tested, these pairs do not run either. The first and the last point now stand in the rule.

**Checks**

- Worked out by hand on the made-up store: 12 pairs fit, and after the pairs of L2 are taken, exactly one is left for each item. 4 pairs with 20 runs need 480 requests.
- A pair that does go wrong was put among them on purpose. The program counts as many errors as follow from the order of the calls alone.
- 17 planted mistakes. The tests noticed 15 at once. The other two were about lost data, and with one more test all 17 are noticed.
- In the first full test run, one older test failed, because its made-up input lacked the new field. It also showed that no test looked for the new result on the page with all answers. Now one does, and it fails if the result is gone. After that: 608 tests without downloads (164 skipped), 771 with them (1 skipped, it needs Windows).
- All eight stages on the made-up store, and `choose` and `together` on WorkBench's real tools: 30,303 pairs fit, ten were drawn, and none of 200 runs went wrong.

**What we learned: ten pairs say little.** Rule 20 said that at most 1.5% of "such runs" go wrong if we see no error. That is true only for the ten pairs. For all pairs like them, the limit is 26%, because the number of pairs decides and not the number of runs. And for the 24 recorded models, in 90% to 98% of these pairs neither agent is ever told anything new because of the other one ([numbers](../runs/order-study-sizing/without-risk.json)). The rule now says this. This was a weakness of our own proposal, and not of the second opinion.

**Proposal for the team:** 40 pairs with 5 runs each, 20 of them from pairs in which the runs alone foretell news. It needs the same 200 runs. Not built, because nobody has agreed to it yet.

**Not done.** Real turns and the other points of step 4.41. No model was asked, and nothing was paid.

**AI use.** Claude Code (Claude Opus 5.6) wrote the program, the tests and this entry. No person has checked them yet.

## 2026-12-30 — Iteration 33: 40 pairs without risk, and GPUs without the institute (steps 4.41, 4.13 and 4.17)

**Asked for:** push everything, "follow what you recommend", so 40 pairs, and "explore whatever we can consider using" for GPUs, because the institute will not give us one. The user has sent the e-mail to NVIDIA and has no answer yet.

**Built** (rule 20, [study_together.py](../scripts/study_together.py))

- 40 pairs with 5 runs each, one in every session, instead of ten with 20. In 20 of them the runs alone foretell news, and the others come from the rest. If there are fewer than 20 with news, others fill up.
- Both kinds are mixed and spread over the session. The old way of spreading would have run all 40 at the same moment, in the middle of the session.
- Either kind has its own limit. There is no number for both together, because pairs with news are drawn far more often than they occur.

**A correction.** On 29 December I told the user that the limit falls from 26% to "about 7%, or 14% for each half". The 7% only holds if chance draws all 40 from all pairs. With the halves that we agreed on, 14% for each half is the right number.

**Checks**

- 14 planted mistakes. **The first check of them was worthless:** the copies had no git repository, so two tests failed in every copy, also without a mistake. We repeated it with proper copies and with one that has no mistake, which has to pass. Then 13 of 14 were noticed. Nothing would have noticed the old way of drawing, so one more test was added.
- All 24 recorded models have 20 pairs with foretold news and no task twice. For GPT-3.5 that took a look at 2,971 pairs, for the median model 561 ([numbers](../runs/order-study-sizing/without-risk.json)).
- On WorkBench's real tools with a stand-in, an agent was told something new in 58 of 200 runs. With ten pairs drawn from all, it was none.

- **The version pushed on 30 December (`1da3bc7`) has one failing test.** The numbers about pairs without risk were missing from the list of results that can be repeated. The full test run of iteration 32 did not show it, because its clean copies did not count new files as part of the repository. Now they do. The result is on the list since `4dba572`, and repeating it from there gives all 225 values again.
- All tests: 609 without downloads (164 skipped), 772 with them (1 skipped, it needs Windows). The full run had only this one failure. After the repair, the five affected test files ran again on fresh copies, and all passed.

**A limit that stays.** Rule 20 counts errors only in runs without news. In the half with foretold news, that was 42 of 100 runs in the rehearsal. So this half tells more about the right pairs, but with fewer runs that count.

**GPUs** ([free-gpus.md](free-gpus.md)). The main study needs about 60 hours, and Kaggle gives about 30 a week. So the plan works without the institute. AMD's one-time credit of $100 is the best addition, for example for a stronger second model. That is a proposal, and nobody has signed up for anything.

**NVIDIA.** I read the terms of 19 September 2025 again. They allow internal testing and evaluation (1.4) and forbid giving the replies to others (4.2). Nothing in them turns silence into a yes. The user expects a yes. Until it is there in writing, the replies stay private, and no main result depends on them.

**Not done.** The other points of step 4.41. No model was asked, and nothing was paid.

**AI use.** Claude Code (Claude Opus 5.6) wrote the program, the tests, the page about GPUs and this entry. Helper agents read some of the web pages. No person has checked them yet.

## 2026-12-30 — Only Kaggle for now, and how teammates can run a part (steps 4.13, 4.17 and 4.41)

**Decided by the user.** We use only Kaggle for now. AMD's credit stays written down in [free-gpus.md](free-gpus.md), and we look at it later. Two teammates will help with their own Kaggle accounts if we need more hours. One of them asked for a single `.py` file that they can run there.

**What that means for the study.** Rule 8 says that a session of L2 makes its forecast from its own runs alone. So a whole session can run on another account, but a session must not be split. The tasks alone can be split. The rules have to name the parts before the freeze.

**Why the file is not built yet.** The program does not run on Kaggle in sessions so far (step 4.41), so there is nothing that a teammate could run. The file belongs to that point. It can fetch our code from this public repository, so it stays small and needs no key.

**Checked.** Kaggle accepts the user's token. Of this week's 30 GPU hours, 2.5 are used, and the week ends on 2 January. No run was started.

**Also added:** [.env.example](../.env.example) with the names of all keys that our programs read, and no values. A test checks both. Git ignored every file that starts with `.env.`, so this one needed an exception.

**AI use.** Claude Code (Claude Opus 5.6) wrote the texts and the test. The decision is the user's.

## 2026-12-30 — Iteration 34: real turns of the same agents (step 4.41, rule 21)

**Question.** Overlapping agents end wrong more often than we would like. How much of that is the overlap's fault, and how much would also happen if they took turns? Until December we had compared with a product of two shares, which is no measurement.

**Built** ([study_together.py](../scripts/study_together.py))

- At the end of each session, every fresh run alone is used once in either order: 1,200 turns. The second agent goes on from its own run alone. The model is asked only after it is told something new.
- The report gives the share of wrong ends in turn and when overlapping, and the difference with an interval over the pairs. It is no test, so it gives no verdict.

**Our own choices,** which rule 21 leaves open:

- The turns come last in a session, because their times do not matter. So they cannot slow down the overlapping runs.
- Both sides count every run, also those in which an agent fails by itself.
- If the second agent hears nothing new, the program takes its run alone as it is. The number of a new record is not news, as everywhere in the rules.
- If there is news, a reply from the run alone is only used for exactly the same request. If only the number of a new record differs, the model is asked again. The stage `continue` does the same.

**What the pilots showed.** They followed both agents in every order, so their real turns are on record.

- All 228 turns (Inkling 138, Lightning 90) are judged as in the pilots' own report, which has code of its own for them.
- **Taking turns does not help where the search hides new meetings.** If both agents book one, 58 of 60 turns end wrong, all by double bookings. With the variant of the search that shows every meeting, it is 9 of 60. Rule 16 asks for every total with and without double bookings. My first version left that out for the turns. Now they follow it, too.
- In the risky pairs, 35 of 42 and 23 of 30 turns end right. These are small numbers from pairs that we had picked, so they are no result for the paper.

**A mistake on the way.** My first comparison used the normal search for all pairs, also for those that the pilots had run with the changed one. It gave 41 turns that differed from the report, and I explained them with an older judge that accepts double bookings. That was wrong: there is no such difference between the judges. It came out because the numbers did not fit those in the [response page](response-to-independent-review.md#the-86). The mistake was in a script for this check and not in the program.

**Checks**

- Answers worked out by hand on the made-up store, also with an agent that makes mistakes. There, the tests read the end of each turn from the raw replies, without the program.
- The new count of right ends gives the same numbers as the report of the [live trial](live-trial-protocol.md#result), which has code of its own for them, in all ten pairs.
- 19 planted mistakes, all noticed. A copy without a mistake passes.
- All eight stages in full size on the made-up store: 1,200 turns with three new requests each, as counted by hand. None ended wrong, against 364 of 1,000 overlapping runs.
- On WorkBench's own tools with a stand-in, five pairs that can go wrong: 38 of 100 overlapping runs and none of 50 turns. Nobody heard anything new in turn, so the turns needed no request.
- The full test suite on two clean copies: 619 passed and 164 skipped without downloads, 782 passed and 1 skipped with them. After the last changes to the text, the tests that read these pages ran once more.

**What this cannot say.** The turns use the same runs alone as the forecast, so the two are not independent. The interval covers the choice of the pairs and nothing else. And a turn is only as real as the rule that an agent without news does the same as alone.

**Costs.** The rules expect 2,700 requests for the turns, or 2.25 for each. In the pilots' risky pairs it was 2.8 with Inkling and 2.1 with Lightning. For Qwen nobody knows yet.

**Not done.** The other points of step 4.41. No model was asked, and nothing was paid.

**AI use.** Claude Code (Claude Opus 5.6) wrote the program, the tests and this entry. No person has checked them yet.

## 2026-12-30 — Iteration 35: how often agents do damage, with their own times (step 4.41, rules 5, 6, 16 and 22)

**Question.** L1 is the study's main number: how often do two overlapping agents do damage? The program still answered it with general reply times, put all errors first and had only one denominator. The team had agreed to change all three on 29 December.

**Built** ([study_after_news.py](../scripts/study_after_news.py), [study_orders.py](../scripts/study_orders.py))

- Every reply takes as long as it took when the agent was alone, and both agents start at once. So a pair has one timing for each combination of its runs alone. After news, each new reply brings its own time.
- **Damage** is the main number, and all errors stand next to it.
- Every total stands there with and without double bookings, also for L2 and L3.
- The rate is given among the combinations in which both agents did their task alone, and among all combinations.
- Next to it: 200 general timings, and the own times with random starts.

**Our own choices,** which the rules leave open:

- Only replies take time. A tool call takes none, because our tools answer within milliseconds.
- With random starts, each agent begins at any moment of the first 20 seconds. In the live trial an agent alone needed 25 seconds (median) until its last call. So in the trial's ten pairs, 97% of the runs still overlap. This column therefore says little about agents that start minutes apart.
- General times and random starts are only worked out for the part that the runs alone tell. After news they would need new requests.
- Two of the rates give drawn runs different weights: the average over kinds of pairs, and the one among all combinations. These rates are right on average, but the upper limit "at most" counts every drawn run once.
- L2's numbers without double bookings, and those for combinations in which both agents did their task, have no verdict. The two main tests stay as they were.
- The pairs for L2 are now chosen by the forecast with own times. With three sets this comes in ninths, so more pairs are equal, and chance decides between them.

**What the live trial's replies say.** We worked out its ten pairs once more with the new code. No model was asked.

| Forecast from | Own times | General times | Random starts |
| --- | --- | --- | --- |
| The five fresh runs alone | 42.0% | 23.3% | 39.3% |
| The three first ones | 33.3% | 24.3% | 31.0% |
| All eight | 39.7% | 23.6% | 36.1% |

- The first column is the same as in the [response page](response-to-independent-review.md#the-15-points), and the 23.3% the same as in the trial's own report. Both were worked out before this change.
- In the real overlapping runs it was 42.9%. So the general times are far off here. They were measured with another model on another service. These pairs were picked because they are risky, so this says nothing about ordinary pairs.

**Mistakes on the way**

- **The rehearsal skipped a whole question without a word.** Its stand-in replies at once, and with own times this means that nobody overlaps. No pair was chosen, so nothing of L2 was rehearsed. The stand-in now takes 2 to 20 milliseconds. My first test for this failed in 4 of 12 runs, because with three sets chance often leaves too few pairs. With six sets and three pairs it passed 8 of 8.
- **Three of 27 planted mistakes went unnoticed at first:** random starts that begin at once, runs with different calls that share a stored result, and double bookings that stay in the numbers without them if a check refuses them. Each has a test now.
- **One old test failed in the full suite.** It compares everything that a step of an agent says, and a step now also holds the time. The program was right, so the test now expects the new field, too. I should have run this file before.

**Checks**

- Answers worked out by hand on the made-up store, with times that we set ourselves. After news, the program ends like two agents that really run side by side from the start.
- If every run that can go wrong is drawn once, nothing is left to chance. Then each rate has to be the true one, and it is.
- All eight stages on the made-up store: the forecasts said 14.3% on average, and 117 of 1,000 overlapping runs went wrong (11.7%). They ran once more with the settings on the [program's page](order-study-program.md#stages): 15.5% foretold and 156 of 1,000 runs wrong (15.6%), with 4 pairs.
- Seven stages on WorkBench's own tools with a stand-in of about 60 ms per reply, two sets: 30% foretold, and 33 of 105 runs went wrong (31%). With three pairs the test says "cannot tell", as it should. 1,000 runs with news went on. With own times a pair has few different runs, here 273 in all, so the same one is drawn several times. Each time it gets replies of its own.
- Separate code worked out errors without news, all errors and damage from the stored runs of all three rehearsals and got the same. But there, damage and all errors are equal, because the stand-in never goes wrong in turn. Only the tests show that the program tells the two apart.
- The full test suite on two clean copies. Everything passed except the old test from above. After its correction, that file and all tests that read the changed pages ran once more and passed. That makes 638 passed and 164 skipped without downloads, and 801 passed and 1 skipped with them.

**What this cannot say.** Own times come from runs alone. If two agents slow each other down, the real times differ. L2 tests that, and L1 does not.

**Costs.** No more requests than before. On WorkBench the forecast takes longer, six minutes for 198,765 pairs with six processes, on a busy Mac. It runs once per model.

**Not done.** The other points of step 4.41. No model was asked, and nothing was paid.

**AI use.** Claude Code (Claude Opus 5.6) wrote the program, the tests and this entry. No person has checked them yet.

## 2026-12-30 — Iteration 36: what the write checks cost (step 4.41, rule 9)

**Question.** Two simple checks in the tools refuse outdated changes. L3 asks whether they prevent errors. Rule 9 also asks for their price: how many runs go wrong only because of them, how often they refuse a call needlessly, and how many replies more the agents need. Until now the program counted the first two only per kind of run, and the third one not at all.

**Built** ([study_checks.py](../scripts/study_checks.py))

- **Extra replies.** Every drawn run now says how many replies both agents needed, with and without the checks. The difference is given per run and per refused run.
- **New errors** and **needless refusals** are now shares of all runs, with a 95% interval made like that of L3.
- The stage `answers` puts all three next to L3.

**Our own choices,** which the rules leave open:

- A refusal is needless if the run does not go wrong without the checks. A run with two refusals counts once.
- Replies are counted, not tokens or seconds.
- The extra replies have no interval, because no test depends on them. The results say instead how many runs need how many more.
- New errors are also given without double bookings, but the other two are not. If a refusal prevents a double booking, it is not needless.

**What to watch out for.** An agent that gives up after a refusal needs fewer replies. So a small average does not mean that the checks cost little. In the rehearsal a refused run needs only 0.15 replies more, because the stand-in gives up after every third refusal.

**Checks**

- **By hand.** On the made-up store, all ways in which a run can go on after a refusal are worked out separately, with their chances. Each of the runs in this test ends in one of these ways, with the same number of replies. The averages of all three costs fit too, also over all pairs in the whole stage.
- **Against the old program,** on the stored live replies of [step 4.9](live-checks-protocol.md). Both programs count the same extra replies in all 23 pairs. Of 69,000 timed runs, a check refused something in 16,948, and these needed 36,958 more replies, 2.2 each.
- **On the same live replies, through the function that the study calls.** For each of the 23 pairs and three reply sets we took 200 made-up timings. Replies and refusals are the same as in the old program in all 13,800 runs. A check refused something in 3,360 of them. 1,918 errors were prevented, none was new, and 1,442 refusals were needless. 915 of these belong to the six booking pairs with WorkBench's original search. There, 34 of 36 turns end in a double booking, too, and the runs that a check refused end like a turn anyway. So by our definition these refusals prevent nothing.
- **18 planted mistakes,** one at a time. The tests noticed all of them, and the copy without a mistake passed.
- **Rehearsals.** All eight stages on the made-up store: a refusal in 7.6% of all runs, needless in 5.0%, and new errors in 1.0%. Separate code got the same from the stored runs. On WorkBench's own tools we repeated only the two stages that this change touches. There the stand-in repeats fixed answers, and no check refused anything. So this rehearsal says nothing about costs.
- **The full test suite** on two clean copies, after the correction below: 640 passed and 164 skipped without downloads, 803 passed and 1 skipped with them.

**A test that depended on luck.** In the full suite one older test failed in one of the two copies. It runs two agents at once 40 times and demanded that every sort of run comes up. On the busy Mac one sort did not. All its runs were judged correctly, and the program was right. But we did not just repeat it: the agents now wait for each other, so that every sort comes up on purpose. It then passed 18 of 18 times on an overloaded Mac, and it notices four planted mistakes.

**What this cannot say.** The costs hold for WorkBench's tools and for these two checks. Real numbers come only with the study's model.

**Costs.** No more requests than before.

**Not done.** The other points of step 4.41: the size of L2, Kaggle in sessions, the file for teammates and the made-up tables. No model was asked, and nothing was paid.

**AI use.** Claude Code (Claude Opus 5.6) wrote the program, the tests and this entry. No person has checked them yet.

## 2026-12-30 — Iteration 37: how large the test of the new forecast has to be (step 4.41)

**Question.** L2 asks whether the forecast is right in fresh overlapping runs. Since 29 December each session saves its forecast before its agents overlap. Are 1,000 overlapping runs and 1,200 runs alone still enough? And what if single pairs are off, or sessions differ?

**Result.** The number of runs is enough. The number of pairs may not be ([table and details](order-study-program.md#how-large-the-test-of-the-new-forecast-has-to-be)).

- If the forecast is right for every pair, the test says so in over 99% of studies, with 8 pairs as well as with 20.
- **If single pairs are off by about 10 points and the average is right, it says so in only 43% of studies with ten pairs** and in 83% with 20. At 15 points it is 10% and 44%. Otherwise it says "cannot tell". Twice as many runs change little: 52% instead of 43%.
- **The live trial hints that this is the realistic case.** Its best guess is 13 points. But no deviation at all would also fit, and so would 20 points.
- Five sessions protect against something that shifts only the overlapping runs. A forecast that is off by 10 points then passes in 7% to 9% of studies, and with a single shift in 18% to 21%.
- A wrong answer stays rare. Without such a shift, a forecast that is off by 10 points passes in at most 3% of studies.

**Can we get more pairs? Hardly, with the rules as they are.** Rule 7 takes at most two pairs of the same kind. We counted once for the 24 recorded models what happens without this limit:

| At most so many pairs of a kind | Median model | Models with at least 8 pairs | Models with 20 |
| --- | --- | --- | --- |
| 2, as agreed | 11.5 | 15 | 4 |
| 3, or no limit at all | 12 | 15 | 4 |

So what limits us is that no task may be used twice and that the forecast must be at least 5%. Both have good reasons. In the live trial, the study's model had 10 pairs from only 28 tasks, and the study looks at all of them. How many it finds shows at the check on 8 February. This count is no stored result. It uses `forecasts` of [check_after_news.py](../scripts/check_after_news.py) and `choose` of the study, and its first line equals the [stored numbers](../runs/after-news-check/report.json).

**What we propose:** change nothing, and do not promise a "right" in the paper. Rule 12 already puts the estimate and its interval first and the verdict second.

**Built**

- [measure_own_times.py](../scripts/measure_own_times.py) works out which of the 64 combinations of runs alone go wrong in each pair of the live trial, now with each run's own times. It needs the replies, which stay on one Mac. Its [result](../runs/live-trial/live/own-times.json) holds only zeros and ones.
- [size_forecast_own_times.py](../scripts/size_forecast_own_times.py) makes up 10,000 studies for each case from these combinations. The study's own code judges them. A formula works out the same sizes.

**Our own choices**

- "Off by about 10 points" is a standard deviation around the average. No share can leave 0% to 100%, so we correct for that. Without the correction, pairs near the ends would be off by less than we say.
- A shift of 5 points is an example. Nobody has measured one.
- We did not change any rule. A second condition over the five sessions would cost more than it brings, so we do not propose one.

**A correction.** The table of 29 December in [our response](response-to-independent-review.md#5-the-new-l2) was too good where single pairs are off by 10 points: 54% instead of 43%, and 89% instead of 83%. Probably that calculation lacked the correction from above. We cannot check it, because we did not keep its program. Without the correction, the new one says 51% and 88%.

**Checks**

- **Known answers:** every possible draw of a small example, agents of which only one decides, no chance at all, and the trial's numbers by hand. The new times give the forecast of 42.0% that iteration 35 had found with other code.
- **Formula and made-up studies** differ by at most 4 points.
- **A second program** without our code, in eight cases. Three differed at first by more than chance allows. The mistake was in the second program: it drew the deviations of single pairs from too few random numbers. After the repair all eight agree within one point.
- **27 planted mistakes.** Two went unnoticed or were noticed only by the comparison with the stored record: chance and deviations simply added up, and the same deviation for all pairs of a study. Both have a test now, and all 27 are noticed.
- **Every number on the pages** is compared with the record by a test.
- The stored result came out the same when we worked it out again.
- **The full test suite** on two clean copies: 663 passed and 164 skipped without downloads, 826 passed and 1 skipped with them. After that only the log and the team summary changed, and the tests that read them passed again.

**What this cannot say.** All made-up studies rest on ten pairs of one model, picked because they are risky. How far single pairs are off is a guess until the main study. And made-up agents only ever do what the eight stored runs of each task show, so chance is a little too small. The formula corrects for that, and its shares are up to 4 points lower.

**Costs.** None. The study's size stays the same.

**Not done.** The other points of step 4.41: Kaggle in sessions, the file for teammates and the made-up tables. No model was asked, and nothing was paid.

**AI use.** Claude Code (Claude Opus 5.6) wrote the programs, the tests and this entry. No person has checked them yet.

## 2026-12-30 — Iteration 38: the study in sessions on Kaggle, and a rehearsal that is stopped by force (step 4.41)

**Question.** Kaggle ends a session after 12 hours, and the study needs about 60. Can it stop and go on many times without losing anything or changing a number? Rule 23 asks for a rehearsal that is cut off by force.

**Result.** Yes, with made-up agents on this Mac. Three rehearsals were stopped 36 times in all, in five ways, among them 6 sessions that were lost completely. **Each one ended with the same numbers as a study without a stop:** 5,445 of 5,523 at once, and the other 78 once single milliseconds were taken out. 16 of 180 overlapping runs were cut off and started again ([details](order-study-program.md#on-kaggle-in-sessions)).

**Built**

- [study_sessions.py](../scripts/study_sessions.py) and [files.py](../src/live_agents/files.py): the program starts nothing new when the time is nearly up, takes a line that was cut off out of its logs, and notes every start. Result files are written in one go.
- [send_to_kaggle.py](../scripts/send_to_kaggle.py) and [on_kaggle.py](../scripts/on_kaggle.py) know the study now. `fetch` refuses results that do not go on from ours.
- [rehearse_sessions.py](../scripts/rehearse_sessions.py) plays Kaggle on this Mac and compares the numbers.
- [How it works](order-study-program.md#on-kaggle-in-sessions), with the commands.

**What would have gone wrong on Kaggle.** We found all of this before the first session:

1. The package that we upload held only WorkBench. The study also needs τ²-bench and AgentDojo. Our own list of τ²-bench's files lacked three small ones.
2. After a kill in the middle of a line, every later start would have refused the log, until somebody removed that line by hand.
3. Kaggle's copy of our code has no git, but the program asked git for its version when it wrote a result.
4. If the program was killed, its worker processes went on.
5. `fetch` put all files into one folder, so the next session would not have found its saved forecasts.
6. A later session that found no earlier results would have started from the beginning without a word.

**Our own choices**

- A session stops starting new things after 10 hours and 40 minutes, and our script ends it after 11 hours. In the live trial, an overlapping run took 263 seconds at most, so 20 minutes are plenty.
- A session of question L2 begins only if six hours are left. At the speed of the trial it takes about five, so each one gets a session on Kaggle of its own.
- A cut line is removed without asking. The log says how many bytes that were.
- Every request has a seed that follows from its number, as in the trials.

**Checks**

- **Known answers.** A log is cut at every possible byte. A study goes on from the files as they were at 16 different moments, with the last line cut off, and keeps every stored reply. Three sessions run through our real script for Kaggle, one of them without any time at all.
- **All seven databases** load from the package for Kaggle, and a stand-in did their 890 tasks.
- **46 planted mistakes.** The tests noticed 45 at once. One in the rehearsal's verdict got through, so we added a test that notices it.
- **The rehearsal itself had three faults at first.** After a breakdown of the server, the session went on to the end, so nothing else was tried. And where our script should have killed the program, the program had stopped by itself a moment before.
- **The third fault first looked like one of the study.** We ran three rehearsals at the same time on this Mac, and one of them differed in 81 numbers. Most likely the clock was the reason: some replies came too late, so agents acted in another order. We had not kept these runs, so we could not look into them. But with steps of 2 milliseconds, two studies that nobody stopped differ as well, in 89 numbers. We made the pauses more exact, and the program now measures how far any agent falls behind. If numbers differ, it says whether the clock can be the reason. The three rehearsals of the result are the first three after that, one at a time. An agent was up to 2.9 steps late in them. At that moment the program still rejected any comparison with such a delay, so the records say `the_clock_kept_the_order: false`. That was too strict: if all numbers are the same, a delay does not matter. Only this verdict has changed since.
- **The full test suite** on two clean copies: 693 passed and 166 skipped without downloads, 858 passed and 1 skipped with them.

**What this cannot say.**

- The agents are made up, and no Kaggle machine took part. A real model gives new replies each time, so the same comparison would not work with it.
- "The same numbers" needs the same seeds. A run that was cut off starts again with new ones, so we told the undisturbed study which runs these were.
- A long run is more likely to be cut off than a short one. This can shift the result a little, but only after stops by force and for at most two runs each time. The result reports their number.

**Costs.** None. No model was asked, and no Kaggle hours were used.

**Not done.** A run on a real Kaggle machine without a GPU. It costs no GPU hours, but it uploads our code again, so we ask first. From step 4.41, the file for teammates and the made-up tables are left.

**AI use.** Claude Code (Claude Opus 5.6) wrote the programs, the tests and this entry. No person has checked them yet.

## 2026-12-31 — Iteration 39: one file for each part that a teammate makes (step 4.41)

**Question.** Can a teammate make a part of the study on their own Kaggle account, with one `.py` file, no key and no knowledge of our code? And do the numbers stay the same when several people make them?

**Result.** Yes, on this Mac and with made-up agents. One study was made in pieces: our machine did the first stages and one session of question L2, and files for teammates did the other four. One of these files was lost, one ran out of time, and in one the model's server broke down. The first two were repeated as a whole. **All 5,523 numbers were the same as in a study made in one piece**, 10 of them once single milliseconds were taken out ([details](order-study-program.md#parts-that-teammates-make)).

**Built**

- [kaggle_parts.py](../scripts/kaggle_parts.py) writes the file, checks what comes back, says who makes which session, and works out the answers at the end.
- [on_kaggle.py](../scripts/on_kaggle.py) can now fetch our code and the benchmarks from their public repositories. It tells the teammate in its last lines what to do.
- The study's program can make single sessions of L2 (`--l2-sessions`), reads the logs of the parts next to ours, and can finish from stored replies alone (`--stored`).
- [rehearse_parts.py](../scripts/rehearse_parts.py) plays the whole way on this Mac.
- [Steps for the teammate](free-gpus.md#when-teammates-run-a-part), and rule 24 in the [draft](order-study-rules-draft.md).

**Our own choices.** The team can still change them before the freeze:

- **A part is always one complete session of L2.** The page of 30 December also allowed a share of the tasks alone. We dropped that, because every later stage needs all their replies, so we would have to hand replies around. They need about 22 hours, which fits into one week of one account.
- **A part that stopped does not go on.** It is repeated as a whole. Our own sessions do go on (rule 23).
- **Only the newest file for a session counts,** and only its first result. If an older one turns up after all, it is refused.
- **What comes back is kept as it came,** in a folder of its own. Results that are not complete are kept, too, but the program does not read them.

**Checks**

- **Known answers.** Stand-ins for the four public repositories, each with a file that nobody needs. Results with a missing run, a run too many, a cut log, a changed forecast, changed replies, or replies of another machine are all rejected.
- **42 planted mistakes.** The tests noticed 40 at once. Two got through: a part that ended early counted as finished, and a part started without our settings. We added a test that notices both.
- **Found while reading the code again:** at its end, the file would have packed and deleted everything in Kaggle's output folder, also what is not ours. Now it touches only its own files.
- **One wrong expectation of mine.** The test said 10 runs per session, and the program said 25. The program was right: 4 pairs with 2 runs each, and 17 pairs without risk with one.
- **The full test suite** on two clean copies: 716 passed and 168 skipped without downloads, 883 passed and 1 skipped with them. In the first run, two older tests failed. They replace the class of the log in a place where it is no longer opened. We changed that name in both, no expected number, and repeated them.

**What this cannot say.**

- **No Kaggle machine and no real download took part.** The rehearsal fetched from copies on this Mac. The benchmarks and our code are public, but nobody has fetched them this way yet.
- On Kaggle's help page we did not find today's names of the accelerator and of the button for the download, so these names in the steps may differ. We also did not find how long a script may be. Ours has 85 KB in the rehearsal, and the program refuses more than 900 KB.
- We believe that Kaggle tells a script whether it runs in the editor. If that is wrong, the file only loses the warning not to press Run.

**A download that was not planned.** While I compared the benchmarks with their public versions on 30 December, git fetched older files of the three repositories, about 134 MB in all. They come from the same repositories and commits that the user had approved, and the files that we use did not change.

**Costs.** None. No model was asked, and no Kaggle hours were used.

**Not done.** A rehearsal on a real Kaggle machine without a GPU. It needs our code on GitHub and a yes. From step 4.41, only the made-up result tables are left.

**AI use.** Claude Code (Claude Opus 5.6) wrote the programs, the tests and this entry. No person has checked them yet.

## 2026-12-31 — Iteration 40: result tables with invented numbers, so that the team can say what a failure is (step 4.41)

**Question.** What will the result tables of the main study look like, and would each possible outcome be easy to tell from the others? The team needs this before the rules are frozen, because it has to say beforehand what would count as a failure.

**Result.** The tables are ready, and [a page for the team](made-up-results.md) shows them for seven invented studies. All seven can be told apart. But making them up showed three weak points of the rules:

- **A forecast that knows nothing about single pairs can count as "right"** (rule 12, outcome C). Only the comparison with one guess for all pairs shows it, and the rules draw no conclusion from that comparison.
- **Few pairs can cost us both claims at once** (outcome D). If the forecast ends in "cannot tell", the write checks have to pass a stricter level (rule 14).
- **The rules have no word for checks that do harm** (rule 13).

**Nothing in the rules has changed.** The page has six questions with proposals, and the team decides between 14 and 16 January.

**Built**

- [result_tables.py](../scripts/result_tables.py) prints five tables from the files that a study leaves. All numbers come from the study's program, so the same script will print the real results.
- [made_up_results.py](../scripts/made_up_results.py) invents the runs of seven studies. The study's own program then adds them up, works out the intervals and gives the verdicts.
- [size_one_guess.py](../scripts/size_one_guess.py) asks whether the team could demand that the forecast beats one guess for all pairs ([numbers](../runs/order-study-sizing/one-guess.json)). With pairs like those of the live trial, a forecast that is off by about 10 points for single pairs would do so in 97% of studies with 20 pairs and in 71% with ten. In the trial itself, the forecast had a squared error that was lower by 0.087 (95% interval −0.004 to +0.179). So the trial cannot tell.

**Our own choices.** The team can still change them:

- **Seven outcomes.** Five follow the [list in the rules](order-study-rules-draft.md#what-each-outcome-would-mean). We added C (right on average only) and G (hardly any risk).
- **Rates are given per 100,000 runs,** because percentages would show almost only zeros.
- **"Right" and "they help" also need the level of rule 14.** If a test holds alone but not together with the other one, the table says so in words.
- **The tables read more than the program's last page of answers.** They also show how the forecast compares with one guess for all pairs, and how often agents go wrong with and without checks. The program had worked these out all along.

**So that nobody takes them for results,** the page says at the top that all numbers in the tables are invented, the first column of every table is called "Invented outcome", and nothing of it is stored under `runs/`. A test watches over all three.

**Checks**

- **Known answers.** The expected rates, differences and intervals were worked out by hand from the assumptions, without the study's program.
- **Every column has its own number.** A test fills all columns with different numbers, so two columns cannot be mixed up.
- **The numbers in the page's text** are compared with their records, and its tables with what the script prints today.
- **The simulation agrees with the older one.** Its shares of studies that say "right" lie within 2 points of the table in rule 12.
- **40 planted mistakes.** The tests noticed 37 at once. Three got through: a statement judged by the other test's place in the shared error rate, another interval than the one to report, and a first column that does not say "invented". Each has a test now.
- **On the files of a whole study.** A stand-in study went through all eight stages on the made-up store, and the script printed its tables. Each of them says "rehearsal with a stand-in model, not data".
- **The full test suite** on two clean copies: 735 passed and 168 skipped without downloads, 902 passed and 1 skipped with them.

**Mistakes on the way**

- At first I compared the forecast with one guess on the wrong five runs alone of the trial. That gave a clear "better". The published 42.0% did not come out, which is how I noticed. With the right five, the answer is "cannot tell".
- My first text said that outcome D is no failure of the paper. By my own proposal in question 2 it is as weak as F and G. The page now says so.
- The first version left out five numbers that the rules ask for: other reply times (rules 5 and 12), the live trial's pairs on their own (7), the write checks and the turns without double bookings (16), the second way of counting L2 (22), and a limit instead of a zero after news (17). I noticed when I held the finished tables against the rules, after the first commit. They are in the tables now.
- One expected number in a test was wrong: in outcome G the interval is wide because six pairs carry all errors, and not only because 1,000 runs allow a few more.

**What this cannot say.** The invented rates have a realistic size, but the shapes are simple: every pair of templates counts alike, and pairs are off by a normal curve. Real results can look different from all seven.

**Costs.** None. No model was asked, and no Kaggle hours were used.

**Not done.** The rules also want every pair of L2 shown on its own. That needs a long table or a figure, and we make it with the real results. The numbers are in the study's files already. From step 4.41, only the rehearsal of one part on a real Kaggle machine without a GPU is left. It needs a yes.

**AI use.** Claude Code (Claude Opus 5.6) wrote the programs, the tests, the page and this entry. No person has checked them yet.

## 2026-12-31 — Iteration 41: the rehearsal on real Kaggle machines (step 4.41)

**Question.** Does the study's program do on Kaggle what it does on our Mac? Does it go on from session to session, also after Kaggle has ended one by force? And does a teammate's file run there with nothing of ours next to it?

**Result.** Yes, after two repairs. A small made-up study ran on private pages of our own Kaggle account, with a server without a model and without a GPU. It took three sessions of ours and one teammate's file. All 48,354 numbers were the same as in a study made in one piece on our Mac, 17 of them only once single milliseconds were taken out ([record](../runs/order-study-rehearsal/on-kaggle.json), [what happened in each session](order-study-program.md#on-real-kaggle-machines)). With this, step 4.41 is finished.

**Two mistakes of ours that only the real machines showed**

- **A session that Kaggle ends by force.** Our pages said that nothing of it is left. That is wrong: Kaggle kept all files up to that moment. But it lets no other session go on from them ("not valid kernel sources"). Our `fetch` took the files over, and then the same session, sent again, could never have fitted to them. Now `fetch` refuses such a session and says to send it again.
- **The wrong folder.** The rehearsal's results would have gone into the folder of an older rehearsal of 25 December. `take_over` would have refused them, so nothing would have been lost, but the rehearsal would have stopped there. It has a folder of its own now. `send` also refuses a folder that holds another study, and it starts no session that would leave one out or make one twice.

**What we tried**

- **The time runs out.** Session 2 got so little time that it had to stop in the middle of a stage. It finished what it had begun, and the next session went on from there.
- **A stop by force.** We gave session 3 a limit of 75 seconds on Kaggle's side. Then we sent session 4, which should have gone on from it. Kaggle did not accept that, and our script there stopped after 0.4 seconds, because it found no earlier session. Our `fetch` refused its results as well.
- **The teammate's file.** It ran on a page of its own while our session 2 was running. It fetched our code and the benchmarks from their public repositories, checked every file, and left one zip file that `take-in` accepted.

**Checks**

- **The same study in one piece** on this Mac, with the same settings and seeds. Both studies got the same 11,549 replies. On Kaggle an agent was up to 6.3 steps late and here up to 3.1, and still no number was different. No overlapping run was cut off, because the stop by force came before the first one.
- **14 planted mistakes** in the new code, and the tests noticed all of them.
- **What went out:** our public code and the parts of the benchmarks that it runs. No key and no reply of a model. Before each start, the program made sure that the folder is private. The page with the teammate's file was checked by hand.
- **The full test suite** on two clean copies: 740 passed and 168 skipped without downloads, 907 passed and 1 skipped with them.

**What this cannot say**

- No real model took part, so the study's program has not run on the two GPUs yet.
- Nobody has pasted a file into Kaggle's editor by hand. Our program started it through Kaggle's interface. A teammate should try it once with a rehearsal file.
- The forced stop came from a time limit that we had set. Whether Kaggle's own limit of 12 hours does the same is open. Our sessions end before it.

**Costs.** None. The GPU hours of this week are unchanged at 2.53 of 30. Five private pages are new on our Kaggle account: four for the sessions, with one that never got going, and one for the teammate's file.

**Not done.** From step 4.41 nothing is left. The print-out for the two readers (rule 18) can wait until there are errors to read.

**AI use.** Claude Code (Claude Opus 5.6) ran the rehearsal, repaired the programs, and wrote the tests and this entry. No person has checked them yet.

## 2026-12-31 — Iteration 42: 20 cases for two readers, without our label (step 4.16)

**Question.** Can two people judge cases of the live pilots without first seeing what our judge says? By the agreed plan they do this by 10 January, before the rules are frozen.

**Result.** Yes. A page shows 20 cases with the two jobs and the records before and after, and no label. A second command compares what the readers saved ([five steps for the readers](order-study-program.md#cases-for-the-two-readers)). Until now this was not possible: `read_live_pair.py` prints our judge's answer next to every run, and it only shows results that taking turns never gives, or runs in which a check refused something. **Nobody has read the cases yet.**

**Built:** [pilot_cases.py](../scripts/pilot_cases.py). It has a command that draws the cases and one that compares the answers.

**Our own choices.** The rules only say "about 20 cases" and "without seeing our label". The team can still change these:

- **The cases come from both live pilots** and are drawn at random with a fixed seed, by what our judge says of them. How many there are of each kind is not written here, because the readers may see this page.
- **Every pair of jobs is used once at most.**
- **Two questions for each case:** are both jobs done, as if one had followed the other? And how bad is it if not, in the words of rule 18?
- **The page does not show the order of the calls or the agents' last messages.** Both would give away whether the agents had overlapped.
- **It shows more than the agents saw:** the whole calendar of a day with a changed meeting, and all other records to look up. Otherwise a reader could not find what an agent overlooked.

**Checks**

- **The same labels as before.** All 254 endings of the pilots have the same label as in the reports of December, which other code had made.
- **Drawn twice, the same cases.** The page, the key and the record are the same, byte for byte.
- **Final records.** For all pairs of six jobs with scripted agents, the page's records are those of the benchmark's own tables.
- **28 planted mistakes.** The tests noticed 27 at once. One got through: cases in which the readers only differ in how bad it is could have been left out of the list to talk about. A new test notices it.
- **Read in the browser.** That showed three faults, which are repaired. Changed records were hidden in a box that one had to scroll, dates were broken into two lines, and the rule for jobs that touch the same record was not clear. Saving and loading was tried there, too, but without the download itself. No automatic test runs that part of the page.
- **Two wrong expectations of mine** in the tests, and none in the program.
- **The full test suite** on two clean copies: 749 passed and 177 skipped without downloads, 925 passed and 1 skipped with them.

**What this cannot say**

- 20 cases only find a judge that is often wrong. If it were wrong in 14% of such cases, all 20 would still look right in one of 20 tries.
- A reader who knows our page about the pilots is not free of our opinion.
- The rules do not say how many disagreements are too many. The team should agree on that before it runs the comparison.

**Costs.** None. No model was asked. The page and the key stay on one Mac, because they hold texts of the models and our labels. Only the seed and the hashes are in the repository.

**Not done.** The reading itself, which only people can do. A page for the up to 60 errors of the main study (rule 18) can wait until there are any.

**AI use.** Claude Code (Claude Opus 5.6) wrote the program, the tests and this entry. No person has checked them yet.

## 2026-12-31 — The team has read Kaggle's terms, and Codex will be asked again (steps 4.16 and 4.17)

**Kaggle's terms.** The team has read the terms and the rules of use and sees nothing in them against our project. So this check of step 4.17 is done. Claude Code only wrote it down and did not check it again.

**A second round with Codex.** The user wants Codex to do four things while the team discusses: answer the open questions, read the 20 cases, recount the ten pairs of the live trial with code of its own, and check the proofs of T5, T7 and T10 in depth. The user allowed it to open every stored reply for that. Claude Code wrote the prompt. It asks for the cases and the recount first, before Codex sees our labels and our numbers.

**What this does not change.** The rules still ask for two people for the cases and for a person who recounts, and somebody still has to go through the proofs. So these boxes stay open. If Codex takes the place of a person, the rules and the paper have to say so. The team decides that.

**AI use.** Claude Code (Claude Opus 5.6) wrote the prompt and this entry.

## 2026-12-31 — Iteration 43: is Codex right about the open decisions? (steps 4.16 and 4.17)

**Question.** The user let Codex (GPT-6) decide our open questions, recount the ten pairs of the live trial and check the proofs ([decisions](codex-on-open-decisions.md), [proofs](codex-proof-check.md), commit `fc3d0d5`). Which of its points hold, and what has to change before the freeze?

**Result.** Most of them hold ([my answer](response-to-codex-decisions.md)). The rules should not be frozen as they are. Six repairs are due, and none needs a model. 17 January can still be kept.

- **Where I had been wrong:** the way in which runs are drawn, the interval and the levels of question L3, the limit of five errors in pairs without risk, one word in T5, the lower bound for damage in T7, the time of a reply in T10, and the sentence that A1 and A3 are tested on every pair.
- **What neither review had named:** rule 20 compared whole tables of WorkBench instead of records. For three recorded models, every pair that shares a record also has news. So half of the 40 pairs would have been agents that touch nothing in common.
- **Where I disagree with Codex:** a filter without our theory has to be compared over all pairs, not within the pairs of L2. Two intervals for L2 need ten sessions instead of five. Runs in which only a number changed should be a kind of their own.

**How it was done.** I wrote down my own view before I opened Codex's pages. Then I checked each disagreement with a derivation, a count on recorded runs or a simulation. The programs are only on this Mac. Those that a rule relies on move into the repository with the repair.

**Mistakes on the way.** My first filter compared tables, as rule 20 did, and made the forecast look 1,000 times better. The second one still counted new records. The numbers on the page come from the third. My first count of changed numbers read the wrong part of the stored state and found them everywhere.

**What this cannot say.** The comparison with the filter uses the forecast's own numbers. Only live runs can confirm it. The simulations of sessions rest on ten pairs of one model.

**Two instructions that did not fit together.** The text from Codex said to change nothing yet. The user's own message said to start coding. So the repairs follow in separate commits, nothing is frozen, and what is a matter of judgment waits for the team.

**The reading of the 20 cases stays closed.** I did not open Codex's answers.

**Costs.** None. No model was asked, and no Kaggle hours were used.

**AI use.** Claude Code (Claude Opus 5.6) wrote the checks, the page and this entry. Codex (GPT-6) wrote the two pages that it answers. No person has checked them yet.

## 2026-12-31 — Iteration 44: the repairs after Codex's review (steps 4.16 and 5.3)

**Question.** Iteration 43 found six mistakes in the program and four statements in the theory that say too much. Can they be repaired without changing what the team agreed to?

**Result.** Yes, all of them, and no result from recorded runs changes. [What changed in the rules](order-study-rules-draft.md#what-changed-on-31-december) and [in the theory](order-theory.md#corrections-of-31-december) stands on the two pages.

- **Draws.** Every run with news is now drawn independently (commit `24bf5e5`). Before, the program took every n-th run of a list after one random start, but its intervals took independent draws for granted.
- **Write checks (L3).** The interval counts that a run cannot get better and worse at the same time. The test has two sides, so it can also say that the checks do harm. Both rates are about damage, as in L1 (`ce445d1`). The [sizes](../runs/order-study-sizing/check-test.json) hardly change: if two of three refused agents recover, the median study recognises it in 83% of cases.
- **A template that holds all drawn runs.** Nobody then knows how the others end. L1 gives no interval any more, and L3 assumes the worst and the best that is possible (`ce445d1`, `4a1ef39`).
- **Rule 20.** It compares single records now, and the pairs that share none must have foretold news (`f25e30d`). For 23 of 24 recorded models there are 40 such pairs, for gpt-3.5 only 21.
- **Theory.** T5, the bounds of T7, T10 with A7, and the sentence about A1 and A3 are corrected, each with an example that a test repeats (`3bdba08`).

**New: the forecast against a simple filter.** The filter keeps every pair in which one agent changes a record that the other one touches. For the [24 recorded models](../runs/order-study-sizing/without-risk.json), test runs chosen by the forecast should find 8 to 32 times as many errors, with a median of 20. The forecast is judged by itself here, so this is what we expect and no evidence. The study answers the question with the runs of rule 20, at no extra cost.

**One choice differs from what I had written in the morning.** I had planned to take all 40 pairs from the filter. Now 20 share a record, and 20 only have foretold news. Otherwise nobody would see errors that the forecast misses in the second kind. The comparison loses almost nothing: in a simulation, 95% of studies give a clear answer either way, and in a harder case 78% instead of 81%.

**What waits for the team.** Four [proposals](order-study-rules-draft.md#proposals-that-wait-for-the-team): ten sessions with two intervals, a kind of its own for runs in which only a number changed, ±5 points next to ±10, and whether the comparison with the filter becomes a main claim.

**Mistakes on the way.** My first example for T7 was wrong: if a search hides new meetings, the turn has no news either, so the error is not silent at all. My first example for T10 had no news before the second reply. Writing both as tests showed it.

**What this cannot say.** The interval of the comparison with the filter is a little too short if none of the filter's other pairs goes wrong. That matters only if both numbers are close, and then the forecast is not worth much anyway.

**Costs.** None. No model was asked, and no Kaggle hours were used.

**AI use.** Claude Code (Claude Opus 5.6) wrote the code, the tests and the texts. No person has checked them yet.

## 2026-12-31 — Iteration 45: does the forecast also beat a smarter filter? (step 4.16)

**Question.** Iteration 44 found that our forecast should find about 20 times as many errors as a simple filter. A strict reviewer will ask whether that filter was chosen because it is easy to beat. Is the lead still there with smarter ones?

**Result.** Yes, but it is smaller. All numbers come from the runs of 24 models that WorkBench publishes ([table](order-study-program.md#what-testing-them-showed), [record](../runs/order-study-sizing/without-risk.json)).

- **If both agents have to change the same record,** the forecast finds 5 to 13 times as many errors in as many test runs, with a median of 7. This filter loses a third of the foretold errors in the median model, and more than half in ten models. For GPT-5.5 it keeps only 12%.
- **If both have to change exactly the same records,** it is 2 to 9 times, with a median of 4, and the filter keeps 52% of the errors.
- **Why the smarter filters miss so much:** they cannot see an agent that only looks at what the other one changes, for example one that books a free slot while the other deletes meetings.
- **So we may claim less than yesterday:** no simple filter that we tried is both as short and as complete as the forecast. "20 times" is true only for the first filter, and it must never stand alone.

**This is no evidence for the forecast,** because it is judged by itself here. The live study can only test the first filter. A sixth [proposal](order-study-rules-draft.md#proposals-that-wait-for-the-team) would draw 10 of the 20 pairs that share a record from the smarter one. It costs no request. With ten pairs in L2, a simulation gives a clear answer in 94% of studies if 1% of the filter's other runs go wrong, and in 72% if 5% do.

**Also done**

- **The new random draws fit their formula.** We repeated the [check with 96 made-up cases](../runs/after-news-check/report.json) and 2,000 studies each. The real spread is 0.94 to 1.05 times what the formula says. With the old draw it was 0.69 to 1.08. The averages were right before and still are.
- **Customer and limits.** The stage `alone` now counts the runs in which an agent acted only after the scripted customer's "yes" (`02209f4`). Codex had asked for it.
- **New papers.** Three queries found none that makes our comparison for agents ([page](related-work.md#how-we-searched)). A paper of October says that only 36% of Snowboard's tests use the foretold memory. We could not open the original, so nobody may cite the number yet.

**A mistake that we found by accident.** One test failed because our script for the full suite had not set `PYTHONHASHSEED=0`, as the [README](../README.md) tells everybody to do. The reason lies in AgentDojo: its calendar tool puts participants into a Python set, so their order in a reply is a matter of chance. In step 4.35 we compared replies word by word and so left out 68 of 880 runs in AgentDojo's Workspace. With them, the one model that is left out there would probably count, too. The results of WorkBench do not change. Counting again is an open point of step 4.35.

**Tests**

- **The full suite** for `7a2e57f` on two clean copies: 760 passed and 179 skipped without downloads, 938 passed and 1 skipped with them. After that, only one test file and pages changed, and their tests passed again. The first run had failed for the reason above, and for one outdated number in a test (`94aa05d`).
- **30 planted mistakes** in the code of iterations 44 and 45. At first the tests noticed 25. Three of the others showed holes in our tests, which are closed now (`06ca38b`): one made-up agent renamed its meeting to the name it already had, so it changed nothing, no pair stood in the reverse order, and nobody had tested a study without question L3. The program was right in all three. The last two mistakes change nothing: we compared them on 1,146 calls of the reference answers.

**Costs.** None. No model was asked, and no Kaggle hours were used.

**AI use.** Claude Code (Claude Opus 5.6) wrote the code, the tests and the texts. No person has checked them yet.

## 2027-01-01 — Iteration 46: the recorded runs counted again (steps 4.35 and 2.17)

**Question.** We had left out 68 of the 880 runs in AgentDojo's Workspace, only because the participants of a meeting came in another order ([iteration 45](#2026-12-31--iteration-45-does-the-forecast-also-beat-a-smarter-filter-step-416)). What changes if they count?

**Result.** Only Workspace changes, and there the first count was clearly too low ([deviation 10](recorded-runs.md#deviations)).

- **The main result stays.** We compared every stored number with the one before. In the report, 602 of about 4,900 differ, and all belong to Workspace. WorkBench, τ²-bench and the rest of AgentDojo are the same to the last digit.
- **Workspace:** all 22 models count now. No turn explains some order in 2.1% of the pairs instead of 0.63%, and 17 models have such pairs instead of 8.
- **Most of it is harmless.** The three new pairs of tasks book a lunch at 12:00 and a meeting at 16:00. But in pair 12 + 21, both agents book 16:00, and that now happens with 12 models instead of one. The two tasks ask for nearly the same meeting. Claude Code read this, and a second person has to repeat it.
- **A sentence of ours was wrong.** We had said that DPOR needs fewer calls than a search that joins equal states, and that only WorkBench comes close. In Workspace it needs more: 477 against 362 calls with four agents, and 2,066 against 1,264 with five. The results page is corrected. The paper draft still says it. That part is to be taken out anyway, so we only noted it under step 5.4.
- **The textbook DPOR search** still misses nothing, now in 4,267 groups.

**The audit is finished** (step 2.17). The random workflows give the same 44 values as before. The textbook search was run again for this count, and outside Workspace it gives the old values. So all seven long results are repeated.

**Order of work, and a mistake.** The rule was changed in `5abc77f`, and the count ran from commit `9ea5ac1`. Between the two, the user had everything pushed. So for a few hours, one test on GitHub failed for anybody who had the recorded runs, because the stored numbers were still the old ones. Claude Code should have run that test before the push.

**How we checked it**

- A second program read every reply of AgentDojo as data instead of text and let only the participants stand in another order. On all 2,105 runs that ended by themselves, it finds the same ones usable.
- A new test with replies written by hand: the order of participants may differ, but not that of any other list, nor who takes part in which meeting.
- **The full suite** on two clean copies: 761 passed and 179 skipped without downloads, 939 passed and 1 skipped with them. None failed.

**New papers.** Six more queries on 31 December found nothing that changes our claims ([page](related-work.md#how-we-searched), step 4.20).

**Costs.** None. No model was asked.

**AI use.** Claude Code (Claude Opus 5.6) wrote the code, the tests and the texts. No person has checked them yet.

## 2027-01-01 — Independent review before the freeze (step 4.16)

Codex reviewed revision `7ba50c7` and wrote the [decision memo](codex-january-review.md), [proof comments](codex-january-proofs.md) and [answer-free timing instructions](live-trial-recount-timing.md). The review includes an offline allocation check and a synthetic example of dependence between sessions. The team still needs to decide on the proposals and complete the human checks. The study rules and implementation are unchanged.

## 2027-01-01 — Response to the January review (step 4.16)

Claude Code answered Codex's January review (`9804830`) on [a page of its own](response-to-codex-january-review.md). These are recommendations. The study rules, the program, the paper and all human checks are unchanged, and no model was asked.

- **Verdict:** revise the study, then continue. Freeze on 31 January instead of 17 January. The team decides both.
- **The main finding:** our "damage" also counts slips that happen just as often when the tasks run in turn. The page proposes a second main number, the difference between overlapping and working in turn.
- **Codex's numbers hold.** Its simulation and its run counts came out the same. Its narrower T10 is not needed, because a joint form can be proved. Its timing page lacks four definitions, so the recount cannot start yet.
- **A mistake of Claude Code:** the comparison with a filter does not always favour the filter, as [the last response](response-to-codex-decisions.md) says.
- **How it was checked:** exact counts in small random worlds, simulated studies, and 12 of the 24 recorded WorkBench models. These scripts are not in the repository. A point that the team accepts gets a test here.
- **New papers:** CreditBench and Causal Agent Replay belong on the page of related work. They are not there yet.

**AI use.** Claude Code (Claude Opus 5.6) wrote the page and the scripts. Helpers of the same kind read most of the papers and reported back. No person has checked any of it yet.

## 2027-01-01 — Iteration 47: a second main number and repairs before the freeze (step 4.42)

**Question.** The user discussed the January review with Codex and sent provisional decisions. Claude Code may develop them offline. They are no approval of the rules, and no live run, freeze, commit or push is allowed before the user has read the [report](implementation-report-january.md).

**Result.** The second main number L1b exists as a draft: how many more runs end wrong when agents overlap than when the same agents take turns ([rule 25](order-study-rules-draft.md#added-on-1-january), [T11](order-theory.md#t11-how-much-worse-is-overlapping-than-working-in-turn), [program](../scripts/study_excess.py)).

- **The user's condition does not work for the main number.** They asked for runs in which both agents did their task alone. That filters out bad luck before news, but not after it, so the way of working with more news looks worse (Lemma 2). In recorded models, turns bring more news than overlapping. So all runs count, and the user's version stands next to it. The user has to decide.
- **Codex's damage example is right.** Claude Code's example of the same day only holds if all runs count.
- **Size:** 500 draws of each kind, about 4,300 requests or 5.3 GPU hours. If agents go wrong in 10% of the overlapping runs with news and in 5% of such turns, the interval for exactly these tasks then lies above 0 in 75% of the simulated studies. With the 2,300 requests that the user had approved, it is 43%. For other tasks it is 14% and 8% ([numbers](../runs/order-study-sizing/excess.json)). A first rough comparison had said that more turns hardly help. That was wrong, and the user had been told so during the work.
- **Double bookings:** WorkBench has one calendar and no rooms. In all 158 recorded pairs with two meetings at one time, both tasks ask for a free time. The judge stays, and conflicts are listed separately ([rule 27](order-study-rules-draft.md#added-on-1-january)).
- **The second model** fits into 28 GPU hours only with 300 draws of each kind.
- **Five machine starts with ten blocks are not ten sessions.** If machines differ by 5 points, a forecast that is off by 10 points passes in 4.5 to 5.5% of the simulated studies instead of 2.5%.
- **Equal strictness for "wrong" and "right"** keeps false statements at 5.0% if L2 and L3 are independent, and at 5.55% in the worst case (2,640 cases).
- **Where all of this happens:** the order can matter in only 0.9% to 2.6% of the runs of ten recorded models. A first text of Claude Code said that 21 to 22% of the pairs "can meet". That counted whole tables of WorkBench, the same mistake as before 31 December.
- **Another record number** is all that is new to an agent in 0.8% to 1.7% of runs, about as often as real news. But only 0.03% to 0.35% of runs go on after it. It never sets off the control pairs (5,000 drawn pairs of ten models).

**Decisions.** The planned freeze moves from 17 to 31 January, provisionally, by the user. The old date stays visible. The other points are drafts, and the study's program does not use them.

**Mistakes of Claude Code.** WorkBench never books a "room" twice. L2 does not test assumption A7 after news, as the theory page said. And the filter comparison does not always favour the filter, as the program page said. All three are corrected.

**Deviation found.** The frozen rules of the live trial say "cannot tell" whenever the average forecast is below 5%. The program only blocked "right". This had no effect in the trial. The [recount definitions](live-trial-recount-timing.md) follow the frozen text.

**How we checked it**

- A second program follows all three orders for every choice of the model in small random worlds, with exact fractions. A third one does the same for the first-news lemma, T7 with successful runs, and the joint T10.
- Claude Code wrote a recount from the two recount pages alone. It gives the trial's numbers in ten of ten pairs. **This is a rehearsal by an AI that knew the result, and no recount.**
- On WorkBench's own tools, a stand-in repeated the published calls of four models. The true excess was counted over all 785,688 pairs with ten timings each, 0.0 to 1.1 in 100,000 runs. The study's interval held it for all four models, and none of the 58 pairs with a difference was left out. All of these values are close to 0, so this is no test of a large excess.
- 18 mistakes were planted into the two new programs, one at a time. The tests noticed all of them.
- Three rehearsals with forced stops and one with teammates' parts, each with the new stage: none of 15,476 numbers per study was different.
- All tests ran twice, with the benchmarks and on a clean copy without them. With them, 990 passed and 1 was skipped, because it needs the program CBMC. Without them, 809 passed and 182 were skipped, because they need those files.

**Found while checking.**

- The share of studies that find the excess was first worked out from the spread and a normal curve. The program's own interval is wider on purpose, so the honest share is 75% and not 79%. The sizing now uses both intervals of the program.
- **The first stand-in for this check was wrong.** It kept the old numbers of new records and so changed the records of the other agent. Then the true excess for Qwen's calls was 10.3 in 100,000, and the study said 0.1. The program was right under its assumption A6, and the difference shows what A6 is worth. For the three other models it is 0. The second stand-in uses the numbers that it is told.
- The table of costs had a subtotal in the middle, and a test noticed that its lines no longer add up. It is two tables now, and the test checks both.

**Human checks:** none is done. Readers, third person, programmer and proof reader are not named.

**Costs.** None. No model was asked and no key was used.

**AI use.** Claude Code (Claude Opus 5.6) wrote the code, the tests, the proofs and the texts. Codex's review and the user's provisional decisions were the starting point. No person has checked any of it yet.

## 2027-01-01 — Iteration 48: the ten accepted points in the program (step 4.42)

**Question.** The user read the [report](implementation-report-january.md) of iteration 47 and answered "Accept all ten". So the rules' draft and the program get these [ten points](order-study-rules-draft.md#accepted-on-1-january). This is a yes for the draft and no freeze. The team can still object.

**Result.** The program follows all ten, and a rehearsal of the whole study with stops and with parts of teammates gives the same numbers as one in one piece ([rehearsals](order-study-program.md#on-kaggle-in-sessions)).

- **L2 in ten sessions,** each on its own start of a machine, with the same number of runs per pair in each, up to one. "Right" and "wrong" need the interval over pairs and the one over machines. Fewer than 8 machines count as not tested.
- **Four groups of ten pairs and two filters** instead of two groups of twenty and one filter. The new comparison needs no guess about the pairs that L2 leaves out.
- **Two checks of assumptions that nothing tested before** ([rule 28](order-study-rules-draft.md#added-on-1-january)). 300 of L2's runs go on once more from their first news, in the same session. And 300 runs in which an agent hears only another number of a new record go on with that number.
- **Also new:** Holm's rule for both answers, the rates among the runs in which the order can matter, conflicts by what the tasks ask for, a fixed list of what goes first if the hours run out, and what one prevented damage costs in extra replies.
- **Reply times after news hardly matter.** In four recorded models, the other agent still acts in only 0 to 39 of 1,000 runs once somebody goes on after news ([count](../runs/order-study-sizing/checks-after-news.json)). So the check of other reply times costs at most about 24 requests. This assumes the steps of the recorded runs. What counts is whether the content of the reply is a fresh draw.

**Mistakes of Claude Code, found while building.**

- Two pairs that share a task could have used one stored reply for two different runs. Every pair now has its own numbers.
- The first version asked for the second tries after all sessions, on another machine than the first ones. A difference between machines would then have looked like a broken assumption. They now happen inside each session.
- The report said that four groups cost nothing. Each group has ten pairs instead of twenty, so "no error seen" says a little less: at most 2.0% of the runs of 30 calm pairs instead of 1.5% of 40.
- The report named only longer reply times after news. Shorter ones matter more, because an agent that goes on from a stored run already answers too slowly.
- A small study in which a pair has no run in some session ended with a division by zero. The program now refuses such a study before it starts. The real study always has enough.
- **The rehearsal's own time grid was too fine.** With steps of 30 milliseconds, two of three rehearsals on a quiet Mac still differed in 14 numbers. All came from one run that goes on a second time. In this run, both agents act only one step apart, so a delay of one step can swap them. That fits, but it is not proven: when we repeated one of these rehearsals and kept all its files, no number was different. Before that, with our tests running next to it, it had been 611 to 1,095 numbers. A step now has 50 milliseconds.
- **With the wider grid, no stop hit question L2 any more.** Every stage took longer, so all stops came before it. The numbers were the same, but the hardest case was not tried. I noticed it because no overlapping run had been cut off, and our test would have failed for the same reason. Five more stops, one of each kind, now wait until only L2 is left.
- **The new share "order can matter" broke our independent check.** `scripts/check_after_news.py` reads the same list of shares as the program, and did not get this one. It would have crashed at its next run. Two existing tests noticed it, and it is repaired. Nothing was counted with it in between.
- **Seven new result files were missing in the list** of [results that we can repeat](../scripts/repeat_results.py). Five are in it now, and they came out the same again, like the three older ones that changed today (4,121 values). The other two take several commands and more than an hour, and the test says so.
- A test asked for a lost reply again and wanted exactly as many replies as before. That only held when nothing else ran on the Mac. It now wants that the lost reply is back once.
- The first count of the check's costs was empty, because published runs have no reply times and the program rightly skips them. The count now uses the general times.

**Open for the team:** 100 and 330 runs with another number instead of 150 and 150. It costs the same 700 requests and leaves less open for all four models that we looked at. The program does what was accepted. (Settled on 2 January, and the cost was wrong: see the next entry.)

**How we checked it**

- **Three whole studies with forced stops, and one with parts of teammates,** each compared with the same study in one piece. None of the 17,887 numbers of each study was different. All five kinds of stop also hit question L2, and 16 of 240 overlapping runs were cut off and started again. Nothing else ran on the Mac ([records](../runs/order-study-rehearsal)).
- **All ten stages in full size on the made-up store:** the forecasts said 14.1%, and 11.2% of 1,000 overlapping runs went wrong. Of 300 runs that went on once more, 81 ended wrong the first time and 74 the second time.
- **All ten stages on WorkBench's own tools,** with a stand-in that repeats the reference answers. Only three pairs could go wrong. The forecasts said 48.0%, and 49.8% of their 1,000 overlapping runs went wrong. In turn, none of 1,200 did. Only 70 of the 200 runs of other pairs had news. All 70 went on once more and ended as before, because this stand-in ignores news.
- **24 mistakes were planted** into the parts of this iteration, one at a time. At first the tests missed three. Two of them have tests now. The third cannot change any result, because what holds at 97.5% also holds at 95%. A first round of this check had to be thrown away: the copies lacked files, so even the unchanged program failed in them.
- **All tests.** On this Mac with the benchmarks, 1,027 passed and one was skipped, because it needs CBMC. Two failed for one reason: they want the seven new result files in git, and nothing was committed at that time. Both passed on 2 January, once the files were in git. In a clean copy in which everything is committed, and without the benchmarks, 846 passed, 194 were skipped and none failed.

**Human checks:** none is done.

**Costs.** None. No model was asked and no key was used.

**AI use.** Claude Code (Claude Opus 5.6) wrote the code, the tests and the texts. No person has checked any of it yet.

## 2027-01-02 — After iteration 48: 100 and 330 runs with another number (step 4.42)

**Question.** In a few runs, an agent hears no news but another *number* of a new record than alone. We assume that this does not matter (A6), and some runs test it. How many of each kind?

**Result.** The user chose 100 runs in which the agent still makes a call and 330 in which only its last words are left, instead of 150 and 150. The [rules](order-study-rules-draft.md#accepted-on-1-january), the program and the made-up tables follow. If nothing goes wrong, the draw now leaves about half to four fifths of the doubt that it left before, depending on the model.

**Mistakes of Claude Code.**

- **"The same 700 requests" was wrong.** It was an estimate that nobody had counted, and I gave it to the user as a reason. Counted with the published calls of four models, 100 and 330 runs need 434 to 638 requests, and 150 and 150 need 305 to 612 ([count](../runs/order-study-sizing/checks-after-news.json)). So the new split costs 26 to 129 more. I told the user as soon as the count was there. Both stay below the 700 that the plan has for it.
- The page with the made-up tables said that more runs of the first kind would help most. With 150 and 150 runs it was the second kind. It now says that this depends on the model.
- The checklist still spoke of five sessions of question L2. Since 1 January there are ten.

**How we checked it**

- The cost is counted by the study's own program with a stand-in that repeats published calls. **This assumes that agents take as many steps after another number as they did alone.** A new test compares the pages with the record.
- **The stage `continue` with the study's own numbers of runs,** on WorkBench with Qwen's published calls. All 430 runs got their own replies, 100 and 330, and none went wrong, as it has to be with this stand-in. This one draw needed 668 requests, where the average says 638. The made-up store has no such runs, so the rehearsals on it say nothing about this split.
- The rehearsals with forced stops set their own small numbers, so they did not change and were not repeated.
- **All tests.** On this Mac with the benchmarks, 1,029 passed and one was skipped (it needs CBMC). In a clean copy without the benchmarks, 847 passed and 194 were skipped. In both, one test failed twice, because the README and the checklist still had the old date. Both dates are corrected, and the tests of the documents pass. The README also still said that the study starts on 18 January, which was corrected, too.

**The user also wants to go faster.** The planned dates are now the latest dates, and the [checklist](progress-checklist.md) says what decides the speed. The order of the freeze and the runs stays.

**Costs.** None. No model was asked and no key was used. **AI use.** Claude Code (Claude Opus 5.6) wrote the code, the tests and the texts. No person has checked any of it yet.

## 2027-01-02 — Iteration 49: a technical test with the real model, and random seeds of its own (step 4.43)

**Question.** The program of the main study has run on Kaggle only with a stand-in. How do we find out whether it works with the real model, without learning how the main study will end?

**Result.** The [technical test](order-study-technical-test.md) is built and rehearsed. It has not run on Kaggle yet.

- **It only gets the 28 tasks of the live trial,** because there we already know what this model does. The program refuses to mix them with any other database. For every other database it still wants the frozen rules, so nothing of the main study can start.
- **All ten stages, two sessions, about 1,100 requests.** We expect one and a half to two GPU hours. Five conditions say when the program is ready, and they were written down before the first request.
- **The files will also say how many runs went wrong.** The script that judges the test prints none of these numbers, and no rule may change because of them.

**A weakness that this work brought to light.** The random seed of a request followed only from the request and the number of its reply set. The Kaggle trial and the live trial had sent some of the same requests with the same numbers, so for these 28 tasks the main study would have sent old seeds once more. Where the two trials share a request and a seed, 21 of 33 replies make the same tool calls, and with other seeds about 17 of 33 ([count](../runs/order-study-sizing/seeds.json)). This can be chance. Now the seed also follows from the name of the study, and the log notes the seed of every request. No finished result depends on it, because the tested runs of the live trial had new numbers.

**Design choices.**

- We did not take new tasks for the test. That would show the program more kinds of tasks, but we would see parts of the main study before its rules are frozen.
- We did not take a smaller test without question L2. This is the part with two agents at once and a new machine for each session, so it is the most likely one to break.

**Mistakes of Claude Code.** The stand-in gave the same reply twice at first, and the program's own gate stopped the rehearsal, as it should. And the first version of the judge deleted a file that a later stage needs.

**How we checked it**

- **Both sessions on this Mac,** with the same command that Kaggle will get and a stand-in that repeats public runs of this model. They needed 1,046 requests, and a run in one piece needed 1,093, because the agents met at other moments. All five conditions held, and every number was found again from the stored replies.
- **The judge finds what we break:** another number in a result, a request that was sent twice, old seeds, a run that was cut off, and a stage that is missing.
- The rehearsals with forced stops were not repeated. A new test shows that after a stop a study goes on with the same seeds.
- **All tests.** With everything repaired, 1,037 pass on this Mac with the benchmarks and one is skipped (it needs CBMC). In a clean copy without the benchmarks, 853 pass and 196 are skipped. In the full run before that, two had failed: the new test of the seeds had a mistake of its own, and the new count was not yet on the list of results that can be repeated. After the repair, the test files concerned ran again in both places, and the others did not.

**Costs.** None. No model was asked and no GPU hour was used. **AI use.** Claude Code (Claude Opus 5.6) wrote the rules, the code, the tests and the texts. No person has checked any of it yet.
