# Draft of the rules for the live study (step 4.16)

**Status, 25 December 2026: a proposal by Claude Code. Nothing is frozen, and nothing has been asked of a model.** The team has to change or accept it. Only then does it become `docs/order-study-protocol.md`, and the [program](order-study-program.md) refuses live requests until that file exists.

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
| Requests for the main model | about 33,000 to 64,000 | about 30,000, or 800 in the smallest version |
| Lost | – | The split between order and the model's own luck (RQ2) is no longer a main result |

## Questions

| | Question | Measure | Requests |
| --- | --- | --- | --- |
| **L1** | How often does a pair of overlapping agents end in an error that no turn explains, *including* after news? | Errors without news + share of runs with news × share of errors among those that went on, over all pairs that the model does alone | Runs alone, then 200 runs per database |
| **L2** | Is the forecast right for agents that really run at the same time? | Errors without news in fresh overlapping runs, minus the forecast, averaged over 20 pairs | 20 pairs × 20 runs |
| **L3** | What do the two simple write checks change? | The rate of L1 with both checks, minus the same without them | 200 runs, only WorkBench |

L1 is an estimate with an interval, not a test. L2 and L3 are the two main tests.

## Terms

As in the [study plan](order-study-plan.md#5-terms), and:

- **News:** a tool tells an agent something else than when it was alone. The number of a new record is not news.
- **Error:** the benchmark's judge calls the final records wrong, no turn with the same replies explains the run, and both agents did their task right alone. Without a judge for two tasks (τ²-bench, AgentDojo), a run counts if no turn explains it. These numbers stand apart from WorkBench's.
- **Main database: WorkBench,** because it alone can judge two tasks at once. The other two show whether the result depends on the tools.

## Rules

### Before the first request

1. **Freeze** this text, the program, the seed, the list of tasks and the settings in one commit. Put a git tag on it, and push both before the first request, so that anyone can check the order.
2. **Test the service.** Send 20 requests twice, some minutes apart. If the second replies are all letter for letter the first ones, the service may return stored replies, and then T10 does not apply. Also check that it returns no hidden thoughts that our requests leave out.
3. **Controls.** 20 pairs that share no table. Any news or error there is a fault in our code and stops the study.

### Running

4. **Alone:** every task in three reply sets. Unreadable replies end the run and count as "not done". Nothing is repeated.
5. **Forecast:** 200 timings for every pair, with the measured reply times.
6. **Continue:** 200 runs with news per database, drawn once with the frozen seed.
7. **Pairs for L2:** the 20 pairs with the highest forecast in the three reply sets, no task twice, at most two pairs of the same kind. Their 40 tasks then run alone in **ten fresh sets, and only these give the forecast that is tested.** Otherwise pairs that were unlucky in the first sets would look worse than they are.
8. **L2 runs:** both agents start together and run at the same time, each request is new, and the tools act in the order in which the calls arrive. The forecast uses the reply times of these same runs. In a run without news both agents did what they do alone, so we can see whether they did it right. Runs in which one did not count as "no error", here and in the forecast.
9. **L3:** the same 200 draws as in rule 6, with tools that refuse. A refusal is news, so T10 covers it. For runs without news the replay already says what the checks do.
10. **No peeking.** No number of runs changes after the first look at a result. A stopped stage continues from its stored replies.

### Analysis

11. **Intervals for L1 and L3:** leave out one template at a time (WorkBench) or one task (elsewhere). For L1 on a log scale, because the plain intervals turned out [somewhat too short](recorded-runs.md#are-the-intervals-wide-enough). If a rate is 0, we give an upper limit instead. The log scale is tested only for the runs alone. For the new rate of L1 that test is still missing, and has to come before the freeze.
12. **L2 counts as "right"** if the 95% interval of the difference lies within ±10 points, and as "wrong" if it does not contain 0 and its middle is beyond 10 points. Otherwise we say that we cannot tell. The pilots suggest a margin of about 5 points, and that a forecast that is right is recognised as right in 96% of studies. With only two fresh sets it would be 85%.
13. **L3 counts as "the checks help"** if the interval of the difference lies below 0.
14. **Two main tests, one error rate:** Holm for L2 and L3 at 5% together.
15. **Every pair counts the same.** The average over *kinds* of pairs stands next to it, because WorkBench makes many tasks from one template.
16. **Double bookings stand apart** as well, because WorkBench's search hides new meetings ([why](order-study-plan.md#4-what-we-already-know)).
17. **If no run after news goes wrong,** report the upper limit of 1.5% among the runs with news, not zero.
18. **Reading by hand.** Two people judge up to 60 errors without seeing each other's answers: clear harm, mild, or none. We report how often they agree.
19. **A second person** repeats the main numbers from the stored replies with their own code.

## How exact it gets

Averages of [step 4.35](recorded-runs.md#1-how-often), with 200 runs that go on, if one in ten of them goes wrong. The margin only covers the live part, not the choice of tasks.

| Database | Errors without news | News | Rate would be | 95% margin of the live part | Whole runs of random pairs for the same |
| --- | --- | --- | --- | --- | --- |
| WorkBench | 0.01% | 0.55% | 0.06% | ±0.02 points | 47,000 |
| Retail | 0.05% | 1.26% | 0.17% | ±0.05 | 24,000 |
| Airline | 0% | 0.17% | 0.02% | ±0.01 | 128,000 |
| Banking | 0.99% | 5.94% | 1.58% | ±0.25 | 9,800 |
| Slack | 1.10% | 14.6% | 2.56% | ±0.61 | 2,600 |
| Workspace | 0.29% | 4.61% | 0.75% | ±0.19 | 7,800 |
| Travel | none | none | 0 | – | – |

## What it costs

| Step | Requests, main model |
| --- | --- |
| Every task alone, three sets | about 18,000 |
| 200 runs with news go on, six databases | about 5,000 |
| 40 tasks alone in ten fresh sets | about 1,900 |
| 20 pairs × 20 fresh overlapping runs | about 3,800 |
| The same 200 WorkBench runs with checks | at most about 1,000 |
| **Total** | **about 30,000** |

**The smallest version that still answers L1 for WorkBench costs about 800 requests per model.** WorkBench publishes the runs alone of 24 models, and we can [go on from them exactly](order-study-program.md#going-on-from-published-runs). They are single runs, so this gives no L2. None of these models is on NVIDIA's free service.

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

- **Agents that really run at the same time** (rule 8). The stages `alone`, `forecast` and `continue` exist and are tested.
- **`continue` with write checks** (rule 9). The live pilot had such tools, the study's program does not.
- **The choice of pairs** for L2 (rule 7) and the test of the service (rule 2).

- **Intervals on a log scale for L1** (rule 11), with a test of how often they hold the truth.

These parts are small, need no model to test, and can be built before the team decides.

## Weak points

- **L1 is about these benchmarks.** Their data are small, and WorkBench makes ten tasks from each template. The rate says nothing about companies.
- **One run alone per task and set.** A model that sometimes does another thing alone is covered by three sets, but only roughly.
- **"No turn explains it" depends on the same replies.** An agent that takes turns could have answered differently. The judge covers that for WorkBench only.
- **200 runs can miss rare errors after news.** Rule 17 says how rare they must then be.
