# Draft of the rules for the live study (step 4.16)

**Status, 29 December 2026: the team has agreed to this design, but the text is not frozen.** Nothing has been asked of a model. Before the freeze, the program has to follow the text (step 4.41), and people have to check the points in steps 4.16 and 4.17 of the [checklist](progress-checklist.md#part-4-the-study). Only then does this page become `docs/order-study-protocol.md`, and the [program](order-study-program.md) refuses live requests until that file exists.

**What the team agreed to** is the first version of this draft with the changes that came out of a [second opinion](independent-study-review.md) and [our check of it](response-to-independent-review.md#what-i-recommend). They are listed [below](#what-changed-on-29-december). Where the program is still behind, [this list](#what-is-not-built-yet) says so.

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
| Main questions | How large is the effect of order? How much excess error? | How often do overlapping agents do damage? Is the forecast right? |
| Requests for the main model | about 33,000 to 64,000 | about 49,300, or 800 in the smallest version |
| Lost | – | The split between order and the model's own luck (RQ2) is no longer a main result |

## Questions

| | Question | Measure | Requests |
| --- | --- | --- | --- |
| **L1** | How often do two overlapping agents do damage, *including* after news? | Damage without news + share of runs with news × share of damage among those that went on, over all pairs that the model does alone. The number of all errors stands next to it (see Terms) | Runs alone, then 200 runs per database, and 1,000 for WorkBench |
| **L2** | Is the forecast right for agents that really run at the same time? | Errors without news in fresh overlapping runs, minus a forecast that was saved before these runs, averaged over up to 20 pairs | 1,200 runs alone and 1,000 overlapping runs, shared among these pairs |
| **L3** | What do the two simple write checks change? | The rate of damage with both checks, minus the rate without them, for WorkBench's own pairs | The 1,000 runs with news once more, and 600 in which a check refuses a call |

L1 is an estimate with an interval, not a test. L2 and L3 are the two main tests. Two more numbers are estimates as well: how often agents end right when they [really take turns](#added-on-29-december) (rule 21), and how often pairs go wrong for which no error is foretold (rule 20).

## Terms

As in the [study plan](order-study-plan.md#5-terms), and:

- **News:** a tool tells an agent something else than when it was alone. The number of a new record is not news.
- **Pair judge:** WorkBench only judges one task at a time. For two tasks we made a judge ourselves: it runs the two answer programs of WorkBench in both orders and accepts either result. So it is our judge and not the benchmark's, and people check it on examples before the freeze.
- **Error:** the pair judge calls the final records wrong, no turn with the same replies explains the run, and both agents did their task right alone. Without a judge for two tasks (τ²-bench, AgentDojo), a run counts if no turn explains it. These numbers stand apart from WorkBench's. L2 uses this sense, because the runs alone often cannot say how a turn ends.
- **Damage, the main number:** only errors whose final records neither turn leaves. Sometimes the agents overlook each other, and the records still end up as after a turn that also goes wrong. In our pilot that happened in 425 of 1,130 errors of Inkling's risky pairs, all of them in two pairs, and in none of Lightning's 430. L1 and L3 use this stricter sense. An agent is never refused anything when it takes turns.
- **Main database: WorkBench,** because it alone can judge two tasks at once. The other two show whether the result depends on the tools.

## Rules

### Before the first request

1. **Freeze** this text, the program, the seed, the list of tasks and the settings in one commit. Put a git tag on it, and push both before the first request, so that anyone can check the order.
2. **Test the service,** before everything else. Send 20 first requests of the study twice, five minutes apart. If the second replies are all letter for letter the first ones, the service may return stored replies, and then T10 does not apply. It does not apply either if the model thinks first and the service does not say what, or says it in a field that our next request leaves out. In all three cases the study stops.
3. **Controls.** 20 pairs per database in which both agents change something, but no record that the other one touches. They are worked out from the runs alone, so they cost nothing. Any news, error or refusal there is a fault in our code and stops the study.

### Running

4. **Alone:** every task in three reply sets. Unreadable replies end the run and count as "not done". Nothing is repeated.
5. **Forecast:** every run alone keeps its own reply times, and both agents start at the same moment. So a pair has one timing for each combination of its runs alone, nine with three sets. What an agent does and how long it takes belong together ([T7](order-theory.md#t7-the-runs-alone-give-the-chances)), so times are never taken from another run. Next to it we show the result with 200 general timings and with random start times, to see how much depends on this. Published runs have no times of their own, so there the general ones are all we have.
6. **Continue:** 200 runs with news per database, and 1,000 for WorkBench, drawn once with the frozen seed. **Every draw is independent of the others,** so a run can come up twice, each time with new replies. Each drawn run gets its own replies for everything after its runs alone. To tell damage from other errors, 100 WorkBench errors without news are drawn as well, and their agents also take turns.
7. **Pairs for L2:** only WorkBench. The pairs with the highest forecast in the three reply sets, no task twice, at most two pairs of the same kind, and none with a forecast below 5%. Chance decides between equal ones. Up to 20 pairs are taken, and with fewer than 8 the forecast is not tested. Pairs with a task of the [live trial](live-trial-protocol.md) are marked, and their results also stand apart. Their tasks then run alone again, **1,200 times over all pairs, shared evenly, and only these fresh runs give the forecast that is tested.** That is 30 runs of each task with 20 pairs and 75 with 8. Otherwise pairs that were unlucky in the first sets would look worse than they are.
8. **L2 runs:** 1,000, shared evenly among the pairs, in **five sessions.** Every pair takes part in every session. A session first makes its share of the runs alone, then works out the forecast from them and saves it with a hash, and only then starts its overlapping runs. In both halves, as many requests run at once. The forecast uses the runs alone of its own session and their own reply times, **and nothing from an overlapping run.** Its average over the sessions is what we test. In an overlapping run both agents start together, each request is new, and the tools act in the order in which the calls arrive. In a run without news both agents did what they do alone, so we can see whether they did it right. Runs in which one did not count as "no error", here and in the forecast. A run that was cut off starts again with new requests, and we report how many there were.
9. **L3:** only three kinds of runs can end differently with the checks, and the runs alone tell how common each kind is. From each we draw some: the 1,000 runs with news of rule 6, 100 runs without news that go wrong and in which a check refuses a call, and 500 in which it refuses a call needlessly. Each drawn run is followed once with and once without checks, with the same replies until the first refusal. A refusal is news, so T10 covers it. Next to the difference we report what the checks cost: how many runs go wrong only because of them, how often they refuse a call needlessly, and how many replies more the agents need.
10. **No peeking.** No number of runs changes after the first look at a result. A stopped stage continues from its stored replies.

### Analysis

11. **The interval for L1** leaves out one template at a time (WorkBench) or one task (elsewhere), on a log scale, because the plain intervals turned out [too short](recorded-runs.md#are-the-intervals-wide-enough). If no run after news goes wrong, its upper end is at least the one we get when these runs go wrong as often as the draw still allows. **No interval** is given if one template (or task) is part of all errors or of all drawn runs, or if there is no error at all. Then the study says nothing about other tasks. In [made-up studies](order-study-program.md#is-the-rate-right) with 1,000 runs after news, the interval holds the truth in 94% of cases for the median kind of agents and in 85% for the worst one. For the plain interval it is 88% and 53%.
12. **L2 counts as "right"** if the 95% interval of the difference lies within ±10 points, and as "wrong" only if the whole interval lies beyond 10 points on one side. Otherwise we say that we cannot tell. We also say so if the forecast is below 5% on average, because then being close proves nothing. The ±10 points are a rough limit for the *average*, not for a single pair. So the paper gives the estimate and its interval first and the verdict second. How often the answer is "right" ([program](../scripts/size_forecast_own_times.py), [numbers](../runs/order-study-sizing/forecast-own-times.json), [more](order-study-program.md#how-large-the-test-of-the-new-forecast-has-to-be)). The columns say how far the forecast is off on average, in points:

    | Pairs | How far single pairs are off | Right on average | Off by 3 | Off by 6 | Off by 10 |
    | --- | --- | --- | --- | --- | --- |
    | 10 | Not at all | over 99% | 94% | 55% | 3% |
    | 10 | About 5 points | 92% | 75% | 33% | 3% |
    | 10 | About 10 points | 43% | 33% | 15% | 2% |
    | 10 | About 15 points | 10% | 9% | 6% | 2% |
    | 20 | Not at all | over 99% | 96% | 58% | 2% |
    | 20 | About 5 points | 99% | 89% | 44% | 3% |
    | 20 | About 10 points | 83% | 64% | 27% | 3% |
    | 20 | About 15 points | 44% | 33% | 16% | 3% |

    In the live trial, single pairs were off by about 13 points at the best guess, but chance alone could also explain what we saw. **So with ten pairs we must expect "cannot tell",** even if the forecast is right on average.

    Next to the test we show every pair, and how good the forecast is for single runs (Brier score), compared with one constant guess for all pairs and with general times.
13. **L3 counts as "the checks help"** if the 95% interval of the difference lies below 0, **and as "they do harm"** if it lies above 0. Otherwise we cannot tell. The difference and both rates are about damage, as in L1. The interval takes the exact limits of every share ([Clopper and Pearson](https://doi.org/10.1093/biomet/26.4.404)) and puts them together as [Zou and Donner](https://doi.org/10.1002/sim.3095) propose. A run cannot get better and worse, so the two shares of one kind depend on each other, and the interval counts that. This interval covers only the draw of the runs, so the statement is about WorkBench's own pairs. An interval for other templates would say hardly anything, because a few templates hold most of the errors. So we also give the lowest and the highest result if any one template is left out. If all drawn runs of a kind have a task of that template, the others get the best and the worst that is possible. With the shares of the [24 recorded models](../runs/order-study-sizing/check-test.json):
    - If every refused agent recovers, the study notices the help for 23 of 24 models.
    - If two of three do and the checks also do a little harm, it does in 83% of studies for the median model.
    - If the checks do as much harm as good, it wrongly says that they help in at most 4%, and that they do harm in at most 3%.
14. **Two main tests, one error rate:** Holm for L2 and L3 at 5% together. A test that could not be carried out counts as one that shows nothing, so the other one does not get easier.
15. **Every pair counts the same.** The average over *kinds* of pairs stands next to it, because WorkBench makes many tasks from one template.
16. **Double bookings stand apart** as well, and every total is given with and without them, because WorkBench's search hides new meetings ([why](order-study-plan.md#4-what-we-already-know)). A run counts as one if it goes wrong and leaves more meetings at one time than the benchmark's own answers do.
17. **If no run after news goes wrong,** report the upper limit among the runs with news, not zero. It is 1.5% with 200 runs and 0.3% with 1,000.
18. **Reading by hand.** Two people judge up to 60 errors without seeing each other's answers: clear harm, mild, or none. We report how often they agree.
19. **A second person** repeats the main numbers from the stored replies with their own code. Before the freeze, they do so for the ten pairs of the live trial.

### Added on 29 December

The other rules keep their numbers, because the program refers to them.

20. **Pairs without a foretold error:** 40 pairs for which the runs alone foretell no error, although the agents can affect each other. In 20 of them, one agent changes a record that the other one looks up or changes. The other 20 share no record, but the runs alone foretell news: one agent sees what the other one adds, for example a new meeting. If one kind has too few pairs, the other one fills up. Chance draws them. No task twice, also not among the pairs of L2. 5 overlapping runs each, one in every session.
    - **What we report:** how many go wrong. If none does, at most 1.5% of the runs *of these 40 pairs* go wrong. About all such pairs it says less: up to 14% of either kind could still show an error in 5 runs. We give no number for both kinds together, because we do not draw them as often as they occur. Without these pairs, L2 would say nothing about errors that the forecast misses.
    - **The forecast against a simple filter:** the filter keeps every pair in which one agent changes a record that the other one touches. It needs no theory. The pairs of L2 and the first 20 pairs here tell how often a test run goes wrong with either choice. We report the difference with an interval. It is an estimate and no test.
    - If L2 is not tested, these pairs do not run either.
21. **Real turns:** each fresh run alone of L2 is used once for either order. The second agent goes on from its stored run and asks the model only after its first news. That makes 1,200 turns. We compare how often both tasks end right in turn and when the agents overlap. Only this shows how much of the damage is the overlap's fault. The turns come at the end of each session, so they do not slow down the overlapping runs. Both sides count all runs, with and without double bookings (rule 16), because WorkBench's search hides new meetings in turn as well.
22. **Both denominators:** L1 counts only combinations in which both agents did their task alone, and L2 counts all runs. We give both rates in both ways.
23. **A session that was cut off** goes on after the restart. A saved forecast never changes, and an overlapping run that was cut off starts again. We report how many there were. A rehearsal that is cut off by force has to end with the same numbers as one that was not.
24. **Parts that teammates make:** a part is one complete session of L2 on one Kaggle account with two T4 GPUs. Before the freeze we write down here who makes which session. All other stages run on one account. A part that does not finish is not used and does not go on. It is repeated as a whole with new requests, and we report how often that happened and why. Nobody may choose between two results: only the newest file for a session counts, and only its first result.

### How to recompute the intervals

A second person (rule 19) needs more than the names of the methods. All of these are 95% intervals.

| | What goes in | How |
| --- | --- | --- |
| L1, plain | The rate without each of the n templates (or tasks). Its pairs and its drawn runs leave together | Jackknife: `s² = (n−1)/n · Σ(xᵢ − x̄)²`. The ends are the rate ± t·s, with t from the t distribution with n−1 degrees of freedom |
| L1, the one that counts | The logarithms of these n rates | The same s. The ends are the rate times `e^(±t·s)` |
| L1, if none of the k drawn runs goes wrong | The same, but as if a share of `1 − 0.05^(1/k)` of the runs with news went wrong | The higher one of the two upper ends counts |
| L2 | For each of the n pairs: the share of errors in its overlapping runs minus the average of its five saved forecasts | The average ± t times the standard error, with n−1 degrees of freedom |
| L3 | For each kind of run: its share of all runs, and how many of its drawn runs went wrong only with the checks, and only without | Exact limits for each of these numbers, 2.5% on either side. Each distance from estimate to limit is multiplied by the share of its kind. For the lower end, take for each kind the distance `a` of "worse" to its lower limit and `b` of "better" to its upper limit, for the upper end the other two. The end lies `√Σ(a² + b² − 2r·a·b)` away, where `r = −√(p·q / ((1−p)(1−q)))` and p and q are the two shares. If one of them is 0, `r` is 0 |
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
| 1,200 fresh runs alone for the forecast | about 5,800 |
| 1,000 fresh overlapping runs | about 9,500 |
| 200 overlapping runs of pairs without risk | about 1,900 |
| 1,200 real turns | about 2,700 |
| **Total** | **about 49,300** |

**The main model is Qwen3.5-35B-A3B on Kaggle's free GPUs,** in a fixed 4-bit version. At the speed of the [trial](kaggle-trial-protocol.md#result) this is about 60 hours, or two weeks of free hours. **The second model is Nemotron 3.5 Lightning with a smaller study.** In full it would need 96 hours. How small it is has to be settled before the freeze (step 4.13).

**The smallest version that still answers L1 for WorkBench costs about 800 requests per model,** and 600 more with the stricter number. WorkBench publishes the runs alone of 24 models, and we can [go on from them exactly](order-study-program.md#going-on-from-published-runs). It draws only 200 runs with news, so L3 has too few. And these are single runs, so there is no L2. None of these models is on NVIDIA's free service.

**On Kaggle,** a request took 7.0 seconds with Nemotron 3.5 Lightning and 4.4 seconds with Qwen3.5-35B-A3B. Kaggle promises neither its free hours nor this speed.

## What each outcome would mean

| Outcome | The paper says |
| --- | --- |
| Few errors after news, forecast right | Agents overlook each other only where the tools hide the change. Runs alone then tell nearly everything, and that for free |
| Many errors after news | Showing the change is not enough. Runs alone only tell the errors without news, and the live part gives the rest |
| Forecast wrong | Agents or reply times differ when two agents run at once. We find out which, and the results of step 4.35 get a warning |
| We cannot tell how exact the forecast is | The paper is mostly a measurement: how often it happens, in which pairs, and what the checks do. It says openly that the forecast stays unproven |
| The checks do harm | The tools have to show more, not only refuse. If we just cannot tell, the paper says that and no more |

**[Made-up result tables](made-up-results.md) show what such outcomes would look like.** With them come six questions, and these rules leave most of them open. One example: what may the paper say if the forecast is right on average but useless for single pairs? The team answers them before the freeze, and the answers then go into this text.

[CoAgent](related-work.md) saw a recent model correct itself in most runs once a reply showed the other agent's change, and an older one rarely. So I expect the first outcome for good models and the second for weak ones.

## What the team decided

All six decisions of [step 4.11](progress-checklist.md#part-4-the-study) were made on 29 December. This design needs neither the draw by group nor a limit per pair. Of the nine [open details](order-study-program.md#details-to-settle-in-step-416), numbers 1 and 2 (the customer in τ²-bench, when an agent is stopped) still have to be settled. Number 3 only matters for the share of pairs that meet. Number 6 becomes rule 11 and number 9 becomes rule 15. Numbers 4, 5, 7 and 8 fall away.

## What is not built yet

The program follows these rules, apart from the points below. The forecast that is saved first (rules 7, 8, 12 and 23), the pairs without risk (rule 20), the real turns (rule 21), L1 with each run's own times (rules 5, 6, 16 and 22) and the costs of the write checks (rule 9) were built on 29 and 30 December. So was the way in which the study stops and goes on, on Kaggle and after a forced stop (rule 23, [how it works](order-study-program.md#on-kaggle-in-sessions)), and the file for teammates (rule 24, [how it works](order-study-program.md#parts-that-teammates-make)). The size of L2 was worked out again on 30 December ([what we found](order-study-program.md#how-large-the-test-of-the-new-forecast-has-to-be)).

- **A print-out for the two readers** of rule 18. It needs no model, and it can wait until there are errors to read. The [page for the cases of the pilots](order-study-program.md#cases-for-the-two-readers) can serve as a start.
- **The two details that are still open** (see above): the customer in τ²-bench and when an agent is stopped. The program already follows my proposals for them.

## What changed on 31 December

Codex checked the open decisions and the proofs, and [I checked its answers](response-to-codex-decisions.md). These changes repair mistakes. They ask for no new decision, but the team can object until the freeze.

| Rule | Before | Now | Why |
| --- | --- | --- | --- |
| 6 and 9 | The runs were taken from a list in equal steps with one random start | Every draw is independent | The intervals take independent draws for granted. With equal steps, the order of the list matters |
| 11 | If a left-out template held all drawn errors without news, the others were taken to be like them | Then there is no interval for damage | Nobody knows how the others end |
| 13 | The two shares of a kind counted as independent | Their dependence counts | A run cannot get better and worse. If 30% do each, the old interval held the truth in only 91% of cases |
| 20 | A pair counted as "sharing a record" if both agents used the same table | Single records are compared, and the other 20 pairs have foretold news | 22% of all pairs passed, and in most of them the agents had nothing in common. Pairs without any news cannot go wrong by the overlap, so 20 of the 40 would have told us nothing |
| 20 | – | The forecast against a simple filter | A reader will ask whether our theory finds more than the obvious idea. The same runs answer it at no extra cost |
| 13 | Only "they help" or not | Also "they do harm" | One test with two sides. This was [question 5](made-up-results.md#six-questions) |
| 13 | The two rates also counted errors that a turn leaves | Only damage, as in L1 | One word should mean one thing. The difference was right all along |

### Proposals that wait for the team

Apart from the fourth one, the program does not follow these yet. If the team says no, or nothing, the rules stay as they are, and the paper names the weakness. The reasons are on [my page about Codex's answers](response-to-codex-decisions.md#what-i-checked).

| Rule | Now | Proposal | What it costs |
| --- | --- | --- | --- |
| 8 and 12 | Five sessions. The interval of L2 counts pairs only | Ten shorter sessions. "Right" needs both intervals, the one over pairs and the one over sessions | No request more, but twice as many starts on Kaggle |
| 6 | Runs in which an agent is only told another *number* of a new record count as runs without news | 300 of these runs become a kind of their own and go on with new replies | About 700 requests, 1.5% more |
| 12 | ±10 points | It stays, and we call it coarse. The result for ±5 points stands next to it, without a verdict | Nothing |
| New | The customer in τ²-bench and the limits for replies are open | Codex and I agree: a scripted customer with one fixed "yes", and 20, 16 and 40 replies for WorkBench, AgentDojo and τ²-bench. The program counts where either of them mattered | Nothing |
| 20 | The 20 pairs that share a record are drawn from all such pairs | In 10 of them, both agents change the same record. Then the study can also test a smarter filter, which is [harder to beat](order-study-program.md#what-testing-them-showed) | Nothing. For 23 of 24 recorded models there are enough. With ten pairs in L2, 94% of studies would give a clear answer if 1% of the filter's other runs go wrong, and 72% if 5% do |
| 14 | L2 and L3 are the two main tests | The comparison with the filter stays an estimate. As a third test it would make all of them stricter | Nothing |

## What changed on 29 December

| Rule | Before | Now | Why |
| --- | --- | --- | --- |
| 5 and 8 | L2's forecast took the reply times of the very runs that it was compared with | The forecast is saved before these runs, with the own times of each run alone | A forecast may not use what it foretells. And T7 needs calls and times from the same run ([more](response-to-independent-review.md#why-our-l2-was-wrong)) |
| 7 and 8 | 600 runs alone, 600 together | 1,200 and 1,000, in five sessions that contain both | With pairs that are off by some points, 600 are too few. If the two halves came from different sessions, a wrong forecast would pass too often |
| 9 | Only the difference that the checks make | Also new errors, needless refusals and extra replies | A check can do harm, too, and the difference hides that |
| 12 | "Wrong" if the interval leaves out 0 and its middle is beyond 10 points | "Wrong" only if the whole interval is beyond 10 points | The old rule could say "wrong" although a small error was still possible |
| 20 | – | 10 pairs without risk. Since 30 December 40 pairs with 5 runs each instead of 20 | All other pairs have a high forecast, so we would never see what it misses. And ten pairs [say little](order-study-program.md#what-testing-them-showed) about the others |
| 21 | – | 1,200 real turns | We had compared overlapping runs with a product of two shares, which is no measurement |
| 24 | – | A teammate can make a complete session of L2 | Since 30 December. More accounts give time for breakdowns. A part that failed is repeated as a whole, so that no replies are handed around |
| Terms | The stricter number stood next to the main one | It is the main one | Two of our pages judged the same pair differently |
| 16, 22 | One total, one denominator | Both ways | They answer different questions |
| Models | Three in full | One in full, a second one smaller | Three need about 8.4 weeks of free hours, and we have eight |

## What changed since the first version

The rows below describe the versions of 25 to 27 December. The first version was written in the morning of 25 December. While building it, I found these problems. All changes are proposals like the rest.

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
- **L2 only tests pairs that often go wrong,** and only on WorkBench. For rare errors, the pairs of rule 20 give no more than an upper limit.
- **There are few new risky pairs.** For Qwen, rule 7 will mostly pick pairs of the live trial again. So L2 is largely a repeat with new replies and better rules, and the paper has to say so.
- **One model in full.** The second one is smaller, so results may differ between models without our noticing.
- **L3 is about WorkBench's own pairs.** A few templates hold most of the errors, so other tasks can give another result.
