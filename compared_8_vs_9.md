# Comparison: `runs/verification-20261208` vs `runs/verification-20261209`

Comparison between the baseline verification run in [`runs/verification-20261208`](runs/verification-20261208) and the post-fix verification run in [`runs/verification-20261209`](runs/verification-20261209), following the protocol in [`execution.md`](execution.md).

## Metadata & Environment

| Item | `runs/verification-20261208` | `runs/verification-20261209` |
| --- | --- | --- |
| Git HEAD | `cf1d38087969c8975909d1f77acf9a89e89b345c` | `a137c1bc0fde94cb4e6753c09338627b7c1e549a` (`d74a744` + `a137c1b`) |
| Git worktree | Dirty (29 modified/untracked files in [`worktree.txt`](runs/verification-20261208/worktree.txt)) | Clean (`git status --short` empty) |
| Unit tests | `55` tests in `195.575s` (`OK`) — [`tests.txt`](runs/verification-20261208/tests.txt) | `60` tests in `375.668s` (`OK`) — [`tests.txt`](runs/verification-20261209/tests.txt) |
| Live M17 contract | Historical `names` contract (`decision_contract` omitted in report JSON) | `--decision-contract arguments` (tool + validated argument target) |

---

## 1. Positives (What Improved in `20261209`)

1. **Experimental Source DPOR fixed all 6 missed bugs (`failed_instances`: `6` $\to$ `0`) and scaled to `10,000` seeds**
   - **`--seeds 3000 --experimental-source`:** [`20261208/source-experimental.json`](runs/verification-20261208/source-experimental.json) failed `6` of `787` buggy instances (seeds `493`, `752`, `1329`, `1392`, `1901`, `2712`, missing 1 signature each in both `field_rw_dpor` and `certified_observer_dpor`). [`20261209/source-experimental.json`](runs/verification-20261209/source-experimental.json) passed with **`failed_instances = 0`** across all `3,000` seeds (`787` buggy instances, `35,070` exhaustive schedules $\to$ `8,430` schedules, `31,135` search calls).
   - **`--seeds 10000 --experimental-source` (new scale run):** [`20261209/source-10000.json`](runs/verification-20261209/source-10000.json) completed with **`failed_instances = 0`** across `10,000` seeds (`2,538` buggy instances, `115,379` exhaustive schedules $\to$ `28,710` schedules, `75.1%` reduction, `105,041` search calls; `12,771.8 ms` `field_rw_dpor`, `24,658.6 ms` `certified_observer_dpor`).

2. **Expanded regression coverage (`55` $\to$ `60` passing tests)**
   - Added `5` new tests, all passing:
     - `test_another_actor_can_enable_a_second_choice_for_the_same_actor`
     - `test_independent_prefix_pruning_respects_the_depth_bound`
     - `test_source_backtracks_past_guards_that_close_before_the_actor_arrives`
     - `test_argument_contract_live_runner_offline`
     - `test_real_arguments_control_effects_and_disagreement`

3. **Held-out inferred DPOR cut redundant tool calls on `6` cases (`M13`/`M14`)**
   - Across `heldout-1..5.txt` (`5`-rep medians), both `inferred_field_rw_dpor` and `inferred_certified_dpor` reduced search tool calls while keeping `0` missed/unexpected signatures:
     - `h1:independent_batch_k3_s2`: Calls `26 -> 6` (`Search` `0.71 -> 0.30 ms` / `0.46 -> 0.22 ms`)
     - `h1:independent_batch_k4_s1`: Calls `15 -> 4` (`Search` `0.43 -> 0.18 ms` / `0.38 -> 0.17 ms`)
     - `h1:independent_batch_k4_s2_faulty0`: Calls `80 -> 8` (`Search` `3.15 -> 0.21 ms` / `5.72 -> 0.59 ms`; `Cold` `16.59 -> 10.44 ms` / `64.84 -> 41.23 ms`)
     - `h1:shared_advisory_w3_noreader`: Calls `7 -> 3` (`Cold` `2.19 -> 0.71 ms` / `4.26 -> 1.76 ms`)
     - `h3a_adapted:scaleup_scaledown:status_only`: Calls `17 -> 9` (`Search` `1.56 -> 0.36 ms` / `1.14 -> 0.20 ms`; `Cold` `3.62 -> 1.42 ms` / `4.14 -> 2.99 ms`)
     - `h3a_adapted:resize_pvc:status_only`: Calls `13 -> 6` (`Search` `1.10 -> 0.37 ms` / `0.57 -> 0.30 ms`)

4. **Real Backends with `--scheduler source` eliminated sleep-set prefix/replay overhead**
   - All `12` backends $\times$ `5` repetitions passed with `Miss=0, Unexp=0` on both `sleep` and `source`:
     - `real_sqlite:shard_batch_k3_s2` (`90 -> 1` sched, `98.9%`): Calls `36 -> 6`, Replays `9 -> 1`; 5-rep median DPOR time **`1,234.9 ms` (`10.26x`)** (`20261208 sleep`) $\to$ `784.4 ms` (`15.28x`) (`20261209 sleep`) $\to$ **`124.4 ms` (`89.52x`)** (`20261209 source`).
     - `real_git:shared_repo:w2:ambient_l3` (`60 -> 32`, `46.7%`): Calls `208 -> 160`, Replays `44 -> 32`; DPOR median `109,577.4 ms` (`1.81x`) $\to$ `71,217.1 ms` (`1.38x`, `sleep`) $\to$ **`51,622.0 ms` (`1.87x`, `source`)**.
     - `real_git:shared_repo:w2:commit_bound` (`60 -> 30`, `50.0%`): Calls `206 -> 150`, Replays `44 -> 30`; DPOR median `136,152.9 ms` (`1.13x`) $\to$ `70,395.6 ms` (`1.39x`, `sleep`) $\to$ **`50,461.5 ms` (`2.32x`, `source`)**.
     - `real_git:shared_repo:w3:disjoint_branches` (`6 -> 1`, `83.3%`): Calls `8 -> 3`, Replays `4 -> 1`; DPOR median `4,487.8 ms` (`3.41x`) $\to$ `3,695.2 ms` (`2.14x`, `sleep`) $\to$ **`1,478.3 ms` (`6.70x`, `source`)**.
     - `real_k8s_http:resize_pvc:status_only` (`12 -> 2`, `83.3%`): Calls `17 -> 8`, Replays `6 -> 2`; DPOR median `322.8 ms` (`3.93x`) $\to$ `253.8 ms` (`3.70x`, `sleep`) $\to$ **`126.3 ms` (`8.43x`, `source`)**.
     - `real_k8s_http:resize_pvc:gen_cap_bound` (`12 -> 4`, `66.7%`): Calls `30 -> 16`, Replays `9 -> 4`; DPOR median `686.6 ms` (`1.46x`) $\to$ `452.8 ms` (`1.58x`, `sleep`) $\to$ **`289.6 ms` (`2.77x`, `source`)**.
     - `real_k8s_http:recreate:owner_uid` (`12 -> 9`, `25.0%`): Calls `42 -> 36`, Replays `11 -> 9`; DPOR median `1,416.8 ms` (`1.17x`) $\to$ `830.3 ms` (`1.38x`, `sleep`) $\to$ **`714.7 ms` (`1.32x`, `source`)**.

5. **Groq Live Run (`openai/gpt-oss-120b`) succeeded end-to-end with positive effects**
   - In `20261208`, Groq aborted partway through `pasc_peer_activity` without generating a report (emitting unexpected JSON arguments under an empty parameter schema in [`20261208/live-groq/bank_groq_pasc_peer_activity_2.json`](runs/verification-20261208/live-groq/bank_groq_pasc_peer_activity_2.json)).
   - In [`20261209/live-groq-arguments/m17_live_report.json`](runs/verification-20261209/live-groq-arguments/m17_live_report.json), Groq achieved `[5, 5]` valid direct calls on all `8` arms (`80/80` calls valid), `audit = matched_exhaustive` on all `24` draws, and `0` missed/inapplicable reuse bugs:
     - Omnibus (`n = 4`): **`mean_delta = 0.58`**, **`p_two_sided = 0.125`** (minimum attainable two-sided sign-flip p-value for `n=4`).
     - `pasc_peer_activity`: `delta = 0.92` vs `name_only_delta = 0.44` (`boot95 = [0.68, 1.0]`, `4/5` discordant in rich `arm[1]`).
     - `sqlite_routing`: `delta = 0.40` (`name_only_delta = 0.40`, `2/5` discordant in `arm[1]`).
     - `git_review`: `delta = 0.40` (`name_only_delta = 0.40`, `2/5` discordant in `arm[1]`, `12 -> 7` reduced schedules vs `12 -> 12` on Gemini, dropping rich violations from `3/3` draws to `1/3`).
     - `http_storage`: `delta = 0.60` vs `name_only_delta = 0.00` (`boot95 = [0.2, 1.0]`, `3/5` discordant in `arm[1]`), capturing target argument differences (`"storage"` vs `"readiness"`) invisible to tool-name-only comparison.

6. **Gemini (`gemini-3.5-flash-lite`) `http_storage` showed argument-level divergence (`0.0` $\to$ `+0.12`)**
   - In [`20261209/live-gemini-arguments/m17_live_report.json`](runs/verification-20261209/live-gemini-arguments/m17_live_report.json), `http_storage` moved from `between = 0.0` in [`20261208/live-gemini/m17_live_report.json`](runs/verification-20261208/live-gemini/m17_live_report.json) to `arm[0] between = 0.32`, `arm[1] between = 0.44` (`delta = +0.12`, `name_only_delta = 0.0`, `3/5` discordant `[0.231, 0.882]`) by switching `"resource"` between `"storage"` and `"readiness"`. Live bank collection latency on Gemini was also lower (e.g., `git_review` `coll_ms` `22.1–27.9s` vs `36.3–90.2s` in `20261208`).

---

## 2. Negatives / Regressions / Caveats

1. **Gemini live omnibus `mean_delta` dropped (`0.25` $\to$ `0.18`) because `sqlite_routing` went negative (`-0.40`)**
   - `family_permutation.mean_delta` fell from `0.25` (`p_two_sided = 1.0`) in `20261208` to **`0.18`** (`p_two_sided = 0.75`) in `20261209`.
   - Under `minimal` (`arm[0]`), Gemini switched `"scope"` to `"fleet"` on 2 of 5 `ord1` calls (`between = 0.40`, `noise = (0.0, 0.6)`, `2/5` discordant), while under `rich` (`arm[1]`), it chose `"drained_endpoint"` 5/5 times in both orders (`between = 0.00`, `noise = (0.0, 0.0)`), resulting in **`delta = 0.00 - 0.40 = -0.40`** (`boot95 = [-0.8, 0.0]`, `name_only_delta = 0.0`).
   - DPOR pruned fewer schedules on Gemini in `sqlite_routing` (`30 -> 15` min / `30 -> 18` rich in `20261209` vs `30 -> 9` / `30 -> 12` in `20261208`) and `http_storage` (`12 -> 2` min / `12 -> 5..6` rich vs `12 -> 1` / `12 -> 4` in `20261208`) due to the revised tool/argument choices.
2. **High same-order sampling noise in live `arguments` arms**
   - All four Groq families (`noise_ab`/`noise_ba` up to `0.6`) and Gemini's non-zero `sqlite_routing` (`(0.0, 0.6)`) and `http_storage` (`(0.4, 0.4)` / `(0.6, 0.4)`) effects include same-order stochasticity, whereas Gemini `pasc_peer_activity` had `(0.0, 0.0)` noise. Individual family p-values remain `p_family = 1.0, p_bonferroni = 1.0` (`n = 1` fixture per family).
3. **Longer test & 3,000-seed Source runtimes**
   - Unit test suite runtime rose from `195.575s` to `375.668s`.
   - Fixing the 6 missing seeds in Source DPOR added `+155` schedules on the 3,000-seed corpus (`8,275 -> 8,430`) and increased Source `field_rw` / `certified` total runtime (`2,680.4 -> 6,471.0 ms` and `8,570.5 -> 12,390.0 ms`, alongside slower baseline `reference_ms` `2,510.6 -> 5,566.9 ms` during that run). Default sleep-set [`20261209/stress.json`](runs/verification-20261209/stress.json) `field_rw` total ticked up slightly (`2,379.9 -> 2,597.8 ms`), though `certified` improved (`7,768.7 -> 6,015.5 ms`).
4. **Lower `sleep` speedup ratios on some real backends & slower zero-reduction control**
   - Faster `20261209` exhaustive baselines (e.g., `real_git:w2:ambient_l3` `198.1s -> 98.0s`) yielded smaller `sleep` speedup ratios in `w2:ambient_l3` (`1.81x -> 1.38x`), `disjoint_branches` (`3.41x -> 2.14x`), `resize_pvc:status_only` (`3.93x -> 3.70x`), and `minimal+cap` (`1.57x -> 1.35x`), even though absolute `20261209` DPOR times improved.
   - On `real_k8s_http:recreate:timestamp_only` (`0.0%` reduction), DPOR was slightly slower than exhaustive (`0.88x sleep`, `0.95x source` vs `1.04x` in `20261208`). Held-out microbenchmarks also showed run-to-run variance (e.g., `h1:independent_batch_k4_s2_faulty0` `exhaustive` `151.71 -> 247.81 ms`).

---

## 3. Same Across Both Runs (Invariant Behavior)

- **Default sleep-set stress soundness (`stress.json`):** `3,000` seeds, `787` buggy instances, `35,070` reference schedules $\to$ `8,431` schedules (`field_rw` and `certified`), **`failed_instances = 0`**.
- **M06 reference & M13 derived tables:** [`reference.txt`](runs/verification-20261209/reference.txt) and [`inferred.txt`](runs/verification-20261209/inferred.txt) match the `20261208` outputs row-for-row on legal schedules, witness signatures (`routing:unchecked` 3 legal orders / 1 stale publication), state counts, `sig=? = True`, and `inf_sound = True`.
- **Held-out schedule counts, soundness, & M14 controls (`heldout-1..5.txt`):** All `154` `(case, mode)` rows keep identical `Sched`, `Red%`, `Miss=0`, and `Unexp=0` for every sound mode (with `lossy_state_only_diagnostic` still missing the same `7` cases), and the M14 fork audit, paired divergence (`D(rich) - D(minimal)`), and schedule-reuse tables remain identical.
- **Real backend reductions & soundness:** Identical `Sched`, `Red%`, `Sigs`, and **`Miss=0, Unexp=0`** across all `12` backends and all `5` repetitions (`20261208 sleep`, `20261209 sleep`, `20261209 source`).
- **Gemini live invariants:** `pasc_peer_activity` stayed at **`delta = 1.0`** (`5/5` discordant `[0.566, 1.0]`, `noise = (0.0, 0.0)`, `3 -> 2` min / `3 -> 3` rich), `git_review` stayed at **`delta = 0.0`** (`12 -> 12`, `0/5` discordant, `viols = [3, 3]`), and all `24` draws maintained `[5, 5]` valid direct calls per arm, `matched_exhaustive` audit, and `0` missed/inapplicable reuse bugs.

---

## 4. Quantitative Summary Tables

### A. Soundness Stress (`run_soundness_stress.py`)

| Run / File | Seeds | Mode | Buggy | Failed | Ref Scheds | Field Scheds | Cert Scheds | Field Total (ms) | Cert Total (ms) |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `20261208/stress.json` | 3,000 | sleep (default) | 787 | 0 | 35,070 | 8,431 | 8,431 | 2,379.9 | 7,768.7 |
| `20261209/stress.json` | 3,000 | sleep (default) | 787 | 0 | 35,070 | 8,431 | 8,431 | 2,597.8 | 6,015.5 |
| `20261208/source-experimental.json` | 3,000 | source | 787 | **6** | 35,070 | 8,275 | 8,275 | 2,680.4 | 8,570.5 |
| `20261209/source-experimental.json` | 3,000 | source | 787 | **0** | 35,070 | 8,430 | 8,430 | 6,471.0 | 12,390.0 |
| `20261209/source-10000.json` | 10,000 | source | 2,538 | **0** | 115,379 | 28,710 | 28,710 | 12,771.8 | 24,658.6 |

### B. Real Backends (`run_real_systems.py`, 5-Rep Medians, All `Miss=0, Unexp=0`)

| Case | Sch (Red%) | `20261208` Sleep DPOR (ms) / Speedup | `20261209` Sleep DPOR (ms) / Speedup | `20261209` Source Calls (Rep) | `20261209` Source DPOR (ms) / Speedup |
| --- | --- | --- | --- | --- | --- |
| `real_sqlite:routing:unchecked:minimal` | `3->3 (0.0%)` | `186.6` (`1.14x`) | `210.3` (`0.95x`) | `9->9` (`3->3`) | `166.6` (`1.09x`) |
| `real_sqlite:routing:unchecked:rich` | `3->3 (0.0%)` | `180.2` (`1.06x`) | `221.9` (`1.07x`) | `9->9` (`3->3`) | `167.0` (`0.91x`) |
| `real_sqlite:routing:atomic_guard:minimal` | `3->3 (0.0%)` | `210.1` (`1.00x`) | `183.9` (`1.02x`) | `10->10` (`3->3`) | `180.6` (`1.05x`) |
| `real_sqlite:routing:unchecked:minimal+cap` | `12->9 (25.0%)` | `763.1` (`1.57x`) | `720.6` (`1.35x`) | `48->36` (`12->9`) | `674.4` (`1.38x`) |
| `real_sqlite:shard_batch_k3_s2` | `90->1 (98.9%)` | `1,234.9` (`10.26x`) | `784.4` (`15.28x`) | `540->6` (`90->1`) | **`124.4` (`89.52x`)** |
| `real_git:shared_repo:w2:ambient_l3` | `60->32 (46.7%)` | `109,577.4` (`1.81x`) | `71,217.1` (`1.38x`) | `300->160` (`60->32`) | **`51,622.0` (`1.87x`)** |
| `real_git:shared_repo:w2:commit_bound` | `60->30 (50.0%)` | `136,152.9` (`1.13x`) | `70,395.6` (`1.39x`) | `300->150` (`60->30`) | **`50,461.5` (`2.32x`)** |
| `real_git:shared_repo:w3:disjoint_branches` | `6->1 (83.3%)` | `4,487.8` (`3.41x`) | `3,695.2` (`2.14x`) | `18->3` (`6->1`) | **`1,478.3` (`6.70x`)** |
| `real_k8s_http:resize_pvc:status_only` | `12->2 (83.3%)` | `322.8` (`3.93x`) | `253.8` (`3.70x`) | `48->8` (`12->2`) | **`126.3` (`8.43x`)** |
| `real_k8s_http:resize_pvc:gen_cap_bound` | `12->4 (66.7%)` | `686.6` (`1.46x`) | `452.8` (`1.58x`) | `48->16` (`12->4`) | **`289.6` (`2.77x`)** |
| `real_k8s_http:recreate:timestamp_only` | `12->12 (0.0%)` | `1,617.8` (`1.04x`) | `995.1` (`0.88x`) | `48->48` (`12->12`) | `1,156.1` (`0.95x`) |
| `real_k8s_http:recreate:owner_uid` | `12->9 (25.0%)` | `1,416.8` (`1.17x`) | `830.3` (`1.38x`) | `48->36` (`12->9`) | **`714.7` (`1.32x`)** |

### C. Live M17 (`--track real`, `--draws 3 --repeats 5`)

| Family | `20261208` Gemini (`names`) `delta` | `20261209` Gemini (`arguments`) `delta` (`name_only`) | `20261209` Groq (`arguments`) `delta` (`name_only`) |
| --- | ---: | ---: | ---: |
| `pasc_peer_activity` | `1.00` | `1.00` (`1.00`) | `0.92` (`0.44`) |
| `sqlite_routing` | `0.00` | `-0.40` (`0.00`) | `0.40` (`0.40`) |
| `git_review` | `0.00` | `0.00` (`0.00`) | `0.40` (`0.40`) |
| `http_storage` | `0.00` | `0.12` (`0.00`) | `0.60` (`0.00`) |
| **Mean $\Delta$ / Sign-Flip $p$** | `0.25` / `1.000` | `0.18` / `0.750` | **`0.58` / `0.125`** |

*(Note: `20261208` Groq did not complete.)*
