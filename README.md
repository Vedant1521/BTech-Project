# BTech-Project

**Which Tool Responses Make Execution Order Matter? Testing Concurrent LLM Workflows with Dynamic Partial-Order Reduction (DPOR)**

> Can we use Dynamic Partial-Order Reduction (DPOR) to reduce the number of execution schedules tested in multi-agent LLM workflows, while preserving the ability to detect concurrency bugs?

## Current Status

The M06–M10 Python fixtures and their independent reference checks run locally. The current explorer uses sleep sets and verifies candidate swaps at their reachable prefix. The M10 second design review and a comparison against a published observer-aware implementation remain open. [Findings and verification](docs/findings.md#repair-status-on-codexverified-findings)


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

Run `python -m unittest discover -s tests -v` from the repository root for the offline regression suite. The [teaching example](docs/first-paper-roadmap.md#1-build-one-experiment-whose-answer-you-know) introduces the four-cell fixture.
