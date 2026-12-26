# Repeat of the December run (version 2.2)

**Fixed on 27 December 2026**, before the repeat ran. Later changes go under "Deviations" with a date and a reason.

This is step 2.12 of the [checklist](progress-checklist.md). The [December run](m19-claim-decision.md) used a DPOR explorer that could [miss orders](soundness-theorem.md#correction--24-december-2026), and one of its four new workflows (U3) had a faulty monitor. Both are repaired. The question is only: **does the December run still stand with the repaired code?**

The study itself stays as [version 2.1](protocol-v2.1.md) fixed it: same cases, modes, limits, seeds and gate. So the new manifest still names protocol v2.1. Only the code and the computer are new. The old records in [runs/confirmatory-v2.1](../runs/confirmatory-v2.1) are not touched, and the new ones go to `runs/confirmatory-v2.2`.

## Procedure

1. A clean copy of the repository at one commit, with the locked packages (Python 3.12.13, `uv.lock`) and `PYTHONHASHSEED=0`. The copy holds no `.env`, and no model is asked.
2. `scripts/run_confirmatory_v2.py --out runs/confirmatory-v2.2`, once, with no other heavy work on the computer.
3. `scripts/reproduce_from_manifests.py --verify-confirmatory` checks the new records and replays their violations.
4. `scripts/compare_confirmatory.py` compares old and new, value by value, by the rules below.

If the run breaks off, we find the reason, write it down and start again from the beginning. We do not repeat a finished run to get other numbers.

## What must be the same

Every value that is not named below. That includes all schedule counts, states and violations of the 15 cases in nine modes, the 45 runs on real SQLite, Git and HTTP backends, the cache checks, the ranking and the offline calibration.

## What must change, and to what

| Where | December | Repeat | Why |
| --- | --- | --- | --- |
| Six-arm funnels and their counts, all five families | as stored | exactly the values of the [correction of 23 December](../runs/corrections-2026-12-23/staged-funnel.json) | U3 monitor, two faulty counters and a wrong label |
| `invariant_null`: orders that a fresh search explores | 3 | 21 | One agent makes two calls in one reply, and the old explorer kept them in one order |
| Gate file | wins only | also 13 ties and 2 losses against the Albert-style mode | The old file left them out |
| Fields named `recontest_…` | that name | `impacted_replay_…`, same values | They never were the published algorithm |

## What may change

- **Times and memory:** another computer and system. That covers every duration and memory size, batch sizes, break-even points, wins on time, and how far a search got when it hit its limit of 30 seconds.
- **Work inside a search:** `tool_calls` of the DPOR modes in the 15 cases, and `fresh_new_tool_calls` and `old_tool_calls` of the reuse cases. The repaired explorer sometimes runs a step again to see whether two calls of one agent can swap. These may only go up.
- **`invariant_null`, everything that counts orders or draws random walks:** more orders are stored and replayed, and the random walks get as many tries as there are orders. What reuse misses must stay the same.
- **The manifest:** commit, computer and checksums.

## What we will say

- **"The December run stands"** if the run ends, no mode misses or invents a violation, everything that must be the same is the same, everything that must change has the value above, and the gate again says that the claim of a faster search is withdrawn.
- Otherwise we name every value that breaks a rule, find its cause, and correct the documents that use it.
- **Times** are reported for both computers side by side. Neither replaces the other, and we base no claim on them. An [earlier look](research-log.md) already showed that wins on time against the Albert-style mode are not stable.

This run tests small workflows that we wrote ourselves. A good result says nothing about real agents.

## Deviations

- **27 December, after the run: the rules forgot one count.** `backtracks` counts the extra branches that a search plans. It belongs to the work inside a search, like `tool_calls`, but we did not name it. It went up in three rows, all from the workflow with several stock items and an auditor. We did not change the rule or the program that compares, so both still report the three rows as broken.

## Result

**Run on 27 December 2026, once, at commit `fec099f`.** It took about seven minutes on a Mac with an M1 processor. Records: [runs/confirmatory-v2.2](../runs/confirmatory-v2.2), comparison: [compared.json](../runs/confirmatory-v2.2/compared.json).

**Every result that our documents quote still holds. By the letter of the rules we may not say "the December run stands", because three internal counts broke a rule.**

| | Values |
| --- | --- |
| Compared | 9,198 |
| The same | 6,891, among them all 135 counts of orders, all violations, the 45 runs on real backends and the 15 cache checks |
| Changed as the rules demand | 3, and all 930 values of the funnels are those of the correction of 23 December |
| More work, as allowed | 1: `fresh_new_tool_calls` of `invariant_null`, from 46 to 255 |
| Depends on the computer | 2,300 |
| **Broke a rule** | **3** |

- **The three:** `backtracks` rose from 7 to 8 and from 15 to 20 in the Albert-style mode, and from 121 to 126 in the observer mode. **The cause is a repair, not the new computer.** The code of December gives December's counts on this Mac, too. Since iteration 6, the explorer keeps a write in the plan if a later step sees that it was overwritten. Without that part, the old counts return. The extra branches led to no further finished order, and no document quotes these counts.
- **The gate says the same:** no violation missed or invented, 13 ties and 2 losses against the Albert-style mode, no win. The claim of a faster search stays withdrawn.
- **`invariant_null`:** 21 orders instead of 3, as predicted. What reuse misses is unchanged.

**Times on both computers.** They support no claim.

| | December, Windows | Repeat, Mac |
| --- | --- | --- |
| Making a certificate for the first time | 19.5–24.5 ms | 1.3–1.6 ms |
| Certified search faster than the Albert-style mode, certificate stored | 1 of 15 cases | 8 of 15 |
| The same, certificate made first | 0 of 15 | 1 of 15 |
| Runs until a stored certificate pays off (`shared_state`, `unseen_sku`) | 35 and 34 | 6 and 6 |
| Orders that the full search finishes in 30 seconds | 686,430 | 2,164,157 |

So the high cost of certificates in December came mostly from that computer. Even so, the gate stays closed, because it also asks for a win in the number of orders.

**A second look.** Another program that shares no code with the first one gives the same picture. `reproduce_from_manifests.py` accepts the records and replays all seven violations.

### Beyond the rules: the table in the BTech report

Most of the report's numbers about DPOR do not come from this run, but from `run_m13_m14_confirmatory.py` with the workflow families H1 to H3b. So we ran that script, too, at every version of the explorer in our history ([totals](../runs/report-table-check/totals.json)).

- **The repairs change nothing there.** In all 176 rows, the code of 23 December and the repaired code give the same number of orders and calls, and no sound mode misses a violation.
- **But the report's summary table is older.** Its totals are exactly those of commit `a137c1b` of 9 December. Its table of single cases already shows later counts, so the two tables do not fit together.

| Mode, 20 cases | Orders in the report | Orders now | Calls in the report | Calls now |
| --- | --- | --- | --- | --- |
| Full search | 2,815 | 2,815 | 8,277 | 8,277 |
| `field_rw_dpor` | 158 | **184** | 634 | **597** |
| `certified_observer_dpor` | 130 | 130 | 584 | **464** |
| `inferred_field_rw_dpor` | 130 | 130 | 462 | **472** |
| `inferred_certified_dpor` | 130 | 130 | 462 | **709** |
| Cases in which the lossy mode misses a violation | 7 | **5** | | |

The main statement, 95.4% fewer orders with inferred footprints, holds. "94.4% fewer calls" is 94.3% now for `inferred_field_rw_dpor`, and 91.4% for `inferred_certified_dpor`. For `field_rw_dpor`, 94.4% fewer orders become 93.5%. The times and speedups in that table belong to the old version, too. Later the same day we [checked the report's other tables](btech-report-check.md), too. What to change in the report is for the team to decide (step 2.10).
