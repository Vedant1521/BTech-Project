# Design of the study's program (step 4.15)

**Status, 25 December 2026: design only. Nothing here is built or tested yet.** It turns the method in the [study plan](order-study-plan.md#7-method) into a program. It does not freeze any rule. That is step 4.16, after the team's decisions in step 4.11.

## Stages

Each stage reads the stored replies and the output of the stage before. A stopped run continues with the same command, and no stored reply is asked for twice.

| Stage | What it does | Needs a model |
| --- | --- | --- |
| `alone` | Every task alone, in 3 reply sets | Yes |
| `pairs` | Finds all pairs that meet, from the runs alone. Gives RQ1 | No |
| `draw` | Draws the sample and the control pairs with the committed seed | No |
| `run` | Every order of each drawn pair, in 10 reply sets | Yes |
| `confirm` | 20 fresh reply sets for each pair with excess error | Yes |
| `report` | All measures, from the stored replies alone | No |

- **No live request before the rules are frozen.** The program reads `docs/order-study-protocol.md`, which step 4.16 will write. Without that file only a rehearsal with a stand-in model works.
- **The second and third model** use the sample drawn for the main model.

## Settings that wait for the team

| Setting | Choices | Decision in 4.11 |
| --- | --- | --- |
| Draw by group | Yes or no | 3 |
| Booking pairs as their own group, also run with the search that shows all meetings | Yes or no | 5 |
| Limit of requests per pair and set | 100 or 300. Above it, only the 1,000 timed runs | 6 |

## How each part works

- **One view of all three benchmarks.** For each database: the tasks, the system prompt, what the agent is told, the tool descriptions, the result without wording, and the check whether a task was done alone. The existing adapters stay as they are, except that AgentDojo needs a result that ignores free text.
- **Done alone.** WorkBench: the final records match its reference answer. τ²-bench: its own hash of the database matches. AgentDojo: its own check of the task accepts the run, and in banking tasks 5 and 6 something must also have changed.
- **Pairs that meet, without a model.** Both agents repeat their calls from the run alone until one of them is told something different. Then the pair meets. If nobody is, only the final records can differ. A new record's number does not count as a difference, and later calls use the new number.
- **Same timing.** Each agent gets its own fixed list of reply times and tool times per timing. So its nth reply takes the same time in every reply set. The pilot's code draws times in the order of events and cannot do this.
- **Controls.** Pairs in which neither agent touches what the other writes. In WorkBench that means a whole table. In the other two it means a record, because all retail tasks share the same tables.
- **A check on every pair, not only the controls.** If the two runs alone in a reply set share no written record, order must change nothing in that set. Otherwise the program stops, because our code is wrong.
- **Holm for the two main tests.** Both get a 97.5% interval first. If one of them is above zero, the other is judged by its 95% interval.

## Details to settle in step 4.16

These are my proposals. The study plan does not fix them.

1. **The customer in τ²-bench.** The benchmark plays the customer with a second model. As in [K1](k1-protocol.md), the customer's notes would be the first message, and an agent that replies without a tool call gets one fixed confirmation.
2. **When an agent is stopped.** WorkBench stops it after 20 replies and AgentDojo after 15 rounds. τ²-bench counts the customer's messages too, so it needs a limit of its own, for example 40 replies.
3. **When a pair counts as meeting for the draw.** Proposal: in at least one of the three reply sets. RQ1 uses the average over the sets.
4. **What "unusual" means in the confirmation.** Proposal: not seen when taking turns in the ten main sets. Comparing the 20 fresh sets with each other would make them depend on one another, and the exact test assumes that they do not.
5. **The worst order** is the timing that was unusual in most of the main sets. A list of steps would not carry over, because an agent can make a different number of calls in a new set.
6. **Which method for the intervals.** Rare errors give skewed data, and resampling may then give intervals that are too narrow. Measure this by simulation before choosing.

## Tests with known answers

All with stand-in models that send nothing.

| Test | Known answer |
| --- | --- |
| Agents repeat the reference answers | Exactly the pairs that meet in [τ²-bench](../runs/original-tasks/tau2.json), [AgentDojo](../runs/original-tasks/agentdojo.json) and [WorkBench with fixed calls](../runs/original-tasks/workbench.json) |
| Two agents write one record blind, with one reply each | Order effect 50 points, excess error 0 |
| Two agents read a counter and add one | Damage as often as neither agent finishes before the other one reads, worked out separately |
| Noise only, on separate records | Order effect exactly 0 |
| Tools that report their reads and writes wrongly | The check on every pair stops the program |
| Draw | No task twice, right numbers per benchmark and group, same seed gives the same sample |
| Statistics | Holm and the exact paired test match values worked out by hand, and intervals cover the truth in simulations |

After that, a second, separately written program recomputes the main numbers, and planted faults must be caught.

RQ4 can be worked out from the same stored replies. The expected number of requests until the first error is the average cost of one attempt divided by its chance to find an error.
