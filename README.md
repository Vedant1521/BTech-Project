# BTech-Project

**Which Tool Responses Make Execution Order Matter? Testing Concurrent LLM Workflows with Dynamic Partial-Order Reduction (DPOR)**

> Can we use Dynamic Partial-Order Reduction (DPOR) to reduce the number of execution schedules tested in multi-agent LLM workflows, while preserving the ability to detect concurrency bugs?

## Current Status

- **Stage:** Pre-implementation design (**`M01`–`M05` drafted** in [`docs/research-log.md`](docs/research-log.md), awaiting researcher verification and supervisor First Design Review before starting **`M06`**).
- **Main case & transfer:** Cloud incident-response pilot (`R`/`D`/`C`/`P`) with `Sieve` controller calibration and `PASC` shared-Git transfer screened in [`docs/research-log.md`](docs/research-log.md#external-case-screening--m04).
- **Executable code:** Planning docs only so far, plus the runnable Python 3 teaching fixture in [`docs/first-paper-roadmap.md`](docs/first-paper-roadmap.md#1-build-one-experiment-whose-answer-you-know).

## Repository Layout

- [`docs/plan.md`](docs/plan.md) — Full technical research plan, prior-work audit, execution model, independence obligations, paired tool-response experiments, baselines, and milestones.
- [`docs/milestones.md`](docs/milestones.md) — `M01`–`M21` milestone plan, review checkpoints, and evidence deliverables mapped to `RQ1`–`RQ4`.
- [`docs/research-ideation.md`](docs/research-ideation.md) — Cross-version reply-change ideation, closest-work comparison, worked dataset-release example, and workload strategy.
- [`docs/research-writing-guide.md`](docs/research-writing-guide.md) — Pre-manuscript records, reproducibility and tooling setup, disclosure guidance, and initial working sessions.
- [`docs/research-log.md`](docs/research-log.md) — Dated decision log (`M01`–`M05`), external case screening (`M04`), and AI-assistance disclosure record.
- [`docs/first-paper-roadmap.md`](docs/first-paper-roadmap.md) — Five-iteration roadmap from the first hand-checkable experiment to paper submission.
- [`recreating_result_plan.md`](recreating_result_plan.md) — Step-by-step reproducibility plan covering environment setup, workloads, replay controls, planned commands, and acceptance outputs.
- [`Cloud_Workflow_DPOR_Explanation.docx`](Cloud_Workflow_DPOR_Explanation.docx) — Plain-language walkthrough of LLM workflow concepts, the cloud routing example, and DPOR basics.
- [`AGENTS.md`](AGENTS.md) — Guidelines and experimental guardrails for coding and research agents working in this repository.

## Getting Started

Run the inline Python 3 college-fest fixture using the PowerShell command in [`recreating_result_plan.md`](recreating_result_plan.md#4-execution-commands) (or [`docs/first-paper-roadmap.md`](docs/first-paper-roadmap.md#1-build-one-experiment-whose-answer-you-know)), then review [`docs/research-log.md`](docs/research-log.md) (`M01`–`M05`) before starting the `M06` Python 3 exhaustive enumerator.
