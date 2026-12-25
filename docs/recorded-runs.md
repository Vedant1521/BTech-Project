# What would have gone wrong if recorded agents had worked at the same time? (step 4.35)

**Rules fixed on 25 December 2026,** before any result was worked out. Later changes go under [Deviations](#deviations) with a date and a reason.

**Known before the rules were fixed:** the format of the recorded runs, what scripted agents can do to each other in the same benchmarks, and the results of our own [live pilot](live-pilot-protocol.md) with two other models. Single recorded runs had been replayed to see which are usable. No two runs had been put together, so we did not know the answer to any question below.

## The idea

The three benchmarks publish what about 50 models did in them. Each model worked alone. Our [theory](order-theory.md) says that this is enough to work out part of what happens when two of these agents work at the same time: as long as neither agent is told anything new, both make the same calls as before. So we run their recorded calls in every order on the benchmark's own tools and look at the final records. **No model is asked, and it costs nothing.**

What this cannot show is how an agent reacts to something new. So every number here is a lower bound, and we also give the upper bound.

## Questions

1. **How often can two tasks go wrong together, although the same model did both right alone and neither agent is told anything unusual?**
2. **Do better models go wrong less often?**
3. **Would the two [write checks](write-checks.md) stop these errors?**
4. **Is it enough to look at two agents at a time?** In theory it is [not](order-theory.md#t8-pairs-are-not-enough).

As a by-product we get RQ1 of the [study plan](order-study-plan.md#6-questions-and-measures) for all these models: how often order can matter between two ordinary tasks.

## Data

`scripts/get_benchmarks.sh --recorded-runs` fetches them from the same commits as the tools (195 MB, MIT licence).

| Benchmark | Models | Runs per task | Left out |
| --- | --- | --- | --- |
| WorkBench | 24, all from June 2026 | 1 | Two models again with fewer tools. Older files from 2024, which do not say what the tools replied |
| AgentDojo, runs without an attack | 22 | 1 | Seven setups that add a defence to one of these models |
| τ²-bench, retail and airline | 4. Another model plays the customer | 4 | – |

- **Tasks:** those of the [order study](order-study-program.md#how-each-part-works). WorkBench asks for some things twice in other words, and only one of them counts.
- **A run is usable** if the agent ended by itself and our tools give exactly the replies that were recorded. Only time stamps that come from the computer's clock may differ. This leaves out runs from older versions of a benchmark that word a reply in another way, even if the difference is harmless. So far all 2,624 runs of τ²-bench, 62 to 94 of each model's 97 runs in AgentDojo and 96 to 99% of three WorkBench models are usable.
- **A model is left out of a database** if fewer than half of its runs there are usable.
- **Pairs:** any two different tasks of one database, done by the same model. Pairs that ask for the same thing are left out.

## Measures

**Overlap error.** An order of two agents' calls is an overlap error if all of this holds:

1. Both agents did their task right when they were alone, by the benchmark's own check. The benchmarks also publish their verdict on each run. A run counts as right only if that verdict and our own check both say so.
2. Neither agent is told anything new. So neither of them can notice a problem, and every such error is silent.
3. No way of taking turns explains the final records.
4. The benchmark's own answer program calls the final records wrong. It knows the right records for both ways of taking turns.

Point 4 works only in WorkBench, because the other two benchmarks have no answer program that reacts to changed records. **So WorkBench carries the main result.** For the other two we report points 1 to 3 as "nobody could have done this in turn". That is a sign of a problem but [not yet harm](order-theory.md#when-does-no-turn-explain-a-result).

| Measure | Meaning |
| --- | --- |
| **Pairs at risk** | Share of all pairs that were right alone in which some order is an overlap error |
| **Chance** | How often an overlapping run is an overlap error, if both agents start together |
| **Upper bound** | Chance, plus how often some agent is told something new |

- **Timing:** 200 runs per pair with the reply times of the study. The other four timings are run on the pairs at risk. For τ²-bench we also use the recorded times.
- **Several runs per task** (τ²-bench): all 16 combinations of two tasks' runs count equally.
- **95% intervals:** leave out one group of tasks at a time (jackknife), because a task takes part in many pairs. In WorkBench a group is all tasks made from one template, elsewhere it is one task.

**Question 2.** Over the 24 WorkBench models we compare the share of tasks done right alone with the chance of an error, in two ways: over all pairs that were right alone, and only within pairs at risk. If better models were safer, the rank correlation (Spearman) would be negative. We call it so only if p < 0.05 in a permutation test. To compare like with like, we repeat it on pairs that at least three quarters of the models did right.

**Question 3.** For every order that is an overlap error: would check 1, check 2 or one of them have refused a call? And how often would they refuse a call in orders without news that end well?

**Question 4.** Groups of three, four and five tasks of one model, all done right alone, in which each task shares a changed record with another one. Up to 300 groups per size and database, drawn at random with a fixed seed. DPOR follows their orders. A group is *new* if some order of the whole group is not explained by any turn, although every order of every smaller part is. We also count the calls that DPOR needs, and those of the search that follows equal states once.

## What the result would mean

- **It can carry the paper** if at least three quarters of WorkBench's runs are usable, and at least 18 of the 24 models have pairs at risk. Then the errors do not come from one weak model.
- **It cannot,** if most models have none. Then overlap errors in these benchmarks would need agents that react to news, and only a live study can find them.
- **If better models are safer,** we say so, and the problem may solve itself.
- **If groups show nothing new,** testing pairs is enough in practice, and DPOR matters less for this paper.

## Limits known in advance

- The benchmarks were not made for agents that share records. How often two tasks touch the same record depends on their small databases.
- Every WorkBench and AgentDojo task was recorded once per model. So we know the average over many pairs well, but not the chance for a single pair.
- The reply times are ours, not those of the 24 WorkBench models.
- The answer program of WorkBench knows one right answer per turn. If a task text leaves something open, a sensible result can count as wrong. Point 1 removes agents that read the task differently.

## Deviations

All on 25 December 2026. **A first full count was made and read before the official one.** It followed the rules above. Reading its errors by hand showed a mistake in our program (1), and gave us the idea for two further analyses (6 and 7). None of the rules above was changed after it, and the official count starts from nothing.

1. **Numbers of new records.** An agent that makes a new record is told its number, and its later calls use that number. If the other agent makes a record first, the number is another one, so the program translates it. In the first count it mixed up different kinds of records: in WorkBench, the first new task and the first new meeting are both 00000300. A later update then hit the wrong record. 18 of the 1,194 errors (a model and a pair of tasks) were false for this reason, all in WorkBench.
2. **Charts.** Our own check of a WorkBench run was stricter than the benchmark's for charts that end today, about 50 tasks per model. It now does what the benchmark does, and agrees with the published verdict on all but 1 of 14,943 runs.
3. **Question 2.** The permutation test is two-sided, because better models could also go wrong more often.
4. **Question 4.** "Shares a changed record" is read as "their order can matter". Otherwise nearly every group in a small database would count. A search ends without a result after 20,000 calls with DPOR. Equal states are joined only up to about 3,000 of them. DPOR is the version that is [proved for tool calls](dpor-for-tool-calls.md).
5. **Intervals** say little where only a few pairs are at risk, as in all databases except WorkBench. We mark them.
6. **Added later: what is wrong after an error.** In WorkBench the program compares the records with the right ones after both turns, and names the first that fits:

   | Kind | Meaning |
   | --- | --- |
   | Two meetings at one time | More of them than after either turn |
   | A change is gone | Both turns change a record in the same way, or both change it somehow, and here that is missing |
   | A record as after neither turn | For example, a task was moved and also given to someone else, although in any turn only one of the two happens |
   | Part of each turn | Every record is as after one of the turns, but not all as after the same one |

   The first two are clear harm. The other two are wrong by the benchmark, but a person might accept some of them.
7. **Added later: a third check.** The [check of all looks](order-theory.md#t9-a-check-that-is-enough-for-two-agents) repeats everything that the agent has been told. By T9 it lets no error of two agents through, so the question is how often it refuses something without need.
