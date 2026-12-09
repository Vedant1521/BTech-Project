# Current State of the Project

**9 December branch update.** The December 6 tables below describe the original baseline. The repair branch includes both earlier audits and uses locally checked sleep sets. The M10 design review remains open. [Verification and remaining research work](docs/findings.md#repair-status-on-codexverified-findings)

**Last updated:** 6 December 2026  
**Current milestone:** Completed **M06–M10** · Paused at **M10 Second Design Review** (before **M11**)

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

### Not Started Yet (`M11–M21`)
- **M11:** Qualify external workflow (`PASC` and/or `Sieve`).
- **M12:** Freeze confirmatory protocol (`protocol.md`).
- **M13–M14:** Run confirmatory scaling, verification-cost, and decision-trace experiments.
- **M15–M18 (Conditional/Optional):** Rule caching (`M15`), PASC Git transfer (`M16`), sampled live LLM runs (`M17`), budgeted ranking / `Jev` (`M18`).
- **M19–M21:** Claim selection, independent clean-checkout reproduction, and final manuscript/thesis writing.

---

## 2. What You Need to Establish Before Proceeding Further

Because **M10** is the **Second Design Review** gate in [docs/milestones.md](docs/milestones.md#L79), establish and confirm these **5 points** (with your supervisor where needed) before starting **M11–M14**:

1. **Retain or drop the Schedule-Reuse question (`B1 - T01`) for M12–M14:**
   - M10 demonstrated a clean representative-dependent miss on `dataset_release` (`0/1` recovered when keeping `E->V`, `1/1` when keeping `V->E`), and a `2/2` vs `1/2` exposure shift on the cloud saved-route extension.
   - *Decision needed:* Confirm you want to carry `B1 - T01` reuse measurements forward into M12–M14 alongside RQ1–RQ3.

2. **Confirm the M10 paired intervention is clean (no hidden confounders):**
   - Verify you are satisfied that M10 varied *only* the targeted reply field (while keeping underlying business updates, other actor returns, prompt instructions, and measurement points fixed), as checked by the byte-identical and length-matched metadata controls.

3. **Choose the M11 external qualification target and execution mode:**
   - **PASC (`Open Library 5069b09`, native 2-agent Git workspace):** Already cloned in `PASC/`. Note from local inspection: shipped artifacts do not include raw `runs/` or midpoint checkpoints, and live re-execution requires Docker (`~1 GB` image) + an LLM API key.
     - *Practical choice to establish:* Do you want to qualify PASC **offline first** using the shipped `FINAL_results/figure_2/figure_2_example_traj_pasc` trace (`agent_0/trajectory.json`, `agent_1/trajectory.json`, `merge_report.json`) to build a deterministic replay/lock-order model (zero Docker/API cost), or run live Docker containers later in M16?
   - **Sieve (`RabbitMQ recreate`, cloud calibration / adapted multi-agent case):** Requires fetching Sieve's `763cd38` trace/oracle files (or modeling its controller reference vs. perturbed events offline) and documenting any added agents/drain receipt explicitly as an **adapted** fixture.
   - *Decision needed:* Start M11 with **PASC offline trace qualification**, **Sieve**, or **both**?

4. **Set the M12 confirmatory scope boundaries (what is IN vs. OUT for your BTech timeline):**
   - **Workflow splits & scaling (M12–M14):** Establish which workflow families serve as development vs. held-out confirmatory cases, and how far to scale agents/contention/keys (including at least one case where DPOR overhead costs time).
   - **Optional extensions (`M15–M18`):** Explicitly confirm which optional milestones stay **out** vs. **in**:
     - `M16` (PASC Git transfer) — recommended **in** (at least via offline/reconstructed policy model) to give a second domain outside cloud ops.
     - `M17` (small live-LLM fork sample via local `llama.cpp` or hosted API) — optional, only if you want live-LLM evidence beyond deterministic policies.
     - `M15` (rule-caching optimization) & `M18` (`Jev` / ranking) — recommended **skip/defer** unless time permits.

5. **Clean Git checkpoint before M11:**
   - Commit the verified M06–M10 code, `.gitignore`, updated `docs/research-log.md`, and `current_state.md` cleanly (after verifying `git status` excludes `PASC/` and `__pycache__/`).

---

## 3. Exact Next Steps

1. **Hold the M10 Second Design Review** with your supervisor using the 5 questions in Section 2.
2. **Record the M10 review outcome** in [docs/research-log.md](docs/research-log.md) (updating the M10 row and `Next design review` line).
3. **Begin M11 (`Qualify an external workflow`):** Replay/extract the upstream trace and scheduling boundaries for your chosen external case (`PASC` `figure_2_example_traj_pasc` and/or `Sieve` `recreate`) and document native vs. adapted parts.
4. **Freeze `protocol.md` (M12)** before running the M13–M14 confirmatory comparison tables.

---

## 4. Verification Commands (All Currently Passing)

```powershell
# Run full M06-M10 unit test suite (33 tests)
python -m unittest discover -s tests -v

# Regenerate milestone tables
python scripts/run_m06_reference.py
python scripts/run_m07_fidelity.py
python scripts/run_m08_certify.py
python scripts/run_m09_baselines.py
python scripts/run_m10_pilot.py
```
