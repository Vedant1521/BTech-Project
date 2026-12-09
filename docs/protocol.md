# Confirmatory Protocol (`protocol.md`) — M12 Freeze

**Version:** `v1.0`  
**Freeze date:** 7 December 2026  
**Status:** Frozen prior to inspecting held-out confirmatory runs (`M13–M14`).  
**Scope:** Offline Python bounded core (`RQ1–RQ3` plus retained `B1 − T01` schedule-reuse endpoint from the 7 Dec 2026 M10 Second Design Review). Optional extensions (`M15` caching, `M16` live Docker Git transfer, `M17` live LLM fork sampling, `M18` `Jev` ranking) remain clearly separated and are gated on completing `M13–M14`.

---

## 1. Boundary Around Pilot Observations (`M06–M11`)

All fixtures built or inspected during `M06–M11` belong strictly to the **Pilot / Development Split** and **must not** be counted as held-out confirmatory generalization evidence:

- **Pilot synthetic fixtures (`M06–M10`):** `routing:*`, `receipt_probe:*`, `receipt_route_ext:*`, `dispatch:*`, `fest:*`, `ticket_writers_with_reader`, `delayed_enable_backtrack`, `dataset_release:*`, and `control:*` (`transient`, `deadlock`, `bound_reached`).
- **Pilot external cases (`M11`):**
  - `PASC`: `instance_internetarchive__openlibrary-5069b09` (`figure_2_example_traj_pasc` & `pasc_adapted` Booknotes prefix).
  - `Sieve`: `rabbitmq-operator` `recreate` oracle (`4f13b9a`, `763cd38`) & `sieve_adapted:rabbitmq`.

Any tuning of normalization schemas, DPOR exploration logic, or swap certifiers was completed before this freeze. Any future change to hypotheses, endpoints, or normalization after `7 Dec 2026` requires a dated amendment (`v1.1+`) and evaluation on fresh cases.

---

## 2. Primary & Secondary Endpoints (`RQ1–RQ3` + Reuse)

| Question | Primary Endpoint(s) | Exact Computation & Unit |
| --- | --- | --- |
| **RQ1 · Bounded bug preservation** | Exact signature-set equality (`missing = 0`, `unexpected = 0`) | `signatures(method) == signatures(exhaustive)` per closed instance, using normalized `ViolationSignature(workflow, invariant, role, detail)` (excluding timestamps, generation IDs, and schedule IDs). |
| **RQ2 · Reply-field effect on decisions** | Paired decision divergence `mean(D(rich) − D(minimal))` | On paired co-enabled forks matched by identical pre-intervention history, exogenous choices, and pending calls: `D(v) = 1` iff the target agent's normalized next meaningful action differs between `A -> B` and `B -> A` under contract `v`. Report raw numerators/denominators, plus secondary outcome divergence (`violation_set(A->B) != violation_set(B->A)`) and operational utility (valid completions, required vs. unnecessary reviews, refreshes). |
| **RQ2–RQ3 · Schedule reuse (`B1 − T01`)** | Missed signatures `|B1 − T01|`, newly reachable `|B1 − B0|`, and fraction `|T01| / |B1|` (when `B1 != empty`) | `B0` and `B1` are independent exhaustive signature sets on old and new reply contracts at identical bounds. Compare old-suite strict replay (`T01`) against fresh reduced new-version exploration and equal-size random new-version sampling (`seeds 0..9`). |
| **RQ3 · Verification cost & utility** | `schedules_explored`, `schedule_reduction = 1 - sched(method)/sched(exhaustive)`, `elapsed_ms` | Measured across matched baselines (`exhaustive`, `coarse_rw_dpor`, `field_rw_dpor`, `certified_observer_dpor`, and diagnostic-only `lossy_state_only_diagnostic`). Track `unique_states`, `backtracks`, and `certification_ms` (charged to `certified_observer_dpor` cold runs; amortized warm runs reported separately). |

---

## 3. Predeclared Action-Argument Normalization

Before scoring `D(v)` in `RQ2`/`M14`, meaningfully equivalent action arguments are canonicalized as follows:
1. **Route publish / targets:** `P_publish(targets)` normalizes `targets` as a sorted unique tuple of endpoint IDs (`tuple(sorted(set(targets)))`), ignoring internal ordering.
2. **Review / validation requests:** `request_review` and `request_validation(target)` normalize on `(action_type, target_revision_or_role)`, stripping call nonces, logical timestamps, and dummy padding fields.
3. **Commit / patch approvals:** `approve(sha)` normalizes on the exact target commit/revision identifier (`sha` or `rev`).
4. **Terminal stops vs. failures:** Explicit `finish` / `no_op` is distinct from `timeout`, `infeasible_continuation`, `open_frontier`, and `deadlock`.

---

## 4. Partition of Held-Out Confirmatory Families (`M13–M14`)

All fault/fix twins, interface versions (`minimal` vs. `rich`), renamed variants, and common-prefix siblings are kept **together** within their assigned family.

| Family ID | Source & Provenance | Disjoint From Pilot | Variants & Scaling Parameters (Predeclared) |
| --- | --- | --- | --- |
| **H1 · `cloud_fleet_scaled`** | Synthetic multi-owner cloud fleet | Unseen `N`-endpoint fleet & shared-advisory algebra | 1. **Sequential control** (`no_concurrency`, `1` schedule)<br>2. **Many-independent batch** (`K = 3, 4` disjoint endpoint drains/readiness pairs — tests combinatorial reduction)<br>3. **Shared-collection algebra (`shared_advisory_set`)** (`2–3` concurrent workers inserting into a shared advisory set with constant acks + optional downstream reader — specifically tests whether `certified_observer_dpor` outperforms `field_rw_dpor` on same-field commutative writes while preserving reader observations)<br>4. **All-contended control** (`all_contended`, `3` writers + reader touching overlapping global state — deliberately preserves a high-contention case where DPOR checking overhead can increase wall time) |
| **H2 · `handoff_approval`** | Synthetic handoff/delivery pipeline ([Plan §5](plan.md#5-workloads-and-independent-checks)) | Separate domain (artifact producers + consumer release) | `2–3` producers submitting artifact revisions (`r1`, `r2`) + duplicate retry + consumer `release_once` check (`at_most_once_release`). Compares `ambient_latest` receipt vs. `revision_bound` receipt across both `D(rich) - D(minimal)` and `B1 - T01` schedule reuse. |
| **H3a · `sieve_heldout_ops`** | Adapted from local `sieve/examples/rabbitmq-operator/oracle/` (`scaleup-scaledown` & `resize-pvc`) | Disjoint from `recreate` pilot case | 1. Native upstream oracle calibration against `scaleup-scaledown/event.json` (`126` lines) & `resize-pvc/event.json` (`234` lines)<br>2. Adapted multi-agent scaling/PVC workflows (`ScalerAgent`, `StorageAgent`, `HealthMonitorAgent`) comparing status-only vs. generation/capacity-bound receipts (`RQ1–RQ3` + `B1 − T01`). |
| **H3b · `pasc_heldout_git`** | Adapted from PASC's disjoint repo constraints (`ansible`/`qutebrowser` multi-file shared-lock pattern) | Disjoint from `openlibrary 5069b09` pilot | `2–3` concurrent workspace writers acquiring `SharedWorkspace._step_lock` + test/reviewer agent, varying `ambient_l3` vs. `commit_bound` test digest across `2` and `3` writers (`RQ1–RQ3` + `B1 − T01`). |

---

## 5. Schedule Reuse (`B1 − T01`), Sampling, Exclusions & Caps

1. **Old-suite representative selection (`B1 − T01`):**
   - Generate old-version reduced schedules *before* inspecting `B1`.
   - Evaluate the default deterministic DPOR tie-break (`first_enabled_actor_order`) **and** report sensitivity across all alternative valid old tie-break representatives (matching M10's dual-representative design).
   - Strict replay reuses the recorded actor schedule and recomputes choices from new-version replies. If the prescribed actor has no enabled action, record `inapplicable_recipe` (with prefix and reason); any adaptive fallback is reported as a separate strategy.
2. **Fork sampling & exclusions (`RQ2`):**
   - For bounded instances (`schedules <= 500`), enumerate **100%** of co-enabled forks from the independent reference enumerator (no sampling bias).
   - Exclude forks with only 1 legal order, an intervening barrier, or uninstrumented effects; report exact excluded counts and reasons.
3. **Resource & horizon caps:**
   - **Depth cap:** Per-agent finite unrolling / max depth `<= 16` steps per instance.
   - **Wall-clock cutoff:** `30.0s` per explorer run per instance (offline Python). Incomplete runs stop as `TIMEOUT / FRONTIER_REMAINING` and are **excluded** from 100%-coverage claims (reported separately under budgeted frontier discovery).
   - **Compute budget (`M13–M14`):** `$0.00` API cost (100% local CPU Python 3). Any optional `M17` live-LLM follow-up is capped separately at `<= 20` held-out forks (`<= 3` same-order repeats per arm, `<= $5.00` hosted or local `llama.cpp`).
4. **Predeclared practical effect thresholds:**
   - **Schedule reduction (`RQ3`):** A method gain is practically meaningful on a scaled workflow when `schedule_reduction >= 0.25` (`>= 25%` fewer schedules than the comparator) **with** net lower total wall time (after charging certification overhead on cold or `<= 5`-run amortized budgets).
   - **Decision divergence (`RQ2`):** Report exact paired differences `D(rich) - D(minimal)` and raw counts per family.

---

## 6. Predeclared Interpretation & Reporting Rules

1. **Zero defects in a family:** Report exact signature set equality (`B0 = B1 = empty`), report `|B1 - T01| = 0`, leave the recall ratio `|T01| / |B1|` undefined (`N/A`), and never fabricate recall from `0/0`.
2. **Tie between `certified_observer_dpor` and `field_rw_dpor`:** If `certified_observer_dpor` improves over `coarse_rw_dpor` and `lossy_state_only` but ties `field_rw_dpor` on `H1–H3`, report the exact tie honestly and scope the contribution to **Layer 2 (reply-field decision & reuse effects) + M08 soundness certification** rather than claiming an algorithmically faster general DPOR method.
3. **Negative reduction / overhead cases:** Explicitly report `all_contended` and any case where `schedule_reduction <= 0` or `elapsed_ms(dpor) > elapsed_ms(exhaustive)` in the main M13 table.
4. **Too few independent families or no live-LLM budget:** Keep claims scoped to the evaluated closed deterministic families (`H1–H3`) and clearly label adapted vs. native cases; treat `M17` live-LLM variation as a separate empirical check if omitted or budget-capped.

---

## 7. Comparison Matrix Frozen for `M13–M14`

| Explorer / Strategy | `H1` (`cloud_fleet_scaled`) | `H2` (`handoff_approval`) | `H3a` (`sieve_heldout_ops`) | `H3b` (`pasc_heldout_git`) |
| --- | --- | --- | --- | --- |
| `exhaustive` (ground truth) | RQ1, RQ3 | RQ1, RQ3 | RQ1, RQ3 | RQ1, RQ3 |
| `coarse_rw_dpor` | RQ1, RQ3 | RQ1, RQ3 | RQ1, RQ3 | RQ1, RQ3 |
| `field_rw_dpor` | RQ1, RQ3 | RQ1, RQ3 | RQ1, RQ3 | RQ1, RQ3 |
| `certified_observer_dpor` | RQ1, RQ3 | RQ1, RQ3 | RQ1, RQ3 | RQ1, RQ3 |
| `lossy_state_only_diagnostic` | Diagnostic only | Diagnostic only | Diagnostic only | Diagnostic only |
| Paired `D(rich) - D(minimal)` (`M14`) | Yes (`minimal` vs `rich`) | Yes (`ambient` vs `rev_bound`) | Yes (`ts` vs `uid/gen`) | Yes (`ambient_l3` vs `commit_bound`) |
| Schedule reuse `B1 - T01` (`M13–M14`) | Yes (route extension) | Yes | Yes | Yes |

---

## 8. Protocol Amendment `v1.1` (8 Dec 2026) — Post-Feedback Methodological Extensions

Recorded in [`docs/research-log.md`](research-log.md) and [`findings.md`](../findings.md) following technical critique in `feedback.md`:

1. **Footprint-Free Stateful BFS Oracle (`reachable_signatures`):**
   Added in `src/dpor_explorer/derived.py` to explore distinct `(state, depth)` reachable tuples via BFS without requiring read/write annotations. Serves as a fast state-space ground truth baseline alongside exhaustive path enumeration (`enumerate_workflow`) and DPOR.
2. **Perturbation-Inferred Leaf Footprints (`InferredFootprintWorkflow`):**
   Added in `src/dpor_explorer/derived.py` (`scripts/run_derived.py`) to infer `field_reads`, `field_writes`, and `certified_pair_tag` from observed state leaf perturbations over reachable states (`inferred_field_rw_dpor`, `inferred_certified_dpor`), eliminating unverified manual annotations while auditing soundness (`Miss=0, Unexp=0`) against `reachable_signatures`.
3. **Workflow-Grounded Swap Certification (`certify_workflow_swap`):**
   Replaced standalone `Domain` lookup tables and hardcoded commuting tag sets (`_CERTIFIED_COMMUTING_TAGS`) with direct state-transition certification over each workflow's own reachable states and `step()` (`src/dpor_explorer/certification.py`, `src/dpor_explorer/heldout_models.py`), validated against explicit challenge counterexamples (`OrderedAppendLogWorkflow`, `AliasHiddenReadWorkflow`, `TransientRecoveryWorkflow`).
4. **Role-Level Signature Normalization:**
   Normalized `ViolationSignature.detail` by defect role rather than path-specific SHAs, counters, or pool names so redundant witness orders collapse cleanly to root defect equivalence classes (e.g., `approved != tested` in `H3b`).
5. **Real-System MCP Stateless Source-DPOR (`src/real_systems/`):**
   Extended beyond pure Python state objects via an MCP JSON-RPC 2.0 / HTTP `tools/call` gateway re-executing prefixes from fresh disk/process snapshots across real SQLite (`set_authorizer` + `sqlite3.Connection`), Git CLI (`git diff-tree` / `git log`) + subprocess `pytest`, and FastAPI HTTP K8s resource endpoints.
6. **Upgraded Live LLM Evaluation (`M17` Amendment to Section 5.3):**
   Replaced fixed 1-fork / cached-lookup replay and rule-bearing prompts with: (a) non-circular role prompts without baked-in field thresholds, (b) `>= 3` forks per family and `>= 5` randomized repeats per arm, (c) canonical-request-bytes `LazyDecisionBank` invoking live APIs on cache misses and excluding `429`/transport errors (`LiveApiCallError`) rather than mapping them to agent choices, and (d) explicit reporting of both `requested_model` and resolved API `modelVersion`.


## Pending execution of the feedback revision (8 December 2026)

The previous 1,500-seed check found one missing signature on each of seeds
493, 752, 1329 and 1392 under both inferred reduction modes. Suspend general
coverage claims. The revised primary scheduler uses sleep sets with BFS
auditing. Retain the earlier Source-DPOR implementation as an experimental
comparison. For finite instances require exact agreement against independent
exhaustive DFS, report incomplete runs separately, and charge audit and setup
time. For stateless runs require matched exhaustive prefix replay.

The live primary comparison uses four bounded tasks with distinct implementations
and reply contracts (SQLite drain capacity, a Git test receipt, an HTTP volume
resize, and a file-backed peer handoff adapted from the PASC Open Library
trajectory). Each family contributes one task. Synthetic prompt variants in
the legacy track share their family. Count each provider separately.
The primary effect is the equally weighted family mean of rich minus minimal
cross-order action disagreement. Predeclare one two-sided exact family sign-flip
test under paired-label exchangeability. Report per-arm repeat disagreement,
conditional Monte Carlo intervals from resampling original calls within arms,
and Bonferroni-adjusted secondary family tests. A population interval within
each single-task family is unidentified. Draws of a frozen policy estimate the
fraction with any reachable violation within this model. Record model pins,
all four cells, excluded calls and matched cold collection versus warm replay.
Use five direct calls per arm and three independent bank draws by default.

These are prospective checks. See [execution instructions](../execution.md).

## 9 December 2026 amendment for the next comparison

Evaluate the repaired experimental Source scheduler against the original 3,000
seeds and an extended 10,000-seed corpus. Count instances with any missing or
unexpected signature under either reduction mode. Record the number of buggy
instances, completed schedules, search tool calls, inference time and audit
time. On real backends, compare both schedulers with exhaustive prefix replay
on the same fixture. A conservative fallback can increase explored schedules.

For the new argument-bearing live experiment, score the tool name plus its
validated, backend-consumed argument. Each family's two orders and two receipt
interfaces use identical decision schemas. Report tool-name disagreement on the
same calls as a secondary endpoint. Keep the previous tool-name experiment
available under its original schemas. For each interface also report a Wilson
95% interval on the discordance of one-to-one pairs, formed in valid-response
order across the two arms. It describes within-task sampling uncertainty under
independent draws. Family-level inference still has four task units. Retain
endpoint values of zero and one whenever the sampled decisions give them.
