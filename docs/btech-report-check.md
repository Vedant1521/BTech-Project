# Do the tables of the BTech report still hold?

Step 2.10 of the [checklist](progress-checklist.md), 27 December 2026. We compared every count in the report's results tables with what our code gives today, and with older versions of it. **We did not change the report.** What to change is for the team to decide.

"The report" is the team's final version of 17 December. The table numbers in brackets are those of the merged version, which has two tables more.

## The short answer

The report mixes two versions of our program. Three tables show the code of 9 December (`a137c1b`), and the others the code of 11 December (`a3bf31a`) or later. Two of the three old tables carry a main result.

| Table in the report | Same as today's code? | What to do |
| --- | --- | --- |
| Coverage (merged: 6.1) | Yes, except that the lossy mode misses bugs in 5 of the 20 cases, not 7. The report itself says that the 7 comes from the older search | Change one number |
| Summary of 20 cases, 6.1 (6.2) | **No.** All 21 counts are those of 9 December, and 7 differ today | [New numbers](protocol-v2.2.md#beyond-the-rules-the-table-in-the-btech-report) |
| Single cases, 6.2 (6.3) | Yes, all 98 counts | Nothing |
| Writers and cache, 6.3 (6.4) | Yes, 31 of 33 counts | Word the [speedups](#3-speedups-that-say-less-than-they-seem-to) with care |
| Real backends, 6.4 and 6.5 (6.5 and 6.6) | **No.** All 85 counts are those of 9 December | [Replace, or explain](#2-on-the-real-backends-only-one-case-saves-orders-today) |
| Reply divergence (merged: 6.7) | Yes, except that the field changes the decision in 8 of 13 forks of H3a, not 7 | Change one number |
| Live models, 6.6 (6.8) | Cannot be checked. The logs are not in the repository | Find the logs, or take the numbers out |
| Schedule reuse, 6.7 (6.9) | **No.** The rows H1, H2, H3a and H3b exist only in the code of 9 December | [Take them out](#1-four-rows-on-schedule-reuse-should-go) |
| Random workflows, 6.8 (6.10) | The counts are right, but one row has the wrong name | [Rename the row](#4-one-row-of-the-stress-table-has-the-wrong-name) |

In all these tests, no sound mode missed a bug, neither then nor now.

## 1. Four rows on schedule reuse should go

The report says that a single new reply field made old test schedules miss a bug in H1, H2, H3a and H3b, and that random schedules missed it in 40–60% of the draws. The key findings at the start of the results chapter and the answer to RQ5 repeat it.

**In these rows, more than the reply changed.** The old agent decides by the live record, in the same step in which it acts, so its information can never be out of date. The new agent decides by the value in the reply, which may be out of date by then. So the new version got a new field and a different agent.

We separated the two on the code of 9 December:

| Family | Old version | New version | New field, old way of deciding |
| --- | --- | --- | --- |
| H1 | No bug | 1 bug | No bug |
| H2 | No bug | 1 bug | No bug |
| H3a | No bug | 1 bug | No bug |
| H3b | No bug | 1 bug | No bug |

In H1 the new way of deciding causes the bug even without the new field. The project noticed this itself: [suggestion.md](../suggestion.md) lists it as a fault, and since 11 December the code refuses this setting. With the same agent in both versions, the new version has no bug in any of the four families, so there is nothing to miss.

One could defend the rows: an agent may well stop looking once the reply already tells it something. But then the look must be a step of its own that other agents can come before or after, and one rule must cover both versions. The pairs below do it that way.

**What can replace them.** In three pairs, both versions run the same agents by the same rules, and only the reply differs. The main statement survives there: whether an old schedule finds the new bug depends on which agent was tried first.

| Pair | Agent orders that miss the bug | Random schedules that miss it |
| --- | --- | --- |
| Pilot `DatasetRelease` (already in the report) | 1 of 2 | 35 of 64 |
| `fallback_bypass` | 3 of 6 | 25 of 64 |
| `unseen_u4_escrow_bypass` | 3 of 6 | 29 of 64 |

The last two are in the [frozen records](../runs/confirmatory-v2.2/staged-6arm-reuse.json). The report's row for `fallback_bypass` says that nothing is missed. That is true for half of the agent orders only. All three are small workflows that we wrote ourselves, so they show that the effect exists, not how common it is.

## 2. On the real backends, only one case saves orders today

The report's table says that DPOR cuts 285 orders to 109 on 12 SQLite, Git and Kubernetes-style backends, with a speedup of 2.192×. The code of 9 December gives exactly these counts.

**Since 11 December the code saves orders in one of the 12 cases,** the SQLite shard batch (90 to 1). The other 11 run in full. Full search has 317 orders instead of 285 because two Kubernetes cases are larger now.

| 12 real backends | 9 December | Today |
| --- | --- | --- |
| Orders in full search | 285 | 317 |
| Orders with DPOR | 109 | 228 |
| Tool calls with DPOR (Source-DPOR) | 491 | 1,070 |
| Speedup on this Mac, one run (Source-DPOR) | 1.90× | 1.04× |

**Why it changed.** The old code swapped two real calls if their recorded reads and writes did not touch each other. But one recorded call does not prove what the other agent will do in a different order. So the code now runs every order unless a backend declares that its agents are independent, and only the shard batch does. The old code missed no bug in these 12 cases. That is a test on 12 cases and not a proof.

The report mentions this in one sentence ("default safely to opaque_exhaustive"), but its abstract gives the old result.

**Two ways out:** use today's numbers, or keep the old ones and say that they come from an earlier version whose savings are not proved to be safe.

## 3. Speedups that say less than they seem to

Times depend on the computer, so we did not compare them one by one. Three statements need care anyway:

- **"95.4% fewer orders" is mostly one case.** `independent_batch_k4_s2_faulty0` has 2,520 of the 2,815 orders. Without it, 295 orders fall to 129, which is 56% fewer.
- **"≈264× faster with a warm cache"** compares it with the first run, which has to write the cache file. The report says so ("relative to cold certification"), but a reader will take it for the gain over having no cache. In the report's own table the warm cache takes 10.68 ms and no cache at all takes 23.36 ms. That is 2.2×. On this Mac the two take about the same time. Field-level DPOR needs no certificates and takes 0.71 ms.
- **"≈37.6×" on shared state** is the same comparison. Against no cache it is 3.1× in the report's table.

## 4. One row of the stress table has the wrong name

- **"Random 3k, Optimal-DPOR" never ran Optimal-DPOR.** We counted: all 6,000 searches of this run used the simpler sleep-set search, and none built a wakeup tree. The counts (8,725 and 8,497) are right. The row should be called "sleep sets".
- **"Random 10k, Source-DPOR" is right** for the code of 9 December. This version of Source-DPOR is no longer in the project.
- **"Guarded 3k, Optimal-DPOR" is right.**
- **Our explorer did have faults then.** On another random test it missed bugs in up to 1,131 of 10,000 workflows, and we repaired it on 24 December ([correction](soundness-theorem.md#correction--24-december-2026)). So the 3,000 and 10,000 random workflows say nothing about Optimal-DPOR. They never reached it. Only the 3,000 guarded ones did.

## 5. Small things

- "Tighter than handwritten field annotations on four cases": today it is eight of the 20 cases, because the handwritten footprints became more careful.
- The sentence on calls (80 to 8, 26 to 6, 15 to 4 and so on) belongs to 9 December, too. Today both field-level and certified search need 8 calls in the largest case, and `inferred_certified_dpor` needs 162.
- In the final PDF, eight lines still show "??" instead of a table or equation number. The merged version has none.

## What we did not check

- The live Groq and Gemini results. Nobody can repeat them without the logs.
- Times and memory, apart from the statements above.
- Whether the text around the tables is right in every sentence.
- The sentence that Source-DPOR without one repair misses 6 of 3,000 workflows.

## How to repeat this

```bash
python scripts/check_report_tables.py --real
```

It takes about three minutes; without `--real`, about half a minute. `--at a137c1b` checks an older version in a temporary copy. Once the report has new numbers, put them into [report.json](../runs/report-table-check/report.json) and run it again: every table should then say "0 differ".

All counts are stored: [the report](../runs/report-table-check/report.json), [9 December](../runs/report-table-check/a137c1b.json), [11 December](../runs/report-table-check/a3bf31a.json) and [today](../runs/report-table-check/current.json). We copied the report's numbers by hand and read 226 of them a second time from its LaTeX source with a program. There was no difference.
