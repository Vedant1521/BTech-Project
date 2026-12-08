# Current State of the Project

> **Feedback revision awaiting execution (8 December 2026).** The previous Source-DPOR lost a signature on each of four of 1,500 seeded workflows. The tables, timings and passing-test counts below describe earlier runs. The revised default uses audited sleep sets and new backend-driven live trials. [Current execution guide](execution.md)


**Last updated:** 8 December 2026  
**Current milestone:** Completed **M06–M14, Protocol `v1.1`, Derived/Real-System Stateless DPOR, and Upgraded Live LLM M17** (see [`findings.md`](findings.md) and [`feedback.md`](feedback.md) resolution) · Ready for **M19–M21** (Claim lock & final thesis/report) or optional **M15/M16/M18**

---

## 1. Where the Project Stands Right Now

### Completed & Approved Design Phase (`M01–M05`)
- **M01 (Problem & Goal):** Cloud incident response (Maintenance, Traffic, Capacity) established as the primary pilot; approved by researcher & supervisor (`6 Dec 2026`).
- **M02 (Novelty Framing & Feasible Scope):** Aligned with supervisor's 3-layer assessment (`6 Dec 2026`):
  - *Layer 1 (Baseline):* Concurrent agents, stale reads, tool-response changes, order variation, concurrency bug detection, and classical POR.
  - *Layer 2 (Empirical Gap):* Changing one truthful reply field with fixed underlying business updates across two legal orders alters recipient observations, next decisions, and safety outcomes relative to an exhaustive reference.
  - *Layer 3 (Methods Target):* Sound observation-preserving Source-DPOR with finite-domain swap certification, bounded signature preservation, and verification-cost comparison against DPOR baselines.
  - *Agreed BTech Scope:* Prioritize the offline Python core (`M06–M14`); keep `M15` (caching optimization), `M17` (large live-LLM sweeps), and `M18` (`Jev` ranking) optional/conditional.
- **M03 (Paper Trace):** `R / D / P` three-order routing trace and atomic eligibility-generation repair confirmed and approved (`6 Dec 2026`).
- **M04 (External Screening):** **Sieve (`RabbitMQ recreate`)** and **PASC (`Open Library 5069b09`, local clone in `PASC/`)** approved as external candidates by researcher & supervisor (`6 Dec 2026`).
- **M05 (First Design Review):** Passed (`6 Dec 2026`) with event ceilings (`4, 2, 5, 2` = 13 total), Option A active-route admission check at `Q`, and 1 refresh/retry budget.

### Completed & Verified Implementation (`M06–M14`, `v1.1` Fixes, `real_systems`, & `M17`)
All offline core code (`M06–M14` + `derived.py`) runs with zero external pip dependencies, `real_systems` runs via SQLite/`git`/`pytest`/FastAPI/TestClient, and **`M17`** runs live tool-calling evaluations on Groq and Gemini via `groq`/`httpx` (`python -m unittest discover -s tests -v`: **53/53 tests passing**):

| Milestone | What Was Built | Verified Result | Key Files |
| --- | --- | --- | --- |
| **M06** | Independent finite-state exhaustive DFS enumerator (AST-verified zero DPOR imports) | Verified 19 reference/control cases (3 routing orders with 1 stale in `R->D->P`, `atomic_guard` 0 bugs, Option A vs. selected-only sensitivity, 4-cell receipt + route extension, 6-order dispatch, 4-row fest, `transient`, `deadlock`, and `bound_reached`) | [engine.py](src/exhaustive_ref/engine.py), [workflows.py](src/exhaustive_ref/workflows.py), [run_m06_reference.py](scripts/run_m06_reference.py), [test_m06_reference.py](tests/test_m06_reference.py) |
| **M07** | Four-part execution snapshot capture/restore & SHA-256 `DecisionBank` with byte-equality checks | `5/5` exact restores in `fixed_calls`, `4/4` in `observation_policy`, `open_frontier` on missing entries, `resource_backing_rev` detection on identical rendered replies, and negative controls (`queued_messages`, `pending_effects`, `rng_state`) | [snapshot.py](src/checkpoint_replay/snapshot.py), [runtime.py](src/checkpoint_replay/runtime.py), [run_m07_fidelity.py](scripts/run_m07_fidelity.py), [test_m07_fidelity.py](tests/test_m07_fidelity.py) |
| **M08** | Workflow-grounded swap certifier over reachable states (`WorkflowReachableDomain`, `certify_workflow_swap`) replacing lookup tables & tag whitelists | Checked 12 challenge domains directly on workflow `step()`: `3` certified (`minimal_receipt D<->C`, `fest ack`, `ticket set_union`) and `9` rejected with minimal counterexamples (`rich_receipt D<->C`, reader-between-writes, ordered log, hidden alias, transient recovery, uninstrumented fallback) | [certification.py](src/dpor_explorer/certification.py), [run_m08_certify.py](scripts/run_m08_certify.py), [test_m08_certification.py](tests/test_m08_certification.py) |
| **M09** | Source-DPOR + sleep sets with auto-certified pairs (`certified_action_pairs`) and matched baselines | All 4 sound methods achieved `Sig Match = True` (`0` missing, `0` unexpected) across all 13 cases; reduced schedules on `minimal D/C` (`2->1`), `dispatch` (`6->4`), `fest:ack` (`2->1`), `ticket_writers_with_reader` (`6->4`), and `delayed_enable_backtrack` (`3->2`). `lossy_state_only_diagnostic` missed bugs on 6 cases | [models.py](src/dpor_explorer/models.py), [explorer.py](src/dpor_explorer/explorer.py), [run_m09_baselines.py](scripts/run_m09_baselines.py), [test_m09_baselines.py](tests/test_m09_baselines.py) |
| **M10** | Cloud 4-cell paired receipt probe + controls + `dataset_release` schedule-reuse pilot | Cloud probe: `{S1, S2, S4}` in all 4 cells (`0` bugs), `D=0` on minimal/byte-identical/length-matched metadata controls, `D=1` on rich (`request_review` vs. `finish`), `infeasible_continuation` on fixed-call replay, `2/2` vs `1/2` stale in saved-route extension. Reuse pilot: `|B0|=0`, `|B1|=1`, fresh certified DPOR `1->2` (`1/1` recovered), keeping `E->V` misses `1/1` while `V->E` recovers `1/1` | [pilot_m10.py](src/dpor_explorer/pilot_m10.py), [run_m10_pilot.py](scripts/run_m10_pilot.py), [test_m10_pilot.py](tests/test_m10_pilot.py) |
| **M11** | Offline qualification & calibration of **PASC** (`Open Library 5069b09`) and **Sieve** (`RabbitMQ recreate`) | PASC trace parsed (`6` commits vs `14` silent, `<peer_activity>` injections `9`/`12`, native `_step_lock` prefix `6` schedules DPOR match, adapted `ambient_l3` vs `commit_bound` `1->0` bugs). Sieve `763cd38` calibrated (`0` clean / `6` perturbed alarms matching demo, adapted `timestamp_only` `2` sigs vs `owner_uid` `1` sig, `12` schedules DPOR match) | [pasc_qualify.py](src/external_cases/pasc_qualify.py), [sieve_qualify.py](src/external_cases/sieve_qualify.py), [run_m11_qualify.py](scripts/run_m11_qualify.py), [test_m11_qualify.py](tests/test_m11_qualify.py) |
| **M12–v1.1** | Confirmatory protocol (`v1.0`, `7 Dec 2026`) + post-feedback amendment (`v1.1`, `8 Dec 2026`) | Locked pilot vs. held-out splits, endpoints (`RQ1–RQ3` + `B1 - T01`), BFS oracle & perturbation inference, workflow-grounded certification, role-normalized signatures, MCP Stateless DPOR, and upgraded `M17` rules | [protocol.md](docs/protocol.md), [research-log.md](docs/research-log.md), [recreating_result_plan.md](recreating_result_plan.md) |
| **M13** | Held-out bounded coverage, cost, memory, BFS oracle, inferred footprints & workflow-grounded M08 (`H1–H3b`) | `0` missing / `0` unexpected across `reachable_signatures` BFS oracle, all `4` sound manual explorers, AND `inferred_field_rw_dpor` / `inferred_certified_dpor` (`20` held-out + `2` depth-bound cases); M08 `2` certified / `4` rejected (`1.047 ms` on real workflows); `certified_observer` beats `field_rw` on `shared_advisory` (`1 vs 6`, `8 vs 24`) & scales `k4_s2_faulty0` (`2520 -> 1`, `0.147 ms` warm / `12.415 ms` cold vs `51.103 ms` exh); `inferred` trims `H3a` further (`3, 5, 2, 6` vs `6, 9, 6, 9`); `lossy` misses `7` cases | [heldout_workflows.py](src/exhaustive_ref/heldout_workflows.py), [heldout_models.py](src/dpor_explorer/heldout_models.py), [heldout_runner.py](src/dpor_explorer/heldout_runner.py), [run_m13_m14_confirmatory.py](scripts/run_m13_m14_confirmatory.py), [test_m13_m14_confirmatory.py](tests/test_m13_m14_confirmatory.py) |
| **M14** | Independent fork tracing, paired field effects & `B1 - T01` reuse (`H1–H3b`) | Independent M06 fork audit + canonical normalization across all 4 families; `D(rich) - D(minimal) = +1` across `H1`, `H2`, `H3a`, `H3b` plus required-failover guard; `B1 - T01` shows `|B0|=0, |B1|=1` with default `T01` missing `1/1` on `H1`/`H3a`/`H3b` and alt missing `1/1` on `H2` (vs `0` missed by fresh DPOR), zero-defect `N/A`, and `inapplicable_recipe` control | [heldout_runner.py](src/dpor_explorer/heldout_runner.py), [run_m13_m14_confirmatory.py](scripts/run_m13_m14_confirmatory.py), [test_m13_m14_confirmatory.py](tests/test_m13_m14_confirmatory.py) |
| **Derived + Random** | Footprint-free `(state, depth)` BFS oracle + perturbation-inferred footprints + 60-workflow randomized soundness checks | `reachable_signatures` matches `20/20` held-out exhaustive sets (`81` states on `k4_s2_faulty0` in `1.20 ms` / `0.673 ms` in runner); `InferredFootprintWorkflow` achieves `Miss=0, Unexp=0` on all `20` held-out workflows and all `60` random multi-agent workflows | [derived.py](src/dpor_explorer/derived.py), [run_derived.py](scripts/run_derived.py), [test_randomized_dpor_soundness.py](tests/test_randomized_dpor_soundness.py) |
| **Real Systems (MCP)** | MCP JSON-RPC / HTTP `tools/call` gateway + Stateless Source-DPOR via snapshot reset & prefix replay | Across `12` real SQLite (`set_authorizer`), Git CLI + `pytest`, and FastAPI K8s HTTP backends: `0` missing / `0` unexpected everywhere; SQLite shard batch `90 -> 1` (`98.9%`, `15,255.5 -> 203.8 ms`), Git disjoint branches `6 -> 1` (`83.3%`, `8,417.5 -> 1,551.6 ms`), K8s `resize_pvc:status_only` `12 -> 4` (`66.7%`) vs `gen_cap_bound` `12 -> 9` | [gateway.py](src/real_systems/gateway.py), [stateless_dpor.py](src/real_systems/stateless_dpor.py), [sqlite_backend.py](src/real_systems/sqlite_backend.py), [git_backend.py](src/real_systems/git_backend.py), [k8s_http_backend.py](src/real_systems/k8s_http_backend.py), [run_real_systems.py](scripts/run_real_systems.py), [test_real_systems_dpor.py](tests/test_real_systems_dpor.py) |
| **M17 (Upgraded)** | Live multi-fork LLM evaluation (`LazyDecisionBank`, non-circular prompts, `repeats=5`, `forks=3`, API error exclusion) | `556` live calls (`278` Groq `openai/gpt-oss-120b` + `278` Gemini requested `gemini-2.5-flash` -> resolved `gemini-3.5-flash-lite`, `0` errors excluded, `576` lazy-bank hits / `76` misses); emergent repeat flips (`H1` up to `12/20`), `delta_D=+1.0` on `H2`/`H3a` PVC/`H3b`, `H1` & `H2` cross-model bug/reuse differences, `0` missed by sound DPOR vs `lossy` misses | [providers.py](src/live_agents/providers.py), [m17_workflows.py](src/live_agents/m17_workflows.py), [run_m17_live_agents.py](scripts/run_m17_live_agents.py), [test_m17_live_harness.py](tests/test_m17_live_harness.py), [findings.md](findings.md) |

### Remaining Optional / Final Milestones (`M15–M21`)
- **Optional Extensions:** `M15` rule-cache invalidation/break-even, `M16` live Docker PASC Git transfer, `M18` budgeted `Jev` test ranking.
- **M15–M18 (Conditional/Optional):** Rule caching (`M15`), PASC Git transfer (`M16`), sampled live LLM runs (`M17`), budgeted ranking / `Jev` (`M18`).
- **M19–M21:** Claim selection, independent clean-checkout reproduction, and final manuscript/thesis writing.

---

## 2. M10 Second Design Review Decisions (7 Dec 2026)

1. **Schedule Reuse (`B1 - T01`):** **Retained** for `M12–M14` alongside RQ1–RQ3.
2. **M11 External Qualification Target:** Qualify **both PASC (`Open Library 5069b09`, local `PASC/`) and Sieve (`RabbitMQ recreate`, local `sieve/` at `763cd38`) offline first** using shipped artifacts before deciding on any live container/LLM runs (`M16`/`M17`).
3. **Remaining M12 Boundaries to Confirm at Protocol Freeze:**
   - Train/dev vs. held-out family splits and scaling range (`M13–M14`).
   - Confirm optional status of `M15` (rule caching) and `M18` (`Jev`), and whether `M16` uses offline PASC models only or live Docker runs.
   - Commit clean M06–M11 milestone artifacts before confirmatory runs.

---

## 3. Exact Next Steps

1. **Conduct M14 Third Design Review:** Review the held-out `H1–H3b` evidence ([run_m13_m14_confirmatory.py](scripts/run_m13_m14_confirmatory.py)) and decide whether to:
   - Proceed directly to **M19–M21** (claim selection, clean-checkout reproduction, final report/thesis), OR
   - Run one or more conditional extensions (`M15` rule-cache invalidation/break-even, `M16` live Docker PASC Git transfer, `M17` <=20-fork live LLM sampling, or `M18` budgeted `Jev` test ranking).

---

## 4. Verification Commands (All Currently Passing)

```powershell
# Run full unit test suite (53 tests including 60 randomized workflows and real-system MCP tests)
python -m unittest discover -s tests -v

# Regenerate milestone tables
python scripts/run_m06_reference.py
python scripts/run_m07_fidelity.py
python scripts/run_m08_certify.py
python scripts/run_m09_baselines.py
python scripts/run_m10_pilot.py
python scripts/run_m11_qualify.py
python scripts/run_derived.py
python scripts/run_m13_m14_confirmatory.py
python scripts/run_real_systems.py

# Re-run live Groq & Gemini M17 multi-fork agentic experiments (uses .env keys)
python scripts/run_m17_live_agents.py --forks 3 --repeats 5
```
