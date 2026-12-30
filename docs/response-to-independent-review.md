# Response to the independent study review

**28 December 2026 · step 4.11 · by Claude Code (Claude Opus 5.6), for the team and the supervisor.** This page answers the [review by Codex](independent-study-review.md) (commit `4448468`). I built most of what it criticises, so I may be too kind to our work. Codex saw it for the first time and may have misread it. So I checked every point against the code, the stored runs, the proofs and the original sources. **Nothing that it criticises has changed:** no code, rule, checklist step or paper text. No model was asked and nothing was spent. The team decides.

## In short

- **Codex is mostly right, and its numbers are correct.** I get the same results, also with a second method for the main one. I agree with five of its seven choices and partly with the other two.
- **Do not freeze the [draft rules](order-study-rules-draft.md) as they are.** My worst mistakes were the test of the forecast (L2), the sentence "overlap halves the good results", and one half-sentence of theorem T10 ([all of them](#8-my-earlier-recommendations)).
- **Not everything in the review holds.** The 42.0% depends on which five runs one takes: others give 33% or 40%. And the 15-point gap per pair is mostly what chance alone produces. So the review does not show that the forecast misleads about single pairs.
- **Its new design needs two repairs.** It assumes that the forecast is exactly right for every pair. And runs alone and overlapping runs must come from the same sessions, or a wrong forecast passes too often.
- **Both of us missed the most serious point.** WorkBench has too few fresh risky pairs. Without the 28 tasks of our trial, only 4 of 24 recorded models keep the 8 pairs that our rule needs. So the main study would largely repeat the trial with new replies, and has to say so.

## What I recommend

| | What | Why |
| --- | --- | --- |
| **Accept** | Make the forecast before the overlapping runs, only from fresh runs alone, each with its own reply times | [Our way breaks T7](#why-our-l2-was-wrong) |
| **Accept** | Take back "overlap halves the good results", and add real runs in turn | [The 86% is no measurement](#the-86) |
| **Accept** | Make the stricter error the main number for damage | [Our two definitions disagree](#425-of-1130) |
| **Accept** | Say more exactly what T6 and T10 claim, call the pair judge ours, publish both denominators, start the paper with a lost update | [Details](#4-errors-serial-runs-and-refusals) |
| **Accept** | Official dates of ICSE 2028: **abstract 23 June, paper 30 June 2027** | [Official call](https://conf.researchr.org/track/icse-2028/icse-2028-papers) |
| **Change** | 1,000 overlapping runs and 1,200 runs alone, but both in every session, and with 10 pairs for which no error is foretold | [My version of L2](#my-version) |
| **Change** | One full model and a smaller second one, not three | Three full models need about 8.4 weeks of free hours, and we have 8 |
| **Change** | "Keep DPOR out" only after the supervisor agrees | It is the project's original topic |
| **Reject** | "Seriously misleading advice about which pairs to run" as a finding | [Chance explains most of the gap](#the-15-points) |
| **Reject** | Stored runs as proof that the forecast beats a simple filter | [It would test the forecast against itself](#7-what-both-of-us-missed) |
| **Ask the supervisor** | The five questions [below](#for-the-supervisor) | |

## 1. Decisions A to G

| | Codex | My view |
| --- | --- | --- |
| **A.** New rules | Yes, after changing L1 to L3, with a small serial comparison | **Agree.** I had recommended the draft as it was. That was too early. The serial comparison costs only about 2,700 requests, because the second agent can go on from its stored run |
| **B.** Paper | One paper about overlap errors. DPOR and groups go to the artifact | **Partly.** One paper: yes, as I had said. The DPOR section would cost space that ten pages do not have. But whether the main paper may drop the project's original topic is for the supervisor to say. The BTech report can keep it |
| **C.** Host and model | Qwen on Kaggle if the terms and a restart test allow it, a GPU of the institute in parallel, a small second model | **Partly.** Same choice as mine. The smaller second model is right, and the hours are the stronger reason. But ask for the institute's GPU *before* the freeze: another machine has other reply times, so the forecast and its test must share one |
| **D.** Old sampling | Not needed. Otherwise a minimum per group, with weights | **Agree** |
| **E.** Venue | ICSE 2028, later EMSE, not ASE 2027 | **Agree.** ASE's dates are confirmed: [4 and 10 March 2027](https://conf.researchr.org/track/ase-2027/ase-2027-research-track). My dates for ICSE were one and two days too late |
| **F.** Double bookings | Apart, and the total with and without them | **Agree.** The second half is new and better than my version |
| **G.** Old limit | Not needed. Otherwise keep 100 | **Agree, and I was wrong.** I had said yes to 300, although our [own rehearsal](order-study-program.md#a-few-pairs-cost-far-more-than-the-limit) shows that it helps no pair |

**"Reject" as the verdict on the draft** fits. My [strict review](../paper/reviews/round-1.md) said "major revision at best". ICSE 2028 now rejects papers early if all first reviews are negative, so a draft without the main live study should not go out.

## 2. The forecast from runs alone

**The numbers are right.** Codex's two programs give the same values here. So does my own calculation with the study's scheduler.

| | Forecast | Seen minus forecast | Average gap per pair | Brier score |
| --- | --- | --- | --- | --- |
| General times | 23.3% | +19.6 (−1.3 to +40.6) | 26.9 | 0.234 |
| **Times of the fresh runs alone** | **42.0%** | **+0.9 (−14.1 to +15.9)** | **15.0** | **0.158** |
| Times of the real runs (our L2) | 36.9% | +6.0 (−2.6 to +14.7) | 8.7 | 0.135 |

Seen: 103 of 240 runs, 42.9%. Gaps are in points, with 95% intervals. For the Brier score, lower is better.

**No information leaks directly.** The forecast uses only the runs with numbers 1000 to 1004. The pairs were chosen from other runs. Two weaker points remain. Codex tried this after seeing the result, and says so. And the runs "alone" were made just before the overlapping ones, on the same server and with as many requests at once. So this says nothing about another session or another load.

### 42.0% is not a stable number

| Runs alone that are used | Forecast | Average gap per pair |
| --- | --- | --- |
| The five fresh ones (Codex) | 42.0% | 15.0 |
| The three first ones | **33.3%** | 14.3 |
| All eight | 39.7% | 13.4 |
| The five fresh ones, with the times of another run of the same task | 40.6% | 16.8 |
| The five fresh ones, with the times of any task | 36.2% | 19.9 |

The first three had chosen the pairs, so one would expect them to say more, not less. The gap of only 0.9 points is partly luck.

### The 15 points

**Even an exactly right forecast would miss by about 11 points per pair,** because each pair has only five runs alone per agent and 24 real runs. In 95% of such trials the average gap lies between 6 and 18 points, and in 11% it is at least 15. So the trial fits a good forecast, and also one that is off by some points in each pair. It cannot tell the two apart.

The review's best example shows this. For project management tasks 3 and 40, the five fresh runs foretell 100% and the three first ones 67%. Seen: 58%.

Nor is it certain that one kind of times beats the other. The Brier score with solo times is 0.076 lower than with general times (−0.187 to +0.034), and 0.023 higher than with the times of the real runs (−0.018 to +0.064).

**I agree with the conclusion that Codex draws in bold:** a good average does not show good forecasts for single pairs. I only reject the step from there to "seriously misleading".

### Why our L2 was wrong

Codex says that the forecast uses information from the future. That is true, and [our result page](live-trial-protocol.md#result) says so, too. But there is a stronger reason. [T7](order-theory.md#t7-the-runs-alone-give-the-chances) draws what an agent does *together with* how long it takes. Our L2 takes the calls from one run and the times from another, and so cuts this link.

*Example.* With chance ½ an agent thinks for ten seconds and then changes the shared record. Otherwise it is fast and changes nothing. An error needs the late change. The truth is 50%. Our L2 says 25%, although the theory holds. In the trial the cut cost only about 1.4 points (42.0% against 40.6%), but a test must not depend on that.

**The same holds for L1.** Rule 5 says "measured reply times". The [code](../scripts/size_order_study.py) draws them from one general distribution, fitted to Nemotron on NVIDIA's service. For runs that we make ourselves, L1 should use each run's own times. General times stay necessary for the published runs, which have none.

## 3. T6 and T10

### T6: nothing else can be foretold

**The theorem holds as it is stated,** but its title and the paper's sentence about "exactly those" orders say more. Three things are missing.

1. **The verdict can be known before the records are.** Agent 1 looks at `x`, sets `z` and looks at `y`. Agent 2 looks at `z`, then sets `x` and `y`. In the order 1, 2, 2, 2, 1, 1, agent 1 is told something new at the end. I followed 157 ways in which it could go on. They end in 19 different records, and **no turn explains any of them.** So the records are open, as T6 says, but "no turn explains this run" is already certain.
2. **An agent at its limit of replies cannot act any more.** Then the end is known. Two runs of the trial reached the limit.
3. **Several calls in one message.** The proof says that no recorded run tells what the agent does after the news. If the news answers the first of several calls, the recorded run does tell the next ones. The theorem survives if the agent gets another reply of the model, but the proof has to say so. In the trial, 19% of the calls were not the first of their message.

The first point is useful. For τ²-bench and AgentDojo an error *means* that no turn explains the run, so a part of what comes after news needs no model. In rough counts on recorded runs, that is about half of the runs with news in retail, 2% to 13% in AgentDojo and an eighth in WorkBench.

### T10: going on from stored runs

**Codex is right, and its coin is a valid counterexample.** For one run, T10 holds. "For several of them together" is true only in one sense: if one set of replies is used for several orders, stored and live agents give the same joint distribution. That is what the proof shows. It is false for *repeats*:

| Two runs of an agent whose first reply is a fair coin | Each one alone | Same first reply | Same result |
| --- | --- | --- | --- |
| Two independent live runs | right | ½ | ¼ |
| Both from one stored run, own replies after the news (our program) | right | **1** | **½** |
| Both from one stored run, shared replies after the news | right | **1** | **1** |

**What this changes.** The chance within the stored runs never averages out, however many runs go on.

- **The estimate of L1 stays right on average.** It needs only the law of a single run.
- **Its precision is overstated.** "200 runs that go on say as much as about 47,000 whole ones" holds only for the given stored runs. An extreme case: if the stored reply alone decides the error, 1,000 runs from it look exact to 1.6 points and are really off by 50.
- **The interval of L3 has the same gap.** Rule 13 calls it a statement about WorkBench's own pairs. It is one about these pairs *and these three stored runs of each task*. Rule 17 has it, too.
- **The interval of L1** leaves out one template at a time, so it contains a part of this chance.

[Copula](https://arxiv.org/abs/2612.00629), whose method we say we use, states the point plainly: sharing never changes what one run sees, only how runs depend on each other. We should have carried that over. The [paper's theorem](../paper/sections/theory.tex) speaks of one run and is right. Its next sentence, "drawn independently", needs "given the stored runs".

## 4. Errors, serial runs and refusals

### 425 of 1,130

**The number is right, but neither of us said what it is made of.** It counts simulated timings, and **all 425 come from two of seven pairs:** `calendar-26` with `-29` (158 of 211) and `project_management-26` with `-70` (all 267). In the other pairs of Inkling and in all pairs of Lightning it is none. So "38%" is not a share to expect elsewhere.

**It still shows a fault of ours.** The second pair is harmless on our [pilot page](live-pilot-protocol.md) and has 0% damage on the page about [live checks](live-checks-protocol.md#pair-by-pair). By L1's definition, 45% of its runs are errors. One project cannot have both. I agree with Codex: the stricter number, records that neither turn leaves, should be the main one for damage.

**This has a price.** Codex wants to keep the other definition for L2, because recorded runs often cannot say how a turn ends. For none of the 103 errors of the trial do we know both turns. But it does not say what follows: the headline and the tested forecast would then be two different numbers. The [runs in turn](#my-version) that I propose connect them.

**The judge.** Codex is right that WorkBench has no judge for two tasks. [We made one](../src/order_study/databases.py) by running its two answer programs in both orders. The draft rules call it "the benchmark's judge". The wording has to change, and people have to check it.

### The 86%

**Codex is right, and the sentence has to go.** The [code](../scripts/run_live_trial.py) multiplies how often each agent is right alone. That says nothing about the second agent, which starts from changed records.

- **What the stored runs do say about turns:** 2% surely end right, 93% cannot be known without the model, because the second agent is told something new.
- **The product can be too high.** In the pilots we have real turns of agents that were all right alone. The product would be 100%. Really right were **35 of 42** (Inkling) and **23 of 28** (Lightning).
- **It can also be too low.** For `calendar-72` with `multi_domain-151` it says 40%, and the overlapping runs were right in 92%.

Overlapping runs were right in 44%. How much of that is the overlap's fault, nobody has measured.

### Prevented and refused

**The distinction is right, and our pages mostly make it.** The numbers mean three things:

| Number | What it is | What it is not |
| --- | --- | --- |
| [82%](write-checks.md) | Errors in recorded runs in which a check would refuse a call | Damage prevented |
| [76%, and 100% for bookings](live-checks-protocol.md#result) | Damage gone when live agents meet the two checks | A rate for ordinary pairs |
| [74%](live-checks-protocol.md#result) | Refused runs in the risky pairs that end right by the answer programs | A failure of the checks: all refused runs end as after a turn with the same replies |

Codex's wish to report new errors, needless refusals and extra replies next to the net change is right.

### Smaller points that I checked

- **Two denominators: right.** L1 leaves out runs alone that failed ([code](../scripts/study_after_news.py)). L2 counts them as "no error" ([code](../scripts/study_together.py)). Both numbers are useful, but they answer different questions.
- **"At risk" in the new program: right.** There it means that one of 200 simulated timings goes wrong. The 0.03% of the [recorded runs](recorded-runs.md) come from every order, so that number is not affected.
- **The paper's first example: right.** It is a double booking, and it says that a later agent would have seen the other booking. In our own WorkBench pilot, that is mostly false: 34 of 36 runs in turn booked twice, too.
- **"Nobody can notice": right.** An agent may suspect something without a new reply. "No reply has changed" is what we show.

## 5. The new L2

**What is right:** the forecast first, both denominators, more runs alone, proper scores, and "wrong" only if the whole interval lies outside the margin. The costs are right, too: 15,300 requests instead of 8,600, and 44,700 in all.

**What is not enough.** Codex's simulation says that ±7.5 points work in 94% of studies. It assumes that the forecast is exactly right for every pair. The columns say how far off it is on average, in points. The table shows how often the test says "right" with a margin of **±10** points, 1,000 overlapping runs and 1,200 runs alone.

| | Right on average | Off by 3 | Off by 6 | Off by 10 |
| --- | --- | --- | --- | --- |
| 10 pairs, each exactly right | 100% | 94% | 50% | 2% |
| 10 pairs, each off by about 5 points | 94% | 77% | 33% | 2% |
| 10 pairs, each off by about 10 points | 54% | 41% | 18% | 2% |
| 20 pairs, each off by about 10 points | 89% | 69% | 29% | 3% |
| 20 pairs, off by about 5, **and a shift of about 5 that all pairs share** | 76% | 68% | 47% | **19%** |

*Worked out again on 30 December* with the study's own code: [the new table](order-study-rules-draft.md#analysis). The two lines with "about 10 points" were too good, 54% instead of 43% and 89% instead of 83%. Probably the main reason: pairs near 0% or 100% can only be off in one direction, and our first calculation did not correct for that. Without this correction, the new program says 51% and 88%. The conclusions stay the same.

1. **More pairs help more than more runs** as soon as single pairs are off.
2. **±5 points are out of reach:** 61% at best with 20 pairs, and 6% if pairs are off by 10. Even ±7.5 falls from 97% to 53%. So the margin should stay at ±10, as a rough limit for the *average*, and the paper should mainly give the estimate and its interval.
3. **The last line is a danger that Codex names but does not work out.** If all runs alone come from one session and all overlapping runs from another, everything that differs between the sessions hits all pairs alike. The interval cannot see it. A forecast that is off by 10 points then passes in 19% of studies instead of 2%.
4. **A comparison with simple guesses is possible, but only just.** With the trial's spread, 13 pairs would be needed to show that the forecast beats a constant guess, and 19 to show that it beats general times. More runs alone lower this.

### My version

| Part | What | Requests |
| --- | --- | --- |
| Pairs | Up to 20 by rule 7, and pairs of the trial are marked | – |
| Every session | First the runs alone, then the forecast is saved with its hash, then the overlapping runs. As many requests at once in both halves. At least four sessions, every pair in several of them | – |
| Test | 1,000 overlapping and 1,200 fresh runs alone | 15,300 |
| **New:** pairs without risk | 10 pairs that share a changed record and have a forecast of 0, 20 runs each. Without any error, at most 1.5% of such runs go wrong | about 1,900 |
| **New:** real turns | Each fresh run alone is used once per order. The second agent goes on from its stored run and asks only for the 2.2 of 4.0 replies after the first news. That makes 1,200 turns | about 2,700 |

**Feasible? Yes, for one full model.** The whole study would need about 49,300 requests instead of 38,000. That is 60 GPU hours with Qwen, or two weeks of free hours, at the speed of the [Kaggle trial](kaggle-trial-protocol.md#result). With Nemotron 3.5 Lightning it is 96 hours. Both in full take 5.2 weeks, and a third model as slow as Lightning makes it 8.4. The plan has 8. Kaggle promises neither hours nor speed, so the second model should be smaller from the start.

**A restart must be tested first.** L2 alone takes more than one session. A rehearsal has to be cut off by force and must then go on with the same numbers. (Done on this Mac on 30 December, [result](order-study-program.md#on-kaggle-in-sessions).)

## 6. Sources

I opened the original pages on 28 December 2026.

| Claim | Verdict |
| --- | --- |
| ICSE 2028: abstract 23 June (mandatory), paper 30 June 2027, 10 + 2 pages, one nominated reviewer per paper, AI use disclosed | **Codex is right.** Our documents still say 24 June and 2 July, from a community list |
| **Missing in the review and in our plan:** ICSE recommends to wait with a preprint until the decision, although it allows one | [Official call](https://conf.researchr.org/track/icse-2028/icse-2028-papers). This speaks against step 5.9 of our checklist (preprint after the main runs) |
| **Not in the review:** papers with invented references are rejected without a review | Same page. We [compared all 58](../paper/reviews/round-1.md) with arXiv and Crossref on 27 December. Repeat this for the final version |
| ICSE 2028: anonymous material | **Right.** Reviewers may not have to rely on a repository with names ([guidance](https://conf.researchr.org/home/icse-2028)). So our public one needs an anonymous copy |
| Kaggle: we keep our rights, and use is personal, internal and non-commercial | **Right.** [Terms](https://www.kaggle.com/terms) of 22 June 2025. They also exclude use "for the benefit of any third party". Our page left that out, and Codex did not. Whether a university is one, I cannot say. The [rules of use](https://www.kaggle.com/aup) forbid work unrelated to machine learning |
| Qwen3.5-35B-A3B and its small version: Apache 2.0 | **Right,** by the entries of [both](https://huggingface.co/Qwen/Qwen3.5-35B-A3B) [models](https://huggingface.co/unsloth/Qwen3.5-35B-A3B-GGUF) |
| NVIDIA's trial terms, 1.2, 1.4, 4.2 and 6.3: no publishing without permission | **Right.** Both reviews agree |
| [TMerge](https://arxiv.org/abs/2612.14219), page 7: a possible serial run is not the same as its probability | **Right,** and it asks for fresh replies where independent samples are needed. The same point as for T10 |
| [CoAgent](https://arxiv.org/abs/2606.15376), page 10: conflicting pairs made on purpose | **Right.** Five for each of three benchmarks |
| [Khan](https://arxiv.org/abs/2606.17182): also prevention, and a real failure in a public system | **Right.** Our [table](related-work.md) and the paper describe only the detectors. That is unfair to the paper |
| [Passes Alone, Fails Together](https://arxiv.org/abs/2609.25396), [Augur](https://arxiv.org/abs/2609.05288), [Copula](https://arxiv.org/abs/2612.00629) | **Right.** We already cite all three. Copula belongs next to T10 |
| No closer study of this question | **Agree, with the same doubt.** Two more searches found none. They did find [STORM](https://arxiv.org/abs/2605.20563) and [AgentRoom](https://arxiv.org/abs/2608.23740), two systems for agents that share code. We do not list them yet |

I found no wrong source in the review.

## 7. What both of us missed

1. **There are hardly any fresh risky pairs.** The trial's 28 tasks come from *every* WorkBench pair in which the public runs of Qwen3.5-Flash foretell errors in at least 5% of the runs. Rule 7 would mostly pick them again. For the 24 recorded models:

   | | All tasks | Without the trial's 28 |
   | --- | --- | --- |
   | Models with at least 8 pairs | 15 | **4** |
   | Pairs of the median model | 11.5 | **1** |

   These models have one run per task, and the study has three, so it will find some more. Still, for Qwen the new L2 is **a repeat with new replies, not a test on new pairs.** Honest ways out: say so and show old and new pairs apart, treat the second model as the new evidence, or make new tasks from WorkBench's templates and call them adapted.
2. **A comparison on stored traces is circular.** Codex wants to compare the forecast with simple filters "on the saved traces". There, a "failure" is what our replay calls one. Only ten pairs have live results, and all were chosen for their high forecast. The cheap comparison shows how much smaller the search gets: order can matter in 1.6% of WorkBench's pairs, and 0.03% are at risk. Whether the forecast finds *real* failures better needs live runs of pairs that it does not choose.
3. **Two AIs with the same tools are not two opinions.** Codex's second calculation and mine both use our tools and our judge. If these are wrong, we agree on a wrong number. The check by a person with their own code (rule 19) should come before the main runs, at least for the ten pairs of the trial.
4. **The schedule asks a lot of people.** Codex needs people in all seven steps until 17 January, for four or five proofs, several papers and a labelled set of cases, among other things. Not all of that has to come before the freeze ([below](#until-17-january)).

**A suspicion of mine that did not hold:** L1 could be biased if an agent gets another number for a new record, asks the model again and only then hears news. In samples of the recorded runs this never happened.

## 8. My earlier recommendations

| Wrong | Still justified |
| --- | --- |
| L2 with the times of its own test runs | Overlap errors as the main paper |
| "Overlap halves the good results" | Looking at all pairs instead of 48 drawn ones |
| T10 "for several of them together", and the precision that follows | T10 for a single run, and L1's estimate |
| T6's title, and one step of its proof | T6 as a statement about the records |
| "The benchmark's judge" and "measured reply times" in the draft | Fresh runs alone for the forecast. Without them, chosen pairs look worse than they are |
| Dates of ICSE, and 300 requests in the old design | Kaggle with Qwen first, and NVIDIA's replies kept private |
| 425 of 1,130 without saying that it is two pairs | "We cannot tell" as the result of the live trial |
| Three full models in 6.5 weeks as the plan | Bookings apart |

## Until 17 January

**Before the freeze**

1. **People (by 3 January):** agree on one claim and on the stricter error as the main number. Talk to the supervisor. Ask for the institute's GPU.
2. **People (by 10 January):** check T5, T7 and T10, because the design rests on them. Read about 20 pilot cases without seeing our label and fix the rules for "harm". Read Kaggle's terms.
3. **Claude Code (by 13 January, if the team agrees):** change the draft rules, the program and the wording. Test the sessions with a forced stop. Work out the size again with pairs that are off.
4. **People (14 to 16 January):** look at made-up result tables and say what would count as failure. One person recounts the trial's ten pairs with their own code.
5. **17 January:** freeze, or move the date. The ten days of slack are smaller with this design, so I would rather drop the third model than the checks.

**Later is enough for:** T6 and T9, the other papers, the DPOR question for the text, the anonymous copy of the repository, and new related work.

### For the supervisor

1. May the main paper leave out DPOR, the project's original topic?
2. Which mistake of the forecast would change a tester's decision? This decides whether ±10 points mean anything.
3. Is a university project on a private Kaggle account all right, and can the institute offer a GPU?
4. Who checks the proofs, who recounts the numbers, and who can be nominated as a reviewer for ICSE?
5. If the forecast is no better than a simple filter, is the measurement alone still worth a paper?

## Limits of this response

- **I am not independent.** I wrote most of the project, and I wrote this page after seeing all results. All intervals here are descriptive.
- **The numbers about the trial** rest on ten chosen pairs, one model and one session.
- **The counts for T6 on recorded runs are rough:** 10 to 100 timings per pair, partly on a sample of pairs, and three models each for WorkBench. No program for them is in the repository.
- **The simulations** use the trial's five runs per agent as if they were all possible ones.
- **On licences and terms** this is a reading by an AI, not legal advice.

## Repeating the numbers

Run the blocks from the top folder with `PYTHONHASHSEED=0 PYTHONPATH=src:scripts .venv/bin/python`. The first three need only this repository, and the third one also the WorkBench download. The last two need the stored replies, which are only on the team's computer.

<details>
<summary>1. Counterexamples for T6 and T10 (exact)</summary>

```python
"""Counterexamples for T6 (as a statement about verdicts) and T10 (as a statement about repeats). Exact, no files needed."""
from collections import Counter
from fractions import Fraction
from itertools import product

LOOKS = [("look", r) for r in "xyz"]
PUTS = [("put", r, v) for r in "xyz" for v in (0, 1, 2)]

def run(agents, order):
    """Agents are functions from the replies so far to the next call, or None. Who is in `order` acts, then whoever still can."""
    records, told = dict.fromkeys("xyz", 0), ([], [])
    order = list(order)
    while True:
        calls = [agent(heard) for agent, heard in zip(agents, told)]
        able = [i for i in (0, 1) if calls[i] is not None]
        if not able:
            return tuple(map(tuple, told)), tuple(records.values())
        wanted = order.pop(0) if order else able[0]
        i = wanted if wanted in able else able[0]
        call = calls[i]
        if call[0] == "put":
            records[call[1]] = call[2]
        told[i].append(records[call[1]] if call[0] == "look" else "done")

def planned(*calls):
    return lambda told: calls[len(told)] if len(told) < len(calls) else None

# T6. Agent 0 looks at x, puts z=1 and looks at y. Alone it hears y=0 and stops. Here it hears y=1, which is news.
def first(after):
    start = [("look", "x"), ("put", "z", 1), ("look", "y")]
    return lambda told: start[len(told)] if len(told) < 3 else (after[len(told) - 3] if told[2] == 1 and len(told) - 3 < len(after) else None)

second = planned(("look", "z"), ("put", "x", 1), ("put", "y", 1))
ways = [w for n in (0, 1, 2) for w in product(LOOKS + PUTS, repeat=n)]
ends, explained = set(), 0
for after in ways:
    agents = (first(after), second)
    seen = run(agents, [0, 1, 1, 1, 0, 0])
    assert seen[0][0][2] == 1
    ends.add(seen[1])
    explained += seen in (run(agents, [0] * 9), run(agents, [1] * 9))
print("T6:", len(ways), "ways to go on,", len(ends), "different final records, explained by a turn:", explained)

# T10. The first reply of the model puts x=1 or x=2, by a fair coin. After news a second coin decides z.
def agent(coin, later):
    return lambda told: [("put", "x", coin), ("look", "y")][len(told)] if len(told) < 2 else (("put", "z", later) if len(told) == 2 and told[1] == 1 else None)

def result(coin, later):
    return run((agent(coin, later), planned(("put", "y", 1))), [0, 1])[1]

def law(two_runs):
    found = Counter()
    for coins in product((1, 2), repeat=4):
        found[two_runs(*coins)] += Fraction(1, 16)
    return found

laws = {
    "two independent runs": law(lambda a, b, c, d: (result(a, b), result(c, d))),
    "one stored run, own later replies": law(lambda a, b, c, d: (result(a, b), result(a, d))),
    "one stored run, shared later replies": law(lambda a, b, c, d: (result(a, b), result(a, b))),
}
for name, both in laws.items():
    single = Counter()
    for (one, _other), chance in both.items():
        single[one] += chance
    print(f"T10: {name:37} each result {set(single.values())}, same x {sum(p for (a, b), p in both.items() if a[0] == b[0])}, same result {sum(p for (a, b), p in both.items() if a == b)}")
```

</details>

<details>
<summary>2. The 15 points, and how often the test says "right"</summary>

It reads the table of events from the review.

```python
"""How large pair gaps are by chance alone, and how often the test says "right" if the forecast is off."""
import json
import re
from pathlib import Path
import numpy as np
from scipy.stats import t

cells = re.findall(r'^    "([01 ]{29})",$', Path("docs/independent-study-review.md").read_text(), re.M)
tables = np.array([[list(map(int, row)) for row in s.split()] for s in cells], float)
seen = np.array([r["errors"] / r["runs"] for r in json.loads(Path("runs/live-trial/live/report.json").read_text())["pairs"]])
rng = np.random.default_rng(1)

def forecasts(tables, runs_alone, studies):
    a, b = rng.multinomial(runs_alone, np.full(5, .2), size=(2, studies, len(tables)))
    return np.einsum("tpi,pij,tpj->tp", a, tables, b) / runs_alone**2

p = tables.mean((1, 2))
gap = abs(seen - p).mean()
by_chance = abs(rng.binomial(24, p, size=(40000, 10)) / 24 - forecasts(tables, 5, 40000)).mean(1)
print(f"mean gap seen {100 * gap:.1f}, by chance alone {100 * by_chance.mean():.1f}, middle 95% {np.round(100 * np.quantile(by_chance, [.025, .975]), 1)}, as large {np.mean(by_chance >= gap):.2f}")

def says_right(pairs, runs, alone, off, lasting, session, margin=.10, studies=20000):
    some = tables[np.concatenate([np.arange(10), rng.permutation(10)])[:pairs]]
    p, forecast = some.mean((1, 2)), forecasts(some, alone // (2 * pairs), studies)
    noise = lasting * rng.standard_normal((studies, pairs)) + session * rng.standard_normal((studies, 1))
    low, high = -1., 1.
    for _ in range(40):  # so that the forecast is off by `off` on average, although no chance leaves 0 to 1
        shift = (low + high) / 2
        low, high = (shift, high) if (np.clip(p + shift + noise, 0, 1) - p).mean() < off else (low, shift)
    gaps = rng.binomial(runs // pairs, np.clip(p + low + noise, 0, 1)) / (runs // pairs) - forecast
    half = t.ppf(.975, pairs - 1) * gaps.std(1, ddof=1) / pairs**.5
    return round(100 * np.mean((abs(gaps.mean(1)) + half < margin) & (forecast.mean(1) >= .05)))

for pairs in (10, 20):
    for runs, alone in ((600, 600), (1000, 1200)):
        for lasting, session in ((0, 0), (.05, 0), (.10, 0), (.05, .05)):
            print(pairs, "pairs", runs, "/", alone, "lasting", lasting, "session", session, "| off by 0, 3, 6, 10:", *(says_right(pairs, runs, alone, off, lasting, session) for off in (0, .03, .06, .10)))
for margin in (.05, .075):
    print("margin", margin, [says_right(20, 1000, 1200, 0, lasting, 0, margin) for lasting in (0, .05, .10)])
```

</details>

<details>
<summary>3. Fresh pairs for the main study</summary>

```python
"""How many pairs rule 7 would find for each recorded model, and how many without the 28 tasks of the live trial."""
import json
import random
from collections import defaultdict
from pathlib import Path
from statistics import median
from order_study.databases import database
from study_together import choose

kind = database("workbench").kind
trial = set(json.loads(Path("runs/live-trial/live/settings.json").read_text())["tasks"])
rows = defaultdict(list)
for pair in json.loads(Path("runs/recorded-runs/pairs-at-risk.json").read_text()):
    if pair["database"] == "workbench":
        for model, chance in pair["chance"].items():
            rows[model].append({"database": "workbench", "tasks": pair["tasks"], "error": chance})

def pairs(some):
    return choose(some, kind, 20, 2, .05, random.Random("x"))

now = [pairs(some) for some in rows.values()]
new = [len(pairs([row for row in some if not trial & set(row["tasks"])])) for some in rows.values()]
print(len(now), "models. At least 8 pairs:", sum(len(some) >= 8 for some in now), "| 20 pairs:", sum(len(some) == 20 for some in now), "| median", median(map(len, now)))
print("share with a task of the trial:", round(sum(bool(trial & set(row["tasks"])) for some in now for row in some) / sum(map(len, now)), 2))
print("without these tasks, at least 8 pairs:", sum(n >= 8 for n in new), "| median", median(new))
```

</details>

<details>
<summary>4. Which pairs the 425 come from, and how often turns are right (needs the pilot's replies)</summary>

Give it `inkling` or `lightning`.

```python
"""Pilot: which errors leave the same records as a turn, and how often the turns themselves are right."""
import json
import sys
from pathlib import Path
from live_agents.k1 import NotRecorded
from report_predictions import SETS, pilots_tasks
from study_after_news import foretell, judge_of, timing_of
from study_orders import StudyOrders, run_alone, timed_steps
from study_pairs import Stored, replay

folder = Path("runs/live-pilot") / sys.argv[1]
settings = json.loads((folder / "settings.json").read_text())
model = replay(Stored(folder / "replies.jsonl", settings["model"], json.dumps(settings["options"]), 0))
source, errors, same, right, turns = pilots_tasks("workbench"), 0, 0, 0, 0
for pair in json.loads((folder / "report.json").read_text())["pairs"]:
    tasks = tuple(pair["tasks"])
    if pair["group"] != "risky":
        continue
    judge, timings = judge_of(source, tasks), [timing_of("pilot", source, tasks, n) for n in range(200)]
    for reply_set in SETS:
        try:
            agents = [source.agent(model, task, reply_set) for task in tasks]
            alone = [run_alone(source, agent) for agent in agents]
            if not all(source.done(task, run.said, run.calls, run.changed) for task, run in zip(tasks, alone)):
                continue
            wrong = foretell(source, *alone, timings, lambda: judge).in_error
            orders = StudyOrders(source, tuple(source.agent(model, task, reply_set) for task in tasks), 0, every_order=False)
            after_turns = [orders.ends[orders.end(orders.steps_in_turn(first))] for first in (0, 1)]
        except NotRecorded:
            continue
        ends = [orders.ends[orders.end(timed_steps(orders, timings[n]))] for n in wrong]
        print(*tasks, "set", reply_set, "| errors", len(ends), "| same records as a turn", sum(end in after_turns for end in ends))
        errors, same = errors + len(ends), same + sum(end in after_turns for end in ends)
        right, turns = right + sum(judge(end, [], [], {}) for end in after_turns), turns + 2
print("errors", errors, "same", same, "| turns right", right, "of", turns)
```

</details>

<details>
<summary>5. What the trial says about turns (needs the trial's replies)</summary>

```python
"""Live trial: what the stored runs alone say about taking turns, and what is left to ask."""
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from live_agents.k1 import ReplyLog
from order_study.databases import database
from run_live_trial import FRESH, WHERE, stored_in
from study_after_news import judge_of
from study_orders import new_numbers
from study_pairs import alone_job

FOLDER = Path("runs/live-trial/live")

def turns(tasks):
    stored = stored_in(FOLDER, json.loads((FOLDER / "settings.json").read_text()), ReplyLog(FOLDER / "replies.jsonl"))
    source = database(WHERE)
    tools, judge = source.tools, judge_of(source, tasks)
    alone = [[alone_job((stored, WHERE, task, draw)) for draw in range(FRESH, FRESH + 5)] for task in tasks]
    done = [[source.done(task, run.said, run.calls, run.changed) for run in runs] for task, runs in zip(tasks, alone)]
    right = unknown = left = asked = 0
    for first in (0, 1):
        for one in alone[first]:
            for two in alone[1 - first]:
                changed, numbers, replies = one.changed, {}, 0
                for place, call in enumerate(two.calls):
                    replies += bool(two.thinks[place])
                    reply = tools.call(changed, *tools.renumbered(call, numbers))
                    if tools.told(reply) != two.told[place]:
                        unknown, left = unknown + 1, left + two.replies - replies
                        break
                    numbers = new_numbers(tools, call[0], two.texts[place], reply.text, numbers)
                    changed = reply.changed
                else:
                    right += judge(source.result(changed), [], [], {})
                asked += two.replies
    return right / 50, unknown / 50, sum(done[0]) * sum(done[1]) / 25, left / 50, asked / 50

if __name__ == "__main__":
    report = json.loads((FOLDER / "report.json").read_text())["pairs"]
    with ProcessPoolExecutor(5) as pool:
        rows = list(pool.map(turns, [tuple(pair["tasks"]) for pair in report]))
    right, unknown, product, left, asked = (sum(column) / len(rows) for column in zip(*rows))
    print(f"turns surely right {right:.3f}, not known {unknown:.3f}, product of the runs alone {product:.3f}, overlapping {sum(p['right_ends'] for p in report) / 240:.3f}")
    print(f"requests of the second agent {asked:.2f}, of them after its first news {left:.2f}")
```

</details>

**The forecast from other runs alone:** in the second program of the [review](independent-study-review.md#reproducing-the-exploratory-calculation), replace the numbers 1000 to 1004 by 0 to 2 in both places and leave out the check for 100 runs. The ones and zeros then average 33.3%.
