# Draft of the rules for the live study (step 4.16)

**Status, 1 January 2027: the team agreed to this design on 29 December, but the text is not frozen.** On 1 January the user accepted ten more points for this draft, among them a second main number ([rules 25 to 28](#added-on-1-january), [the list](#accepted-on-1-january)). The program follows them. **This is a yes to the draft and no freeze:** the team can still refuse each point. The freeze is planned for 31 January, no longer for the 17th. Nothing has been asked of a model. Before the freeze, people have to check the points in steps 4.16 and 4.17 of the [checklist](progress-checklist.md#part-4-the-study). Only then does this page become `docs/order-study-protocol.md`, and the [program](order-study-program.md) refuses live requests until that file exists.

**What the team agreed to** is the first version of this draft with the changes that came out of a [second opinion](independent-study-review.md) and [our check of it](response-to-independent-review.md#what-i-recommend). They are listed [below](#what-changed-on-29-december). What is still open, [this list](#what-is-not-built-yet) says.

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
| **L1** (also L1a) | How often do two overlapping agents do damage, *including* after news? | Damage without news + share of runs with news × share of damage among those that went on, over all pairs that the model does alone. The number of all errors stands next to it (see Terms) | Runs alone, then 200 runs per database, and 1,000 for WorkBench |
| **L1b** (draft of 1 January) | Do overlapping agents leave wrong records more often than the same agents in turn? | Share of wrong final records when overlapping, minus the average of both turns, over all pairs. It can be negative | The runs alone, 500 of the runs with news in turn, and 1,000 more combinations ([rule 25](#added-on-1-january)) |
| **L2** | Is the forecast right for agents that really run at the same time? | Errors without news in fresh overlapping runs, minus a forecast that was saved before these runs, averaged over up to 20 pairs | 1,200 runs alone and 1,000 overlapping runs, shared among these pairs |
| **L3** | What do the two simple write checks change? | The rate of damage with both checks, minus the rate without them, for WorkBench's own pairs | The 1,000 runs with news once more, and 600 in which a check refuses a call |

L1 and L1b are estimates with intervals, not tests. L2 and L3 are the two main tests. Two more numbers are estimates as well: how often agents end right when they [really take turns](#added-on-29-december) (rule 21), and how often pairs go wrong for which no error is foretold (rule 20).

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

4. **Alone:** every task in three reply sets. Unreadable replies end the run and count as "not done". Nothing is repeated. Every request has a random seed that follows from the request, its reply set and the name of this study, so no seed of an earlier trial comes back (added on 2 January).
5. **Forecast:** every run alone keeps its own reply times, and both agents start at the same moment. So a pair has one timing for each combination of its runs alone, nine with three sets. What an agent does and how long it takes belong together ([T7](order-theory.md#t7-the-runs-alone-give-the-chances)), so times are never taken from another run. Next to it we show the result with 200 general timings and with random start times, to see how much depends on this. Published runs have no times of their own, so there the general ones are all we have.
6. **Continue:** 200 runs with news per database, and 1,000 for WorkBench, drawn once with the frozen seed. **Every draw is independent of the others,** so a run can come up twice, each time with new replies. Each drawn run gets its own replies for everything after its runs alone. An agent that only hears **another number** of a new record counts as an agent without news (assumption A6). 430 such runs go on as well, 100 in which the agent still has something to do and 330 in which it has not, and we report what changes if A6 is wrong. To tell damage from other errors, 100 WorkBench errors without news are drawn as well, and their agents also take turns.
7. **Pairs for L2:** only WorkBench. The pairs with the highest forecast in the three reply sets, no task twice, at most two pairs of the same kind, and none with a forecast below 5%. Chance decides between equal ones. Up to 20 pairs are taken, and with fewer than 8 the forecast is not tested. Pairs with a task of the [live trial](live-trial-protocol.md) are marked, and their results also stand apart. Their tasks then run alone again, **1,200 times over all pairs, shared evenly, and only these fresh runs give the forecast that is tested.** That is 30 runs of each task with 20 pairs and 75 with 8. Otherwise pairs that were unlucky in the first sets would look worse than they are.
8. **L2 runs:** 1,000, in **ten sessions, each on a machine that is started for it.** Every pair runs equally often in each session, up to one run. A session first makes its share of the runs alone, then works out the forecast from them and saves it with a hash, and only then starts its overlapping runs. In both halves, as many requests run at once. The forecast uses the runs alone of its own session and their own reply times, **and nothing from an overlapping run.** Its average over the sessions is what we test. The result names the machine of every session, and two sessions on one start of a machine count as one. In an overlapping run both agents start together, each request is new, and the tools act in the order in which the calls arrive. In a run without news both agents did what they do alone, so we can see whether they did it right. Runs in which one did not count as "no error", here and in the forecast. A run that was cut off starts again with new requests, and we report how many there were.
9. **L3:** only three kinds of runs can end differently with the checks, and the runs alone tell how common each kind is. From each we draw some: the 1,000 runs with news of rule 6, 100 runs without news that go wrong and in which a check refuses a call, and 500 in which it refuses a call needlessly. Each drawn run is followed once with and once without checks, with the same replies until the first refusal. A refusal is news, so T10 covers it. Next to the difference we report what the checks cost: how many runs go wrong only because of them, how often they refuse a call needlessly, how many replies more the agents need, and how many of these one prevented damage takes. A check also has to look up the records. We show the time that this takes if it is 0, 0.5 or 2 seconds per change. These three times are assumed. We add nothing up into one score, because the reader knows what a damage costs, and we do not.
10. **No peeking.** No number of runs changes after the first look at a result. A stopped stage continues from its stored replies.

### Analysis

11. **The interval for L1** leaves out one template at a time (WorkBench) or one task (elsewhere), on a log scale, because the plain intervals turned out [too short](recorded-runs.md#are-the-intervals-wide-enough). If no run after news goes wrong, its upper end is at least the one we get when these runs go wrong as often as the draw still allows. **No interval** is given if one template (or task) is part of all errors or of all drawn runs, or if there is no error at all. Then the study says nothing about other tasks. In [made-up studies](order-study-program.md#is-the-rate-right) with 1,000 runs after news, the interval holds the truth in 94% of cases for the median kind of agents and in 85% for the worst one. For the plain interval it is 88% and 53%.
12. **L2 has two 95% intervals:** one over the pairs, and one over the machine starts. It **counts as "right"** if both lie within ±10 points, and as "wrong" only if both lie wholly beyond 10 points on the same side. Otherwise we say that we cannot tell. L2 is not tested with fewer than 8 pairs or 8 machine starts, or if the forecast is below 5% on average, because then being close proves nothing. The ±10 points are a rough limit for the *average*, not for a single pair. So the paper gives the estimate and its interval first and the verdict second. How often the answer is "right" ([program](../scripts/size_forecast_own_times.py), [numbers](../runs/order-study-sizing/forecast-own-times.json), [more](order-study-program.md#how-large-the-test-of-the-new-forecast-has-to-be)). The columns say how far the forecast is off on average, in points. Machines are alike here:

    | Pairs | How far single pairs are off | Right on average | Off by 3 | Off by 6 | Off by 10 |
    | --- | --- | --- | --- | --- | --- |
    | 10 | Not at all | over 99% | 90% | 42% | 1% |
    | 10 | About 5 points | 92% | 73% | 30% | 2% |
    | 10 | About 10 points | 43% | 33% | 15% | 2% |
    | 10 | About 15 points | 10% | 9% | 5% | 2% |
    | 20 | Not at all | over 99% | 92% | 44% | 1% |
    | 20 | About 5 points | 98% | 85% | 38% | 2% |
    | 20 | About 10 points | 82% | 63% | 26% | 2% |
    | 20 | About 15 points | 42% | 34% | 15% | 2% |

    In the live trial, single pairs were off by about 13 points at the best guess, but chance alone could also explain what we saw. **So with ten pairs we must expect "cannot tell",** even if the forecast is right on average.

    Next to the test we show every pair, and how good the forecast is for single runs (Brier score), compared with one constant guess for all pairs and with general times.
13. **L3 counts as "the checks help"** if the 95% interval of the difference lies below 0, **and as "they do harm"** if it lies above 0. Otherwise we cannot tell. The difference and both rates are about damage, as in L1. The interval takes the exact limits of every share ([Clopper and Pearson](https://doi.org/10.1093/biomet/26.4.404)) and puts them together as [Zou and Donner](https://doi.org/10.1002/sim.3095) propose. A run cannot get better and worse, so the two shares of one kind depend on each other, and the interval counts that. This interval covers only the draw of the runs, so the statement is about WorkBench's own pairs. An interval for other templates would say hardly anything, because a few templates hold most of the errors. So we also give the lowest and the highest result if any one template is left out. If all drawn runs of a kind have a task of that template, the others get the best and the worst that is possible. With the shares of the [24 recorded models](../runs/order-study-sizing/check-test.json):
    - If every refused agent recovers, the study notices the help for 23 of 24 models.
    - If two of three do and the checks also do a little harm, it does in 83% of studies for the median model.
    - If the checks do as much harm as good, it wrongly says that they help in at most 4%, and that they do harm in at most 3%.
14. **Two main tests, one error rate:** Holm for L2 and L3 at 5% together, for both ends: "wrong" and "they do harm" need the same strictness as "right" and "they help" ([why](#why-both-answers-need-the-same-strictness)). A test that could not be carried out counts as one that shows nothing, so the other one does not get easier.
15. **Every pair counts the same.** The average over *kinds* of pairs stands next to it, because WorkBench makes many tasks from one template.
16. **Double bookings stand apart** as well, and every total is given with and without them, because WorkBench's search hides new meetings ([why](order-study-plan.md#4-what-we-already-know)). A run counts as one if it goes wrong and leaves more meetings at one time than the benchmark's own answers do.
17. **If no run after news goes wrong,** report the upper limit among the runs with news, not zero. It is 1.5% with 200 runs and 0.3% with 1,000.
18. **Reading by hand.** Two people judge up to 60 errors without seeing each other's answers: clear harm, mild, or none. We report how often they agree.
19. **A second person** repeats the main numbers from the stored replies with their own code. Before the freeze, they do so for the ten pairs of the live trial.

### Added on 29 December

The other rules keep their numbers, because the program refers to them.

20. **The pairs next to L2:** 40 pairs that are not in L2, 5 overlapping runs each, one in every second session. They come from **four groups,** ten of each. A pair belongs to the first group that fits:

    | Group | What the runs alone say |
    | --- | --- |
    | Foretold, but not in L2 | They foretell an error |
    | Both change one record | No error. Both agents change the same record |
    | One changes what the other touches | No error. One agent changes a record that the other one only looks up |
    | Only news | No error and no such record, but one agent hears something new, for example a new meeting of the other one |

    In all other pairs the agents have nothing in common. Chance draws, no task comes twice, also not one of L2, and places that a group cannot fill go to the next one.
    - **What we report:** how many runs of each group go wrong. If none does in the last three groups, at most 2.0% of the runs *of these 30 pairs* go wrong. About all other pairs of such groups it says less: up to 10% of them could still show an error in 5 runs. We give no number for all groups together, because we do not draw them as often as they occur. Without these pairs, L2 would say nothing about errors that the forecast misses.
    - **The forecast against two simple filters,** which need no theory. One keeps every pair in which one agent changes a record that the other one touches, the other one every pair in which both change the same record. L2 and the four groups together tell how often a test run goes wrong with each choice. In its group, every pair had the same known chance to be drawn, and the estimate divides by it. We report each difference with an interval. It speaks about these tasks and not about others. It is an estimate and no test.
    - If L2 is not tested, these pairs do not run either.
21. **Real turns:** each fresh run alone of L2 is used once for either order. The second agent goes on from its stored run and asks the model only after its first news. That makes 1,200 turns. We compare how often both tasks end right in turn and when the agents overlap. Only this shows how much of the damage is the overlap's fault. The turns come at the end of each session, so they do not slow down the overlapping runs. Both sides count all runs, with and without double bookings (rule 16), because WorkBench's search hides new meetings in turn as well.
22. **Both denominators:** L1 counts only combinations in which both agents did their task alone, and L2 counts all runs. We give both rates in both ways.
23. **A session that was cut off** goes on after the restart. A saved forecast never changes, and an overlapping run that was cut off starts again. We report how many there were. A rehearsal that is cut off by force has to end with the same numbers as one that was not.
24. **Parts that teammates make:** a part is one complete session of L2 on one Kaggle account with two T4 GPUs. Before the freeze we write down here who makes which of the ten sessions. All other stages run on one account. A part that does not finish is not used and does not go on. It is repeated as a whole with new requests, and we report how often that happened and why. Nobody may choose between two results: only the newest file for a session counts, and only its first result.

### Added on 1 January

**Status: accepted by the user for this draft, with the points [below](#accepted-on-1-january). The program follows them.** Nobody has approved them for the freeze, and the team can refuse each one.

25. **L1b, the excess over work in turn.** Damage (L1a) says that a run left wrong records which no turn leaves. It does not say that agents in turn do better ([two examples](order-theory.md#t11-how-much-worse-is-overlapping-than-working-in-turn)). So we also measure

    > **excess = P(final records wrong when overlapping) − ½ · P(wrong, first order) − ½ · P(wrong, second order)**

    - **The same on all sides:** the same pairs of tasks, the same runs alone, the same pair judge. A run counts as wrong whenever the judge rejects its final records: before or after news, **and also if a turn explains it.** This is not the error count of L1a.
    - **Both orders count a half,** because only a task's place in the benchmark makes it the "first" one. Both also stand there one by one.
    - **All runs count,** also those in which an agent fails its task alone. Two other numbers stand next to it: one in which each pair counts as often as the model does both tasks alone, and one with only the runs in which both agents did. The last one has the same denominator as L1a, but it can show an excess where there is none ([Lemma 2](order-theory.md#which-runs-count-all-or-only-agents-that-can-do-their-task)). So it is never the main number, and next to it stands how often each kind of run has news.
    - **What is drawn:** orders without news are counted exactly. In addition, 500 of the runs with news of rule 6 also take turns, 500 combinations go on in which only a turn has news, and 500 in which an agent fails alone and some order has news. The chance of every draw is known, and the estimate divides by it.
    - **An estimate with two intervals and no verdict.** The first one is for other tasks of this kind: it leaves out one template at a time, in all three orders at once. The second one is for exactly these tasks and only counts the model's own chance. No logarithms here, because the excess can be negative. L1b is no third main test, so rule 14 stays as it is.
    - **It is a net number.** Overlapping can spoil some runs and save others. We print how many of the drawn runs got worse and how many got better, but only the difference has a meaning for live agents.
26. **What the paper may say with it.** "Overlapping agents go wrong more often than agents in turn" needs an interval above 0: the second one for "in these tasks", the first one for "in tasks of this kind". If it reaches below 0, the paper says that we cannot tell. Damage and excess always stand next to each other.
27. **Two meetings at one time.** The pair judge does not change: it accepts what WorkBench's own answers leave in one of the two orders. A meeting that collides with another one is counted separately as a **scheduling conflict in the user's own calendar.** WorkBench has just this one calendar, without rooms or other resources, so we never write that a room was booked twice.
    - *Why the judge stays:* the benchmark's own answers often leave two meetings at one time, if a task names the time. A stricter judge would call its own reference wrong. In recorded runs, all 158 pairs of tasks with such a conflict had two tasks that **both ask for a free time** ([count](../runs/recorded-runs/double-bookings-by-request.json), [program](../scripts/check_double_bookings.py)). There a conflict breaks what the user asked for, and the judge rejects it already.
    - *What is new:* conflicts are listed by what the two tasks ask for.

    | What the two tasks ask for | Pairs of tasks looked at | The benchmark's own answers leave two meetings at one time in some turn | Recorded pairs with a conflict |
    | --- | --- | --- | --- |
    | Both ask for a free time | 651 | 0 | 158 |
    | One asks for a free time, one moves a meeting | 168 | 30 | 0 |
    | One asks for a free time, one names the time | 512 | 267 | 0 |
    | Both move a meeting | 9 | 6 | 0 |
    | One moves a meeting, one names the time | 62 | 43 | 0 |
    | Both name the time | 98 | 81 | 0 |
28. **Is a reply after news a fresh draw (assumption A7)?** L1 takes for granted that an agent goes on after news as it would in a live run, and that its replies then take as long as those of its runs alone. L2 does not test this part. So there are two checks:
    - **Once more from the news.** 300 of the overlapping runs of L2 and rule 20 in which somebody heard something new go on a second time, 30 per session, drawn by chance and not by their result. Until its first news, each agent does again what it did, and when it did it. From there on every reply is new. We compare how often both ways go wrong. They only differ by chance if A7 holds. A session does this right after its overlapping runs, on the same machine.
    - **Other reply times.** L1 is also worked out as if every reply after news took 1.5, 3 or 5 seconds longer, or shorter. In a live run the server has to read the whole talk again when an agent goes on from a stored run, and that already makes these replies slower. So "shorter" matters more.
    - **The times hardly matter, as far as recorded runs can say** ([count](../runs/order-study-sizing/checks-after-news.json), [program](../scripts/size_checks_after_news.py)). When an agent goes on after news, the other one has nearly always finished: in only 0 to 39 of 1,000 runs with news does it still act, in four recorded models. Replies that take 5 seconds more or less change who acts first in at most 3.2% of these runs. So what A7 says about the *content* of replies is the part that counts.
    - Both are estimates and no tests. They cannot prove A7, but they can show that it is wrong.

### How many turns L1b needs

[size_excess.py](../scripts/size_excess.py) repeats the study many times ([all numbers](../runs/order-study-sizing/excess.json)). **Measured:** which orders have news, and how all others end, for every pair of tasks of ten recorded models. **Assumed:** how often agents go wrong after news, because nobody knows that before the study. All numbers are runs in 100,000 and medians over the ten models.

**How many draws?** Here agents that hear news go wrong in 10% of the overlapping runs and in 5% of the turns. Then the true excess is 26. "Found" means that the interval lies above 0.

| Draws of each kind | Orders that go on | Requests | GPU hours | For exactly these tasks: margin, found | For other tasks of this kind: margin, found |
| --- | --- | --- | --- | --- | --- |
| 133 | 500 | 1,160 | 1.4 | ±43, 16% | ±56, 4% |
| 266 | 1,000 | 2,310 | 2.8 | ±28, 43% | ±44, 8% |
| 300, second model | 1,130 | 2,610 | 5.1, at its speed | ±26, 52% | ±42, 7% |
| **500** | **1,890** | **4,350** | **5.3** | **±20, 75%** | **±37, 14%** |
| 532 | 2,000 | 4,620 | 5.7 | ±19, 76% | ±37, 17% |
| 799 | 3,000 | 6,940 | 8.5 | ±16, 89% | ±32, 18% |

Both intervals are worked out as the program does it. The row with 500 rests on 500 and 2,000 studies per model, the one with 300 on 500, the others on 200. So small differences between rows mean nothing. The program works out how many orders have news.

**What if agents behave otherwise?** With 500 draws of each kind:

| Wrong after news: overlapping, in turn | True excess | These tasks: margin, found | Other tasks: margin, found | Estimate above 0 | The interval for other tasks holds the truth: median model, worst one | On average off by |
| --- | --- | --- | --- | --- | --- | --- |
| 2%, 2% | +11 | ±19, 29% | ±29, 4% | 88% | 97%, 91% | +1.3 |
| 2%, 1% | +15 | ±18, 35% | ±29, 8% | 91% | 97%, 92% | +1.4 |
| 10%, 10% | +1 | ±22, 2% | ±37, 0% | 53% | 99%, 95% | +0.7 |
| 10%, 5% | +26 | ±20, 75% | ±37, 14% | 96% | 96%, 91% | +1.7 |
| 5%, 10% | −9 | ±20, 15% | ±40, 3% | 29% | 98%, 76% | +0.6 |
| 30%, 20% | +22 | ±23, 44% | ±44, 6% | 92% | 97%, 95% | +0.3 |

The interval for exactly these tasks holds the truth in 96% to 97% of studies for the median model and in 94% to 96% for the worst one.

*Why equal shares do not give 0:* errors without news push the excess up, and turns bring more news, which pushes it down.

**What follows**

- **500 draws of each kind for the main model** (accepted on 1 January). The first budget of about 2,300 requests would buy 270. Then an excess as in the first table would be found in 43% of studies instead of 75%. The difference is 2,000 requests, or 2.5 hours. 800 of each kind would find it in 89% and cost another 3.2 hours. We rather spend those on checks of our assumptions (rules 6 and 28).
- **A clear excess for other tasks is unlikely,** whatever we pay. A few templates hold most of the runs that matter, and more draws bring no new templates.
- **Equal parts are fine.** With 1,000 orders, half of the draws after a failure alone make the main number surer only if errors are rare (±23 instead of ±26 for these tasks), and the numbers next to it less sure. Turns with draws of their own hardly change the main number (±27 instead of ±28). They help the number with only right agents (±18 instead of ±24). But then no draw has all three orders, and we could no longer count how many runs got worse and how many better.
- **After a failure alone, whole runs count,** not only what comes after news. That halves the noise: a spread of 9.5 instead of 18.8.
- **All three orders of a draw belong into one session.** If sessions differ by 30% (assumed) and the turns run in other sessions than the overlapping runs, the interval for these tasks holds the truth in only 83% of studies for the worst model, instead of 93%.
- **If a few templates cause nearly all errors after news,** the margin for other tasks grows from ±37 to ±40.

**What this leaves out.** The published runs have one run alone per task, so the chance in the runs alone is missing here. The study has three and counts it, so its margins will be somewhat wider, and the shares "found" lower. The number that gives more weight to tasks that the model can do could not be sized for the same reason.

### The second model

Nemotron 3.5 Lightning only answers L1a and L1b, and only for WorkBench, with **300 draws of each kind** for L1b. At 7.0 seconds per request, as in the [trial](kaggle-trial-protocol.md#result):

| Part | Requests | Where the number comes from |
| --- | --- | --- |
| Test of the service | 40 | Rule 2 |
| 631 tasks alone, three sets | 7,500 to 8,500 | In the live trial 4.48 per run, for 28 tasks. In ten recorded models, all tasks together need 0.81 to 0.97 times as many per run as these 28, 0.88 in the median ([count](../runs/order-study-sizing/recorded-pairs.json)). 8,500 is without this discount |
| 1,000 runs with news go on | 2,300 | 2.3 per order, as in the cost table |
| 100 errors without news, both turns | 500 | Tells damage from other errors |
| Turns of the wrong runs with news, as far as L1b does not follow them | 500 | **Assumed:** 15% go wrong |
| L1b with 300 draws of each kind | 2,600 | [Sizing](#how-many-turns-l1b-needs) |
| **Together** | **13,400 to 14,400** | **26 to 28 GPU hours,** and about half an hour to load the model three times |

**So 28 hours are enough only with 300 draws of each kind.** With 500, as for the main model, it would be 15,000 to 16,000 requests and up to 31 hours. L2, L3 and the other databases are left out, so for the second model the paper says nothing about the forecast or the checks.

### If the hours run out

Kaggle promises neither its free hours nor their speed. Both models together need about 96 GPU hours. From 1 February to 14 March, one account usually gets about 180.

**Before each stage** we compare the hours still needed with those that are left until 14 March, at 30 a week. If they are not enough, the next point of this list goes. **Nobody looks at a result for that,** only at the hours. The program notes both numbers for every point (`--left-out` in the stage `choose`), refuses another order, and refuses any cut once the first overlapping run of L2 has begun. The result names what was left out.

| | What goes | Saves | What the paper then no longer says |
| --- | --- | --- | --- |
| 1 | The main model's six other databases | about 16 h | Whether it is the same with other tools |
| 2 | Half of the 1,200 real turns (rule 21) | about 2 h | Nothing, but this comparison gets less sure. L1b makes the same comparison for all pairs |
| 3 | The 40 pairs next to L2 (rule 20) | about 2 h | What the forecast misses, and whether it beats a filter |
| 4 | The second model | about 28 h | Anything about more than one model |
| 5 | L2: forecast, overlapping runs and real turns | about 20 h | That the forecast is right for agents that really run at once. The check of A7 goes with it, because it needs these runs. L1a and L1b then rest on an untested assumption, and the paper has to say so in its abstract |

**Never cut:** the test of the service, the main model's WorkBench tasks alone, its runs with news and all of L1b. Without them there is no main number. A stage that has begun is finished or left out as a whole, and its number of runs never shrinks because of what it shows.

### If hardly anything goes wrong

This is outcome G of the [made-up results](made-up-results.md). Provisionally: **this version then does not go to ICSE.** That does not make it worthless, so these points are checked, in this order:

1. **Is the upper limit informative?** In the invented G it is one damaged run in about 9,000. Agents that fail their task alone are far more common, so for such work a team should first repair the agents and not their overlap. That is a decision that changes. But it only holds for work in which tasks meet as rarely as in WorkBench.
2. **The same rates among runs in which the order can matter.** In ten recorded models, somebody hears news in some order, or two orders end differently, in only 0.9% to 2.6% of all runs, 1.6% in the median ([numbers](../runs/order-study-sizing/excess.json)). All damage and all excess lie in these runs. So an excess of 26 in 100,000 is 1.6 in 100 of them. Dividing by this share needs no new run. It should stand next to every rate, because "rare" can also just mean that most tasks have nothing to do with each other. The result tables print both.
3. **The method stays:** it gives a rate over all pairs without running all pairs. It could go to a journal with the recorded runs, such as EMSE.
4. **A workload whose tasks meet more often** would be a new study with its own frozen rules, its own tasks and a new number of runs.

**After the first result, neither the tasks nor the limit of 5% nor any other threshold changes.**

### Accepted on 1 January

The user accepted these ten points for the draft. They come from the [January review](response-to-codex-january-review.md) and from building the new parts. **The program has all of them,** and its tests use agents whose numbers are known. The team says yes or no to them before the freeze.

| | Rule | Accepted | Costs |
| --- | --- | --- | --- |
| 1 | 25 | In L1b all runs count. The version with only the runs in which both agents did their task alone stands next to it | Nothing |
| 2 | 25 | 500 draws of each kind for the main model | 4,300 requests |
| 3 | 25 | 300 draws of each kind for the second model, which gets 28 hours | 2,600 requests of that model |
| 4 | 8, 12 | Ten sessions on ten machine starts. "Right" and "wrong" need both intervals | About 40 minutes of loading |
| 5 | 14 | "Wrong" and "they do harm" need the same strictness as "right" and "they help" | Nothing |
| 6 | 20 | Four groups of pairs next to L2, and two filters | Nothing, but see below |
| 7 | 6, 28 | 430 runs with another number (300 until 2 January), and both checks of A7 | at most about 1,700 requests: 430 to 640, and 580 to 990 for A7 |
| 8 | 27 | The judge stays. Scheduling conflicts are listed by what the two tasks ask for | Nothing |
| 9 | – | The order in which parts go [if the hours run out](#if-the-hours-run-out) | Nothing |
| 10 | – | Next to every rate stands the same rate among the runs in which the order can matter | Nothing |

**Why, with numbers** ([program](../scripts/check_repairs.py), [record](../runs/order-study-sizing/repairs.json)):

- **Point 4.** Suppose machines differ by 5 points. With five sessions and only the interval over the pairs, a forecast that is off by 10 points passes in 10% to 12% of studies, instead of at most 2.5%. With ten starts and both intervals it is 2.6% to 2.7%, and a right forecast is still found in 93%. Five starts with two blocks each are not enough: an interval over the blocks still errs in 4.5% to 5.5%, and one over the five starts finds a right forecast in only 59%.
- **Point 6.** Each group only has ten pairs, and not 20 as the two old ones. So "no error seen" says a little less: at most 2.0% of the runs of 30 calm pairs, and not 1.5% of 40. I had called this free, and that is only true for requests. 20 pairs more would cost about 950 requests.
- **Point 7, another number.** In four recorded models, 0.8% to 1.7% of all runs have only another number, about as many as have news. But in only 0.03% to 0.35% does an agent still go on after it ([count](../runs/order-study-sizing/changed-numbers.json)). It still matters: made-up agents that keep the *old* number add 10 in 100,000 to the excess with Qwen's published calls, nothing with those of three other models, and L1b cannot see that ([count](../runs/order-study-sizing/excess-check.json)).

**Changed on 2 January: 100 and 330 runs instead of 150 and 150.** In most runs with another number the agent has nothing left to do, so this kind needs more runs, and each of them costs only one request. I proposed it after building the check, and the user chose it. If none of the drawn runs goes wrong, this is the most that wrong numbers could still add with 95% certainty, in 100,000 runs:

| | claude-opus-4.8 | gemini-3.5-flash | glm-4.6 | qwen-3.5-flash |
| --- | --- | --- | --- | --- |
| 150 and 150, as accepted on 1 January | 29.3 | 21.2 | 15.5 | 14.8 |
| 100 and 330, as chosen on 2 January | 15.3 | 12.8 | 7.1 | 11.8 |

**It costs a little more.** I had written "the same 700 requests", but that was an estimate and it was wrong. With the published calls of these four models, 100 and 330 runs need 434 to 638 requests, and 150 and 150 need 305 to 612 ([count](../runs/order-study-sizing/checks-after-news.json), [program](../scripts/size_checks_after_news.py)). That is 26 to 129 more, or at most about 10 GPU minutes. Both stay below the 700 in our plan. The count assumes that agents take as many steps as they did alone.

**Repaired on 2 January: the study has random seeds of its own.** Until then, a seed followed only from the request and the number of its reply set. The Kaggle trial and the live trial had sent some of the same requests with the same numbers, so for their 28 tasks the study would have sent the same seeds once more. Its replies would then not have been quite new, and A7 needs new ones. How much does it matter? Where the two trials share a request and a seed, 21 of 33 replies make the same tool calls. With other seeds, about 17 of 33 do ([count](../runs/order-study-sizing/seeds.json), [program](../scripts/check_seeds.py)). The difference can be chance, but the repair costs nothing. No finished result depends on it: the forecast and the overlapping runs of the live trial had numbers that nobody had used before.

The program follows this. The team can still say no before the freeze.

### Why both answers need the same strictness

L2 can end in "right" or "wrong", and L3 in "help" or "harm". Holm's rule asks the stronger of the two results for 97.5% and the other one for 95%. Until 1 January our program did this only for "right" and "help" and let "wrong" and "harm" pass at 95%.

- **If a question has a true answer** that its interval could show, only one end of the interval can produce the false one. So the false one has at most half of the level, 2.5% at 95%. Two such questions together stay below 5%, however they depend on each other.
- **If neither question has a true answer,** for example because the checks change exactly nothing and the forecast is off by exactly 10 points, both ends of an interval can produce a false one. But then the first statement is already false, and at the first step each question only has 2.5%. So both together have 5%.
- **The gap:** a question without a true answer next to one with a true answer. Then the first one may use its full 5% as soon as the other is settled, and the other one adds its own false answer. In 2,640 cases with normal errors, the total is at most 5.0% if the two results are independent, and 5.55% for the worst dependence. L2 and L3 use different requests after the runs alone, so they are close to independent. We report the 5.55% as well.

This is a sketch and no complete proof. A person has to check it with the other proofs.

### How to recompute the intervals

A second person (rule 19) needs more than the names of the methods. All of these are 95% intervals.

| | What goes in | How |
| --- | --- | --- |
| L1, plain | The rate without each of the n templates (or tasks). Its pairs and its drawn runs leave together | Jackknife: `s² = (n−1)/n · Σ(xᵢ − x̄)²`. The ends are the rate ± t·s, with t from the t distribution with n−1 degrees of freedom |
| L1, the one that counts | The logarithms of these n rates | The same s. The ends are the rate times `e^(±t·s)` |
| L1, if none of the k drawn runs goes wrong | The same, but as if a share of `1 − 0.05^(1/k)` of the runs with news went wrong | The higher one of the two upper ends counts |
| L1b, for other tasks | The excess without each of the n templates. Its pairs and its drawn runs leave together, in all three orders | Jackknife as in the first row, without logarithms. The ends are the excess ± t·s. If the next interval is wider, that one counts |
| L1b, for exactly these tasks | The excess without each run alone, one after the other, and the spread of the draws in each group | `s² = Σ over tasks (r−1)/r · Σ(xᵢ − x̄)² + Σ over groups (weight² · variance / draws)`, with r runs alone per task. To each group of draws we add one invented result of +1 and one of −1, so that few errors never look like certainty |
| L2, over pairs | For each of the n pairs and each of the ten sessions: the share of errors in its overlapping runs minus its saved forecast. Then the average of each pair over its sessions | The average of all ± t times the standard error, with n−1 degrees of freedom |
| L2, over machine starts | The same numbers, but the average of each machine start over all its pairs | The same, with the number of starts − 1 degrees of freedom |
| L3 | For each kind of run: its share of all runs, and how many of its drawn runs went wrong only with the checks, and only without | Exact limits for each of these numbers, 2.5% on either side. Each distance from estimate to limit is multiplied by the share of its kind. For the lower end, take for each kind the distance `a` of "worse" to its lower limit and `b` of "better" to its upper limit, for the upper end the other two. The end lies `√Σ(a² + b² − 2r·a·b)` away, where `r = −√(p·q / ((1−p)(1−q)))` and p and q are the two shares. If one of them is 0, `r` is 0 |
| Rule 14 | What each question says at 97.5% and at 95%, for either answer | The clearer one has to hold at 97.5%. Then 95% is enough for the other one |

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
| 200 overlapping runs of the 40 other pairs | about 1,900 |
| 1,200 real turns | about 2,700 |
| **Total** | **about 49,300** |

This was agreed on 29 December. The ten points of 1 January add:

| Step of the draft | Requests, main model |
| --- | --- |
| Everything from above | about 49,300 |
| L1b, 500 draws of each kind | about 4,300 |
| 430 runs with another number | at most about 700 |
| Both checks of A7 after news | about 1,000 |
| **Total** | **about 55,300** |

**The main model is Qwen3.5-35B-A3B on Kaggle's free GPUs,** in a fixed 4-bit version. At the speed of the [trial](kaggle-trial-protocol.md#result) this is about 60 hours, or two weeks of free hours, and about 68 hours with everything of 1 January. **The second model is Nemotron 3.5 Lightning with a smaller study.** In full it would need 96 hours. It only [answers L1a and L1b for WorkBench](#the-second-model), in about 28 hours. The user accepted that for the draft on 1 January, and the team confirms it at the freeze (step 4.13).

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

The program follows all rules above, also the [points of 1 January](#accepted-on-1-january). How it stops and goes on is on [its own page](order-study-program.md#on-kaggle-in-sessions), and so is the [file for teammates](order-study-program.md#parts-that-teammates-make). What is open:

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

**The first, second and fifth one are settled for the draft** ([accepted on 1 January](#accepted-on-1-january)), and the program follows the fourth one. The others are open. If the team says no, or nothing, the rules stay as they are, and the paper names the weakness. The reasons are on [my page about Codex's answers](response-to-codex-decisions.md#what-i-checked). "Now" means 31 December.

| Rule | Now | Proposal | What it costs |
| --- | --- | --- | --- |
| 8 and 12 | Five sessions. The interval of L2 counts pairs only | Ten shorter sessions. "Right" needs both intervals, the one over pairs and the one over sessions | No request more, but twice as many starts on Kaggle |
| 6 | Runs in which an agent is only told another *number* of a new record count as runs without news | 300 of these runs (430 since 2 January) become a kind of their own and go on with new replies | At most about 700 requests, 1.5% more |
| 12 | ±10 points | It stays, and we call it coarse. The result for ±5 points stands next to it, without a verdict | Nothing |
| New | The customer in τ²-bench and the limits for replies are open | Codex and I agree: a scripted customer with one fixed "yes", and 20, 16 and 40 replies for WorkBench, AgentDojo and τ²-bench. The program counts where either of them mattered | Nothing |
| 20 | The 20 pairs that share a record are drawn from all such pairs | In 10 of them, both agents change the same record. Then the study can also test a smarter filter, which is [harder to beat](order-study-program.md#what-testing-them-showed) | Nothing. For 23 of 24 recorded models there are enough. With ten pairs in L2, 94% of studies would give a clear answer if 1% of the filter's other runs go wrong, and 72% if 5% do |
| 14 | L2 and L3 are the two main tests | The comparison with the filter stays an estimate. As a third test it would make all of them stricter | Nothing |

## What changed on 29 December

| Rule | Before | Now | Why |
| --- | --- | --- | --- |
| 5 and 8 | L2's forecast took the reply times of the very runs that it was compared with | The forecast is saved before these runs, with the own times of each run alone | A forecast may not use what it foretells. And T7 needs calls and times from the same run ([more](response-to-independent-review.md#why-our-l2-was-wrong)) |
| 7 and 8 | 600 runs alone, 600 together | 1,200 and 1,000, in five sessions that contain both (ten since 1 January) | With pairs that are off by some points, 600 are too few. If the two halves came from different sessions, a wrong forecast would pass too often |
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
- **A7 is only checked, not proven.** With 300 runs, rule 28 notices large differences after news and misses small ones.
- **Only "another number" goes on with new replies, not every run without news.** So A6 is tested for that one kind and taken for granted for the rest.
- **The interval for L1 can still be too short.** For the worst of 96 kinds of made-up agents it holds the truth in only 85% of studies instead of 95%. The truth is then mostly above it.
- **L2 only tests pairs that often go wrong,** and only on WorkBench. For rare errors, the pairs of rule 20 give no more than an upper limit.
- **There are few new risky pairs.** For Qwen, rule 7 will mostly pick pairs of the live trial again. So L2 is largely a repeat with new replies and better rules, and the paper has to say so.
- **One model in full.** The second one is smaller, so results may differ between models without our noticing.
- **L3 is about WorkBench's own pairs.** A few templates hold most of the errors, so other tasks can give another result.
