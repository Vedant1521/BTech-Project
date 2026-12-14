# Comprehensive Audit Findings, M02 Research Contract & Generalization Blueprint

- **Audit date:** 9 December 2026 (Updated 14 December 2026 for Step 1 unification on `unified/publication-v1`)
- **Canonical status:** Root [`findings.md`](../findings.md) has been archived as a pointer here. See [`baseline-2026-12.md`](baseline-2026-12.md) for the exact 8-branch baseline (`a3bf31a` + `7480ff9` + `9b9e0c6` + `2ed11e0`) and [`revision-evidence-map.md`](revision-evidence-map.md) for verified `35503c4 -> a3bf31a` repairs.
- **Target audience:** Researcher & implementation agents
- **Mandate:** Preserve the entire research context (`M01–M21` contracts, M02 novelty boundaries, verified multi-branch findings, exact algorithmic/statistical equations, and local hardware constraints) so implementation cleanly closes Steps 2–7 across `src/`, `scripts/`, `tests/`, and `docs/`.

---

## Repair status on codex/verified-findings

The dated report below mixes defects, historical measurements and proposed experiments. This branch started at `9fe0dd5` and integrated the tested `1d4e0de` repairs. A Git comparison confirmed that `main` at the starting revision still contained the `28d713c` source tree. The earlier hardcoded allowlist, fake padding, admission and checkpoint defects applied to that starting tree.

| Finding checked | Evidence and disposition on the repair branch |
| --- | --- |
| Indirect disable | Reproduced before editing. All three reduced modes missed the bounded signature and the certifier accepted the pair. The certifier now checks intermediate third-action enabledness. The explorer visits each awake sibling and carries a sleep obligation across a checked local swap. Tests include two and three actors, a shorter horizon, and a shared recipient. |
| Pre-certification and bounds | Exploration no longer builds a full reachable graph to start a search. It checks both orders at the current state, rejects opaque edges locally, and counts the probe time. Decisions can be reused only inside the same exploration at the same state, pair and remaining horizon. An explicit shortened horizon takes the exhaustive path immediately. The historical claim that the old summary dropped the elapsed certification time was inaccurate for `1d4e0de`. |
| Performance and method identity | Exhaustive coverage and runtime cost are separate results. Awake-sibling sleep sets can visit exponentially many prefixes even when just one complete representative survives. The 12-writer development check exposed this cost. The executable comparator is a locally checked sleep-set algorithm. Optimal-DPOR, Albert et al., Nidhugg parity, cross-run M15 template caching and an end-to-end speedup remain open research work. |
| Replay and intervention | New canonical requests identify supplied policy context and delivered messages. The checkpoint retains undelivered queues, remaining fixed calls, bank records and pending requests separately. The staged and atomic incident fixtures remain explicitly synthetic. M10 sizes the placeholder from actual serialized receipts, restricts allowed changes to the designated receipt copies and samples the old scheduler online. |
| Independent model coverage | M09 compares enabled actions, replies, monitor events and terminal state across routing, incident, dispatch and fest. The relaxed publish-before-read routing control is checked separately. Keeping independent M06 and M09 transition implementations is an intentional oracle requirement. |
| Branch-only reports | The separate `d74a744` tree contains the held-out wrapper, `reuse_mode` paths, 50-microsecond timeout and experimental Source-DPOR switch. Those modules do not ship here. This repair does not validate its historical statistics or qualify its live backends. The seeded input generator is reused with attribution for an independent scheduler check. |
| New experiments | Native counterfactual replay, multiple live actors, new Git/SQL/Kubernetes/MCP backends, preregistered held-out timing and independent teammate reproduction need their own artifacts. The existing offline tests provide no measurements for those claims. |

### Repeat the checks

From a clean checkout, run `python scripts/verify_findings.py --record runs/findings-check` using a fresh output directory. Add `--pasc PATH` for the pinned offline PASC artifact. The runner executes the unit suite with 3,000 deterministic seeds, the five milestone scripts, and the writer-scaling check. It records the revision, environment, command, exit code, wall time and output hash for each check. Keep the SHA-256 printed at collection. Run `python scripts/verify_findings.py --verify runs/findings-check --sha256 DIGEST` to check the saved evidence. These are development checks. M20 requires a separate reproducer. [PASC inputs](m11-pasc-qualification.md)

---

## 0. Verified Git Topology (As of 9 December 2026)

| Branch / Ref | Latest Commit | Author & Timestamp | State vs. `main` & Observed Status |
| --- | --- | --- | --- |
| **`main`** / `origin/main` | `8094e93` *(prior `ba32921`, `28d713c`)* | Vedant (Dec 8–9) | Current checkout (`C:\Projects Placements\btp`). Holds `docs/plan.md` Dec 8 addition (`ba32921`), `docs/findings.md` (`8094e93`), and untracked `docs/research-paper-checklist.md` (`0/25` checked), while **`src/` is still pre-audit Dec 6 code (`28d713c`)** (`33/33` tests pass in `0.106s`). |
| **`vedant/m08-m10-audit-and-sieve`** | `e9385cc` | Vedant/Codex (Dec 7 02:22) | **Unmerged.** Fixed M08–M10 audit issues (`46/46` tests pass). |
| **`vedant/m06-m07-reference-and-replay`** | `b2daa71` *(worktree)* | Vedant/Codex (Dec 7 13:15) | **Unmerged.** Fixed M06/M07 audit + blob-verified PASC Figure 2 check (`42/42` tests pass). |
| **`codex/m06-m10-integration-check`** | `1d4e0de` *(worktree)* | Vedant/Codex (Dec 7 13:17) | **Unmerged.** Merges both branches above + cross-checks M06 vs. M09 transitions (`56/56` tests pass; all 5 M06–M10 scripts exit 0). |
| **`origin/local_sieve_pasc`** | `d74a744` *(after `b4e3bc1`, `28b2692`, `cf1d380`)* | Virat (Dec 7 18:13 – Dec 8 23:23) | **Unmerged.** Branched off pre-audit `28d713c`. Adds M11 (`src/external_cases/`), M12 (`docs/protocol.md`), M13–M14 (`heldout_*`), `derived.py`, `src/real_systems/`, `src/live_agents/`, root `findings.md`, `feedback.md`, `execution.md`. **Never received `1d4e0de`'s fixes**; incompatible with `1d4e0de`; `d74a744:feedback.md` & `README.md` document active Source-DPOR & backend hardcoding failures (*"Feedback revision awaiting execution"*). |

> **File naming note:** `origin/local_sieve_pasc` (`d74a744`) already places a root `findings.md` holding earlier pre-fix run tables above a warning banner. Keeping this canonical audit & roadmap in `docs/findings.md` prevents merge collisions while preserving full context on `main`.

---

## 1. Research Contract & `M01 -> M02 -> M03/M05 -> M10` Novelty Rules (Why Shortcuts Invalidate the Paper)

Codex must understand **what makes this paper publishable** (`docs/plan.md`, `docs/milestones.md`, `docs/research-log.md`, `docs/research-ideation.md`) so fixes never optimize for superficial passing tests that violate core research logic:

### 1.1 The Falsifiable Claim (`M01`) & Anti-Confusion Separation (`M02`)
* **M01 Claim:** A test engineer updating a tool used by concurrent agents (`maintenance` draining, `capacity` readying a replacement, `traffic` reading & publishing routes) needs to know: when adding **one truthful optional field** (`eligible_count`) while keeping underlying updates and policies fixed:
  1. *(RQ1 / RQ3)* Does DPOR preserve the exact bounded violation set as exhaustive enumeration?
  2. *(RQ2 & `B1 - T01` Reuse)* Does replaying representative schedules selected on the old version (`B0`) with reactive decisions on the new version (`B1`) still catch every reachable violation (`T01`), or miss bugs (`|B1 - T01| > 0`)?
* **Critical M02 Distinction (`D = 1` vs. `|B1 - T01| > 0`):** Proving a reply field flips an agent's next decision (`D = 1` in the 4-cell paired probe) does **not** prove an old test suite loses coverage (`|B1 - T01| > 0`). Both must be measured cleanly without conflation.
* **3-Layer Novelty Boundary (`docs/research-log.md:14`):**
  * **Layer 1 (ZERO novelty claim — established baseline):** Agents race on shared state, tool replies change agent actions, stale reads cause bugs, and classical/observer POR exists (`Flanagan & Godefroid 2005`, `Lomuscio et al. 2010`, `Basset/TransDPOR`, `GOAL POR`, `CoAgent`, `AIR`, `PASC`, `Sieve & Kivi`, `Clements et al.`, `Servois`, `Khan §§ IV-J, V-L`, `Ren et al.`).
  * **Layer 2 (Empirical Contribution — `RQ2` + `B1 - T01`):** Isolate **one truthful reply-field change** across two legal co-enabled orders holding business updates and caller policy constant, tracing `order -> recipient canonical bytes -> next decision -> monitor outcome` + cross-version suite transfer (`B1 - T01` vs. newly reachable `B1 - B0`).
  * **Layer 3 (Methods Target — `RQ1`, `RQ3`):** Sound observation-preserving DPOR backed by 5-obligation swap certification matching exhaustive signatures (`0` missing, `0` unexpected) **and beating strong observer-aware baselines (specifically `Albert et al.`) end-to-end** (charging certification & replay costs).

### 1.2 Explicit M02 Pre-Committed Retreat Rules & Unresolved Literature Gaps
1. **Layer 3 Retreat Rule:** If a faithful observer-aware comparator (`Albert et al.`) ties or beats our reduction end-to-end—or gains vanish once pre-BFS certification is charged—**retire the speedup/methods claim** and scope the contribution to Layer 2 (reply-field decision & reuse sensitivity) + M08 certification (`docs/research-log.md:13-14`, `docs/plan.md` §2).
2. **M02 Tie-Break Reopen Clause (`docs/research-log.md:14`):** *"Reopen a reuse claim if it depends on how old representatives were chosen."* Since M10 (`dataset_release`) and pilot reuse depend on which representative order (`E->V` vs. `V->E`) was retained, any paper claim **must** evaluate sensitivity across all valid tie-breaks $\Pi$ transparently rather than cherry-picking one representative.
3. **M01/M02 Scripted-Policy Objection (`docs/research-log.md:13`):** *"The strongest objection is that the scripted policy already branches on the count."* A deterministic Python `if count < 3:` branch invites immediate reviewer rejection (*"pre-programmed behavior"*), making **M17 real multi-agent LLM evaluations** (`LiveLLMPolicy` without baked-in threshold rules in prompts) essential for LLM-workflow claims.
4. **M02 Replication vs. Extension Rule:** Check primary works directly (`[VERIFIED-PRIMARY]` vs `[UNVERIFIED / REPO-SUMMARY]`): if an exact precedent exists for a finding, either reproduce it independently or extend it by fixing tool-commit order and varying message-delivery order (`G_deliver_review`).
5. **Unarchived M02 Literature & Artifacts:** `docs/research-log.md:14, 41, 55` saved only a 4-passage summary (`RECONTEST §V-F`/Table II, `ParallACT Table 5`, `CONDIFF Table I`/§III Fig. 2, `Albert et al. §5 Table 3`) while the full 10-precedent `[VERIFIED-PRIMARY]` matrix stayed in chat logs. Four items remain explicitly uninspected before final claims: `ConTesa` GitHub (`tingting703/ConTesa`), `CONDIFF` Zenodo (`10.5281/zenodo.14722292`), `RECONTEST` archive binary, `AIR` ICML PDF, and `PASC` Zenodo checksum parity (`10.5281/zenodo.20276750`).

---

## 2. Verified Defects Across Every Branch (Exact File/Symbol Evidence)

### 2.1 Pre-Audit Defects Still Live on `main` (`28d713c` / `ba32921` `src/`)
*(Fixed in `1d4e0de`, still broken on `main` `src/` right now):*
* **Hardcoded swap allowlist bypassing M08:** `src/dpor_explorer/explorer.py:45-53, 81` uses 5 hardcoded tag strings (`_CERTIFIED_COMMUTING_TAGS`) without importing `certification`.
* **Faked padding control in M10:** `src/dpor_explorer/pilot_m10.py:287-290, 322-329` compares two hardcoded dicts (`pad_dc == pad_cd`), bypasses `PilotRuntime`/`canonical_request_bytes`, and hardcodes `"finish"` instead of `"read_capacity"`.
* **M06 vs. M05 drift:** `src/exhaustive_ref/workflows.py` starts `RoutingWorkflow` with `active_route=()` (`4` orders instead of `12` M05 orders) and collapses M05 `ReceiptProbeWorkflow` actions; `TerminalDeadlockWorkflow` emits unsteppable finish actions.
* **M07 restore loopholes:** `src/checkpoint_replay/runtime.py` compares against a second fresh `runtime_factory()` call instead of the uninterrupted original instance and omits direct `rendered_reply` and post-restore snapshot checks.
* **M08 seed-only domains:** `TicketLabelDomain`, `DispatchClaimDomain`, and `FestWorkersDomain` in `src/dpor_explorer/certification.py` return only `1–2` seed states; `RoutingDCReceiptDomain.all_states()` hardcodes step counter `0` in all 16 tuples.

### 2.2 Remaining Algorithmic, Soundness & Hardcoding Bugs in `1d4e0de` (`codex/m06-m10-integration-check`)
Even though `1d4e0de` fixed the `28d713c` items above (`56/56` tests pass), deep inspection proved **5 major flaws remain inside `1d4e0de`**:

1. **Verified Two-Level `indirect-disable` Soundness Bug (`certification.py` & `explorer.py`):**
   * *Counterexample (verified on both 2- and 3-actor workflows):* Let `A_block` set `blocked=True`, `B_enable` set `b1_done=True`, and let `B_bug` have guard `b1_done and not blocked` (emitting a violation).
   * `certify_swap` (`certification.py:76-251`) checks mutual enabledness of `(A_block, B_enable)`, end joint state, observations, monitor, and **terminal** `enabled(s_ab) == enabled(s_ba)` (both `()`). It completely ignores **intermediate state `s_b`** where `B_bug` became enabled (`E_b \ E_0 = {B_bug} ⊈ E_ba = {}`) before `A_block` disabled it, falsely returning `certified=True`.
   * Simultaneously, `FIELD_RW_DPOR` and `COARSE_RW_DPOR` see disjoint writes (`{blocked}` vs. `{b1_done}`) because `enabled_actions` guards aren't traced (`guard_reads`).
   * `explorer.py:262-269` only backtracks `alt in candidates` enabled at `depth`, so running `A_block -> B_enable` misses `B_enable -> B_bug -> A_block`. **Result:** Exhaustive finds **`3` schedules / `1` bug**, while **`COARSE_RW`, `FIELD_RW`, and `CERTIFIED_OBSERVER` all explore `1` schedule and report `0` bugs!**

2. **Exponential $O(2^N)$ Pre-BFS in `ReachableSwapDomain` (`certification.py:586-647`, `explorer.py:110-113`):**
   * `explore_workflow` calls `certified_workflow_pairs(workflow, bound)` via full reachable BFS *before* DPOR starts.
   * **Measured on `1d4e0de`:** Slower than `EXHAUSTIVE` on all `13` M09 pilot cases (`2.1x–3.8x` slower). On `N=12` commuting set-union writers (`NSetWriters(12)`), `FIELD_RW_DPOR` takes `1.386 ms`, whereas `CERTIFIED_OBSERVER_DPOR` takes **`2,262.054 ms`** (`2,260.609 ms` = **`99.94%` wasted in certification — `1,632x` slower**, scaling `O(N^2 * 2^N)`).
   * Even when `bound < workflow.max_depth` forces `bounded_fallback = True` (`explorer.py:299-307`), upfront certification still executes and discards `certification_ms` (`21.128 ms` wasted at `depth_limit=5`).
   * Any single `not footprint.instrumented` transition aborts certification globally across the entire workflow (`certification.py:614-616`) instead of keeping only that opaque step conservative; `certification_enabled=False` degrades to `EXHAUSTIVE` pairs (`frozenset()`) instead of sound `FIELD_RW_DPOR`; and `ReachableSwapDomain` collapses `ActionOutcome` to one recipient (`footprint.recipient or actor`) instead of capturing all recipients.

3. **Explorer Algorithmic Limits (`explorer.py`):** Source-DPOR lacks Optimal-DPOR wakeup trees (hitting sleep-set-blocked paths), recomputes `_compute_happens_before` in $O(L^3)$ per trace, filters `next_sleep` via stale ancestor `TraceEvent` footprints rather than current-state checks, and restarts `_run_exhaustive` from depth `0` on `BOUND_REACHED`.

4. **Domain-Locked Runtime & `14`-Byte / `.pop(...)` Hardcoding:**
   * `BusinessSnapshot` (`snapshot.py`) hardcodes 6 cloud routing fields; `PilotRuntime` (`runtime.py`) hardcodes 4 cloud actors, 4 endpoints (`S1–S4`), and an `if/elif action == ...` dispatcher; `DecisionBank` stores only 1 action `str` without `system_prompt`, ordered `messages`, `tool_schemas` (`return_schema`), or `sample_index`.
   * `_PairedRuntime` (`pilot_m10.py:243-318`) calls deterministic Python `maintenance_action(...)` **inside `enabled_actions()`** and hardcodes `_terminated = True` after 1 decision.
   * `_check_only_receipt_changed` (`pilot_m10.py:340-388`) hardcodes `.pop("eligible_count", None)` and `.pop("metadata_value", None)` and enforces `0 <= metadata_value <= 9` solely because both ASCII keys are 14 bytes long!

5. **M06 vs. M09 State-Machine Copy-Paste Drift (`models.py` vs. `workflows.py`/`incident.py`):** M06 state machines are manually re-implemented in `models.py` (`CloudState` vs. `ReceiptState`), causing minor drift (`MatchedRoutingWorkflow` omits `allow_r_before_p_only` and `"saved_targets"`), while `run_m09_baselines.py:compare_reachable_transitions` skips `MatchedDispatchWorkflow` and `MatchedFestWorkflow`. Note also `docs/research-paper-checklist.md` line 7 flags the `e9385cc` `Q` admission discrepancy (4 vs. 12 orders).

### 2.3 Remaining & Regression Defects in `origin/local_sieve_pasc` (`b4e3bc1..d74a744`)
Inspecting both `b4e3bc1` and Virat's latest Dec 8 commits (`28b2692`, `cf1d380`, `d74a744`) exposes:

1. **Unresolved Source-DPOR Soundness Bug (`d74a744:feedback.md`, `explorer.py`, `stateless_dpor.py`):**
   * Randomized testing found **Source-DPOR backtracking missed real signatures on `4/1,500` random workflows (`seeds 493, 752, 1329, 1392`) even under the exact semantic independence relation (`Sem`)** while plain sleep sets recovered them.
   * Instead of repairing backtracking (or fixing Optimal-DPOR wakeup trees), `d74a744` defaulted BOTH `explorer.py` (`use_source = experimental_source`) and `stateless_dpor.py` to weaker **plain sleep sets** + full upfront BFS `audit_ms` (`reachable_signatures`), **still omitting** `1d4e0de`'s `fp.instrumented` check in `are_dependent`, `bounded_fallback`, disabled-sibling backtracking (`after`), empty-`initials` fallback, and `(bound - depth, acc_viols)` visited keys—while still running upfront `certify_workflow_all_pairs` BFS!
   * Verify explicitly whether `d74a744:certification.py`'s added 1-step enabling check (`action_a` enables `action_b`) catches **3rd-action** `indirect-disable` (`E_b \ E_0 ⊆ E_{ba}`): it only checks `{action_a, action_b}` mutually enabling each other, leaving 3rd-action `B_bug` unguarded unless fixed per §3.4!

2. **Unsound Perturbation Footprint Inference (`d74a744:derived.py`):** Toggling single state leaves misses conjunctive enabling guards (`A and B`), losing bugs on `8/1,500` (`4/1,500` with `UnionFootprintWorkflow`) random seeds (`feedback.md:159`). Cannot generalize cleanly to SQL predicates, Git globs, or HTTP queries without explicit `TracerScope` hooks.

3. **Framed Synthetic `H1–H3b` & Violated M06 Independence (`b4e3bc1..d74a744`):**
   * `heldout_workflows.py` (`H1–H3b`), `external_cases/pasc_qualify.py`, and `external_cases/sieve_qualify.py` are handwritten synthetic dataclasses (`H3b` uses cosmetic prefix `"ansible_c0+m0"`; `calibrate_sieve_heldout_ops` manually adds `+1` to dict counts). `tests/test_m11_qualify.py` crashes when gitignored `PASC/` & `sieve/` clones are absent (unlike `1d4e0de:scripts/run_m11_pasc_qualification.py`'s 15-blob SHA-1 verifier).
   * `heldout_models.py` wraps `self._inner = H*Workflow(...)` directly across `Matched*` classes (shared M06/M09 code violating `AGENTS.md` #1).
   * `heldout_runner.py` (`b4e3bc1`) flipped `reuse_mode=True` polarity (`|B0|=0, |B1|=1`) opposite to non-reuse workflows (leaving zero `|B0|>0` cases), discarded `_audit_m06_forks` to cherry-pick `5` paired forks, hardcoded `rep_default_actors`/`rep_alt_actors`, peaked at `b1_actor_schedules` for random sampling, faked `timeout_s=0.00005` (`50 µs`), and dumped a lump `certification_ms` onto unrelated families (`H2`, `H3a`, `sequential`).

4. **Residual Backend Hardcoding, Restricted LLMs & Statistical Flaws in `d74a744` (`real_systems/`, `live_agents/`):**
   * Decision `if/else` branches still sit **inside real backends**: `git_backend.py` (`reviewer` / `review_merge`), `k8s_http_backend.py` (`reconcile_stale_delete` / `health_monitor`), `SqliteRoutingProgram`, and `PeerHandoffProgram`.
   * `LiveRealAgentProgram` (`src/live_agents/real_trials.py:53-72`) forces turn-0 observation (`self.fork.observation`), limits `self.fork.actor` to 2 zero-argument `{}` tools (`{"type": "object", "properties": {}}`) over 4 hardcoded `Fork` structs, and keeps **all peer actors hardcoded Python (`self.peers.next_request`)**.
   * `m17_workflows.py` contained template-renamed fork copies (`fork_django_orm_patch`, `fork_qutebrowser_ui_prefs`) giving $n=1$ family, `LazyDecisionBank` collapsed 1 draw into a deterministic policy and allowed silent server-side aliasing (`gemini-2.5-flash -> gemini-3.5-flash-lite` before `check_identity` was added), and `5x5` cross-order comparisons (`25` overlapping pairs) were statistically correlated without family-level clustering or multiple-comparison adjustment.
   * `docs/protocol.md` v1.0 was committed in the same commit (`b4e3bc1`) as its confirmatory results (breaching §5.2 `1` vs `100%` forks and §5.3 `50 µs` cap); `d74a744:execution.md` notes revised measurements are not yet run.

---

## 3. Target Architecture & Algorithmic Blueprint (Generalized Multi-Agent LLM System)

### 3.1 Host Hardware & Dependency Blueprint (Verified Local Environment)
Any general runtime and live-LLM suite must run cleanly on constrained student/research hardware **without** heavy cloud budgets or Docker image bloat:
* **Verified Local Host Specs:** Windows 11, AMD Ryzen 5 5600H (`6C / 12T`), **`7.35 GiB` usable RAM**, **NVIDIA GTX 1650 (`4096 MiB` VRAM, Turing `sm_75`, CUDA `13.1`)**, **`~9.89 GiB` free disk (`C:\`)**, **`Python 3.14.6`** + **`uv 0.11.27`** (`cpython-3.12.13` and `cpython-3.11.15` already cached locally), `git 2.55.0`, `pytest 9.1.1`, `requests 2.34.2`, `Flask 3.1.3`, `psutil 7.2.2`.
* **Critical Environment Constraints:**
  * **Use `uv` `cpython-3.12.13` venv** (not `3.14.6`) for `jsonschema`, `pydantic>=2.10`, `langgraph`, `langchain-core`, `scikit-learn`, `numpy`, `scipy`, `matplotlib`, `hypothesis`. Lock via `pyproject.toml` + `uv.lock`.
  * **No ~1+ GB PASC Docker images or 7B–8B local LLMs alongside browsers/Docker** (would thrash 8 GB system RAM and fill 9.89 GB disk). Run M16 via native `GitWorktreeWorldBackend` (`git 2.55.0` temp worktrees).
  * **Local LLM (`$0` API path):** Run standalone `llama-server.exe` (CUDA prebuilt, `~150 MB`) or Ollama over HTTP (`requests`) using **`--parallel 1`**, `n_ctx <= 3072`:
    * Tier 1 (fast high-repeat): **`Qwen2.5-1.5B-Instruct-Q4_K_M`** (`~1.1 GB` disk, `~1.6 GB` VRAM).
    * Tier 2 (stronger tool calls): **`Qwen2.5-3B-Instruct-Q4_K_M`** or **`Llama-3.2-3B-Instruct-Q4_K_M`** (`~2.0–2.2 GB` disk, `~2.8–3.2 GB` VRAM) with `native_tool_calls` and GBNF `constrained_json` fallback.
  * **Optional Hosted Cross-Check:** Same HTTP OpenAI/provider client, hard-capped (`<= $5.00`), pinning **exact returned model ID (`resolved_model == pinned_model` required, hard abort on alias!)**.
  * **Zero-API CI / Mock Mode:** Flask test server (`requests` + `Flask 3.1.3`, `$0`) testing multi-tool batches, malformed outputs, and timeouts cleanly offline.

### 3.2 Neutral Three-Package Architecture + 4-Stage Async Transport
Eliminate BOTH `self._inner` tautologies and manual `models.py` state-machine duplication:
```text
Neutral WorkflowSpec + standalone SafetyMonitor (src/workflow_specs/ + src/oracles/, 0 DPOR/Ref imports)
        │
        ├──▶ [M06] src/exhaustive_ref/ (Raw unwrapped WorldBackend + independent DFS + closed-form checks)
        │
        └──▶ [M07/M09/M17] AgentRuntime (4-stage async transport + 4-part ExecutionSnapshotV2)
                   ├── decides via AgentPolicy (FixedCallPlanPolicy | ClosedPolicy/BankV2 | LiveLLMPolicy)
                   └── executes via ToolInterceptor + DynamicFootprintTracer (reads/writes/globs/guard_reads/monitor_reads)
                              └── effect-only WorldBackend (SqliteKV | GitWorktree | K8sState | MCP | LangGraph)
```
1. **Strict Separation of Tools vs. Decisions:** `WorldBackend.execute_tool(...)` **only** validates args, mutates world state, records footprints, and emits truthful observations/messages. Zero `if` branches inside backends or tool handlers may choose an agent's workflow action (`approve`, `request_retest`, `request_validation`).
2. **Differential M06/M09 Parity Check:** Running `dpor_explorer` in `EXHAUSTIVE` mode (wrapped proxies) and checking exact equality with `exhaustive_ref` (unwrapped raw backend) proves proxy instrumentation introduces zero behavioral drift without duplicating code.
3. **4-Stage Explicit Async Event Boundaries (`AgentRuntime`):**
   * **`AgentDecide(actor)`** *(never called inside `enabled_actions()`!)*: Reads only `actor`'s delivered `CanonicalRequest` (`field_reads={agent_ctx:actor}`), produces `AgentDecision(tool_calls: tuple[ToolCallRequest, ...], assistant_text, stop_requested, stop_reason)` supporting `0..N` parallel calls with arbitrary structured JSON arguments. All actors (peers and target) run via `AgentPolicy`, not scripted `self.peers` only!
   * **`ToolDispatch(actor, call_id)`**: Checks `lock_group` (e.g., `pasc_step_lock` fusing shell+commit); commits atomically or stages `PendingEffect(effect_id, idempotency_key)`.
   * **`EffectCommit(effect_id)`**: Commits pending effects and models `timeout_after_commit` cleanly (world mutates, caller later observes timeout and chooses same vs. fresh `idempotency_key`).
   * **`ObservationDeliver(recipient, channel)`**: Supports (a) per-channel FIFO queues, (b) LangGraph Pregel superstep join barriers (parallel tool executions in arbitrary order returning `ToolMessage`s in **issuance order** `[c_0..c_{k-1}]`), and (c) PASC feed (`DigestBoard.set` + `PeerActivityBuilder.build_for` draining `CommitTracker` bookmarks & clearing one-shot board slots).

### 3.3 Five Real Effect-Only `WorldBackend`s + `DynamicFootprintTracer`
1. **Backends:**
   * **`SqliteKVWorldBackend`:** `sqlite3` `set_authorizer` + SQL predicate parser + deterministic `iterdump()`/`backup()` byte snapshots + explicit hidden `_backing_meta` / `user_version`.
   * **`GitWorktreeWorldBackend` (`PASC` / `M16`):** Native `git 2.55.0` temp worktrees capturing `refs`, `git write-tree`, dirty files (`git status --porcelain=v1 -z`), `git diff-tree` / coverage-derived file footprints, plus pinned `ae1ee63` PASC `output_digest.py`/`peer_activity.py`/`CommitTracker`/`DigestBoard` + `pytest` runners.
   * **`K8sStateWorldBackend` (`Sieve` / `SWEOps-Bench`):** Typed Kubernetes object store `{gvk/ns/name -> {uid, resourceVersion, generation, deletionTimestamp, ownerReferences, spec, status}}`, label-selector `globs`, per-controller informer watch queues, and Sieve's unmodified `compare_history_digests()` oracle.
   * **`LangGraphWorldBackend`:** Wraps `BaseCheckpointSaver` (`CheckpointTuple` + `put_writes`) + intercepts `ToolNode` parallel `tool_calls` for Khan §V-L superstep validation.
   * **`MCPWorldBackend`:** `tools/list` -> auto-generated `ToolSpec`, `tools/call` -> `ToolOutcome` (instrumented test server OR conservative `uninstrumented=True` black-box fallback).
2. **`DynamicFootprintTracer` (Zero Hand-Written Footprints or Perturbation Guessing):**
   * Runs 3 explicit scopes per transition: `TracerScope("transition")` (`reads`, `writes`, `globs`, `algebraic_ops`, `recipient_observations`), `TracerScope("monitor")` (`monitor_reads`), and `TracerScope("guard")` (non-short-circuiting or AST-sliced per-actor `guard_reads`, preventing missed `indirect-disable` races).
   * **Alias resolution:** Resolves symlinks/secondary keys *before* key insertion.
   * **Aggregate globs & scalar taint:** `COUNT(*)`, `len`, `iter`, `list`, `git status` emit collection `globs`. `SET_ADD`, `MAP_PUT`, `CNT_INC` return tainted scalars; if a value escapes into a branch, monitor, or `recipient_observations`, taint promotes `reads`/`pred:*` automatically!
   * **Per-action conservative fallback:** Any uninstrumented call/syscall sets `fp.uninstrumented=True` *only on that `TraceEvent`* (`are_dependent -> True` for that event) without discarding DPOR across unrelated instrumented steps.

### 3.4 Sound Optimal-DPOR, Fixed `certify_swap`, Operation-Template `M15` Caching & `Albert et al.` Comparator
1. **Fix `certify_swap` Intermediate-State & Multi-Recipient Soundness (`M08`):**
   * For co-enabled `(a, b)` at state $s$ (with $E_0 = \text{en}(s)\setminus\{a,b\}$, $E_a = \text{en}(s_a)\setminus\{b\}$, $E_b = \text{en}(s_b)\setminus\{a\}$), enforce ALL four intermediate delta laws in addition to the original 5 obligations:
     * $(E_a \setminus E_0) \subseteq E_{ab}$ and $(E_b \setminus E_0) \subseteq E_{ba}$ *(no newly enabled intermediate action gets silently disabled!)*
     * $(E_0 \setminus E_a) = (E_b \setminus E_{ba})$ and $(E_0 \setminus E_b) = (E_a \setminus E_{ab})$ *(preserves disabling symmetry while allowing join barriers)*
   * Sort/aggregate `(recipient, canonical_request_bytes(payload))` across **all** recipients touched in each step.
2. **Fix DPOR Explorer (`explorer.py` & `stateless_dpor.py`):**
   * Upgrade from broken Source-DPOR / plain sleep-set fallback to **Optimal-DPOR (`WakeupTree`, Abdulla et al. JACM 2017 / Albert et al. JSS 2023)**: follow $v = \text{notdep}(i, E[0..j)) \cdot \text{action}(j)$ cleanly without sleep-set dead ends.
   * Filter `next_sleep` using `(actor, transition_key)` checked at the **current** state $s$ (never stale ancestor footprints).
   * Maintain $O(L)$ incremental bitmask happens-before `hb_bits` (eliminating $O(L^3)$ recomputation).
   * Prefer per-actor finite unrolling bounds (where DPOR stays 100% sound with no global-depth restart); on global `depth_limit` `BOUND_REACHED`, backtrack selectively along the active prefix stack without discarding prior search; fallback uncertified/disabled certification cleanly to `FIELD_RW_DPOR` (`reads/writes/globs/guard_reads/monitor_reads`), never to `EXHAUSTIVE`.
   * Stress-test across **`>= 3,000` randomized multi-agent seeds** (`failed_instances = 0` against `exhaustive_ref`, `sleep_only`, and a clean `Algorithm 1` / `Nidhugg` reference!).
3. **Eliminate $O(2^N)$ Upfront BFS via Operation-Template Micro-Domains + `M15` Hash Cache:**
   * Export tiny bounded parameterized micro-domains (`k <= 3` entities, `<= 32` states, `< 0.5 ms`) per backend operation schema (with optional commutativity precondition $\phi(s, args_1, args_2)$ like `k1 != k2` or `stock != 1`), bridged into full $N$-agent workflows automatically whenever `guard_reads`, `monitor_reads`, and third-actor `reads`/`globs` remain dependent in DPOR! (Fall back to dynamic `FIELD_RW` + on-demand local 2-step $I_{cs}$ probe for uncached custom ops — zero upfront graph BFS.)
   * **M15 Cache Key (SHA-256):** `(op_schema_pair, arg_relation, tool_impl_hash, schema_hash, reply_contract_hash, serializer_ver, monitor_hash, guard_hash, domain_slice_spec)`.
   * **6 Mandatory M15 Invalidation Negative Tests:** Mutate each of (1) `tool_impl_hash`, (2) `schema_hash`, (3) `reply_contract_hash`, (4) `serializer_ver`, (5) `monitor_hash`, and (6) `guard_hash` -> assert cache miss & fresh re-certification. Report `no_cache`, `cold_cache`, `warm_cache`, and exact break-even $N^*$.
4. **Faithful Strong Baseline (`M09` / `RQ3`):**
   * Add **`ExplorerMode.ALBERT_ODPOR_CS_OB`** (`Albert et al., JSS 2023`): identical `WakeupTree` ODPOR + `DynamicFootprintTracer` + observer-mediated write-write racing (`Aronis et al.`) + runtime 2-step $I_{cs}(s, e_1, e_2)$ probe—**charging every probe step to `tool_calls` and `elapsed_ms`**.
   * Add `export_to_nidhugg_c()` (plus optional TLA+ translator) over the representable pthread/struct fragment to validate `ALBERT_ODPOR_CS_OB` counts externally, documenting exact translation bounds (`Plan` §5).

### 3.5 `CanonicalRequest v2`, `DecisionBankV2` & 5 M07 Negative Controls
* **`CanonicalRequest` (`v2`):** Includes `actor`, `control_point`, `system_prompt`, ordered `tool_schemas` (**including `return_schema`**!), ordered OpenAI/MCP `messages` (linked by `tool_call_id`, **excluding** undelivered `ordered_inboxes`), `private_memory`, `policy_settings`, `sample_index`, `tool_bundle_version`. Strictly rejects `NaN`/untyped objects.
* **`DecisionBankV2`:** Keyed by `(request_sha256, provider, resolved_model, temperature, prompt_hash, tool_schema_hash, serializer_ver, sample_index)` -> `canonical_bytes` byte-equality verification (`RequestByteMismatchError`), `OpenFrontierError` tracking, exact telemetry (`tokens`, `latency_ms`, `cost_usd`, `provider_revision`), hard error on model mismatch, and distinct `MALFORMED_MODEL_OUTPUT` terminal status after frozen `max_format_retries`.
* **`ExecutionSnapshotV2` (`M07` Fidelity + 5 Negative Controls):** Splits `world_rng_state` vs. `policy_rng_state`, freezes `remaining_fixed_plan` and `bank_records`, captures `resource_backing_meta` & `pending_tool_batches`, compares restored runs step-by-step against the **uninterrupted original**, and passes **all 5 negative controls**: `omit_inbox_order`, `omit_pending_effects`, `omit_rng_state`, `omit_underlying_resource`, and `omit_pending_tool_batch`.

---

## 4. General Experimental, Benchmark, Statistical & Reproducibility Blueprint

### 4.1 Schema-Driven `RQ2` Interventions & `100%` `ForkExtractor`
* **`ReplyContractMutator`:** Declarative `FieldMutationSpec(target_actor, target_action, json_pointer, truthful_extractor, delivery_sinks)` synthesizing 5 matched arms over any tool: `minimal`, `rich`, `byte_identical`, **dynamic `length_matched_irrelevant_metadata`** (`"__meta_pad": "0"*k` matching exact UTF-8 serialized delta regardless of field name or value length), and optional `schema_only`.
* **`verify_structural_equivalence` (RFC 6901 JSON-Pointer Diff):** Replaces hardcoded `.pop(...)` checks—verifies world state, monitor, bystander requests, and RNG are byte-identical, allowing diffs **only** under `delivery_sinks` on `target_actor`.
* **`canonicalize_tool_call`:** Separates `STOP` (`finish`/`done`/`no_op`) vs. `FAILURE(reason)` (`timeout`, `infeasible_continuation`, `open_frontier`, `deadlock`, `schema_error`), applies explicit tool-alias tables, canonicalizes arguments by JSON Schema annotations (`unordered_set`, `ephemeral_metadata` dropped, `semantic_id` kept, `non_semantic_prose` scored separately as `D_prose`).
* **`ForkExtractor` (Zero Cherry-Picking):** Traverses common `(actor, action)` prefixes across `min` and `rich` exhaustive references, enumerates **100%** of mutually co-enabled forks (`<= 500`, or hash-deterministic stratified IPW sample if `> 500`), logs exact exclusion counts (`single_enabled`, `same_actor`, `lock_serialized`, `history_diverged`, `uninstrumented`), evaluates full downstream outcomes (no `en[0]` pick), and cross-tabulates `(D_action ∈ {0,1} × outcome_diverged ∈ {0,1})`.

### 4.2 Single-Policy `ScheduleRecipe` & Unbiased Controls (`B1 - T01`)
* Remove `reuse_mode` semantic flips—`B0` and `B1` execute identical world logic and reactive policies differing solely via `ReplyContractMutator`, covering all 3 patterns (*fallback-bypass* `|B0|=0, |B1|>=1`, *shifted witness* `|B0|>=1, |B1|>=1`, and *repair control* `|B0|>=1, |B1|=0 -> N/A`).
* Record `ScheduleRecipe(turns=(TurnChoice(actor, turn_index, old_action_hint), ...))`: replay turns letting the actor's reactive policy pick its tool dynamically; classify outcomes cleanly into **`inapplicable_recipe`**, **`new_branch_exposure`** (if multi-branch suffixes appear post-recipe), **`harmless_decision_shift`**, and **`same_action_violation`** (reporting adaptive fallback separately).
* Sweep **all $k!$ deterministic DPOR tie-break permutations $\Pi$** (`k <= 4`, or 24 predeclared permutations for $k > 4$) on `v0` before inspecting `v1`—never hardcode representatives—and compare against an **online unbiased random scheduler** (`64` seeds picking uniformly from `enabled_actions`, never sampling `b1_enum`).

### 4.3 Authentic 4-Domain × 3-Mechanism Benchmark Portfolio (`M11`, `M16`)
Avoid synthetic variants of one stale-read story (`docs/research-ideation.md:90`); ground benchmarks across **3 distinct concurrency mechanisms** (**M1** stale revision/UID read, **M2** async out-of-order message/feed delivery, **M3** non-atomic check-then-act / `timeout_after_commit` retry):

| Domain & Upstream Source | Mechanisms | Native Components Preserved | Controlled Mutation (`ReplyContractMutator`) | Adapted Multi-Agent Scope |
| --- | --- | --- | --- | --- |
| **1. Cloud / K8s Operators** (`Sieve 763cd38` `recreate`/`scaleup-scaledown`/`resize-pvc`; `SWEOps-Bench 70b236b` `cassop-696`) | **M1** + **M3** (mid-reconcile crash/partial update) | Unmodified `compare_history_digests()` + `cassop-696` pending-pod state | `status_only` vs `owner_uid` / `observedGeneration` / `pvc.status.capacity` (+ `_meta` pad) | `K8sStateWorldBackend` splitting `Scaler`, `Storage`, `Reconciler`, `Traffic` |
| **2. Shared Git & Async Review** (`PASC ae1ee63` `openlibrary@5069b09`, Python repos; `Async-RBench`) | **M2** (feed/callback timing) + **M1** (ambient vs commit-bound L3) | `_step_lock` (`shell+commit`), `OutputDigestExtractor`, `DigestBoard`, `PeerActivityBuilder` (`287`-byte exact match) | **M2:** Swap `DigestBoard.set` vs `PeerActivityBuilder` poll at fixed commits; **M1:** add `tested_commit_sha` + `head_sha` | `GitWorktreeWorldBackend` adding `ReviewerAgent` & merge guard (`M16`) |
| **3. Dual-Control Customer/Ops Tools** (`τ²-bench` `barres26a`, Telecom) | **M3** (dual-actor shared device/account races & retries) | Dual-actor shared world (`assistant` + `user` tools natively) & domain evaluators | `{"status":"ok"}` vs `state_etag` / `lock_holder` / `idempotency_key` | Bounded concurrent `ToolDispatch` / `EffectCommit` vs native alternating turns |
| **4. MCP Server & LangGraph `ToolNode`** (`MCP CallToolResult` / `AgentCheck` fault model; `LangGraph ToolNode 7ab79f9`) | **M3** (`timeout_after_commit` retry & effect-vs-return ordering) | Real MCP `CallToolResult` schemas (`If-Match` / `ETag`); real LangGraph `ToolNode` supersteps | Structured `etag` / `applied_seq` / `idempotency_status` in `structuredContent` | Two concurrent MCP callers + single-parent LangGraph calibration control |

*(Remove all template-renamed copies like `fork_django_orm_patch` / `fork_qutebrowser_ui_prefs`; make `test_m11_*` skip gracefully on CI when gitignored `PASC/` & `sieve/` aren't present while providing sparse-clone + SHA-1 verification setup.)*

### 4.4 Protocol v2.0 Freeze, Statistical Rigor (`M13–M18`) & Reproducibility Pipeline (`M19–M21`)
1. **Protocol v2.0 Freeze:** Commit `docs/protocol.md` v2.0 in its own commit **before** running any new held-out or `M17` experiments, archiving v1.0/prior invalid runs transparently.
2. **Timing, Memory & Timeout Rigor (`M13`):** Calibrate inner batches to **`>= 50 ms`** with `gc.disable()`, `w=3` warmups, **`r=15` repeats in randomized mode order (Latin square)**; report **median, IQR, 95% BCa CI, and Vargha-Delaney $\hat{A}_{12}$**; collect both `tracemalloc` (asserting `not is_tracing()` at entry) and OS RSS (`psutil`); isolate per-domain certification $C_{\text{cert}}(d)$; and trigger `timed_out=True` genuinely with an unpruned scaling case hitting `30.0s` (never `50 µs`!).
3. **`M17` Live-LLM Sizing & Estimands:**
   * Sample **$N_F \ge 20$–$24$ distinct forks** across $M \ge 4$–$6$ truly independent families pre-inference (exact two-sided McNemar test requires **$\ge 6$ discordant forks** for $p < 0.05$).
   * Run **$k = 5$** (min $3$) repeats per cell `(minimal, AB)`, `(minimal, BA)`, `(rich, AB)`, `(rich, BA)` in **randomized complete blocks** (defeating prompt-cache warming), keeping **all** interacting actors LLM/policy-driven where appropriate, reporting:
     * Unbiased **within-order disagreement** $W_v(f) = \frac{1}{2}\big[d_{\text{within}}(AB) + d_{\text{within}}(BA)\big]$ where $d_{\text{within}} = \frac{1}{\binom{k}{2}}\sum_{r<s}\mathbb{1}[a_r \ne a_s]$,
     * Unbiased **between-order disagreement** $B_v(f) = \frac{1}{k^2}\sum_{r,s}\mathbb{1}[a_{AB,r} \ne a_{BA,s}]$,
     * Net order effect $\Delta_{\text{order}}(v, f) = B_v(f) - W_v(f)$ and cross-interface shift $\Delta\Delta(f) = \Delta_{\text{order}}(\text{rich}, f) - \Delta_{\text{order}}(\text{minimal}, f)$,
     * Tested at the **fork/family cluster level** via **Exact two-sided McNemar + Newcombe 95% CI**, **Exact Wilcoxon + $\hat{A}_{12}$**, and **stratified/cluster BCa CIs** (never treating $k \times k = 25$ correlated draws as independent samples, and reporting explicit outcomes for `malformed_output`, `timeout`, `explicit_stop`, and `open_frontier`).
4. **Leak-Proof `M18` (`RQ4`/`Jev`, Optional):** Allowlisted **`PreForkFeatureVector`** (AST/unit-tested rejecting `obs_ab`, `obs_ba`, `viols`, `bug_id`, `d_label`, fixture names), **`GroupKFold`** by workflow family, comparators (`Deterministic`, `Random 20 seeds`, `ConflictHeuristic`, `LogisticRegression`, `Jev`/`Noul`, **`shuffled_score` control**), PR-AUC, Brier score, 5-bin calibration, and **cumulative bugs vs. schedules AND wall-clock time including scoring/API latency** with right-censored Kaplan-Meier / log-rank tests.
5. **Manifest-Backed Artifacts & Honest `M19` Venue Gate (`M19–M21`):**
   * Persist `runs/<suite_id>/<protocol_ver>/<run_id>/manifest.json` and content-addressed `runs/witnesses/<sha256>.json` (full M07 snapshot + step trace + replay status).
   * Build `reproduce_from_manifests.py --verify` (with 1-byte tamper unit tests), complete `docs/revision-evidence-map.md`, close the 4+1 unchecked `M02` primary citations (`§1.2 #5`), complete a clean-checkout **`M20` teammate reproduction**, and lock final **`M19` claims** from the observed 4-way gate:
     * *Deterministic offline core only (no multi-actor `M17`, methods tie `Albert et al.`)* $\implies$ **BTech Thesis / Workshop Report** (do not submit to `EMSE`/`STVR`).
     * *Genuine `M17` signal ($B_v > W_v$) + external transfer + `certified_observer` beats `ALBERT_ODPOR_CS_OB` on `M15` cost* $\implies$ **STVR / ISSTA / ASE**.
     * *Genuine `M17` signal + external validation, **but** `ALBERT_ODPOR_CS_OB` ties `certified_observer`* $\implies$ **EMSE Empirical Study** (dropping Layer 3 speedup claims).
     * *$W_v \ge B_v$ or null cross-version reuse* $\implies$ **EMSE Negative Result / Calibration Study**.

---

## 5. Phased Execution Order for Codex

1. **Phase 1 (Branch Sync & DPOR Soundness First):** Merge `ba32921` + `1d4e0de` + salvageable `d74a744` backends/metrics onto a clean integration branch; root-cause the `4/1,500` Source-DPOR bug & fix `indirect-disable` (`certify_swap` + Optimal-DPOR `WakeupTree` + `guard_reads` + `fp.instrumented` + `bounded_fallback` + $O(L)$ `hb`) until `3,000+` randomized seeds hit `failed_instances = 0`; replace upfront $O(2^N)$ pre-BFS with micro-domain `M15` caching + 6 invalidation tests; build `ALBERT_ODPOR_CS_OB` + `Nidhugg` subset export.
2. **Phase 2 (Unified Effect-Only Runtime & Backends):** Strip all `if/else` decision branches from backends (`git_backend.py`, `k8s_http_backend.py`, `sqlite_backend.py`, `PilotRuntime`); unify into `workflow_specs/`, unwrapped `exhaustive_ref/`, 4-stage `AgentRuntime` + `DynamicFootprintTracer`, `CanonicalRequest v2` / `DecisionBankV2`, all 5 M07 negative controls, and multi-actor `LiveLLMPolicy` (local `llama-server`/Ollama HTTP & hosted).
3. **Phase 3 (General Interventions, Reuse & Multi-Mechanism Suite):** Replace hardcoded `.pop(...)` / `14`-byte padding / flipped `reuse_mode` / renamed copy forks with `ReplyContractMutator`, RFC-6901 `verify_structural_equivalence`, `canonicalize_tool_call`, `100%` `ForkExtractor`, `ScheduleRecipe` across all $\Pi$, and authentic 4-domain × 3-mechanism tasks.
4. **Phase 4 (`Protocol v2.0` Freeze, `M13–M18` & `M19–M21` Pipeline):** Commit `Protocol v2.0`, execute hardware/statistically calibrated runs (`r=15` timing, `k >= 3–5` `M17` repeats), persist `runs/` manifests/witnesses + `reproduce_from_manifests.py --verify`, close `M02` primary artifacts, run `M20` clean reproduction, and lock `M19` venue claims.

---

## 6. Mandatory Post-Fix Codebase-Wide Sweep Checklist

After fixing Sections 2–5, **Codex must audit every file across `src/`, `scripts/`, `tests/`, and `docs/`** for any remaining structurally similar issues before concluding:

1. **No Hidden Hardcoding or Magic Fitting:** Scan `src/` and `scripts/` for `if action ==`, `.pop("eligible_count"`, `.pop("metadata_value"`, hardcoded receipt literals (`pad_dc`), flipped `reuse_mode` paths, hardcoded actor-order tuples in reuse, fake `50 µs` timeouts, magic `"Z1"`/`"c0"` triggers, or template-renamed duplicate forks.
2. **No Decision Logic Inside Backends or Successor Listing:** Confirm every `WorldBackend.execute_tool()` strictly performs state effects + returns truthful observations (zero `if` branches choosing `approve`/`request_retest`/`request_validation` for an agent), and verify `enabled_actions()` never invokes `AgentPolicy` or LLMs.
3. **No Shared Code Violating M06 Independence:** Verify zero `self._inner = <exhaustive_ref class>` wrappers anywhere in `dpor_explorer/` or `real_systems/` (outside explicitly audited differential `EXHAUSTIVE` checks against raw `exhaustive_ref`), and confirm AST checks reject any `dpor_explorer` import inside `exhaustive_ref/`.
4. **Universal DPOR Soundness Gate:** Run randomized multi-agent stress tests (`>= 3,000` seeds including conjunctive guards, intermediate enabling/disabling `indirect-disable`, uninstrumented mixed ops, async delivery delays, and depth bounds) requiring `failed_instances = 0` against `exhaustive_ref`, `sleep_only`, and clean `Algorithm 1`/`Nidhugg` checks—plus negative mutation controls proving broken inference/certification fails loudly.
5. **Replay, Cache & Manifest Integrity Verification:** Verify `DecisionBankV2` rejects byte mismatches, `OpenFrontierError`, cross-model/prompt collisions, and silent model aliasing; pass all 5 M07 negative controls on **every** backend (`SQLite`, `Git`, `K8s`, `MCP`, `LangGraph`); pass all 6 `M15` cache invalidation mutations; and prove `reproduce_from_manifests.py --verify` fails on any 1-byte tamper in `runs/` manifests or witness bundles.
6. **Clean-Checkout & Truthful Documentation Check:** Verify `python -m unittest discover -s tests -v` passes on a clean clone (skipping gracefully only when optional external clones `PASC/`/`sieve/` are absent, with zero hidden `.env` dependencies), verify zero secrets/untracked scratch bloat, and confirm every reported metric in `README.md`, `current_state.md`, `docs/findings.md`, and `docs/research-log.md` traces directly to post-fix `runs/**/manifest.json` files.
