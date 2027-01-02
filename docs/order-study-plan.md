# Study plan: how much does order matter when LLM agents work at the same time?

**Status:** first draft, 24 December 2026, for the team to change. No data has been collected for this study. It is Fallback A in [updated_plan.md](updated_plan.md#8-kill-tests-and-fallbacks). K2 did not pass on the same day, so the agreed rule now makes this the main plan. **On 29 December the team confirmed it and accepted [other rules](order-study-rules-draft.md),** which cover all pairs. They replace sections 6 to 8 of this page. The background, the dates and the weak points still hold, and the [checklist](progress-checklist.md) has the current steps.

## 1. In short

- **Question.** Several LLM agents work on the same records at once. How often does the order of their steps change the result, how much of the change is only the model's own randomness, and how often is the result wrong?
- **What is open.** Others have shown that overlapping agents go wrong when one task depends on the other. One paper also measured how often a task changes what another one sees. I found none that measures how often the *result* is wrong for tasks nobody chose to conflict, or that separates order from randomness in live multi-agent runs.
- **Idea.** Store one reply for every request, then run *every* order on the stored replies. Do this again with fresh replies, ten times. Within one set of replies only the order changes. Between sets only the replies change.
- **Our advantage.** The explorer, the K1 runner and the staged runtime already do this for one set of replies.
- **Most likely result.** It depends on the tools. τ²-bench's tools check before they write, so overlap rarely does damage and a tool complains when it does. WorkBench's tools do not check. There, agents overwrite each other's changes and a tool almost never complains. In a [small pilot](live-pilot-protocol.md#result), live agents did so too, on pairs that we had picked because they are risky. How often it happens for ordinary pairs is what the study has to show.
- **What it needed from the team.** Six decisions, listed in [section 11](#11-decisions-for-the-team). They were made on 29 December.

## 2. Example: a change that disappears

Both tasks come unchanged from WorkBench and share one customer database.

- **Agent A:** "Jamie Davis has moved to lead status. Update the CRM."
- **Agent B:** move software proposals with no reply in three weeks to "lost".

| Order | Jamie Davis ends as |
| --- | --- |
| A, then B | Lead. B's search no longer finds Jamie |
| B, then A | Lead. A overwrites "Lost" |
| B searches, A updates, B updates | **Lost.** A's change is gone and no tool reports an error |

With scripted agents, 25.5% of simulated runs end this way when both agents start together and take realistic times to reply. [A test](../tests/test_order_study_sizing.py) reproduces it.

## 3. What others have shown, and what is left

> **The up-to-date version is [related-work.md](related-work.md)** (25 December 2026).

Searched on 24 December 2026, and again the same day after the pilot, which added the last three rows. This area moves fast, and two of these papers appeared this month. Search again at every go/no-go point.

| Paper | What it already shows | What it leaves open |
| --- | --- | --- |
| [CoAgent](https://arxiv.org/abs/2606.15376) (read in part) | Without coordination 29% of runs are correct, against 100% in turn. A warning in the prompt raises this to 32%. Lost updates leave no trace | An LLM wrote the second task of each of the 15 pairs so that it conflicts with the first. No rate for ordinary tasks |
| [TMerge](https://arxiv.org/abs/2612.14219) (in part) | **36 task groups picked at random** from the same application, and 4 composed to conflict. One task changed what a later one saw in 62% of WorkBench runs, about 20% on OSWorld and AppWorld, and none on WebArena. Over a sweep of start times, nearly a third of runs fail when one task depends on the other | Its failure rate covers only dependent tasks. No split between order and randomness, and no search over all orders. Three to ten groups per benchmark |
| [Khan](https://arxiv.org/abs/2606.17182) (in part) | Stale values in 1%, 35% and 100% of sessions for three workloads | The author says that the workloads were built for this and that the rates are not prevalence |
| [Async-RBench](https://arxiv.org/abs/2610.32429) (abstract) | Late results lower task success from 29.7% to 26.0% | One main agent and its subagents, not several agents on shared records |
| [ChronosAttack](https://arxiv.org/abs/2609.27857), [Hidden Retriever](https://arxiv.org/abs/2610.26310) (abstracts) | The order of tool results changes one agent's decision, beyond noise | A single agent |
| [Agent pull requests](https://arxiv.org/abs/2607.04697) (abstract) | 20% to 42% of overlapping pairs conflict when merged | Text conflicts in git, not agents acting on shared records |
| [Copula](https://arxiv.org/abs/2612.00629) (in part) | When stored replies may be shared between runs, and what that does to the statistics | Not applied to order. **We cite it for the method and do not claim it** |
| [Position paper](https://arxiv.org/abs/2608.18092) (in part) | Calls for a benchmark of agents without concurrency control | No measurement. Good motivation for ours |
| [Atomix](https://arxiv.org/abs/2602.14849) (in part) | Live agents race for the same bookings: 3 to 7 broken rules per run without transactions, none with them | The authors built the conflicting tasks. No comparison with the same agents taking turns |
| [WorkBench Revisited](https://arxiv.org/abs/2606.13715) (in part) | 24 models, up to 98% of tasks done. Its searches return at most five results, and this still trips up strong models. **We cite it for that and do not claim it** | One agent at a time. Not what the limit does when another agent adds a record |
| [Randomness in agentic evals](https://arxiv.org/abs/2602.07150) (in part) | The score of a single run varies by 2 to 6 points, even at temperature 0. Recommends several runs | A single agent. Order plays no part |

**We could claim**

1. How much of the variation in results comes from order and how much from the model.
2. How often overlap makes the result wrong for ordinary benchmark tasks, with an interval, over all pairs instead of a few groups.
3. Results over *every* order of whole tool calls for live agents, not a sample of orders.
4. Which testing method finds such errors with the fewest model calls.

**We must not claim** to be first to show that overlapping agents go wrong, first to pair tasks at random, first to control timing, first to reuse replies, or to know how often this happens in real companies.

**Biggest risk to the novelty.** The authors of TMerge and CoAgent already have the tasks and the runtime, so they could add most of this quickly. Claims 1 and 3 are the hardest for them to copy, because they need repeated reply sets and a full search. Do those first.

## 4. What we already know

These numbers size the study. They are not results, because we picked the tasks and have only one set of live replies.

| Finding | Numbers | Record |
| --- | --- | --- |
| **Two tasks rarely write the same record.** Share of all task pairs, from the benchmarks' reference answers | WorkBench calendar 2.1% of 5,973 pairs. WorkBench CRM 0.6% of 3,159. τ²-bench retail 1.0% of 6,436 | [report](../runs/task-overlap/report.json) |
| **Two random tasks seldom meet, unless the data are small.** Scripted agents, in every order, on the benchmarks' own tools | Retail: 93 of 6,211 pairs (1.5%). Airline: 14 of 1,223 (1.1%). WorkBench: 2,549 of 237,633 (1.1%). AgentDojo: 189 of 1,293 (15%), from none in travel to 54% in banking | [τ²-bench](../runs/original-tasks/tau2.json), [WorkBench](../runs/original-tasks/workbench.json), [AgentDojo](../runs/original-tasks/agentdojo.json) |
| **What can go wrong then depends on the benchmark.** Pairs that can end in records that taking turns never gives | τ²-bench: 3 of the 107 pairs that meet. AgentDojo: 0 of 189. WorkBench: 1,513 of 2,549, among them 1,272 double bookings | same |
| **In WorkBench it might happen often.** Share of runs that end that way if both agents start together, averaged over the pairs that meet | Retail 0.6%, airline 0%. WorkBench 31.1%, or **3.0% without the double bookings** (see the correction below) | same |
| **In WorkBench nobody would notice** | In 30.8 of these 31.1 points, no tool refused a call. In τ²-bench a tool refused one every time | same |
| **Live agents make the same mistakes.** Eight risky pairs and six booking pairs, best model, three reply sets | 6 of the 7 risky pairs that finished can end in records that taking turns never gives, in 1% to 40% of their runs. No tool complained | [pilot](live-pilot-protocol.md#result) |
| **WorkBench's search causes double bookings by itself** | With the original tools, 34 of 36 runs that take turns book twice. If the search shows all meetings, none does, but 33% of overlapping runs do | same |
| **The other agent's change was usually not shown** | In 96% of the runs that went wrong, no tool reply had shown it (89% without the booking pairs). If an agent was shown it before its last change, 98.5% of runs ended in records that taking turns can give | [extra look](../runs/live-pilot/inkling/shown-changes.json) |
| **Two simple checks in the tools would stop most of it** | Refusing writes to a record that changed since the agent saw it stops 67% of the damaged runs in the risky pairs and no double booking. Refusing bookings if the calendar changed stops every double booking, if the search shows all meetings | [replay](write-checks.md#result) |
| **Refused agents recover** | Live, both checks together remove 76% of the damage in the risky pairs and every double booking. All refused agents looked again, and all their runs ended as if the agents had taken turns. One good model, 81 different conversations. With WorkBench's original search the checks do not help | [live test](live-checks-protocol.md#result) |
| **Order often decides who wins** | 8 of 18 live pairs have more than one possible result. For those, two runs differ 8% to 50% of the time | [live](../runs/order-study-sizing/one-reply-set.json) |
| **It rarely damages anything.** Pairs that can end in a result taking turns never gives | Live agents: 0 of 18 pairs and 0 of 6 trios. Scripted agents: 1 of 18 and 1 of 6 | [live](../runs/order-study-sizing/one-reply-set.json), [scripted](../runs/order-study-sizing/scripted-agents.json) |
| **The model's own randomness is large** | Two identical requests get the same decision 57% of the time. 14 of 18 agents changed their mind at least once in ten tries | [K2 on Lightning](../runs/k2-nemotron/report.json) |
| **Repeating all orders is affordable** | A pair makes 12.7 requests when its agents run alone, and 8.1 more if they affect each other | [live](../runs/order-study-sizing/one-reply-set.json) |

- **The scripted agents differ between the benchmarks.** In τ²-bench and AgentDojo they make the calls of the reference answer and do not react to anything. In WorkBench they look once, using the benchmark's own answer program, and then make the changes that were right at that moment. With fixed calls, WorkBench gives 15 pairs that can go wrong instead of 1,513. So 3 of 107 is probably too low for τ²-bench.
- **AgentDojo's 0 of 189 is too low for the same reason.** Workspace tasks 6 and 20 both ask for a lunch at 12:00 if that time is free. The reference answers always book it, so every order gives two lunches. A live agent that comes second should see the first lunch and not book.
- **AgentDojo's data are small.** All 16 banking tasks use one account. Mostly one agent lists payments, messages or files while the other adds one. So its 15% says how small the data are, not how often real tasks meet.
- **Correction from iteration 16: most of the 31.1% may have nothing to do with overlap.** WorkBench's calendar search returns only five meetings and lists new ones last. Tomorrow already has six, so an agent that looks at the whole day never sees the other agent's booking, even if they take turns. The scripted agents saw the whole calendar. The pilot confirms it: live agents double-book in 34 of 36 runs that take turns. Without these pairs, 241 can still go wrong instead of 1,513, and 3.0% of runs instead of 31.1%.
- **Most of WorkBench's damage is one mechanism.** 51 tasks look for "the first time I'm free tomorrow". WorkBench has one calendar and one fixed date, so two such agents both find 13:00 and book it twice. Without the double bookings, 241 of the other 1,277 pairs that meet (19%) can still go wrong. For example, one agent hands Lena's leads to Akira while the other deletes all of Akira's leads.
- **Count kinds of pairs too.** WorkBench makes ten tasks from each of its 69 templates. The 2,549 pairs are only 206 kinds, and 85 of these can go wrong. Averaged over kinds instead of pairs, 14% of runs do.
- **What counts as meeting matters.** TMerge reports that one task changed what a later one saw in 62% of WorkBench runs. It counts anything seen, in groups of tasks. We count only what changes the right answer, a reply or the records, for two tasks at a time.
- **In retail, only tasks of the same customer meet:** 93 of the 104 such pairs, and no others. The 1.5% therefore mostly says how often the benchmark reuses a customer. In the paper, also give the rate among tasks that concern the same customer.
- **The three pairs are mild.** In two of them (28 with 29, 98 with 99), two requests of one customer cover the same two orders. Each agent wins one order, so both requests end up half done. In the third (78 with 113), an order gets a new address and is then cancelled, which harms nobody.
- **Why the benchmarks differ.** τ²-bench's tools check an order's status before every change and refuse the second one. WorkBench's tools accept a meeting at a time that is taken, and a change to a record that someone else has just changed. The lost change in section 2 comes from there.
- **A scripted agent looks once and never again.** Live agents sometimes look twice, and they talk longer between looking and writing. On the risky pairs that finished in the pilot, 19% of live runs went wrong, against 40% of the scripted ones.
- The live zero may flatter the agents. Only 11 of 18 did their task in that run, and an agent that does nothing cannot clash. The scripted agents do their tasks.
- **Correction to iteration 11.** The nine ordering problems in the first live run are real, but none changes the final records beyond what taking turns can give. They are refused calls and writes based on old information.

## 5. Terms

| Term | Meaning |
| --- | --- |
| **Reply set** | One stored reply per request. A new request is sent to the model once, and its reply is kept for that set. A new set asks everything again |
| **Order** | Which agent acts next, step by step. Tool calls run whole, one at a time |
| **Timing** | The order that follows when both agents start together and every reply takes a random time from a measured distribution (median 2 s, 90th percentile 10 s). "Same timing" means the same times for each agent's first, second, third reply and so on |
| **Result** | The final records, ignoring the wording of free text and numbers assigned in order of creation |
| **Taking turns** | One agent finishes before the other starts, in either order |
| **Pairs that meet** | Pairs in which some order changes what an agent reads, or changes the result |

Within a reply set the model is a fixed function, so our full search applies unchanged. Each single run is distributed like a fresh run, but runs in one set share replies. The reply set is therefore the unit of repetition, never the run.

## 6. Questions and measures

| # | Question | Main measure |
| --- | --- | --- |
| **RQ1** | How often can order matter between two ordinary tasks? | Share of all task pairs that meet, next to TMerge's rate for WorkBench |
| **RQ2** | How much of the variation is order, and how much is the model? | **Order effect** = *different* − *same*, where *different* is the chance that two runs with different timing and different reply sets end differently, and *same* is that chance with the same timing and different reply sets |
| **RQ3** | How often does overlap produce a wrong result? | **Excess error** = chance that an overlapping run is unusual, minus the same chance for the worse of the two turn-taking orders |
| **RQ4** | How do you find these errors cheaply? | Model calls until the first error, for each testing method. Also those beyond the runs alone, and tool calls |

- **Order effect.** Zero means that order does not change the chance of any result. A race between two results reaches at most 50 points.
- **Unusual** means not seen when the agents take turns in any of the *other* nine reply sets. Judging against other sets treats a model mistake the same way in both arms, so noise cancels out on average.
- We also report CoAgent's test, whether taking turns with the *same* replies gives the result, so that numbers can be compared.
- **WorkBench offers a second judge.** The benchmark's answer program works on changed records too. So it gives the right records for both turn-taking orders, and a run is right if it ends in one of them. This needs no other live run to compare with. τ²-bench has only fixed answers. It can support a finding but not carry one: in the pilot it called sensible turn-taking runs wrong in 4 of 9 risky or harmless pairs, because the task text left something open.
- **AgentDojo has a check for every task, but it is made for one agent.** If both tasks change something and the agents take turns, it accepts both in 175 of 190 slack pairs and 51 of 55 banking pairs, but in only 1 of 253 workspace pairs and none of 15 in travel. There it wants nothing else to change. So it can support a finding in slack and banking, and it can tell whether an agent did its task alone. In banking tasks 5 and 6 it also accepts an agent that does nothing, so there we also check that something changed.
- **How order acts (part of RQ2).** The log shows whether both agents made the same calls and only the last write differed, or whether one of them read something else and decided differently.
- **Silent errors (part of RQ3).** An error is silent if no tool refused a call and no agent mentions a problem. Refusals are counted automatically. Two people read the agents' last messages independently, up to 100 of them, and we report how often they agree.
- **Was the agent shown the change (part of RQ3)?** *Proposed after the pilot, before any study data.* Before an agent writes, did any reply show it what the other one had done? Each of its calls runs again on records that hold only its own changes. If the reply differs, it was shown something. This is exact and costs no model call. It separates agents that ignore a change from tools that never show it.
- **What would have helped (part of RQ3).** For each error, check offline whether [two write checks](write-checks.md) would have stopped it. The first refuses a write to a record that changed since the agent saw it. [Ten of the 20 servers we surveyed](reply-survey.md) return a time that would allow this, and [seven already have such a check](server-checks.md#result) in a few of their tools. So the check is not our idea. What we add is how much it helps. The second refuses a booking if the calendar changed since the agent looked. *Added on 25 December, before any study data,* because a new meeting is a new record. We also count needless refusals. The [live test](live-checks-protocol.md#result) gave the same numbers as the replay, because every refused agent recovered. So the offline count is enough for a model that recovers. *Proposed on 25 December:* show this for each model on a few pairs.
- **RQ4 methods:** repeated natural runs, a sweep of start times, random orders on stored replies, one switch at a random step (PCT), all orders of one reply set before the next, with and without DPOR, and two methods that first predict errors from the runs alone. All are replayed from stored replies, so they cost no new model calls. If there are too few errors, the target becomes "every possible result". *PCT and prediction were added on 25 December, before any study data* ([methods and first results](order-study-program.md#testing-methods-rq4)).

## 7. Method

1. **Run the benchmarks' own tools.** One adapter stores the benchmark's database, runs its original tool code and restores the database. This replaces hand-written ports, which would not scale to hundreds of tasks. A task stays in only if its reference answer gives the expected end state.
   - WorkBench: 690 tasks. τ²-bench: 114 retail and 50 airline tasks. AgentDojo: 97 tasks. AppWorld (750) if time allows.
   - **τ²-bench is done** ([iteration 13](research-log.md)). 112 of 114 retail tasks and all 50 airline tasks stay in. In retail tasks 64 and 105 the reference answer itself contains a change that the tools refuse.
   - **WorkBench is done** ([iteration 15](research-log.md)). All 690 tasks stay in.
   - **AgentDojo is done** ([iteration 17](research-log.md)). All 97 tasks stay in.
   - BFCL is left out, because each task starts from its own data.
   - WorkBench repeats jobs in other words. Keep one task per job.
   - **Main model: Inkling 2 Small,** picked in the [pilot](live-pilot-protocol.md) by the tasks it does alone, so the choice cannot favour a result. It can do 28 of 28 WorkBench tasks. Nemotron 3 Nano Omni can do 12, mostly because it books meetings without looking at the calendar.
   - **It is too large for a single GPU.** Its weights are public (Apache 2.0), but it needs about 500 GB of GPU memory. So we can use it only through a host, which makes [decision 2](#11-decisions-for-the-team) more urgent.
2. **Run each task alone,** in three reply sets, with the main model.
3. **Find the pairs that meet.** For every pair on one database, run all orders on the stored replies. If no order needs a reply we do not have, the pair is settled without a model call. This gives RQ1 for all pairs at the cost of single runs.
4. **Draw the sample** with a seed committed beforehand: 48 pairs that meet, 16 per benchmark, no task used twice, and only tasks the main model completes alone in at least two of three sets. Add 6 pairs that share no table. Order cannot change their results, so any effect means a fault in our code.
   - **Proposed change, to be decided before any live call.** Sort all pairs first by what the scripted agents can do: book twice, give another result that taking turns never gives, change the final records, or change only a reply. Pairs that meet only with live agents are the last group. Draw a fixed number from each group and weight the groups back. The sorting costs no model call, and the estimate stays fair because the groups are fixed beforehand.
     - τ²-bench needs this because 16 of its pairs, drawn at random, contain none of the three in 6 of 10 draws. RQ3 would have nothing to measure.
     - **Booking pairs get their own group,** because WorkBench's search makes agents book twice even in turn. They run with the original tools like all others. They also run with a search that shows all meetings. That variant is adapted, not native, so it is always reported separately and never enters the main numbers.
     - WorkBench needs it because half of its pairs that meet are the same double booking. There, draw kinds of pairs, each at most once, and then one pair of each kind. That leaves enough: random draws found 51 to 60 pairs that can go wrong, or 30 to 38 without double bookings.
     - AgentDojo has enough pairs for its 16. Up to 29 can be drawn without using a task twice: 11 in workspace, 10 in slack, 8 in banking and none in travel.
5. **Run every order** of each pair in 10 reply sets, asking the model only for missing replies. Repeat with two more model families on the same pairs.
   - **Proposed after the pilot: raise the limit from 100 to 300 requests per pair and set.** A search needed 18 on average, but an agent whose e-mail is gone keeps looking in new ways. If 300 is not enough, run the 1,000 timed runs and ask only for the replies they need. The main measures then still hold, and only the claim about *every* order is lost for that pair.
6. **Confirm.** Every pair with excess error gets 20 fresh reply sets, comparing its worst order with taking turns. A pair counts as an error only if its worst order is unusual more often than taking turns in the fresh sets (exact paired test at 5%, Holm over the pairs tested).

### Size and cost

| Step | Model requests |
| --- | --- |
| Tasks alone: up to 951 tasks, 3 sets | about 18,000 |
| Sample: 54 pairs, 10 sets, 3 models | about 34,000 |
| Confirmation: about 10 pairs, 20 sets | about 4,000 |
| **Total** | **about 56,000** (about 700 million prompt and 20 million reply tokens) |

- **A request is five times larger than first planned.** In the [pilot](live-pilot-protocol.md#result) one had about 12,900 prompt tokens, because WorkBench sends the descriptions of all 27 tools each time. That matters only if we have to pay. At the prices that OpenRouter lists for Inkling 2 Small on 24 December, the whole study would cost about $60 to $240. The other two models may cost more or less.
- At 40 replies a minute this is about 24 hours of running. NVIDIA's free service slowed from about 55 to 8 a minute after roughly 1,000 requests tonight. At that speed it is about 5 days, and one of the two models stopped answering altogether.
- **The sample can cost more than the table says** (added on 25 December). In the [rehearsal](order-study-program.md#a-few-pairs-cost-far-more-than-the-limit) with scripted agents it needs 25,200 to 42,340 requests per model instead of about 11,000, because of three long pairs. Live agents often make several calls in one reply, so we only know after the tasks have run alone.
- **Why 48 pairs and 10 sets.** More pairs help more than more repeats. In a [simulation](../runs/order-study-sizing/precision.json), 48 pairs and 10 sets give a 95% margin of at most 5.3 points on the order effect. With 24 pairs it is up to 7.5, and 20 sets instead of 10 change almost nothing.
- If no pair shows an error, the true share among pairs that meet is below 6.1% (95% confidence).

## 8. Rules fixed before the data

- **One main test each for RQ2 and RQ3:** the average over pairs, with a 95% interval from resampling pairs. The two tests share a 5% error rate (Holm). Everything else is reported as secondary.
- **Order has an effect** if the interval is above zero. **The effect is small** if the interval lies below 5 points. If neither holds, we say that we cannot tell.
- **Models are separate repeats.** A general claim needs the same answer in at least two of three model families.
- **RQ1** gets its interval from resampling tasks, because pairs share tasks. It is reported per benchmark, for all tasks and for tasks the agent completes alone.
- **Timing is checked, not assumed.** Repeat the analysis with equal reply times, one agent three times slower, random start times, and a random choice at every step. None of these needs a model call.
- **Nothing is dropped silently.** Unreadable replies end the agent's turn, as in K1. A pair whose search does not finish is reported as unfinished.
- **No peeking.** Pilot data are not pooled with the main data. The sample size does not change after the draw.
- The adapter, result rule, seed and analysis code are committed before step 4. A second person repeats the main numbers from the raw logs with their own code.
- **Proposed on 25 December, before any study data.** Tests of the [program](order-study-program.md#what-the-tests-showed) showed that two of these rules can mislead. Intervals from resampling pairs are too narrow. And subtracting the *worse* turn makes the excess error up to 8 points too low if the model is noisy, so an error could be called small when it is not. The proposed changes are listed under [details to settle in step 4.16](order-study-program.md#details-to-settle-in-step-416). Nothing is changed yet.

## 9. Go/no-go points

| When | Continue if | Otherwise |
| --- | --- | --- |
| **Start** | The K1 and K2 rule or the team chooses this plan, and we have a host whose replies we may publish | Keep to the main idea, or fix the host first |
| **After the pilot** | Every search finishes, the log reproduces the numbers, and two runs in the same turn-taking order agree at least half the time | Coarsen the definition of "result" once and repeat the pilot. If that fails, stop |
| **After step 3** | 48 pairs can be drawn from three benchmarks without using a task twice. With scripted agents, τ²-bench offers at least 38, AgentDojo 29, and WorkBench at least 51 that can go wrong | Add AppWorld. If that is not enough, publish RQ1 as a short paper |
| **After the first model** | In the 6 pairs that share no table, order changes nothing within any reply set | Find the fault before any other model runs |

**Where the gate after the pilot stands.** The log reproduces every number, and two runs in the same turn-taking order agree in 94% of cases. But one of 24 pairs did not finish within 100 requests, so the gate is not fully passed. A coarser "result" would not help, because the agent asks different questions rather than ending differently. I propose the higher limit from [step 5](#7-method) instead. The team has to agree, because this changes a rule that was fixed beforehand.

### What each outcome would mean

| Outcome | The paper says | Chances |
| --- | --- | --- |
| Overlap errors are common among pairs that meet | Ordinary tasks go wrong too, and here is the rate | Strong for ICSE or ASE |
| Order matters, errors are rare | Agents race but seldom corrupt data. Simple write checks may be enough | Good if the bounds are tight. It questions a current trend |
| Order effect is within noise | A single run cannot tell order from luck, so evaluations need repeats | Best as a registered report or in EMSE |

From section 4, I expect the second outcome for τ²-bench and the first for WorkBench. For AgentDojo I make no prediction, because its scripted agents do not react. Before iteration 15 I expected the second for both. The pilot supports the WorkBench half. It also makes the message sharper: **the damage comes from what the tools show and check, not from agents that ignore each other.** If an agent was shown the change in time, the run nearly always ended as if they had taken turns. And when a tool [refused an outdated change](live-checks-protocol.md#result), every agent looked again and ended well. This rests on two benchmarks, few pairs and one good model, so the study still has to test it.

## 10. Weak points a reviewer will raise

- **Benchmarks are not companies.** Small databases make contact more likely, and tasks written one at a time make it less likely. WorkBench also puts every task on the same day and in one calendar, so double bookings are far more likely than in real life. RQ1 is a rate for these benchmarks only.
- **Ten tasks from one template are not ten tasks.** For WorkBench, resample templates instead of tasks for the intervals, and report the average over kinds of pairs next to the average over pairs.
- **Two agents that do not talk to each other.** Results do not carry over to teams that coordinate. A few trios can show whether more agents change the picture.
- **Whole tool calls.** Tools that can be interrupted halfway may behave worse.
- **Weak models.** Agents that fail their own task cannot clash, so the sample uses only tasks the main model completes alone.
- **A changed request gets a fresh reply.** Part of the difference inside one reply set is therefore still randomness. That is why the main measures compare across sets.
- **Hosted models can change.** Record the model name on every reply and refuse others, as in K1. Use at least one model with public weights at a pinned revision.
- **Replies must be independent.** Check first that the host does not return a cached reply to a repeated request.

## 11. Decisions for the team

**All decided on 29 December** ([answers](team-decisions.md)). The list below is from before.

1. **Is this the main paper?** K2 did not pass, so the rule we agreed on says yes. I recommend confirming it.
2. **Where do the final runs happen?** Reviewers will expect the replies.
   - **Ask NVIDIA** whether the replies may be published with a paper. It costs one e-mail and keeps the current setup.
   - **Use our own GPU.** Ask the institute for one with 24 GB or more, for a model of about 30B parameters in 4-bit form. This Mac has 8 GB, which is too little.
   - **Use Kaggle's free GPUs. I now recommend this.** They are free for about [30 hours a week](https://www.kaggle.com/docs/efficient-gpu-usage). In our [trial](kaggle-trial-protocol.md#result) of 26 December, 4-bit versions of two open models were good enough and fast enough. The whole study would take two to three weeks of free hours per model, and as far as we can tell we may publish the replies.
   - **Groq** leaves the rights to outputs with the customer ([terms](https://console.groq.com/docs/legal/services-agreement)), but its free plan stops at 100 requests a day per model. That is enough for a small public subset only.
   - Mistral's free plan no longer includes the API, and Cerebras now asks for a payment method.
   - **New since the pilot:** the best model, Inkling 2 Small, does not fit on a 24 GB GPU. Either NVIDIA agrees, or we pay a host about $60 to $240, or a smaller model becomes the main one. Nemotron 3.5 Lightning and Qwen3.5-35B-A3B run on Kaggle, but there they do only 17 and 18 of the 28 tasks.
3. **Do we draw the sample by group?** See step 4 in [section 7](#7-method). I recommend it, and it has to be fixed before any live call. WorkBench makes it more important, because half of its pairs that meet are one kind of error. **It has a price:** the averages become less certain ([simulation](order-study-program.md#drawing-by-group-makes-the-averages-less-certain)).
4. **Which route?** See below. I recommend ICSE 2028.
5. **What do we do with WorkBench's booking pairs?** They are half of its pairs that meet, and its search makes agents book twice even in turn. I recommend a group of their own, run with both searches and reported separately (step 4 in [section 7](#7-method)).
6. **Do we raise the limit to 300 requests per pair and set?** I recommend it (step 5 in [section 7](#7-method)). In the [rehearsal](order-study-program.md#a-few-pairs-cost-far-more-than-the-limit) with scripted agents it helped no pair: 51 pairs stay below 100 either way, and three need far more than 300.

### Dates

| Route | Deadline | Advice |
| --- | --- | --- |
| [ASE 2027](https://conf.researchr.org/track/ase-2027/ase-2027-research-track) | Abstract 4 March, paper 10 March 2027 | Too early for three models and an independent check |
| [ICSME 2027 registered report](https://conf.researchr.org/dates/icsme-2027) | 28 April 2027, decision 15 June | The design is reviewed before the results, so a null result is safe. But the main data may be collected only after acceptance, which is probably after the BTech deadline |
| **ICSE 2028** | Abstract 23 June, paper 30 June 2027 ([official call](https://conf.researchr.org/track/icse-2028/icse-2028-papers)) | **Recommended** |
| EMSE | Any time | Fallback for the second or third outcome |

The main runs are now with one full and one smaller model, and nothing is drawn. **On 1 January the freeze moved to 31 January.** The first column shows the plan of 24 December, the last one what changed. Everything from 9 February on stays.

| Dates of 24 December | Work | Since 1 January 2027 |
| --- | --- | --- |
| Until 3 January | K1 and K2 results, team decisions, message to NVIDIA and the institute | Done |
| 4–17 January | Frozen rules, runner for the whole study. All three adapters and the pilot are done | **Until 31 January,** if every check in [step 4.16](progress-checklist.md#part-4-the-study) is done. Otherwise later |
| 18 January – 7 February | Tasks alone, all pairs, RQ1 | **1–8 February.** About 22 GPU hours for the main model, and Kaggle gives about 30 a week, without a promise |
| 8 February | Gate review, as already planned. Draw the sample | The same day, without a sample |
| 9 February – 14 March | Sample runs on three models | One model in full, the second one for WorkBench |
| 15 March – 18 April | Confirmation runs, RQ4, reading of messages, independent recount | Analysis, reading by hand, independent recount |
| 19 April – 30 June | Paper, artifact, supervisor sign-off | The same |

## 12. How this draft was made

The numbers come from [measure_original_tasks.py](../scripts/measure_original_tasks.py), [measure_task_overlap.py](../scripts/measure_task_overlap.py) and [size_order_study.py](../scripts/size_order_study.py). The first one needs the benchmarks, which `scripts/get_benchmarks.sh` fetches into a folder next to the repository (64 MB, all MIT). AppWorld (6 MB, Apache 2.0) can follow later. The live numbers need the reply log of the first live K1 run, which stays on the team's machine. Its hash is in the record. Separate code gives the same results for the six trios.

The pilot's numbers come from [run_live_pilot.py](../scripts/run_live_pilot.py), [report_shown_changes.py](../scripts/report_shown_changes.py), [report_write_checks.py](../scripts/report_write_checks.py) and [run_live_checks.py](../scripts/run_live_checks.py). To read a run by hand, use [read_live_pair.py](../scripts/read_live_pair.py). All five need the replies, which stay on the machine that ran them.

Claude Code (Claude Opus 5.6) searched the literature, wrote the scripts and drafted this plan. The team has not reviewed it yet.
