# Current State of the Project

**Last updated:** 7 December 2026  
**Current milestone:** Completed **M11** (Offline qualification of **PASC** and **Sieve**) · Ready for **M12** (Freeze confirmatory protocol)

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

### Completed & Verified Implementation (`M06–M10`)
All code below is implemented in Python 3 (zero external pip dependencies required) and verified with **`python -m unittest discover -s tests -v`** (**33/33 tests passing in 0.156s**):

| Milestone | What Was Built | Verified Result | Key Files |
| --- | --- | --- | --- |
| **M06** | Independent finite-state exhaustive DFS enumerator (AST-verified zero DPOR imports) | Verified 19 reference/control cases (3 routing orders with 1 stale in `R->D->P`, `atomic_guard` 0 bugs, Option A vs. selected-only sensitivity, 4-cell receipt + route extension, 6-order dispatch, 4-row fest, `transient`, `deadlock`, and `bound_reached`) | [engine.py](src/exhaustive_ref/engine.py), [workflows.py](src/exhaustive_ref/workflows.py), [run_m06_reference.py](scripts/run_m06_reference.py), [test_m06_reference.py](tests/test_m06_reference.py) |
| **M07** | Four-part execution snapshot capture/restore & SHA-256 `DecisionBank` with byte-equality checks | `5/5` exact restores in `fixed_calls`, `4/4` in `observation_policy`, `open_frontier` on missing entries, `resource_backing_rev` detection on identical rendered replies, and negative controls (`queued_messages`, `pending_effects`, `rng_state`) | [snapshot.py](src/checkpoint_replay/snapshot.py), [runtime.py](src/checkpoint_replay/runtime.py), [run_m07_fidelity.py](scripts/run_m07_fidelity.py), [test_m07_fidelity.py](tests/test_m07_fidelity.py) |
| **M08** | Finite-domain exhaustive swap certifier across all 5 soundness obligations | Checked 12 challenge domains: `3` certified (`minimal_receipt D<->C`, `fest ack`, `ticket set_union`) and `9` rejected with minimal counterexamples (including `rich_receipt D<->C`, reader-between-writes, ordered log, hidden alias, transient recovery, uninstrumented fallback) | [certification.py](src/dpor_explorer/certification.py), [run_m08_certify.py](scripts/run_m08_certify.py), [test_m08_certification.py](tests/test_m08_certification.py) |
| **M09** | Source-DPOR + sleep sets and matched baselines (`exhaustive`, `coarse_rw_dpor`, `field_rw_dpor`, `certified_observer_dpor`, `lossy_state_only_diagnostic`) | All 4 sound methods achieved `Sig Match = True` (`0` missing, `0` unexpected) across all 13 cases; reduced schedules on `minimal D/C` (`2->1`), `dispatch` (`6->4`), `fest:ack` (`2->1`), `ticket_writers_with_reader` (`6->4`), and `delayed_enable_backtrack` (`3->2`). `lossy_state_only_diagnostic` missed bugs on 6 cases | [models.py](src/dpor_explorer/models.py), [explorer.py](src/dpor_explorer/explorer.py), [run_m09_baselines.py](scripts/run_m09_baselines.py), [test_m09_baselines.py](tests/test_m09_baselines.py) |
| **M10** | Cloud 4-cell paired receipt probe + controls + `dataset_release` schedule-reuse pilot | Cloud probe: `{S1, S2, S4}` in all 4 cells (`0` bugs), `D=0` on minimal/byte-identical/length-matched metadata controls, `D=1` on rich (`request_review` vs. `finish`), `infeasible_continuation` on fixed-call replay, `2/2` vs `1/2` stale in saved-route extension. Reuse pilot: `|B0|=0`, `|B1|=1`, fresh certified DPOR `1->2` (`1/1` recovered), keeping `E->V` misses `1/1` while `V->E` recovers `1/1` | [pilot_m10.py](src/dpor_explorer/pilot_m10.py), [run_m10_pilot.py](scripts/run_m10_pilot.py), [test_m10_pilot.py](tests/test_m10_pilot.py) |

| **M11** | Offline qualification & calibration of **PASC** (`Open Library 5069b09`) and **Sieve** (`RabbitMQ recreate`) | PASC trace parsed (`6` commits vs `14` silent, `<peer_activity>` injections `9`/`12`, native `_step_lock` prefix `6` schedules DPOR match, adapted `ambient_l3` vs `commit_bound` `1->0` bugs). Sieve `763cd38` calibrated (`0` clean / `6` perturbed alarms matching demo, adapted `timestamp_only` `2` sigs vs `owner_uid` `1` sig, `12` schedules DPOR match) | [pasc_qualify.py](src/external_cases/pasc_qualify.py), [sieve_qualify.py](src/external_cases/sieve_qualify.py), [run_m11_qualify.py](scripts/run_m11_qualify.py), [test_m11_qualify.py](tests/test_m11_qualify.py) |

### Not Started Yet (`M12–M21`)
- **M12:** Freeze confirmatory protocol (`protocol.md`).
- **M13–M14:** Run confirmatory scaling, verification-cost, and decision-trace experiments.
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

1. **Begin M12 (`Freeze the confirmatory protocol`):** Produce a dated `protocol.md` locking the dev vs. held-out workflow family splits, scaling matrix (`M13–M14`), `B1 - T01` reuse sampling/tie-break rules, and optional scope (`M16` vs. skipping `M15`/`M18`).
2. **Run M13–M14** confirmatory scaling, verification-cost, and decision-trace experiments.

---

## 4. Verification Commands (All Currently Passing)

```powershell
# Run full M06-M11 unit test suite (37 tests)
python -m unittest discover -s tests -v

# Regenerate milestone tables
python scripts/run_m06_reference.py
python scripts/run_m07_fidelity.py
python scripts/run_m08_certify.py
python scripts/run_m09_baselines.py
python scripts/run_m10_pilot.py
python scripts/run_m11_qualify.py
```
