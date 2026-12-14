# BTech-Project

**Which Tool Responses Make Execution Order Matter? Testing Concurrent LLM Workflows with Dynamic Partial-Order Reduction (DPOR)**

> Can Dynamic Partial-Order Reduction (DPOR) skip redundant execution orders in multi-agent LLM workflows while preserving every reachable concurrency violation—and how does changing one truthful field in a tool response alter agent choices, expose silent stale-evidence bugs, and invalidate reused schedules?

## Current Status

Working integration branch **`unified/publication-v1`** builds on `codex/unified-research` (`a3bf31a`) and `codex/verified-findings` (`7480ff9`), bringing together Optimal-DPOR wakeup trees (`_WakeupNode`), 3-scope dynamic tracing (`TraceRecorder`), finite-domain swap certification (`certify_swap` with `indirect-disable` guard checks), a context-sensitive baseline comparator (`ALBERT_ODPOR_CS_OB`), four-stage asynchronous replay (`StagedWorkflow`), schema-driven RFC-6901 reply mutators, M15 persistent schema caching (`PairCache`), M11 external pinning (`PASC` `ae1ee63` and `sieve` `763cd38`), and live LLM trial / statistical harnesses (`122/122` tests passing cleanly in the locked `uv` environment). Remaining work executes Steps 2–7 of the publication roadmap—reconciling `origin/generalizing_flow` (`9b9e0c6`) tracers, finishing observer/micro-domain M15 fixes, fixing `staged_backends.py` stubs, freezing Protocol v2.1 over unseen benchmarks, running manifest-backed sweeps and powered live trials, and completing M19/M20 validation. See [Current State](current_state.md), [Baseline Ledger](docs/baseline-2026-12.md), and [Findings Ledger](docs/findings.md).

## Repository Layout

- [`docs/plan.md`](docs/plan.md) — Technical research plan, prior-work audit, execution model, independence obligations, paired tool-response experiments, baselines, and milestones.
- [`docs/milestones.md`](docs/milestones.md) — `M01`–`M21` milestone plan, review checkpoints, and evidence deliverables mapped to `RQ1`–`RQ4`.
- [`docs/updated_plan_vedant.md`](docs/updated_plan_vedant.md) — Senior researcher audit across repository branches and publication roadmap.
- [`docs/research-log.md`](docs/research-log.md) — Dated decision log (`M01`–`M17`, branch audits, reconciliation), external case screening (`M04`), and AI-assistance disclosure record.
- [`docs/m02-challenge-matrix.md`](docs/m02-challenge-matrix.md) — 10-precedent M02 novelty challenge matrix and artifact inspection ledger.
- [`docs/baseline-2026-12.md`](docs/baseline-2026-12.md) — Verified 8-branch git topology, test counts, environment pinning, and open bug inventory.
- [`docs/findings.md`](docs/findings.md) — Canonical findings disposition and generalization checklist.
- [`docs/revision-evidence-map.md`](docs/revision-evidence-map.md) — Provenance map separating `7480ff9 -> 35503c4 -> a3bf31a` changes and boundaries.
- [`docs/research-paper-checklist.md`](docs/research-paper-checklist.md) — 25-item evidence & writing checklist from pilot through M21.
- [`docs/research-ideation.md`](docs/research-ideation.md) — Cross-version reply-change ideation, closest-work comparison, worked dataset-release example, and workload strategy.
- [`docs/research-writing-guide.md`](docs/research-writing-guide.md) — Pre-manuscript records, reproducibility setup, disclosure guidance, and initial working sessions.
- [`docs/first-paper-roadmap.md`](docs/first-paper-roadmap.md) — Five-iteration roadmap from the first hand-checkable experiment to paper submission.
- [`docs/protocol.md`](docs/protocol.md) & [`docs/protocol-v1.md`](docs/protocol-v1.md) — Confirmatory protocol specifications (with Protocol v2.1 freeze pending Step 5).
- [`paper_prewrite/`](paper_prewrite/main.tex) — LaTeX report pre-write (`main.tex`, `references.bib`, compiled `main.pdf`).
- [`recreating_result_plan.md`](recreating_result_plan.md) — Step-by-step reproducibility plan covering setup, workloads, replay controls, and acceptance criteria.
- [`AGENTS.md`](AGENTS.md) — Guidelines and experimental guardrails for coding and research agents working in this repository.

## Getting Started

```powershell
# 1. Recreate the exact Python 3.12 environment (core + ranking + langgraph extras)
uv sync --locked --all-extras

# 2. Run the full test suite (pytest recommended so subtests and fixtures collect cleanly)
.\.venv\Scripts\python.exe -m pytest -p no:cacheprovider -q -rs

# 3. Verify baseline M06–M10 scripts
.\.venv\Scripts\python.exe scripts/run_m06_reference.py
.\.venv\Scripts\python.exe scripts/run_m07_fidelity.py
.\.venv\Scripts\python.exe scripts/run_m08_certify.py
.\.venv\Scripts\python.exe scripts/run_m09_baselines.py
.\.venv\Scripts\python.exe scripts/run_m10_pilot.py
```

*(External offline fixtures `PASC/` at `ae1ee63` and `sieve/` at `763cd38` are gitignored; clone those pinned revisions to run offline M11 qualification tests without skips.)*
