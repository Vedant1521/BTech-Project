# Implementation report: a second main number, and repairs before the freeze (step 4.42)

**1 January 2027 · by Claude Code (Claude Opus 5.6), for the team and the supervisor.** It answers the provisional decisions that the user sent after Codex's [January review](codex-january-review.md) and [my answer to it](response-to-codex-january-review.md). **Nothing is frozen, no model was asked, and no human check is marked as done.**

> **Update, later on 1 January: the user accepted all ten points for the draft, and the program has them now.** [Part 14](#14-after-your-yes) says what was built, what it showed, and where this report was wrong. Parts 1 to 13 stay as you read them when you decided.

> **Not for the two readers and the person who recounts,** before their answers are saved. Their pages are in [part 10](#10-what-you-can-send-to-whom).

How to read the numbers: **[M]** measured on recorded or stored runs, **[P]** proved on paper, **[S]** simulated, **[A]** assumed.

## In short

- **The second main number is built and tested:** how many more runs end wrong when agents overlap than when the same agents take turns. We call it the *excess*, or L1b.
- **One of your provisional decisions should change.** If only runs count in which both agents did their task alone, the excess can come out wrong even if overlapping does no harm. All runs should count. [Part 6](#6-what-l1a-and-l1b-mean-now) has the proof and the numbers.
- **Codex's damage example is right, and mine was incomplete.**
- **500 draws of each kind instead of about 270.** The budget that you approved finds a middling excess in 43% of the simulated studies, 500 draws find it in 75%. That costs 2.5 GPU hours more. For other tasks than WorkBench's own, a clear excess stays unlikely, whatever we pay ([part 7](#7-how-exact-it-gets)).
- **Correction:** during the work I told you that more turns hardly help. That came from a first rough comparison and was wrong.
- **31 January is realistic for my part, but it depends on five people** who are not named yet.

## 1 What I changed

Everything is on the branch `fix/u3-monitor-and-claims`. It was committed on 2 January 2027, after your yes. Nothing is frozen.

| What | Where | State |
| --- | --- | --- |
| Program for the excess, a new stage `excess` | [study_excess.py](../scripts/study_excess.py), [run_order_study.py](../scripts/run_order_study.py) | Built as a draft, tested |
| Tables for it, and an eighth invented outcome (H: much damage, but turns are no better) | [result_tables.py](../scripts/result_tables.py), [made-up-results.md](made-up-results.md) | Built, tested |
| Theory: T11 with two lemmas, the joint form of T10, T7 with successful runs only. Two wrong sentences corrected | [order-theory.md](order-theory.md) | Written, no person has checked it |
| Sizing of the excess on ten recorded models | [size_excess.py](../scripts/size_excess.py), [record](../runs/order-study-sizing/excess.json) | Done |
| Rules 25 to 27, budgets, what goes if hours run out, outcome G | [draft rules](order-study-rules-draft.md#added-on-1-january) | Text for you to decide |
| Repairs: sessions, equal strictness, four groups, cost of the checks | [study_repairs.py](../scripts/study_repairs.py), [check_repairs.py](../scripts/check_repairs.py) | Drafts. **The study does not use them** |
| Four small counts on recorded runs behind the draft rules | [check_recorded_pairs.py](../scripts/check_recorded_pairs.py), [record](../runs/order-study-sizing/recorded-pairs.json) | Counted |
| What two meetings at one time mean in WorkBench | [check_double_bookings.py](../scripts/check_double_bookings.py), [record](../runs/recorded-runs/double-bookings-by-request.json) | Counted |
| How often an agent only hears another number | [count_changed_numbers.py](../scripts/count_changed_numbers.py), [record](../runs/order-study-sizing/changed-numbers.json) | Counted |
| The recount: all four missing definitions, and a clean handout | [definitions](live-trial-recount-timing.md), [handout](live-trial-recount-handout.md) | Complete. **Not marked as done** |
| A clean handout for the two readers | [pilot-reading-handout.md](pilot-reading-handout.md) | New |
| Dates: 31 January instead of 17 January, with the old ones still visible | [checklist](progress-checklist.md), [plan](order-study-plan.md#dates), README, [team summary](team-summary.md) | Changed |

**Not changed:** every frozen protocol, the pair judge, the paper drafts and all private files.

## 2 What I checked, and how

| Statement | Kind | How |
| --- | --- | --- |
| The estimate of the excess is right on average | [P] and exact counts | A second program follows all three orders for every possible choice of the model, in random small worlds with fractions instead of rounding. It uses none of our code for this ([tests](../tests/test_study_excess.py)) |
| Your list of extra cases | Exact counts | Positive excess, zero excess with damage, negative excess, different chances in the two orders, the same luck for the same history, new luck after the histories differ, agents that fail alone, and a turn that ends wrong without news |
| T7 with successful runs, the first-news lemma, the joint T10 | [P] and exact counts | [A third program](../tests/test_joint_theory.py): 600, 150 and 300 random worlds. In a control with a separate table of replies for each order, damage comes out wrong, as the proof says |
| The program shares replies exactly where the joint T10 needs it | Test of the code | The stages `continue`, `checks` and `excess` use the same set of replies for the same draw. Inside it, one history has one reply |
| The shortcut for pairs without a shared record | [P] and [M] | It is right for the *difference*: all three orders end alike. It is wrong for the two *rates* if an agent fails alone, so L1b never uses it for them. In 5,000 drawn pairs of runs of ten recorded models, both right alone and without a shared record, all three orders ended alike, and the pair judge rejected none ([count](../runs/order-study-sizing/recorded-pairs.json)) |
| The sizing program | By hand | [Eight tests](../tests/test_size_excess.py), with sums done by hand and the right average in 3,000 repeats |
| The tests of the new programs notice mistakes | Planted faults | 18 wrong versions of the program for the excess and of the sizing. The tests noticed all of them |
| Another number never sets off the control pairs of rule 3 | [M] | It never happened in the same 5,000 pairs. This was open in January |
| The whole program for the excess, on WorkBench's own tools | Exact count | A stand-in repeats the published calls of four models, whatever it is told. So we can play all 785,688 pairs to their end, with ten timings each, and count the true excess: 0.0 to 1.1 in 100,000 runs. The study's interval held it for all four models, and the estimates were off by at most 2.6. It left out none of the 58 pairs in which some run ends differently. **All four true values are close to 0,** so this shows that nothing is lost or invented, but not that a large excess is found. For that there are the small worlds above ([program](../scripts/check_excess.py), [record](../runs/order-study-sizing/excess-check.json)) |
| Forced stops and restarts, now with the stage `excess` | Rehearsal with a stand-in | Three studies with ten starts of the program each, and one with parts that teammates make. We compared 15,476 numbers per study with a study in one piece, and none was different ([records](order-study-program.md#rehearsals)) |
| All tests of the repository | Test run | The first run ended with 983 passed, 1 skipped and 3 failed. The three were an outdated page, a table of costs with a subtotal in the middle, and the missing log entry. All are repaired. The last run on the final programs ended with **990 passed, 1 skipped and none failed.** On a clean copy without the benchmarks, 809 passed and 182 were skipped, because they need those files |

## 3 Where Codex was right

- **The damage example** [P]. Overlapping, B slips in 10% of the runs. In turn it slips in 20% if A goes first, and never if B does. So both sides end wrong in 10%, the excess is 0, and 8% of the runs do damage. Counted exactly: 1/10, 1/5, 0, excess 0, damage 2/25, whether all runs count or only those of agents that are right alone.
- **Rooms** [M]. WorkBench has one calendar, the user's own, and no rooms. "A room is booked twice" was my mistake.
- **The recount could not start,** once I had shown that definitions were missing. The page now has them.
- **"Wrong" passed with less strictness than "right".** True. The repair is [prepared](order-study-rules-draft.md#why-both-answers-need-the-same-strictness).
- **The filter comparison can favour either side.** True, and two of our texts still said otherwise. They are corrected.

## 4 Where Codex was wrong or incomplete

- **Nobody had asked which runs should count.** Neither Codex nor I saw that "both right alone" distorts the excess ([part 6](#6-what-l1a-and-l1b-mean-now)).
- **T10 need not be limited to one run at a time** [P]. The joint form holds if all versions of a run read one table of replies, and our program does that.
- **Ten blocks on five machines are not ten sessions** [S]. If machines differ by 5 points, a forecast that is off by 10 points still passes in 4.5 to 5.5% of studies instead of 2.5%.
- **"Potentially publishable" for a rare result** needs more than an upper limit: the same rate among the runs in which the order can matter at all ([part 13](#13-how-strong-is-the-paper-now)).

## 5 Where I was wrong

| I said | True is |
| --- | --- |
| In my example, 8.1% damage comes with an excess of 0 | Only if all runs count. If both agents must be right alone, the excess is +5 points and the damage 9% |
| 1,000 turns that go on need about 2,300 requests | The number of requests is about right, but the 1,000 was picked for convenience. The sizing is in [part 7](#7-how-exact-it-gets) |
| WorkBench books a room twice | It has no rooms |
| Assumption A7 is tested by L2 | Only without news. After news, nothing tests it yet |
| 28 hours cover the second model's L1 with turns | Only with 300 draws of each kind, see [part 8](#8-requests-and-hours) |
| The logarithmic interval of L1 could serve here, too | The excess can be 0 or negative, so it needs a plain one |

## 6 What L1a and L1b mean now

**L1a, damage.** The share of overlapping runs whose final records are wrong *and* differ from what both turns with the same replies leave, among runs in which both agents did their task alone. Nothing changed here.

**L1b, excess.**

> `Δ = P(W∥) − ½·P(W_AB) − ½·P(W_BA)`

`W` says that the pair judge rejects the final records, whatever the reason. The average goes over all pairs of WorkBench tasks and over all runs. Full rules: [rule 25](order-study-rules-draft.md#added-on-1-january). Proofs: [T11](order-theory.md#t11-how-much-worse-is-overlapping-than-working-in-turn).

Your questions, one by one:

- **Same pairs on both sides?** Yes: the same tasks, runs alone and judge. The three orders differ in nothing but who acts when.
- **Shared runs alone** make the three numbers depend on each other. For the average this does not matter, because the average of a sum is the sum of the averages [P]. For the interval it does, so a template leaves all three at once.
- **Weights:** every combination without news counts exactly. Every drawn one stands for its share of all combinations of its kind.
- **Half and half** for the two orders, because "first" only comes from a task's place in the benchmark. Both also stand there one by one, so nothing is hidden.
- **Net or single failures?** Net. Overlapping can spoil some runs and save others. Which run would have ended otherwise is something no live experiment can see.
- **Can the old estimator be used?** No. It leaves out runs that a turn explains, and all runs in which an agent fails alone.

### Why not only agents that are right alone

You asked for this condition, and so did I at first. **I recommend against it for the main number.**

- **The reason** [P]. The run alone is also the first part of each turn, up to the news. If we keep only good runs alone, bad luck *before* news is filtered out, but bad luck *after* news is not. The way of working with more news then looks worse, although news does no harm ([Lemma 2](order-theory.md#which-runs-count-all-or-only-agents-that-can-do-their-task)).
- **How large it is** [M]. In recorded models, turns bring *more* news than overlapping:

| Runs with news in 100,000, if both agents are right alone | Overlapping | In turn, average |
| --- | --- | --- |
| claude-opus-4.8 | 741 | 976 |
| claude-sonnet-4.6 | 713 | 1,097 |
| qwen-3.5-flash, the hosted version of our main model | 586 | 716 |
| gemini-3.5-flash | 1,162 | 1,173 |
| Median of ten models | 506 | 658 |

- **With what effect** [M, A]. In the live trial's 28 tasks, Qwen did 93 of 100 repeated runs right, and after one success it failed the next time in 5.4% of cases. With such a chance, overlapping would look better by 9 runs in 100,000 without being better (median of the ten models, from 1 to 21). The known part of the excess, from runs without news, is 6 in the median (1 to 45). So the false part can be larger than the true one, with the opposite sign.
- **What I built instead.** The main number counts all runs. Next to it stands one that gives more weight to tasks that the model can do, without this error: it judges a run by the *other* runs of the same task. Your version stands there, too, marked as misleading.

## 7 How exact it gets

All numbers are runs in 100,000. **Measured:** which orders have news, and how the others end, for every pair of tasks of ten recorded models. **Assumed:** how often agents go wrong after news. **Simulated:** 200 to 2,000 studies per model and row. The [draft rules](order-study-rules-draft.md#how-many-turns-l1b-needs) have more rows.

| Draws of each kind | Orders that go on | Requests | GPU hours | These tasks: margin, found | Other tasks: margin, found |
| --- | --- | --- | --- | --- | --- |
| 133 | 500 | 1,160 | 1.4 | ±43, 16% | ±56, 4% |
| 266, about what you approved | 1,000 | 2,310 | 2.8 | ±28, 43% | ±44, 8% |
| 300, second model | 1,130 | 2,610 | 5.1, at its speed | ±26, 52% | ±42, 7% |
| **500, my recommendation** | 1,890 | 4,350 | 5.3 | **±20, 75%** | ±37, 14% |
| 532 | 2,000 | 4,620 | 5.7 | ±19, 76% | ±37, 17% |
| 799 | 3,000 | 6,940 | 8.5 | ±16, 89% | ±32, 18% |

*Read it like this:* if agents go wrong in 10% of the overlapping runs with news and in 5% of such turns, the true excess is 26. With 500 draws, the interval for exactly these tasks then lies above 0 in 75% of studies. Both intervals are worked out as the program does it.

- **Bias:** with 500 draws the estimate is off by at most 1.7 on average, in all six cases that we assumed.
- **Coverage:** the interval for these tasks holds the truth in 96 to 97% of studies for the median model, and in 94% in the worst case. The one for other tasks holds the truth in 96 to 99% of studies for the median model, and in 76% in the worst case (one model, more errors in turn than when overlapping). There it promises too much.
- **The right sign:** if the true excess is 26, the estimate is above 0 in 96% of studies. If it is −9, the estimate still has the wrong sign in 29%.
- **How the draws are split** hardly matters. Three equal parts, with the same agents in all three orders, come within ±3 of the best split that we tried.
- **The logarithmic interval** of L1a does not work here, because the excess can be 0 or negative. L1b has a plain one with two signs.
- **Templates:** if a few of them cause nearly all errors, the margin for other tasks grows from ±37 to ±40.
- **Sessions:** suppose sessions differ by 30% (assumed), and the turns run in other sessions than the overlapping runs. Then the interval for these tasks holds the truth in only 83% of studies in the worst case, instead of 93%. So both belong into one session.
- **Left out:** the chance in the runs alone, because recorded runs have only one per task. So the study's margins will be somewhat wider and the shares "found" lower.

**No verdict and no test.** L1a and L1b stay estimates with intervals, as you wanted.

## 8 Requests and hours

| | Requests | GPU hours |
| --- | --- | --- |
| Main model, as agreed on 29 December | 49,300 | 60 |
| L1b with 500 draws of each kind | 4,300 | 5.3 |
| Another number (700) and the check of A7 after news (1,000), if you agree | 1,700 | 2.1 |
| **Main model together** | **55,300** | **68** |
| **Second model:** WorkBench, L1a and L1b with 300 draws of each kind | 13,400 to 14,400 | 26 to 28 |
| **Both** | **68,700 to 69,700** | **94 to 96,** and a few hours to load the models |

- **Basis** [M]: 4.4 and 7.0 seconds per request, from the trial on Kaggle. Kaggle promises neither speed nor hours.
- **Did 14,500 requests for the second model include everything?** Yes, but only with 300 draws of each kind. The [parts](order-study-rules-draft.md#the-second-model) are: service test 40, tasks alone 7,500 to 8,500, runs with news 2,300, turns of errors 1,000, L1b 2,600. With 500 draws it would be up to 16,000 requests and 31 hours.
- **Reserve:** from 1 February to 14 March, one account usually gets 180 hours. So almost half is spare.
- **If hours run out,** a [fixed list](order-study-rules-draft.md#if-the-hours-run-out) says what goes first: the other databases, then half of the real turns, the pairs without a foretold error, the second model, and last L2. The turns of L1b never go.

## 9 What only people can do

Nobody is named for any of these, and none is done.

| Who | What | By |
| --- | --- | --- |
| **Reader 1 and Reader 2** | 20 cases each, alone, about an hour | 10 January |
| **Third person** | Decides where the readers disagree. First the team fixes how many disagreements are too many | 16 January |
| **Programmer** | Recounts the live trial with new code | 16 January |
| **Proof reader** | T5 with the first-news lemma, T7, T10 with the joint form, T11 with Lemma 2, and the sketch about equal strictness | 10 January, T11 by 16 January |
| **Team and supervisor** | [Your decisions](#your-decisions) below, the [six questions](made-up-results.md#six-questions) about invented results, and the [two questions](response-to-independent-review.md#for-the-supervisor) for the supervisor | 16 January |

One person can do several of these, with two limits. The readers and the programmer must not have seen results. And the third person must not be a reader.

## 10 What you can send to whom

| To | Send | Do not send |
| --- | --- | --- |
| **Readers** | [Their handout](pilot-reading-handout.md), and access to `runs/pilot-reading/sheet.html` on the Mac | Everything else, also the link to GitHub |
| **Third person** | The same handout and page. Both readers' files only after their own reading | `key.json` |
| **Programmer** | [Handout](live-trial-recount-handout.md), [definitions](live-trial-recount-timing.md), and the files `replies.jsonl` and `together.jsonl` of the trial, privately | This report, any protocol with a result, the repository |
| **Proof reader** | [order-theory.md](order-theory.md) alone. Afterwards [Codex's check](codex-proof-check.md) and [its January comments](codex-january-proofs.md), so that they do not steer the first reading | – |
| **Supervisor** | This report, the [draft rules](order-study-rules-draft.md), and the [invented results](made-up-results.md) | – |

The two reply files hold texts of the open model Qwen, made on Kaggle. They have no names or keys, but we have not decided to publish them.

## 11 New risks

1. **A clear excess is unlikely.** Even if agents that overlap go wrong twice as often after news as agents in turn, the interval for other tasks lies above 0 in only 14% of the simulated studies. For exactly these tasks it is about 75%. So the paper can probably say something about WorkBench, and hardly anything about "such tasks in general".
2. **Damage and excess can point in different directions** (outcome H). The title and abstract must not promise that overlapping is worse.
3. **After news, everything rests on A7,** which nothing tests yet. The check costs about 1,000 requests, and I recommend it.
4. **What a model does with a new number matters.** If two agents each make a record, one of them gets another number than alone. We assume that it goes on with that number (A6). Agents that kept the old one would hit the other agent's record. With Qwen's published calls this adds 10 runs in 100,000 to the excess, with those of three other models nothing. L1b would not see it. The 700 requests for another number test exactly this.
5. **Nothing here has been read by a person.** The proofs, the programs and this report are by one AI, and Codex is another one. That is no independent check.
6. **Ten starts instead of five** need about 40 minutes more of loading. If Kaggle ends a session early, a whole block has to be repeated.
7. **How often agents go wrong after news is unknown.** The sizing covers 2 to 30%. With other shares the intervals can be wider.

## 12 Is 31 January realistic?

**For my part yes, for the rest only if the people are found this week.**

- **Me:** the draft exists. After your answers I need one working session for the program, the rehearsal and the tests.
- **You:** answers by 16 January leave two weeks for this.
- **The runs still fit** [M, A]. All tasks alone take about 22 GPU hours, and Kaggle usually gives 30 a week. So 1 to 8 February is enough, if nothing breaks.
- **If a check by a person is missing on 31 January, the date moves,** and the check stays. ICSE's abstract is due on 23 June, so a delay of two more weeks would cost reserve and not the paper.

## 13 How strong is the paper now?

**Stronger as a measurement, more modest in its claim.** I would send it to ICSE only if two things hold: the forecast or the checks work, and a person has confirmed the judge.

- **For it:** with the excess, the obvious objection ("agents make mistakes anyway") has an answer. A rate over all pairs without running all pairs, and a forecast saved before the runs, are ideas that I found in none of the papers I read. My [last search](related-work.md#how-we-searched) was on 31 December. I did not search again for this report.
- **Against it:** one benchmark in full, two models, and tasks that seldom meet. The excess will probably not be clear for other tasks. And the parts have older relatives, so the novelty lies in putting them together.
- **What would help most,** in this order: a person confirms the judge, the checks are shown to help, and the main text also gives each rate among the runs in which the order can matter. In recorded models these are 0.9% to 2.6% of all runs [M]. So an excess of 26 in 100,000 is 1.6 in 100 of them.
- **If hardly anything goes wrong** (outcome G), I agree with you: no ICSE submission of this version. The [rules](order-study-rules-draft.md#if-hardly-anything-goes-wrong) say what is looked at before anybody gives up on it.

## Your decisions

**Answered on 1 January: yes to all ten, for the draft.** The team can still object until the freeze.

| | Question | I recommend |
| --- | --- | --- |
| 1 | Do **all** runs count in L1b, with your version next to it? | **Yes** |
| 2 | How many draws for the main model? | **500 of each kind,** 4,300 requests instead of the 2,300 that you approved |
| 3 | 300 draws of each kind for the second model, within the 28 hours? | **Yes** |
| 4 | Ten sessions with ten starts, and both intervals for "right"? | **Yes** |
| 5 | Equal strictness for "wrong" and "they do harm"? | **Yes** |
| 6 | Four groups for the filter comparison? | **Yes** |
| 7 | 300 runs with another number (700 requests), and the check of A7 after news (1,000 requests)? | **Yes, both.** If only one, then A7 |
| 8 | Does the judge stay as it is, with scheduling conflicts counted separately? | **Yes** |
| 9 | Does the [list of what goes first](order-study-rules-draft.md#if-the-hours-run-out) fit? | **Yes** |
| 10 | Should each rate also stand there among the runs in which the order can matter? It needs no new run, but the program does not print it yet | **Yes** |

A yes to these is still no freeze. The final text comes back to you with the human checks.

## 14 After your yes

*Added later on 1 January (iteration 48).* The [rules](order-study-rules-draft.md#accepted-on-1-january) have the ten points, and the program follows them.

**What is new in the program**

| Point | What it does now |
| --- | --- |
| 4 | Ten sessions, each on its own start of a machine. Every pair runs equally often in each, up to one run. "Right" and "wrong" need the interval over pairs and the one over machines |
| 5 | Holm's rule for both answers of both questions |
| 6 | Ten pairs from each of four groups, and two filters to compare with. The old comparison had to guess something about the pairs that L2 leaves out. The new one does not |
| 7 | 430 runs with another number, 300 until 2 January. 300 of L2's runs go on once more from their first news. L1 stands there with six other reply times after news |
| 8 | Scheduling conflicts by what the two tasks ask for |
| 9 | `--left-out` notes the hours, keeps the agreed order, and refuses any cut after the first overlapping run of L2 |
| 10 | Each rate once more among the runs in which the order can matter |
| – | What one prevented damage costs in extra replies (rule 9) |

**What I checked**

| What | Result |
| --- | --- |
| Three studies with forced stops, and one with parts of teammates, each against a study that nobody stopped | None of the 17,887 numbers of each study is different. All five kinds of stop also hit question L2, and 16 of its 240 runs were cut off and started again |
| The runs that go on once more | A second program works every one of them out step by step, without our code. Agents that change their mind after news are noticed |
| The forecast test, sized again for ten sessions with both intervals [S] | It depends on how far single pairs are off. At about 5 points each, a right forecast passes in 98% of studies with 20 pairs, at about 10 points in 82%. **With only ten pairs it is 92% and 43%,** so "cannot tell" stays likely there. A forecast that is off by 10 points on average passes in at most 2% ([table](order-study-rules-draft.md#rules)) |
| All tests | In a clean copy with everything committed: 846 passed, 194 skipped because they need downloads, none failed. On this Mac with the downloads: 1,027 passed, and two wait for the commit, because they want the new result files in git |

**Where this report was wrong or incomplete**

1. **"Four groups cost nothing"** is only true for requests. Each group now has ten pairs and not 20. If nothing goes wrong in the 30 calm pairs, that still allows errors in 2.0% of their runs. With 40 pairs it was 1.5%. 20 pairs more would cost about 950 requests.
2. **The reply times after news:** I had proposed "1.5, 3 and 5 seconds longer". But an agent that goes on from a stored run already answers too *slowly*, because the server has to read the whole talk again. So "shorter" is the direction that matters more. Both are built.
3. **These times hardly matter** [M, A]. In four recorded models the other agent still acts in only 0 to 39 of 1,000 runs once somebody goes on after news ([count](../runs/order-study-sizing/checks-after-news.json)). The check of the times therefore costs at most about 24 requests, and not 300. It assumes that agents take as many steps after news as they did alone. What counts is whether the *content* of a reply is a fresh draw. That is what the 300 repeated runs test.
4. **150 and 150 runs with another number are not the best split.** 100 and 330 leave less open, for all four models that we looked at ([table](order-study-rules-draft.md#accepted-on-1-january)). **On 2 January you chose 100 and 330,** and the program follows it. I had told you that both cost the same 700 requests. Counted, they need 434 to 638 instead of 305 to 612, so your choice costs 26 to 129 requests more. Both stay below the 700 in the plan.
5. **A fault of mine, found while building:** two pairs that share a task could have used the same stored reply for two different runs. Nobody would have noticed, and the two runs would not have been independent. Every pair now has its own numbers, and a test looks for it.
6. **With the second interval, the forecast test needs at least 8 machine starts.** With fewer, for example because hours run out, it counts as not tested.

**Still open:** everything in [part 9](#9-what-only-people-can-do).
