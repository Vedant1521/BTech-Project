# M19 Confirmatory Claim Decision & Pre-Registered Retreat Gate

- **Evaluation Branch:** `unified/publication-v1` (pinned code commit `5e23aad`, artifact commit `a2853c4`)
- **Confirmatory Protocol:** [`docs/protocol-v2.1.md`](protocol-v2.1.md) (`v2.1`, frozen strictly prior to confirmatory execution at `e30d316`)
- **Verified Manifest Digest:** `e5c97811f464edaabfcd05f549ec713b83f26f9bc35781ac58f5d4641be1b2be` ([`runs/confirmatory-v2.1/manifest.json`](../runs/confirmatory-v2.1/manifest.json))
- **Pre-Registered Gate File:** [`runs/confirmatory-v2.1/m19-gate.json`](../runs/confirmatory-v2.1/m19-gate.json)

---

## 1. Observed Confirmatory Gate Metrics (`U1–U4` & `M15`)

Evaluating Protocol v2.1 §5 without post-hoc threshold edits yielded:

| Gate Criterion (Protocol v2.1 §5) | Threshold | Observed Result | Pass? |
| --- | --- | --- | --- |
| Soundness across all closed unseen cases (`U1–U4`, `15` cases × `8` sound modes) | `sound_missing_total = 0` & `sound_unexpected_total = 0` | `0` missing / `0` unexpected | Yes |
| Non-trivial reduction ($\ge 25\%$) on unseen cases | $\ge 1$ unseen case | `13 / 15` unseen cases (`7 / 15` schedule wins over `FIELD_RW_DPOR`) | Yes |
| Strict schedule improvement over `ALBERT_ODPOR_CS_OB` on `U1–U4` | `cert_vs_albert_schedule_wins >= 1` | `0 / 15` (exact tie on all 15 unseen cases; both cut `u4:sku_batch_n4_aud` `120 -> 16`) | **No** |
| End-to-end wall-time win (warm amortized vs `ALBERT_ODPOR_CS_OB`) | `cert_vs_albert_warm_time_wins >= 1` **or** `shared_state` `break_even_runs <= 5` | `1 / 15` unseen warm end-to-end wins (`u4:sku_batch_n4_aud`: `2.553 + 2.901 = 5.454 ms` vs `10.304 ms`); batched `M15` `break_even_runs` = `35` (`shared_state`) and `34` (`unseen_sku`) vs uncached `off` (`product = null`) | Partial (`1/15` win) |
| **Overall Gate Verdict** | All criteria met | **`methods_claim_maintained = false` · `retreat_triggered = true`** | **Retreat Triggered** |

---

## 2. Adopted Paper Positioning (`M19`)

Following [`docs/milestones.md`](milestones.md#m19-retreat-or-confirm-the-paper-claim) and [`docs/protocol-v2.1.md`](protocol-v2.1.md#5-pre-registered-m19-decision--retreat-rule-p17), the manuscript headline **retreats any claim of universal schedule-count or single-run algorithmic superiority over published context-sensitive observer-aware DPOR (`ALBERT_ODPOR_CS_OB`)**.

Instead, the verified contributions stand in this exact order:

1. **Primary Contribution (`RQ2`): Causal Single-Field Tool-Reply Effects & Tie-Break-Sensitive Reuse.**
   - Holding underlying state transitions, model instructions, and bystander contexts fixed (enforced recursively by RFC-6901 `verify_structural_equivalence`), surfacing a single truthful observation field dramatically reduces stale operational failures across staged 6-arm evaluations (`minimal`, `byte_identical`, `schema_only`, `name_only`, `length_matched_padding`, `rich`):
     - `U1_k8s_hpa`: stale acceptances drop `118/128 -> 52/128` while fresh completions rise `10/128 -> 76/128` (`0` unnecessary reviews; all 5 non-rich controls remain at `10/128`).
     - `U2_git_merge_queue`: stale merges drop `28/128 -> 3/128` and fresh completions rise `100/128 -> 125/128` (`changed_violation_set_forks`: `2 -> 0`).
     - `staged_routing_degraded`: stale acceptances drop `55/128 -> 50/128` (`fresh_completions: 73 -> 78`), while `staged_routing_healthy` causes `0` unnecessary reviews (`128/128` fresh).
   - Under single-policy `B1 - T01` reuse (`fallback_bypass`, `unseen_u4_escrow_bypass`), naive DPOR schedule reuse misses `1/1` reachable bugs under `3/6` actor tie-break priority permutations (`worst_missed = 1`, `best_missed = 0`, `median_missed = 0.5`), whereas 64-seed matched random scheduling misses `39.06%` (`25/64`) and `45.31%` (`29/64`), and an online RECONTEST selector misses `0/1` (`recontest_missed = 0`).

2. **Secondary Contribution (`RQ1` & Formal Verification Tooling): Soundness-Preserving Certified Observer Verification.**
   - Optimal-DPOR wakeup trees (`_WakeupNode`), 3-scope dynamic tracing (`TraceRecorder`), 5-obligation swap certification (`indirect-disable` repaired), and O(1) operation-template micro-domains (`PairCache`) preserve `0/0` bounded violation parity across all `15` unseen `U1–U4` configs, all `45` real-backend SQLite/Git/K8s runs (`9 × 5`), `10,000` randomized workflow seeds (`2,538` buggy instances; `115,379` exhaustive schedules; `0` failures), `7/7` verifier mutants killed, and `25/25` `CBMC 5.95.1` model-check comparisons.
   - At `num_skus = 10` (`U4` `u4:sku_batch_n10_noaud`), both `EXHAUSTIVE` (`686,430` schedules) and `FIELD_RW_DPOR` (`258,117` schedules) exhaust the genuine `30.0s` timeout budget, while `ODPOR_OBSERVERS` (`0.86 ms`), `ALBERT_ODPOR_CS_OB` (`0.79 ms`), and `CERTIFIED_OBSERVER_DPOR` (`0.44 ms` search + `0.28 ms` cert) solve the frontier in `1` schedule.

3. **Explicit Negative Boundaries Reported Transparently:**
   - Schedule parity with `ALBERT_ODPOR_CS_OB` (`0` schedule wins) and cold certification overhead (`~19.5–24.5 ms`), plus `0%` pruning on serialized Git commits (`git:shared_*`).
   - `LOSSY_STATE_ONLY_DIAGNOSTIC` misses failures on `u2:git_merge_queue:ambient` and `u4:sqlite_escrow:rich` (confirming observation omission breaks soundness).
   - `M18` pre-fork ranking (`rows_evaluated = 12`, `GroupKFold`) yields `average_precision = 0.50` across ranker, shuffled, and conflict baselines; `RQ4` is explicitly dropped from headline claims per Protocol v2.1 §4.
   - `M17` remains calibrated offline via `MockTransport` (`total_calls = 115`, `api_or_parse_errors_excluded = 0`, `has_live_api_keys = false`, labeled `calibrated_offline_pipeline_mock_no_api_keys`).
