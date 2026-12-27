# Draft of the rules for the live study (step 4.16)

**Status, 27 December 2026: a proposal by Claude Code. Nothing is frozen, and nothing has been asked of a model.** The team has to change or accept it. Only then does it become `docs/order-study-protocol.md`, and the [program](order-study-program.md) refuses live requests until that file exists.

**The program for these rules is built** and tested with stand-in models ([how](order-study-program.md#the-new-rules-as-a-program)). Building it showed where the first version of this draft would have failed, so [some rules changed](#what-changed-since-the-first-version).

"**Team**" marks what only the team can decide.

## Why another design

The [study plan](order-study-plan.md) was written on 24 December, before three things were known:

1. **Runs alone foretell every error without news,** for all pairs and without a request ([T5 to T7](order-theory.md)). We have counted them for about 50 recorded models ([step 4.35](recorded-runs.md)).
2. **Agents can go on from their stored runs** at the first news without changing any chance ([T10](order-theory.md#t10-ask-the-model-only-from-the-first-news-on)).
3. **Three parts of the old analysis can mislead** ([tests of the program](order-study-program.md#what-the-tests-showed)): its intervals are too narrow, its excess error can be too low, and three pairs would take most of the requests.

So the live study no longer has to find out how often agents overlook each other. It has to find out **what happens after an agent is told something new**, and **whether the forecast is right**.

| | Study plan | This draft |
| --- | --- | --- |
| Pairs in the main number | 48 drawn pairs that meet | All pairs of tasks that the model does alone |
| Reply sets per pair | 10, and 20 more to confirm | 1 run alone per set, and new replies only after news |
| Main questions | How large is the effect of order? How much excess error? | How often do overlapping agents go wrong? Is the forecast right? |
| Requests for the main model | about 33,000 to 64,000 | about 38,000, or 800 in the smallest version |
| Lost | – | The split between order and the model's own luck (RQ2) is no longer a main result |

## Questions

| | Question | Measure | Requests |
| --- | --- | --- | --- |
| **L1** | How often does a pair of overlapping agents end in an error that no turn explains, *including* after news? | Errors without news + share of runs with news × share of errors among those that went on, over all pairs that the model does alone. For WorkBench a stricter number stands next to it (see Terms) | Runs alone, then 200 runs per database, and 1,000 for WorkBench |
| **L2** | Is the forecast right for agents that really run at the same time? | Errors without news in fresh overlapping runs, minus the forecast, averaged over up to 20 pairs | 600 runs, shared among these pairs |
| **L3** | What do the two simple write checks change? | The rate of errors with both checks, minus the rate without them, for WorkBench's own pairs | The 1,000 runs with news once more, and 600 in which a check refuses a call |

L1 is an estimate with an interval, not a test. L2 and L3 are the two main tests.

## Terms

As in the [study plan](order-study-plan.md#5-terms), and:

- **News:** a tool tells an agent something else than when it was alone. The number of a new record is not news.
- **Error:** the benchmark's judge calls the final records wrong, no turn with the same replies explains the run, and both agents did their task right alone. Without a judge for two tasks (τ²-bench, AgentDojo), a run counts if no turn explains it. These numbers stand apart from WorkBench's.
- **The stricter number:** only errors whose final records neither turn leaves. Sometimes the agents overlook each other, and the records still end up as after a turn that also goes wrong. In our pilot that happened in 425 of 1,130 errors of Inkling's risky pairs, and in none of Lightning's 430. L3 uses this stricter sense, because an agent is never refused anything when it takes turns.
- **Main database: WorkBench,** because it alone can judge two tasks at once. The other two show whether the result depends on the tools.

## Rules

### Before the first request

1. **Freeze** this text, the program, the seed, the list of tasks and the settings in one commit. Put a git tag on it, and push both before the first request, so that anyone can check the order.
2. **Test the service,** before everything else. Send 20 first requests of the study twice, five minutes apart. If the second replies are all letter for letter the first ones, the service may return stored replies, and then T10 does not apply. It does not apply either if the model thinks first and the service does not say what, or says it in a field that our next request leaves out. In all three cases the study stops.
3. **Controls.** 20 pairs per database in which both agents change something, but no record that the other one touches. They are worked out from the runs alone, so they cost nothing. Any news, error or refusal there is a fault in our code and stops the study.

### Running

4. **Alone:** every task in three reply sets. Unreadable replies end the run and count as "not done". Nothing is repeated.
5. **Forecast:** 200 timings for every pair, with the measured reply times.
6. **Continue:** 200 runs with news per database, and 1,000 for WorkBench, drawn once with the frozen seed. Each drawn run gets its own replies for everything after its runs alone. For the stricter number, 100 WorkBench errors without news are drawn as well, and their agents also take turns.
7. **Pairs for L2:** only WorkBench. The pairs with the highest forecast in the three reply sets, no task twice, at most two pairs of the same kind, and none with a forecast below 5%. Chance decides between equal ones. Up to 20 pairs are taken, and with fewer than 8 the forecast is not tested. Their tasks then run alone again, **600 times over all pairs, shared evenly, and only these fresh runs give the forecast that is tested.** That is 15 runs of each task with 20 pairs and 38 with 8. Otherwise pairs that were unlucky in the first sets would look worse than they are.
8. **L2 runs:** 600, shared evenly among the pairs, which take turns. Both agents start together and run at the same time, each request is new, and the tools act in the order in which the calls arrive. The forecast uses the reply times of these same runs. In a run without news both agents did what they do alone, so we can see whether they did it right. Runs in which one did not count as "no error", here and in the forecast. A run that was cut off starts again with new requests, and we report how many there were.
9. **L3:** only three kinds of runs can end differently with the checks, and the runs alone tell how common each kind is. From each we draw some: the 1,000 runs with news of rule 6, 100 runs without news that go wrong and in which a check refuses a call, and 500 in which it refuses a call needlessly. Each drawn run is followed once with and once without checks, with the same replies until the first refusal. A refusal is news, so T10 covers it.
10. **No peeking.** No number of runs changes after the first look at a result. A stopped stage continues from its stored replies.

### Analysis

11. **The interval for L1** leaves out one template at a time (WorkBench) or one task (elsewhere), on a log scale, because the plain intervals turned out [too short](recorded-runs.md#are-the-intervals-wide-enough). If no run after news goes wrong, its upper end is at least the one we get when these runs go wrong as often as the draw still allows. **No interval** is given if one template (or task) is part of all errors or of all drawn runs, or if there is no error at all. Then the study says nothing about other tasks. In [made-up studies](order-study-program.md#is-the-rate-right) with 1,000 runs after news, the interval holds the truth in 94% of cases for the median kind of agents and in 85% for the worst one. For the plain interval it is 88% and 53%.
12. **L2 counts as "right"** if the 95% interval of the difference lies within ±10 points, and as "wrong" if it does not contain 0 and its middle is beyond 10 points. Otherwise we say that we cannot tell. We also say so if the forecast is below 5% on average, because then being close proves nothing. A right forecast is [recognised as right](../runs/order-study-sizing/forecast-again.json) in about 97% of studies with 8 pairs, and in about 99% with 20. This uses the chance that we saw in the [live trial](live-trial-protocol.md#result). **If the forecast is really off by some points, the answer is often "cannot tell":** with 10 pairs, we would say "right" in 88% of studies if it is off by 3 points, and in 43% if it is off by 6.
13. **L3 counts as "the checks help"** if the 95% interval of the difference lies below 0. It takes the exact limits of every share ([Clopper and Pearson](https://doi.org/10.1093/biomet/26.4.404)) and puts them together as [Zou and Donner](https://doi.org/10.1002/sim.3095) propose. This interval covers only the draw of the runs, so the statement is about WorkBench's own pairs. An interval for other templates would say hardly anything, because a few templates hold most of the errors. So we also give the lowest and the highest result if any one template is left out. With the shares of the [24 recorded models](../runs/order-study-sizing/check-test.json):
    - If every refused agent recovers, the study notices the help for 23 of 24 models.
    - If two of three do and the checks also do a little harm, it does in 82% of studies for the median model.
    - If the checks do as much harm as good, it wrongly says that they help in at most 3%.
14. **Two main tests, one error rate:** Holm for L2 and L3 at 5% together. A test that could not be carried out counts as one that shows nothing, so the other one does not get easier.
15. **Every pair counts the same.** The average over *kinds* of pairs stands next to it, because WorkBench makes many tasks from one template.
16. **Double bookings stand apart** as well, because WorkBench's search hides new meetings ([why](order-study-plan.md#4-what-we-already-know)). A run counts as one if it goes wrong and leaves more meetings at one time than the benchmark's own answers do.
17. **If no run after news goes wrong,** report the upper limit among the runs with news, not zero. It is 1.5% with 200 runs and 0.3% with 1,000.
18. **Reading by hand.** Two people judge up to 60 errors without seeing each other's answers: clear harm, mild, or none. We report how often they agree.
19. **A second person** repeats the main numbers from the stored replies with their own code.

### How to recompute the intervals

A second person (rule 19) needs more than the names of the methods. All of these are 95% intervals.

| | What goes in | How |
| --- | --- | --- |
| L1, plain | The rate without each of the n templates (or tasks). Its pairs and its drawn runs leave together | Jackknife: `s² = (n−1)/n · Σ(xᵢ − x̄)²`. The ends are the rate ± t·s, with t from the t distribution with n−1 degrees of freedom |
| L1, the one that counts | The logarithms of these n rates | The same s. The ends are the rate times `e^(±t·s)` |
| L1, if none of the k drawn runs goes wrong | The same, but as if a share of `1 − 0.05^(1/k)` of the runs with news went wrong | The higher one of the two upper ends counts |
| L2 | For each of the n pairs: the share of errors in its fresh runs minus its forecast | The average ± t times the standard error, with n−1 degrees of freedom |
| L3 | For each kind of run: its share of all runs, and how many of its drawn runs went wrong only with the checks, and only without | Exact limits for each of these numbers, 2.5% on either side. Each distance from estimate to limit is multiplied by the share of its kind. For either end, the root of the sum of their squares counts |
| Rule 14 | For both statements, the highest level at which the interval still supports them | The stronger one has to hold at 97.5%. Then 95% is enough for the other one |

## How exact it gets

Averages of [step 4.35](recorded-runs.md#1-how-often), with 200 runs that go on (1,000 for WorkBench), if one in ten of them goes wrong. The margin only covers the live part, not the choice of tasks.

| Database | Errors without news | News | Rate would be | 95% margin of the live part | Whole runs of random pairs for the same |
| --- | --- | --- | --- | --- | --- |
| WorkBench | 0.01% | 0.55% | 0.06% | ±0.01 points | 235,000 |
| Retail | 0.05% | 1.26% | 0.17% | ±0.05 | 24,000 |
| Airline | 0% | 0.17% | 0.02% | ±0.01 | 128,000 |
| Banking | 0.99% | 5.94% | 1.58% | ±0.25 | 9,800 |
| Slack | 1.10% | 14.6% | 2.56% | ±0.61 | 2,600 |
| Workspace | 0.29% | 4.61% | 0.75% | ±0.19 | 7,800 |
| Travel | none | none | 0 | – | – |

## What it costs

| Step | Requests, main model |
| --- | --- |
| Test of the service | 40 |
| Every task alone, three sets | about 18,000 |
| 200 runs with news go on, five databases without WorkBench | about 4,000 |
| 1,000 runs with news on WorkBench, with and without checks | about 4,500 |
| 100 + 500 runs in which a check refuses a call, and 100 errors compared with the turns | about 3,000 |
| 600 fresh runs alone for the forecast | about 2,900 |
| 600 fresh overlapping runs | about 5,700 |
| **Total** | **about 38,000** |

At the 20 replies a minute that we last got from the free service, that is about 32 hours. Half of it is the first stage, so two sets instead of three would save about 5 hours.

**The smallest version that still answers L1 for WorkBench costs about 800 requests per model,** and 600 more with the stricter number. WorkBench publishes the runs alone of 24 models, and we can [go on from them exactly](order-study-program.md#going-on-from-published-runs). It draws only 200 runs with news, so L3 has too few. And these are single runs, so there is no L2. None of these models is on NVIDIA's free service.

**On Kaggle's free GPUs** we can run open models ourselves. There a request took 7.0 seconds with Nemotron 3.5 Lightning and 4.4 seconds with Qwen3.5-35B-A3B ([trial](kaggle-trial-protocol.md#result)). So the whole study for one model fits into two to three weeks of free hours.

## What each outcome would mean

| Outcome | The paper says |
| --- | --- |
| Few errors after news, forecast right | Agents overlook each other only where the tools hide the change. Runs alone then tell nearly everything, and that for free |
| Many errors after news | Showing the change is not enough. Runs alone give only a lower bound, and the live part gives the rest |
| Forecast wrong | Real reply times or the service break an assumption. We find out which one, and the results of step 4.35 get a warning |
| The checks do not help | The tools have to show more, not only refuse |

[CoAgent](related-work.md) saw a recent model correct itself in most runs once a reply showed the other agent's change, and an older one rarely. So I expect the first outcome for good models and the second for weak ones.

## What this does to the open decisions

| Decision in step 4.11 | With this draft |
| --- | --- |
| 1. Is this the main paper? | **Team.** The recorded runs already carry a paper without a live model. The live study makes it stronger |
| 2. Where do the final runs happen? | **Team.** Still open, and still the most urgent |
| 3. Draw by group? | Not needed any more. All pairs count |
| 4. Which route? | **Team.** Unchanged |
| 5. What about booking pairs? | Reported apart, as the study plan proposes. **Team** confirms |
| 6. A limit of 300 requests per pair? | Not needed any more. A run that goes on needs about 4 |

Of the nine [open details](order-study-program.md#details-to-settle-in-step-416), numbers 1 and 2 (the customer in τ²-bench, when an agent is stopped) still have to be settled. Number 3 only matters for RQ1. Number 6 becomes rule 11 and number 9 becomes rule 15. Numbers 4, 5, 7 and 8 fall away.

## What is not built yet

- **A print-out for the two readers** of rule 18. It needs no model, and it can wait until there are errors to read.
- **The two details that are still open** (see above): the customer in τ²-bench and when an agent is stopped. The program already follows my proposals for them.

## What changed since the first version

The first version was written in the morning of 25 December. While building it, I found these problems. All changes are proposals like the rest.

| Rule | Before | Now | Why |
| --- | --- | --- | --- |
| 9 and 13, L3 | The 200 runs with news once more, and an interval that leaves out templates | Three kinds of runs, more of them, and an interval for the draw only | The checks also refuse calls in runs without news, which the old rule left out. And for 22 of the 24 recorded models the old interval would have begun at 0, even if every refused agent had recovered |
| 6 | 200 runs with news | 1,000 for WorkBench | L3 needs them. Harm after news is rare, but it could hide in many runs |
| 6 | Agents that go on use the replies of their set | Each drawn run has its own replies | Two drawn runs that begin alike could have got the same reply and still counted as two |
| 7 and 8, L2 | 20 pairs, 400 runs | Up to 20 pairs, 600 runs | Only 4 of the 24 recorded models would give 20 such pairs. With 8 pairs and 400 runs, a right forecast would be recognised in only 83% of studies |
| 7, L2 | Each task alone in ten fresh sets | 600 runs alone, shared among the pairs | The live trial showed five times as much chance between single runs alone as the pilots. With 8 pairs and ten sets, a right forecast would be recognised in only 61% to 66% of studies, and not in 94% |
| 11, L1 | Always an interval | None if one template is part of all errors, or if there is no error | In made-up studies with 1,000 runs after news, even the widest interval that the draw allows held the truth in only 64% of such cases |
| 12 | "Right" was possible with any forecast | Not with a forecast below 5% | If the agents hardly overlap, both numbers are near 0. That proves nothing |
| L1 | One number | A stricter one next to it for WorkBench | In the pilot, some "errors" left the same records as a turn |
| 2 | Equal replies and hidden thoughts | Also counts replies that come with their old ids | In our pilot, Inkling gave the same first reply again in 28 of 105 cases. The calls had new ids, so these were new replies. A model that says little often says the same twice |
| 3 | Without a cost | Free, from the runs alone | They need no request |

## Weak points

- **L1 is about these benchmarks.** Their data are small, and WorkBench makes ten tasks from each template. The rate says nothing about companies.
- **One run alone per task and set.** A model that sometimes does another thing alone is covered by three sets, but only roughly.
- **"No turn explains it" depends on the same replies.** An agent that takes turns could have answered differently. The judge covers that for WorkBench only.
- **200 runs can miss rare errors after news.** Rule 17 says how rare they must then be.
- **The interval for L1 can still be too short.** For the worst of 96 kinds of made-up agents it holds the truth in only 85% of studies instead of 95%. The truth is then mostly above it.
- **L2 only tests pairs that often go wrong,** and only on WorkBench. For rare errors it says nothing.
- **L3 is about WorkBench's own pairs.** A few templates hold most of the errors, so other tasks can give another result.
