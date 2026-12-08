# Research Findings Summary (`M01–M14`, Plus Live LLM `M17`)

**Last updated:** 7 December 2026  
**Scope:** Offline Python design and pilot (`M06–M11`), frozen confirmatory protocol (`M12`, [docs/protocol.md](docs/protocol.md)), held-out deterministic confirmatory experiments (`M13–M14`), **plus live multi-agent LLM experiments (`M17`) on Groq (`openai/gpt-oss-120b`) and Gemini (`gemini-2.5-flash` -> `gemini-3.5-flash-lite`)**.  
**Verification basis:** All unit tests pass (`python -m unittest discover -s tests -v`: **44/44 tests pass**); M06–M14 offline scripts and M17 live run (`runs/m17_live_report.json`) executed cleanly (`102` live LLM tool calls).

---

## 1. Executive Summary (`RQ1–RQ3` + Schedule Reuse)

| Research Question | Headline Finding | Core Quantitative Evidence |
| --- | --- | --- |
| **RQ1 · Bounded bug preservation** | **Certified observer-aware DPOR preserved 100% of exhaustive bug signatures**, whereas ignoring tool replies (`lossy_state_only`) missed bugs in both pilot and held-out families. | **Pilot (`M09`):** `0` missing / `0` unexpected across `13` cases for all `4` sound modes; `lossy` missed `6` cases.<br>**Held-out (`M13`):** `0` missing / `0` unexpected across `20` main + `2` depth-bound cases (`88` sound runs); `lossy` missed bugs on **`7` held-out cases** (up to **`18` signatures** on `qutebrowser:w3`). |
| **RQ2 · Reply fields & agent decisions** | Adding a single truthful field to a tool reply (holding underlying business updates fixed) flipped downstream agent actions across all `4` held-out families (`D: 0 -> 1`, `delta_D = +1`), and prevented stale releases/merges that quiet ambient interfaces masked behind identical actions. | **Pilot (`M10`):** Minimal/padding controls gave `D=0`, rich receipt gave `D=1` (`request_review` vs. `finish`); `fixed_calls` replay hit `infeasible_continuation`.<br>**Held-out (`M14`):** `D(minimal)=0 -> D(rich)=1` (`+1`) on `H1`, `H2`, `H3a`, and `H3b`; quiet minimal interface violated required failover (`1/1` vs `0/0`) on `H1` and masked stale-revision bugs behind identical actions on `H2` & `H3b`. |
| **RQ3 · Verification cost & certification** | Sound DPOR delivered up to **99.96% schedule reduction** on multi-shard workflows and **beat `field_rw_dpor`** on shared-collection set-union writes via M08 certification, while honestly incurring wall-time overhead on sequential, small high-contention, or strictly serialized Git workloads. | **`H1` batch (`k4_s2_faulty0`):** `2520 -> 1` schedules (**`50.654 ms` -> `0.857 ms` warm / `1.010 ms` cold**, `0` missed).<br>**Shared advisory (`W=3`):** `certified_observer` beat `field_rw` (`1 vs 6` without reader, `0.300 ms` warm vs `0.856 ms`; `8 vs 24` with reader).<br>**Overhead boundary:** `h1:all_contended_w3` stayed `24 -> 24` (`7.575 ms` warm vs `1.613 ms` exhaustive). |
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
- **Finite-Domain Swap Certification (`M08` + `M13`):** Exhaustive checks over the `5` soundness obligations (mutual enabledness, canonical joint state, ordered per-recipient observations, persistent safety monitor, future choices/bound):
  - **Pilot (`12` domains):** `3` certified (`minimal D<->C`, `fest:ack`, `ticket set_union`) and `9` rejected with concrete counterexamples (`rich D<->C`, `D<->P` monitor mismatch, `dispatch` claims, reader-between-writes, ordered append log, hidden alias, transient recovery, uninstrumented external tool).
  - **Held-out (`6` domains, `0.153 ms` total):** `2` certified (`h1_advisory_domain:writers`, `h1_fleet_swap:minimal`) and `4` rejected (`h1_advisory_domain:reader`, `h1_fleet_swap:rich`, `h1_contended_domain`, `h3b_git_commit_order`).
- **Soundness vs. Lossy Failure (`M09` + `M13`):**
  - Every sound mode (`exhaustive`, `coarse_rw_dpor`, `field_rw_dpor`, `certified_observer_dpor`) recorded **`0` missing and `0` unexpected signatures** across all `13` pilot cases and all `22` held-out instances (`20` main + `2` depth-bound).
  - `lossy_state_only_diagnostic` achieved high fake reductions (`50%–95.8%`) by dropping tool-reply/read dependencies and consequently **missed real bugs on `6/13` pilot cases and `7/20` held-out cases**: `h1:shared_advisory_w3_reader` (`1` missed), `h2:handoff_p2:ambient_latest:retry` (`1`), `h2:handoff_p3:ambient_latest:retry` (`1`), `h3a_adapted:scaleup_scaledown:status_only` (`1`), `h3a_adapted:resize_pvc:status_only` (`1`), `h3b_adapted:ansible:w2:ambient_l3` (`4`), and `h3b_adapted:qutebrowser:w3:ambient_l3` (`18`).

---

### Finding 2 (`RQ3`): Where Certified Observer-Aware DPOR Beats Field R/W DPOR — and Where DPOR Costs More Time

1. **Combinatorial Scaling with Fault Preservation (`H1` Independent Batches):**
   - `k3_s2`: `90` schedules / `270` tool calls (`exhaustive` `1.635 ms`, `coarse_rw` `6.039 ms`) -> **`1` schedule / `6` calls** under `field_rw` (`0.097 ms`) and `certified_observer` (`0.101 ms` warm, `0.254 ms` cold, `98.9%` reduction).
   - `k4_s2_faulty0`: `2520` schedules / `7364` calls (`exhaustive` `50.654 ms` / `38.3 KiB`, `coarse_rw` `260.827 ms` / `70.7 KiB`) -> **`1` schedule / `8` calls** (`field_rw` `0.751 ms`, `certified_observer` **`0.857 ms` warm / `1.010 ms` cold**, `26.9 KiB`, **`100.0%` rounded (`99.96%`) reduction**) while preserving `shard0_quorum_preserved` (`0` missing).
   - **Depth-bound scaling:** At `@depth4`, `exhaustive` explored `204` bounded schedules (`9.782 ms`), `coarse_rw` `6` (`1.475 ms`), and `certified_observer` **`1`** (`0.200 ms` warm / `0.353 ms` cold, `99.5%` reduction).
2. **True Algorithmic Separation Over `field_rw_dpor` (`H1` `shared_advisory_set`):**
   - When `3` workers insert tags into the **same** set field `advisories` with constant acks:
     - Without reader (`w3_noreader`): `exhaustive = 6` (`0.542 ms`), `coarse_rw = 6` (`1.104 ms`), `field_rw_dpor = 6` (`0.856 ms`, `0.0%` reduction because all writers mutate `advisories`), whereas M08-certified set-union commutativity lets **`certified_observer_dpor` finish in `1` schedule (`83.3%` reduction, `0.300 ms` warm / `0.453 ms` cold)** — passing the preregistered practical effect threshold (`>= 25%` fewer schedules and lower net wall time, even on a single cold run).
     - With partial-read bug (`w3_reader`): `exhaustive`, `coarse_rw`, and `field_rw_dpor` all explore **`24` schedules** (`1.567 ms`, `9.054 ms`, `5.894 ms`), while **`certified_observer_dpor` explores `8` schedules (`66.7%` reduction, `4.940 ms` warm, `28.8 KiB`)** and finds `no_single_Z1_partial_snapshot` cleanly (`lossy` explores `6` and misses it).
3. **Cross-Family Reduction (`H2`, `H3a`, `H3b`):**
   - `H2` `p3` (3 producers + approver + consumer + retry): `6` (`exhaustive`/`coarse_rw`) -> **`2` schedules** (`66.7%` reduction; `0.557 ms` / `0.588 ms` amort5 < `0.653 ms` exhaustive on `ambient_latest`; `0.882 ms` / `0.913 ms` amort5 < `1.315 ms` exhaustive on `rev_bound`).
   - `H3a` `scaleup_scaledown` & `resize_pvc`: `12` (`exhaustive`/`coarse_rw`) -> **`6` schedules** (`50.0%`) under `status_only`, increasing cleanly to **`9` schedules** (`25.0%`) under `gen_cap_bound` when `H_poll_health` reads generation and PVC capacity fields (`H3a` illustrates that richer observability legitimately restricts safe pruning).
   - `H3b` (`ansible:w2`, `qutebrowser:w3`): **`0.0%` reduction** (`6 -> 6`, `24 -> 24`) across all sound DPOR modes because `SharedWorkspace._step_lock` commits mutate ordered `git_head` read by `T_run_l3_pytest`.
4. **Honest Boundaries & Overhead Cases:**
   - **Zero-reduction / wall-time overhead (`protocol.md §6.3`):** On `h1:sequential_control_k3` (`1 -> 1`, `0.126 ms` warm vs `0.093 ms` exh) and `h1:all_contended_w3` (`24 -> 24`, **`7.575 ms` warm / `7.728 ms` cold vs `1.613 ms` exh**), DPOR's happens-before / sleep-set bookkeeping adds measurable wall-time overhead with `0%` schedule savings. Small-graph `N <= 12` cases also often run faster in plain Python DFS than Source-DPOR unless `certification`/graph bookkeeping amortizes over larger branching (`k3_s2`, `k4_s2`, `H2_p3`).
   - **Timeout frontier control:** Under a tight `50 µs` cap on `k4_s2_faulty0`, the explorer halts cleanly (`timed_out=True`, `explored_states=1`, `0.068 ms`) without falsely claiming complete coverage.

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

### Finding 6 (`M17` Live Multi-Agent LLM Validation — Groq & Gemini)

Executed **`51` live tool-calling API runs on Groq (`openai/gpt-oss-120b`, `0` errors)** and **`51` live tool-calling API runs on Gemini (`gemini-2.5-flash` -> `gemini-3.5-flash-lite`, `1` HTTP 429 quota error on `H3a` repeat 1)** at `temperature=0.2` across `5` workflows (`H1_cloud_fleet`, `H1_shared_advisory_w3`, `H2_handoff` + `B1 − T01` reuse, `H3a_sieve_ops`, `H3b_pasc_git`):

1. **1 Extra Reply Field Flipped Real LLMs (`D(minimal)=0 -> D(rich)=1`, `delta_D = +1.0`):**
   - Both **Groq** (`H1`, `H2`, `H3a`, `H3b`) and **Gemini** (`H1`, `H2`, `H3b`) showed **`0/2` within-order repeat flips** (`100%` consistent repeats where no HTTP 429 occurred) alongside clean **`+1.0` cross-order action shifts** (`D(minimal)=0 -> D(rich)=1`) when one field (`healthy_count`, `approved_revision`, `observed_pvc_gi`/`observed_generation`, `tested_commit`) was added to tool replies.
2. **Real Behavioral Differences Between Models:**
   - **`H1_cloud_fleet` failover:** Under `minimal` receipt (omitting `degraded_pools`), **Groq** published anyway (`1` violation: `degraded_pool_must_failover`) whereas `rich` triggered `request_validation` (`0` bugs). **Gemini** conservatively requested validation even under `minimal` (`0` bugs) and switched to `publish:east-c,east-d,west-a` only when `rich` confirmed `healthy_count=3`.
   - **`H3a_sieve_resize_pvc`:** **Groq** published prematurely when `observed_pvc_gi` lagged desired `20Gi`, triggering `pvc_capacity_synced_before_publish(10Gi)` in both `status_only` and `gen_cap_bound`; **Gemini** refused to publish on valid `10Gi` states (`0` bugs except `1` HTTP 429 recorded faithfully under `valid_tool_call`).
3. **Bugs Triggered vs. Missed Across All 5 Explorer Approaches & Reuse on Live LLM Policies:**
   - **Zero Missed Bugs by Sound Explorers:** `exhaustive`, `coarse_rw_dpor`, `field_rw_dpor`, and `certified_observer_dpor` caught **100% of bugs produced by live Groq and Gemini policies** (`0` missed everywhere).
   - **Shared Set Separation Preserved Live (`H1_shared_advisory_w3`):** Both LLMs emitted the partial `Z1`-only report (`no_partial_single_Z1_report`). `certified_observer_dpor` found it in **`8` schedules** vs. **`24` schedules** for `exhaustive` and `field_rw_dpor`, while `lossy_state_only_diagnostic` ran `6` schedules and **missed it on both models**.
   - **Lossy Diagnostic Missed Every Ambient/Concurrency Bug (`H2`, `H3a`, `H3b`):** Under `H2_handoff` (`ambient`), `lossy` ran `1` schedule and missed `released_matches_approved_revision(released=r2,approved=r1)` on both models; under `H3a` (`Groq`), `lossy` missed `pvc_capacity_synced_before_publish`; under `H3b` (`ambient_l3`), `lossy` missed all **`4` `no_stale_l3_merge` signatures** triggered by both live LLMs (`6` sound schedules caught all `4`).
   - **Live `B1 − T01` Reuse (`H2_handoff_reuse`):** Both live LLMs expanded `|B0|=0 -> |B1|=1` when `receipt_head_at_validation` was added; replaying alternate `T01` (`P2->V->C`) missed `1/1`, while fresh `certified_observer_dpor` (`2` schedules) recovered `1/1`.

---

## 4. Known Boundaries & Remaining Decisions (`M15`, `M16`, `M18–M21`)

- **Closed Finite Horizons & Offline Trace Framing:** Even under M17 live LLM evaluation (`temperature=0.2`, `2` repeats/arm), workflows remain bounded `H1–H3b` tool environments with cached per-state LLM calls (`DecisionBank`) rather than unbounded multi-hour production clusters.
- **Unexecuted Optional Milestones:** **`M15`** (rule-cache cold/warm/invalidation break-even), **`M16`** (live Docker container PASC replay), and **`M18`** (`RQ4` / `Jev` budgeted ranking) remain optional pending final **M19–M21** claim locking and clean reproduction.
