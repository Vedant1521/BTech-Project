### Document Status & Evidence Scope

> **Feedback revision awaiting execution (8 December 2026).** The previous Source-DPOR lost a signature on each of four of 1,500 seeded workflows. The tables, timings and passing-test counts below describe earlier runs. The revised default uses audited sleep sets and new backend-driven live trials. [Current execution guide](execution.md)


**[Verified in Repo]** The initial 2 December 2026 planning checkout (`530997d8f741b8eb97a62861d8c1d907f803890c`) has now been implemented and verified through **`M06–M14`**, protocol amendment **`v1.1`**, real-system **MCP Stateless Source-DPOR (`src/real_systems/`)**, and upgraded **`M17`** live multi-fork LLM evaluation (`runs/m17_live_report.json`). Consolidated measurements appear in [`findings.md`](findings.md) and [`current_state.md`](current_state.md). [Repository layout](README.md#repository-layout) · [Research guardrails](AGENTS.md#engineering--research-guardrails)

| Status used below | Meaning |
| --- | --- |
| [Verified in Repo] | Present in the audited checkout. For a table of predictions, this verifies the specification on disk. |
| [Planned Spec] | Required or conditional work described in the planning documents for M06–M20. |
| [TBD — Populate After Implementation] | Supply the value from a frozen implementation or an actual run. `[TBD]` abbreviates this status, including in the milestone CLI slots. |

### 1. Environment & Dependency Setup

**[Verified in Repo] Currently runnable.** Python 3 and its standard library suffice for the fest fixture. Run it from the repository root using the PowerShell command in section 4. No package installation is needed for this check. [Roadmap, iteration 1](docs/first-paper-roadmap.md#1-build-one-experiment-whose-answer-you-know)

**[Planned Spec] Toolchain by purpose.** Select and pin tools when the corresponding experiment is admitted. [Writing guide, software choices](docs/research-writing-guide.md#which-software-to-use-and-when) · [Plan §5, baselines](docs/plan.md#baselines-on-matching-semantics) · [Plan §9, compute](docs/plan.md#9-compute-and-api-options)

| Purpose | Proposed dependencies |
| --- | --- |
| Closed verification | Python for the separate reference enumerator, DPOR explorer and analysis. Use pytest for known traces. Pin Python and dependencies with a lock such as `uv.lock` if using uv. Hypothesis can exercise stateful edge cases. |
| Independent checks and external workloads | Optional TLA+/TLC for finite-state cross-checks, or Nidhugg for a faithful concurrent-program translation. Separate state counts from schedule counts. Add LangGraph only for a selected runtime case and Node only if required by the chosen upstream artifact. |
| Conditional inference, ranking and reporting | M17 may use llama.cpp or a hosted model. M18 may use scikit-learn or TypeSafe Noul/Jev. Python can regenerate figures and tables. Quarto or LaTeX is optional for rendering the manuscript. |

**[Verified in Repo — 8 Dec 2026] Observed Environment Manifest.** Exact versions verified on the study workstation (`M20` clean-checkout reproduction compares discrete signatures against these baselines):

| Fields to pin | Value |
| --- | --- |
| OS name/build & tools | `Windows-11-10.0.26300-SP0`, `git 2.45.2.windows.1`, `sqlite 3.45.3` |
| Python & installed packages | `Python 3.12.7`; offline core uses stdlib only; `pytest 9.1.1`, `fastapi 0.135.3`, `httpx 0.27.0`, `groq 0.37.1` (for `real_systems/` & `live_agents/`) |
| Upstream repositories pinned locally | `PASC` (`Open Library 5069b09`, MIT, local `PASC/`), `Sieve` (`763cd38`, BSD-2-Clause) + `rabbitmq-operator` (`4f13b9a`, MPL-2.0, local `sieve/`) |
| Reference and explorer modules | Independent DFS (`src/exhaustive_ref/`), BFS oracle + perturbation inference (`src/dpor_explorer/derived.py`), workflow-grounded swap certifier & Source-DPOR (`src/dpor_explorer/`), MCP Stateless DPOR (`src/real_systems/`) |
| Timing, memory & live LLM settings | `time.perf_counter()` (`ms`), `tracemalloc` peak KiB, `temperature=0.2`, `repeats=5`, `forks=3`, `LazyDecisionBank` keyed by canonical request bytes |

### 2. Data, Workloads & Model Weights

**[Planned Spec] Workload inventory.** The checkout supplies descriptions and upstream leads. M04 screens candidates, M11 qualifies them, and M16 may transfer the method to Git. Assign origin to each individual case and retain excluded cases with a reason. [Plan §5, workload catalogue and upstream links](docs/plan.md#5-workloads-and-independent-checks) · [Ideation, workload sources](docs/research-ideation.md#a-workload-strategy-beyond-traffic) · [M04](docs/milestones.md#m04-select-independently-sourced-cases)

| Origin or candidate | What to reproduce or preserve |
| --- | --- |
| **Synthetic**, closed core | Routing read/drain/publish and its repairs. The four-cell cloud receipt probe. Dataset validation/edit/release. Dispatch claims and fest pass issuance. Ticket-label writers with an intermediate reader. Handoff with approvals, ordered delivery, retries and at-most-once release. Only the fest teaching snippet is executable today. |
| **Native**, admission test | Establish independently acting participants, at least two legal orders, recoverable per-recipient inputs, an operational property and a replayable bounded prefix in the original runtime. Keep the upstream trace and oracle. A controller-only or single-parent run can calibrate the adapter. |
| **Adapted**, admission test | Replay the upstream case first, retain its control, then record every introduced agent, return field, guard, defect, lock or scheduling point. Distinguish an injected regression from one confirmed in the upstream version. |
| Operations candidates | Sieve's RabbitMQ example and SWEOps-Bench supply controller/incident cases. Inspect STRATUS for distinct co-enabled roles. Adding agents to an operator reproduction produces an adapted workflow. |
| Shared workspace and runtime candidates | PASC requires the shell-action plus auto-commit lock and its actual feed-delivery order. Capture dirty content, index and tested revision. LangGraph ToolNode can calibrate issue/effect/delivery ordering within supersteps. Multiple tools called by a single parent do not establish native multi-agent concurrency. |
| Conditional and reserve candidates | Async-RBench for asynchronous result delivery. τ²-bench for dual control where its turn rules allow the orders. Screen DPBench and Gaia2 against the same admission test. Any added interleaving must be identified in the adaptation record. |

**[TBD] Case manifest, one per accepted or rejected candidate.** Record the artifact URL and immutable commit/tag resolution, case ID, license and redistribution terms, input checksum, original actors, legal scheduling boundary, source of the property, upstream trigger and trace, before/after versions, and the adaptation ledger or exclusion reason. Case and version selections remain open. [M11](docs/milestones.md#m11-qualify-an-external-workflow) · [M16](docs/milestones.md#m16-test-transfer-to-a-shared-git-workspace)

**[Planned Spec] Response banks / frozen decision tables.** Key decisions by the complete serialized request bytes, including ordered messages, rendered context, schemas, private inputs and model/policy settings visible to the caller. A hash indexes the bytes. Check byte equality on every hit. A missing entry opens an unexplored frontier. Collect missing branches separately, freeze a new bank and rerun every compared method. Archive the serializer revision, table checksum and coverage of the bank `[TBD]`. [Plan §3](docs/plan.md#3-what-the-checker-executes) · [M07](docs/milestones.md#m07-verify-checkpoint-fidelity)

**[Planned Spec] Conditional model and ranker inputs.** The bounded core can run offline with closed policies. For M17 with llama.cpp, record weight source/revision, license, checksum, quantization, tokenizer, prompt template, runtime build and sampling settings. For a hosted model, record the provider, any pinnable revision, date, exact permitted requests/responses, settings, retries and costs. Flag revision drift or unavailable pins. For M18, archive the scikit-learn estimator, hyperparameters, training split, feature schema, seed and fitted-model checksum, or the TypeSafe Noul/Jev revision, rubric, permissible cached scores and request timing. Distinguish archived scores from fresh calls. All versions, files and selections are `[TBD]`. [Plan §6](docs/plan.md#6-where-jev-earns-its-place) · [Plan §9](docs/plan.md#9-compute-and-api-options)

**[Planned Spec] Split before tuning.** Hold out whole workflow families or repositories. Keep renamed cases, fault/fix twins and siblings of a common prefix together. Tune thresholds, prompts and calibration only on development cases. Give ranking methods identical pre-fork information. Exclude bug IDs, names revealing seeded faults, reference verdicts, subsequent decisions and future tool responses. [M12](docs/milestones.md#m12-freeze-the-confirmatory-protocol) · [M18](docs/milestones.md#m18-evaluate-budgeted-test-ranking)

### 3. Reproducibility Controls

1. **[Planned Spec] Capture a full execution snapshot.** Include authoritative business state, each agent's control point and private memory, exact delivered context, ordered per-recipient inboxes, pending calls/effects, call IDs, recipients and delivery rules. Include tool/schema/serializer versions, policy/response bank, model revision, temperature and other sampling parameters, seed where supported, RNG stream position, logical clock, failure choices, remaining bound, terminal status, safety-monitor state and accumulated violations. For Git include worktree, index, references and visible uncommitted content. [Guardrails 2–5](AGENTS.md#engineering--research-guardrails) · [Plan §3](docs/plan.md#3-what-the-checker-executes)
2. **[Planned Spec] Verify restoration before forking.** At M07 compare the original uninterrupted continuation with a restored continuation given the same schedule. Check enabled choices, states, recipient observations and complete request bytes step by step, even on a hash hit. Record exact matches over attempts and the first mismatch. Drop inbox order or a pending effect as a negative control. [M07](docs/milestones.md#m07-verify-checkpoint-fidelity)
3. **[Planned Spec] Label each evidence tier.** **Fixed calls** re-execute tools on the branch's state and flag infeasible scripted continuations. **Observation-dependent policy** makes fresh choices from a frozen, closed table or deterministic policy, supporting bounded enumeration. **Live continuations** sample held-out forks, randomize arm order and compare independent same-order repeats with between-order repeats. Record restore failures, actions, stops, timeouts, violations, uncertainty by task and inference cost. [Plan §3](docs/plan.md#3-what-the-checker-executes) · [M17](docs/milestones.md#m17-test-whether-live-agents-follow-the-same-branches)
4. **[Planned Spec] Establish coverage independently.** M06 uses separately written successor and property logic, without importing DPOR or pruning code. Distinguish terminal deadlock, horizon, timeout and missing-bank frontier. M08 proves each swap or checks its entire admissible finite domain. Both orders must preserve enabledness, joint state and pending work, ordered recipient observations, future choices, bound and persistent monitor. Keep unknown effects ordered. Check the explorer's class coverage in addition to the local swap. [M06](docs/milestones.md#m06-establish-the-exhaustive-reference) · [M08](docs/milestones.md#m08-certify-each-proposed-swap) · [Plan §3, independence](docs/plan.md#independence-rules-and-bounded-correctness)
5. **[Planned Spec] Match semantics, freeze comparisons, measure resources.** At M09 give exhaustive, resource- and field-level read/write, observer-aware and proposed methods identical fixtures, versions, bank, legal schedules, bounds, monitor and hardware. Report translation limits and time. At M12 preregister the confirmatory protocol in [docs/protocol.md](docs/protocol.md) (`v1.0`, frozen `7 Dec 2026`) before viewing held-out results. Fix case splits, normalization, budgets, exclusions and stopping rules. For RQ3/M13/M15 use the same timing boundaries, hardware, parallelism and cache states. Record elapsed wall time, peak-memory definition and process scope, instrument, warm-ups and repetitions. Charge setup, certification, lookup and replay, and show cold/warm runs separately. [M09](docs/milestones.md#m09-compare-the-baseline-explorers) · [M12](docs/milestones.md#m12-freeze-the-confirmatory-protocol) · [Plan §7](docs/plan.md#7-analysis-and-failure-modes)

### 4. Execution Commands

**Currently Runnable — [Verified in Repo].** From the repository root in PowerShell with Python 3 available as `python`, run the roadmap's single Python block in memory. Assertions stay enabled, output goes to the terminal, and the command creates no project files. A successful check prints four rows and exits successfully. [Teaching fixture](docs/first-paper-roadmap.md#1-build-one-experiment-whose-answer-you-know)

```powershell
@'
from pathlib import Path
import re

roadmap = Path("docs/first-paper-roadmap.md")
markdown = roadmap.read_text(encoding="utf-8")
blocks = re.findall(r"^```python[ \t]*\n(.*?)^```[ \t]*$", markdown, re.M | re.S)
if len(blocks) != 1:
    raise SystemExit("Expected exactly one Python block in the roadmap")
exec(compile(blocks[0], str(roadmap), "exec"), {"__name__": "__main__"})
'@ | python -I -B -
if ($LASTEXITCODE -ne 0) { throw "Fest fixture failed" }
```

**Planned Replication Pipeline (M06–M20) — [Planned Spec].** Each CLI cell is intentionally unfilled. At freeze, replace it with a tested invocation, its working directory and its output identifiers. Run the pilot portions through M11 first. M12 freezes the protocol before M13–M18 confirmatory or conditional runs. M19 decides which claims and tables proceed to M20. [Milestone sequence](docs/milestones.md) · [Schedule-reuse protocol](docs/plan.md#reusing-a-schedule-suite-after-a-reply-changes)

| Stage | Exact command | Parameters and evidence to retain |
| --- | --- | --- |
| 1. M06 · Unit checks and exhaustive reference | `python scripts/run_m06_reference.py` · `python -m unittest discover -s tests -v` | Fixture and fault/fix variant, initial state, policy/bank, independent monitor, worker count, per-agent depth bounds (`53` unit tests including `60` randomized workflows and `real_systems` MCP tests). Export schedules and terminal reasons. |
| 2. M07–M08 · Replay and swap certification | `python scripts/run_m07_fidelity.py` · `python scripts/run_m08_certify.py` | Prefix/snapshot IDs, unchanged schedule, RNG position, action pair, reachable workflow domain certification, serializer, monitor and negative controls. Export first differences and counterexamples. |
| 3. M09/M13 · Sound explorer, BFS oracle & perturbation inference | `python scripts/run_m09_baselines.py` · `python scripts/run_derived.py` · `python scripts/run_m13_m14_confirmatory.py` | Footprint-free `reachable_signatures` BFS baseline, `InferredFootprintWorkflow` sound audit (`20` cases), `certified_observer_dpor` vs `field_rw_dpor` & `lossy_state_only`, bounds (`depth <= 16`), timeout (`30.0s`), `tool_calls`, `tracemalloc` KiB, and warm/cold/amortized `ms`. |
| 4. M10/M14 · Paired reply and old-suite reuse | `python scripts/run_m10_pilot.py` · `python scripts/run_m13_m14_confirmatory.py` | Target, common prefix, two legal orders, old/new field, unchanged other inputs, canonical normalization, representative tie-breaks, random sampling (`seeds 0..9`), count/time budgets. Rerun agents' choices on new replies. Mark `inapplicable_recipe` if prescribed choice is disabled and report `N/A` on zero-defect pairs. |
| 5. M11 & Real-System MCP Stateless DPOR | `python scripts/run_m11_qualify.py` · `python scripts/run_real_systems.py` | Upstream/adapter revisions (`PASC openlibrary-5069b09`, `Sieve 763cd38`) plus `12` real-system MCP JSON-RPC/HTTP Stateless DPOR runs across SQLite (`set_authorizer`), Git CLI + `pytest`, and FastAPI K8s endpoints. |
| 6. M15/M17/M18 · Conditional extensions | `M17: python scripts/run_m17_live_agents.py --forks 3 --repeats 5` (`runs/m17_live_report.json`) · `M15/M18 [optional/TBD]` | `M17`: Groq (`openai/gpt-oss-120b`) & Gemini (requested `gemini-2.5-flash` -> resolved `gemini-3.5-flash-lite`), non-circular prompts, `temperature=0.2`, `repeats=5`, `forks=3`, `LazyDecisionBank`, `LiveApiCallError` exclusion, `556` calls (`0` errors). (`M15` caching, `M16` live Docker PASC, and `M18` ranking remain optional). |
| 7. M20 · Clean-checkout reproduction | Clone clean checkout and run commands `1`–`5` above | Verify exact discrete matches (`0` missing / `0` unexpected across all closed and real-system runs; report workstation timing differences cleanly). |

### 5. Expected Outputs

**Hand-Derived Reference Predictions Currently in Docs — [Verified in Repo].** These are **predicted expected values for unit checks** under the specified barriers, policies and horizons. They are not measurements of the research system.

| Fixture | Hand-derived expectation |
| --- | --- |
| Fest · four rows | For ID→Payment and Payment→ID respectively, acknowledgement predicts **1, 1** pass and checklist predicts **2, 1** passes. Repaired policy predicts one pass in every cell. [Roadmap, four rows](docs/first-paper-roadmap.md#1-build-one-experiment-whose-answer-you-know) |
| Routing · three legal orders | R=read, D=drain, P=publish. R→P→D passes, R→D→P accepts one stale route, D→R→P passes. Exactly one of three violates eligibility at publication. [Routing witness](docs/plan.md#a-routing-update-can-outlive-its-evidence) |
| Dispatch · six legal orders | A claims first in three orders and only A confirms. B claims first in three orders and both confirm. All end at stock zero. Three violating schedules share the duplicate-confirmation property. Fixing A's guard predicts zero violations. [Dispatch reference](docs/plan.md#hand-checkable-controls) |
| Cloud receipt · four cells | D=withdraw S3, C=mark S4 ready. For D→C and C→D the stable receipt triggers a capacity read in both. The count-bearing receipt gives **2 → request review** and **3 → finish**, respectively. All four yield eligible set {S1, S2, S4}. A changed decision alone establishes no routing violation. [Cloud receipt probe](docs/plan.md#4-the-paired-tool-response-experiment) |
| Dataset release · four cells | V=record validation of r7, E=advance head to r8. Under the old receipt both V→E and E→V recheck r8. With head-at-V, V→E publishes unvalidated r8 and E→V rechecks. These predictions assume the caller decides after both effects. [Dataset-release trace](docs/research-ideation.md#one-example-a-reader-can-solve-on-paper) |

**Target Experimental Artifacts & Acceptance Criteria (M06–M20) — [Planned Spec].** All observed sets, counts, costs, scores, checksums and reproduction outcomes in this part are `[TBD]`. [Plan §7, measures](docs/plan.md#7-analysis-and-failure-modes) · [Ideation, denominators](docs/research-ideation.md#questions-denominators-and-fair-interpretations)

| Artifact | Acceptance criterion |
| --- | --- |
| Bounded coverage and witness JSON/trace · RQ1 | For every completed closed case/version, require exact set equality on `(workflow, property, normalized violation signature)` between each sound reduced explorer and the independent exhaustive reference. Report both set differences, including empty sets. For each signature save starting snapshot, enabled choices per step, schedule, per-agent responses, first violated assertion and replay status. Require an independently replayed witness. Label incomplete references. |
| Reduction and cost · RQ3 | Report raw completed schedules for each named method/reference and `1 - schedules(method)/schedules(reference)` when the denominator is positive. Give prefixes, wall time, peak memory, unit and process scope, rule-certification cost, restore/lookup time and first-run/amortized cost. For M15 report the first number of independent runs that repays setup cost, or that break-even was not reached. Recheck signature equality. [M13](docs/milestones.md#m13-measure-bounded-coverage-and-verification-cost) · [M15](docs/milestones.md#m15-measure-one-optimization) |
| Field effects and utility · RQ2 | For each matched fork, D(v)=1 when changing order changes the target's next meaningful action in version v. Give per-version divergence counts/eligible pairs and paired mean D(new) − D(old). Record valid completions, stale publications, refusals, refreshes and retries. [M14](docs/milestones.md#m14-trace-field-effects-into-agent-decisions) |
| Old-suite reuse · RQ2–RQ3 | Define B0 and B1 as the exhaustive old/new signature sets and T01 as the set recovered by strict old-suite replay on the new version. Report old-suite coverage on B0, reuse coverage on B1 (size of T01 ∩ B1 divided by size of B1), and fresh-suite coverage on B1. List B1 ∖ T01 (missed), B1 ∖ B0 (newly reachable) and any T01 ∖ B1 discrepancy. With an empty reference give counts and leave the fraction undefined. Give inapplicable recipes/attempts and equal-size random and fresh-suite costs. [Plan §4, suite reuse](docs/plan.md#reusing-a-schedule-suite-after-a-reply-changes) |
| Optional ranking · RQ4 | Report held-out prevalence, PR-AUC on splits with both classes, Brier score and calibration reliability by probability bin. Compare deterministic, random, heuristic, local and any Jev rankings with a shuffled-score control. Count distinct replay-confirmed bugs versus time and schedules, time-to-first-bug including scoring latency, failures, retries and censored runs. Ranking only changes priority. [Plan §6](docs/plan.md#6-where-jev-earns-its-place) |
| Per-run manifest | Record run ID, command, study and input hashes, environment/hardware, case origin, tier, contract, starting snapshot, bank, monitor, rule/baseline, schedule or seed, bound, terminal reason, raw trace IDs, and costs. Map every table cell/figure to manifests and the analysis command. [Writing guide, research records](docs/research-writing-guide.md#what-to-keep-before-the-manuscript) |
| M20 independent reproduction | A person outside implementation must recover the routing witness, dispatch counts, repaired passing control and bounded coverage/cost table from a clean checkout. Compare exact discrete results and document hardware-related timing differences, reproduction time, failures and fixes. Preserve a local route to the core evidence when hosted calls or redistribution are restricted. [M19](docs/milestones.md#m19-decide-what-the-paper-can-claim) · [M20](docs/milestones.md#m20-reproduce-the-evidence-independently) |
