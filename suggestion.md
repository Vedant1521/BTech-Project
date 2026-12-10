## Part 1: Why Current Code Cannot Generalize to Multi-Agent LLM Workflows (Every Root Cause Found)

Across `main` (`ba32921` / `28d713c`), `codex/m06-m10-integration-check` (`1d4e0de`), and `origin/local_sieve_pasc` (`b4e3bc1`), six structural barriers block generalization and paper-level credibility:

1. **Domain-Locked Runtime & Synchronous String-Label Dispatch:**
   * `BusinessSnapshot` hardcodes 6 cloud routing fields (`eligible`, `elig_gen`, `route_ver`, `active_route`, `pending_effects`, `resource_backing_rev`), forcing `IncidentReplayRuntime` to stuff raw state into an untyped `workflow_state: Any` escape hatch.
   * `PilotRuntime` hardcodes 4 actors (`maintenance`, `capacity`, `traffic`, `gateway`), 4 endpoints (`S1–S4`), and an `if/elif action == ...` dispatcher.
   * `_PairedRuntime` embeds policy inside `enabled_actions()` (`~/.codex/worktrees/m06-m10-integration-check/btp/src/dpor_explorer/pilot_m10.py`): calling `maintenance_action(...)` during successor listing makes it structurally impossible to plug in stochastic/remote LLMs or multi-tool turns.
   * `DecisionBank` stores only 1 action string per hash, omits `system_prompt`, ordered OpenAI/MCP messages, `tool_schemas` (including `return_schema`), `sample_index`, and token/error telemetry, and only checks pre-picked actions instead of driving reactive branching.
2. **Hand-Coded EventFootprint Strings & Uncertified Shortcuts:**
   * `~/.codex/worktrees/m06-m10-integration-check/btp/src/dpor_explorer/models.py` hand-writes `field_reads`/`field_writes` strings per action name, manually duplicating M06 state machines (`CloudState` vs `ReceiptState`) instead of sharing a neutral SUT tested differentially.
   * `origin/local_sieve_pasc` reverts to `_CERTIFIED_COMMUTING_TAGS`, omits `fp.instrumented` conservative fallback, wraps M06 directly in 8/8 `Matched*` classes (`self._inner = H*Workflow(...)`), violating M06 independence), omits `bounded_fallback` (so `depth4 204 -> 1` on `k4_s2_faulty0` only passed because the bug sat on `shard_0`), omits `git_head` from H3b's `T_run_l3_pytest` footprint in `reuse_mode`, and hard-codes toy strings for Sieve and PASC (`"ansible_c0+m0"`, manual `+1` dict edits in `calibrate_sieve_heldout_ops`).
3. **Verified Cross-Step Soundness Bug (`indirect-disable`) + $O(2^N)$ Pre-BFS in `1d4e0de`:**
   * Soundness bug found in BOTH `certify_swap` and `explorer.py`: When `A_block` sets `blocked=True`, `B_enable` sets `b1_done=True`, and `B_bug` fires when `b1_done` and not `blocked`, `certify_swap` checks only co-enabled states and terminal post-2-step states (missing intermediate `enabled(s_b)` containing `B_bug`), falsely certifying `(A_block, B_enable)`; meanwhile `FIELD_RW` / `COARSE_RW` see disjoint writes `{blocked}` vs `{b1_done}`. Result verified by test: `Exhaustive` finds 1 bug in 3 schedules, while `COARSE_RW`, `FIELD_RW`, and `CERTIFIED_OBSERVER` all explore 1 schedule and report 0 bugs!
   * `ReachableSwapDomain` $O(2^N)$ bottleneck: Running full-graph BFS upfront before DPOR starts makes `1d4e0de` slower than `EXHAUSTIVE` on all 13 M09 pilot cases (`2.1x–3.8x` slower), `1,632x` slower than `FIELD_RW_DPOR` at `N=12` commuting writers (`2,262.05 ms` vs `1.39 ms`, spending `99.94%` in certification), and wastes `certification_ms` completely whenever `bounded_fallback` triggers. It also aborts certification for the **entire workflow** if any single transition has not `footprint.instrumented`, and cannot record multi-recipient observations.
4. **Framed RQ2 / B1 – T01 Interventions (`pilot_m10.py` & `heldout_runner.py`):**
   * `_check_only_receipt_changed` hardcodes `.pop("eligible_count")` and `.pop("metadata_value")`, relying on both ASCII keys happening to be 14 bytes (`0 <= metadata_value <= 9`).
   * Schedule reuse uses brittle `tuple[str, ...]` actor lists (`choices[0]` in `origin/local_sieve_pasc`), and `reuse_mode=True` across `H1–H3b` flips the safety polarity of all 4 workflows to guarantee `|B0|=0, |B1|=1` (`0` cases with `|B0|>0`).
5. **Missing Async Transport, External Native Backends & Strong Baseline (M09):**
   * Synchronous 1-step `step_with_footprint` cannot model real multi-agent boundaries: parallel LLM batch calls (`LangGraph ToolNode`), unlocked `query()` + `_step_lock` bash + one-shot `DigestBoard` (PASC), or non-atomic `dispatch -> commit -> timeout_after_commit -> retry(idempotency_key)`.
   * No faithful Albert et al. (JSS 2023) (`ODPOR_{cs+ob}`) comparator or Nidhugg/TLA+ translation check exists to validate Layer 3 honestly.
6. **Statistical, Contamination & Reproducibility Deficits (M12, M13, M17–M21):**
   * `docs/protocol.md` v1.0 was committed in the exact same commit (`b4e3bc1`) as its results and breached its own §5.2 (`1` vs `100%` forks) and §5.3 (`timeout_s=0.00005`, 50 microseconds).
   * Single-shot sub-ms timings lack repeats/IQRs/CIs; certification cost in `heldout_runner` is dumped into unrelated families; there are zero within-order stochastic repeat baselines (M17), zero persisted JSON run manifests / witnesses (`runs/`), and no `pyproject.toml`/`uv.lock`.

---

## Part 2: Unified Production & Research Architecture Plan (6 Sequential Phases)

Build one shared, generalized pipeline cleanly across the 3 existing evidence tiers (`fixed_calls`, `observation_policy`, `live_continuation`). Do not patch around hardcoded toys—replace the substrate once cleanly.

### Phase 1: Reconcile Git & Freeze Clean Soundness + M15 Certification Foundations
**Goal:** Eliminate the branch split, fix the `indirect-disable` soundness bug, and eliminate $O(2^N)$ pre-BFS before touching `M11–M17`.

1. **Create a clean integration branch combining verified fixes (`ba32921` + `1d4e0de` + salvage):**
   * Merge `codex/m06-m10-integration-check` (`1d4e0de`) + `docs/plan.md` (`ba32921`) + untracked `docs/research-paper-checklist.md`.
   * From `origin/local_sieve_pasc` (`b4e3bc1`), salvage only `.gitignore` and `explorer.py` execution metrics (`tool_calls`, `first_witness_ms`, `timed_out`, `explored_states_at_cutoff`, plus fixed `tracemalloc` guard + `psutil` peak RSS). Discard `_CERTIFIED_COMMUTING_TAGS`, `reuse_mode` flips, and `self._inner` `heldout_models.py` wrappers.
   * Retire `protocol.md` v1.0 explicitly as invalidated pilot exploration in `docs/research-log.md`; do not run confirmatory benchmarks until Phase 5 freezes Protocol v2.0.
2. **Fix the 2-Level Soundness & `indirect-disable` Bug (`certification.py` + `explorer.py`):**
   * In `certify_swap`: Check intermediate-state enabledness delta across every state $s$ where $a, b \in \text{en}(s)$ (with $E_a = \text{en}(s) \setminus \{a, b\}$, $E_b = \text{en}(s_a) \setminus \{b\}$, $E_{ba} = \text{en}(s_b) \setminus \{a\}$):
     * $(E_b \setminus E_a) \subseteq E_{ab}$ and $(E_{ba} \setminus E_a) \subseteq E_{ba}$ (forbids an action enabled in the middle from being silently disabled by the partner);
     * $(E_b \setminus E_a) = (E_{ba} \setminus E_a)$ and $(E_b \setminus E_a) = (E_a \setminus E_{ab})$ (preserves disabling symmetries while still permitting join barriers);
   * Support multi-recipient observations `(recipient, canonical_bytes)` sorted/ordered across all emitted channels rather than collapsing to 1 `fp.recipient`.
   * Upgrade `explorer.py` to Optimal-DPOR (`WakeupTree`, Abdulla et al. JACM 2017 / Albert et al. JSS 2023):
     * Replace flat `backtrack_sets` with ordered prefix-closed `WakeupNode` trees so backtracking paths follow $\$v = \text{notdep}(i, E[0..j]) \cdot \text{action}(j)\$$ cleanly without sleep-set dead-ends.
     * Store `(actor, transition_key)` in `local_sleep` and check independence at the current state $s$ (never stale ancestor footprints).
     * Maintain incremental bitmask happens-before `hb_bits` ($O(L)$ per push instead of $O(L^3)$).
     * Use per-actor finite unrolling bounds where natural (preserving exact DPOR soundness without global-depth restarts), and when a global `depth_limit` hits `BOUND_REACHED`, backtrack selectively along the active prefix stack rather than restarting from depth 0; when `certification_enabled=False`, fall back to sound `FIELD_RW_DPOR` rather than `EXHAUSTIVE`.
   * Add `IndirectDisableBug` (3-actor) and `TwoActorIndirectDisable` immediately to `tests/` as mandatory regression gates.
3. **Replace $O(2^N)$ `ReachableSwapDomain` with Operation-Template Micro-Domain Certification + M15 Cache:**
   * Instead of enumerating $2^N$ workflow states upfront, export a small bounded micro-domain ($k \le 3$ entities, $\le 32$ states, $< 0.5\text{ ms}$) per parameterized backend operation schema (e.g., `kv.set_add(col, k)`, `kv.claim(token)`, `k8s.patch(res, rv)`, `git.commit(path)`).
   * Prove/certify commutativity over that micro-domain (with an optional conditional guard $\phi(s, \text{args}_a, \text{args}_b)$ like `k1 != k2` or `stock != 1`), bridged soundly into the full workflow whenever dynamic `guard_reads`, `monitor_reads`, and third-actor reads/globs remain dependent in DPOR!
   * For uncached custom/ad-hoc ops, do zero upfront BFS—fall back to dynamic `FIELD_RW_DPOR` + on-demand single-state $I_{\{cs\}}$ probe on collision.
   * Add M15 Certificate Cache keyed by SHA-256 of `(op_schema_pair, arg_relation, tool_impl_hash, schema_hash, reply_contract_hash, serializer_ver, monitor_hash, guard_hash, domain_slice_spec)`, with 6 single-bit invalidation unit tests mutating each component to prove cache misses trigger fresh re-certification.

### Phase 2: Build the Framework-Agnostic Runtime, `DynamicFootprintTracer` & Real Backends
**Goal:** Eliminate every `if action == ...` dataclass simulator; let any stateful tool-using multi-agent workflow run cleanly under identical snapshotting and DPOR.

```text
Neutral WorkflowSpec + SafetyMonitor (workflow_specs/, 0 DPOR/Ref imports)
  ├──▶ [M06] exhaustive_ref (Raw unwrapped WorldBackend + independent DFS)
  └──▶ [M07/M09/M17] AgentRuntime (4-stage async transport + 4-part ExecutionSnapshotV2)
         ├── decides via AgentPolicy (FixedCallPlan | ClosedPolicy/BankV2 | LiveLLMPolicy)
         └── executes via ToolInterceptor + DynamicFootprintTracer
                └── WorldBackend (SqliteKV | GitWorktree | K8sState | MCP | LangGraph)
```

1. **Neutral Three-Package Separation (Solving M06 Independence Forever Without Copy-Paste):**
* `src/workflow_specs/` imports neither `exhaustive_ref` nor `dpor_explorer`. Safety invariants live outside tool execution in a standalone `SafetyMonitor` protocol (`check_transition(monitor_state, event, backend_before, backend_after, agent_snap)`).
* `src/exhaustive_ref/` (M06, AST-verified zero `dpor_explorer` imports) executes `WorkflowSpec` directly on raw unwrapped backends, plus closed-form permutation checks on small pilot topologies.
* `src/dpor_explorer/` (M09) wraps the identical `WorkflowSpec` in `DynamicFootprintTracer` proxies. Comparing `exhaustive_ref` vs `dpor_explorer(EXHAUSTIVE)` tests instrumentation parity cleanly with zero copy-pasted transitions!


2. **Four Explicit Schedulable Transition Stages (True Async Concurrency):**
* `AgentDecide(actor)`: Runs *only* inside `step()`, never inside `enabled_actions()`. Reads only actor's delivered `CanonicalRequest` (`field_reads={agent_ctx:actor}`), emits a structured `AgentDecision(tool_calls: tuple[ToolCallRequest, ...], assistant_text, stop_requested, stop_reason)`, supporting `0`, `1`, or `N` parallel calls per turn.
* `ToolDispatch(actor, call_id)`: Checks lock groups (e.g., `pasc_step_lock` for fused shell+commit) and backend dispatch preconditions. Either commits atomically (`is_atomic`) or stages a `PendingEffect`.
* `EffectCommit(effect_id)`: Applies split-commit mutations and deterministically models `timeout_after_commit` (world mutates, caller later receives timeout + chooses matching vs. fresh `idempotency_key` on retry).
* `ObservationDeliver(recipient, channel)`: Supports (a) FIFO queues, (b) LangGraph Pregel superstep join barriers (dispatch parallel tool calls in arbitrary order, return `ToolMessage` list strictly in issuance order after all finish), and (c) PASC shared feed (`DigestBoard.set` + `PeerActivityBuilder.build_for` draining `CommitTracker` bookmarks & clearing one-shot board slots).


3. **Automatic `DynamicFootprintTracer` (Zero Handwritten `EventFootprint` Strings):**
* Runs 3 scopes per transition: `TracerScope("transition")` (`reads`, `writes`, `globs`, `algebraic_ops`, `recipient_observations`), `TracerScope("monitor")` (`monitor_reads`), and `TracerScope("guard")` (non-short-circuiting / AST-sliced per-actor `guard_reads`, eliminating the `indirect-disable` gap inside `FIELD_RW_DPOR` too!).
* Alias resolution: Resolves symlinks/secondary keys *before* recording keys.
* Scalar taint + Aggregate globs: `SET_ADD`, `MAP_PUT`, `CNT_INC` record `AlgebraicOps`; if a scalar value escapes into a branch or `recipient_observations` (e.g., `eligible_count`), taint promotes `reads`/`pred:*` automatically! `COUNT(*)` / `len` / `list` / `git status` automatically emit globs.
* Per-action fallback: Only the uninstrumented step gets `fp.uninstrumented=True` (forcing conservative dependence for that step without nuking DPOR across unrelated actions).


4. **`CanonicalRequest` (v2) + `DecisionBankV2` + `ExecutionSnapshotV2` (M07):**
* `CanonicalRequest`: `system_prompt`, ordered `tool_schemas` (including `return_schema`!), ordered OpenAI/MCP messages (`tool_call_id` linked; excluding undelivered ordered_inboxes), `private_memory`, `policy_settings`, `sample_index`, `tool_bundle_version`. Rejects `NaN`/untyped objects; strictly deterministic UTF-8 JSON bytes.
* `DecisionBankV2`: Keyed by `(request_sha256, sample_index) -> AgentDecision` + `canonical_bytes` byte-equality check + `OpenFrontierError` collection + token/cost/provider_revision telemetry.
* `ExecutionSnapshotV2`: Replaces `BusinessSnapshot` with `BackendSnapshot` (`canonical_bytes`, SHA-256 digest, `resource_backing_meta` for hidden UID/ETag/rev checks) + per-channel `ordered_inboxes` + `pending_tool_batches` + split `world_rng_state`/`policy_rng_state` + deep-frozen `remaining_fixed_plan`/`bank_records`. Verified across all 5 negative controls (`omit_inbox_order`, `omit_pending_effects`, `omit_rng_state`, `omit_underlying_resource`, `omit_pending_tool_batch`).


5. **Five Plug-and-Play Real `WorldBackend`s:**
* `SqliteKVWorldBackend`: Uses `sqlite3` `set_authorizer` + SQL predicate parser + `iterdump()`/`backup()` byte snapshots (auto-extracts PK reads/writes vs `WHERE`/`COUNT(*)` globs). Unifies cloud, dispatch, fest, ticket writers, and handoff on real SQL/KV execution.
* `GitWorktreeWorldBackend` (PASC / M16): Native `git 2.55.0` temp worktrees + `git write-tree` + `git status --porcelain=v1 -z` + PASC's pinned `output_digest.py`/`peer_activity.py`/`CommitTracker`/`DigestBoard` (`ae1ee63`) + `git diff-tree` / coverage-derived file footprints (zero Docker image bloat on your 9.89 GB disk).
* `K8sStateWorldBackend` (Sieve / SWEOps-Bench): Canonical Kubernetes object store (`#spec`, `#status`, `#uid`, `#rv`, `#generation`, `#deletionTimestamp`), label-selector globs, watch informer queues, and Sieve's unmodified `compare_history_digests()` oracle.
* `LangGraphWorldBackend` (`uv` Python `3.12.13` venv): Wraps real LangGraph `BaseCheckpointSaver` (`CheckpointTuple` + `put_writes`) + intercepts `ToolNode` parallel `tool_calls` for exact Khan §V-L superstep validation.
* `MCPWorldBackend`: Connects to MCP servers (`tools/list -> ToolSpec`, `tools/call -> ToolOutcome`), supporting both instrumented test-harness servers and conservative (`uninstrumented=True`) black-box servers.



### Phase 3: Generalize Interventions (RQ2), B1 – T01 Reuse & Strong M09 Comparators

**Goal:** Eliminate cherry-picking, 14-byte padding hacks, flipped `reuse_mode`, and weak baseline comparisons.

1. **Declarative `ReplyContractMutator` + Structural Confounder Diff (RQ2):**
* Given `FieldMutationSpec(target_actor, target_action, json_pointer, truthful_extractor, delivery_sinks)` over any tool, automatically build all 5 matched arms:
* `minimal`, `rich`, `byte_identical`, dynamic `length_matched_irrelevant_metadata` (adds `"__meta_pad": "0"*k` matching exact UTF-8 serialized byte difference of `rich` vs `minimal` on any field/value), and optional `schema_only` (isolating `outputSchema` prompt wording from runtime values).


* Replace hardcoded `.pop(...)` checks with recursive RFC-6901 JSON-Pointer `verify_structural_equivalence`: assert world state, monitor, bystander requests, and RNG are byte-identical, and that only pointers inside `delivery_sinks` differ on `target_actor`.
* Normalize LLM tool outputs via schema-typed `canonicalize_tool_call` (`STOP` vs `FAILURE(reason)` separated; tool aliases mapped; `unordered_set` args sorted; ephemeral `call_id`/`nonce`/`timestamp` dropped; `semantic_id` preserved; non-semantic_prose scored separately as `D_prose`).


2. **100% Unbiased `ForkExtractor` (Zero Cherry-Picking):**
* Walk common `(actor, action)` prefixes across `min` and `rich` exhaustive references; enumerate 100% of mutually co-enabled cross-actor pairs (`<= 500` forks, or hash-deterministic stratified sample with IPW weights if `> 500`); log exact exclusions (`single_enabled`, `same_actor`, `lock_serialized`, `history_diverged`, `uninstrumented`).
* Evaluate downstream continuations completely (no `en[0]` shortcut) and report the full 2x2 matrix (`D_action ∈ {0,1} × outcome_diverged ∈ {0,1}`).


3. **Single-Policy `ScheduleRecipe` Engine (B1 – T01):**
* Remove flipped `reuse_mode` completely—`B0` and `B1` share the exact same world logic and reactive policy, differing only in `ReplyContractMutator`. Test all 3 real mechanisms: `fallback-bypass` (`|B0|=0, |B1|>=1`), `shifted witness` (`|B0|>=1, |B1|>=1`), and `repair control` (`|B0|>=1, |B1|=0 -> N/A`).
* Represent recipes as `ScheduleRecipe(turns=(TurnChoice(actor, turn_index, old_action_hint), ...))`:
* Let the reactive policy choose the actor's tool call at runtime; flag `INAPPLICABLE_RECIPE` immediately if `turn.actor` isn't enabled, `NEW_BRANCH_EXPOSURE` if a multi-branch suffix appears after `recipe.turns` (under strict unique-suffix mode), `HARMLESS_DECISION_SHIFT`, or `SAME_ACTION_VIOLATION` (plus adaptive fallback scored as a separate strategy).


* Sweep all `k!` DPOR actor tie-break permutations $\Pi$ ($k \le 4$, or 24 fixed permutations for larger $k$) on `v0` before inspecting `v1`—never hardcode representatives—and compare against an unbiased online random scheduler (`64` seeds picking uniformly from `enabled_actions`, never sampling `b1_enum`).


4. **Implement Faithful Albert et al. (JSS 2023) Baseline (`ALBERT_ODPOR_CS_OB`) + Nidhugg Subset Export:**
* Add `ExplorerMode.ALBERT_ODPOR_CS_OB`: uses the exact same `WakeupTree` ODPOR engine and `DynamicFootprintTracer`, adding observer-mediated write-write pruning (Aronis et al.) plus runtime 2-step $I_{\{cs\}}(s, e_1, e_2)$ context-sensitive diamond probes—charging every probe `step()` to `tool_calls` and `elapsed_ms`. This directly answers M02's test: whether our M15-cached schema certificates actually beat generic observer-aware DPOR end-to-end!
* Add `export_to_nidhugg_c()` over the representable `pthread/struct` fragment (documenting explicit translation boundaries per Plan §5) to independently verify schedule counts on small models.



### Phase 4: Authentic Multi-Domain × Multi-Mechanism Benchmarks (M11, M16)

Move beyond synthetic variations of one stale-read story (`docs/research-ideation.md` line 90) across 4 domains × 3 orthogonal concurrency mechanisms, explicitly keeping `Native`, `Controlled Mutation`, and `Adapted` columns separated:

| Domain & Real Source | Mechanism | Native Preserved | Controlled Mutation (`ReplyContractMutator`) | Adapted Multi-Agent Scope |
| --- | --- | --- | --- | --- |
| **1. Cloud / K8s Operators** • Sieve (`763cd38`): `recreate`, `scaleup-scaledown`, `resize-pvc` • SWEOps-Bench (`70b236b`): `cassop-696` | `M1` (Stale UID/gen) + `M3` (Crash mid-reconcile) | Unmodified `compare_history_digests()` oracle + upstream `cassop-696` pending-pod state | `status_only` vs `owner_uid` / `observedGeneration` / `pvc.status.capacity` (`+_meta` pad) | `K8sStateWorldBackend` splitting `Scaler`, `Storage`, `Reconciler`, `Traffic` |
| **2. Shared Git & Async Review** • PASC (`ae1ee63`): `openlibrary@5069b09`, Python repos • `Async-RBench` | `M2` (Out-of-order feed/callback delivery) + `M1` (Ambient L3 digest vs commit-bound) | `_step_lock` (`shell+commit`), `OutputDigestExtractor`, `DigestBoard`, `PeerActivityBuilder` (287-byte exact match) | `M2`: Swap `DigestBoard.set` vs `PeerActivityBuilder` poll at fixed commits; `M1`: Ambient `"pytest: 2 passed"` vs `tested_commit_sha` + `head_sha` | `GitWorktreeWorldBackend` adding `ReviewerAgent` & merge guard (M16) |
| **3. Dual-Control Customer/Ops Tools** • $\tau^2$-bench (`barres26a`, Telecom env) | `M3` (Dual-control shared device/account races & retries) | Dual-actor shared world (`assistant` + `user` tools natively) & upstream evaluators | `{"status":"ok"}` vs `state_etag` / `lock_holder` / `idempotency_key` | Bounded concurrent `ToolDispatch` / `EffectCommit` vs native alternating turns |
| **4. MCP Server & LangGraph ToolNode** • MCP `CallToolResult` (`AgentCheck` fault model) • LangGraph `ToolNode` (`7ab79f9`) | `M3` (`timeout_after_commit` retry & effect-vs-return ordering) | Real MCP `CallToolResult` schemas (`If-Match` / `ETag`); real LangGraph `ToolNode` superseps | Structured `etag` / `applied_seq` / `idempotency_status` in `structuredContent` | Two concurrent MCP callers + single-parent LangGraph calibration control |

*(Important check-in: Remember `PASC/` and `sieve/` clones are absent here right now—clone them cleanly via sparse/pinned commits from `~/.codex/worktrees/m06-m10-integration-check/btp/docs/m11-pasc-qualification.md` and pin them in manifests while gracefully skipping `test_m11_*` if an offline CI box lacks optional clones.)*

### Phase 5: Protocol v2.0 Freeze, Hardware-Calibrated Live LLMs (M17), M13–M15, & Optional M18

Freeze Protocol v2.0 cleanly in its own commit before running any Phase 5 evaluations:

1. **Rigorous M13 + M15 Measurement Harness (Fixing Timing, Memory, & Timeout Fakes):**
* Calibrate inner batches to `>= 50 ms` per sample with `gc.disable()`, `w=3` warmups, `r=15` repeats in randomized mode order (Latin square), reporting `median + IQR + 95% BCa CI + Vargha-Delaney Â₁₂`.
* Measure both `tracemalloc` (asserting `not tracemalloc.is_tracing()` at start so it never returns `0`) and OS RSS (`psutil.Process().memory_info().peak_wset`).
* Charge per-domain certification `C_cert(d)` separately; evaluate `no_cache`, `cold_cache`, `warm_cache`, and break-even runs `N^*` cleanly.
* Replace `timeout_s=0.00005` with an unpruned scaling case genuinely hitting `30.0s` (e.g., `H1IndependentBatch` at `k=6..7`), keeping `timed_out=True` runs out of `RQ1` signature-equality counts.


2. **Real Live-LLM Fork Study (M17) Calibrated for Your Exact Hardware:**
* Environment setup (`uv` Python `3.12.13` venv): Use `uv venv --python 3.12` (never Python 3.14 for binary ML/LangGraph wheels) holding `jsonschema`, `pydantic`, `langgraph`, `langchain-core`, `scikit-learn`, `numpy`, `scipy`, `matplotlib`, `hypothesis`.
* Local inference path (fits inside `4 GiB` GTX 1650 VRAM, `7.35 GiB` RAM, `9.89 GiB` free disk):
* Run `llama-server.exe` (CUDA prebuilt) (`~150 MB` disk) or Ollama over HTTP (requests, `$0` API cost) with `--parallel 1`, `n_ctx <= 3072`, closing heavy GUI apps during runs and keeping models at `1.5B–3B Q4_K_M GGUF` (do NOT run `7B–8B` or Docker alongside it!):
* Tier 1 (fast repeats): `Qwen2.5-1.5B-Instruct-Q4_K_M` (`~1.1 GB` disk, `~1.6 GB` VRAM).
* Tier 2 (stronger tool calls): `Qwen2.5-3B-Instruct-Q4_K_M` or `Llama-3.2-3B-Instruct-Q4_K_M` (`~2.0–2.2 GB` disk, `~2.8–3.2 GB` VRAM), supporting both `native_tool_calls` and constrained_json GBNF schemas, with deterministic `max_format_retries` + explicit `MALFORMED_MODEL_OUTPUT` terminal status.




* `(Optional cross-check)`: Run the exact same `LiveLLMPolicy` HTTP adapter against a small hosted API model (`<= $5.00` cap, pinned snapshot + `system_fingerprint`).
* Statistical Power & Within-Order Variance (M17):
* Extract `N_F >= 20–24` paired forks across `M >= 4–6` families pre-inference (exact two-sided McNemar test mathematically requires `>= 6` discordant pairs to reach `p < 0.05`).
* For each fork `f`, run `k = 5` (min `3`) replicates per cell `(minimal, AB)`, `(minimal, BA)`, `(rich, AB)`, `(rich, BA)` in randomized complete blocks (defeating API prompt-cache warming).
* Measure unbiased within-order disagreement $W_v(f)$ vs between-order disagreement $B_v(f)$, testing net order signal $\Delta_{\text{order}} = B_v - W_v$ and $\Delta\Delta(f) = \Delta_{\text{order}}(\text{rich}) - \Delta_{\text{order}}(\text{minimal})$ via Exact McNemar + Newcombe CI (binary choices) and Exact Wilcoxon + $\hat{A}_{12}$ + stratified BCa CI (disagreement & violation shifts), clustering conclusions by independent family.




3. **Strict Leak-Proof M18 (RQ4 / Jev) – Conditional Only:**
* Build *only* if M13 confirms genuine scaling bottlenecks and `>= 2` bug classes exist.
* Enforce an allowlisted `PreForkFeatureVector` (AST/unit-tested to reject `obs_ab`, `obs_ba`, `viols`, `bug_id`, `d_label`, fixture names), split strictly via `GroupKFold` by workflow family, compare `Deterministic`, `Random` (`20` seeds), `ConflictHeuristic`, `LogisticRegression`, `Jev/TypeSafe Noul` (cached), and a shuffled-score control, plotting cumulative replay-confirmed bugs vs. both schedules and wall-clock seconds including scoring/API latency, plus PR-AUC / Brier calibration and right-censored Kaplan-Meier curves.



### Phase 6: Reproducibility Pipeline, M02 Closure, M19 Venue Gate & Clean-Checkout M20

1. **Manifest-Backed Artifact Pipeline (zero ephemeral stdout tables):**
* Lock environment with `pyproject.toml` + `uv.lock`.
* Write `runs/<suite_id>/<protocol_ver>/<run_id>/manifest.json` (git SHA, lock SHA-256, origin, `evidence_tier`, timing array, median/IQR, peak RSS/tracemalloc, signatures, input/output SHA-256) and content-addressed `runs/witnesses/<sha256>.json` (full M07 4-part initial snapshot + step trace + independent replay verification).
* Build `reproduce_from_manifests.py --verify` to verify hashes, replay every witness via `exhaustive_ref`, regenerate all LaTeX/Markdown tables and matplotlib SVG/PDF figures (each tagged with provenance + tier), and pass automated byte-tamper tests.
* Complete `docs/revision-evidence-map.md` (linking every paper claim to exact `manifest.json` IDs and automated checks).


2. **Close Remaining M02 Primary Literature Items Before Writing (M21):**
* Commit the full 10-precedent M02 verification matrix into repo docs; inspect the 4 remaining unchecked items logged in `docs/research-log.md:55` (`ConTesa` GitHub `tingting703/ConTesa`, `CONDIFF` Zenodo `10.5281/zenodo.14722292`, `RECONTEST` binary/archival status, `AIR` ICML PDF) and `PASC` Zenodo `10.5281/zenodo.20276750`.


3. **Honest M19 Decision Gate & M20 Clean Reproduction:**
* Have Virat or Utkarsh reproduce cleanly on a fresh git clone (`uv sync --locked`) in 2 phases (`< 30s` smoke + `< 5 min` manifest/table verification using cached LLM banks if API keys aren't present).
* Pick the paper venue strictly from observed results:
* Deterministic offline core only (no M17, methods tie Albert et al.) $\Rightarrow$ **BTech Thesis / Workshop Report** (do not submit to EMSE/STVR).
* Genuine M17 live-LLM signal ($B_v > W_v$) + replicated cross-domain findings + `certified_observer` beats `ALBERT_ODPOR_CS_OB` on M15 end-to-end cost $\Rightarrow$ **STVR / ISSTA / ASE** (methods + empirical paper).
* Genuine M17 signal + external PASC/Sieve/$\tau^2$/MCP validation, but `ALBERT_ODPOR_CS_OB` ties `certified_observer` $\Rightarrow$ **EMSE** (empirical API-sensitivity & schedule-reuse study + M08 certification artifact).
* $W_v \ge B_v$ or null cross-version transfer $\Rightarrow$ **EMSE Negative Result / Calibration Study**.





---

### Your Best Immediate Step Right Now

Start with Phase 1 (Items 1 & 2) before writing new features: sync `main` cleanly with `1d4e0de` + `ba32921`, isolate `origin/local_sieve_pasc`'s salvageable telemetry (`tool_calls`, `first_witness_ms`, `timed_out`) without its broken shortcuts, fix the verified indirect-disable bug in `certify_swap/explorer.py` with tests, and validate M08 micro-domain caching (M15) before building Phase 2's generalized `WorldBackend` + `AgentRuntime`. Say the word when you want to execute Phase 1 cleanly!*
