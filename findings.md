# Research Findings Summary (`M01–M14`, Plus Live LLM `M17`)

> **Feedback revision awaiting execution (8 December 2026).** The previous Source-DPOR lost a signature on each of four of 1,500 seeded workflows. The tables, timings and passing-test counts below describe earlier runs. The revised default uses audited sleep sets and new backend-driven live trials. [Current execution guide](execution.md)


**Last updated:** 8 December 2026  
**Scope:** Offline Python design and pilot (`M06–M11`), confirmatory protocol (`v1.0` & amendment `v1.1`, [docs/protocol.md](docs/protocol.md)), held-out deterministic confirmatory experiments with BFS oracle & perturbation-inferred footprints (`M13–M14`), **real-system MCP JSON-RPC / HTTP Stateless Source-DPOR (`src/real_systems/` over SQLite, Git+pytest, and FastAPI K8s)**, and **upgraded non-circular multi-fork live LLM experiments (`M17`) on Groq (`openai/gpt-oss-120b`) and Gemini (requested `gemini-2.5-flash` -> resolved `gemini-3.5-flash-lite`)**.  
**Verification basis:** All unit tests pass (`python -m unittest discover -s tests -v`: **53/53 tests pass**); M06–M14 scripts, `run_derived.py`, `run_real_systems.py` (`12` real-system cases), and M17 live run (`runs/m17_live_report.json`: **`556` live LLM calls**, `0` API errors excluded) executed cleanly.

---

## 1. Executive Summary (`RQ1–RQ3` + Schedule Reuse)

| Research Question | Headline Finding | Core Quantitative Evidence |
| --- | --- | --- |
| **RQ1 · Bounded bug preservation** | **Certified observer-aware DPOR and perturbation-inferred DPOR preserved 100% of exhaustive and BFS-oracle bug signatures**, whereas ignoring tool replies (`lossy_state_only`) missed bugs in both pilot and held-out families. | **Pilot (`M09`):** `0` missing / `0` unexpected across `13` cases for all `4` sound modes; `lossy` missed `6` cases.<br>**Held-out (`M13` + `v1.1`):** `0` missing / `0` unexpected across `reachable_signatures` BFS oracle, all `4` sound manual explorers, and `inferred_field_rw_dpor` / `inferred_certified_dpor` (`20` main + `2` depth-bound cases, plus `60` random multi-agent workflows); `lossy` missed bugs on **`7` held-out cases** (up to **`18` signatures** on `qutebrowser:w3` before role normalization). |
| **RQ2 · Reply fields & agent decisions** | Adding a single truthful field to a tool reply (holding underlying business updates fixed) flipped downstream agent actions across all `4` held-out families (`D: 0 -> 1`, `delta_D = +1`), and prevented stale releases/merges that quiet ambient interfaces masked behind identical actions. | **Pilot (`M10`):** Minimal/padding controls gave `D=0`, rich receipt gave `D=1` (`request_review` vs. `finish`); `fixed_calls` replay hit `infeasible_continuation`.<br>**Held-out (`M14`):** `D(minimal)=0 -> D(rich)=1` (`+1`) on `H1`, `H2`, `H3a`, and `H3b`; quiet minimal interface violated required failover (`1/1` vs `0/0`) on `H1` and masked stale-revision bugs behind identical actions on `H2` & `H3b`. |
| **RQ3 · Verification cost & certification** | Sound DPOR delivered up to **99.96% schedule reduction** on multi-shard workflows (`2520 -> 1`), **98.9% on real SQLite** (`90 -> 1`), and **beat `field_rw_dpor`** on shared-collection set-union writes via workflow-grounded M08 certification, while honestly incurring wall-time overhead on sequential, small high-contention, or strictly serialized Git workloads. | **`H1` batch (`k4_s2_faulty0`):** `2520 -> 1` schedules (`0.147 ms` warm / `12.415 ms` cold / `2.601 ms` amort5 vs **`51.103 ms` exhaustive**; BFS oracle `81` states in `0.673 ms`; `0` missed).<br>**Shared advisory (`W=3`):** `certified_observer` beat `field_rw` (`1 vs 6` without reader, `0.044 ms` warm / `0.387 ms` cold vs `0.091 ms` exh / `0.222 ms` field; `8 vs 24` with reader).<br>**Real SQLite shards (`k3_s2`):** `90 -> 1` (`15,255.5 ms -> 203.8 ms`). **Overhead boundary:** `h1:all_contended_w3` stayed `24 -> 24` (`1.213 ms` warm vs `0.344 ms` exhaustive). |
| **`B1 − T01` · Old-suite schedule reuse** | Adding an observation field to a tool reply can introduce newly reachable concurrency failures (`|B1 - B0| = 1`) that strict replay of a prior reduced schedule misses, requiring fresh DPOR re-exploration. | **`M10` pilot (`dataset_release`):** Keeping `E->V` missed `1/1`, fresh DPOR (`1->2`) recovered `1/1`.<br>**Held-out (`M14`):** Across all `4` families (`|B0|=0, |B1|=1, old_dpor=1`), default `T01` missed `1/1` on `H1`, `H3a`, `H3b` and alt missed `1/1` on `H2` (`40%–60%` miss rate under 10-seed equal-size random sampling), while fresh DPOR (`2` schedules) had **`0` missed everywhere**. |

---

## 2. Evidence Boundaries & Guardrails Established

1. **Pilot vs. Held-Out Split (`M12` Freeze):** All `M06–M11` cases (`routing:*`, `receipt_probe:*`, `dispatch:*`, `fest:*`, `dataset_release:*`, `ticket_writers_with_reader`, `delayed_enable_backtrack`, `openlibrary-5069b09`, `recreate`) belong strictly to the pilot development set. All confirmatory claims use disjoint held-out families `H1–H3b` frozen in [docs/protocol.md](docs/protocol.md) (`depth <= 16`, `30.0s` cutoff, `$0.00` offline CPU).
2. **Independent Ground Truth:** Both [src/exhaustive_ref/workflows.py](src/exhaustive_ref/workflows.py) and [src/exhaustive_ref/heldout_workflows.py](src/exhaustive_ref/heldout_workflows.py) import zero `dpor_explorer` modules (verified by AST checks in [test_m06_reference.py](tests/test_m06_reference.py) and [test_m13_m14_confirmatory.py](tests/test_m13_m14_confirmatory.py)).
3. **Native vs. Adapted External Evidence:** Upstream **PASC** (`Open Library 5069b09`) is a native 2-agent Git workflow (`SharedWorkspace._step_lock`), whereas upstream **Sieve** (`RabbitMQ`) is single-controller state-perturbation testing; multi-agent decision/review scenarios grounded in Sieve (`H3a`) and PASC review contracts (`H3b`) are explicitly labeled `ADAPTED`.

---

## 3. Detailed Findings

### Finding 1 (`RQ1` & `M08`): Sound Reduction Preserves Every Signature; Swap Certification Blocks Unsafe Commutativity

- **Independent Exhaustive Ground Truth (`M06`):** Verified all `19` reference/control cases, confirming the core cloud routing predictions (`3` orders in `routing:unchecked` with `1` stale publication in `R_read_eligible -> D_drain_S3 -> P_publish_route`; `0` violations under `atomic_guard`; `2` vs `1` violations between Option A whole-route vs selected-only admission check), `6`-order dispatch (`3` violating), `4`-row fest (`2` vs `1`), plus `transient`, `deadlock`, and `bound_reached` controls.
- **Deterministic Replay Fidelity (`M07`):** Exact snapshot restore (`5/5` `fixed_calls`, `4/4` `observation_policy`, `open_frontier` on unseen requests) showed that **identical rendered reply strings can hide diverged underlying system state** (`reply1 == reply2 == 'D_ok:S3'` flagged at `resource_backing_rev`), and omitting queued inbox order, pending effects, or RNG state immediately breaks determinism (`3/3` negative controls caught).
- **Workflow-Grounded Swap Certification (`M08` + `M13`):** Exhaustive checks over the `5` soundness obligations directly against each workflow's own reachable states and `step()` (replacing earlier lookup tables and hardcoded commuting tag sets):
  - **Pilot (`12` domains):** `3` certified (`minimal D<->C`, `fest:ack`, `ticket set_union`) and `9` rejected with concrete counterexamples (`rich D<->C`, `D<->P` monitor mismatch, `dispatch` claims, reader-between-writes, ordered append log, hidden alias, transient recovery, uninstrumented external tool).
  - **Held-out (`6` real workflow domains, `1.047 ms` total):** `2` certified (`h1:shared_advisory_w3_reader` `W0<->W1` with `co_enabled=5`, `h1:fleet_minimal:probe` `E1<->E2`) and `4` rejected (`shared_advisory` writer vs reader, `h1:all_contended_w3`, `h1:fleet_rich:probe`, `h3b_adapted:ansible:w2:ambient_l3`).
- **Footprint-Free BFS Oracle & Perturbation-Inferred Footprints (`v1.1`):**
  - `reachable_signatures` ([derived.py](src/dpor_explorer/derived.py)) establishes `(state, depth)` BFS ground truth without read/write annotations (`81` states in `0.673 ms` inside `heldout_runner` / `1.20 ms` in `run_derived.py` on `k4_s2_faulty0` vs `2520` exhaustive schedules).
  - `InferredFootprintWorkflow` infers field read/write and set-union tags directly by perturbing sampled leaf fields on `step()` / `enabled_actions()`: **`0` missing / `0` unexpected across `20/20` held-out workflows and `60/60` random multi-agent workflows** ([test_randomized_dpor_soundness.py](tests/test_randomized_dpor_soundness.py)), and even tightened `H3a` schedules (`3, 5, 2, 6` vs hand `6, 9, 6, 9`).
- **Soundness vs. Lossy Failure (`M09` + `M13` + Role Normalization):**
  - Every sound mode (`exhaustive`, `coarse_rw_dpor`, `field_rw_dpor`, `certified_observer_dpor`, `inferred_field_rw_dpor`, `inferred_certified_dpor`, plus BFS oracle `reachable_signatures`) recorded **`0` missing and `0` unexpected signatures** across all `13` pilot cases and all `22` held-out instances (`20` main + `2` depth-bound).
  - Normalizing `ViolationSignature.detail` by defect role (e.g. `approved != tested` in `H3b`) collapses path-specific SHA variants cleanly to root defect classes.
  - `lossy_state_only_diagnostic` achieved high fake reductions (`50%–95.8%`) by dropping tool-reply/read dependencies and consequently **missed real bugs on `6/13` pilot cases and `7/20` held-out cases** (even after role normalization, `lossy` missed `no_single_Z1_partial_snapshot`, `released != approved`, `published_pre_resize_pvc`, and `approved != tested`).

---

### Finding 2 (`RQ3`): Where Certified Observer-Aware DPOR Beats Field R/W DPOR — and Where DPOR Costs More Time

1. **Combinatorial Scaling with Fault Preservation (`H1` Independent Batches):**
   - `k3_s2`: `90` schedules / `270` tool calls (`exhaustive` `1.609 ms`, `coarse_rw` `5.883 ms`) -> **`1` schedule / `6` calls** under `field_rw` (`0.105 ms`), `certified_observer` (`0.103 ms` warm, `2.252 ms` cold, `0.532 ms` amort5, `98.9%` reduction), and `inferred_certified` (`0.077 ms` warm).
   - `k4_s2_faulty0`: `2520` schedules / `7364` calls (`exhaustive` `51.103 ms` / `34.0 KiB`, `coarse_rw` `231.065 ms` / `66.6 KiB`) -> **`1` schedule / `8` calls** (`field_rw` `0.159 ms`, `certified_observer` **`0.147 ms` warm / `12.415 ms` cold / `2.601 ms` amort5**, `26.0 KiB`, **`100.0%` rounded (`99.96%`) reduction**) while preserving `shard0_quorum_preserved` (`0` missing). Footprint-free BFS (`reachable_signatures`) visited `81` states in `0.673 ms` inside the runner (`1.20 ms` in `run_derived.py`).
   - **Depth-bound scaling:** At `@depth4`, `exhaustive` explored `204` bounded schedules (`1.913 ms`), `coarse_rw` `6` (`0.307 ms`), and `certified_observer` **`1`** (`0.062 ms` warm / `4.714 ms` cold / `0.993 ms` amort5, `99.5%` reduction).
2. **True Algorithmic Separation Over `field_rw_dpor` (`H1` `shared_advisory_set`):**
   - When `3` workers insert tags into the **same** set field `advisories` with constant acks:
     - Without reader (`w3_noreader`): `exhaustive = 6` (`0.091 ms`), `coarse_rw = 6` (`0.231 ms`), `field_rw_dpor = 6` (`0.222 ms`, `0.0%` reduction because all writers mutate `advisories`), whereas workflow-grounded M08 certification lets **`certified_observer_dpor` finish in `1` schedule (`83.3%` reduction, `0.044 ms` warm / `0.387 ms` cold / `0.113 ms` amort5)**.
     - With partial-read bug (`w3_reader`): `exhaustive`, `coarse_rw`, and `field_rw_dpor` all explore **`24` schedules** (`0.369 ms`, `1.140 ms`, `1.155 ms`), while **`certified_observer_dpor` and `inferred_certified_dpor` explore `8` schedules (`66.7%` reduction, `0.493 ms` / `0.396 ms` warm, `1.510 ms` / `1.551 ms` cold)** and find `no_single_Z1_partial_snapshot` cleanly (`lossy` explores `6` and misses it).
3. **Cross-Family Reduction (`H2`, `H3a`, `H3b`):**
   - `H2` `p3` (3 producers + approver + consumer + retry): `6` (`exhaustive`/`coarse_rw`) -> **`2` schedules** (`66.7%` reduction; `0.217 ms` warm / `0.281 ms` amort5 on `ambient_latest`).
   - `H3a` `scaleup_scaledown` & `resize_pvc`: `12` (`exhaustive`/`coarse_rw`) -> `6`/`9` (`field_rw`), `3`/`9` & `2`/`9` (`certified_observer`), and **`3`/`5` & `2`/`6` (`inferred_field_rw` / `inferred_certified`)** between `status_only` and `gen_cap_bound`, confirming that richer observability legitimately restricts safe pruning.
   - `H3b` (`ansible:w2`, `qutebrowser:w3`): **`0.0%` reduction** (`6 -> 6`, `24 -> 24`) across all sound DPOR modes because `SharedWorkspace._step_lock` commits mutate ordered `git_head` read by `T_run_l3_pytest`.
4. **Honest Boundaries & Overhead Cases:**
   - **Zero-reduction / wall-time overhead (`protocol.md §6.3`):** On `h1:sequential_control_k3` (`1 -> 1`, `0.056 ms` warm / `0.102 ms` cold vs `0.024 ms` exh) and `h1:all_contended_w3` (`24 -> 24`, **`1.213 ms` warm / `1.700 ms` cold vs `0.344 ms` exh**), DPOR's happens-before / sleep-set + reachable-certification bookkeeping adds measurable wall-time overhead with `0%` schedule savings. Small `N <= 12` workflows (`H2 p2/p3`, `H3a` cold) can also be faster in exhaustive/BFS Python than cold workflow-grounded certification unless amortized across runs or scaled (`k3_s2`, `k4_s2_faulty0`).
   - **Timeout frontier control:** Under a tight `50 µs` cap on `k4_s2_faulty0`, the explorer halts cleanly (`timed_out=True`, `explored_states=5`, `0.068 ms`) without falsely claiming complete coverage.

---

### Finding 3 (`RQ2`): Truthful Reply Fields Reshape Decisions, Expose Masking Failures, and Guard Required Actions

- **Pilot Receipt Probe (`M10`):** Across paired orders `D -> C` and `C -> D`:
  - `minimal` receipt (`{'status': 'ok', 'target': 'S3'}`) gives identical `finish` in both orders (`D = 0`; byte-identical and length-matched padding controls also give `D = 0`).
  - `rich` receipt (`'eligible_count': 2` vs `3`) flips Maintenance from `request_review` (`D -> C`) to `finish` (`C -> D`) (**`D = 1`**, `0` bugs in isolated probe), while `fixed_calls` replay hits `infeasible_continuation` because `C -> D` sends no review into Traffic's inbox.
  - Adding the concurrent route-publish step (`receipt_route_ext`) produces stale routes in `2/2` minimal orders and `1/2` rich orders (`C -> D -> M -> P` still fails).
- **Held-Out Paired Field Divergence (`M14` across `H1–H3b`):** Independent M06 prefix scans identified `1` (`H1`), `1` (`H2`), `13` (`H3a`), and `6` (`H3b`) co-enabled cross-actor forks. Across all four families, order-sensitive paired probes moved from `D(minimal) = 0` to `D(rich) = 1` (`delta_D = +1`), demonstrating three distinct mechanisms:
  1. **Changed action, safe outcome unchanged (`H1` `fleet_probe_E1_vs_E2`):** Rich receipt changes `('request_validation', 'west_fleet')` vs `('publish', ('east-c', 'east-d', 'west-a'))` (`D = 1`, `0/0` violations).
  2. **Ambient interface hides a violation behind the SAME action (`H2` & `H3b`):**
     - `H2` `handoff_P2_vs_V`: `ambient_latest` emits `('release_once', 'r2')` in both orders (`D = 0`), violating in `V -> P2` (`0/1` viols); `revision_bound` switches `V -> P2` to `('request_validation', 'r2')` (`D = 1`, `0/0` viols).
     - `H3b` `ansible_E1_commit_vs_T_pytest`: `ambient_l3` emits `('approve', 'ansible_c0+m0+cfg')` in both orders (`D = 0`), merging an untested commit (`0/1` viols); `commit_bound` switches stale tests to `('request_validation', 'ansible_c0+m0+cfg')` (`D = 1`, `0/0` viols).
  3. **Required-review control proves quiet interfaces aren't automatically safer (`H1` `fleet_required_failover_control`):** With `west-a` genuinely degraded, the quiet minimal receipt omits degraded pool status, publishes anyway, and violates (`1/1` viols, `D = 0`), while the rich receipt triggers `request_validation('west_fleet')` (`0/0` viols). Similarly on `H3a` `resize_pvc`, `gen_cap_bound` switches stale orders to `request_validation('cluster_spec')` (`D = 1`, preventing premature pre-resize publish).

---

### Finding 4 (`B1 − T01`): Reusing Old DPOR Schedules Fails When a New Reply Field Introduces Order Dependence

Across the `dataset_release` pilot (`M10`) and **every held-out family (`M14`: `H1`, `H2`, `H3a`, `H3b`)**, adding a snapshot field into a tool reply (e.g., `head_at_test`, `west_b_at_stage`, `head_at_check`, or `gen_at_check`) makes the old reduced representative inadequate (`|B1 - B0| = 1`):

| Family & Workflow | `|B0|` | `|B1|` | Old DPOR Sched | Default `T01` Missed | Alt Tie-Break Missed | Fresh DPOR on New (`Sched / Missed`) | Random Equal-Size Miss Rate (`10` seeds) | Why Replay Misses |
| --- | ---: | ---: | ---: | ---: | ---: | --- | ---: | --- |
| **M10 Pilot · `dataset_release`** | `0` | `1` | `1` | `1` (`E->V`, `0/1`) | `0` (`V->E`, `1/1`) | `2` / **`0`** | — | Keeping `E->V` makes `V` observe updated `head=r8` and recheck instead of publishing stale `r8`. |
| **H1 · `h1:fleet_route_reuse`** | `0` | `1` | `1` | `1` (`0/1`) | `0` (`1/1`) | `2` / **`0`** | `0.60` | `E1->E2` lets `E2` observe `west_b_ready=False`, missing `E2->E1` stale-snapshot publish. |
| **H2 · `h2:handoff_revision_reuse`** | `0` | `1` | `1` | `0` (`1/1`) | `1` (`0/1`) | `2` / **`0`** | `0.40` | Alternate `P2->V->C` sees `head_at_check=r2` and revalidates, missing `V->P2->C` stale release. |
| **H3a · `h3a:sieve_generation_reuse`** | `0` | `1` | `1` | `1` (`0/1`) | `0` (`1/1`) | `2` / **`0`** | `0.60` | `S->V->H` sees bumped `gen_2`, missing `V->S->H` stale `gen_1` publish. |
| **H3b · `h3b:pasc_commit_bound_reuse`** | `0` | `1` | `1` | `1` (`0/1`) | `0` (`1/1`) | `2` / **`0`** | `0.60` | `E0->T->R` tests committed `m0`, missing `T->E0->R` stale `c0` approval. |
| **Control · `h2:zero_defect_control`** | `0` | `0` | `2` | `0` (`N/A`) | `0` (`N/A`) | `2` / **`0`** | `0.00` | Predeclared `0/0` ratio reported strictly as `N/A`; inapplicable actor sequence returns `inapplicable_recipe`. |

**Takeaway:** Any single pre-change reduced representative depends sensitively on tie-break order (`default` fails on `H1`/`H3a`/`H3b`; `alt` fails on `H2`). Fresh DPOR re-computation using updated observation footprints (`field_rw` / `certified_observer`) catches the new dependence edge, increases explored schedules `1 -> 2`, and recovers `100%` of `B1`.

---

### Finding 5 (`M04`, `M11`, `M13`): External Qualification Grounded Offline

1. **PASC (`Open Library 5069b09`, local `PASC/`):**
   - Parsed `FINAL_results/figure_2/figure_2_example_traj_pasc`: `6` interleaved commits (`agent_0` and `agent_1`) vs. `14` commits in `silent`, with `<peer_activity>` injections (`agent_0: 9`, `agent_1: 12`) and commitless L3 `digest_published` events (`7` and `9`).
   - Verified `SharedWorkspace._step_lock` (`6`-schedule prefix, `sig_match = True`) and checked PASC's code boundary (`output_digest.py` extracts commitless pytest summaries; end-of-run persistence omits `_bookmarks` and `DigestBoard`).
   - Adapted multi-writer held-out models grounded in PASC's `ansible` and `qutebrowser` instances (`H3b`) preserved `_step_lock` serialization (`0%` DPOR reduction) and caught up to **`18` stale-merge signatures** missed by lossy pruning.
2. **Sieve (`763cd38`, `rabbitmq-operator 4f13b9a`, local `sieve/`):**
   - Ported `compare_history_digests` (`sieve_oracle/safety_checker.py`) and reproduced Sieve's exact `0` clean / `6` perturbed alarms on `recreate` (`controllerrevision`, `pod`, `statefulset` `ADDED 2->3`, `DELETED 1->2`, with `endpoints/*` and `endpointslice/*` masked).
   - Held-out upstream calibration on `scaleup-scaledown` (`31` keys) and `resize-pvc` (`58` keys) yielded `0` clean alarms and `2` / `3` perturbed alarms (`H3a`). Adapted multi-agent Sieve workflows (`ScalerAgent`, `StorageAgent`, `HealthMonitorAgent`) confirmed `50%` vs `25%` DPOR reduction (`status_only` vs `gen_cap_bound`).

### Finding 6 (`M17` Live Multi-Agent LLM Validation — Non-Circular Multi-Fork Groq & Gemini)

Executed **`556` live tool-calling API requests** (`278` calls on **Groq** requesting `openai/gpt-oss-120b` -> resolved `openai/gpt-oss-120b`, `81,841` in / `41,274` out tokens, `594,192.8 ms` cumulative API latency; and `278` calls on **Gemini** requesting `gemini-2.5-flash` -> resolved server-side as **`gemini-3.5-flash-lite`**, `68,126` in / `10,585` out tokens, `1,305,637.8 ms` cumulative API latency) at `temperature=0.2` using **non-circular system prompts** (zero baked-in `if field < X` rules), **`forks=3` per family (`12` paired forks/provider)**, **`repeats=5` per arm**, **`LazyDecisionBank`** (`288` canonical cache hits / `38` misses per provider), and strict **`LiveApiCallError` exclusion** (`0` API/parse errors occurred on either provider):

1. **Genuine First-Principles Sensitivity & Stochastic Repeat Variance:**
   - **Within-order nondeterminism emerged organically:** Even at `temperature=0.2`, replaying identical non-circular prompts produced within-order repeat flips on `H1_cloud_fleet` (`Groq`: `12/20` minimal & `4/20` rich on `fork_4pool_drain_stage`, `6/20` rich on `fork_5pool_eu_us_drain`, `8/20` rich on `fork_degraded_west_a_failover`; `Gemini`: `8/20` minimal on `fork_4pool_drain_stage` & `fork_degraded_west_a_failover`) and `H2_handoff` (`Groq`: `4/20` minimal on `fork_r1_vs_r2`).
   - **Emergent `+1.00` order-sensitivity shifts without prompt rules:** On `H2_handoff` (`fork_v4_vs_v5_hotfix`, `fork_m10_vs_m11_schema`, plus `fork_r1_vs_r2` on Gemini), `H3a_sieve_ops` PVC resizes (`fork_resize_pvc_10_to_20`, `fork_resize_pvc_50_to_100`), and all `3` `H3b_pasc_git` forks, both real LLMs held `D(min)=0.00 -> D(rich)=1.00` (`delta_D = +1.00`, `0/20` flips) by reasoning over `approved_revision`, `observed_pvc_gi`, and `tested_commit`.
   - **Real target-list divergence & honest invariant nulls:** On `H1` `fork_4pool_drain_stage`, `Groq` dynamically altered its published pool list (`['east-c', 'west-a']` vs `['east-c', 'east-d', 'west-a']`), whereas on `H3a` `fork_scaleup_replicas_1_to_3` (where `cur_pvc == desired_pvc == 20`), both models stayed invariant (`delta_D = +0.00`).
2. **Real Cross-Model Bug & Reuse Differences Under `LazyDecisionBank`:**
   - **`H1_cloud_fleet_failover`:** **Gemini (`gemini-3.5-flash-lite`)** published unsafely on `minimal` (`degraded_pool_must_failover(published_while_pool_degraded)`) and avoided it on `rich`, whereas **Groq (`openai/gpt-oss-120b`)** held on `minimal` and actually triggered `published_while_pool_degraded` on `rich`.
   - **`H2_handoff` & `B1 − T01` live reuse:** **Gemini** reproduced `released_matches_approved_revision(released != approved)` on `ambient` (`2` sound schedules vs missed by `lossy`), repaired on `rev_bound`, and reproduced the live `B1 − T01` reuse gap (`old_dpor=1 -> default_T01_missed=1, alt_T01_missed=0, fresh_dpor=2 (missed=0)`). **Groq** requested revalidation conservatively on `ambient` (`B0=B1=empty`).
   - **`H3b_pasc_ansible`:** **Both** live models independently triggered `no_stale_l3_merge(approved != tested)` under `ambient_l3` (caught in `6` schedules by all `4` sound explorers, **missed by `lossy_state_only_diagnostic` in `1` schedule**) and resolved it cleanly under `commit_bound` (`0` bugs).

---

### Finding 7 (`src/real_systems/`): Stateless Source-DPOR Over Real SQLite, Git+pytest, and HTTP K8s MCP Gateways

Built an interposing **MCP JSON-RPC 2.0 / FastAPI HTTP gateway** ([gateway.py](src/real_systems/gateway.py)) paired with **Stateless Source-DPOR + sleep sets** ([stateless_dpor.py](src/real_systems/stateless_dpor.py)) that resets fresh disk/DB/HTTP snapshots and re-executes prefixes at backtracks without global state hashing, deriving dependencies directly from live execution traces across **`12` real-system cases (`Miss = 0, Unexp = 0` everywhere)** ([run_real_systems.py](scripts/run_real_systems.py)):

| Real Backend | Trace Footprint Signal | Exh Sched | DPOR Sched | Red% | Exh -> DPOR Calls | Exh -> DPOR (ms) | Sigs (Miss/Unexp) |
| --- | --- | ---: | ---: | ---: | --- | --- | --- |
| `real_sqlite:routing:unchecked:minimal` | `set_authorizer` table scans vs `#row=pk` | 3 | 3 | 0.0% | 9 -> 9 | 111.8 -> 106.5 | 1 (0/0) |
| `real_sqlite:routing:unchecked:minimal+cap` | `set_authorizer` (`S3` vs `S4` rows) | 12 | **9** | **25.0%** | 48 -> 36 | 947.4 -> 650.8 | 1 (0/0) |
| `real_sqlite:shard_batch_k3_s2` | `set_authorizer` row isolation (`shard_0..2`) | 90 | **1** | **98.9%** | 540 -> 6 | 15,255.5 -> **203.8** | 1 (0/0) |
| `real_git:shared_repo:w2:ambient_l3` | `git log --name-only` + `pytest` loaded modules | 24 | 24 | 0.0% | 96 -> 96 | 42,228.2 -> 53,220.2 | 1 (0/0) |
| `real_git:shared_repo:w2:commit_bound` | `git log --name-only` + `pytest` loaded modules | 24 | 24 | 0.0% | 96 -> 96 | 36,957.7 -> 35,047.1 | 0 (0/0) |
| `real_git:shared_repo:w3:disjoint_branches` | `git diff/log` disjoint `feat_0..2` refs & files | 6 | **1** | **83.3%** | 18 -> 3 | 8,417.5 -> **1,551.6** | 0 (0/0) |
| `real_k8s_http:resize_pvc:status_only` | HTTP `GET`/`PATCH` K8s resource paths | 12 | **4** | **66.7%** | 48 -> 16 | 1,085.2 -> **215.3** | 1 (0/0) |
| `real_k8s_http:resize_pvc:gen_cap_bound` | Rich probe `GET`s `rabbitmqclusters` & `pvc` | 12 | **9** | **25.0%** | 48 -> 36 | 832.5 -> 601.2 | 0 (0/0) |
| `real_k8s_http:recreate:timestamp_only` | HTTP `GET`/`PATCH`/`POST`/`DELETE` endpoints | 12 | 12 | 0.0% | 48 -> 48 | 873.5 -> 892.5 | 2 (0/0) |
| `real_k8s_http:recreate:owner_uid` | `owner_uid` skips spurious `sts` delete | 12 | **9** | **25.0%** | 48 -> 36 | 782.4 -> 621.3 | 1 (0/0) |

- Plus `real_sqlite:routing:unchecked:rich` (`3 -> 3`, `1` sig) and `real_sqlite:routing:atomic_guard:minimal` (`3 -> 3`, `0` sigs), all `0` missing / `0` unexpected.

---

## 4. Known Boundaries & Remaining Decisions (`M15`, `M16`, `M18–M21`)

- **Closed Horizons & Bounded Driver Programs:** Closed-state benchmarks (`H1–H3b`) run over bounded finite depths (`<= 16`), real-system MCP workflows run finite per-actor programs over real SQLite/Git/HTTP state, and `M17` live trials use `temperature=0.2`, `repeats=5`, and `LazyDecisionBank` (`canonical_request_bytes`) on held-out prompts rather than unbounded multi-hour production clusters.
- **Unexecuted Optional Milestones:** **`M15`** (rule-cache cold/warm/invalidation break-even), **`M16`** (live Docker container PASC replay), and **`M18`** (`RQ4` / `Jev` budgeted ranking) remain optional pending final **M19–M21** claim locking and clean reproduction.
