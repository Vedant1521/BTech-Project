# Pre-Execution Baseline Ledger (14 December 2026)

Verified starting state before executing Steps 2–7 on branch `unified/publication-v1` (created from `origin/codex/unified-research` @ `a3bf31a`).

## 1. All-8-Branch Git Topology & AST Test Inventory

| Branch / Ref | Tip SHA | Status vs. `a3bf31a` | Tracked Files | Test Files | `def test_*` Count | Key Contents / Role |
| --- | --- | --- | ---: | ---: | ---: | --- |
| `main` (`origin/main`) | `2ed11e0` | 2 doc commits ahead (`updated_plan_vedant.md`); `src/` at `28d713c` | 35 | 5 | 33 | Docs & audit roadmap (`updated_plan_vedant.md`) imported cleanly here. |
| `vedant/m06-m07-reference-and-replay` | `b2daa71` | 0 unmerged commits (17 behind) | — | — | — | Merged into `1d4e0de` and `a3bf31a`. |
| `vedant/m08-m10-audit-and-sieve` | `e9385cc` | 0 unmerged commits (18 behind) | — | — | — | Merged into `1d4e0de` and `a3bf31a`. |
| `codex/m06-m10-integration-check` | `1d4e0de` | 0 unmerged commits (14 behind) | — | — | — | Merged into `7480ff9` and `a3bf31a`. |
| `origin/local_sieve_pasc` | `a137c1b` | 0 unmerged commits (12 behind) | 67 | 10 | 60 | Source-DPOR fixes, `derived.py`, `H1–H3b`, `real_systems/`, `live_agents/` (merged into `35503c4`/`a3bf31a`). |
| `codex/verified-findings` | `7480ff9` | 0 unmerged commits (9 behind) | 43 | 8 | 65 | `indirect-disable` fix & `N=12` sleep-set scaling baseline (`runs/findings-clean-7480ff9`). |
| `origin/codex/unified-research` | `a3bf31a` | Primary starting base | 116 | 26 | **122** | Optimal-DPOR `_WakeupNode`, `ALBERT_ODPOR_CS_OB` partial port, 3-scope `TraceRecorder`, `StagedWorkflow`, RFC-6901 `ReplyContractMutator`, `PairCache`, `ranking.py`, `pyproject.toml`/`uv.lock`. |
| `origin/generalizing_flow` | `9b9e0c6` | 1 commit ahead of `a137c1b` (`12` behind `a3bf31a`) | 74 | 11 | **66** | Adds `general_pipeline.py`, `tracing.py` (`GeneralSqliteTracer`, `WorkspaceTracer`), `generic_backend.py`, `general_live.py`, `compared_8_vs_9.md`. *Lacks `7480ff9` `indirect-disable` fix & `a3bf31a` fixes.* |

## 2. Clean Environment & Pinned External Dependencies

- **Python runtime:** `.venv` synced via `uv sync --locked --all-extras` (`Python 3.12.13`, `uv 0.11.27`).
- **System Python note:** Bare un-activated system Python (`3.14.6`) lacks `fastapi`, `groq`, `httpx`, `jsonschema`, `sklearn`, and `langgraph` (raising `11` errors under `unittest discover`: `7` collection + `4` runtime `jsonschema` `ModuleNotFoundError`s). Inside `.venv`, all imports succeed cleanly.
- **External pinned checkouts (gitignored):**
  - `PASC/` detached at `ae1ee63` (`internetarchive/openlibrary@5069b09` Figure 2 artifact).
  - `sieve/` detached at `763cd38` (`rabbitmq-operator@4f13b9a` oracle).
- **Local toolchains verified:** `OpenJDK 21.0.12.1` (for optional TLC) and `WSL 2 Ubuntu` (for `nidhugg` installation/parity in Step 3). No `.env` API keys present locally yet (live LLM runs deferred to Step 6).

## 3. Baseline Test Run on `unified/publication-v1` (Pre-Edit `a3bf31a`)

- Command: `.\.venv\Scripts\python.exe -m pytest -p no:cacheprovider -q -rs --durations=10`
- Result: **`122 passed, 50 subtests passed in 286.18s (0:04:46)`** (`0` failures, `0` skips).
- Slowest test bottleneck identified: `tests/test_real_systems_dpor.py::RealSystemsStatelessDPORTests::test_git_shared_repo_trace_footprints_and_dpor` (`183.24s`).

## 4. Open Engineering Bugs & Methodological Gaps Targeted in Steps 2–7

1. **Dual generalized codebases:** Selectively port `9b9e0c6`'s stronger `GeneralSqliteTracer`, `WorkspaceTracer`, declarative `ToolDefinition` / monitor interfaces, and multi-turn `discover_stateless_forks` into `a3bf31a` without adopting `general_pipeline.py`'s `B1`-leaking random sampler or losing `indirect-disable` soundness.
2. **Explorer / DPOR / M15 certification defects on `a3bf31a`:**
   - Remove dead `experimental_source` in `explorer.py:167` (`19` code/test refs repo-wide); promote `ExplorerMode.SOURCE_DPOR`; fix `explorer.py:340` so `InferredFootprintWorkflow` does not bypass Optimal-DPOR.
   - Unify `stateless_dpor.py` with the core explorer and eliminate silent `"opaque_exhaustive"` fallbacks on `real_sqlite:routing`, `Git`, `K8s`, and `PeerHandoff`.
   - Upgrade `ALBERT_ODPOR_CS_OB` (`explorer.py:318-330`) to implement true observer write-write deferral (`Aronis et al.`), plus `PERSISTENT_DPOR` and `ODPOR_OBSERVERS` baselines and Albert et al. regression tests.
   - Replace the cold $O(2^N)$ `WorkflowReachableDomain` pre-BFS when `schema_cache != None` (`2,676.45 ms` at `SetWriters(12)`, and in `heldout_runner.py:219`) with operation-template micro-domain certification and 7-component invalidation + RSS telemetry.
3. **Staged backend & live-LLM defects on `a3bf31a`:** Fix `GitStagedBackend.run_tests` stub, `K8sStagedBackend` hardcoded `pvc/rmq-data` `DELETED += 1` bug (`staged_backends.py:284-285`), `MCPStagedBackend` `active_actor` bug (`L354`), legacy `*Program.next_request` `policy_fn=None` rules, `m17_workflows.py:618` `west_a_degraded` check, `staged_policy.py:59` raw `policy_rng` prompt leak, and `no_tool_call` exclusions.
4. **Reuse, Funnel, Protocol v2.1 & Confirmatory Evidence:** Build 4-cell non-trivial `B1 - T01` reuse (`|B1|>0` with $\Pi$ sweeps & unbiased random baseline), add intermediate funnel & utility controls, close open M02 artifacts (`RECONTEST`, `ConTesa`, `CONDIFF`, `AIR`, `PASC` Zenodo), commit `docs/protocol-v2.1.md` + unseen families *before* running 15-repeat benchmarks / genuine `30s` `timeout_control` / powered multi-actor live trials / M19 gate / M20 teammate reproduction.
