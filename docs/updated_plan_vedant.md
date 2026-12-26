# Senior Researcher Audit & Generalized Publication Roadmap (`updated_plan_vedant.md`)

> **Replaced on 23 December 2026** by the [updated plan](updated_plan.md). What is done and what comes next is in the [checklist](progress-checklist.md).

- **Date:** 2026-12-11
- **Author Role:** Critical Code, Experimental & Literature Audit (across all 7 repository branches/worktrees)
- **Target:** Upgrade the codebase from its current partially unified multi-branch state into a **generalized, unstubbed, industry/publication-grade multi-agent LLM concurrency verification framework & empirical study** suitable for peer-reviewed software engineering / formal methods venues (or an honors BTech thesis under explicit fallback gates).

---

## Executive Verdict

Across **7 branches**, `codex/unified-research` (`a3bf31a`) already subsumes every commit on `main` (`9fe0dd5`), `vedant/m06-m07-reference-and-replay` (`b2daa71`), `vedant/m08-m10-audit-and-sieve` (`e9385cc`), `codex/m06-m10-integration-check` (`1d4e0de`), `origin/local_sieve_pasc` (`a137c1b`), and `codex/verified-findings` (`7480ff9`) with zero deleted tracked files, and introduces genuinely reusable abstractions (`_WakeupNode` Optimal-DPOR, `ALBERT_ODPOR_CS_OB`, 3-scope `TraceRecorder`, `StagedWorkflow`, RFC-6901 `ReplyContractMutator`, `ScheduleRecipe`, `PairCache`, `extract_prefork_features`).

**However, as a senior SE/AI systems critic, `a3bf31a` is NOT yet ready for a top-tier publication claim.** Three blockers sit between today's passing test suite (`Ran 122 tests in 249.733s`, `OK`) and credible paper evidence:

1. **Ununified Dual Architecture & Silent Degeneracies:** Confirmatory runners, legacy `real_systems` backends, M17 live workflows, M15 scaling checks, Nidhugg/TLC exports, and M18 ranking still bypass, hardcode around, or silently disable the new generalized abstractions (e.g., `stateless_dpor.py:146-150` silently degrades to `0.0%` pruning on `real_sqlite:routing`; `m17_workflows.py:1530-1588` truncates every family to `1` hardcoded fork; `explorer.py:167` ignores `experimental_source`).
2. **Protocol v2.0 Confirmatory Vacuum & Zero Statistical Power:** Per `docs/protocol.md:3`, `H1–H3` are contaminated development cases. Zero unseen confirmatory families exist; all 4 inspected development `reuse_rows` in `runs/a3bf31a-manifest/run/full-suite.json` report `|B1| = 0` (`ratio = N/A`); `timeout_control` finishes in `104.26 ms` instead of saturating the `30.0s` cutoff; no post-fix live LLM trial manifest exists; and `n = 1` fork per family caps exact paired two-sided sign-flip tests at $p \ge 0.125$.
3. **Unresolved Contributor Documentation & Untracked Checklist:** `main` (`9fe0dd5`) still holds pre-audit `28d713c` source code, `docs/research-paper-checklist.md` (43 lines) exists only untracked on `codex/verified-findings` (`0/25` checked), `current_state.md` on `a3bf31a` reverted to Dec 6 (`33/33 tests`), `README.md` misstates that Albert et al. lacks an implemented comparator, and `a137c1b`'s M11–M17 log history was dropped during merge `35503c4`.

---

## §1 Complete All-Branch Genealogy & Repository Synchronization Audit

### 1.1 Exact Commit Reachability vs. `origin/codex/unified-research` (`a3bf31a`)

Verified via `git rev-list --left-right --count a3bf31a...<branch>` and `git diff --name-status --diff-filter=D <branch> a3bf31a` (all empty on deletions):

| Branch / Ref | Tip SHA | Unique Commits Behind `a3bf31a` | Commits Outside `a3bf31a` | Primary Authorship & Key Role |
| :--- | :--- | :---: | :---: | :--- |
| `origin/main` / `main` | `9fe0dd5` | 16 behind (`16  0`) | 0 | Utkarsh (`4dbe4b7`–`e0b7874`), Vedant+Codex docs/findings (`ba32921`, `8094e93`, `9fe0dd5`); **`src/` frozen at pre-audit `28d713c`** |
| `origin/vedant/m06-m07-reference-and-replay` | `b2daa71` | 17 behind (`17  0`) | 0 | Vedant1521 + Codex (`57c4004`, `b2daa71`): aligned `RoutingWorkflow("post_drain_admission")` to 12 orders, separated `incident.py`, added `rendered_reply` replay check & 15-blob PASC SHA-1 check |
| `origin/vedant/m08-m10-audit-and-sieve` | `e9385cc` | 18 behind (`18  0`) | 0 | Vedant1521 + Codex (`e9385cc`): stripped 5-pair allowlist, fixed M08 domains, dynamic `padding`, dual release representatives, pinned Sieve `763cd38` check |
| `origin/codex/m06-m10-integration-check` | `1d4e0de` | 14 behind (`14  0`) | 0 | Vedant1521 + Codex (`e3a2537`, `1d4e0de`): merged `b2daa71` + `e9385cc`, added M06 vs M09 `compare_reachable_transitions` cross-check |
| `origin/local_sieve_pasc` | `a137c1b` | 12 behind (`12  0`) | 0 | Virat Gupta + Antigravity + Codex/contributor reviews (`52ac4a1`..`a137c1b`): M11–M14, `heldout_workflows`, `derived.py`, early `real_systems`, `live_agents`, `protocol.md` v1.0/v1.1, `feedback.md`, `execution.md`, `suggestion.md`, 4/1,500 Source-DPOR bug -> 3k/10k fix |
| `codex/verified-findings` | `7480ff9` | 9 behind (`9  0`) | 0 | Vedant1521 + Codex (`c445b1a`, `7480ff9`): fixed 2-level `indirect-disable` bug, prefix-local checked sleep sets, `canon-json/v2`, dynamic `length_matched_metadata`, `verify_findings.py`, `check_writer_scaling.py` |
| `codex/unified-research` | `a3bf31a` | `0  0` | 0 | Vedant1521; Codex (`35503c4`, 76 files `+14697/-47`) + Antigravity (`a3bf31a`, 36 files `+3921/-315`): unified research architecture across M06–M18 |

**Checksums & Artifacts Observed Outside `main`:**
- `codex/verified-findings` holds **untracked** `docs/research-paper-checklist.md` (43 lines, `0/25` items checked), absent from all 7 committed branches.
- Comparing `1d4e0de` vs `a3bf31a` on `docs/m11-pasc-qualification.md`, `scripts/run_m11_pasc_qualification.py`, `src/exhaustive_ref/*`, and `src/checkpoint_replay/incident.py` shows `0` diff (zero regressions on verified M06/M07/M11 assets).

### 1.2 Merge Regressions & Documentation Drift Inside `codex/unified-research` (`a3bf31a`)

1. **Stale `current_state.md`:** Merge `35503c4` kept `7480ff9`'s copy (`blob 5aa59d5`) instead of `a137c1b`'s updated state (`blob 9e4a61b`), so `a3bf31a:current_state.md` still reads `"Last updated: 6 December 2026"`, `"Not Started Yet (M11–M21)"`, and `"33/33 tests passing"`.
2. **Stale `README.md`:** Still claims *"a comparison against a published observer-aware implementation remain[s] open"*, contradicting `ALBERT_ODPOR_CS_OB` already shipped in `a3bf31a`.
3. **Truncated `docs/research-log.md`:** Retains `7480ff9` + appends `35503c4`/`a3bf31a` lines 72–73, but dropped `a137c1b`'s M10 review pass, M11–M14, M17, Dec 8 `feedback.md` v1.1, and Dec 8–9 Source-DPOR 3,000/10,000-seed logs.
4. **Split Findings Narratives:** Both `docs/findings.md` (from `7480ff9`) and root `findings.md` (from `a137c1b`) exist side-by-side with diverging claims, alongside `execution.md`, `feedback.md`, and `suggestion.md`.
5. **Dead `experimental_source` Parameter (`src/dpor_explorer/explorer.py:167`):** `a137c1b`'s Source-DPOR (`source_dpor` + `reopen_prefixes`) was omitted in `35503c4`/`a3bf31a`, leaving `experimental_source` accepted at line 167 but never referenced. `scripts/run_soundness_stress.py:44` (`--experimental-source`) and `tests/test_randomized_dpor_soundness.py:215,251` silently execute plain sleep-set `dfs()` (forced by `inferred and workflow.complete_horizon` -> `use_optimal = False` at `explorer.py:340`).
6. **`depth_limit=2` Shift (`explorer.py:213` vs `7480ff9`):** Changing `fallback` to `truncated and bound < 2` altered `tests/test_guard_regression.py:67-71` (`ThreeWriters` at `depth_limit=2` explores 5 schedules with `swap_probes > 0` instead of `7480ff9`'s 6 schedules / 0 probes).

---

## §2 Reference Literature Benchmarks & Publication Code Standards

Every critique in §3 is measured against verified criteria from the primary literature rather than subjective intuition:

| Reference Paper / Standard | Core Domain & Technical Benchmark | Mandatory Metrics & Engineering Standards to Match | Where Our Current Repo (`a3bf31a`) Falls Short |
| :--- | :--- | :--- | :--- |
| **Abdulla et al. (POPL 2014 / JACM 2017)** | Optimal-DPOR (`Source Sets` + `Wakeup Trees`); 1 trace per Mazurkiewicz trace class in **Nidhugg** | Trace count ($E$), CPU time ($T$), wakeup-tree memory (`exp-mem`), speedup vs classical DPOR, clean external execution via `nidhugg` | `nidhugg_export.py` uses a 4-way `isinstance` switch; `_bitworkflow_c` emits zero `assert(...)` and serializes intra-actor ops; `nidhugg` binary not present or executed (`where.exe` absent). |
| **Albert et al. (JSS 2023)** | Observer-aware DPOR (`ODPOR_{ob+cs}`) in **Nidhugg** (`boundedbuffer`, `lastwrite`) | Traces ($E$), **end-to-end time $T$ including online $I_{cs}$ diamond check cost**, memory; strict Layer 3 non-tie criterion per M02 | `ALBERT_ODPOR_CS_OB` exists in `explorer.py`, but is **omitted** from M17 live workflows (`m17_workflows.py:1323-1329`), `stateless_dpor.py`, and realistic scaled multi-actor portfolios. |
| **Sieve (Sun et al., USENIX OSDI 2022)** | Cluster controller perturbation (`recreate`, `scaleup-scaledown`, `resize-pvc`) with history digests | **10 production K8s operators**, 46 bugs (35 confirmed, 22 fixed), 3.5% false-positive rate; real controller reconciliation | `sieve/` (`763cd38`) only calibrates offline counts; `K8sStagedBackend` is pure Python dicts with `if k == "pvc/rmq-data"` (`staged_backends.py:284-285`); `k8s_http_backend.py` uses in-memory `FastAPI` + `TestClient`. |
| **PASC (Özaytürk & Buzluca, ESEM 2026)** | Homogeneous LLM agents on shared Docker/Git (`_step_lock` + `<peer_activity>`) | **266 SWE-Bench Pro Python tasks** vs single-agent & silent multi-agent baselines (resolve rate, cost/resolved task, destructive edits) | PASC digest extraction is SHA-1 verified (`docs/m11-pasc-qualification.md`), but runtime models run 1-actor mock repos (`fork_ansible_mod_cfg`), `GitStagedBackend` defaults `verify_real_git=False` and stubs `run_tests` (`staged_backends.py:29,143-169`). |
| **Khan (2026, arXiv:2606.17182)** | LLM concurrency levels $L_0$–$L_4$: stale-gen, phantom-tool, causal-cascade, tool-effect reordering; TLA+ + 274 Verus obligations | Verified hierarchy proofs + live reproductions on ByteDance `deer-flow` ($L_0 \to L_1$) and LangGraph `ToolNode` ($L_3$) | `scripts/check_tlc_subset.py:15-30` hardcodes 1 5-boolean TLA+ spec (TLC never executed despite JDK 21 installed); `langgraph_adapter.py` (36 lines) covers only `START -> tools -> END` `ToolNode` + `InMemorySaver`. |
| **RECONTEST (ICSE 2015), CONDIFF (ICST 2025), ParallACT (2026)** | Concurrent test selection & differential cross-version execution; peer order & visibility | Cross-version $|B_1 - T_{01}|$ separated from $D=1$; permutation invariance across representative tie-breaks; primary-artifact parity | M02 primary artifacts (`RECONTEST`, `ConTesa`, `CONDIFF` Zenodo, `AIR`, `PASC` Zenodo checksum) remain uninspected; all 4 dev `reuse_rows` show `|B1|=0`. |
| **AgentCheck (arXiv:2607.11098) & $\tau^2$-bench** | Real MCP protocol servers & dual-control multi-turn agent tool benchmarks | Live MCP `tools/list` / `tools/call` across stateful external servers, structured tool trajectories | `MCPStagedBackend` is an in-memory replay wrapper (O(L²)), lacks real HTTP/stdio MCP execution in benchmarks, and has an actor-attribution bug (`staged.py:424`, `staged_backends.py:354`). |
| **ACM SIGSOFT Empirical Standards & STVR/EMSE Rigor** | Controlled Experiments, Benchmarking, Replication, ACM AE Badging | Prospective preregistered unseen suites, $\ge 15$ interleaved repeats + IQR/BCa CIs + $\hat{A}_{12}$ + RSS, explicit Threats to Validity, 1-command manifest regeneration | Single-shot `heldout_runner.py`, zero unseen confirmatory cases, 1-fork/family LLM trials ($p_{\min} = 0.125$), malformed model outputs excluded (`excluded_from_metrics=True`). |

---

## §3 Ruthless Senior-Reviewer Code Audit of `codex/unified-research` (`a3bf31a`)

### Summary Defect Table (Exact Code Locations)

| Severity | Area | Exact Location (`codex/unified-research` `a3bf31a`) | Verified Hardcoding / Degeneracy | Impact on Paper Claims |
| :--- | :--- | :--- | :--- | :--- |
| **Critical** | **RQ2 / Confirmatory Protocol** | `docs/protocol.md:3`, `runs/a3bf31a-manifest/run/full-suite.json` | `H1–H3` are contaminated development cases; **0 unseen families exist**. All 4 dev `reuse_rows` yield `\|B1\| = 0` (`ratio = N/A`). `timeout_control` exits in `104.26 ms` (`timed_out = false`). | **Blocks M12–M14, M19:** Zero prospective confirmatory evidence for RQ2/RQ3 reuse misses (`\|B1 - T01\|`) or bounded-timeout behavior. |
| **Critical** | **Live LLM Trials (`M17`)** | `src/live_agents/m17_workflows.py:225-431, 460-1267, 1323-1419, 1530-1681`; `real_trials.py:37-50, 361-427`; `staged_policy.py:57-60, 74`; `scripts/run_m17_live_agents.py:162` | Hardcoded `[:forks_per_family]` over **1-element lists** (`fork_4pool_drain_stage`, etc.); hand-crafted template receipts/logs; 1 LLM actor + fixed Python peers; `draw=0` freeze; omits `ALBERT_ODPOR_CS_OB`; `"west-a"` property trigger bug (`L618-626`); drops `"no_tool_call"` (`excluded_from_metrics=True`); `staged_policy` leaks raw `{world_rng, policy_rng, turn, sample_index}` checkpoint JSON as user prompt; zero post-fix live run artifacts in `runs/`. | **Invalidates RQ2/M17 live-LLM claims:** With `n = 1` task/family, sign-flip $p \ge 0.125$; reviewer sees synthetic prompt assembly & missing peer dynamics. |
| **Critical** | **Silent `0.0%` DPOR Fallback (`real_systems`)** | `src/real_systems/stateless_dpor.py:126-150`; `sqlite_backend.py:451-457`; `tests/test_real_systems_dpor.py:136-137` | Silently falls back to `mode="opaque_exhaustive"` unless `isolated_program_length` exists (defined only on `SqliteShardBatchBackend`). Live `run_real_systems.py --scheduler sleep` gave **`0.0%` reduction on all 4 `real_sqlite:routing` rows** (`3->3`, `12->12`, `510.0 ms`); Git disjoint branches regressed `6->6`. | **Breaks RQ1/RQ3 external generalizability:** Legacy "real systems" runner doesn't apply Optimal-DPOR, `TraceRecorder`, or `ALBERT_ODPOR_CS_OB`. |
| **High** | **Stubbed Staged Backends & Actor Bug** | `src/real_systems/staged_backends.py:29, 143-169, 284-285, 347-363`; `src/real_systems/staged.py:92-204, 424, 471-484` | `GitStagedBackend` defaults `verify_real_git=False` & stubs `pytest: passed`; `K8sStagedBackend` hardcodes `if k == "pvc/rmq-data"`; `MCPStagedBackend` replays `0..L` ($O(L^2)$) & `staged.py:424` never sets `active_actor` (defaults to `"mcp_caller"`); `SQLiteStore` rebuilds `:memory:` each commit; `timeout_after_commit` fires deterministically once rather than as a probabilistic/scheduler fork. | **Weakens external realism:** Reviewer inspecting `staged_backends.py` discovers hardcoded mocks beneath the unified engine. |
| **High** | **Per-Workflow BFS Certification & Narrow M15** | `src/dpor_explorer/certification.py`; `schema_cache.py:91-127`; `explorer.py:238`; `runs/a3bf31a-shared-state.json` | `WorkflowReachableDomain` (`max_states=5000`) enumerates concrete workflow states; `SchemaKey` varies with scale `N`; `and not truncated` skips cache on bounded runs; `runs/a3bf31a-shared-state.json` benchmarks **only 1 synthetic workflow** (`H1SharedAdvisorySetWorkflow`, `warm=1.015 ms`, `cold=27.548 ms`, `break_even_runs=12`). | **Limits M15 & scalability:** Cannot transfer certificates from $N=4$ to $N=12$ or scale cleanly beyond finite small domains without symbolic guards $\phi$. |
| **High** | **Disconnected M18 Ranking** | `src/dpor_explorer/ranking.py`; `tests/test_module_e_live_ranking.py:124-152` | Completely unwired from `explorer.py` `_WakeupNode` ordering; evaluated only on an 8-row unit test against `shuffled_score`/`conflict_count` (no `Jev`, GBDT, 20 seeds, or Time-to-First-Bug curves). | **Zero empirical M18 contribution:** Ranking heuristics never actually guide DPOR search or lower TTFB. |
| **Medium** | **Timing Rigor & Reference Independence** | `src/dpor_explorer/heldout_runner.py:125-161`; `heldout_models.py:447,564-590`; `src/exhaustive_ref/heldout_workflows.py`; `explorer.py:167,256` | Single warmup + 1 unbatched call with `gc` active (violates Protocol v2.0 `>= 50 ms`, 15 repeats, BCa CI, RSS); manual `+1` dict in `calibrate_sieve_heldout_ops`; `heldout_workflows.py` subclasses `world.H*Workflow`; dead `experimental_source`; asymmetric `complete_rw_contract`. | **Construct/Conclusion Threats:** Sub-ms measurements noisy; held-out M06 oracle shares code with SUT. |
| **Medium** | **Hardcoded External Exports & Adapter Scope** | `src/dpor_explorer/nidhugg_export.py:236-304`; `scripts/check_tlc_subset.py:15-30`; `src/real_systems/langgraph_adapter.py:1-36`; `src/real_systems/{git,k8s_http,sqlite}_backend.py` | 4-way `isinstance` switch; `_bitworkflow_c` omits `assert` and serializes intra-actor steps; `check_tlc_subset.py` hardcodes 1 5-boolean spec; LangGraph checks only 1 `ToolNode`; legacy `Program` classes default to `if/else` when `policy_fn=None`. | **Partial formal validation:** Neither TLC (`JDK 21` available) nor Nidhugg is actually invoked across the real state machines. |

---

## §4 Target Zero-Hardcoding Generalized Architecture

To generalize across **arbitrary concurrent multi-agent LLM workflows**, eliminate every domain-specific bypass and unify all backends and studies onto one contract:

### 4.1 Operation-Template + Symbolic Guard $\phi$ Certification (`M08` / `M15`)
- **Problem:** Concrete `WorkflowReachableDomain(max_states=5000)` fails for larger $N$ and invalidates `SchemaKey` whenever entity count $N$ changes.
- **Target Architecture:**
  1. Parameterized backend operations expose small bounded **micro-domains** ($k \le 3$ entities, $\le 32$ reachable states, $< 1\text{ ms}$) keyed by `(op_schema_pair, arg_relation, tool_impl_hash, reply_contract_hash, serializer_ver, monitor_hash, guard_spec_hash)`—**invariant to agent/entity count $N$**.
  2. Certify conditional commutativity guards $\phi(s, a_1, a_2)$ (e.g., distinct keys $k_1 \ne k_2$, disjoint shard sets, or non-boundary counters), bridged soundly into full DPOR by tracking `TraceRecorder` scopes `("guard", "monitor", "transition")` dynamically.
  3. Enable `PairCache` lookups even when `bounded_fallback` or depth truncation is active (`SchemaKey` decoupled from concrete horizon), measuring true $N$-transfer cache break-even across $N \in \{4, 6, 8, 10, 12\}$ and asymmetric multi-actor workflows.

### 4.2 Unify `explorer.py` + `stateless_dpor.py` + `M18` Search Guidance
- Remove the silent `mode="opaque_exhaustive"` fallback in `stateless_dpor.py`: either unify every real backend cleanly onto `StagedWorkflow` + `TraceRecorder`, or fail loudly via `InstrumentationRequiredError` unless explicitly permitted via `--allow-opaque-fallback`.
- Clean up `experimental_source` in `explorer.py:167`: either wire `a137c1b`'s verified Source-DPOR (`source_dpor` + `reopen_prefixes`) behind it cleanly or remove the dead flag and route `run_soundness_stress.py` directly through `_WakeupNode` Optimal-DPOR.
- Enforce `complete_rw_contract` uniformly via dynamic `TraceRecorder` (`uninstrumented=True` on any opaque step only), eliminating ad-hoc per-class allowlists in `models.py` and `heldout_models.py`.
- **Wire `M18` directly into `_WakeupNode`:** Accept an optional `WakeupRanker` protocol (`score(prefork_features)`) inside `explore_workflow` to sort newly scheduled wakeup branches using strictly causal pre-fork features (`extract_prefork_features` + conflict density / recency / historical mutation signature without leaking future bug labels or post-fork responses). Evaluate directly on Time-to-First-Bug (TTFB) against FIFO, conflict-count, `Jev`-style heuristics, and 20-seed random baseline!

### 4.3 Authentic Unstubbed Backends & Formal Compilers (`M07` / `M11` / `M16`)
- **`MCPStagedBackend` (`staged_backends.py`):** Fix `active_actor` propagation cleanly through `StagedWorkflow.step()`, replace $O(L^2)$ replay with incremental state snapshots/rollback checkpoints, and test against a real stateful stdio/HTTP MCP test server.
- **`GitStagedBackend` (`staged_backends.py`):** Enable real isolated temp `git worktree` execution by default in confirmatory runs and execute scoped real `pytest` sub-suites (reporting real test return codes and stderr digests, never fabricated `{"summary": "pytest: passed", "rc": 0}`).
- **`K8sStagedBackend` & `sieve/` (`staged_backends.py`, `k8s_http_backend.py`):** Strip `if k == "pvc/rmq-data"` heuristics completely; track canonical K8s `metadata.{uid, resourceVersion, generation, deletionTimestamp}` + ownerReferences across generic resource kinds, backed by Sieve's exact `compare_history_digests()` oracle.
- **Independent Timeout Forking (`staged.py`):** Model `timeout_after_commit` as a genuine scheduler branch choice (`IMMEDIATE_ACK` vs `TIMEOUT_AFTER_COMMIT`) alongside matching vs fresh `idempotency_key` retries instead of forcing 1 deterministic timeout on every commit.
- **`LangGraph` Multi-Step Supersteps (`langgraph_adapter.py`):** Move beyond a 1-node `ToolNode` stub to multi-step stateful graphs (parallel `Send()` fan-out -> reducer -> conditional review/publish gate) backed by real SQLite checkpointing (`SqliteSaver`), exercising Khan's $L_3$ commit-sequencer boundary directly.
- **Generic `nidhugg_export.py` & `check_tlc_subset.py`:** Replace 4-way `isinstance` switches and single-spec TLA+ templates with a generic compiler lowering any finite `BitWorkflow` / tabular transition spec (preserving intra-actor sequencing, cross-actor concurrency, and safety `assert(...)` / invariants) into compilable C (`pthread`) and TLA+/CFG modules verified with real `java -cp tla2tools.jar tlc2.TLC` (JDK 21 locally available) and `nidhugg` (in Linux/Docker).

### 4.4 Schema-Driven M17 Harness & Automated `ForkExtractor`
- Delete `[:forks_per_family]` single-item slices and hardcoded `FORKS` dicts in `m17_workflows.py` and `real_trials.py`.
- **Automated `ForkExtractor`:** Walk common `(minimal, rich)` exhaustive prefix trees across any `StagedWorkflow` + `ReplyContractMutator`, enumerate **100%** of co-enabled cross-actor fork states (with deterministic stratified sampling + IPW weights only when $> 500$), and record explicit exclusion reasons.
- **Clean Structured Prompt Rendering (`staged_policy.py`):** Never serialize raw `{world_rng, policy_rng, turn, sample_index}` internal state into LLM user messages. Render realistic role prompts purely from `CanonicalRequest` (system role, declared OpenAI/MCP `tool_schemas` including `returnSchema`, ordered conversation/tool-observation transcript excluding undelivered inbox items).
- **Multi-Actor Multi-Draw Policies:** Replace single-actor LLM + hardcoded peer bots with independent `LiveLLMPolicy` instances per participating role backed by `DecisionBankV2` (`(request_sha256, sample_index)` across $K \ge 5$ draws), provider HTTP 429/5xx exponential backoff, explicit schema-normalized `D_action` / `D_prose` / `MALFORMED_MODEL_OUTPUT` classification (never setting `excluded_from_metrics=True`), and `ALBERT_ODPOR_CS_OB` comparison on every live workflow.

---

## §5 Protocol v2.1, Experimental Matrix & Statistical Rigor Standards

### 5.1 Prospective Unseen Confirmatory Portfolio (Minimum Matrix)

Freeze **Protocol v2.1** SHA-256 **before** running any confirmatory suite. Every family below must use **unseen tasks** disjoint from inspected `H1–H3` / `Routing` development fixtures:

| Benchmark Axis | Mechanism Coverage | Native Preserved Properties | Controlled Mutation (`ReplyContractMutator`) | Required Failure & Reuse Outcomes |
| :--- | :--- | :--- | :--- | :--- |
| **1. Cloud / K8s Operators** (`Sieve`-class + `cassop-696`-style crash recovery) | Stale generation/UID (`M1`) + crash mid-reconcile (`M3`) | Real `uid`/`rv`/`generation` objects + `compare_history_digests()` | `status_only` vs `+ observedGeneration / owner_uid / capacity` + dynamic byte-matched `_meta_pad` | Must include $|B_0|>0,|B_1|>0$ (shifted witness) and $|B_0|=0,|B_1|>0$ (fallback bypass), NOT all $|B_1|=0$! |
| **2. Shared Git & CI Review** (`PASC`-class + `Async-RBench`-style callbacks) | Out-of-order feed/review (`M2`) + ambient vs commit-bound evidence (`M1`) | Real `git worktree` + real `pytest` + pinned `OutputDigestExtractor` | Minimal receipt vs `+ commit_sha / l3_digest` (+ byte-matched pad) | Measure both `D_action` and $|B_1 - T_{01}|$ across **all** $k!$ (or 24 fixed) v0 tie-break permutations $\Pi$ |
| **3. Multi-Step LangGraph & SQLite/MCP** (Khan $L_0$–$L_4$ + `AgentCheck` / dual-control handoffs) | Parallel batch commit reordering & `timeout_after_commit` (`M3`/`M2`) | SQLite `authorizer` globs + LangGraph `ToolNode` supersteps + MCP HTTP/stdio server | Handoff `revision` / `idempotency_status` / `quota_remaining` (+ byte-matched pad + `schema_only`) | Independent neutral M06 transition verifier + non-circular `30.0s` timeout saturation case (`timed_out=true`) |

### 5.2 Non-Negotiable Statistical & Measurement Rules

1. **Statistical Power in M17:** Minimum **$N \ge 6$ discordant independent forks per domain family** (minimum possible two-sided exact sign-flip $p = 2 / 2^6 = 0.03125 < 0.05$; aim $N \ge 8$–$12$), each evaluated across $K \ge 5$ temperature/seed draws (`DecisionBankV2`) and reported as **separate** fixed-scripted vs bounded-policy vs live-LLM tiers. Apply Benjamini-Hochberg FDR across families.
2. **Protocol Timing Rigor Everywhere (`heldout_runner.py` & `real_systems`):** Match `scripts/measure_product.py` standard in every timing harness: $\ge 15$ randomized interleaved batch repeats ($\ge 50\text{ ms}$/batch), `gc.disable()`, median, IQR, 95% BCa CIs, Vargha-Delaney $\hat{A}_{12}$, Mann-Whitney $U$ / Wilcoxon signed-rank, and `psutil` peak RSS (`tracemalloc` separated cleanly).
3. **Strict Failure Accounting:** Report `MALFORMED_MODEL_OUTPUT`, `NO_TOOL_CALL`, `TIMEOUT_OR_429`, `INAPPLICABLE_RECIPE`, and `NEW_BRANCH_EXPOSURE` explicitly in denominator tables; never mask invalid completions via exclusion flags.
4. **Threats to Validity & Manifest Purity:** Every reported figure/table must regenerate identically from `python scripts/reproduce_from_manifests.py --verify` backed by canonical JSON manifests in `runs/` (containing git SHA, protocol SHA, Python/dep hashes, RNG seeds, provider revisions, and replayable bug witness traces).

---

## §6 Prioritized Execution Roadmap (`P0`–`P5`), Hardware Runbook & Venue Decision Gate

### Verified Local Toolchain Constraints (`11 Dec 2026` Machine Audit)
- **Available locally:** `Python 3.12.13` (`.venv` with `sklearn`, `langgraph`, `psutil` installed), `git 2.55.0`, `uv 0.11.27`, `JDK 21` (`java.exe`), `docker.exe`.
- **Missing locally:** `tla2tools.jar` (downloadable pure JAR to run under JDK 21), `nidhugg` (run inside an Ubuntu/LLVM Docker container or WSL2), `llama-server` / `ollama` (for local GGUF inference on GTX 1650 4 GiB VRAM / 7.35 GiB RAM / ~9.89 GiB free disk—prefer pinned low-cost API endpoints + strict disk-budget Docker cleanup, or a single $\le 2\text{ GB}$ Q4 GGUF only if offline inference is needed).

### Sequential Ticket Plan (`P0` $\to$ `P5`)

- **Phase P0 — Git Unification & Hygiene (Prerequisites):**
  1. Merge `codex/unified-research` (`a3bf31a`) forward cleanly once doc fixes land; bring untracked `docs/research-paper-checklist.md` under version control; unify `docs/findings.md` & root `findings.md`; restore `a137c1b`'s dropped M11–M17 entries into `docs/research-log.md`; sync `current_state.md` and `README.md` with actual code reality.
  2. Delete or wire `explorer.py:167` `experimental_source`; fix `LiveFleetMatchedWorkflow` `"west-a"` bug; make `stateless_dpor.py` fail loudly rather than silently returning `0.0%` `opaque_exhaustive`.
- **Phase P1 — Generalized M08/M15 Certification, Optimal-DPOR Parity & External Checkers:**
  1. Implement Operation-Template micro-domains + symbolic guard $\phi(s, a_1, a_2)$ synthesis & scale-invariant `SchemaKey` caching (working cleanly with bounded truncation).
  2. Run 15-repeat portfolio M15 study across $N \in \{4,6,8,10,12\}$ and multi-actor graphs comparing `EXHAUSTIVE`, `FIELD_RW_DPOR`, `ALBERT_ODPOR_CS_OB`, and `CERTIFIED_OBSERVER_DPOR` (cold + warm cache break-even, total wall time including probe/cert cost, RSS).
  3. Build generic `BitWorkflow` $\to$ `nidhugg` C / TLA+ compilers; download `tla2tools.jar` and execute real TLC + containerized `nidhugg` trace-count parity checks; fix a genuine $\ge 30.0\text{s}$ timeout saturation case in `runs/`.
- **Phase P2 — Unstubbed Real Systems & Neutral Verifiers:**
  1. Fix `MCPStagedBackend` actor attribution & $O(L)$ checkpointing; enable real `git worktree` + real `pytest` runs in `GitStagedBackend`; replace `K8sStagedBackend` hardcoded `pvc/rmq-data` rule with real object/version reconcilers + `sieve` digest verification.
  2. Upgrade `langgraph_adapter.py` to multi-node supersteps + SQLite persistence; wire a real HTTP/stdio MCP test server; eliminate `world.H*Workflow` subclassing in `src/exhaustive_ref/heldout_workflows.py` so M06 transitions remain independently audited (`AST` import guard + differential fuzzing across $\ge 10,000$ seeds).
- **Phase P3 — Unseen Prospective Families, Automated `ForkExtractor`, Multi-Actor M17 & Integrated M18:**
  1. Author unseen confirmatory families spanning Cloud/K8s (`M1+M3`), Git/CI (`M2+M1`), and LangGraph/MCP (`M3+M2`) with genuine `|B0|>0, |B1|>0` and `|B0|=0, |B1|>0` failure modes—verified untouched prior to confirmatory freeze.
  2. Replace single-fork slices with automated `ForkExtractor` ($\ge 6$–$8$ discordant forks/family), multi-actor `LiveLLMPolicy` ($K \ge 5$ draws, clean `CanonicalRequest` prompt surface, `D_prose` + `MALFORMED_MODEL_OUTPUT` metrics, `ALBERT_ODPOR_CS_OB`).
  3. Integrate `M18` `WakeupRanker` into `explorer.py`'s wakeup tree ordering using leakage-free pre-fork causal features; run 20-seed cross-family Time-to-First-Bug evaluation vs FIFO, conflict-count, `Jev`, and random baselines.
- **Phase P4 — Primary Literature Closure & Protocol v2.1 Confirmatory Execution:**
  1. Complete and record primary artifact checks in `docs/m02-challenge-matrix.md` for `RECONTEST` archive, `ConTesa`, `CONDIFF` Zenodo (`10.5281/zenodo.14722292`), `AIR` ICML PDF, and `PASC` Zenodo (`10.5281/zenodo.20276750`).
  2. Freeze **Protocol v2.1** SHA-256, run the full unseen confirmatory suite + live LLM study, save SHA-verified manifests in `runs/`, and validate `heldout_runner.py` under 15-repeat BCa/$\hat{A}_{12}$ instrumentation.
- **Phase P5 — Honest M19 Publication Gate, M20 Clean-Clone Audit & M21 Manuscript:**
  1. Check all `25` items of `docs/research-paper-checklist.md`; verify clean-clone teammate reproduction (`M20`) across independent machines.
  2. Apply strict **M19 Claim & Venue Gate** based strictly on measured confirmatory outcomes:
     - **Strong Systems / SE Conference (`ISSTA` / `FSE` / `ICSE` Track) or Journal (`STVR` / `EMSE`):** Requires verified end-to-end speedup & cache amortization over `ALBERT_ODPOR_CS_OB` on multi-actor unstubbed backends, statistically significant unseen reuse gap $|B_1 - T_{01}| > 0$ (or principled $D_{\text{action}}$ causal sensitivity across $N \ge 6$/family multi-actor LLM runs under tie-break sweeps), AND verified M18 TTFB gain.
     - **Scoped Empirical / Replication / Benchmark Paper (`EMSE` Empirical / `ICST` / `FMSD` / Strong Honors BTech Thesis):** If `ALBERT_ODPOR_CS_OB` ties end-to-end certified DPOR cost or $|B_1 - T_{01}|$ vanishes on tie-break-controlled unseen families, follow M02's mandatory retreat rule cleanly: narrow the contribution honestly to schema-invariant reply-field decision shifts, faithful cross-backend sound instrumentation, and negative/null results without overclaiming.

---

## §7 Concrete Step-by-Step Execution Playbook (Immediate Action Plan: Step 1 to Step 9)

Execute these **9 sequential steps in strict order**—do not run prospective benchmarks or live LLM API sweeps until Steps 1–6 pass their acceptance gates. Never commit directly onto `main` mid-sprint; work on a clean integration branch (`codex/unified-research` or a fresh branch cut from `a3bf31a`) and fast-forward / PR into `main` at verified checkpoints.

### Owner Matrix (Who Does What)

| Step Range | Primary Owner | Support / Verification | Parallelizable? |
| :--- | :--- | :--- | :--- |
| **Steps 1–5** (Repo hygiene, generalized DPOR/M15, real backends, M17 `ForkExtractor`, M18 search integration) | **Vedant + Coding Agent (Codex)** | Run tests + differential checks after every step | Steps 2 & 3 can proceed in parallel after Step 1; Step 6 can run concurrently by humans |
| **Step 6** (Primary paper/artifact inspection: `RECONTEST`, `ConTesa`, `CONDIFF` Zenodo, `AIR`, `PASC` Zenodo) | **Vedant + Virat + Utkarsh** | Log `[VERIFIED-PRIMARY]` excerpts into `docs/m02-challenge-matrix.md` | Yes — start immediately alongside Steps 1–3 |
| **Step 7** (Protocol v2.1 SHA freeze + Unseen Confirmatory & Multi-Model Live LLM runs) | **Vedant + Coding Agent** | Automated manifest verification via `reproduce_from_manifests.py` | **No** — strictly after Steps 1–6 |
| **Step 8–9** (`M19` Venue Gate, `M20` clean-clone reproduction, `M21` manuscript) | **All Team (Virat/Utkarsh for `M20` clean-clone audit)** | Cross-machine SHA parity check against `runs/` | Final sequential release gate |

---

### Step-by-Step Instructions & Acceptance Gates

#### Step 1 — Unify Git State, Rescue Untracked Files & Eliminate Silent Footguns (`P0`)
1. Cut an integration branch from `codex/unified-research` (`a3bf31a`) and merge `origin/main` (`6061868`+) cleanly so `docs/findings.md` and `docs/updated_plan_vedant.md` sit together with all `src/` modules.
2. Copy untracked `docs/research-paper-checklist.md` from `codex/verified-findings` (`C:\Projects Placements\btp`) into version control on that branch.
3. Reconcile docs once: restore `a137c1b`'s dropped M11–M17 history into `docs/research-log.md`, consolidate root `findings.md` vs `docs/findings.md` (archive superseded pilot notes rather than maintaining two contradicting files), update `current_state.md` cleanly beyond Dec 6, and fix `README.md`'s false statement that Albert et al. lacks an implemented comparator.
4. Fix the two immediate silent correctness traps:
   - Wire `explorer.py:167`'s dead `experimental_source` flag to `a137c1b`'s verified Source-DPOR (`source_dpor` + `reopen_prefixes`) or delete the flag and route `scripts/run_soundness_stress.py` cleanly through `_WakeupNode` Optimal-DPOR.
   - Fix `LiveFleetMatchedWorkflow`'s `"west-a"` property trigger (`m17_workflows.py:618-626`) and change `stateless_dpor.py:146-150` from silent `mode="opaque_exhaustive"` fallback to raising `InstrumentationRequiredError` unless `--allow-opaque-fallback` is explicitly requested.
- **Done when:** `git status` shows zero stray untracked checklist files, `run_real_systems.py` raises loudly on uninstrumented legacy paths, and existing tests pass cleanly.

#### Step 2 — Replace Scale-Bound `N` Pre-BFS with Operation-Template $\phi$ Certification & Run Real TLC/Nidhugg (`P1`)
1. Refactor `certification.py` + `schema_cache.py` so operations declare bounded parameterized **micro-domains** ($\le 32$ states) + symbolic commutativity guards $\phi(s, a_1, a_2)$ rather than enumerating concrete $N$-entity `WorkflowReachableDomain(max_states=5000)` graphs. Remove `and not truncated` (`explorer.py:238`) so cached schema certificates also accelerate bounded runs.
2. Expand M15 experiments beyond the single `H1SharedAdvisorySetWorkflow` run in `runs/a3bf31a-shared-state.json`: benchmark across entity scales $N \in \{4,6,8,10,12\}$ and multi-actor graphs measuring cold vs warm break-even, end-to-end runtime (including probe/cert cost), IQR, BCa CIs, $\hat{A}_{12}$, and `psutil` RSS across `EXHAUSTIVE`, `FIELD_RW_DPOR`, `ALBERT_ODPOR_CS_OB`, and `CERTIFIED_OBSERVER_DPOR`.
3. Generalize `nidhugg_export.py` and `scripts/check_tlc_subset.py` from 4-way `isinstance` switches and 1 5-boolean TLA+ template into generic compilers over `BitWorkflow` / tabular transition systems (preserving intra-actor order, concurrency, and `assert(...)` invariants). Fetch `tla2tools.jar` cleanly, run real `java -cp tla2tools.jar tlc2.TLC` verification using installed JDK 21, run `nidhugg` inside a minimal Linux/Docker container (pruning intermediate build layers to protect local disk), and construct a genuine case hitting `timed_out=true` at `30.0s` (`m13.timeout_control`).
- **Done when:** Certificates earned at $N=4$ accelerate $N=12$ runs cleanly with 0 soundness regressions, `nidhugg` & TLC trace counts empirically match `EXHAUSTIVE` outputs, and a genuine timeout control reaches `timed_out=true`.

#### Step 3 — Strip Every Mock from `src/real_systems/` & Enforce True M06 Independence (`P2`)
1. In `staged_backends.py` & `staged.py`:
   - Pass active actor IDs accurately into `MCPStagedBackend` (`staged.py:424`, eliminating `"mcp_caller"` fallback) and replace $O(L^2)$ replay with incremental state snapshots/rollback.
   - Switch `GitStagedBackend` confirmatory runs (`verify_real_git=True`) to execute real temp `git worktree` ops + scoped real `pytest` runs (eliminating fabricated `{"summary": "pytest: passed", "rc": 0}`).
   - Replace `K8sStagedBackend`'s hardcoded `if k == "pvc/rmq-data"` (`staged_backends.py:284-285`) with generic K8s `uid`/`resourceVersion`/`generation`/`deletionTimestamp` + Sieve `compare_history_digests()`.
   - Make `timeout_after_commit` an explicit scheduler nondeterministic branch (`IMMEDIATE_ACK` vs `TIMEOUT_AFTER_COMMIT`) alongside matching/fresh `idempotency_key` retries.
2. Upgrade `langgraph_adapter.py` from a single `START -> tools -> END` `ToolNode` stub to multi-step `Send()` fan-out + conditional review/publish graphs backed by SQLite checkpointing, and wire a live HTTP/stdio MCP test server benchmark.
3. Refactor `src/exhaustive_ref/heldout_workflows.py` so it stops subclassing `world.H*Workflow` directly, enforced via AST zero-cross-import guards and $\ge 10,000$-seed differential testing against `dpor_explorer`.
- **Done when:** `rg` audits over `src/real_systems/` show zero fake `"pytest: passed"`, `"mcp_caller"`, or `"pvc/rmq-data"` shortcuts, and `exhaustive_ref` shares zero transition classes with SUT backends.

#### Step 4 — Author Unseen Confirmatory Families, Automated `ForkExtractor` & Multi-Actor M17 (`P3a`)
1. Create **unseen prospective benchmark tasks** (completely outside inspected `H1–H3`/`Routing` cases) across all 3 multi-mechanism axes (K8s Sieve+crash, Git/CI PASC+async review, LangGraph+SQLite/MCP handoffs), deliberately ensuring non-empty `|B0|>0, |B1|>0` (shifted witness) and `|B0|=0, |B1|>0` (fallback bypass) behaviors rather than `|B1|=0`.
2. Delete `[:forks_per_family]` 1-item truncations (`m17_workflows.py:1530-1588`) and hardcoded `FORKS` (`real_trials.py:37-50`); replace with an automated **`ForkExtractor`** enumerating **$\ge 6$–$8$ discordant forks per family** evaluated over all $k!$ (or 24 fixed) v0 tie-break permutations $\Pi$.
3. Clean up `staged_policy.py` prompts so agents receive strictly `CanonicalRequest` messages + `tool_schemas` (zero `{world_rng, policy_rng, sample_index}` leaks), switch peers from Python bots to multi-actor `LiveLLMPolicy` instances backed by `DecisionBankV2` across $K \ge 5$ draws, add HTTP 429/5xx retries, wire `ALBERT_ODPOR_CS_OB` into `_run_all_explorers_on_live_workflow`, and count `D_action`, `D_prose`, `MALFORMED_MODEL_OUTPUT`, and `TIMEOUT_OR_429` without hiding failures via `excluded_from_metrics=True`.
- **Done when:** Every confirmatory family exposes $N \ge 6$ independent forks, mock-transport + single-task live smoke checks verify zero prompt leakage, and both `CERTIFIED_OBSERVER_DPOR` and `ALBERT_ODPOR_CS_OB` execute across all live workflows.

#### Step 5 — Connect `M18` Learning Directly Into `_WakeupNode` & Benchmark TTFB (`P3b`)
1. Pass a leakage-free `WakeupRanker` hook directly into `explore_workflow`'s `_WakeupNode` ordering using purely causal pre-fork features (`extract_prefork_features` + permutation negative controls verifying zero post-fork label/response access).
2. Evaluate **Time-to-First-Bug (TTFB)** and witness discovery curves on unseen families comparing FIFO, conflict-count, `Jev`-style heuristics, learned rankers (logistic/GBDT), and 20-seed random orderings.
- **Done when:** M18 ranker integration inside `explorer.py` is exercised on real multi-family bug searches and achieves verified TTFB / permutation-control reporting.

#### Step 6 — Close M02 Primary Literature & Artifact Verification (`P4a` — Human Reading Task)
1. Download/open the open primary sources flagged in `docs/m02-challenge-matrix.md` and `docs/research-paper-checklist.md`:
   - `RECONTEST` archive + `§V-F` / `Table II`,
   - `ConTesa` (`tingting703/ConTesa`),
   - `CONDIFF` Zenodo (`10.5281/zenodo.14722292`) + `§III Fig. 2` / `Table I`,
   - `AIR` ICML PDF,
   - `PASC` Zenodo (`10.5281/zenodo.20276750`) parity + `Albert et al. §5 Table 3` + `Khan §§IV-J/V-L`.
2. Upgrade every `[UNVERIFIED / REPO-SUMMARY]` cell in `docs/m02-challenge-matrix.md` to `[VERIFIED-PRIMARY]` with exact artifact/table quotes.
- **Done when:** Zero unverified precedent claims remain before Protocol v2.1 freeze.

#### Step 7 — Freeze Protocol v2.1, Run Full Prospective + Live LLM Campaign & Archive Manifests (`P4b`)
1. Update timing loops in `heldout_runner.py` & `real_systems` harnesses to match `scripts/measure_product.py` (`>= 50 ms` batching, $\ge 15$ interleaved repeats, `gc.disable()`, `psutil` RSS, IQR, BCa 95% CIs, Wilcoxon / Mann-Whitney $U$, $\hat{A}_{12}$, BH FDR).
2. Tag and **freeze Protocol v2.1 (`docs/protocol.md`)** in git **before** launching confirmatory execution on the unseen families.
3. Supply pinned live model API credentials in gitignored `.env` covering **at least 2 distinct model families/revisions** (`DecisionBankV2` caching every response digest), execute the full confirmatory + live LLM + M15 + M18 suites once under the frozen protocol, commit manifests/traces (keeping secrets and large binary dumps out of git), and run `python scripts/reproduce_from_manifests.py --verify`.
- **Done when:** All tables, figures, CIs, RSS numbers, and bug witness traces regenerate deterministically from committed `runs/` manifests in one command.

#### Step 8 — Pass `docs/research-paper-checklist.md` (25/25), Execute `M20` & Apply `M19` Venue Gate (`P5a`)
1. Complete all `25` checks in `docs/research-paper-checklist.md`. Have **Virat or Utkarsh** clone the frozen commit fresh on an independent machine (**M20**), run `reproduce_from_manifests.py --verify` + core test suites, and sign off SHA parity.
2. Apply **M19 Claim Lock** honestly using only verified confirmatory numbers:
   - **High-bar Systems/SE (`ISSTA` / `FSE` / `ICSE` / `STVR` / `EMSE`):** Requires verified end-to-end speedup & cache amortization over `ALBERT_ODPOR_CS_OB` on multi-actor unstubbed backends, statistically significant unseen reuse miss (`|B1 - T01| > 0` across tie-break sweeps) or BH-adjusted live-LLM $D_{\text{action}}$ sensitivity ($N \ge 6$/family), AND verified M18 TTFB gain.
   - **Scoped Empirical / Benchmark / Replication Fallback (`EMSE` Empirical / `ICST` / `FMSD` / Honors BTech Thesis):** If `ALBERT_ODPOR_CS_OB` ties end-to-end cost or unseen `|B1 - T01|` disappears under tie-break controls, honor M02's pre-committed retreat rule without spinning: frame the contribution around sound cross-backend instrumentation, causal reply-field sensitivity, and honest null/tie-break findings.

#### Step 9 — Draft Manuscript Strictly from Verified Manifests (`M21` / `P5b`)
1. Follow `docs/research-writing-guide.md`: write every metric directly from verified `runs/` manifests, strictly separate `fixed_calls`, `observation_policy`, and `live_continuation` tables as well as `Native` vs `Adapted` vs `Synthetic` labels, and include explicit Construct, Internal, External, and Conclusion **Threats to Validity**.

---

## References (Existing Repository Anchors on `main`)
- [M01–M21 Milestones](milestones.md)
- [Technical Plan](plan.md)
- [Research Log](research-log.md)
- [Findings Audit](findings.md)
- [First-Paper Roadmap](first-paper-roadmap.md)
- [Research Ideation](research-ideation.md)
- [Research Writing Guide](research-writing-guide.md)
