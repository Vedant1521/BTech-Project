# Team summary: what has been done, and what comes next

**As of 2 January 2027.** This page tells teammates the whole story since the audit of 23 December, without the details of the [research log](research-log.md). Claude Code updates it at the end of every step. The team also has it as an online document, where you can leave comments.

## In short

The code and the claims built on it are repaired. The second live test did not pass, so by the rule we agreed on we write the backup paper. The team confirmed that on 29 December and decided how its main live study is done. A first small live test for that paper worked: with both models we ran, live agents that overlap undo each other’s work. Two simple checks in the tools stop most of that damage, unless a search hides the other agent’s change. Most of these errors can be worked out from runs in which each agent worked alone, so we applied that to public runs of 50 models. In our live trial, two agents that really act at the same time do go wrong, a little more often than foretold, but ten pairs are too few to say how exact the forecast is.

- **Code:** all work is on the branch `fix/u3-monitor-and-claims`. `main` is unchanged. All 48 iterations are finished and on GitHub. The full test suite passes, and one command also downloads what the last failing test needed, the `PASC/` folder.
- **Main idea:** treat two orders of the agents’ steps as the same when every agent *decides* the same, not only when it *sees* the same. We found no paper that builds partial-order reduction on this.
- **First live test (K1):** it needs 3 model requests per decision. The first complete live run gave 1.28. That run does not count, because only 11 of 18 agents did their task and we need 12.
- **Second live test (K2):** it asks whether agents ignore reply fields such as timestamps and revision numbers. The first model did not pass. It had to ignore three of four such fields, and we can show that for only two. Both planned models had to pass.
- **Backup paper:** it measures how often order really matters when live agents work at the same time. The study plan is drafted, and our checker already runs the original tools of all three planned benchmarks. WorkBench’s tools let one agent spoil another’s work without complaining, and live agents do run into this. τ²-bench’s tools complain.
- **The paper asks one question:** can runs of each agent alone foretell what goes wrong when two agents overlap? DPOR goes to the extra material and the BTech report. The supervisor agreed to that.
- **What we need most from the team, by 10 January:** someone who checks three proofs, and two people who read 20 cases. The freeze is planned for 31 January at the latest. All of these checks can start today, and the freeze follows as soon as the last one is done ([what decides the speed](progress-checklist.md)).
- **New on 1 January:** a second main number. It says how many more runs end wrong when agents overlap than when they take turns. With 500 draws of each kind it would show a middling difference for WorkBench’s own tasks in about three of four studies, but hardly ever for other tasks. The user accepted this and nine other points for the draft, and the program has them now. The team can object until the freeze. The two readers and the person who recounts the trial should not open the [report](implementation-report-january.md) before their answers are saved.

## Which files we follow

Several plans have piled up since November. Only the first three rows count today.

| File | What it is for |
| --- | --- |
| [progress-checklist.md](progress-checklist.md) | **Progress.** The one list of all steps, with a cross for the finished ones. The next step always comes from here |
| [order-study-rules-draft.md](order-study-rules-draft.md) | **The rules** of the main live study. Agreed on 29 December, not frozen yet. The parts of 1 January are accepted by the user for the draft, and the team confirms them at the freeze |
| [order-study-plan.md](order-study-plan.md) | **The plan** of the paper that we are writing now: background, dates and weak points |
| [research-log.md](research-log.md) | The diary: every step with its results, mistakes and checks |
| [updated_plan.md](updated_plan.md) | Background: the audit, the novelty analysis and the decision rule of 23 and 24 December |
| [plan.md](plan.md), [milestones.md](milestones.md), [updated_plan_vedant.md](updated_plan_vedant.md), [current_state.md](../current_state.md) | Older plans. We keep them, but take no steps from them |

## Where we started

The audit on 23 December compared the code on `main` (`bc47d97`), the paper draft and the BTech report with `docs/plan.md`. The engineering was solid, but the headline claims were not ready for a top venue.

**Already strong**

- An exhaustive checker (M06) that shares no code with the DPOR explorer, and replay checks (M07).
- A wide set of baselines: persistent, source, optimal, observer-aware, and our own port of Albert et al.
- Hash-checked run records, and honest reporting of negative results.

**Weak**

- The workflows were small, written by us, and run by scripted agents that react to exactly the field being tested.
- We never beat the closest baseline.
- M17 (live agents) had a working harness, but its only committed run is a mock. M11, M16 and M20 were partly done.

**The finding that changed the plan.** If model replies are stored and reused, DPOR saves no LLM calls. On seven workflows it cut up to 23,279,256 schedules to between 1 and 12, yet it needed exactly the same model requests as a full search. So “fewer schedules means fewer paid calls” does not hold, and the paper needs a sharper idea.

The state of every milestone is in section 2 of [updated_plan.md](updated_plan.md).

## What was corrected

Nine errors in the code or in our claims are fixed. The two that matter most are the U3 result and the DPOR explorer, which could miss violations.

| What | What was wrong | What holds now |
| --- | --- | --- |
| U3 “null result” | The monitor could not see the state it checks, so it flagged nothing | 119 of 128 runs break the rule without the added field, and 57 of 128 with it |
| DPOR explorer | Five faults, mostly when an agent makes several tool calls in one reply | Random workflows with a missed violation fell from 1,131 to 0 of 10,000. With one call at a time, from 23 to 0 |
| “10,000 random workflows, 0 mismatches” | That check never reached the DPOR algorithm | Withdrawn from the README, the draft and the soundness document |
| “Exact tie” with the Albert-style baseline | There were losses too | 13 ties and 2 losses |
| RECONTEST comparison | The baseline was not the published method | The old one is renamed, and the published algorithm now runs |
| Reuse table, `invariant_null` | The faulty explorer reported 3 fresh schedules | 21 |
| U2 review counts | The counter matched the tool name `read_review` | 0 and 25, not 128 and 153 |
| Truthfulness check | It never tested anything | It compares each reply with the real state |
| “Uniform” sampling | It is a random walk over the steps that are possible | Relabelled |

The explorer fixes are tested. For agents that make one call at a time there is also a [proof](dpor-for-tool-calls.md), which no person has checked yet. The frozen v2.1 records are unchanged and still verify on the original commit. On 27 December we repeated that run with the repaired code. [Every result that we quote holds](protocol-v2.2.md#result).

**Still open: the BTech report.** It mixes two versions of our code. We [compared every count](btech-report-check.md) in its tables with what the code gives today. Most tables hold, but two main results do not. Four rows on schedule reuse compare different agents, not only different replies, and should go. The real backends save orders in only one of 12 cases today, so the 2.192× speedup belongs to old code. The summary table needs new numbers, and the live Groq and Gemini results have no logs in the repository. The report has not been edited.

## What was built

Forty-eight iterations were finished between 23 December and 2 January. Each one was tested and written up in the research log. Each has its own commits, only 47 and 48 share one.

| # | Built | What it showed | Commit |
| --- | --- | --- | --- |
| 1 | Full search that stores model replies, as a baseline | DPOR saves no model calls against it, but at field level it needs 4 to 36 times fewer tool runs | `796084d` |
| 2 | The published RECONTEST algorithm | It misses the new bug from half of the agent orders in 3 of 6 reuse pairs. One small extension catches all six, so a paper on schedule reuse looks weak | `44fa85f` |
| 3 | The MCP wrapper now passes on violations that an adapter reports | Wrapped adapters could look safe when they were not. No recorded result changed | `fc52050` |
| 4 | The pinned environment: Python 3.12.13 and 60 locked packages | Every earlier result repeats, apart from timing | `d6cb93e` |
| 5 | Six larger workflows from AgentDojo, τ²-bench, BFCL and WorkBench | DPOR finds every hazard and final state with 4 to 57 times fewer tool runs. Scripted agents give 1.96 requests per decision | `6f4edc1` |
| 6 | The live K1 runner, with a hard spending limit | Its tests exposed the five explorer faults | `1d3faae` |
| 7 | K1 set up for Gemini | A stopped run continues without paying for anything twice | `f85ad35` |
| 8 | First live calls, and the K2 test | Google’s free key allows only 20 requests a day, so the run paused after 12 replies | `071d4bc` |
| 9 | A move to NVIDIA’s free service, and a survey of 20 real tool servers | 10 of 20 return a field that can differ between orders. It is always a time that belongs to the record | `ea6e46f` |
| 10 | K2 also tests the “last changed” time | A model must ignore it to pass. One model needs 1,080 requests | `e82b777` |
| 11 | The first complete live K1 run | See the next section | `b356040` |
| 12 | The study plan for the backup paper, with size estimates | 48 pairs of tasks and 10 repeats give a margin of at most 5.3 points | `74bde7d` |
| 13 | τ²-bench’s own retail and airline tools, run unchanged by our checker | Order changes a reply in only 107 of 7,434 pairs of tasks. In 3 of them, some order gives records that taking turns never gives | `ed62db0` |
| 14 | The finished K2 run on the first model. The runner now also stops at the first refusal | It does not pass, so the agreed rule gives the backup paper | `af90738` |
| 15 | WorkBench’s own 27 tools, run unchanged by our checker, with agents that look before they write | Two random tasks seldom touch each other (1.1% of pairs). When they do, WorkBench’s tools often let both spoil the records without complaining | `518e7fc` |
| 16 | The first live run on WorkBench’s own tools, with three free models | In 6 of 7 risky pairs, live agents that overlap can undo each other’s work, and no tool complains. A weaker second model goes wrong in the same ways. WorkBench’s search makes agents book twice even when they take turns | `05ebe13` |
| 17 | AgentDojo’s own tools, run unchanged by our checker | Order can matter in 189 of 1,293 pairs of tasks (15%), because the data are small. No pair goes wrong, but these scripted agents do not react to what they read | `6f71894` |
| 18 | Two write checks, tested on the stored live runs of iteration 16 | One check stops 67% of the damaged runs in the risky pairs, but no double booking. The other stops every double booking, if the search shows all meetings. Three kinds of damage get past both | `f90a40d` |
| 19 | A second look at the 20 surveyed servers: can they refuse an outdated change? | 7 of 20 can. Even in those seven, only 38 of 571 writing tools do it. So the check is not our idea, and the paper can recommend it | `0cf0de4` |
| 20 | Live agents that meet the write checks | Every refused agent looked again. The two checks remove 76% of the damage in the risky pairs, and every double booking if the search shows all meetings | `06d9aaa` |
| 21 | The program for the whole study, for all three benchmarks | With stand-in models it gives the known answers. Its tests question four points of the study plan | `a39834c` |
| 22 | DPOR and prediction as testing methods, with proofs | Runs of single agents foretell 88% to 89% of the damaged runs in the risky pairs. DPOR saves tool calls, but no model requests | `2655754` |
| 23 | Is DPOR complete for agents that call tools? | The textbook version can miss results. Ours is repaired, with a proof | `078efe1` |
| 24 | What 50 models would have done wrong together, worked out from 19,252 public runs of single agents | Such errors are rare (0.03% of the pairs of WorkBench tasks), but all 24 models tested there have them, and we see no sign that better models are safer | `9e3be70`, `5e0d208` |
| 25 | New README, maps of all documents and records, a related-work page and a first draft of the paper | Four rounds of searches found no paper that does the same. The draft is a proposal, and nobody has built its PDF yet | `718010f` |
| 26 | Live runs that ask the model only after an agent was told something new, and a draft of new rules for the study | Such runs end exactly like full ones on all 108 usable reply sets of the pilots, with about a third of the requests | `9d1360f` |
| 27 | The parts that the study’s program lacked for the draft of new rules: agents that really run at the same time, the two write checks on drawn runs, and better margins of error | In a rehearsal with stand-in models on WorkBench’s own tools, overlapping agents went wrong in 30.0% of the runs of five risky pairs, exactly as foretold. The first draft of the rules had several weak places, which are changed now | `7aa986a` |
| 28 | Two open models that we ran ourselves on Kaggle’s free GPUs, and a git tag on every set of frozen rules | Both models are good enough and fast enough: 17 and 18 of the pilot’s 28 tasks, 7.0 and 4.4 seconds per request. The main study could run there at no cost | `9ce8771` |
| 29 | A strict review of our own paper draft, and three checks that it asked for | No measured number of the study was wrong, but three claims were too strong. 23 of 32 points are fixed. The draft would still need a major revision, mostly because the live study is missing | `a647793` |
| 30 | A live trial with two agents that really act at the same time, on Kaggle’s free GPUs | They go wrong in 43% of the runs of ten risky pairs, and 37% were foretold. Ten pairs are too few to say how exact the forecast is. The final records were right in 44% of the runs. How many would be right in turn has not been measured | `6e5cc82` |
| 31 | The forecast is saved before the runs that test it: five sessions, each run alone with its own times, a hash in the log before any overlapping run (step 4.41, first point) | Built and tested with stand-in models. The size of this test still has to be worked out again | `adec123` |
| 32 | Ten pairs for which no error is foretold run in every session, to see whether the forecast misses errors (step 4.41, rule 20) | Built and tested with stand-in models. But in 90% to 98% of such pairs the agents never affect each other, so ten of them say little. 40 pairs with fewer runs each would say more at the same cost | `1b8e082` |
| 33 | 40 such pairs with 5 runs each instead of ten with 20, half of them with agents that do affect each other. And a look at free GPUs | Built and tested. If no run goes wrong, at most 14% of either kind of pair can still show an error, instead of 26%. Kaggle’s free hours are enough without the institute | `4dba572` |
| 34 | Real turns: the same agents, one after the other, to see how much of the damage is the overlap’s fault | Built and tested. On the pilots’ replies, all 228 turns end as in their own report. If both agents book a meeting, it goes wrong in turn, too, because the tool hides new meetings. So every number is given with and without double bookings | `a71d04d` |
| 35 | The main number, how often overlapping agents do damage, with the reply times that each agent really had (step 4.41, rules 5, 6, 16 and 22) | Built and tested. On the live trial’s ten pairs, the forecast with real times says 42% and the one with general times 23%. In the real overlapping runs it was 43%. So real times matter a lot, at least in these risky pairs | `355da19` |
| 36 | What the two write checks cost: new errors, needless refusals and extra replies (step 4.41, rule 9) | Built and tested. On stored live replies it counts exactly what the older program counts: a refused run needs about 2.2 more replies. If an agent gives up, it needs fewer, so the program also shows how the runs spread | `62bfa77` |
| 37 | How large the test of the new forecast has to be (step 4.41) | The agreed number of runs is enough. But if the forecast is off by about 10 points for single pairs, ten pairs can say "right" in only 43% of studies, and 20 pairs in 83%. The live trial hints that this may be so. More runs hardly help | `f8e4f4e` |
| 38 | The study can run on Kaggle in many sessions, and a rehearsal that is stopped by force (step 4.41, rule 23) | Built and tested on one Mac with made-up agents. Three rehearsals were stopped by force again and again, and each ended with the same numbers as a study without a stop. On the way we found six faults that would have stopped or spoiled the study on Kaggle | `9bb7529` |
| 39 | One `.py` file with which a teammate makes a part of the study on their own Kaggle account (step 4.41, rule 24) | Built and tested on one Mac with made-up agents. A study made by five “people” ended with the same numbers as one in one piece, although one part was lost, one ran out of time and in one the server broke down. No Kaggle machine has run such a file yet | `167d751` |
| 40 | Result tables with invented numbers, so that the team can say what would count as a failure (step 4.41) | Built and tested. Seven invented studies can all be told apart. They showed that our rules could call a forecast “right” although it knows nothing about single pairs, and that few risky pairs can cost us both main claims at once. [Six questions](made-up-results.md#six-questions) wait for the team | `c8aeec0` |
| 41 | A rehearsal on real Kaggle machines, without a GPU and without a model (step 4.41) | It works. Three sessions and one teammate’s file gave the same 48,354 numbers as a study in one piece. It also showed two mistakes of ours, which are repaired: we would have mixed up a session that Kaggle had ended by force, and used a folder with an older study | `1f5b019` |
| 42 | A page with 20 cases of the live pilots for two readers, without our label (step 4.16) | Ready. The old tool printed our answer next to every run. A second command compares the two readers with each other and with our judge. Nobody has read the cases yet | `9ebeccf` |
| 43 | Checked Codex's answers to our open questions and its check of the proofs ([page](response-to-codex-decisions.md)) | Mostly right. Six repairs are due before the freeze, among them one mistake that neither review had named. 17 January can still be kept | `03cb720` |
| 44 | The six repairs, and four corrections in the theory ([rules](order-study-rules-draft.md#what-changed-on-31-december), [theory](order-theory.md#corrections-of-31-december)) | Done and tested. No result from recorded runs changes. New: the study also compares our forecast with a simple filter. If the forecast is right, it finds about 20 times as many errors in as many test runs | `24bf5e5` to `0d2fc41` |
| 45 | A check of our own claim: does the forecast also beat smarter filters? And the check of the new random draws ([table](order-study-program.md#what-testing-them-showed)) | Yes, but by less. If both agents have to change the same record, the forecast finds about 7 times as many errors, not 20 times. That filter misses a third of the errors. A sixth proposal would test it with real agents. The new draws fit their formula: the real spread is 0.94 to 1.05 times what it says | `02209f4` to `06ca38b` |
| 46 | Counted all recorded runs again. We had left out 68 usable runs of AgentDojo's Workspace, only because the participants of a meeting came in another order ([what changed](recorded-runs.md#deviations)) | In Workspace, 2.1% of the pairs are at risk instead of 0.63%, and 17 of 22 models have such pairs instead of 8 of 21. Most are harmless, but 12 models book two meetings at one time. WorkBench, our main result, did not change | `5abc77f`, `50b5fba` |
| 47 | A second main number (overlapping against working in turn), and repairs before the freeze ([report](implementation-report-january.md), step 4.42) | Built as a draft, tested on small worlds with exact answers and on WorkBench’s own tools with a stand-in. With 500 draws of each kind it would show a middling difference for WorkBench’s own tasks in about three of four studies, but hardly ever for other tasks. The instructions for the recount and for the two readers are complete. No human check is done | `e85c933` |
| 48 | The ten accepted points, now in the study’s program ([list](order-study-rules-draft.md#accepted-on-1-january), step 4.42) | Built and rehearsed with made-up agents. New are ten sessions instead of five, four groups of pairs, a check whether a reply after news really is a fresh draw, and a check whether another record number changes what an agent does. Six corrections to my own report came out of it ([part 14](implementation-report-january.md#14-after-your-yes)) | `e85c933` |
| 49 | A short [technical test](order-study-technical-test.md) of the study’s program with the real model on Kaggle (step 4.43), and random seeds of its own for every study | Built and rehearsed on this Mac with a stand-in, not run yet. It gets only the 28 tasks of the live trial, and none of its replies counts. While building it, Claude found that the main study would have sent some seeds of our trials once more, and repaired that | not committed yet |

Only iterations 8, 11, 14, 16, 18, 20, 28 and 30 rest on real models, and 18 and 42 use the stored replies of 16. Iterations 1 to 7 use scripted agents, and 13, 15, 17 and 21 use the benchmarks’ own answers. Iteration 24 uses runs of real models that the benchmarks publish, and 22, 26 and 27 use the stored replies of 16. Iteration 29 checks the paper draft against all of these. Iterations 31 to 36 use made-up agents. 34 is also checked on the stored replies of 16, 35 on those of the live trial (30), and 36 on those of 20. 37 makes up whole studies from the runs of 30, and 38 to 41 use made-up agents or invented runs again. 43 to 48 use the published runs of 24 or made-up agents. None of them asked a model.

## What the live tests show so far

K2 can no longer pass as planned, because its first model failed. K1 has no official result yet and will probably fail too. A small test for the backup paper gave its first live evidence.

### K1: is there enough to save?

K1 counts how many different model requests end in the same decision. The main idea only pays off if the median over six workflows is at least 3. These are the numbers of the first complete live run, with Nemotron 3.5 Lightning (235 requests, free):

| Workflow | Requests per decision | If each agent always decided the same | Agents that did their task |
| --- | --- | --- | --- |
| AgentDojo banking | 1.08 | 1.18 | 1 of 3 |
| AgentDojo slack | 1.00 | 1.00 | 1 of 3 |
| τ²-bench retail | 1.40 | 1.83 | 3 of 3 |
| BFCL trading | 1.21 | 1.25 | 2 of 3 |
| WorkBench calendar | 1.54 | 3.17 | 3 of 3 |
| WorkBench CRM | 1.35 | 2.47 | 1 of 3 |
| **Median or total** | **1.28** | **1.54** | **11 of 18** |

- **The run does not count.** The rule fixed beforehand needs 12 agents that do their task. The fallback model named in advance, Nemotron Ultra, was tried next.
- **The Ultra run stopped with two of six workflows complete,** because NVIDIA is not serving that model at the moment. It continues from its saved replies when the model is back. So far it points the same way.

### K2: do agents ignore extra fields?

K2 adds a time, a request number, a revision number and a “last changed” time to the tool replies, one at a time. It then checks whether the agents decide differently more often than they do by chance. A field counts as ignored if we can show that the usual decision becomes at most 10 points rarer. A model must ignore the “last changed” time and two of the other three, and two model families must pass. These are the numbers of Nemotron 3.5 Lightning (1,080 requests, free):

| What changed in the reply | How much rarer the usual decision became | 90% interval | Shown to be ignored? |
| --- | --- | --- | --- |
| “Last changed” time | −2.2 points | −13.4 to +9.0 | Yes |
| Time of the reply | +0.5 points | −8.1 to +9.1 | Yes |
| Request number | +2.7 points | −8.2 to +13.6 | No |
| Revision number | +1.8 points | −10.4 to +14.0 | No |
| Results replaced by an error, to check the test itself | +47.7 points | +23.7 to +71.7 | Noticed, as it should be |

- **The model is too noisy to tell, rather than clearly sensitive.** No field shows a clear effect. But when the model gets the same request twice, it makes the same decision only 57% of the time.
- **The second model was not started.** K2 needs both planned families, so another 1,080 requests could not change the outcome. Trying a third model would be a new decision by the team.
- **One agent did use the added times.** They were its only source for the date of a bill payment, and it used that date in all 50 payments. So such fields cannot simply be removed by hand.

### Do live agents really get into trouble?

The first live run showed nine ordering problems, and all nine are real. For example, three agents read the same order, then two exchange it and one returns it, so whichever goes second is refused. But none of the nine left the records in a state that running the agents one after another could not also produce. In that run, order decided who wins, but it destroyed nobody’s work. The next test shows that it can.

### Live agents on WorkBench’s own tools

**The test.** Two live agents get one WorkBench task each and share the same records. We keep one reply for every request and try every order of their steps. We also start both agents together 1,000 times, with random reply times. The rules were fixed before the run.

**The model.** Three free models first did 28 single tasks. Inkling 2 Small can do all 28, Nemotron 3.5 Lightning 18 and Nemotron 3 Nano Omni 12. So Inkling ran 24 pairs. Lightning, the second best, then ran 15 pairs of its own.

For Inkling, the table shows how often the records end in a way that taking turns never gives, if both agents start together. We picked these pairs because they are risky, so **the numbers do not say how often this happens in practice.**

| What goes wrong | Share of runs |
| --- | --- |
| One agent’s change to a customer is overwritten | 40% |
| Both agents give away the same task, and the last one wins | 38% |
| Both agents book the same free slot (6 pairs, with a search that shows all meetings) | 33% |
| One agent cancels meetings while the other books one, and one of them misses the other’s change | 27% |
| A new customer goes to the wrong person | 16% |
| One of two moves of the same meeting is lost | 10% |
| One agent sees only half of the other’s bulk change | 1% |

Two more risky pairs are not in the table. One showed no problem, and one did not finish.

**Nobody notices.** No tool complained in the pairs that finished. We read all 148 last messages that the agents wrote in such runs, and only one suspects a change from outside. In 96% of these runs, no tool reply had shown the agent the other one’s change. When a reply did show it in time, 98.5% of the runs ended as if the agents had taken turns. We thought of this check after seeing the data, so it is a lead for the study.

**The second model goes wrong in the same ways.** Nemotron 3.5 Lightning finished all 15 of its pairs. Each of its 5 risky pairs has an order that ends in records taking turns never gives, 4 of them in every set of replies. With a search that shows all meetings, overlap makes 3 of its 4 booking pairs book twice. It is less steady than Inkling: two runs in the same order agree in 71% of cases, against 94%.

**Two simple checks would have stopped most of the damage.** We followed the stored runs again and noted which call each check would refuse. The table shows how many of Inkling’s damaged runs are stopped, averaged over the pairs that have any.

| Check in the tools | Risky pairs | Double bookings, if the search shows all meetings |
| --- | --- | --- |
| Refuse a change if the record changed since the agent saw it | 67% | 0% |
| Refuse a booking if the calendar changed since the agent looked | 9% | 100% |
| Both | 76% | 100% |

Lightning gives nearly the same result. In the risky pairs, both checks together also refuse a call in 11% of Inkling’s runs without need. And some damage gets past both. For example, an agent that cancels all meetings with a person misses one that was booked after its search. This replay could not show whether an agent recovers after a refusal.

**Live, refused agents recover if the tools show them what changed.** Inkling went on from the same runs with the checks switched on. Every agent that was refused looked again first, and all these runs ended as if the agents had taken turns. Of 9,850 damaged runs, 403 are left. A broader check, which also refuses an outdated cancellation, leaves 32. This is one good model, and only 108 different conversations stand behind the refusals.

**Two warnings.** If the search hides a new meeting, a check does not help. With WorkBench’s own search, 95% of those runs still end with a double booking, and in one case a check did harm. And a refusal should probably say what has changed, because some agents looked again only at what was still the same.

**Real servers have such a check, but few of their tools use it.** 7 of the 20 servers in our survey can refuse an outdated change. Even in those seven, only 38 of 571 writing tools do it. So the check is not our idea. We can say how much it helps, what it costs, and what agents do after a refusal.

**A correction to iteration 15.** WorkBench’s own calendar search returns only five meetings, and new ones come last. So live agents book twice in 34 of 36 runs even when they take turns. Those double bookings say little about overlap.

**The method is nearly ready.** The report can be worked out again from the stored replies, and two runs in the same order agree in 94% of cases. But one of 24 pairs did not finish: one agent deletes an e-mail, and the other keeps looking for it. The plan now proposes a limit of 300 requests per pair instead of 100.

## The main idea, and what is really ours

Today's partial-order reduction treats two orders as different as soon as an agent *sees* something different. We want to treat them as the same when every agent *decides* the same, with a measured bound on what that can miss.

**Example.** A routing agent reads `{"eligible": ["S1","S2"], "generation": 7, "trace_id": "ab3"}`. If another agent first touches an unrelated server, the reply has generation 8 and a new trace ID. Every existing method explores both orders. If the choice depends only on `eligible`, one order is enough.

| Claim | Free to claim? | Closest work |
| --- | --- | --- |
| Concurrent agents have race conditions | No | Several 2026 papers |
| Checking every interleaving of agent programs | No | [CoAgent](https://arxiv.org/abs/2606.15376) |
| Tool-result order changes a decision, beyond noise | No, for one agent | [ChronosAttack](https://arxiv.org/abs/2609.27857), [Hidden Retriever](https://arxiv.org/abs/2610.26310) |
| Two steps depend on each other only if someone observes it | No | [Albert et al.](https://docta.ucm.es/entities/publication/7b979ee4-44d9-42e1-b9d2-c5d9e05e8369/full) |
| Old schedules can miss bugs in a new version | The idea is taken | [RECONTEST](https://valerio-terragni.github.io/assets/pdf/terragni-icse-2015.pdf) |
| Reusing stored model replies | No | [TMerge](https://arxiv.org/abs/2612.14219), [Copula](https://arxiv.org/abs/2612.00629) |
| First DPOR for LLM agents | Yes, but weak on its own | None found |
| DPOR that keeps what agents see cannot lower model cost once replies are stored | Yes | None found |
| **Orders are equal when agents decide the same, with a tested error bound** | **Yes, the main paper's claim** | None found |
| **Order separated from the model's own randomness, over every order, with live agents** | **Yes, the backup paper's claim** | TMerge covers part of the setting |

"None found" means that our searches found nothing. It is not proof, and several papers were read only in part.

**The biggest risks:** a reviewer could call the main idea a mix of two known ones, value-centric DPOR and approximate reduction. The authors of CoAgent and TMerge could also get here first, because they already have the tasks and the runtime.

## How we decide which paper to write

The rule was agreed on 24 December, before K1 or K2 had a result, and its thresholds do not move.

| K1: at least 3 requests per decision? | K2: do agents ignore the added reply fields? | Survey: do at least half of real servers return such fields? | Then we write |
| --- | --- | --- | --- |
| Yes | Yes | It does not matter | **The main paper:** orders are equal when agents decide the same |
| No | Yes | Yes | **The main paper, narrower:** only for tools that return such fields |
| No | Yes | No | **The backup paper:** how much does order matter for live agents? |
| It does not matter | **No, this is what happened** | It does not matter | **The backup paper** |

**K2 did not pass, so the rule gives the backup paper,** whatever K1 says. The survey no longer decides. It stands exactly at its threshold: 10 of 20 servers, judged by one reader. The team confirmed the direction on 29 December.

**The backup paper** first asked how much of the difference between runs comes from order and how much from the model’s own randomness. Since 29 December it asks whether runs of each agent alone can foretell what goes wrong when two agents overlap.

**First numbers for it.** Our checker now runs the tools of τ²-bench, WorkBench and AgentDojo unchanged. It tried every pair of tasks, in every order wherever the two touch a common record. No model is involved: the scripted agents follow the benchmarks’ own answers. In WorkBench they first look up what is right at that moment. The small live test above shows how live agents differ.

| Pairs of tasks where… | τ²-bench retail | τ²-bench airline | WorkBench | AgentDojo |
| --- | --- | --- | --- | --- |
| All pairs checked | 6,211 | 1,223 | 237,633 | 1,293 |
| Order changes a reply or the records | 93 (1.5%) | 14 (1.1%) | 2,549 (1.1%) | 189 (15%) |
| Order changes the final records | 50 (0.8%) | 7 (0.6%) | 2,459 (1.0%) | 6 (0.5%) |
| Some order gives records that taking turns never gives | 3 | 0 | 1,513 (0.6%) | 0 |

**In WorkBench nobody would notice.** 1,272 of the 1,513 pairs are double bookings. Two agents look for the first free slot tomorrow, both find 13:00 and both book it, and the tool accepts both. When the agents of the 2,549 pairs start together, 31% of the runs end in such records, almost always without a refused call. In τ²-bench a tool refused a call every time.

**The double bookings should count for little.** WorkBench has one calendar and one fixed date, and its search hides new meetings even from agents that take turns. Without them, 241 pairs are left that can go wrong, in 3.0% of the runs instead of 31%.

**AgentDojo’s data are small, so order matters more often there.** Mostly one agent lists payments, messages or files while the other adds one. The 0 in the last row is too low, because these scripted agents do not react to what they read. For example, two tasks ask for a lunch at 12:00 if that time is free, and the scripted agents book it in any case. Only live agents can tell.

In the two larger benchmarks, two random tasks seldom touch each other, so pairs drawn at random would mostly show nothing. So the agreed rules look at all pairs instead of drawing some, and report double bookings apart.

**The program for the study is ready, and its tests question four points of the plan.** The planned error margins are too narrow. The planned formula can hide errors of up to 8 points if a model is noisy. Drawing by group makes the averages less certain. And a few long pairs could use most of the requests. The agreed rules avoid all four.

**A proposal for the centre of the paper.** As long as no agent is told anything new, runs of single agents already show how the agents end together. We can prove that. The benchmarks publish such runs, so we worked out what 50 models would have done wrong together, without asking any of them.

- **Rare, but in every model.** In WorkBench, 0.03% of the pairs of tasks can end wrong although both agents did their task right alone. All 24 models tested there have such pairs. In such a pair, 29% of the overlapping runs end wrong.
- **About a third is clear harm:** two meetings at one time, or a change that is lost. Nearly half is mild.
- **Some of these errors could also happen in turn.** In the risky pairs of our live test that is so in 425 of 1,130 errors of Inkling and in none of 430 of Lightning. So taking turns would not prevent every one of them.
- **We see no sign that better models are safer.** But 24 models are too few to rule out a weak relation.
- **The two write checks would stop 82% of these errors.** A third check stops all errors of two agents of this kind, with a proof.
- **The margins of error are a little too narrow.** 95% intervals should hold the true value in 95% of samples. For the main rate, ours do so in only 88%. We give wider ones next to them. The live study will use better ones: in made-up studies they typically hold the true value in 94% of cases, and the plain ones in 88%. If all errors come from one kind of task, it will give none.

**The main live study.** What an agent does after it was told something new, only the model knows. But a live run can start at that point. The [agreed rules](order-study-rules-draft.md) build on this. They cover all pairs of tasks and need about 55,300 requests with Qwen3.5-35B-A3B on Kaggle’s free GPUs, a little over two weeks of free hours. (Agreed on 29 December were 49,300. The rest came on 1 January.) A second model gets a smaller study.

**What changed after a second opinion.** Codex reviewed our plan, and Claude checked its points. Our test of the forecast had used reply times from the very runs that it was compared with. Now the forecast is saved before the agents overlap. Pairs for which no error is foretold are tested as well, and the same agents also take turns, so that we see how much of the damage is the overlap’s fault.

**Target:** ICSE 2028, with the abstract due on 23 June and the paper on 30 June 2027, by the official call.

## What needs a person on the team

The [decisions](team-decisions.md) are made. The jobs below cannot be done by Claude alone. The first ten, apart from the three that are done, have to be finished before the rules are frozen, planned for 31 January.

- [x] **Decide where the final runs happen, and the other five points.** Done on 29 December: Kaggle’s free GPUs.
- [ ] **Check the proofs of T5, T7 and T10** in the [theory](order-theory.md), by 10 January. The design of the study rests on them. T11 is new and can wait until 16 January.
- [ ] **Read the [report of 1 January](implementation-report-january.md)** and say where you disagree, by 16 January. The user accepted its ten points for the draft, and on 2 January chose [100 and 330 runs](order-study-rules-draft.md#accepted-on-1-january) with another number instead of 150 and 150.
- [ ] **Read 20 cases of the live pilots** without seeing our label, by 10 January. Two people, on the Mac that holds the replies. The page is ready, and there is a [handout](pilot-reading-handout.md) to send. A third person decides where the two disagree. Then they write down what counts as clear harm, as mild and as none.
- [x] **Read Kaggle’s [terms](https://www.kaggle.com/terms) and [rules of use](https://www.kaggle.com/aup).** The team sees nothing in them against our project (31 December).
- [x] **Ask the institute for a GPU.** We will not get one, so we stay with Kaggle ([what else is free](free-gpus.md)).
- [ ] **Two teammates: open a Kaggle account of your own** and verify your phone number, by 31 January. If we need more hours, you get one `.py` file for [your part](free-gpus.md#when-teammates-run-a-part). Never share a token or a password.
- [ ] **Say yes or no to the [proposals](order-study-rules-draft.md#proposals-that-wait-for-the-team) that are still open,** 14 to 16 January. They came out of Codex’s review. Without an answer, the rules stay as they are.
- [ ] **Answer two questions,** best with the supervisor, by 10 January. How large must a mistake of the forecast be to change what a tester does? And if the forecast is no better than a simple filter, is the measurement alone still worth a paper?
- [ ] **Recount the ten pairs of the live trial** with other code, 14 to 16 January. Send that person only the [handout](live-trial-recount-handout.md), the [definitions](live-trial-recount-timing.md) and the two reply files. They must not have seen our results.
- [ ] **Look at the [made-up result tables](made-up-results.md),** answer the six questions there and say what would count as failure, 14 to 16 January. About an hour.
- [ ] **Correct the BTech report.** The page [btech-report-check.md](btech-report-check.md) names one change for every table that needs it. Also add the raw Groq and Gemini logs, or take those numbers out.
- [ ] **Review [explorer.py](../src/dpor_explorer/explorer.py).** Every version of the paper depends on the five fixes, and no teammate has checked them or the proof.
- [ ] **Check the [survey table](reply-survey.md) as a second reader.** It no longer decides the direction, but the paper will still use it. The same goes for the new table of servers that can refuse an outdated change.
- [ ] **Repeat the reading of the live tests.** Claude judged by hand why the runs went wrong and what the refused agents did. A second person should do the same with [read_live_pair.py](../scripts/read_live_pair.py), on the Mac that holds the replies.
- [x] **Agree to a new download of the `PASC/` folder at revision `ae1ee63`.** Done on 26 December: 5.5 MB, together with a few files of the project Sieve.
- [ ] **Compare the trading workflow with the original benchmark.** It was rewritten by hand from the public sources. The other five are already checked: their replies differ from the originals only in empty fields, field order and shortened texts.
- [ ] **Read CoAgent, TMerge, Khan and Copula in full.** They are the closest work, and they were read only in part.
- [ ] **Rebuild `paper_prewrite/main.pdf` with LaTeX.** It still shows the old claims.
- [x] **Decide whether the repository stays public.** Decided on 24 December: it stays public for now.

## Where everything is, and how to run it

Everything except the raw model replies is on GitHub, on the branch [fix/u3-monitor-and-claims](https://github.com/Vedant1521/BTech-Project/tree/fix/u3-monitor-and-claims). To set it up and run all tests:

```bash
git fetch origin
git switch fix/u3-monitor-and-claims
uv sync --locked --all-extras
PYTHONHASHSEED=0 .venv/bin/python -m pytest -p no:cacheprovider -q -rs
```

Without downloads, 749 tests pass and 177 are skipped. With all downloads, 925 pass and 1 is skipped.

| File | What it holds |
| --- | --- |
| [updated_plan.md](updated_plan.md) | The audit, the main idea, the novelty analysis, the decision rule and the dates |
| [research-log.md](research-log.md) | Every iteration with results, corrections and limits |
| [k1-protocol.md](k1-protocol.md), [k2-protocol.md](k2-protocol.md) | The fixed rules and commands of the two live tests |
| [reply-survey.md](reply-survey.md) | What 20 real tool servers return |
| [soundness-theorem.md](soundness-theorem.md) | The proof sketch and the correction about the five explorer faults |
| [m19-claim-decision.md](m19-claim-decision.md) | The corrected numbers |
| [order-study-plan.md](order-study-plan.md) | The backup paper’s study plan, with the dates |
| [live-pilot-protocol.md](live-pilot-protocol.md) | The rules and the result of the small live test on WorkBench |
| [write-checks.md](write-checks.md) | The rules and the result of the two write checks |
| [live-checks-protocol.md](live-checks-protocol.md) | The rules and the result of the live test with these checks |
| [server-checks.md](server-checks.md) | Which of the 20 servers can refuse an outdated change |
| [order-study-program.md](order-study-program.md) | How the study’s program works, what its tests showed, and nine details to settle before the study |
| [order-study-technical-test.md](order-study-technical-test.md) | The rules of the short test that shows whether the program works with the real model. None of its runs counts |
| [recorded-runs.md](recorded-runs.md) | The rules and the result of the count over public runs |
| [order-theory.md](order-theory.md), [dpor-for-tool-calls.md](dpor-for-tool-calls.md) | The statements with their proofs. No person has checked them yet |
| [order-study-rules-draft.md](order-study-rules-draft.md) | Draft of new rules for the live study. The team has to accept or change it |
| [related-work.md](related-work.md) | What others have done, what is new here, and what we must not claim |
| [paper/](../paper) | The first draft of the paper, with generated numbers and tables |
| [scripts/get_benchmarks.sh](../scripts/get_benchmarks.sh) | Downloads the pinned versions of WorkBench, AgentDojo and τ²-bench (64 MB, all MIT). Two options fetch their public runs, and the files of PASC and Sieve (5.5 MB) |
| [progress-checklist.md](progress-checklist.md) | Every step from the first milestone to submission, with a cross for the finished ones |

- **Model replies stay on the Mac that ran the tests.** NVIDIA’s trial terms may not let us share them, so only the reports are in the repository.
- **API keys are never committed.** Each person puts their own key in a `.env` file, which git ignores.

## Timeline

What the user asked Claude Code to do from the first audit on 23 December 2026 to 2 January 2027, in this order.

| Request | What was done | Outcome |
| --- | --- | --- |
| Go through the repo, map what is done, search for close papers, write a new plan | Audit of code, draft and report. Literature search and novelty analysis | [updated_plan.md](updated_plan.md), with the new main idea |
| Fix the errors | U3 monitor, counters, baselines and wrong claims corrected, with new tests | The U3 “null result” became 119 of 128 violations |
| Put it on a new branch and push it | New branch `fix/u3-monitor-and-claims`, scanned for secrets | On GitHub. `main` untouched |
| Work through the plan step by step, log and test everything | Iterations 1 to 3: cached full search, RECONTEST, MCP wrapper | DPOR’s saving is in tool runs, not in model calls |
| Install the environment | Iteration 4: Python 3.12.13 and 60 locked packages | All results repeated |
| Port larger workflows | Iteration 5: six workflows, chosen by a rule fixed before measuring | First warning that the saving is about 2 times, not 3 |
| Build the live test | Iteration 6: the K1 runner | Five faults in the DPOR explorer found and fixed |
| Use Gemini, without paying | Iterations 7 and 8: setup, first live calls, K2 built | The free key allows 20 requests a day, so the run paused |
| Should K1 and K2 decide together? Use free services only | Joint decision rule, then a move to open-weight models on NVIDIA’s free service | Rule fixed before any result |
| Go ahead | Iteration 9: survey of 20 real tool servers | 10 of 20 return a field that differs between orders |
| Add the “last changed” time to K2 | Iteration 10: a fourth field, and a stricter rule | Fixed before any K2 call |
| NVIDIA key is ready | Iteration 11: first complete live K1 run, K2 started | Median 1.28 against 3. The run does not count |
| Push, and say what comes next | All nine live ordering problems checked by hand | All real, but none damaged the final records |
| Draft the backup plan | Iteration 12: literature search, size estimates, study plan | [order-study-plan.md](order-study-plan.md) |
| Summarise everything for the team, download the benchmarks, then do what should come next | This document, then iterations 13 and 14: τ²-bench’s own tools, and the end of the first K2 run | K2 did not pass, so the rule gives the backup paper |
| Install the packages for the next benchmarks | Iteration 15: WorkBench’s own tools, with agents that look before they write | 1,513 pairs of tasks can end in records that taking turns never gives, mostly double bookings |
| Run the live test | Iteration 16: three free models on single tasks, the best one on 24 pairs, and the bad runs read by hand | Live agents that overlap can undo each other’s work, and almost never does a tool complain |
| Push everything, and say which plan we follow | Seven commits scanned for keys and raw replies, pushed, and tested from a clean copy | All 16 iterations are on GitHub. The plan’s next step is AgentDojo’s own tools |
| Make one list of all steps, finished and open | Every step from the first milestone to submission, with a cross for the finished ones | [progress-checklist.md](progress-checklist.md). It also marks what the team has to do or agree to |
| Push the list, then go on with the next task | Pushed. Step 4.5: the second model’s live runs. Step 4.7, iteration 17: AgentDojo’s own tools | The second model goes wrong in the same ways. In AgentDojo, order can matter in 15% of the pairs |
| Test both write checks | Step 4.8, iteration 18: rules fixed first, then the stored live runs followed again with two checks in the tools | Each check stops one kind of damage. Together they stop 76% in the risky pairs, and every double booking if the search shows all meetings |
| Test all three checks with live agents | Step 4.9, iteration 20: rules fixed first, then Inkling went on from the stored runs with the checks switched on | Every refused agent looked again, and most of the damage is gone, unless the search hides the change |
| Check the 20 servers while that runs | Step 4.10, iteration 19: the public code of all 20 servers, with every finding read twice | 7 of 20 servers can refuse an outdated change, but only in few of their tools |
| Push, then build the program for the whole study | Step 4.15, iteration 21: the program, tests with known answers, and a full rehearsal with stand-in models | It works. No real model was asked. The team’s six decisions come next |
| Push, then go on alone with the plan, test every step, and learn good habits from two other repositories | Iterations 22 to 26: testing methods, proofs, public recorded runs, new README and maps, literature, a draft of the paper, cheaper live runs and a draft of new rules | A main result that needs no model requests. The team now has to look at the direction, the rules and the proofs |
| Build the missing parts of the study’s program, write a detailed README, and try Kaggle’s free GPUs | Iteration 27: the missing parts are built. Iteration 28: two open models on Kaggle, and tags on the frozen rules | The main study could run at no cost, and as far as we can tell we may publish those replies. The team decides |
| Push, finish the last checks, and repair the test that fails | Step 2.11: one command downloads the missing files of two other projects. Step 4.16: both long checks were started again, but stopped halfway | No test fails any more. The longer check now goes on after a stop instead of starting again. Both were finished on 27 December |
| Start both checks again, bring all status pages up to date, and keep this summary as a file, too | Both checks are finished, and with them iteration 27. The first pages of the older plans now say that they are old | The better margins of error mostly work. A second program found a gap in the draft of our rules, which is closed now. Our tests noticed all 119 planted mistakes. This summary is now a page in the repository, and a test fails if it gets older than the research log |
| Make every step easy to find in the checklist, then review the draft (5.13), then run the live trial (4.39) | The steps stand in the order of their numbers, with a table “Now” at the top. Iteration 29: round 1 of the strict review | Three claims are weaker now. The live trial went to Kaggle, see the last row |
| Do another task while the live trial waits for a GPU | Step 2.12: the December run, repeated with the repaired code by rules that we fixed first | Every result that we quote holds. One table in the BTech report shows older code and needs new numbers |
| Check the other tables of the BTech report | Our part of step 2.10: every count in the report next to what our code gives at three versions | The report mixes two versions of our code. Two main results no longer hold, and the team has to decide what to change |
| Do more work from the checklist, and audit old steps against today’s code and the new direction | Step 2.17: the main numbers of the finished steps next to their records, and 25 stored results repeated with today’s code | No result changed. Four sentences were out of date and are corrected. Two long results are still to be repeated |
| Has the live run finished? | Iteration 30: the results fetched, checked with a second program and written up | Agents that really act at once do go wrong. How exact the forecast is stays open |
| Push, then check the size of the forecast test in the draft of new rules | Part of step 4.16: the chance in the live trial split into its sources, and the size worked out in two ways | The gap of 6 points may well be chance. 71% of that chance comes from having only five runs alone of each agent. The draft now plans 600 runs alone instead of ten per task, for about 1,000 requests more |
| Write a one-page overview of the open decisions | Step 4.11: [team-decisions.md](team-decisions.md), with options, costs, recommendations and what waiting would cost | Ready for a meeting of the team. Two of the six decisions fall away if the team takes the draft of new rules |
| Check Codex’s second opinion on the main study, without changing code, rules, checklist or paper | Step 4.11: [the response](response-to-independent-review.md). Its numbers are right, and so are most of its objections, also to work of Claude. Its new design needs two repairs, and both had missed that fresh risky pairs are scarce | Waits for the team and the supervisor |
| Add the skills of Google’s PaperOrchestra for writing the paper | It has no skills, only a program that needs paid models. Its way of working is now [our own skill](../.claude/skills/paper-orchestra/SKILL.md), with eight rules replaced. [AGENTS.md](../AGENTS.md) tells every AI agent to use it | On all branches. The paper itself is unchanged |
| Update the plan after the supervisor left it to the team, then begin with the code | Step 4.11: the decisions, the [agreed rules](order-study-rules-draft.md), the [checklist](progress-checklist.md) and all pages that repeated old dates or claims. Then iteration 31, the first piece of code | Decided. The rules are not frozen yet |
| Do the edits follow only the accepted recommendations? | The commits of 29 December compared with the [recommendations](response-to-independent-review.md#what-i-recommend), line by line | Yes. Four smaller points were missing and are added. The supervisor agreed that DPOR stays out of the main paper |
| Begin with the code | Iteration 32: pairs for which no error is foretold (step 4.41) | Built and tested. Ten such pairs say little, so Claude proposes more pairs with fewer runs each |
| Use 40 pairs, and find GPUs without the institute | Iteration 33: rule 20 with 40 pairs, and a [page about free GPUs](free-gpus.md) and NVIDIA’s terms | Built. Kaggle is enough. The e-mail to NVIDIA is sent, without an answer so far |
| Use only Kaggle for now, let teammates run parts with one `.py` file, and add a `.env.example` | The decision and [how teammates can help](free-gpus.md#when-teammates-run-a-part), and an [example](../.env.example) with the names of all keys | Written down. The `.py` file is built since 31 December |
| Push, then build the real turns | Iteration 34: rule 21 in the study’s program | Built and tested. No model was asked |
| Push, then build the main number (L1) | Iteration 35: rules 5, 6, 16 and 22 in the study’s program | Built and tested. No model was asked |
| Push, then count what the write checks cost | Iteration 36: rule 9 in the study’s program | Built and tested. No model was asked |
| Push, then work out the size of the forecast test again | Iteration 37: made-up studies from the live trial’s runs, also for pairs that are off and sessions that differ | The number of runs stays. With only about ten pairs we must expect “cannot tell” |
| Push, then make the study run on Kaggle in several sessions | Iteration 38: sessions that stop in time, and a rehearsal that is stopped by force | Built and tested on this Mac. No Kaggle hours were used, and no model was asked |
| Push, then build the one `.py` file for teammates | Iteration 39: the file, the check of what comes back, and a rehearsal with five “people” | Built and tested on this Mac. [Steps for the teammate](free-gpus.md#when-teammates-run-a-part). Nobody has to run anything before the freeze |
| Push, then build the made-up result tables | Iteration 40: a page with seven invented studies and six questions, and the script that will print the real tables | Built and tested. The team needs about 45 minutes for it, between 14 and 16 January |
| Push, then rehearse on Kaggle | Iteration 41: a small made-up study on private pages of our Kaggle account | Step 4.41 is finished. No GPU hours were used, and no model was asked |
| Push, then build the reading sheet | Iteration 42: 20 cases of the pilots without our label | Ready for two readers. It stays on the Mac that holds the replies |
| Check Codex’s answers in depth, decide what follows, and start coding | Iterations 43 to 45: my answer to Codex, six repairs, four corrections in the theory and a comparison with a simple filter | Done and tested. Nothing is frozen. The team decides about six proposals |
| Count AgentDojo’s runs again | Iteration 46: all recorded runs counted from the start, and every number that depends on them corrected | Only one of seven databases changed. The main result stays |
| The provisional decisions after the January review: develop a second main number, size it, and prepare the repairs | Iteration 47: the [report](implementation-report-january.md) with ten questions | With 500 draws of each kind it would show a middling difference for WorkBench’s own tasks in about three of four studies, but hardly ever for other tasks. Nothing is frozen |
| “Accept all ten” | Iteration 48: the ten points are in the rules’ draft and in the program, and the whole study is rehearsed again | Tested with made-up agents. Nothing is frozen |
| “Use 100 and 330”, and go as fast as the quality allows | The runs that test another record number are split 100 and 330 instead of 150 and 150. The planned dates are now the latest dates | In the program and the draft. It costs 26 to 129 requests more, and not the same as Claude had said. Nothing is frozen |
| Push, then build the short test with the real model | Iteration 49: the [rules](order-study-technical-test.md) and the program of the test. While building it, Claude found that the main study would have used some random seeds of our trials again, and repaired that | Rehearsed on this Mac with a stand-in. The test itself has not run yet |

**What comes next:** a short technical test with the real model on Kaggle, which counts for nothing. Side by side, the team reads the ten accepted points and objects where it disagrees. People check the proofs and 20 cases, and recount the live trial. Then the rules are frozen, planned for 31 January, and the study’s own live runs can start.
