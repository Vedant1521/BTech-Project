# BTech-Project

> **Feedback revision awaiting execution (8 December 2026).** The previous Source-DPOR lost a signature on each of four of 1,500 seeded workflows. The tables, timings and passing-test counts below describe earlier runs. The revised default uses audited sleep sets and new backend-driven live trials. [Current execution guide](execution.md)


**Which Tool Responses Make Execution Order Matter? Testing Concurrent LLM Workflows with Dynamic Partial-Order Reduction (DPOR)**

> Can we use Dynamic Partial-Order Reduction (DPOR) to reduce the number of execution schedules tested in multi-agent LLM workflows, while preserving the ability to detect concurrency bugs?

## Current Status

- **Stage:** Core implementation and confirmatory empirical evaluation complete (**`M01`–`M14`**, protocol `v1.1`, real-system MCP Stateless Source-DPOR, and upgraded live LLM **`M17`** trials; **`53/53` tests pass**). See [`current_state.md`](current_state.md) and [`findings.md`](findings.md).
- **Main workloads & real systems:** Cloud incident response (`R`/`D`/`C`/`P`), held-out families `H1`–`H3b` (grounded in upstream `PASC` `Open Library 5069b09` & `Sieve` `RabbitMQ` `763cd38`), and real MCP JSON-RPC / HTTP `tools/call` backends over SQLite (`set_authorizer`), Git CLI + `pytest`, and FastAPI K8s APIs.
- **Executable code:** [`src/exhaustive_ref/`](src/exhaustive_ref/) (independent DFS enumerator), [`src/checkpoint_replay/`](src/checkpoint_replay/) (snapshot capture/restore + SHA-256 `DecisionBank`), [`src/dpor_explorer/`](src/dpor_explorer/) (Source-DPOR, `reachable_signatures` BFS oracle, perturbation-inferred footprints, workflow-grounded swap certifier), [`src/external_cases/`](src/external_cases/) (`PASC` & `Sieve` adapters), [`src/real_systems/`](src/real_systems/) (MCP gateway & Stateless Source-DPOR), [`src/live_agents/`](src/live_agents/) (Groq & Gemini `LazyDecisionBank` evaluation), [`scripts/`](scripts/), and [`tests/`](tests/).

## Repository Layout

- [`current_state.md`](current_state.md) — Milestone progress table, decisions, and verification command checklist.
- [`findings.md`](findings.md) — Consolidated quantitative evidence across `M06`–`M14`, perturbation inference, `real_systems/` MCP Stateless DPOR, and live `M17` Groq/Gemini trials.
- [`docs/protocol.md`](docs/protocol.md) — Frozen confirmatory protocol (`v1.0`, `7 Dec 2026`) and post-feedback amendment (`v1.1`, `8 Dec 2026`).
- [`docs/plan.md`](docs/plan.md) — Full technical research plan, prior-work audit, execution model, independence obligations, paired tool-response experiments, baselines, and milestones.
- [`docs/milestones.md`](docs/milestones.md) — `M01`–`M21` milestone plan, review checkpoints, and evidence deliverables mapped to `RQ1`–`RQ4`.
- [`docs/research-ideation.md`](docs/research-ideation.md) — Cross-version reply-change ideation, closest-work comparison, worked dataset-release example, and workload strategy.
- [`docs/research-writing-guide.md`](docs/research-writing-guide.md) — Pre-manuscript records, reproducibility and tooling setup, disclosure guidance, and initial working sessions.
- [`docs/research-log.md`](docs/research-log.md) — Dated decision log (`M01`–`M17`), external case screening (`M04`), and AI-assistance disclosure record.
- [`docs/first-paper-roadmap.md`](docs/first-paper-roadmap.md) — Five-iteration roadmap from the first hand-checkable experiment to paper submission.
- [`recreating_result_plan.md`](recreating_result_plan.md) — Reproducibility guide covering pinned environment versions, workloads, replay controls, commands, and acceptance criteria.
- [`Cloud_Workflow_DPOR_Explanation.docx`](Cloud_Workflow_DPOR_Explanation.docx) — Plain-language walkthrough of LLM workflow concepts, the cloud routing example, and DPOR basics.
- [`AGENTS.md`](AGENTS.md) — Guidelines and experimental guardrails for coding and research agents working in this repository.

## Getting Started

```powershell
# Run the offline regression suite
python -m unittest discover -s tests -v

# Audit reachable-state dependency inference against the footprint-free BFS oracle
python scripts/run_derived.py

# Run held-out M13/M14 confirmatory suite & M11 external qualifications
python scripts/run_m13_m14_confirmatory.py

# Run Stateless Source-DPOR over real SQLite, Git+pytest, and FastAPI K8s backends
python scripts/run_real_systems.py
```

For live LLM evaluation (`M17`, requires `GROQ_API_KEY` and/or `GEMINI_API_KEY` in `.env` matching [`.env.example`](.env.example)), run `python scripts/run_m17_live_agents.py --track real --draws 3 --repeats 5`.
