# BTech-Project

**Which Tool Responses Make Execution Order Matter? Testing Concurrent LLM Workflows with Dynamic Partial-Order Reduction (DPOR)**

> Can Dynamic Partial-Order Reduction (DPOR) skip redundant execution orders in multi-agent LLM workflows while preserving every reachable concurrency violation—and how does changing one truthful field in a tool response alter agent choices, expose silent stale-evidence bugs, and invalidate reused schedules?

## Current Status

Release branch **`unified/publication-v1`** completes Steps 1–9 of the publication roadmap on top of reconciled branch lineage (`main`, `vedant/*`, `codex/*`, and `origin/local_sieve_pasc`), integrating:
- Optimal-DPOR wakeup trees (`_WakeupNode`) supporting `EXHAUSTIVE`, `PERSISTENT_DPOR`, `SOURCE_DPOR`, `COARSE_RW_DPOR`, `FIELD_RW_DPOR`, `ODPOR_OBSERVERS`, shifted context-sensitive `ALBERT_ODPOR_CS_OB`, O(1) operation-template `CERTIFIED_OBSERVER_DPOR` (`PairCache`), and the intentionally lossy diagnostic baseline.
- Soundness checks: random workflows with hand-written footprints (`40,000` runs, `0` mismatches after the 24 December fixes; the original explorer missed violations in some, see the [research log](docs/research-log.md)), `7/7` verifier mutants killed, and `25/25` `CBMC 5.95.1` model-check comparisons ([`Soundness Theorems`](docs/soundness-theorem.md)).
- Three-scope dynamic dependency tracing (`TraceRecorder`), deterministic four-part M07 replay snapshots (`canonical_request_bytes`), real `SQLite` (`set_authorizer`), `Git` CLI + `pytest`, FastAPI `K8s`/Sieve, `MCP`, and `LangGraph` backends, plus schema-driven RFC-6901 `ReplyContractMutator` 6-arm funnels and permutation-swept `B1 - T01` reuse.
- Prospective Protocol v2.1 confirmatory verification on unseen corpus `U1–U4` and pre-registered M19 retreat disposition ([`Protocol v2.1`](docs/protocol-v2.1.md) · [`M19 Claim Decision`](docs/m19-claim-decision.md)), compiled into [`paper_prewrite/main.pdf`](paper_prewrite/main.pdf).

## Repository Layout

- [`docs/progress-checklist.md`](docs/progress-checklist.md) — Start here: every step from `M01` to submission, with a cross in front of the finished ones, and what comes next.
- [`docs/plan.md`](docs/plan.md) — Technical research plan, prior-work audit, execution model, independence obligations, paired tool-response experiments, baselines, and milestones.
- [`docs/updated_plan.md`](docs/updated_plan.md) — Current plan since 23 December 2026: audit, novelty analysis, decision rule for the paper's direction, and dates.
- [`docs/order-study-plan.md`](docs/order-study-plan.md) — Study plan for the second direction, how much order matters when live agents work at the same time. Its pilot has [fixed rules and a result](docs/live-pilot-protocol.md), was replayed with [two write checks](docs/write-checks.md), and was run again [with these checks live](docs/live-checks-protocol.md). A [look at 20 real tool servers](docs/server-checks.md) shows how many have such a check. The [program for the whole study](docs/order-study-program.md) is built and tested, but has not asked a real model yet.
- [`docs/order-theory.md`](docs/order-theory.md) — What runs of single agents say about the same agents working at the same time, with proofs: which errors can be foretold without asking the model again, why DPOR saves no requests, and why testing pairs is not enough.
- [`docs/milestones.md`](docs/milestones.md) — `M01`–`M21` milestone plan, review checkpoints, and evidence deliverables mapped to `RQ1`–`RQ4`.
- [`docs/protocol-v2.1.md`](docs/protocol-v2.1.md) — Frozen prospective confirmatory protocol over unseen corpus `U1–U4`, `M15` cache scaling, `M17` power/hygiene rules, `M18` pre-fork gating, and the `M19` retreat rule.
- [`docs/m19-claim-decision.md`](docs/m19-claim-decision.md) — Final pre-registered `M19` claim disposition recorded against manifest `e5c97811f464edaabfcd05f549ec713b83f26f9bc35781ac58f5d4641be1b2be`.
- [`docs/soundness-theorem.md`](docs/soundness-theorem.md) — Formal soundness theorems, assumptions, the 24 December correction, mutant kills, and `CBMC` parity ledger.
- [`docs/m02-challenge-matrix.md`](docs/m02-challenge-matrix.md) — 10-precedent M02 novelty challenge matrix and `P1.13` primary-literature positioning notes.
- [`docs/research-log.md`](docs/research-log.md) — Dated decision log (`M01`–`M20`), external case screening, and AI-assistance disclosure record.
- [`docs/baseline-2026-12.md`](docs/baseline-2026-12.md) & [`docs/findings.md`](docs/findings.md) — Branch topology audit and resolved soundness/generalization dispositions.
- [`paper_prewrite/`](paper_prewrite/main.tex) — Final production LaTeX manuscript (`main.tex`, `references.bib`, compiled `main.pdf`).
- [`AGENTS.md`](AGENTS.md) — Guidelines and experimental guardrails for coding and research agents working in this repository.

## Getting Started & Confirmatory Reproduction

```powershell
# 1. Recreate the exact Python 3.12 environment (core + ranking + langgraph extras)
uv sync --locked --all-extras

# 2. Run the complete test suite cleanly under PYTHONHASHSEED=0
$env:PYTHONHASHSEED="0"; .\.venv\Scripts\python.exe -m pytest -p no:cacheprovider -q -rs

# 3. Verify baseline M06–M10 scripts & confirmatory v2.1 manifests + witness replays
.\.venv\Scripts\python.exe scripts/run_m06_reference.py
.\.venv\Scripts\python.exe scripts/run_m07_fidelity.py
.\.venv\Scripts\python.exe scripts/run_m08_certify.py
.\.venv\Scripts\python.exe scripts/run_m09_baselines.py
.\.venv\Scripts\python.exe scripts/run_m10_pilot.py
.\.venv\Scripts\python.exe scripts/reproduce_from_manifests.py --verify-confirmatory runs/confirmatory-v2.1 --sha256 e5c97811f464edaabfcd05f549ec713b83f26f9bc35781ac58f5d4641be1b2be
```

*(External offline fixtures `PASC/` at `ae1ee63` and `sieve/` at `763cd38` are gitignored; clone those pinned revisions to run offline M11 qualification tests without skips.)*
