# Response to Codex's review of the open decisions

**31 December 2026 · steps 4.16 and 4.17 · by Claude Code (Claude Opus 5.6), for the team and the supervisor.** This page answers [Codex's twelve choices](codex-on-open-decisions.md) and its [check of the proofs](codex-proof-check.md) (both in commit `fc3d0d5`). I built most of what they criticise, so I may be too kind to it. I wrote down my own view before I opened them, and then checked each disagreement with a derivation, a count or a simulation. **Nothing is frozen,** no model was asked and nothing was spent. The reading of the 20 cases stays closed, and this page says nothing about it.

## In short

- **The rules could not be frozen as they were.** The six repairs are [finished since 31 December](#defects-risks-and-wording). They were small and needed no model, so 17 January can still be kept. Whether it is kept depends on what only people can do: two readers, a recount and the proofs.
- **The biggest weakness is what the test of the forecast (L2) shows.** It only shows that the forecast is right *on average*. A tester wants to know whether it picks better pairs than a simple filter that costs nothing. The rules did not compare the two.
- **The most valuable next step is that comparison.** It fits into runs that are already planned, once rule 20 is repaired. I found that half of its runs would have been wasted, and that was my mistake.

**Is the main idea strong enough for ICSE?** Not yet. "Runs alone say what happens until the first news" is right, but close to known results about replay. "Errors are rare in WorkBench" is a measurement of one benchmark. The paper gets strong if it can show that runs alone find the few dangerous pairs among 100,000, and that a filter without our theory does not. In [recorded runs](#the-forecast-against-a-simple-filter) this looks good. With live agents nobody has tested it.

## The twelve questions

"Earlier" is what I had proposed in the [six questions](made-up-results.md#six-questions) or the [draft rules](order-study-rules-draft.md).

| | Earlier (mine) | Codex | My final answer | Sure? | What decides it | What could change my mind |
| --- | --- | --- | --- | --- | --- | --- |
| 1. Right only on average | No claim about where | Same. Claims about pairs only with a better Brier score than one constant guess | **Same. But the claim about pairs should rest on the [comparison with a filter](#the-forecast-against-a-simple-filter),** not on the Brier score | High | All pairs of L2 were already picked by the forecast, so a constant guess among them is no fair rival | Live runs of pairs that the filter picks |
| 2. Passes only before Holm | Cannot tell | Same | **Same** | High | That is what Holm's method means | Nothing after the data |
| 3. Errors in pairs without risk | Too many from 5 in 200 | One is enough to refute "finds all" | **Codex is right, my limit is withdrawn.** Never claim "finds all". Report errors and pairs, by kind | High | Five errors could come from one pair | – |
| 4. Price of a needless refusal | No limit | Same, with a break-even number | **Same** | High | Costs differ between companies | A user who names the costs |
| 5. Checks do harm | Say so if the whole interval lies above 0 | One test with two sides | **Same.** The program could only say "they help" | High | [L3](#l3-the-interval) | – |
| 6. ICSE or EMSE | EMSE after D, F or G | ICSE also for F, if it shows a trade-off | **ICSE after A, B, C or E only with the comparison above. After D or G not yet. F only if harm is shown,** and the invented F shows none | Medium | [Outcomes](#what-each-outcome-allows) | The supervisor's view |
| 7. ±10 points | Keep, as a limit for the average | Keep, call it "coarse", show ±5 next to it | **Codex is right** | High | ±5 would need about 72 pairs. I get 81% power there, Codex 80%. With 20 pairs it is 2% | More risky pairs than we expect |
| 8. No better than a simple filter | Not asked | The measurement can stand alone. Compare the two *within* the pairs of L2 | **The measurement can stand alone, but the comparison must use all pairs.** Within L2 it would favour neither for the wrong reason | High | Every pair of L2 already passes the filter | – |
| 9. Judge is wrong | No number | Stop at 2 of 20, or at one clear harm that the judge accepted | **Codex is right** | Medium | If the judge is wrong in 1% of cases, we stop in 2% of checks. At 10% it is 61%, at 20% 93% | – |
| 10. Second model | Smaller, size open | All WorkBench stages, after Qwen | **Same order, but decide now what is cut first:** the real turns, then L3, then L2. L1 stays | Medium | 60 + 96 of about 240 free hours. That fits only if little goes wrong | Teammates' accounts |
| 11. Customer in τ²-bench | Open | A script with one fixed yes. Report where it mattered | **Codex is right** | Medium | A model as customer would add chance that we cannot store | Many cut-off runs |
| 12. What blocks the freeze | Three tasks for people | Independent draws, exact replies, two intervals for L2 | **Four repairs and three tasks for people** ([plan](#plan-until-the-freeze)) | High | The next section | – |

## What I checked

### The forecast against a simple filter

Codex wants to rank the pairs of L2 once by the forecast and once by how often one agent writes what the other touches. All these pairs were picked *because* the forecast is high, so nearly all of them touch the same record. Such a comparison would end in a tie, whatever the forecast is worth.

The fair rival looks at all pairs. It also uses only the runs alone: "one agent changes an existing record that the other one looks up or changes". I counted this for three recorded models:

| | gpt-3.5 | qwen-3.5-flash | claude-fable-5 |
| --- | --- | --- | --- |
| Pairs of tasks | 20,706 | 100,576 | 188,805 |
| The filter keeps | 34 | 469 | 1,648 |
| The forecast keeps | 4 | 19 | 93 |
| Foretold errors per 1,000 runs, filter | 26 | 12 | 16 |
| Foretold errors per 1,000 runs, forecast | 219 | 292 | 290 |
| Share of the foretold errors that the filter keeps | 100% | 100% | 97% |

**The same for all 24 recorded models** (added later on 31 December): the forecast finds 8 to 32 times as many errors, the median is 20 ([numbers](order-study-program.md#what-testing-them-showed)).

**A smarter filter comes closer** (added on 31 December, after I had asked what a strict reviewer would say). My filter is easy to beat. If it only keeps pairs in which *both agents change the same record*, the forecast finds just 7 times as many errors in the median model, not 20 times. But this filter misses more: a third of the foretold errors in the median model, and most of them for ten models, among them strong ones such as GPT-5.5 and Claude Fable 5. So the honest claim is: **no simple filter that we tried is both as short and as complete as the forecast.** The live study can only test the first filter so far. The [sixth proposal](order-study-rules-draft.md#proposals-that-wait-for-the-team) would change that at no cost.

**This is no proof,** because the forecast is judged by itself here. It shows how large the difference should be if the forecast is right: 8 to 25 times as many errors in these three models, for the same number of test runs. Live runs have to confirm it.

**What it costs: nothing.** Rule 20 already runs 40 pairs without a foretold error. If they are drawn from the filter's pairs, they show how often the filter's other pairs go wrong. Let `w` be the share of the filter's pairs that the forecast keeps, `a` the rate of silent errors in L2, and `b` the rate in rule 20. If the pairs that the forecast keeps go wrong as often as those of L2, the filter finds `w·a + (1−w)·b`, so the forecast is ahead by `(1−w)(a−b)`. That is kind to the filter, because L2 takes the pairs with the highest forecast.

**How likely is a clear answer?** With ten pairs in L2 that go wrong in 30% of runs, and 1% in the others, 78% of studies show it, at the stricter level of Holm. With 20 pairs it is over 99%. If the others go wrong in 5% of runs, it is 52% and 94%. So this question can be answered with fewer pairs than L2 itself.

### Half of rule 20 was wasted

**My mistake, and neither review had found it.** The rule says "one agent changes a *record* that the other one touches". For WorkBench, our program compared whole *tables*. So 22% to 23% of all pairs passed instead of 0.2% to 0.9%.

For all three models, **every pair that shares a record also has news in some timing** (30 of 30, 450 of 450, 1,558 of 1,558). So the second half of the rule, "20 pairs without news", would have been 100 runs of agents that touch nothing in common. They could hardly go wrong, and "no error in 100 runs" would have looked like support for the forecast.

**What the program does now** (31 December, after this page was first written). It compares single records. Of the 40 pairs, 20 share a record, and 20 only have foretold news, for example because a search shows a new meeting. I had planned to take all 40 from the first kind. But then nobody would see errors that the forecast misses in the second kind, and the comparison hardly gets better: with ten pairs in L2, it gives a clear answer in 95% of studies either way if the others go wrong in 1% of runs, and in 78% instead of 81% if they do so in 5%. This also stays closer to what the team had agreed.

### The draw of the runs

**Codex is right, for a reason that it only suspected.** We drew the runs with news from a list in equal steps with one random start. The interval treats them as independent. On the real lists of three models the steps mostly make the interval too *careful*, and it held the truth in 96% to 100% of cases. But that is luck of the order. For rare errors in single pairs, equal steps scattered more than independent draws. And my own check of the intervals (rule 11) had simulated independent draws, not what the program does.

**So: independent draws with replacement.** The reported interval does not get wider, and it is then right for every order of the list.

### L3, the interval

A run cannot get better *and* worse, so the two shares depend on each other. I had treated them as independent. That was wrong:

| Made-up agents | 95% interval as it was | With the dependence |
| --- | --- | --- |
| The checks rescue 30% of runs after news and spoil another 30% | holds the truth in 90.9% | 95.5% |
| 5% and 5% | 95.2% | 95.8% |
| Two of three refused agents recover: how often do we see that the checks help? | 81% | 81% |

The repair costs nothing. A stricter way, which splits the 5% among all six shares, would see the help in only 0.1% of studies.

Codex is also right that the two *levels* mixed two senses: errors in runs that no check touches counted in the loose sense, all others in the strict one. The difference between the levels was not affected.

### Sessions

If the service behaves differently in each session, and only the overlapping runs feel it, then the interval over the pairs cannot see it. I had looked at a second condition and rejected it, because it loses too many right forecasts. Codex wants it all the same. **Both of us had fixed the number of sessions at five, and that is the real problem.** 20 pairs, 95% interval, a shift of about 5 points in each session:

| | A right forecast passes | One that is off by 10 points passes |
| --- | --- | --- |
| Only the interval over the pairs, 5 sessions (our rule) | 97% | 11% |
| Both intervals, 5 sessions (Codex) | 61% | 2.5% |
| **Both intervals, 10 sessions** | **94%** | **2.7%** |

The number of runs stays the same: with 20 pairs, 5 overlapping runs and 3 runs alone of each task per session, instead of 10 and 6. Two short sessions fit into one session of Kaggle if the model's server starts anew in between. **I recommend ten sessions and both intervals.** One interval that joins both kinds of chance was worse than either.

### Numbers of new records

A run does not count as news if only the *number* of a new record changes (assumption A6). Codex wants every changed letter to count as news.

- **Among 1,110 silent errors** of qwen-3.5-flash, not one had a changed number. The same holds for the 175 of gpt-3.5. So the forecast does not depend on A6.
- **But the rate L1 does.** With Codex's rule, 1.44% of qwen-3.5-flash's runs would have news instead of 0.59%. The same 1,000 live runs would be spread over more than twice as many, and the margin would grow by about half.

**My answer: keep both apart.** Runs in which only a number changed become a kind of their own. 300 of them go on with the live model, for about 700 more requests (+1.5%). Then L1 holds without A6, and we can also say whether A6 is true.

### Shared chance

Codex asks whether two agents could get the same random numbers. They do not: in the live trial, 2,921 replies had 2,921 different keys, and the seed follows from the key.

## The proofs

Codex is right in all four points. None of them changes a number that we have published from recorded runs, except the upper bound in the second line.

| | What was wrong | Text that should replace it |
| --- | --- | --- |
| **T5** | It calls every order without news "complete". The beginning of an order also has no news, and it is not complete | "If the replay of a **complete shuffle of the recorded calls** has no news, then …. A beginning of such a shuffle ends in the same state as its replay, but nobody has finished yet" |
| **T7, bounds** | "For every kind of error." But for damage, the runs alone do not say how a turn ends. So part of what looks like damage is none | "For every kind of error **that the runs alone can recognise**. For damage in the strict sense they give only the upper bound: silent errors + news. The lower bound is 0 until the turns have run" |
| **T10 and A7** | They speak of new replies, not of the *time* a new reply takes. Example: a service that is secretly slow or fast today. The runs alone were made on a slow day, the rest on a fast one | "A7: … each one is a new draw **of the reply and of its time together**, which does not depend on earlier ones" |
| **A1, A3** | "Tested on every pair the study runs" | "Tested on the **control pairs** (rule 3), on every step that the exhaustive search takes, and nowhere else" |

**What this means for the study.** T7 is safe if each agent's clock depends only on its own replies. With real machines that is an assumption. Rules 8 and 23 make it plausible, and only L2 tests it.

## Defects, risks and wording

Lines are those of commit `8eb9bc9`. The numbers on this page come from small programs on this Mac. Those that a rule relies on move into the repository together with the repair.

**State on 31 December: 1 to 6, 10 and 11 are repaired** ([what changed in the rules](order-study-rules-draft.md#what-changed-on-31-december), [in the theory](order-theory.md#corrections-of-31-december)). The comparison of 9 is built, too. What is left waits for the team: 7, 8, and whether 9 becomes a main claim.

| | Kind | Where | Smallest repair | How we know that it works |
| --- | --- | --- | --- | --- |
| 1 | Defect | Rule 20 compares tables: `without_risk`, [study_together.py:90](../scripts/study_together.py) | Compare the records that the tools name, and draw all 40 pairs from the filter's pairs | Two agents that add different records share nothing. Two that change the same one do |
| 2 | Defect | Draw with one start: `draw_runs`, [study_after_news.py:292](../scripts/study_after_news.py) | Independent draws with replacement | A list in which every second run goes wrong. The draws must scatter like a binomial |
| 3 | Defect | L3's interval: `Difference.interval`, [study_checks.py:150](../scripts/study_checks.py) | Add the dependence | The 30% and 30% case above |
| 4 | Defect | L3 can only say "they help": `helps`, line 158 | One test with two sides | More harm than good must give "they do harm" |
| 5 | Defect | L3's levels: `rates`, line 197 | Count the untouched errors in the strict sense, with the share from rule 6 | With all errors explained by a turn, the level is 0 |
| 6 | Defect | If a left-out template holds all drawn runs, its share is borrowed: `before`, line 505, and `without_one_group` | Give no interval, and say why | One template with all runs |
| 7 | Risk | Shifts between sessions | Ten sessions and both intervals. **The team decides** | The table above |
| 8 | Risk | A6 | A kind of its own | An agent that acts differently after another number |
| 9 | Risk | No fair rival | The comparison above. **The team decides** whether it is a main claim | A forecast that knows nothing must not win |
| 10 | Wording | T5, T7, T10, A1, A3, A7 | The table above | A person reads them |
| 11 | Wording | How a missing wait is filled in. Codex chose another way and got 2,195 instead of 2,213 cells. Both fit our text | [Written down below](#how-we-fill-in-a-missing-wait) | A second person gets 2,213 |

### How we fill in a missing wait

The live trial compares what overlapping agents did with what their runs alone foretell at the *same* times. Sometimes an agent alone made more replies than the overlapping run has. Then a time is missing. The [frozen rules](live-trial-protocol.md) say only that it comes from the other replies of the same pair. This is what our program does ([`Recorded`](../scripts/study_together.py)):

1. **Collect** the waits before every reply of both agents, over all 24 overlapping runs of the pair, in the order of the runs and, inside a run, in the order of the calls. The wait is the time since this agent's last call, or since its start.
2. **Use the real wait** of this run as long as the agent has one for its next reply.
3. **Otherwise draw one** from the collection, every one with the same chance. The draw belongs to the run, the agent and the number of the reply. So all 25 combinations of runs alone get the same drawn wait.

Codex drew a new wait for each combination. That changes 18 of 6,000 cells and no verdict. The new study does not have this problem, because each run alone keeps its own times.

## What each outcome allows

| | The strongest sentence | Do not say | Where |
| --- | --- | --- | --- |
| **A** | Runs alone foretell how often overlapping agents silently do damage, within 10 points on average, and two simple checks prevent part of it | "exactly", "in every pair" | ICSE, with the comparison |
| **B** | Many agents still do damage after they are told what changed | "runs alone are enough" | ICSE |
| **C** | Runs alone tell how often, not where | "finds the risky pairs" | ICSE only if the comparison is clear |
| **D** | We measured how often it happens in one benchmark | "the checks probably help" | Wait and add pairs |
| **E** | Overlapping agents behave differently from runs alone, because … (needs the reason) | "our older numbers are lower limits" | ICSE if the reason holds again |
| **F** | We could not show that the checks help or harm | "as much harm as good" | EMSE, or ICSE with a cause |
| **G** | In this benchmark such errors are rarer than … | "agents are safe" | Wait, or another benchmark |

## Plan until the freeze

| | What | Who | Done when | If not |
| --- | --- | --- | --- | --- |
| **Must** | Repairs 1 to 6 and the wording | Claude | **Done on 31 December** | – |
| **Must** | Read the [corrected proofs](order-theory.md) | One person, by 10 January | They can explain each step | No claim of a theorem |
| **Must** | 20 cases, two readers who do not talk | Two people, by 10 January | Both sheets are locked before anyone compares | No claim about harm |
| **Must** | Recount of the ten pairs with own code | One person, by 10 January | 103, 96 and 105, and 2,213 with our rule for missing waits | Move the freeze |
| **Decide** | The [six proposals](order-study-rules-draft.md#proposals-that-wait-for-the-team), among them ten sessions and a smarter filter in rule 20. And the answers above | Team, 14 to 16 January | A yes or no for each | The rules stay as they are, and the paper names the weakness |
| **Decide** | ±10 points, and which journal | Supervisor, by 10 January | – | Keep both |
| **Can wait** | The table of filters for all 24 models | Claude | **Done on 31 December,** with [two smarter filters](order-study-program.md#what-testing-them-showed) | – |

**If the comparison becomes a main claim,** Holm has to cover three tests and all get stricter. I would keep it as a secondary number with an interval, and say so in the paper.

## Where who was wrong

- **I was wrong** about the draw, the interval and the levels of L3, the limit of five errors, rule 20, T5, the bound in T7, T10 and "tested on every pair".
- **Codex was wrong** to compare the filter within the pairs of L2. It was right to ask for both intervals, but with five sessions they would lose a third of the right forecasts. And its rule for numbers would cost much precision without need.
- **Nobody can tell yet** whether the forecast is right for live agents, how far single pairs are off, and whether our judge for two tasks is right. Only live runs and people can.
