# Confirmatory Protocol (`protocol-v2.1.md`) — Prospective Unseen Freeze

**Version:** `v2.1`
**Freeze Status:** Committed strictly **before** any confirmatory execution on `U1–U4` or manifest-backed `M13–M18` sweeps (`paper_prewrite/` regeneration).
**Branch:** `unified/publication-v1`
**Supersedes:** [`docs/protocol.md`](protocol.md) (`v2.0`) and [`docs/protocol-v1.md`](protocol-v1.md) (`v1.0` exploratory).

---

## 1. Strict Corpus Separation (`Dev Pilot` vs. `Dev Held-Out` vs. `Unseen Confirmatory`)

All previously constructed or tuned workloads remain permanently partitioned into Development (`Dev`):
- **Dev Pilot (`M06–M11`):** `routing:*`, `receipt_probe:*`, `receipt_route_ext:*`, `dispatch:*`, `fest:*`, `ticket_writers_with_reader`, `delayed_enable_backtrack`, `dataset_release:*`, `control:*`, `PASC/openlibrary-5069b09`, `sieve/recreate`.
- **Dev Historical (`H1–H3b`):** Inspected during `protocol-v1` / `M13–M14` iterations. Used strictly for regression verification, cache ablation setup, and bug fixing — **never** reported as prospective unseen confirmatory numbers.

The **Prospective Unseen Confirmatory Roster (`U1–U4`)** comprises four newly specified, structurally disjoint multi-agent families (`src/workflow_specs/unseen.py`, backed by independent references in `src/exhaustive_ref/unseen_workflows.py` and real `StagedWorkflow` / `SQLiteStore` / `GitStagedBackend` / `K8sStagedBackend` / `GenericMCPBackend` adapters):

| Family ID | Domain & Backend Substrate | Actors & Schedulable Boundary | Intervened Field (RFC-6901) & Mechanisms | Scaling / Control Variants |
| --- | --- | --- | --- | --- |
| **`U1` · `unseen_k8s_hpa_scale`** | Kubernetes HPA & Pod Disruption operator (`K8sStagedBackend` + independent ref) | `autoscaler`, `drainer`, `reconciler` (`read_state -> evict / delete_resource / wait`) | `/observed_generation` on `read_state`; tests generation drift during scale-down | Faulty vs. generation-guarded clean repair |
| **`U2` · `unseen_git_merge_queue`** | CI Merge Queue (`GitStagedBackend` + independent ref) | `author_sec`, `ci_runner`, `merge_bot` (`commit_patch`, `run_tests`, `read_review`, `approve_merge`/`request_retest`) | `/digest/tested_files_sha` on `read_review`; tests untested security-patch merge vs. validated retest | Faulty vs. guarded clean merge + reuse across commit-bound vs. ambient |
| **`U3` · `unseen_mcp_refund_escrow`** | Support Refund & Escalation MCP Tool Graph (`GenericMCPBackend` + superstep batch + `timeout_after_commit` + independent ref) | `triage`, `refund_worker`, `audit_gate` (`update_tier`, `refund_claim`, `read_claim`, `finalize_payout`/`request_review`) | `/claim_epoch` on `read_claim`; tests double-settlement under concurrency & idempotent timeout retries | Unchecked vs. epoch-guarded + idempotency-key deduplication |
| **`U4` · `unseen_sqlite_order_escrow`** | Order Reserve & Fulfillment Escrow (`SQLiteStore` + independent ref) | `warehouse`, `payment_bot`, `fulfillment` (`reserve_sku`, `settle_invoice`, `get_escrow`, `ship_order`) | `/committed_epoch` on `get_escrow`; non-trivial `B1 - T01` upgrade (`v0` disjoint vs. `v1` epoch-linked) | Paired reuse (`v0 -> v1`), `num_skus=2,3,4` cache scaling, plus `num_skus=8` real `30.0s` timeout frontier control |

All sibling variants (minimal/rich, clean/faulty, `v0`/`v1`, shard counts) stay grouped inside their assigned family.

---

## 2. Predeclared Measurement, Repeat, Block-Randomization & Timeout Rules

1. **Exact Bounded Reference & Parity (`RQ1`):**
   - Every finite closed model in `U1–U4` must match its separately authored `src/exhaustive_ref/unseen_workflows.py` oracle with `0` missing and `0` unexpected normalized `ViolationSignature(workflow, invariant, role, detail)` entries.
   - Any explorer mismatch in `EXHAUSTIVE`, `PERSISTENT_DPOR`, `SOURCE_DPOR`, `COARSE_RW_DPOR`, `FIELD_RW_DPOR`, `ODPOR_OBSERVERS`, `ALBERT_ODPOR_CS_OB`, or `CERTIFIED_OBSERVER_DPOR` invalidates that method's soundness claim. `LOSSY_STATE_ONLY_DIAGNOSTIC` is isolated strictly as a negative diagnostic comparator.
2. **Timing, Memory & Timeout Rigor (`RQ3` & `M15`):**
   - Benchmark comparisons run in **`15` block-randomized repeats** per configuration on one pinned workstation (`Python 3.12.13`, `uv.lock`), preceded by unrecorded warm-up iterations and calibrated inside `>= 50 ms` batch loops when individual iterations take `< 10 ms`.
   - Report **median and IQR** alongside wall time components (`search_ms`, `audit_ms`, `cert_cold_ms`, `cert_warm_ms`, cache hit/miss counts), **peak RSS (`psutil`)**, and separately sampled `tracemalloc` allocations (never timing `tracemalloc`-instrumented runs!).
   - **Real timeout frontier (`>= 30.0s`):** Timeout controls must execute against a genuinely configured `timeout_s = 30.0` (e.g., `UnseenSkuBatchWorkflow(num_skus=8)`), recording exact `timed_out=True`, `elapsed_ms >= 30_000`, `schedules_completed_before_cutoff`, and excluding incomplete runs from 100%-coverage claims.
3. **Six-Arm Intervention & Five-Stage Funnel (`RQ2`):**
   - Run all 6 arms via `ReplyContractMutator`: `minimal`, `byte_identical`, `schema_only`, `name_only`, `length_matched_padding`, and `rich`.
   - Log exact RFC-6901 `json_pointer`, validate backend truthfulness via `verify_truthful_intervention`, and enforce structural bystander equivalence via `verify_structural_equivalence`.
   - Report all five funnel denominators (`legal_forks -> equal_post_effect_state -> changed_recipient_input -> changed_next_action -> changed_violation_set`), prose-only divergence (`D_prose`), the `2x2` action × outcome matrix, and operational usefulness (`task_completions`, `required_reviews`, `unnecessary_reviews`, `stale_publications_accepted`, `mean_tool_calls`).
4. **Non-Trivial Four-Cell Schedule Reuse (`B1 - T01`):**
   - Evaluate single-policy workflows spanning all four outcome cells (`fallback_bypass`, `shifted_witness`, `invariant_null`, `repair_control`) across all $k!$ (up to 24) DPOR actor-priority permutations $\Pi$, alongside an online **RECONTEST-style change selector** and **64-seed uniform online random comparator** matched to `max(old_schedules)` (zero `B1` label leakage).

---

## 3. Power Calculation & Live-LLM Governance (`M17` / `P1.8`)

Under paired two-sided family sign-flip testing (`alpha = 0.05`, desired `power = 0.80`) computed prior to execution using normal approximation across fork clusters:
- At within-cluster noise `SD = 0.30`: detecting `delta = 0.35` requires `n >= 6` independent clusters (minimum exact two-sided family sign-flip `p = 2 / 2^6 = 0.03125`); detecting `delta = 0.25` requires `n >= 12` fork clusters (`delta = 0.20` -> `18`).
- At `SD = 0.40` (`delta = 0.25` to `0.35`), `n = 11..21` fork clusters are required; at `SD = 0.50`, `n = 17..32`.
- **Execution hygiene:** Live trials use decoupled multi-actor policies (`>= 2` live agents per workflow), store `K >= 5` independent draws per `(fork, arm, order)` in randomized execution order, verify exact returned `resolved_model` headers on every response (failing loudly on silent aliasing), include `no_tool_call` / `malformed_model_output` as explicit outcomes rather than dropping them quietly, classify failures with the MAST taxonomy, and omit `policy_rng` / hidden metadata from prompts.
- **Honest credential gate:** Zero external API keys or local Ollama weights are bundled in the repository (`env_exists=False`). No synthetic response may ever be mislabeled as a hosted LLM API call; offline CI exercises the complete multi-actor HTTP transport (`MockTransport`), serializer, `LazyDecisionBank`, MAST tagging, and power analysis cleanly while awaiting `.env` credentials for hosted API trials.

---

## 4. Pre-Registered M18 Ranking Governance (Optional `RQ4` Extension)

- Allowed feature set is strictly restricted to **pre-fork observables** (`src/dpor_explorer/ranking.py:PRE_FORK_ALLOWED_FEATURES`): actor names, action/tool schemas, normalized queue counts, read/write key overlap counts, and prior turns before either candidate step executes. Fault IDs, fixture names, post-fork replies, and ground-truth labels remain strictly excluded and AST/unit tested.
- Evaluate exclusively with **family-held-out cross-validation (`GroupKFold` / leave-one-family-out)** comparing uniform random, `PCT`, `POS`, simple conflict heuristic, logistic regression, `Jev`/calibrated scorer, and a **shuffled-score control**. Drop `RQ4` from headline claims if learned ranking fails to outperform the conflict heuristic or shuffled control cleanly.

---

## 5. Pre-Registered M19 Decision & Retreat Rule (`P1.7`)

Upon completing `U1–U4` confirmatory sweeps (`runs/` manifests), evaluate the strict M19 methods gate **without post-hoc threshold adjustment**:
1. **Maintain Methods + Empirical Claim** *only if* on unseen families `U1–U4` and M15 shared-state scaling:
   - `CERTIFIED_OBSERVER_DPOR` achieves `0` missing and `0` unexpected signatures across every closed workflow (100% soundness parity against `exhaustive_ref`), **AND**
   - achieves `>= 25%` schedule reduction on multi-writer / commutative-set unseen/scaling cases, **AND**
   - beats faithful context-sensitive observer DPOR (`ALBERT_ODPOR_CS_OB`) end-to-end on wall time (including `<= 5`-run warm M15 amortized cost, breaking even over cold certification overhead).
2. **Retreat Rule (Triggered Automatically if any condition above fails):**
   If `CERTIFIED_OBSERVER_DPOR` ties `FIELD_RW_DPOR` / `ALBERT_ODPOR_CS_OB` on schedule count or loses on end-to-end wall time after certification/cache amortization on `U1–U4`, **explicitly retreat the headline algorithmic speedup claim** in `paper_prewrite/main.tex` to:
   - **Primary Contribution:** The causal reply-field empirical study (`RQ2`: 6-arm controlled interventions, 5-stage funnel, operational utility controls, and tie-break-sensitive `B1 - T01` reuse across staged SQLite/Git/K8s/MCP systems), paired with **sound M08/M15 schema-certified observer verification (`RQ1`)** as reproducible correctness-preserving tooling (reporting negative scaling/overhead regimes transparently in their own Results subsection).
