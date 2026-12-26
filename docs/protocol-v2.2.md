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

None so far.

## Result

Not run yet.
