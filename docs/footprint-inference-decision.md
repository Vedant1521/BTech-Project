# Footprint Inference Decision (M08 / P0.3)

## Decision Summary

1. **Core Soundness Boundary (Claims `(a)` and `(b)`):**  
   The soundness claims of this paper rest on **(a)** the explorer algorithms (Wakeup-Tree Optimal-DPOR, Source-DPOR, Persistent-DPOR, Aronis Observer-Aware ODPOR, Albert Context-Sensitive ODPOR, and Certified Observer DPOR) given a sound independence relation $I$, and **(b)** finite-domain & operation-template swap certification (`certify_swap` Checks 1–5 plus intermediate-guard symmetry) backed by dynamic 3-scope trace instrumentation (`AccessRecorder` / `GeneralSqliteTracer` / `WorkspaceTracer` / `GeneralHttpTracer` emitting `uninstrumented=True` fallback whenever opaque transitions occur). Neither core theorem relies on heuristic reachable-graph footprint inference.

2. **Status of `InferredFootprintWorkflow` (`src/dpor_explorer/derived.py`):**  
   Earlier pilot builds exposed conjunctive-guard misses (8 / 1,500 random seeds) in `InferredFootprintWorkflow`. Two repairs resolved those defects:
   - Added intermediate enabledness preservation checks (`before / after_a / after_b / after_both`) inside `InferredFootprintWorkflow._collect()` and explicit conservative conflict tokens for cyclic or truncated paths (`complete_horizon = False`).
   - Added runtime `audit_coverage=True` differential checking against `reachable_signatures(...)` when validating inferred workflows.
   - **Empirical Stress Verification (2026-12-14, commit `188f850` / Step 4):** `10,000` random multi-agent workflows (`2,538` buggy instances, `115,379` exhaustive schedules) evaluated across all 6 sound DPOR modes (`persistent_dpor`, `source_dpor`, `field_rw_dpor`, `odpor_observers`, `albert_odpor_cs_ob`, `certified_observer_dpor`) recorded **`0` signature mismatches (`0 / 2,538` buggy instances, rule-of-three 95% upper bound $\le 3/2538 = 0.118\%$)**.

3. **Treatment in the Manuscript:**  
   `InferredFootprintWorkflow` is documented strictly as a **bounded synthetic-stress generator adapter** for small finite models where hand-written footprints are absent; wherever `complete_horizon` cannot be established or external black-box tools lack trace hooks, uninstrumented/uncertified steps remain conservatively ordered (`instrumented=False`).
