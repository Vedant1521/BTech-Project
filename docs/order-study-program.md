# The study's program (step 4.15)

**Status, 25 December 2026: built and tested with stand-in models. No live request has been made with it.** It turns the method in the [study plan](order-study-plan.md#7-method) into a program. It does not freeze any rule. That is step 4.16, after the team's decisions in step 4.11.

The main program is [run_order_study.py](../scripts/run_order_study.py). [What the tests showed](#what-the-tests-showed) questions four points of the study plan, so please read that part before step 4.16.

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
- **Controls come first.** If order changes something in a control pair, the program stops before it asks for anything else.
- **A missing reply stops the stage.** With `--allow-missing` it goes on and reports how many are missing.

This rehearses a stage on the made-up store. It sends nothing and needs no benchmark:

```bash
PYTHONHASHSEED=0 PYTHONPATH=src .venv/bin/python scripts/run_order_study.py alone --out runs/order-study/practice --rehearse --databases practice --study '{"by_group": true, "booking_apart": true, "most_requests": 300}'
```

Without `--databases` it uses all seven databases of the three benchmarks, and the stand-in repeats their reference answers.

## Settings that wait for the team

| Setting | Choices | Decision in 4.11 |
| --- | --- | --- |
| Draw by group | Yes or no | 3 |
| Booking pairs as their own group, also run with the search that shows all meetings | Yes or no | 5 |
| Limit of requests per pair and set | 100 or 300. Above it, only the 1,000 timed runs | 6 |

None of the three has a default. The program does not start without them.

## How each part works

- **One view of all three benchmarks.** For each database: the tasks, the system prompt, what the agent is told, the tool descriptions, the result without wording, and the check whether a task was done alone. The existing adapters stay as they are, except that AgentDojo needs a result that ignores free text.
- **Done alone.** WorkBench: the final records match its reference answer. τ²-bench: its own hash of the database matches. AgentDojo: its own check of the task accepts the run, and in banking tasks 5 and 6 something must also have changed.
- **Pairs that meet, without a model.** Both agents repeat their calls from the run alone until one of them is told something different. Then the pair meets. If nobody is, only the final records can differ. A new record's number does not count as a difference, and later calls use the new number.
- **Same timing.** Each agent gets its own fixed list of reply times and tool times per timing. So its nth reply takes the same time in every reply set. The pilot's code draws times in the order of events and cannot do this.
- **Controls.** Pairs in which neither agent touches what the other writes. In WorkBench that means a whole table. In the other two it means a record, because all retail tasks share the same tables.
- **A check on every pair, not only the controls.** If the two runs alone in a reply set share no written record, order must change nothing in that set. Otherwise the program stops, because our code is wrong.
- **Holm for the two main tests.** Both get a 97.5% interval first. If one of them is above zero, the other is judged by its 95% interval.
- **Holm for the confirmed errors.** The pairs with the original tools are one family. The booking pairs with the adapted search are another, so they cannot change the main result.
- **Other timings** are shown next to the measured one on the same pairs, because a pair above the limit has only the measured one.
- **How order acts.** The report splits the order effect within a reply set into two parts: both agents made the same calls and only the order of the writes differed, or an agent read something else and did something else.
- **Write checks.** WorkBench uses the rules of [step 4.8](write-checks.md). The other two benchmarks use the same rules on the records that each tool read and wrote.
- **RQ4.** The expected number of requests until the first error is the average cost of one attempt divided by its chance to find one. The report has four methods: natural runs, natural runs with random start times, up to 20 random orders on the replies of one set, and all orders of one set before the next.

## What the tests showed

All numbers here come from stand-in models or made-up errors. They say nothing about real agents.

### The planned intervals are too narrow

The study plan takes its 95% intervals from resampling the pairs. A [simulation](../runs/order-study/intervals.json) with the real pairs and made-up errors ([program](../scripts/check_intervals.py), 800 samples per case) compares that with intervals from the t distribution:

| How common errors are | 95% intervals from resampling that contain the truth | The same from the t distribution |
| --- | --- | --- |
| Common | 91.1–94.6% | 93.9–94.8% |
| None, only noise | 91.0–92.4% | 93.9–94.9% |
| Rare | 72.9–85.5% | 75.5–86.0% |

- **With only noise,** the plan allows a false "there is an effect" in 1.25% of studies. Resampling gives 2.0–2.9%, the t distribution 1.1–1.9%. So the program uses the t distribution. Resampling is still there as a setting.
- **If errors are rare, neither method helps.** A sample of 48 pairs then typically holds only 2 or 3 pairs with an error, and most samples miss the effect. We could not claim an average. Single confirmed errors would still count.
- The interval for RQ1 contains the truth in 93.7–97.7% of cases.

### Subtracting the worse turn hides errors

RQ3 subtracts the chance of an unusual result in the *worse* of the two turns. With only ten reply sets, chance makes one turn look worse than it is. Made-up chances, ten sets, 100,000 repeats:

| Chance of an unusual result, first turn / second turn / overlapping | True excess | Measured as planned | Worse turn picked from the other nine sets |
| --- | --- | --- | --- |
| 10% / 10% / 10% | 0 | −5.0 | 0.0 |
| 20% / 20% / 20% | 0 | −6.9 | 0.0 |
| 30% / 30% / 30% | 0 | −8.0 | 0.0 |
| 20% / 20% / 30% | 10 | +3.1 | +10.0 |
| 10% / 20% / 20% | 0 | −2.3 | +2.8 |
| 10% / 30% / 30% | 0 | −0.9 | +2.9 |

- **As planned, a noisy model can hide an excess of 7 points or more.** We call an excess below 5 points "small". So the rule could say "small" when it is not.
- **The other way is right if both turns are equally good,** and up to 3 points too high if they are not.
- **On average the truth lies between the two,** if the reply sets do not depend on each other. The first way subtracts at least the worse turn, the second at most.
- The report gives both. Which one decides is an [open detail](#details-to-settle-in-step-416).

### Drawing by group makes the averages less certain

In the same simulation, with common errors, drawing by group finds the effect in 80.5–88.5% of samples. Drawing from all pairs finds it in all of them. The reason is WorkBench: double bookings are more than half of its pairs that meet, but get only 4 of its 16 places. On the other hand, only drawing by group makes sure that rare kinds of errors are in the sample at all. **This matters for decision 3.** A middle way is possible: a fixed minimum for each group, and the rest by size. It is not built or simulated.

### A few pairs cost far more than the limit

In the rehearsal with the reference answers, 3 of the 48 pairs need more than 300 requests per reply set. The study plan then follows only the 1,000 timed runs. That is not cheap either, because in a long pair almost every timed run asks something new:

| Requests per reply set | 1,000 timed runs | 100 timed runs |
| --- | --- | --- |
| multi_domain-142 and multi_domain-185 | 1,704 | 743 |
| multi_domain-144 and multi_domain-203 | 1,289 | 567 |
| multi_domain-182 and multi_domain-183 | 374 | 343 |
| The other 51 pairs together | 867 | 867 |
| **The whole sample, ten sets** | **42,340** | **25,200** |

- **Three pairs take 80% of all requests.** The study plan expects about 11,000 requests per model for the whole sample.
- **With 100 timed runs,** the chance of a result in one pair is known to within 10 points instead of 3. An average over 48 pairs hardly changes. But an error that shows in fewer than 1 of 100 runs is then easily missed.
- **For decision 6:** no other pair needs more than 84 requests. So in this sample a limit of 300 instead of 100 only makes the three long pairs more expensive.
- **Live agents can differ both ways.** They often make several calls in one reply, which saves requests, but they also make mistakes and look for things that are gone.

## Details to settle in step 4.16

These are my proposals. The study plan leaves the first five open. Numbers 6 to 8 would change what it says, and number 9 keeps it.

1. **The customer in τ²-bench.** The benchmark plays the customer with a second model. As in [K1](k1-protocol.md), the customer's notes would be the first message, and an agent that replies without a tool call gets one fixed confirmation.
2. **When an agent is stopped.** WorkBench stops it after 20 replies. AgentDojo allows 15 rounds after the first reply, so 16 replies. τ²-bench counts the customer's messages too, so it needs a limit of its own, for example 40 replies. The program uses these three numbers.
3. **When a pair counts as meeting for the draw.** Proposal: in at least one of the three reply sets. RQ1 uses the average over the sets.
4. **What "unusual" means in the confirmation.** Proposal: not seen when taking turns in the ten main sets. Comparing the 20 fresh sets with each other would make them depend on one another, and the exact test assumes that they do not.
5. **The worst order** is the timing that was unusual in most of the main sets. A list of steps would not carry over, because an agent can make a different number of calls in a new set.
6. **Which method for the intervals.** Proposal: the t distribution instead of resampling ([why](#the-planned-intervals-are-too-narrow)).
7. **Which excess error decides.** Proposal: use whichever is less favourable to the claim. "There is excess error" needs the measure as planned, which is too low if anything. "It is small" needs the one from the other sets, which is too high if anything. The choice also decides which pairs get a confirmation.
8. **How many timed runs above the limit.** Proposal: 100 instead of 1,000 ([why](#a-few-pairs-cost-far-more-than-the-limit)).
9. **Which average is the main one.** The study plan counts every pair the same. WorkBench makes many pairs from one template, so an average over the *kinds* of pairs can differ. Proposal: keep the plan's average, because RQ1 also counts pairs, and report the other one next to it.

## Tests with known answers

All with stand-in models that send nothing ([test_order_study.py](../tests/test_order_study.py)).

| Test | Known answer | Outcome |
| --- | --- | --- |
| Agents repeat the reference answers | The pairs that meet in [τ²-bench](../runs/original-tasks/tau2.json) (107), [AgentDojo](../runs/original-tasks/agentdojo.json) (189) and [WorkBench with fixed calls](../runs/original-tasks/workbench.json) (164 without repeated jobs) | Exactly these pairs |
| Two agents write one record blind, with one reply each | Order effect 50 points, excess error 0 | Holds |
| Two agents look at a number and add to it | Damage as often as neither agent finishes before the other one looks, worked out separately | Holds |
| Noise only, on separate records | Order effect exactly 0 | Holds |
| Tools that report their reads and writes wrongly | The check on every pair stops the program | Holds |
| Draw | No task twice, right numbers per group, same seed gives the same sample | Holds |
| Statistics | Holm, the exact test and the t distribution match values worked out by hand | Holds |

- **A second, separately written program** recomputed every measure of 76 pairs from the stored replies: 4,479 numbers, none different. It plays every timed run from the start and shares only the benchmarks' tools and texts with the first. The stand-in made mistakes on purpose.
- **41 planted faults:** at first the tests missed six. They now catch all of them.

## What the program does not do

- **DPOR as a testing method for RQ4.** That is step 4.28.
- **Read the agents' last messages.** An error counts as silent if no tool refused a call. Whether an agent mentioned a problem needs two readers (step 4.6 did this for the pilot).
- **Compare RQ1 with TMerge's rate.** That is a sentence for the paper, not a computation.
