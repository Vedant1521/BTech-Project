# Deep Audit Findings & Generalization Roadmap (`main`, Audit Branches, and `origin/local_sieve_pasc`)

- **Audit date:** 9 December 2026
- **Target audience:** Researcher & Codex implementation agents
- **Mandate:** Fix every branch-divergence, soundness, hardcoding, circularity, external-validity, statistical, and reproducibility issue documented below — and **after completing fixes, scan the entire repository (`src/`, `scripts/`, `tests/`, `docs/`) for any structurally similar defects** using the Post-Fix Audit Checklist in Section 5 before claiming completion or running final confirmatory experiments.

---

## 0. Verified Git Topology (As of 9 December 2026)

| Branch / Ref | Latest Commit | Author & Timestamp | State vs. `main` & Observed Test Status |
| --- | --- | --- | --- |
| **`main`** / `origin/main` | `ba32921` *(parent `28d713c`)* | Vedant (Dec 8 23:20) | Current checkout (`C:\Projects Placements\btp`). Only adds 13 lines to `docs/plan.md`; **`src/` is still pre-audit Dec 6 code (`28d713c`)**. `python -m unittest discover -s tests -v`: **33 tests pass** (`0.263s`). Plus untracked `docs/research-paper-checklist.md` (0/25 boxes checked). |
| **`vedant/m08-m10-audit-and-sieve`** | `e9385cc` | Vedant/Codex (Dec 7 02:22) | **Unmerged.** Fixed M08–M10 audit issues (`46/46` tests pass). |
| **`vedant/m06-m07-reference-and-replay`** | `b2daa71` *(worktree)* | Vedant/Codex (Dec 7 13:15) | **Unmerged.** Fixed M06/M07 audit + blob-verified PASC Figure 2 check (`42/42` tests pass). |
| **`codex/m06-m10-integration-check`** | `1d4e0de` *(worktree)* | Vedant/Codex (Dec 7 13:17) | **Unmerged.** Merges both branches above + cross-checks M06 vs. M09 transitions (`56/56` tests pass; all 5 M06–M10 scripts exit 0). |
| **`origin/local_sieve_pasc`** | `d74a744` *(also `b4e3bc1`, `28b2692`, `cf1d380`)* | Virat (Dec 7 18:13 – Dec 8 23:23) | **Unmerged.** Branched off pre-audit `28d713c`. Adds M11 (`src/external_cases/`), M12 (`docs/protocol.md`), M13–M14 (`heldout_*`), `derived.py`, `src/real_systems/`, `src/live_agents/`, root `findings.md`, `feedback.md`, `execution.md`. **Never received `1d4e0de`'s fixes**; incompatible with `1d4e0de`; `d74a744` documents active Source-DPOR & backend hardcoding failures. |

> **File naming note:** `origin/local_sieve_pasc` (`d74a744`) already has a root `findings.md` summarizing earlier pre-fix tables under an *"awaiting execution"* warning banner. Keeping this audit at `docs/findings.md` avoids merge collisions while preserving both the problem record and upgrade blueprint on `main`.

---

## 1. Summary of Root Problems Across All Branches

1. **Fragmented unmerged branches (`main` is pre-audit Dec 6 code):** None of `1d4e0de` (`56/56` tests) or `origin/local_sieve_pasc` (`b4e3bc1..d74a744`) has been integrated into `main` (`ba32921`).
2. **Broken / Bypassed Source-DPOR & Unsoundness Even Under Exact Independence (`d74a744` & `1d4e0de`):**
   * On `origin/local_sieve_pasc` (`d74a744:feedback.md`, `explorer.py`, `stateless_dpor.py`), Source-DPOR backtracking **lost real bug signatures on 4 of 1,500 random multi-agent workflows (`seeds 493, 752, 1329, 1392`) even when supplied with the exact semantic independence relation**. Instead of fixing the DPOR backtracking algorithm, `d74a744` defaulted both `explorer.py` and `stateless_dpor.py` to weaker **plain sleep sets** (`experimental_source: bool = False`) + an upfront BFS `reachable_signatures` audit check (`audit_ms`).
   * Meanwhile, **`1d4e0de` (`codex/m06-m10-integration-check`) contains an independently verified two-level `indirect-disable` soundness bug** in *both* `certification.py` (`certify_swap`) and `explorer.py` (all 3 DPOR modes miss a reachable bug in `1` schedule vs. `3` schedules/`1` sig in exhaustive!).
3. **Exponential $O(2^N)$ Upfront Certification Bottleneck (`1d4e0de` & `d74a744`):** Both `1d4e0de:ReachableSwapDomain` and `d74a744:certify_workflow_all_pairs` enumerate the reachable state space upfront before DPOR starts, destroying DPOR's asymptotic benefit on scaled workflows (`N=12` commuting writers takes `2,262.05 ms` in `1d4e0de` vs `1.39 ms` for `FIELD_RW_DPOR`).
4. **Hardcoded Decision Logic, Synchronous Toys & Circularity:**
   * `main` (`28d713c`/`ba32921`) and `1d4e0de` still run hardcoded Python `if/else` policies over synthetic `@dataclass` topologies (`PilotRuntime`, `BusinessSnapshot`, `_PairedRuntime` evaluating `maintenance_action()` inside `enabled_actions()`).
   * Even `origin/local_sieve_pasc` at `d74a744` still leaves hardcoded `if/else` decision rules inside its "real" backends (`git_backend.py` `reviewer`, `k8s_http_backend.py` `reconcile_stale_delete`/`health_monitor`), and its live harness (`src/live_agents/real_trials.py`) locks `LiveRealAgentProgram` to 4 fixed `Fork` templates, forces turn-0 calls, offers only 2 zero-argument (`{}`) tool choices to one actor, and runs scripted peers (`self.peers.next_request`)—it does **not** yet support arbitrary free-form multi-agent LLM workflows.
5. **Broken `M06` Reference Independence & Framed Interventions (`b4e3bc1..d74a744` & `main`):** `heldout_models.py` directly wraps `self._inner = H*Workflow(...)`; `main`/`b4e3bc1` hardcodes/flips `reuse_mode`, cherry-picks forks, peeks at exhaustive schedules for random sampling, and relies on naive sub-ms timing & unclustered statistics.

---

## 2. Detailed Codebase Findings (With Exact Evidence)

### 2.1 Pre-Audit Defects Still Live on `main` (`ba32921` / `28d713c`)
*(Fixed in `1d4e0de`, still broken on `main` today):*
* **Hardcoded swap allowlist bypassing M08:** `src/dpor_explorer/explorer.py:45-53, 81` uses `_CERTIFIED_COMMUTING_TAGS` (`5` hardcoded pairs) without importing `certification`.
* **Faked padding control in M10:** `src/dpor_explorer/pilot_m10.py:287-290, 322-329` sets `pad_dc = {"status": "ok", "target": "S3", "meta": "pad_000"}`, computes `d_pad = 0 if pad_dc == pad_cd else 1` without invoking `PilotRuntime` or `canonical_request_bytes`, and hardcodes `"finish"` instead of `"read_capacity"`.
* **M06 vs. M05 drift:** `src/exhaustive_ref/workflows.py` starts `RoutingWorkflow` with `active_route=()` (`4` orders instead of `12` M05 orders) and collapses M05 `ReceiptProbeWorkflow` actions; `TerminalDeadlockWorkflow` emits unsteppable finish actions.
* **M07 restore loopholes:** `src/checkpoint_replay/runtime.py` compares against a second fresh `runtime_factory()` call instead of the uninterrupted original instance and omits direct `rendered_reply` & post-restore snapshot checks.
* **M08 seed-only domains:** `TicketLabelDomain`, `DispatchClaimDomain`, and `FestWorkersDomain` in `src/dpor_explorer/certification.py` check only `1–2` initial states; `RoutingDCReceiptDomain.all_states()` hardcodes step counter `0` in every tuple.

### 2.2 Remaining Algorithmic & Soundness Bugs in `1d4e0de` (`codex/m06-m10-integration-check`)
* **Two-level `indirect-disable` soundness bug (verified counterexample):**
  * Construct a 2- or 3-actor workflow where `A_block` sets `blocked=True`, `B_enable` sets `b1_done=True`, and `B_bug` is enabled iff `b1_done and not blocked` (emitting a violation).
  * `certify_swap` (`src/dpor_explorer/certification.py:76-251`) checks mutual enabledness of `(a, b)`, end joint state, observations, monitor, and end `enabled(s_ab) == enabled(s_ba)` (both `()`), completely ignoring the **intermediate state `s_b`** where `B_bug` became enabled (`E_b \ E_0 = {B_bug} ⊈ E_ba = {}`) before `A_block` disabled it! It falsely returns `certified=True`.
  * Meanwhile, `FIELD_RW_DPOR` and `COARSE_RW_DPOR` see disjoint writes (`{blocked}` vs `{b1_done}`) because `enabled_actions` guards aren't traced into footprints (`guard_reads`).
  * `explorer.py` only adds `alt in candidates` (already enabled at `depth`), so running `A_block -> B_enable` first **never** explores `B_enable -> B_bug -> A_block`. Exhaustive finds **`3` schedules / `1` violation**, while **`COARSE_RW_DPOR`, `FIELD_RW_DPOR`, and `CERTIFIED_OBSERVER_DPOR` all explore `1` schedule and report `0` violations**.
* **$O(2^N)$ Upfront BFS in `ReachableSwapDomain` (`certification.py:586-647`, `explorer.py:110-113`):**
  * `explore_workflow` computes `certified_workflow_pairs(workflow, bound)` via full reachable BFS *before* DPOR starts.
  * Measured in `1d4e0de`: On all `13` M09 pilot cases, `CERTIFIED_OBSERVER_DPOR` is **`2.1x–3.8x` slower than `EXHAUSTIVE`**. On `N` commuting set-union writers (`N=12`), `FIELD_RW_DPOR` finishes in `1.386 ms` whereas `CERTIFIED_OBSERVER_DPOR` takes **`2,262.054 ms`** (`2,260.609 ms` = `99.94%` spent in certification — **`1,632x` slower**).
  * Even when `bound < workflow.max_depth` forces `bounded_fallback = True` (`explorer.py:299-307`), certification still runs upfront and is discarded (`21.128 ms` wasted at `depth_limit=5`).
  * Any single `not footprint.instrumented` transition aborts certification globally across the entire workflow (`certification.py:614-616`) instead of falling back conservatively only on the opaque step; `certification_enabled=False` falls back to `EXHAUSTIVE` pairs (`frozenset()`) instead of sound `FIELD_RW_DPOR`; and `ReachableSwapDomain` collapses `ActionOutcome` to one recipient (`footprint.recipient or actor`) instead of all recipients.
* **Explorer complexity & horizon issues (`explorer.py`):** Source-DPOR lacks Optimal-DPOR wakeup trees, recomputes `_compute_happens_before` in $O(L^3)$ per step, filters `next_sleep` using stale ancestor `TraceEvent` footprints rather than current-state independence, and restarts `_run_exhaustive` from depth `0` on `BOUND_REACHED`.
* **14-byte padding & `.pop(...)` hardcoding (`pilot_m10.py:340-388`):** `_check_only_receipt_changed` hardcodes `.pop("eligible_count", None)` and `.pop("metadata_value", None)` and enforces `0 <= metadata_value <= 9` solely because `"eligible_count"` and `"metadata_value"` are both 14 ASCII bytes. `_PairedRuntime` hardcodes `enabled_actions()` calling `choice_from_request()` (`maintenance_action`) and forces `_terminated = True` after 1 decision.
* **M06 vs. M09 state-machine copy-paste drift (`models.py` vs `workflows.py`/`incident.py`):** M06 workflows are manually copy-pasted into `models.py` (`CloudState` vs `ReceiptState`), already showing minor drift (`MatchedRoutingWorkflow` omits `allow_r_before_p_only` and `"saved_targets"`), while `compare_reachable_transitions` in `scripts/run_m09_baselines.py` omits `MatchedDispatchWorkflow` and `MatchedFestWorkflow`.

### 2.3 Remaining Findings in `origin/local_sieve_pasc` (`b4e3bc1..d74a744`)
Even after Virat's Dec 8 revisions (`28b2692`, `cf1d380`, `d74a744`), the following confirmed issues remain on `origin/local_sieve_pasc`:
* **Unresolved Source-DPOR soundness failure (`d74a744:feedback.md`, `explorer.py`, `stateless_dpor.py`):** `d74a744` admits Source-DPOR missed bugs on `4/1,500` seeds (`493, 752, 1329, 1392`) even under exact semantic independence. Rather than implementing sound DPOR / Optimal-DPOR wakeup trees or porting `1d4e0de`'s backtracking/boundedness fixes, `d74a744` bypassed Source-DPOR (`use_source = experimental_source`), fell back to weaker plain sleep sets + upfront BFS `audit_ms` (`reachable_signatures`), and kept `certify_workflow_all_pairs` (which still executes full reachable BFS upfront).
* **Explorer regressions vs `1d4e0de`:** `d74a744:explorer.py` lacks `1d4e0de`'s `fp.instrumented` check in `are_dependent`, `bounded_fallback` (when `depth_limit < max_depth` or `BOUND_REACHED`), disabled-alternative backtracking (`after`), empty-`initials` fallback, and `(bound - depth, acc_viols)` visited-state keys (`depth4` reduction on `k4_s2_faulty0` relies on shard `0` being faulty first in DFS). Also in `certification.py`, check whether `d74a744`'s 1-step disabling check (`action_a` enabling `action_b`) catches 3rd-action `indirect-disable` (`E_b \ E_0 <= E_ba`)—verify explicitly and fix both!
* **Unsound perturbation footprint inference (`d74a744:derived.py`):** Toggling single state leaves misses conjunctive enabling guards (`A and B`), losing signatures on `8/1500` (`4/1500` with union) seeds (`feedback.md` line 159). Cannot scale to arbitrary SQL predicates, Git file globs, or HTTP state without explicit `TracerScope` hooks and conservative aggregate/predicate keys.
* **Hardcoded decision rules & fake external models in `M11` / `M13–M14` (`b4e3bc1..d74a744`):**
  * `heldout_workflows.py` (`H1–H3b`), `external_cases/pasc_qualify.py`, and `external_cases/sieve_qualify.py` are hand-coded Python dataclass toys (`H3b` uses cosmetic string `"ansible_c0+m0"`, `calibrate_sieve_heldout_ops` manually injects `+1` into dict counts).
  * `heldout_models.py` directly wraps `self._inner = H*Workflow(...)` across `Matched*` classes (violating M06 independence).
  * `heldout_runner.py` (at `b4e3bc1`) flipped `reuse_mode=True` polarity (`|B0|=0, |B1|=1`) opposite to non-reuse mode, discarded `_audit_m06_forks` to cherry-pick `5` paired forks, hardcoded `rep_default_actors`/`rep_alt_actors`, faked `timeout_s=0.00005` (`50 µs`), and dumped a shared certification time across unrelated families; `tests/test_m11_qualify.py` fails unless gitignored `PASC/` & `sieve/` clones are populated at repo root (unlike `1d4e0de:scripts/run_m11_pasc_qualification.py`, which checks 15 pinned Git blob SHA-1s cleanly on any target checkout path).
* **Residual hardcoding inside `src/real_systems/` & `src/live_agents/` (`d74a744`):**
  * Decision `if/else` branches still live inside real backends (`git_backend.py` `reviewer`, `k8s_http_backend.py` `reconcile_stale_delete` / `health_monitor`, `SqliteRoutingProgram`, `PeerHandoffProgram`).
  * `src/live_agents/real_trials.py` (`LiveRealAgentProgram`) forces turn-0 observation, restricts the single LLM actor (`self.fork.actor`) to choosing between 2 zero-argument `{}` tools (`{"type": "object", "properties": {}}`), keeps all peer actors scripted (`self.peers.next_request`), tests only 4 hardcoded `Fork` entries, and `m17_workflows.py` contained template-renamed fork copies (`fork_django_orm_patch` / `fork_qutebrowser_ui_prefs`).
  * `d74a744:README.md` and `findings.md` hold prior-run metric tables above a warning banner because revised commands in `execution.md` have not been re-executed yet.
* **Protocol & Statistical Gaps (`docs/protocol.md`, `recreating_result_plan.md`, `docs/research-log.md`):**
  * `docs/protocol.md` v1.0 was committed in the same commit (`b4e3bc1`) as its results and breached §5.2 (`1` vs `100%` forks) and §5.3 (`50 µs` fake timeout); `v1.1` still sits atop `origin/local_sieve_pasc`.
  * Missing faithful `Albert et al. (JSS 2023)` (`ODPOR_{cs+ob}`) baseline & `Nidhugg`/`TLA+` validation subset (`M09` / `plan.md §5`), missing `M15` rule-cache invalidation controls, missing multi-turn / multi-agent LLM adapters (LangGraph `ToolNode` + MCP + local Ollama/`llama.cpp` + multi-actor LLM turns), unclosed `M02` primary artifacts (`ConTesa`, `CONDIFF` Zenodo `10.5281/zenodo.14722292`, `RECONTEST`, `AIR`, `PASC` Zenodo `10.5281/zenodo.20276750`), and missing `pyproject.toml`/`uv.lock` + content-addressed `runs/` manifest/witness bundles + tamper-checked table regeneration.

---

## 3. Generalized Architecture Target (Required for General Multi-Agent LLM Workflows)

To eliminate domain-specific `if/else` toys while satisfying `AGENTS.md` Guardrails #1–#6, refactor toward **one unified 3-package runtime + verification pipeline**:

1. **Neutral System-Under-Test (`src/workflow_specs/` + `src/oracles/`):**
   * Zero imports from `exhaustive_ref` or `dpor_explorer`.
   * Separate **tool mechanics (`WorldBackend`)**, **agent policies (`AgentPolicy`)**, **boundary enforcement (`ToolInterceptor`)**, and **safety assertions (`SafetyMonitor`)**. Never embed `if` business-decision branches or invariant violations inside `WorldBackend` effects!
2. **Independent M06 Exhaustive Reference (`src/exhaustive_ref/`):**
   * AST-enforced zero imports from `dpor_explorer`. Runs `WorkflowSpec` directly on **unwrapped raw backends** alongside independent `SafetyMonitor`, plus closed-form/permutation checks on small models (`Routing`, `Dispatch`, `Fest`).
3. **4-Stage Explicit Async Event Boundaries (`AgentRuntime`):**
   * Split transitions cleanly so synchronous coupling never hides concurrency:
     * `AgentDecide(actor)` *(never executed inside `enabled_actions()`!)* -> reads only `actor`'s `CanonicalRequest` (`field_reads={agent_ctx:actor}`), produces structured `AgentDecision(tool_calls: tuple[ToolCallRequest, ...], stop_requested, stop_reason)` supporting `0..N` parallel tool calls.
     * `ToolDispatch(actor, call_id)` -> respects `lock_group` (e.g. PASC `_step_lock`); atomic vs. staged `PendingEffect`.
     * `EffectCommit(effect_id)` -> mutates backend; cleanly simulates `timeout_after_commit` for idempotency/retry tests.
     * `ObservationDeliver(recipient, channel)` -> supports FIFO queues, LangGraph Pregel superstep join barriers (arbitrary tool completion order + issuance-ordered `ToolMessage` return), and PASC feed (`DigestBoard.set` + `PeerActivityBuilder.build_for`).
4. **Automatic `DynamicFootprintTracer` (Zero Hand-Typed `EventFootprint` Strings & Zero Perturbation Guessing):**
   * Execute 3 scopes per transition: `TracerScope("transition")` (`reads`, `writes`, `globs`, `algebraic_ops`, `recipient_observations`), `TracerScope("monitor")` (`monitor_reads`), and `TracerScope("guard")` (non-short-circuiting / AST-sliced per-actor `guard_reads`).
   * **Backends:** `SqliteKVWorldBackend` (`set_authorizer` + SQL predicate parser + `iterdump()` snapshots), `GitWorktreeWorldBackend` (real temporary `git worktree` + `git write-tree` + `git diff-tree` + pinned PASC feed modules), `K8sStateWorldBackend` (typed objects `#spec`/`#status`/`#uid`/`#rv`/`#generation` + label `globs` + Sieve `compare_history_digests`), `MCPWorldBackend` (`tools/list` / `tools/call`), and `LangGraphWorldBackend` (`ToolNode` / `BaseCheckpointSaver`).
   * **Conservative per-action fallback:** Only opaque/uninstrumented steps set `fp.uninstrumented=True`, forcing dependence for that step without invalidating unrelated actors.
   * **Alias resolution & taint tracking:** Resolve aliases before key recording; promote `AlgebraicOp` (`SET_ADD`, `MAP_PUT`, `CNT_INC`) to `reads`/`globs` automatically whenever scalar taint escapes into branches, monitors, or `recipient_observations`.
5. **Sound Optimal-DPOR + Operation-Template Certification + Faithful `Albert et al.` Comparator:**
   * Fix Source-DPOR / upgrade `explorer.py` & `stateless_dpor.py` to **Optimal-DPOR (`WakeupTree`, Abdulla et al. JACM 2017 / Albert et al. JSS 2023)** with current-state sleep-set checks, $O(L)$ incremental bitmask `hb`, per-actor bounds + partial-prefix truncation recovery, and sound `FIELD_RW_DPOR` fallback (when `certification_enabled=False`). Verify on **`3,000+` random seeds** against both `exhaustive_ref` and `sleep_only` + a reference `Source-DPOR` / `Nidhugg` check.
   * Fix `certify_swap` intermediate-enabledness deltas (`(E_a \ E_0) <= E_ab`, `(E_b \ E_0) <= E_ba`, enabling/disabling symmetry) and multi-recipient `ActionOutcome`.
   * Replace $O(2^N)$ `ReachableSwapDomain` upfront BFS with **Operation-Template Bounded Micro-Domain Certification ($O(1)$ in $N$) + `M15` Hash Cache** keyed by `(op_schema_pair, arg_relation, tool_impl_hash, schema_hash, reply_contract_hash, serializer_ver, monitor_hash, guard_hash, domain_slice_spec)` + **6 single-bit invalidation tests** + on-demand local `I_cs` fallback.
   * Add **`ExplorerMode.ALBERT_ODPOR_CS_OB`** (charging every runtime 2-step $I_{cs}(s, e_1, e_2)$ probe to `tool_calls` and `elapsed_ms`) + `Nidhugg`/TLA+ finite-subset cross-check so `RQ3` tests against the strongest observer-aware baseline honestly.
6. **`CanonicalRequest v2`, Multi-Agent `LiveLLMPolicy`, Schema-Driven Interventions & Reproducibility:**
   * Replace 1-string `DecisionBank` with `DecisionBankV2` keyed by `(request_sha256, provider, resolved_model, temperature, prompt_hash, tool_schema_hash, serializer_ver, sample_index)` verifying canonical bytes (`RequestByteMismatchError`) and hard-failing on silent server-side model aliasing! Support multi-actor LLM turns and arbitrary JSON tool arguments (`parameters_schema` + `return_schema`).
   * Build **`ReplyContractMutator`** (`minimal`, `rich`, `byte_identical`, dynamic UTF-8 `length_matched_irrelevant_metadata`, optional `schema_only`) + RFC-6901 **`verify_structural_equivalence`** + schema-typed **`canonicalize_tool_call`** + **100% unbiased `ForkExtractor`** (`<= 500` forks) + single-policy **`ScheduleRecipe`** across all $k!$ tie-break permutations $\Pi$ and online unbiased random sampling (zero `b1_actor_schedules` peeking).
   * Freeze **Protocol v2.0** in its own commit *before* re-running confirmatory & `M17` experiments, lock `pyproject.toml` + `uv.lock`, persist `runs/<suite>/<ver>/<run>/manifest.json` + content-addressed `witness_<sha256>.json`, verify tables/figures via `reproduce_from_manifests.py --verify` + byte-tamper tests, cluster `M17` statistics strictly by **fork/family** (McNemar/Exact Wilcoxon/permutation/BCa CI with `k >= 3–5` repeats per cell and within-order noise floor), and close remaining `M02` primary citations before claiming `M19` venue targets.

---

## 4. Phased Implementation Plan for Codex

### Phase 1 · Branch Reconciliation & Core DPOR Soundness First *(Blocking All Later Claims)*
1. Reconcile `main` (`ba32921`) + `codex/m06-m10-integration-check` (`1d4e0de`) + salvageable backend/M17/metric modules from `origin/local_sieve_pasc` (`d74a744`) on a dedicated clean integration branch (retiring `protocol.md` v1.0/prior invalid `Source-DPOR` numbers transparently in `docs/research-log.md`). Make `test_m11_*` skip cleanly with clear diagnostics if gitignored `PASC/`/`sieve/` clones are absent while preserving 15-blob SHA-1 checks from `run_m11_pasc_qualification.py`.
2. Root-cause the `4/1,500` Source-DPOR failure (`seeds 493, 752, 1329, 1392`), fix `indirect-disable` in BOTH `certify_swap` (intermediate enabledness deltas) and `explorer.py` / `stateless_dpor.py` (Optimal-DPOR `WakeupTree` + current-state sleep checks + `guard_reads` + `fp.instrumented` + `bounded_fallback` + $O(L)$ `hb`), and pass **`3,000+` randomized multi-agent seeds (`failed_instances = 0`)**, `IndirectDisableBug`, `TwoActorIndirectDisable`, and differential `dpor_explorer(EXHAUSTIVE) == exhaustive_ref`.
3. Replace upfront $O(2^N)$ `ReachableSwapDomain` BFS with parameterized operation-template micro-domain certification + `M15` cache + 6 invalidation negative controls, and implement `ALBERT_ODPOR_CS_OB` (`M09` comparator) + optional `Nidhugg` subset exporter.

### Phase 2 · Unified Effect-Only Backends & Multi-Agent Runtime (`src/runtime_core/` & `src/real_systems/`)
1. Remove **all** agent `if/else` decision rules from `sqlite_backend.py`, `git_backend.py`, `k8s_http_backend.py`, `Runtime`, and `workflows`: tools mutate state & emit truthful observations only.
2. Refactor to `AgentRuntime` + `AgentDecide -> ToolDispatch -> EffectCommit -> ObservationDeliver` + `DynamicFootprintTracer` (`SqliteKV`, `GitWorktree`, `K8sState`, `MCP`, `LangGraph`) + standalone `SafetyMonitor` + neutral `workflow_specs/`.
3. Generalize `CanonicalRequest v2` and `DecisionBankV2` (`provider`, exact pinned `resolved_model`, `temperature`, `prompt_hash`, `tool_schemas` including `return_schema`, `sample_index`, multi-tool calls, structured args, strict model-mismatch abort) supporting `FixedCallPlanPolicy`, `ScriptedRulePolicy`, `BankPolicy`, and `LiveLLMPolicy` (supporting both local `llama-server`/Ollama OpenAI-compatible HTTP for resource-constrained hosts and multi-actor/multi-turn hosted APIs).

### Phase 3 · General Interventions (`RQ2`), Single-Policy Reuse (`B1 - T01`) & Multi-Mechanism Benchmarks
1. Replace `pilot_m10.py` `.pop(...)` / `14`-byte padding hacks and `heldout_*` hardcoded wrappers/flips with `ReplyContractMutator`, RFC-6901 `verify_structural_equivalence`, schema-typed `canonicalize_tool_call`, `100%` `ForkExtractor` (no discarded audits or cherry-picked pairs), and single-policy `ScheduleRecipe` evaluated across all $k!$ tie-break permutations $\Pi$ + unbiased online random controls (`B0 > 0`, `B0 = 0`, and `0`-bug `N/A` cases).
2. Remove template-renamed forks (`fork_django_orm_patch`, `fork_qutebrowser_ui_prefs`) and replace with genuinely independent tasks across **4 domains × 3 concurrency mechanisms** (M1 stale state/rev: Sieve + SWEOps-Bench `cassop-696` + PASC Git; M2 async delivery: PASC `DigestBoard` + Async-RBench; M3 dual-control & timeout retries: `τ²-bench` + MCP `AgentCheck` + LangGraph `ToolNode`), ensuring live LLM runs execute against **actual multi-turn backend tool execution** where **all interacting actors** (not just 1 actor on 2 `{}` tools) can run reactive policies/LLMs!

### Phase 4 · Protocol v2.0 Freeze, Statistical Confirmatory Execution (`M12–M18`) & Artifact Pipeline (`M19–M21`)
1. Pin dependencies with `pyproject.toml` + `uv.lock`; commit **Protocol v2.0** *before* executing confirmatory runs (`>= 50 ms` calibrated timing batches, `gc.disable()`, $w=3$ warmups, $r=15$ randomized Latin-square repeats, OS RSS + isolated `tracemalloc`, authentic `>30s` scaling cutoff rather than `50 µs`, exact `C_cert` attribution, uncontaminated split).
2. Run calibrated `M17` paired live trials (`>= 20` genuinely independent forks across `M >= 4–6` families where budget permits, $k \ge 3$–$5$ repeats per cell in randomized blocks, strict `resolved_model == pinned_model`, cluster-appropriate permutation/BCa CI/McNemar/Wilcoxon tests + repeat noise floor $W_v$). If implementing `M18` (`RQ4`/`Jev`), enforce AST-tested `PreForkFeatureVector` allowlists, family `GroupKFold`, latency-inclusive discovery curves, and shuffled-score controls.
3. Persist structured `runs/<suite>/<ver>/<run>/manifest.json` + content-addressed `witness_<sha256>.json`, build `reproduce_from_manifests.py --verify` (with byte-tamper tests), populate `docs/revision-evidence-map.md`, close remaining `M02` primary checks (`ConTesa`, `CONDIFF` Zenodo, `RECONTEST`, `AIR`, `PASC` Zenodo), verify clean-checkout `M20` reproduction, and select final `M19` claims strictly from observed verified metrics.

---

## 5. Mandatory Post-Fix Codebase-Wide Sweep Checklist (For Codex After Fixing Above Issues)

After addressing Sections 1–4, **do not stop**. Audit every file across `src/`, `scripts/`, `tests/`, and `docs/` for any remaining occurrences of the same anti-patterns:

1. **No Hidden Hardcoding or Magic Test Fitting:**
   * Search `src/` and `scripts/` for action-name branching inside runtimes/interventions (`if action ==`, `.pop("eligible_count"`, `.pop("metadata_value"`, hardcoded dict literals like `pad_dc`, `reuse_mode`, hardcoded actor-order tuples passed into reuse checks, `timeout_s=0.00005`, magic `"Z1"`/`"c0"` failure conditions, or renamed copy fixtures).
2. **No Decision Logic Inside Backends / Environments:**
   * Audit every method in `real_systems/` / `WorldBackend`s: confirm `execute_tool()` strictly performs state effects + returns truthful observations, with **zero** `if` branches making an agent's workflow decision (`approve`/`request_retest`/`request_validation`) on the agent's behalf, and verify `enabled_actions()` never calls `AgentPolicy` or LLMs.
3. **No Shared Code Violating M06 Independence:**
   * Audit all `dpor_explorer` / `real_systems` modules to ensure zero `self._inner = <exhaustive_ref class>` wrappers (except explicitly audited differential `EXHAUSTIVE` wrappers checked via `compare_reachable_transitions` / independent raw execution), and confirm AST check enforces zero `dpor_explorer` imports in `exhaustive_ref/`.
4. **Universal Explorer Soundness Verification:**
   * Run randomized multi-agent stress testing (`>= 3,000` seeds including conjunctive guards, intermediate enabling/disabling `indirect-disable`, uninstrumented mixed actions, delayed delivery, and depth cutoffs) requiring `failed_instances = 0` against `exhaustive_ref` AND a semantic reference explorer, plus negative mutation tests proving footprint erasure / broken certification triggers immediate failure.
5. **Replay, Cache & Manifest Integrity Verification:**
   * Verify `DecisionBankV2` rejects byte mismatches, missing entries (`OpenFrontierError`), cross-model/prompt collisions, and model aliases; run all 5 M07 snapshot negative controls across **every** backend (`SQLite`, `Git`, `K8s`, `MCP`, `LangGraph`); run all 6 `M15` cache invalidation mutations; and verify `reproduce_from_manifests.py --verify` fails on any 1-byte tamper in raw manifests/witnesses and regenerates tables without any unrecorded `stdout`-only numbers.
6. **Clean-Checkout & Claim Discipline Check:**
   * Run `python -m unittest discover -s tests -v` on a fresh clone (zero hidden reliance on uncommitted `.env` or missing gitignored `PASC/`/`sieve/` without explicit `skipTest`/clear reproduction instructions), confirm `git status` is clean of secrets/artifacts, and verify every headline number in `README.md`, `current_state.md`, `docs/findings.md`, and `docs/research-log.md` matches the latest post-fix manifest runs.
