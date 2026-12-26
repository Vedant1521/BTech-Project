# Current State of the Project

> **This is the state of 14 December 2026,** kept because older documents refer to it. For today's state, see the [README](README.md) and the [checklist](docs/progress-checklist.md).

**14 December branch unification (`unified/publication-v1` over `a3bf31a`).** Earlier Dec 6 (`33/33` tests) and Dec 8 (`53/53` tests) status snapshots have been superseded. This branch reconciles `codex/unified-research` (`a3bf31a`), `codex/verified-findings` (`7480ff9`), `main` governance docs (`docs/updated_plan_vedant.md`, `docs/research-paper-checklist.md`), and the pre-execution baseline in [`docs/baseline-2026-12.md`](docs/baseline-2026-12.md).

**Current baseline:** **`122/122` tests passing (`50` subtests, `286.18s`)** in locked `uv` `.venv` (`Python 3.12.13`) with pinned `PASC/` (`ae1ee63`) and `sieve/` (`763cd38`).

---

## 1. Where the Project Stands Right Now

### Verified Implemented Core (Inherited from `7480ff9` + `a3bf31a`)
- **M06 Exhaustive Reference (`src/exhaustive_ref/`):** AST-verified zero `dpor_explorer` imports; covers routing (`3` & `12`-order Option A), dispatch, fest, receipt probes, `H1–H3b` dev workflows, and `reachable_signatures` stateful BFS oracle.
- **M07 Replay Fidelity (`src/checkpoint_replay/`):** Four-part snapshot capture/restore, `canonical_request_bytes`, SHA-256 `DecisionBank`, `OpenFrontierError` / `RequestByteMismatchError`, and 5 negative controls across `StagedWorkflow`.
- **M08 & Optimal-DPOR Core (`src/dpor_explorer/`):** `certify_swap` with `intermediate_guard_change` (`indirect-disable` fix verified across 3,000 guarded workflows), Optimal-DPOR `_WakeupNode` + incremental `hb_bits` (eliminating $O(2^N)$ sleep-set blowup on `SetWriters(12)` when `schema_cache=None`), 3-scope `TraceRecorder`, and `PairCache` (`SchemaKey` invalidation).
- **M11–M17 Foundations:** Offline `PASC` (`ae1ee63`) & `sieve` (`763cd38`) pinning, RFC-6901 `ReplyContractMutator`, single-policy `ScheduleRecipe` reuse patterns (`SQLiteStore`), OpenAI-compat/Groq/Gemini `providers.py` (with anti-aliasing `check_identity`), `statistics.py`, `ranking.py` (`GroupKFold`), and partial `nidhugg_export.py` / `check_tlc_subset.py`.

### Active Steps 2–7 Engineering & Research Gates Before Publication (`paper-v1`)
1. **Step 2 (General Tracing & Core Unified Fixes):** Port `origin/generalizing_flow` (`9b9e0c6`) `GeneralSqliteTracer` / `WorkspaceTracer` / declarative `ToolDefinition` monitors cleanly into `StagedWorkflow`; remove dead `experimental_source` in `explorer.py:167` and wire `ExplorerMode.SOURCE_DPOR`; fix `InferredFootprintWorkflow` `use_optimal=False` bypass (`explorer.py:340`); unify `stateless_dpor.py` without silent `"opaque_exhaustive"` fallbacks; add full Aronis observer write-write deferral + Albert regression tests to `ALBERT_ODPOR_CS_OB`; eliminate cold $O(2^N)$ `WorkflowReachableDomain` pre-BFS (`2,676 ms`) via micro-domain operation-template certification + M15 caching.
2. **Step 3 (Soundness & External Formal Check):** Re-verify M07 fidelity, run 10,000-seed soundness stress + 5–7 explorer/certifier mutants, complete `nidhugg` parity in Ubuntu WSL2 (`assert(...)` + `_bitworkflow_c`), and draft the Soundness Theorem.
3. **Step 4 (Effect-Only Backends & Interventions):** Fix `GitStagedBackend.run_tests` stub, `K8sStagedBackend` `pvc/rmq-data` `DELETED += 1` bug, and `MCPStagedBackend` `active_actor` bug (`staged_backends.py`); move legacy `*Program.next_request` default `if` rules out into decoupled policy objects; wire 5-arm `ReplyContractMutator`, 4-cell non-trivial `B1 - T01` reuse (`|B1|>0` + $\Pi$ sweeps + online random), intermediate funnel counters, and prompt hygiene (`m17_workflows.py` / `staged_policy.py`).
4. **Steps 5–7 (Confirmatory Freeze, Runs & M19/M20):** Inspect open M02 artifacts (`RECONTEST`, `ConTesa`, `CONDIFF`, `AIR`, `PASC` Zenodo), freeze `docs/protocol-v2.1.md` + unseen K8s/Git/LangGraph families in a prior commit, execute 15-repeat benchmarks / genuine `30s` `timeout_control` / powered multi-actor live trials, apply the M19 retreat gate, run M20 clean teammate reproduction, and lock [paper_prewrite/main.tex](paper_prewrite/main.tex) + manifest regeneration (`paper-v1`).

---

## 2. Clean Environment Commands

```powershell
uv sync --locked --all-extras
.\.venv\Scripts\python.exe -m pytest -p no:cacheprovider -q -rs
.\.venv\Scripts\python.exe scripts/reproduce_from_manifests.py --verify runs/a3bf31a-manifest/run --sha256 70e4c9aa54f91dc412ed418f92966ba67f056f9378f6cac268b01b4095c4ad0f
```
