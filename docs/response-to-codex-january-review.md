# Response to Codex's January review

**1 January 2027 · step 4.16 · by Claude Code (Claude Opus 5.6), for the team and the supervisor.** This page answers the [January decision memo](codex-january-review.md), the [proof review](codex-january-proofs.md) and the [timing page](live-trial-recount-timing.md), all at commit `9804830`. It is a recommendation. Nothing here is decided, no rule or program was changed, no model was asked, and no human check is done.

> **Do not give this page to the two readers of the 20 cases, or to the person who recounts the trial, before they have locked their answers.** It says nothing about single cases, but it repeats results of the trial.

How sure each statement is: **counted** means that I ran it again with my own script, **proved** that the argument is on this page, **read** that the text was opened today, for most papers by a helper that reported back, and **judgement** is an opinion.

## 1 Verdict

**Revise, then continue, and do not freeze on 17 January.** The measurement is worth a paper, but its main number, "damage", also counts slips that an agent would make just as often if the tasks ran one after the other. So the study needs a second main number: how much more often overlapping goes wrong than working in turn. Codex is right on most points, too strict on T10, and too generous to the recount page. As planned today I would not expect ICSE to accept it; with the comparison in turn, a checked judge and a second model it has a fair chance.

## 2 Where I was wrong

| What I said | What is true | Consequence |
| --- | --- | --- |
| The filter comparison is "kind to the filter", because L2 takes the pairs with the highest forecast ([response](response-to-codex-decisions.md), [code](../scripts/study_together.py#L680)) | False in general, and also in practice. No task may repeat and only two pairs may be of one kind, so L2's pairs do not always have the higher average. In 4 of 10 recorded models it is lower, for example 31% against 34% | Delete the sentence. New design in [section 7](#7-the-comparison-with-a-filter) |
| L1 says how much damage overlapping *causes* | It does not. See [section 5.4](#54-the-main-problem-damage-is-not-the-overlaps-fault) | One more main number |
| "Only L2 tests A7" ([theory](order-theory.md#t10-ask-the-model-only-from-the-first-news-on)) | L2 tests runs *without* news. T10 is about what comes *after* news, and nothing tests that | A cheap check, [section 5.3](#53-t10-the-joint-statement-is-true) |
| "But then nobody has finished yet" ([line 72](order-theory.md#L72)) | One agent may have finished | Wording |

## 3 Codex's points, one by one

| # | Codex says | My finding | Evidence |
| --- | --- | --- | --- |
| 1 | L2 is about silent errors, L1 and L3 about strict damage | **Correct** | [`count`](../scripts/study_together.py#L487) counts only runs without news |
| 2 | P(D) = f·d + w·c_D | **Correct, already in the code** | [`with_live_part`](../scripts/study_after_news.py#L485). Counted: exact in 300 of 300 random small worlds |
| 3 | Silent errors are no lower limit for damage | **Correct, open in one place** | Row B of [made-up-results.md](made-up-results.md#what-the-paper-could-say) still says "lower limit". In 295 of my 300 worlds, damage was rarer than silent errors |
| 4 | T7 needs a statement about the *first* news, with one clock | **Correct, open** | T5 speaks only of complete orders. The missing lemma is in [section 5.1](#51-t5-and-the-missing-lemma) |
| 5 | An average over successful runs only needs its own argument | **Correct, now closed** | Proof in [section 5.2](#52-t7-with-successful-runs-only). Counted: exact in 40 of 40 worlds |
| 6 | Narrow T10 to one run at a time | **Partially correct** | The joint statement is true if all versions of a run share one table of replies, and our program does that |
| 7 | Ten sessions without other changes: 400 control runs, about 1,900 more requests | **Correct** | Counted for 8 to 20 pairs, [section 6](#6-ten-sessions). With 19 pairs it is worse than Codex says: 54,800 requests |
| 8 | 100 overlapping, 120 single and 20 control runs per session work for 8 to 20 pairs | **Correct** | Counted. No session and pair differs by more than one run |
| 9 | A wrong forecast passes in 1.89%, 3.80% or 21.62% of studies | **Correct arithmetic, extreme example** | Reproduced to the digit. The 21.62% need a shift of 5 points that all ten sessions share |
| 10 | Both intervals have to fit | **Partially correct** | Sensible and careful, but not exactly the interval of either claim, [section 6](#which-interval) |
| 11 | ±10 for the average, ±5 next to it | **Correct** | With both intervals, ±5 would succeed in only about a third of studies, even with a perfect forecast |
| 12 | The table can print "wrong" without the correction for two tests | **Correct, open** | [`forecast_is`](../scripts/result_tables.py#L78) |
| 13 | The filter comparison can favour either side | **Correct in principle, small in practice** | At most 0.6 points off in the recorded models. The real loss is precision |
| 14 | Drawing without repeating a task changes the chances | **Correct** | 10 to 32% of the filter's pairs without a foretold error can never be drawn, because L2 has used their tasks |
| 15 | Compare the union of two equally long lists | **Partially correct** | Fair, but it answers only for these two lists. A draw with known chances answers for every filter |
| 16 | 300 runs with changed numbers do not prove A6 | **Correct** | They only show what follows if A6 fails |
| 17 | The control of rule 3 may clash with changed numbers | **Still uncertain** | I did not test it. Settle it before the freeze |
| 18 | The timing page is enough for a programmer | **Incorrect** | Four definitions are missing, [section 10](#10-what-people-still-have-to-do) |
| 19 | Measurement alone is "potentially" enough | **Partially correct** | Only with the comparison in turn, rates among pairs that meet, and a second model |
| 20 | The recount has two dates | **Correct** | 10 January in one document, 14 to 16 January in the other |

**What neither of us had seen**

1. Damage counts slips that are not the overlap's fault ([5.4](#54-the-main-problem-damage-is-not-the-overlaps-fault)).
2. An agent that goes on after news waits longer than a live one, because the server has to read its prompt again ([5.3](#53-t10-the-joint-statement-is-true)).
3. The filter comparison counts only silent errors. Damage after news counts for neither side.
4. [CreditBench](https://arxiv.org/abs/2612.35807) (21 December 2026) repeats the stored beginning of a run and lets the model go on live, 41,760 times. It is not in our [related work](related-work.md).
5. The design cannot show how exact the forecast is for *single* pairs ([section 6](#single-pairs)).

## 4 Is it new enough?

### The question about ICSE

> If TMerge already repeats stored replies, Snowboard already uses runs alone to choose concurrent tests, and optimistic concurrency control already gives the cure, why publish?

Because none of them says **how often ordinary agents harm each other, how much of it could be known beforehand, and whether the cure is worth its price.** TMerge prevents conflicts and gives no rate over all pairs. CoAgent uses 15 pairs that were made to conflict. Snowboard finds bugs and gives no chances. Classical concurrency control restarts the same program, but a refused agent decides anew, so what the cure costs is an open empirical question. This is a reason only if the measurement is sound and the answer is useful. The method alone is not enough for ICSE.

**The strongest contribution, in one sentence:** *For ordinary tasks of a public benchmark, we measure how much more often tool-using agents leave wrong records when they overlap than when they work in turn, which part of this can be known from runs alone, and what simple write checks prevent and cost.*

### The closest work

| Work | What it establishes | What is left for us | Does the difference matter? |
| --- | --- | --- | --- |
| [TMerge](https://arxiv.org/abs/2612.14219) (9 December 2026), read | Keeps a stored reply while the request is identical, asks anew from the first difference. Proves serialisability. 40 groups of tasks, most of them drawn at random. In 62% of its WorkBench runs a request of the later task changed | No rate over all pairs, no forecast from runs alone, no split into silent and after news. It says informally that reusing replies can change the chances, and proves nothing about them | **Yes** for the measurement, **little** for the replay |
| [CoAgent](https://arxiv.org/abs/2606.15376) (version of 15 December 2026), read in part | Repairs conflicts while agents work. Without control, 44 to 100% of runs failed. After a visible change the model corrected itself in 89% of the runs of one kind | 15 pairs made to conflict, tasks counted as right if they match some serial order. No ordinary rate, no needless refusals measured | **Yes.** But its 89% already hints at our result after news |
| [Khan](https://arxiv.org/abs/2606.17182) (June 2026), read in part | Machine-checked detectors for four anomalies. The author calls its live rates a sensitivity check and not a prevalence | Prevalence, forecast | Yes |
| [Snowboard](https://doi.org/10.1145/3477132.3483549) (SOSP 2021), evaluation read | Runs kernel tests alone, pairs those that touch the same memory. **36% of its predictions came true** (§5.3.2). Compares its strategies at equal computing time | It gives no chance per pair. Its programs do the same again, ours do not | **Some.** It sets the standard for our filter comparison |
| [ACIDRain](https://doi.org/10.1145/3035918.3064037) (SIGMOD 2017), read in part | Finds possible anomalies in one trace of normal use, then confirms them by hand. Four could not be triggered | Says what is possible, not how often | Some |
| [CreditBench](https://arxiv.org/abs/2612.35807), read in part, [Causal Agent Replay](https://arxiv.org/abs/2606.08275), read | Repeat the beginning, draw the rest live, average. 97% of the repeats matched exactly | No concurrency, no proof | **Little** for T10 as a method. We must cite both |
| [Chronicle](https://arxiv.org/abs/2609.20625), read, [DIVERT](https://arxiv.org/abs/2604.21480), read in part | Go on from a stored point | No concurrency, no estimator | Little |
| [Anomalies at the agent-tool boundary](https://arxiv.org/abs/2609.15397), read in part | Eight kinds of anomalies. One is two agents publishing conflicting changes | No rates, no agents were run | Yes |
| Predictive race detection, [S-Bus](https://arxiv.org/abs/2605.17076), [optimistic concurrency control](https://doi.org/10.1145/319566.319567), not opened again today | See [related-work.md](related-work.md) | – | The principle of forecast and cure is theirs |

Four searches today found no paper that forecasts errors of overlapping agents from runs alone, and none that gives a rate over all pairs of ordinary tasks. That is no proof that there is none.

### Which paper?

| | Paper | New | Matters | Feasible | Evidence today |
| --- | --- | --- | --- | --- | --- |
| **1** | **A with D: measurement and the price of write checks** | Medium to high | High | High | Medium. Silent errors for 24 models, live only pilots |
| 2 | D alone: checks in the tools | Medium | High | Medium | Weak. Needs more than one benchmark |
| 3 | B: test selection from runs alone | Medium | Medium | High | Medium. One trial, no verdict |
| 4 | C: estimates by going on from stored runs | Low to medium | Medium | High | Good in theory, but crowded since December |
| 5 | E: DPOR and proofs | Low | Low here | High | Good. It belongs into an appendix or another paper |

**My own proposal (F) is a sharper A.** Build it around one question: *what can runs alone know, and what can they not?* Silent errors can be known beforehand. What an agent does with news cannot. What is left is ordinary slips. These three parts add up to the whole, so one figure can carry the paper.

**Is any of them strong enough for ICSE today? No.** What would change that: the comparison in turn, a judge checked by people, a second model for WorkBench, and rates for pairs that really meet.

### The three objections most likely to sink it

1. **"One in ten thousand random pairs. Who cares?"** Random pairs of unrelated tasks say little about real use. Give the rate also among pairs that share a record, and show how it grows with that share.
2. **"Your damage is model noise."** See [5.4](#54-the-main-problem-damage-is-not-the-overlaps-fault). Today we have no answer.
3. **"TMerge, Snowboard and CoAgent did the parts, and you add one small model on one benchmark."** The answer is a second model and an honest first page.

## 5 The mathematics

**What can be defended now:** literal T5 for complete orders, T7 with the lemma below, T10 in the joint form below, and both formulas. **What needs repair:** four sentences and one new number. No proof breaks.

### 5.1 T5 and the missing lemma

- **A1 and A2 are enough.** That agent *i* can act next need not be assumed: the order lists its j-th call, so it has not ended. Agents without calls and calls sent together change nothing, if "what the agent has been told" includes calls that are still waiting. *Assumption to write down.*
- **A changed number** causes another request whenever the model still reads it. Our program sends every tool reply back to the model, so that is nearly always. The exception is a run that has used up its replies. *Wording.*

**Lemma (first news).** *Fix the replies and times of both agents and one rule for who acts next. Then the real run and the replay of the two runs alone make the same calls at the same times, up to and including the first call whose reply differs from the run alone. So either both have news, at the same call, or neither has.*

*Proof.* Suppose that all calls so far agree and nobody has news. Then the records are the same, and each agent has been told what it was told alone. So its next call and the time of that call are those of its run alone. The rule picks the same agent, also in a tie. By A1 the call gets the same reply in both. If this reply differs from the run alone, it does so in both. If not, go on. ∎

### 5.2 T7 with successful runs only

**Statement.** *Let `n` independent runs per task be given, and count only those that did their task. If each of two tasks has at least one, the average over all combinations of these runs is exactly right on average for the chance of an error, given that both runs do their task.*

*Proof.* Given which runs succeeded, the successful ones are independent draws from the runs that succeed, and those of the two tasks are independent of each other. So every combination has the right average, and so has their mean. ∎

- **What stays selected** is the *list of pairs*. Tasks that never succeeded are missing. L1 has to name this population.
- **Combinations are not independent runs.** In the trial, 25 combinations were worth 4 to 10 independent runs for each pair (counted).
- **The best pairs look too good** if the same runs choose and judge them. Rule 8 already takes fresh runs for this.
- **The example with 5 and 10:** say that each job is to *add* five. Codex is right.

### 5.3 T10: the joint statement is true

Codex wants T10 only for one run at a time, because damage compares an overlap with both turns. The comparison needs more, but the proof gives more:

**T10, joint form.** *Imagine a table with one independent draw (reply and time) for each agent and each history it could have. Both turns, the overlap and the run with checks are all read from this table. Take the two runs alone, keep their entries, and draw all others anew. Then the whole new table has the same distribution as the old one. So everything read from it has too, also statements about several of these runs at once.*

*Proof.* The entries on the path of a run alone are found one after the other, and each depends only on earlier ones. So whether an entry lies on the path says nothing about entries that do not. Given the path, the others are still independent draws, and new draws replace them without a change in distribution. ∎

- **Counted:** damage, which compares three runs, came out exactly equal in 300 of 300 random worlds.
- **The program does this.** [`OwnReplies`](../scripts/study_after_news.py#L319) stores one reply per full history. A history grows with every reply, so no request comes twice by accident.
- **Two repeats** from the same run alone are still not independent. The page says so already.

**The real threats are in the machine, not in the proof.**

1. **Reading again.** In the live trial, 98% of what the model read was still in memory. An agent that goes on after news starts without this memory, so its first reply takes about 1.5 to 5 seconds longer. That breaks A7 for times. *Remedy at no cost:* count only the writing time that the server reports, or read the prompt once before the clock starts. *Size:* one second more per reply moved the trial's forecast by 0.9 points on average, and single pairs by −3 to +9.
2. **No live test covers T10 after news.** *Remedy:* L2's 1,000 overlapping runs should include about 400 with news, if it is as in the trial. Let 300 stored runs of the same pairs go on, and compare how often both kinds go wrong. That costs about 1,000 requests.
3. **The checks take no time** in our model. Report the result also with half a second per check.

### 5.4 The main problem: damage is not the overlap's fault

**Example.** Agent B looks twice and then writes. It slips in one of ten runs, whatever it was told. Agent A changes the record between the two looks. Counted exactly:

| | |
| --- | --- |
| Wrong when they overlap | 10% |
| Wrong when they work in turn | 10% |
| **Caused by the overlap** | **0%** |
| **Damage by our definition** | **8.1%** |

The slip after the changed look is another draw than the slip in a turn. So the overlap is wrong while both turns happen to be right.

- **This is no rare corner.** I counted 12 of the 24 recorded models. At least 99.8% of the news of overlapping agents falls in pairs whose later agent *also* sees a change in one of the two turns. In every one of these models news is even more frequent in turn: 0.3 to 1.1 of 100 runs, against 0.2 to 0.9 when overlapping. So news is nothing special about overlap.
- **Damage also depends on something nobody can see:** whether the same agent would slip in both versions. Two studies with the same rates can have different damage. The difference between the two rates does not depend on it.
- **Does the design estimate what the paper wants to claim?** For "final records that neither turn would have left, with these replies": yes. For "damage caused by overlapping": **no.**

**Remedy.** Also measure how often work **in turn** ends wrong, over the same pairs, and report

> excess = chance of a wrong end when overlapping − chance of a wrong end in turn

It costs little, because the same trick works. Turns without news are known from the runs alone, and only turns with news ask the model. (Counted: exact in 400 of 400 cases.) So draw 1,000 WorkBench turns with news and let the second agent go on: **about 2,300 requests.** The excess can be negative. In 53 of 200 random worlds, overlapping was the *safer* way to work.

**How exact it gets,** with 1,000 draws on either side: about ±15 in 100,000 runs if 10% of the overlapping and 5% of the turn runs with news go wrong, and ±7 if it is 2% and 1%. The invented main result is 15 in 100,000. **So a small excess may stay open, and the paper has to say that before the runs.**

## 6 Ten sessions

**Requests for each number of pairs** (counted with [`in_sessions`](../scripts/study_together.py#L132) and the [cost table](order-study-rules-draft.md#what-it-costs)):

| Pairs | Now, 5 sessions | 10 sessions, nothing else changed | 10 sessions, balanced |
| --- | --- | --- | --- |
| 8 | 49,300 | 52,147 | 49,300 |
| 9 | 50,058 | 52,385 | 49,300 |
| 10 | 49,300 | 51,200 | 49,300 |
| 11 | 49,798 | 53,000 | 49,300 |
| 12 | 49,490 | 51,960 | 49,300 |
| 13 | 50,388 | 52,288 | 49,300 |
| 14 | 50,200 | 53,757 | 49,300 |
| 15 | 49,775 | 51,675 | 49,300 |
| 16 | 50,247 | 52,907 | 49,300 |
| 17 | 50,623 | 52,523 | 49,300 |
| 18 | 50,485 | 53,660 | 49,300 |
| 19 | 50,648 | 54,797 | 49,300 |
| 20 | 49,300 | 51,200 | 49,300 |

**Codex's balanced plan works.** Every session has 100 overlapping, 120 single and 20 control runs, and every control pair gets five. It needs these changes in the program:

- The number of a run no longer tells its session ([line 720](../scripts/study_together.py#L720) divides). Write the session into the plan and the log.
- Today the observed rate pools all runs, while the forecast averages the sessions ([`with_the_saved_forecast`](../scripts/study_together.py#L716)). With unequal counts these are two different averages. Build one table of gaps, session by pair, and give each cell the same weight.
- The check of [teammates' parts](../scripts/kaggle_parts.py#L249) assumes equal counts too.

### Which interval?

I repeated Codex's simulation and then wrote my own, with the runs alone of the trial's ten pairs. Each cell shows how often a **right** forecast passes, and how often one that is **off by exactly 10 points** passes. The second number should be at most 2.5%. 20,000 studies per cell, 10 pairs, ±10 points:

| Condition | Pairs only | Sessions only | Both have to fit | Two-way formula |
| --- | --- | --- | --- | --- |
| Nothing differs | 99 / 2.4 | 100 / 2.4 | 99 / 1.0 | 99 / 0.6 |
| Single pairs off by 10, claim about *these* pairs | 73 / 0.1 | 100 / 2.7 | 73 / 0.1 | 69 / 0.1 |
| Single pairs off by 10, claim about *all such* pairs | 52 / 2.6 | 92 / **14.1** | 52 / 2.5 | 48 / 2.2 |
| Sessions differ by 5 points | 98 / **7.2** | 94 / 2.9 | 93 / 2.1 | 91 / 1.4 |
| Two sessions share a machine that shifts by 5 | 96 / **10.3** | 90 / **5.4** | 89 / **4.3** | 86 / 3.2 |
| All ten share one shift of 1 point | 99 / 4.2 | 99 / 4.2 | 99 / 2.2 | 98 / 1.4 |
| All ten share one shift of 5 points | 76 / **22.7** | 77 / **22.8** | 73 / **19.8** | 69 / **18.0** |
| Two of ten sessions lost, the others differ by 2 points | 98 / 3.4 | 96 / 2.9 | 95 / 1.4 | 92 / 0.7 |
| Four of ten sessions lost, the others differ by 2 points | 93 / 3.3 | 83 / 2.5 | 80 / 1.0 | 70 / 0.4 |

**What follows**

- **Take "both have to fit".** For the average of the chosen pairs the sessions alone would be enough, and the pairs only cost power. But that power is lost exactly when single pairs are far off and cancel out, and then we should not say "right".
- **No formula helps against one shift that all sessions share.** Restarting a server proves nothing. Use at least five different machine sessions, note the machine, and limit the claim to this setup.
- **How large could a shift be?** I changed the trial's stored times. A machine that is 30% slower in everything changes nothing, because the order stays the same. 30% slower or faster writing moves the average by at most 0.5 points. So 5 points looks extreme for *speed*. Other causes I cannot exclude.
- **At least eight complete sessions.** With fewer, give the estimate and no verdict.
- **With the stricter level for two tests** (97.5%), a right forecast still passes in 97% of studies with 10 pairs and 98% with 20.

### ±10 and ±5

- **Codex's numbers are right.** To see an error with 95% chance, a tester needs 15, 9, 8 and 7 runs at 19, 29, 34 and 39%.
- **The margin is only safe for forecasts around 30% and more.** If the forecast is 10 points too high, the planned runs find the error with 87% instead of 95% at 30%, with 77% at 20%, and with 62% at 15%.
- **±5 with today's runs:** a perfect forecast passes in 33 to 36% of studies, and in about 15% at the stricter level for two tests. Twice the runs give 84 to 87%, but only if the forecast is right for every single pair. My earlier 72 pairs stay about right for a claim about all such pairs (86%). So ±5 can be shown, but not promised.
- **±10 points stays the main margin** because it still changes the number of runs only by a few, not because it is easier to reach. Add a number that testers can use: *with the runs planned from the forecast, in how many pairs would an error have been seen?* In the trial, six of nine pairs reach at least 96%, one 58%, and two showed no error at all in 24 runs.

### Single pairs

With chance taken out, a forecast that is off by 5 points in every pair would look like 0 to 8 or 9 points. We could show "less than 10 points" in 64 to 79% of such studies and "more than 5" almost never. **So say that the average was tested and single pairs were not.**

## 7 The comparison with a filter

**Smallest counterexample.** The filter keeps three pairs. Two have a foretold error: `a` (forecast 50%, really 10%) and `b` (forecast 10%, really 50%). The third never goes wrong. L2 takes `a`. Our estimate says that the forecast finds 3 points more errors per run. In truth it finds 10 points *fewer*. In general the estimate is off by `w·(mean of all foretold pairs − mean of L2's pairs)`, where `w` is the share of foretold pairs in the filter.

**How bad is it for us?** I used the recorded models as stand-ins and made up four truths, one with forecasts that are far too high.

| Design, 200 control runs | Off by | 95% interval holds the truth in | Half width |
| --- | --- | --- | --- |
| A. Now | up to 0.6 points | 89 to 100% | 2.9 to 7.9 points |
| **E. Drawn by group, with known chances** | up to 0.4 points | 89 to 99% | 2.7 to 5.6 points |

If the forecast is right, E halves the interval, from 6.9 to 3.4 points. Its interval still has to be widened a little, because it held the truth too rarely in some models.

- **B, Codex's union of lists,** is fair and simple, but says nothing about a third filter.
- **C, groups with weights,** is the core of my E.
- **D, limits from 0 to u,** needs no assumption but is wide. Keep it as a check.

**My recommendation (E).** The same 40 pairs and 200 runs, but ten pairs from each of four groups: foretold but not in L2, both write the same record, one writes what the other touches, only news. Draw each group at random and allow tasks to repeat. Give every group its weight. Count **all** errors, also those after news. Then compare any filter at the same number of runs. *Price:* only ten instead of twenty pairs with news alone. If none of them goes wrong, up to 26% of such pairs could still have an error in five runs, instead of 14%.

**Which method finds more failing pairs with the same 200 runs?** 20 pairs with 10 runs each, recorded models, *if the forecast is right* / *if no pair really exceeds 15%*:

| Choice | Different failing pairs, ten newer models | GPT-3.5 and GPT-4 Turbo |
| --- | --- | --- |
| Forecast | 8 to 20 / 6 to 16 | 2.7 to 3.5 / 2.4 to 3.2 |
| Both change exactly the same records | 3 to 7 / 3 to 5 | 1.9 to 3.5 / 1.6 to 3.2 |
| Both change the same record | 2 to 4 / 2 to 3 | 2.7 to 3.5 / 2.4 to 3.2 |
| One changes what the other touches | about 1 / 0.5 to 1 | 0.8 to 2.1 / 0.7 to 1.9 |
| Any pair | almost 0 | almost 0 |

This is a calculation and no result: it lets the forecast judge itself. All these filters need the runs alone too, so their cost is the same. Only a random choice saves it. For the two old models a simple filter **ties**, so a tie is possible.

**If the simple filter ties:** "our forecast chooses better tests" is gone. What stays is the rate, the split into three parts, the price of the checks, and the forecast of *how often*, which no filter gives. That is enough for a paper only with the comparison in turn and a second model.

## 8 The six proposals

| | My view before | Codex | My view now | Strongest argument against | What it costs | What would change my mind |
| --- | --- | --- | --- | --- | --- | --- |
| **1. Ten sessions, two intervals** | Yes | Yes, conditional | **Yes, with the balanced plan,** at least five machine sessions, at least eight complete | It costs power, and one shared shift stays invisible | 0 requests. New plan, log and merge code | If sessions need more start-up time than Kaggle leaves |
| **2. 300 runs with changed numbers** | Yes | Yes | **Yes, as a group of its own.** It shows what follows, not that A6 holds. A run belongs to it if its *first* difference is only a number. Later real news stays in this group, so nothing counts twice | A small group, perhaps without any damage | 700 requests, 0.9 hours | If the group is below 1% of all news |
| **3. ±10, with ±5 next to it** | Yes | Yes | **Yes, for the average of the chosen pairs only.** Add the tester's number from [section 6](#10-and-5) | ±10 is coarse for rare errors | 0 | If the average forecast is below 15% |
| **4. Scripted customer, 20, 16 and 40 replies** | Yes | Yes | **Yes.** Call it an adaptation of τ²-bench | A scripted customer never objects | 0 | If more than 5% of the runs hit the limit |
| **5. A harder filter** | Yes, 10/10/20 | Yes, conditional | **Changed:** four groups of ten, drawn with known chances | Fewer pairs with news alone | 0 | If a group has fewer than five pairs. Then its runs go to the next group |
| **6. Only L2 and L3 are tests** | Yes | Yes | **Yes, with one repair** below | The most important number, L1, has no test | 0 | – |

**The repair for number 6.** Four answers have to look different: *right*, *outside the margin*, *cannot tell*, *not tested*. The first two claims cannot both be false alarms, because the true gap is either inside or outside the margin. So one interval at the level that Holm gives L2 may decide both. Today only "right" uses that level, and "wrong" does not. L1 and the excess get intervals and no verdict.

## 9 What each outcome would mean

All seven outcomes are [invented](made-up-results.md). "Further test" always means a new study with rules of its own.

| | It shows | It does not show | Strongest honest claim | Kind of failure | ICSE? | Next |
| --- | --- | --- | --- | --- | --- | --- |
| **A** | The average forecast is within ±10, and the checks reduce damage | That the forecast finds *pairs* better than a filter, or anything about other models | "The risk can be estimated without letting agents overlap, and two checks prevent about a quarter of the damage" | None | Yes, with the second model | Second benchmark |
| **B** | Much damage after agents saw the change | That overlapping *caused* it, without the excess | "Showing the change is not enough" | None. It limits what runs alone can tell | **Yes, perhaps the best one** | Why agents ignore news |
| **C** | The average is right, single pairs are not | Any use for choosing pairs | "Runs alone tell how often, not where" | Of the forecast as a tool | Yes, as a measurement | None needed |
| **D** | The rate, with its interval | That the forecast is right *or* wrong | "We measured, and two questions stay open" | Too little data | Only with a strong excess | New pairs, new rules |
| **E** | Agents that overlap behave otherwise than alone | Why | "Runs alone underestimate the risk in this setup" | Of an assumption (A5 or A7) | Yes, if the cause is found | Same pairs, other load |
| **F** | How much the checks prevent and how much they cause | That they are harmless, or useless | "The net effect is open. Here are both sides" | Too little data | Weak | Checks that also show the change |
| **G** | Few pairs are at risk | That overlapping is safe | "Below one in 9,000 in this benchmark" | The test never took place | **No** | A workload in which tasks meet |

**Avoid in every case:** "safe", "proves", "agents in general", "caused by the overlap" without the excess, and "20 times better" for a filter.

**Report for the checks, always side by side:** damage prevented, new damage, refusals that were not needed, extra replies, all per 100,000 runs *and* per 100 runs that meet. The checks are worthwhile if damage prevented × its cost is larger than new damage × its cost + extra replies × their price. Leave the costs to the reader and show the break-even point. If the interval of the net effect contains zero, give no "replies per prevented damage".

## 10 What people still have to do

None of these is done.

| Who | What | Can it start? |
| --- | --- | --- |
| Two readers who have not seen our labels | The 20 cases, each alone | Yes |
| One person | T5, T7 and T10, with the text closed | Yes, best after the four sentences are repaired |
| One programmer | The recount of the trial | **Not yet**, see below |
| Supervisor | The use case, ±10, and what we claim if a test fails | Yes |
| Team | The six proposals and the seven outcomes | Yes |

**The timing page is right in what it says, but a programmer cannot finish with it.** I compared it with [the code](../scripts/study_together.py#L380). Missing:

1. **What counts as wrong.** The trial's rules say when a run counts as "no error", but not how to judge the final records, nor that a result which a turn explains is no error.
2. **What counts as news** if only the number of a new record differs.
3. **The interval.** Which formula, and over what. The rules define it under "What we will say", exactly where the page tells the programmer to stop reading.
4. **Versions and files:** the commit of WorkBench and the fingerprints of the two log files. Today these stand in the report that must stay closed.

*Remedy:* add these four definitions, but no result. I can write that text without giving away an answer.

### The 20 cases

This is about the method only. I have not opened the cases, the labels or any answer.

- **Three things must stay apart:** (a) would both users accept the final records, (b) could a turn have left them, (c) how bad is it. Our program keeps (a) and (b) apart. The theory only treats (b). **Nothing in the main study's program measures (c),** so "harm" may not appear in the paper as a result. "Damage" means (a) and (b) together.
- **What 20 cases can show.** If the judge errs in 1, 5, 10 or 20% of the cases, "stop at two" stops us with a chance of 2, 26, 61 and 93%. If nothing is wrong in 20, the error can still be 14%. So the rule finds a bad judge and cannot certify a good one.
- **They were drawn by kind,** from the pilots' risky pairs and other models. They test the judge's logic, not its error rate in the main study.
- **Why that matters:** agents get news in 0.55% of the runs. If the judge wrongly calls 5% of these wrong, that alone gives 27 in 100,000, more than the whole invented result of 15.

**Procedure I recommend**

1. Both readers answer (a) and (c) alone, with "the task does not say" as an allowed answer. The program answers (b).
2. Lock both forms. Then report how often they agree, separately for "right" and for "wrong", and kappa with its interval as a description only.
3. A third person decides where they differ. A case that the *task* leaves open is no fault of the judge. Count it separately.
4. **Stop** if the judge is clearly wrong once *and the cause can occur again*, or if two or more cases stay disputed. Repair the judge, then draw 20 **new** cases. Never judge a repaired judge by the old ones.
5. **In the main study,** people read runs after news, overlapping and in turn, without being told which: up to 60 that the judge calls wrong, and 60 random ones that it calls right. The rate is corrected with what they find. This is worth more than any number of pilot cases.

**Withdraw until then:** every sentence that calls the judge validated, and "harm" as a measured result.

## 11 The design I recommend

| | |
| --- | --- |
| **Questions** | 1. How much more often do overlapping agents leave wrong records than agents in turn? 2. Which part can runs alone tell? 3. What do two write checks prevent and cost? |
| **Numbers and what they are divided by** | L1a: damage. L1b: the excess. Both per run of two tasks that the model does alone, and per run of a pair that shares a record. L2: gap between seen and foretold silent errors, average of the chosen pairs. L3: damage with checks − damage without, over the same runs as L1a |
| **Tasks** | WorkBench in full. The five others as they are planned, reported one by one and never pooled |
| **Forecast** | Three runs alone choose the pairs, fresh runs alone judge them. The forecast is saved before a session's agents overlap |
| **Live test** | 10 sessions, 8 to 20 pairs, 1,000 overlapping runs, 40 control pairs in four groups with 5 runs each |
| **Compared with** | Three filters at the same number of runs, one guess for all pairs, work in turn |
| **Checks** | Same draws with and without checks. Four numbers side by side |
| **Statistics** | L1: jackknife over templates. L2: ±10, both intervals. L3: as in the draft. Holm over L2 and L3 only, a missing test counts as 1 |
| **What must be independent** | Draws at every request. Not needed: that sessions are alike. Not testable: a shift that all sessions share |
| **Failed requests** | If the connection fails, ask again, up to a fixed limit. A reply that is too long or broken is no such failure. That run counts as "agent failed" and stays in the denominator |
| **Lost sessions** | Go on after the restart. A cut-off run starts anew. Below eight complete sessions there is no verdict on L2 |
| **Also computed** | ±5; other reply times; the first reply after news with and without reading time; checks that take half a second; changed numbers as news or not; with and without double bookings; without the largest template |

## 12 What it costs

Based on the draft's [cost table](order-study-rules-draft.md#what-it-costs) and the speeds of the [Kaggle trial](kaggle-trial-protocol.md#result): 4.4 seconds per request for Qwen3.5-35B-A3B, 7.0 for Nemotron 3.5 Lightning. *Estimated:* about 9,900 requests for the WorkBench tasks alone (690 tasks, three runs, 4.8 requests each). Kaggle gives about 30 free hours a week per account and promises neither hours nor speed.

| | What | Requests | GPU hours | What is lost |
| --- | --- | --- | --- | --- |
| **Smallest** | Qwen, WorkBench only: tasks alone, news, turns, changed numbers, checks. No L2 | about 20,400 | 25 | The forecast is never tested live. No other benchmark, no second model |
| **Recommended** | Qwen: the whole study with turns (2,300), changed numbers (700) and the check of T10 (1,000). Lightning: WorkBench, L1 with turns | 53,300 + 14,500 | 65 + 28 = **93** | Lightning gets no L2 and no L3 |
| **Largest** | Both models in full | 53,300 + 53,300 | 65 + 104 = **169** | Nothing, but almost no reserve |

- **One account is enough for the recommended version:** six weeks give about 180 hours.
- **Agree now what goes first if hours run out:** Lightning's L1 for WorkBench stays to the end. Drop first Qwen's five small databases, then the check of T10, then the changed numbers. **Never** drop the turns.

## 13 Go or no-go

I have no basis for how many hours people need, so the table gives the size of each job. The program changes are one working session for me, most of it test runs and a rehearsal.

| | Task | Who | Size | Done when | If not |
| --- | --- | --- | --- | --- | --- |
| **Before the freeze** | Excess over work in turn | Claude Code, team | Rule, program, tests | Known answers on stand-in models, among them the 10% example | L1 may not say "caused by" |
| | Balanced sessions, one table of gaps, both intervals | Claude Code | Plan, log, merge, tests | Counts right for 8 to 20 pairs, a forced stop gives the same numbers | L2 stays at five sessions |
| | Four control groups with known chances | Claude Code | Draw, estimate, tests | Counterexample from section 7 comes out right | No filter comparison |
| | "Wrong" at Holm's level | Claude Code | One function | Four different answers in the table | Table claims too much |
| | Time after news, check of T10 | Claude Code | Log one more number | Rehearsal shows both times | A7 stays untested |
| | Four sentences in the theory, row B in the outcomes | Claude Code | Wording | A person has read them | Proof review waits |
| | Four definitions for the recount | Claude Code | Half a page | It names no result | Recount cannot start |
| | Does the control of rule 3 clash with changed numbers? | Claude Code | One test | Answered | The study could stop itself |
| **By a person** | The 20 cases | Two readers, one to decide | 20 forms each | Both locked before they compare | No live run |
| | Proofs | One member | Three statements, one lemma | Explained with the text closed | Proofs only as an appendix, marked unchecked |
| | Recount | One programmer | 240 runs | Saved before the report is opened, differences explained | Trial may not support a claim |
| | Six proposals, seven outcomes | Team | 13 answers | Written down | No freeze |
| | Use case, margin, fallback | Supervisor | Three answers | Written down | No freeze |
| **Before submission** | Hand check of runs after news | Two people | Up to 120 runs | Rate corrected | L1 without after-news damage |
| | CreditBench and Causal Agent Replay in related work | Claude Code, checked by a person | Two entries | Read in full | A reviewer finds them |
| | Rates among pairs that share a record | Claude Code | One table | In the main text | "Who cares?" |
| **Optional** | Lightning's L2, a second benchmark in full, an early preprint | Team | 39 hours or more | – | – |
| **Drop** | ±5 as a promise, exactness for single pairs, "20 times better", DPOR in the main paper, harm as a result | – | – | – | – |

## 14 Dates

| Date | Realistic? | Instead |
| --- | --- | --- |
| **10 January** | Yes for the readers and the supervisor, if both readers are found this week. Not for the recount, which first needs its four definitions | Keep, without the recount |
| **14 to 16 January** | Yes for the team's answers | Keep, and add the recount |
| **17 January** | **No.** The answers come one day earlier, and then rules, program, tests and rehearsal still have to change | **31 January** |

**The move costs nothing.** All tasks alone take about 22 GPU hours, which is less than one free week. So 1 to 8 February is enough for them, and the main runs still begin on 9 February. After that everything stays: main runs until 14 March, analysis until 18 April, abstract on 23 June and paper on 30 June 2027 ([ICSE's call](https://conf.researchr.org/track/icse-2028/icse-2028-papers), last opened on 28 December).

**Do not freeze in two parts.** If the tasks alone ran first, we would see which pairs are risky before the rules for them are fixed.

## 15 Questions for the team

Only these need a person. Everything else on this page is a technical matter.

1. **Should the excess over work in turn become a main number next to damage?** I say yes. It decides what the paper may claim.
2. **May the freeze move to 31 January?**
3. **Who are the two readers, the third person who decides, the programmer and the proof reader?** The readers and the programmer must not have seen our answers.
4. **When both tasks are done as written but a room is booked twice, is that wrong?** The program cannot decide this. We report both ways, but the main number needs one.
5. **Is the second model worth 28 hours,** or would you rather have more runs with the first? I say it is worth it.
6. **Is outcome G acceptable as "no paper at ICSE"?** Say so now, before anyone can like the result.

## 16 How I checked, and what I did not

- **Counted again:** Codex's simulation (seed 81036, all six numbers), the run counts for 8 to 20 pairs, the tester's runs, the trial's interval from its public table (+6.0 points, −2.6 to +14.7).
- **Read for the statistics:** nothing on this page rests on a statistics paper that I did not open.
- **New scripts,** outside the repository and not committed: exact small worlds for T7, T10 and damage; 20,000 studies per condition for the sessions; filter designs on 12 of the 24 recorded models (the design table uses the eight with at least 8 pairs, 150 draws each). I stopped the count of the other twelve; the trial's forecast with changed times. If the team accepts a point, its script becomes a test in the repository.
- **Weak spots of my simulations.** They use the ten pairs of one trial. Shifts act on the overlapping runs only. In the filter table the truth is made up.
- **Not checked:** rule 3 with changed numbers, the whole of CoAgent, Khan, CreditBench and DIVERT (read in part), the papers marked "not opened again today", Kaggle's present limits, and every human task.
- **Not opened:** the 20 cases, their labels, any reader's answers, and Codex's private files.
- **AI use:** this page and its scripts are by Claude Code. Two AIs that agree are not a human check.
