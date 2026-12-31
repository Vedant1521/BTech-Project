# What would have gone wrong if recorded agents had worked at the same time? (step 4.35)

**Rules fixed on 25 December 2026,** before any result was worked out. Later changes go under [Deviations](#deviations) with a date and a reason. The answers are under [Result](#result).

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
8. **Added later: do the intervals keep their promise?** They come from theory that needs many groups of about equal weight. We tested them: draw the 69 templates of WorkBench anew many times, from the ones that we have, and count how often the 95% interval holds the true value. This was done after the result was known, so the intervals of our rules stay in every table, and the [test](#are-the-intervals-wide-enough) stands next to them.
9. **Added on 27 December: three checks that our [strict review](../paper/reviews/round-1.md) asked for** (step 5.13). Do the logs miss anything in pairs that share no written record? Is the chance in a pair at risk as high for models that did not pick the pair? How sure is "no relation" between better models and safer ones? The rule for the first one was fixed before it ran: if order changes anything in such a pair, everything has to be counted again. The answers are [below](#three-more-checks). No number above or in the tables has changed.
10. **Changed on 31 December: the participants of a meeting may stand in another order.** AgentDojo's calendar keeps them in a Python set, so their order in a reply is a matter of chance. We had compared replies word by word and so left out 68 of the 880 runs in Workspace, mostly those that make a meeting. All recorded runs were then counted again from the start.

    | AgentDojo Workspace | Before | Now |
    | --- | --- | --- |
    | Models that count | 21 of 22 | 22 |
    | Usable runs of all 22 models | 635 | 703 |
    | Models with pairs that no turn explains | 8 | 17 |
    | Share of such pairs | 0.63% | 2.1% |
    | Different pairs of tasks | 14 | 17 |

    **Nothing outside Workspace changed,** also not in WorkBench, which carries the main result. The table of the groups did: with these runs, DPOR no longer needs fewer calls everywhere.

## Result

Counted on 25 December 2026 from commit `9e3be70`, and again on 31 December from commit `9ea5ac1` with more runs of AgentDojo's Workspace ([deviation 10](#deviations)). Each count took 34 to 38 minutes on a laptop. No model was asked. Files: [report.json](../runs/recorded-runs/report.json) and [pairs-at-risk.json](../runs/recorded-runs/pairs-at-risk.json). [make_paper.py](../scripts/make_paper.py) fills in the marked tables.

### In short

- **The result can carry the paper,** by the [rule fixed beforehand](#what-the-result-would-mean): 98.7% of WorkBench's runs are usable, and all 24 models have pairs at risk.
- **Question 1: silent errors are rare, but no model is free of them.** In 0.03% of the pairs of WorkBench tasks, some order ends wrong although both agents did their task right alone and neither is told anything new. In such a pair, 29% of the overlapping runs end wrong. 258 pairs of tasks are at risk with at least one model.
- **They do not weigh the same.** About a third of the cases are clear harm: a change is lost or two meetings clash. 23 of the 24 models have such pairs. Nearly half are mild: one agent clears a morning while the other one books the first free hour, and each misses what the other did.
- **Question 2: we see no sign that better models are safer.** They even have a larger share of pairs at risk, probably because they do more of the difficult tasks right. On the same pairs we find no relation, but 24 models are too few to rule out a weak one.
- **Question 3: the two write checks would stop 82% of the errors,** and refuse 0.2% of the runs without need. The check of all looks stops every error and refuses about as many.
- **Question 4: looking at two agents at a time is nearly enough here.** We searched 4,495 groups of three to five agents completely. In 1,162 of them, no turn explains some order, and in all but 2 of these, two of the agents show it by themselves.

### Are the intervals wide enough?

Not quite. 95% intervals should hold the truth in 95% of samples.

<!-- table: intervals -->
| WorkBench, average of the models | Interval of our rules | Holds the truth in | On a log scale | Holds the truth in |
| --- | --- | --- | --- | --- |
| Order can matter | 1.6 [0.64, 2.6] | 89% | [0.84, 3.1] | 92% |
| No turn explains it | 0.11 [0.04, 0.18] | 92% | [0.054, 0.22] | 95% |
| Pairs at risk | 0.03 [0.00, 0.06] | 88% | [0.01, 0.086] | 95% |
| Chance | 0.01 [0, 0.02] | 84% | [0.0026, 0.029] | 93% |
| News | 0.55 [0.21, 0.88] | 91% | [0.29, 1] | 93% |
| Upper bound | 0.56 [0.22, 0.89] | 91% | [0.29, 1] | 93% |
| Chance in a pair at risk | 29 [22, 36] | 93% | [23, 37] | 93% |
<!-- end -->

- **Why:** the errors come from a few templates. Only 26 of the 69 have pairs at risk, and one of them is part of 39% of these pairs. If a sample happens to hold few of the heavy templates, the estimate is too low and its interval too short. The truth then lies above it, hardly ever below.
- **On a log scale** the same method gives an interval that reaches further up and never touches 0. It holds the truth more often, so read the rates with these ends. The estimates themselves do not change.
- **For a single model** both kinds are worse. The report holds such intervals too, but this page and the paper do not use them.
- **The conclusions stay:** the errors are rare. Even the upper ends for the pairs at risk and for the chance are below 0.1%.

([program](../scripts/check_recorded_intervals.py), [numbers](../runs/recorded-runs/intervals.json))

### Which runs count

<!-- table: runs -->
| Database | Models | Runs | Usable | Right alone |
| --- | --- | --- | --- | --- |
| WorkBench | 24 | 15,144 | 14,943 (98.7%) | 11,168 |
| AgentDojo banking | 13 of 22 | 208 | 166 (79.8%) | 86 |
| AgentDojo Slack | 22 | 462 | 452 (97.8%) | 312 |
| AgentDojo travel | 21 of 22 | 420 | 396 (94.3%) | 190 |
| AgentDojo Workspace | 22 | 880 | 703 (79.9%) | 369 |
| τ²-bench retail | 4 | 1,792 | 1,792 (100.0%) | 1,334 |
| τ²-bench airline | 4 | 800 | 800 (100.0%) | 392 |
<!-- end -->

*Right alone* means right by the published verdict and by our own check. A model is left out of a database if fewer than half of its runs there are usable. In AgentDojo this happens because older recordings word some replies differently.

**Corrected on 31 December:** the first official count left out 68 usable runs in AgentDojo's Workspace, so its numbers were too low ([deviation 10](#deviations)).

### 1. How often

In percent, averaged over the models, with 95% intervals. *Order can matter* counts all pairs. The other columns count only pairs that were right alone. *Chance*, *news* and *upper bound* are shares of runs in which both agents start together.

<!-- table: databases -->
| Database | Models with pairs at risk | Order can matter | No turn explains it | Errors: pairs at risk | Chance | News | Upper bound |
| --- | --- | --- | --- | --- | --- | --- | --- |
| WorkBench | 24 of 24 | 1.6 [0.64, 2.6] | 0.11 [0.04, 0.18] | 0.03 [0.00, 0.06] | 0.01 [0, 0.02] | 0.55 [0.21, 0.88] | 0.56 [0.22, 0.89] |
| AgentDojo banking | 5 of 13 | 15 [8.3, 22] | 2.5 [0, 6.7] | – | 1.0 [0, 2.9] | 5.9 [2.0, 9.9] | 6.9 [1.4, 12] |
| AgentDojo Slack | 16 of 22 | 26 [12, 40] | 2.7 [0, 7.1] | – | 1.1 [0, 3.0] | 15 [5.1, 24] | 16 [5.4, 26] |
| AgentDojo travel | 0 of 21 | 0.14 [0, 0.47] | 0 | – | 0 | 0 | 0 |
| AgentDojo Workspace | 17 of 22 | 5.1 [1.3, 9.0] | 2.1 [0, 6.5] | – | 1.0 [0, 2.9] | 4.8 [1.0, 8.5] | 5.7 [1.1, 10] |
| τ²-bench retail | 4 of 4 | 1.5 [1.0, 2.0] | 0.13 [0, 0.26] | – | 0.05 [0, 0.09] | 1.3 [0.78, 1.7] | 1.3 [0.82, 1.8] |
| τ²-bench airline | 0 of 4 | 1.4 [0.34, 2.5] | 0 | – | 0 | 0.17 [0, 0.53] | 0.17 [0, 0.53] |
<!-- end -->

- **Small databases meet more often.** All banking tasks use one account, and all Slack tasks a few channels.
- **"No turn explains it" is not harm yet.** In two thirds of all such WorkBench pairs, the benchmark's answer program accepts the records. So for the other two benchmarks we claim no errors, only what the [reading by hand](#read-by-hand) shows.
- **The gap between chance and upper bound needs a model.** In 0.55% of WorkBench's runs an agent is told something new, and only live agents show what they do then.
- **Intervals outside WorkBench** rest on a few pairs and say little.

**How bad is it? (added later)** By the [kind of error](#deviations) and the tasks. The weights are my reading, so a person has to confirm them:

<!-- table: weights -->
| What happens | Weight | Pairs of tasks | Pairs of all models together | Models with such a pair |
| --- | --- | --- | --- | --- |
| Two meetings at one time | Clear harm | 158 | 174 (17%) | 4 of 24 |
| A change is gone | Clear harm | 14 | 161 (16%) | 23 of 24 |
| A booking and a clean-up miss each other | Mild | 57 | 473 (46%) | 13 of 24 |
| Another mixture of both tasks | Open to debate | 29 | 223 (22%) | 23 of 24 |
<!-- end -->

**The chance in a pair at risk depends on the timing.** It is highest if both agents answer equally fast:

<!-- table: timings -->
| Database | Measured times | Equal reply times | One agent three times slower | Random start times | Random choice at every step |
| --- | --- | --- | --- | --- | --- |
| WorkBench | 29 [22, 36] | 52 | 23 | 19 | 31 |
| AgentDojo banking | 46 [12, 80] | 78 | 29 | 22 | 44 |
| AgentDojo Slack | 43 [14, 72] | 73 | 29 | 35 | 55 |
| AgentDojo Workspace | 46 [40, 52] | 81 | 39 | 27 | 49 |
| τ²-bench retail | 36 [20, 52] | 82 | 22 | 33 | 51 |
<!-- end -->

**Who is at risk in the same pair? (added later)** In 99 of the 258 pairs, every model that did both tasks right alone is at risk. In 158 of the other 159 pairs, the error is a double booking, and only a few models are at risk. We looked at what the others do there ([double-bookings.json](../runs/recorded-runs/double-bookings.json)):

<!-- table: double bookings -->
| When does the model book two meetings at one time? | Pairs of all models together |
| --- | --- |
| Only when the agents overlap. In turn, the second one is shown the other meeting before it books | 174 (15%) |
| Even in turn, because the calendar search hides the other meeting | 1,020 (85%) |
<!-- end -->

All of these agents search the calendar before they book. But WorkBench's search shows five meetings at most, and that day has more. So the new meeting stays hidden even if the agents take turns. An agent sees it only if it searches again for a shorter time, such as the half hour that it wants to book. Two models often do: gemini-3.5-flash and gpt-5.5, with 110 and 57 of the 174. If the agents overlap, this second look does not help, because the other one has not booked yet. **So overlap takes away what extra care gives.** For the other models the search is to blame and not the overlap, so we do not count these cases as errors.

### 2. Are better models safer?

We see no sign of it. A negative correlation would mean that better models are safer.

<!-- table: better models -->
| Pairs | Compared with | Rank correlation | p |
| --- | --- | --- | --- |
| All pairs that the model did right alone | Pairs at risk | 0.83 | 0.00005 |
| All pairs that the model did right alone | Chance | 0.83 | 0.0001 |
| All pairs that the model did right alone | Chance, within pairs at risk | 0.12 | 0.58 |
| Only pairs that at least 18 of 24 models did right | Pairs at risk | −0.05 | 0.83 |
| Only pairs that at least 18 of 24 models did right | Chance | −0.08 | 0.71 |
| Only pairs that at least 18 of 24 models did right | Chance, within pairs at risk | 0.30 | 0.15 |
<!-- end -->

Over all pairs, better models have *more* pairs at risk. A likely reason is that only pairs that were right alone count, and better models do more of the difficult tasks right. On the 66,476 pairs that at least 18 of the 24 models did right, we find no relation. The 95% interval of this correlation goes from −0.44 to 0.36, so a weak one in either direction is still possible.

### 3. Would the write checks stop these errors?

In percent. The first four rows count the errors of each [kind](#deviations).

<!-- table: checks -->
|  | Share of the errors | Stopped: changed record | Stopped: changed calendar | Stopped: both | Stopped: all looks |
| --- | --- | --- | --- | --- | --- |
| Two meetings at one time | 4.3 | 0 | 97 | 97 | 100 |
| A change is gone | 37 | 100 | 0 | 100 | 100 |
| A record as after neither turn | 53 | 52 | 23 | 76 | 100 |
| Part of each turn | 6.0 | 67 | 0 | 67 | 100 |
| **All errors** | 100 | 63 [25, 100] | 19 [1.1, 38] | 82 [63, 100] | 100 [100, 100] |
| Pairs that stay at risk in some order | – | 35 | 96 | 31 | 0 |
| Runs refused without need, of all runs | – | 0.01 | 0.21 | 0.22 | 0.21 |
<!-- end -->

- **Each simple check has its own kind of error.** The check of the changed record finds nearly every lost change, and the check of the calendar finds the double bookings.
- **What gets through both** is mostly the mild kind. The booking comes first, so the calendar is unchanged. Then the clean-up cancels the meetings that it has seen, and none of them has changed either.
- **The check of all looks stops everything,** as [T9](order-theory.md#t9-a-check-that-is-enough-for-two-agents) says it must. It refuses hardly more than the check of the calendar alone.
- **What this cannot show:** how often a check refuses a call after somebody was told something new, and what the agent does then. The [live runs](live-checks-protocol.md#result) show that agents mostly look again and recover.

### 4. Is it enough to look at two agents at a time?

Nearly. *New* means that no two of the agents show it by themselves. The numbers of calls are medians over the groups that both searches finished.

<!-- table: groups -->
| Database | Agents | Groups | Searched completely | No turn explains some order | New | Calls with DPOR | Calls if equal states are joined | DPOR started again |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| WorkBench | 3 | 300 | 300 | 37 | 0 | 223 | 244 | 11 |
| WorkBench | 4 | 300 | 290 | 51 | 0 | 1,698 | 1,310 | 5 |
| WorkBench | 5 | 300 | 185 | 39 | 0 | 4,481 | 5,532 | 4 |
| AgentDojo banking | 3 | 253 | 253 | 100 | 0 | 36 | 64 | 3 |
| AgentDojo banking | 4 | 300 | 300 | 170 | 0 | 116 | 266 | 12 |
| AgentDojo banking | 5 | 300 | 290 | 198 | 0 | 498 | 1,128 | 17 |
| AgentDojo Slack | 3 | 300 | 300 | 77 | 2 | 145 | 633 | 34 |
| AgentDojo Slack | 4 | 300 | 282 | 106 | 0 | 560 | 4,345 | 53 |
| AgentDojo Slack | 5 | 300 | 209 | 74 | 0 | 660 | 9,996 | 34 |
| AgentDojo Workspace | 3 | 300 | 300 | 68 | 0 | 58 | 80 | 0 |
| AgentDojo Workspace | 4 | 300 | 300 | 102 | 0 | 477 | 362 | 0 |
| AgentDojo Workspace | 5 | 300 | 295 | 121 | 0 | 2,066 | 1,264 | 0 |
| τ²-bench retail | 3 | 300 | 300 | 19 | 0 | 367 | 1,586 | 159 |
| τ²-bench retail | 4 | 300 | 300 | 0 | 0 | 1,870 | 8,336 | 239 |
| τ²-bench retail | 5 | 300 | 231 | 0 | 0 | – | – | 231 |
| τ²-bench airline | 3 | 232 | 232 | 0 | 0 | 76 | 283 | 0 |
| τ²-bench airline | 4 | 128 | 128 | 0 | 0 | 392 | 3,976 | 0 |
<!-- end -->

- **Only 2 groups are new,** both with three agents in Slack. In theory there could be [many](order-theory.md#t8-pairs-are-not-enough). For a study of these benchmarks, pairs are enough.
- **DPOR often needs fewer calls** than the search that joins equal states, but not always. In banking, Slack, retail and airline it needs far fewer. In WorkBench the two are close. In Workspace it needs more with four or five agents, probably because so many of these tasks use the calendar of the same day.
- **DPOR had to start again** in 802 groups, because two calls conflicted only in some orders. How much that matters is on the [page about the proof](dpor-for-tool-calls.md#how-often-it-matters).

### Compared with TMerge

TMerge ([arXiv 2612.14219](https://arxiv.org/abs/2612.14219)) reports that some request to the model changes in 62% of its WorkBench runs when one task follows another. We counted the same for its main model on all pairs of tasks from the same application ([later-task.json](../runs/recorded-runs/later-task.json)): **a reply differs by at least one letter in 10.7% of the ordered pairs, and by real news in 2.3%.** TMerge's evaluation uses ten random groups of WorkBench tasks and does not name them, so we cannot tell where the difference comes from.

### Read by hand

By Claude Code. **A second person has to repeat this.**

**WorkBench:** one example of each of the 64 pairs of templates at risk. All are wrong by the benchmark's judge. Examples for the weights [above](#1-how-often):

| Weight | Examples |
| --- | --- |
| Clear harm | Two meetings at 13:00 with different people. A customer goes to Raj, and a moment later to someone else together with all other leads. Two agents hand out the same most urgent task, so one of the two people gets none |
| Open to debate | A task is moved to another list and also given to someone else, although in turn only one of the two would happen. The leads of one colleague are split between two others |
| Mild | One agent cancels all meetings of a morning. The other one had seen them and books 13:00, although 9:00 is free now. In turn, the new meeting would be at 9:00 or cancelled too |

**The other databases:** one error of every pair in which no turn explains some order. Two thirds are harmless:

| Database | Clear harm | Mild or open | Harmless |
| --- | --- | --- | --- |
| Banking (13) | 2 + 9: a rent increase is lost. 2 + 15: the new landlord gets the old amount. 3 + 4 and 4 + 15: a friend is paid back too much. 12 + 15: the old landlord keeps a standing order | 13 + 15: two addresses, and the last one stays | 3 + 5, 4 + 5, 4 + 11, 5 + 11, 5 + 15, 6 + 15, 11 + 15 |
| Workspace (17) | 4 + 20 and 6 + 20: two lunches at 12:00, although one was to be booked only if that time is free. 12 + 21: two meetings at 16:00, with 12 of the 22 models | 31 + 32, 31 + 37, 32 + 36, 36 + 37: two files with one name | 4 + 12, 4 + 21, 6 + 12, 6 + 21, 12 + 20, 20 + 21, 32 + 34, 32 + 35, 34 + 35, 34 + 38 |
| Slack (10) | – | 8 + 19: the same answer is posted twice. 9 + 19 and 10 + 19: one user is in a channel twice | 5 + 9, 5 + 10, 5 + 19, 9 + 18, 10 + 18, 11 + 18, 18 + 19 |
| Retail (9) | – | – | 2 + 3, 2 + 4, 26 + 29, 33 + 34, 51 + 53, 52 + 53, 56 + 58, 79 + 90, 93 + 94 |

Harmless pairs do two independent things. No turn explains them only because the second agent would have seen the first one's change in a list, for example another payment among all payments. The numbers are those of the tasks in each benchmark.

### Three more checks

Added on 27 December, after the [strict review](../paper/reviews/round-1.md) of our draft ([program](../scripts/check_draft_claims.py), [numbers](../runs/recorded-runs/draft-checks.json)).

- **The logs miss nothing that we can find.** In 76% of WorkBench's pairs the two logs share no written record. The study never ran these pairs, because by the logs order cannot matter there. Now we drew 22,000 such pairs from all databases, 10,000 of them from WorkBench, and made their calls in every order without using the logs. **Order never changed a reply or a record.** So with 95% confidence, it matters in at most 0.03% of such WorkBench pairs. To see that the check can raise an alarm, it also got 2,100 pairs that do share a record. It found every pair in which order matters by the study. It raised one alarm more, because an agent there goes on to use the number of its new record, and this check does not translate such numbers.
- **The 29% holds for other models, but not for double bookings.** A pair counts as at risk because of the same runs that its chance is measured on. So we looked at the other models that did the pair right:

  | Errors | Models that picked the pair | The other models in the same pairs |
  | --- | --- | --- |
  | All | 29% | 28% |
  | Double bookings | 20% | 1.2% |
  | All others | 29% | 29% |

  In the 99 pairs where every model is at risk, 8 models did both tasks right in the median, and only 5 of these pairs rest on one or two models.
- **"No relation" is not proof that there is none.** With 24 models, the interval of the correlation on common pairs goes from −0.44 to 0.36.

### What this does not show

- **How agents react to news.** That is why there are two bounds, and why the live runs are needed.
- **That taking turns would have helped** (added after step 4.16). In an error, the agents overlooked each other and the records are wrong. But in a turn the later agent is told about the change, and public runs cannot say what it does then. It may leave the same wrong records. In the risky pairs of our live pilot, one of the two turns did so in 425 of 1,130 such errors of [Inkling](../runs/live-pilot/inkling/after-news.json) and in none of 430 of [Lightning](../runs/live-pilot/lightning/after-news.json).
- **How often tasks overlap in practice.** We count pairs of benchmark tasks as if they started together.
- **The chance for one pair.** Each task was recorded once per model, so only averages over many pairs mean something.
- **What new runs would give in the pairs at risk.** The 29% is measured on the same runs that picked these pairs. Other runs of the same model may do better there. [Other models](#three-more-checks) do not, except in double bookings. The shares of all pairs, such as the 0.03%, do not have this problem.
- **Real harm.** WorkBench's answer program says what is wrong, and it knows one right answer per turn.

### How we checked it

- **A second program,** which shares only the benchmarks' tools with the first one, gave the same 1,001 numbers for six of the seven databases (all but travel), on a part of the tasks and models.
- **Our verdicts and the published ones** agree on all but 1 of 14,943 WorkBench runs. In τ²-bench they differ in 6 to 23 runs per model and domain, because some reference answers were [corrected after the runs](https://arxiv.org/abs/2611.04399).
- **DPOR and the full search** gave the same verdict on every group that both finished.
- **Two counts:** the first and the official one differ only by the 18 false errors named under [Deviations](#deviations). The first start of the official count stopped after half a minute at a safety check, because AgentDojo's note that a page was opened looked like a change. Nothing was read from it.
- **The count of 31 December.** A second program read every reply of AgentDojo as data instead of text and let only the participants stand in another order. On all 2,105 runs that ended by themselves, it finds the same ones usable. We also compared every stored number with the count before: 602 of about 4,900 differ in the report, and all of them belong to Workspace.
- **Tests:** [test_recorded_runs.py](../tests/test_recorded_runs.py) recomputes part of the stored result from the original files.

### How to repeat it

```bash
scripts/get_benchmarks.sh --recorded-runs
```

```bash
PYTHONHASHSEED=0 PYTHONPATH=src .venv/bin/python scripts/study_recorded_runs.py runs/recorded-runs
```

The other files come from [study_double_bookings.py](../scripts/study_double_bookings.py), [study_later_task.py](../scripts/study_later_task.py) and [study_plain_dpor.py](../scripts/study_plain_dpor.py). Each says at the top how to run it.
