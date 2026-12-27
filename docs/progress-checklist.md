# Project checklist: what is done and what comes next

**As of 27 December 2026.** Every step of the project in one list, from the first design to the submitted paper. Details stay in the linked documents.

**This is the only progress list that we follow.** Older plans, such as [milestones.md](milestones.md), are kept for reference. The [research paper checklist](research-paper-checklist.md) is something else: points to check while editing the paper.

## Now

| Order | Step | State |
| --- | --- | --- |
| 1 | **4.40 Proposal: a second, larger live trial** ([Part 4](#part-4-the-study), last step) | Waits for a yes. Not needed if the main study uses the same model |
| 2 | **5.13 Strict review of our paper draft** ([Part 5](#part-5-paper-and-submission), last step) | Round 1 is done. Round 2 comes before the submission |
| Any time | **4.11 Six decisions of the team** ([Part 4](#part-4-the-study)) | Most urgent for the team, best before 17 January. The main study waits for them. **[One-page overview](team-decisions.md)** |

**How to read it**

- `[x]` is a cross: the step is done. `[ ]` is still open. A step that is only partly done stays open, and the text says what is missing.
- **Team** marks a step that needs a person. Claude Code does the others.
- **Proposal** marks a step that nobody has agreed to yet. It starts only after a yes.
- Claude Code updates this list and the [team summary](team-summary.md) at the end of every step. It may adjust the plan while working, but says so first. Every change goes into the [last table](#changes-to-the-plan).
- The steps stand in the order of their numbers. Numbers never change, and a new step goes to the end of its part. So the order of the work is not the order of the numbers. The table "Now" says what comes first.

## Where we are

| Part | Dates | State |
| --- | --- | --- |
| [1. First version](#part-1-first-version) | 28 November – 15 December 2026 | 15 of 21 milestones done, 6 partly |
| [2. Check and repair](#part-2-check-and-repair) | until 10 January 2027 | Code repaired, and the proof extended. The team's review and the old numbers are open |
| [3. Go/no-go tests](#part-3-gono-go-tests) | planned for 11 January – 7 February, done early | Decided: we write the backup paper |
| [4. The study](#part-4-the-study) | until 18 April 2027 | **We are here,** preparing it |
| [5. Paper and submission](#part-5-paper-and-submission) | 19 April – 2 July 2027 | A [first draft](../paper) exists as a proposal |

- **Finished last:** the size of the forecast test (part of 4.16), the live trial (4.39), the check of the tables in the BTech report (our part of 2.10), the repeat of the December run (2.12), round 1 of the strict review (5.13) and the program for the new rules (4.16, second point) on 27 December, and before that, on 26 December, the missing files for our tests (2.11), the trial on Kaggle (4.38) and the tags on the frozen rules (2.16).
- **Waiting for the team:** most urgent are the decisions in step 4.11 ([overview](team-decisions.md)), with the [draft of new rules](order-study-rules-draft.md) at hand. After that the readings by hand (4.6 and 4.35), the checks of our proofs, our code and our tables (5.3, 2.9 and 3.9), the closest papers (5.1) and the BTech report (2.10), which needs corrections in several tables.

## Part 1: First version

These are the milestones of the [first plan](milestones.md). They gave us the checker and a first paper draft. The evidence is in the [research log](research-log.md) and in the [audit](updated_plan.md#2-what-is-complete).

**Design, 28 November – 6 December**

- [x] **M01 State the claim.** It has changed since then, see [Part 3](#part-3-gono-go-tests).
- [x] **M02 Challenge the novelty.** [Ten earlier works](m02-challenge-matrix.md) compared. Step 2.2 repeated this more widely.
- [x] **M03 Trace the incident by hand.** Three legal orders, and one of them publishes an outdated route.
- [x] **M04 Choose outside cases.** Two of six accepted: PASC (two agents on shared Git) and Sieve (RabbitMQ on Kubernetes).
- [x] **M05 Freeze the pilot model.** Passed the first design review.

**Pilot and correctness, 6–9 December**

- [x] **M06 Exhaustive reference.** A separate search that tries every order and shares no code with DPOR.
- [x] **M07 Exact replay.** A run can be saved, restored and continued with the same result.
- [x] **M08 Check each swap.** 3 of 12 proposed swaps are shown to be safe. The other 9 are rejected.
- [x] **M09 Compare search methods.** Every sound method finds the same bugs as the full search in all 13 cases.
- [x] **M10 Paired reply pilot.** One extra field in a reply changes what a scripted agent does next.

**Evidence and comparisons, 7–15 December**

- [ ] **M11 Outside workflow.** Partly done. The full PASC task could not be run in a second order, because its workspace was not published ([details](m11-pasc-qualification.md)). Steps 4.2, 4.3 and 4.7 use outside tools instead.
- [x] **M12 Freeze the protocol.** [Version 2.1](protocol-v2.1.md). Its weak point: we wrote the test cases ourselves.
- [x] **M13 Coverage and cost.** No bug missed in 15 cases. They are too small to show that DPOR saves time.
- [ ] **M14 Reply fields and decisions.** Shown for scripted agents only. The live test in step 3.7 could not tell. Set aside.
- [x] **M15 Caching.** When it pays off depends on the computer: after 34 to 35 runs in December, after 6 in the [repeat](protocol-v2.2.md), and in one of three test suites never.
- [ ] **M16 Shared Git.** The tools work, but DPOR saved nothing in the recorded runs. Set aside.
- [ ] **M17 Live agents.** The code works, but the old runs have no logs in the repository (step 2.10). Part 4 replaces them.
- [x] **M18 Ranking.** It brought no gain, so we dropped it.

**Claim and writing, 14–15 December**

- [x] **M19 Decide the claim.** The speed claim was withdrawn, by a rule fixed beforehand ([decision](m19-claim-decision.md)).
- [ ] **M20 Independent reproduction.** The stored results verify, but nobody outside the coding has repeated them. Continues in step 5.7.
- [ ] **M21 Paper.** Two drafts exist and contradict each other (step 2.10). The new paper is [Part 5](#part-5-paper-and-submission).

The [December roadmap](updated_plan_vedant.md) (steps 1–9) and the [teaching roadmap](first-paper-roadmap.md) cover the same ground.

## Part 2: Check and repair

Phase P0 of the [updated plan](updated_plan.md#9-work-plan).

- [x] **2.1 Check the code, the draft and the BTech report against the plan.** [Eleven problems](updated_plan.md#3-corrections-needed-before-anything-else) found.
- [x] **2.2 Compare with the closest papers.** Parts of our first claim were already taken ([analysis](updated_plan.md#6-novelty-analysis)).
- [x] **2.3 Repair the U3 test and the wrong statements.** Three of four are corrected. The fourth is step 2.10.
- [x] **2.4 Add a stronger baseline** that merges equal states and stores decisions (iteration 1). With stored decisions, DPOR saves no model requests.
- [x] **2.5 Add the published RECONTEST method** (iteration 2). Our own version had carried that name wrongly.
- [x] **2.6 Pass on violations that a tool adapter finds itself** (iteration 3).
- [x] **2.7 Repeat the results in the pinned environment** (iteration 4).
- [x] **2.8 Fix five faults in the DPOR explorer** (iteration 6). It could miss bugs. Since the fix, it missed none in 40,000 random test runs.
- [ ] **2.9 Team: review [explorer.py](../src/dpor_explorer/explorer.py).** Every version of the paper depends on it, and no teammate has checked the fixes. The new paper uses two of its search modes, `FIELD_RW_DPOR` and `SOURCE_DPOR`. In two small runs they used 333 of its 681 lines of code, so start with those, and with [lasting.py](../src/dpor_explorer/lasting.py).
- [ ] **2.10 Team: correct the results in the BTech report.** The report mixes two versions of our code, and two of its main results no longer hold.
  - [x] Compare every count in its tables with our code, at several versions ([result](btech-report-check.md), 27 December). Four rows on schedule reuse should go. Today, DPOR saves orders on only one of the 12 real backends. The summary table needs new numbers.
  - [ ] Team: find the raw Groq and Gemini logs, or remove the live numbers.
  - [ ] Team: decide on the other changes. The page names one for every table that needs it.
- [x] **2.11 Download the parts of `PASC/` and `sieve/` that our tests read** (26 December, after the user's yes). 49 files at their pinned versions, 5.5 MB instead of the 286 MB of both projects. One command fetches them: `scripts/get_benchmarks.sh --outside-cases`. The test that had failed since 23 December passes now, and so do the five that were skipped. On these cases, December's code and the repaired explorer give the same results. Without the two folders, these six tests are skipped and none fails.
- [x] **2.12 Repeat the December test run with the repaired explorer** and store it as [version 2.2](protocol-v2.2.md) (27 December). Every result that we quote holds. Three internal counts broke our rules, because of a repair, and changed no result. Times depend so much on the computer that they carry no claim.
- [x] **2.13 Extend the soundness proof.** Proved for agents that make one call at a time and cannot block each other, which is all that the order study needs. The textbook proof has a gap for tool calls: one unrelated call can make a conflict disappear. We have a small example, a remedy and a proof ([dpor-for-tool-calls.md](dpor-for-tool-calls.md)). In 4,226 groups of recorded agents the textbook search [missed nothing](dpor-for-tool-calls.md#how-often-it-matters), so the remedy is a guarantee and not a gain. Several open calls at once and locks stay tested, not proved. A person has to check the proofs (step 5.3).
- [ ] **2.14 Rebuild `main.pdf`** from the corrected draft, after 2.10. Needs a computer with LaTeX.
- [x] **2.15 Update the README and tidy the documents** (iteration 25). The README opens with the question and the results, failures included. Two maps lead to every [document](README.md) and every [record](../runs/README.md). Tests check the links, the maps and the step numbers, and that no key or raw reply gets into the repository. Since 27 December the [team summary](team-summary.md) is a page here, too, and a test fails if a status page is older than the log.
- [x] **2.16 Put a git tag on every set of frozen rules** (26 December, [table](README.md#the-frozen-rules)), so that anyone can check that the rules are older than the results. All eleven sets have one now. A test checks that they still read the same. Only one of the sets was on GitHub before its first result. For the others an outsider has to trust our dates, so in the main study the tag goes to GitHub first (step 4.16).
- [ ] **2.17 Audit the finished steps** (asked for by the user, 27 December, [log](research-log.md)). Do their numbers still match today's code and records, and does the new paper still need them?
  - [x] Compare the numbers in this list with their records. Four sentences were out of date and are corrected (M15, 2.16, 4.28 and one in the updated plan). A [test](../tests/test_finished_steps.py) now compares them every time.
  - [x] Repeat the short results with today's code: 20 reports, about 36,000 values. One note about a missing reply differs, and no result does. [One program](../scripts/repeat_results.py) does this for 28 reports.
  - [x] See which of December's code the new paper runs: the repaired DPOR explorer, and a small function that writes requests in one fixed form. Swap checks, caching, ranking, live agents and the old backends (M08, M14 to M18) belong only to the first version.
  - [ ] Repeat the long results, too. Five of seven are done and no result changed, among them the main count of the recorded runs with 9,164 values. The textbook DPOR search and the random workflows were stopped halfway.

Steps 2.10, 2.12 and 2.14 concern the BTech report and the old draft. The new paper does not use those results.

## Part 3: Go/no-go tests

Phase P1 of the [updated plan](updated_plan.md#9-work-plan). These tests decided which paper we write.

- [x] **3.1 Port six larger workflows** from public benchmarks (iteration 5).
- [x] **3.2 Build the live K1 test,** with its [rules](k1-protocol.md) fixed first (iterations 6 and 7). K1 asks whether our first idea could save enough model requests.
- [x] **3.3 Agree how K1 and K2 decide together** (iteration 9, [rule](updated_plan.md#how-k1-and-k2-decide-together)).
- [x] **3.4 Survey 20 real tool servers** (iteration 9, [result](reply-survey.md#result)). 10 return a time that can differ between orders, mostly when a record was last changed.
- [x] **3.5 Run K1 on a live model** (iterations 8 and 11). It reached 1.28, and we need 3. The run does not count, because only 11 of 18 agents did their task and the rule asks for 12.
- [ ] **3.6 Get an official K1 result.** The fallback model did two of six workflows, then NVIDIA stopped serving it. The result can no longer change the decision, so nothing waits for it.
- [x] **3.7 Run K2 on the first model** (iterations 10 and 14, [result](k2-protocol.md#result-of-the-first-family)). K2 asks whether agents ignore fields such as times and IDs. It did not pass, because the model is too noisy to tell.
- [x] **3.8 Apply the rule.** It gives the backup paper: how much does order matter when live agents work at the same time? The team still has to confirm it (step 4.11).
- [ ] **3.9 Team: a second person checks the [survey table](reply-survey.md#result)** and the [table of step 4.10](server-checks.md#result). Needed before we cite them.
- [ ] **3.10 Check the last three ports against the original tools.** Banking and slack are done: they behave like the originals (step 4.7). Trading is left. Either a person compares it by hand, or we download its benchmark, BFCL, which needs a yes. Only the K1 numbers depend on it.

## Part 4: The study

The backup paper's [study plan](order-study-plan.md). Two live agents get ordinary tasks on the same records. We run every order of their steps and measure how often order changes the result, and how often the result is wrong.

**4a. Prepare, until 17 January**

- [x] **4.1 Write the study plan** (iteration 12).
- [x] **4.2 Run τ²-bench's own tools in our checker** (iteration 13). Order can matter in 107 of 7,434 pairs of tasks. Only 3 can go wrong, and then a tool always refuses a call.
- [x] **4.3 Run WorkBench's own tools** (iteration 15). Order can matter in 2,549 of 237,633 pairs. Without double bookings, 241 can go wrong, and the tools rarely complain.
- [x] **4.4 Small live test on WorkBench** (iteration 16, [result](live-pilot-protocol.md#result)). In 6 of the 7 risky pairs that finished, one agent can undo the other's work. No tool complained.
- [x] **4.5 The same test with a second model,** Nemotron 3.5 Lightning ([result](live-pilot-protocol.md#the-second-model-lightning)). All 15 of its pairs finished. This weaker model goes wrong in the same ways: 4 of 5 risky pairs in all three sets, and 3 of 4 booking pairs.
- [ ] **4.6 Team: repeat the reading of the live runs** of steps 4.4, 4.5 and 4.9 with [read_live_pair.py](../scripts/read_live_pair.py). So far only Claude Code has read them. This works only on the Mac that holds the replies.
- [x] **4.7 Run AgentDojo's own tools in our checker** (iteration 17). Order can matter in 189 of 1,293 pairs. With scripted agents none of them goes wrong, but these agents do not react to what they read. Only live agents can tell.
- [x] **4.8 Test on the stored runs which write check would have helped** (iteration 18, [result](write-checks.md#result)). Refusing a change to a record that changed since the agent saw it stops 67% of the damaged runs in the risky pairs, but no double booking. Refusing a booking if the calendar changed stops every double booking, if the search shows all meetings. Three kinds of damage get past both.
- [x] **4.9 Test these checks with live agents** (iteration 20, [result](live-checks-protocol.md#result)). The two checks remove 76% of the damage in the risky pairs and every double booking, if the search shows all meetings. A broader calendar check also stops an outdated "cancel all meetings". Every refused agent looked again and ended as if the agents had taken turns, and nearly all told their user. This is one good model.
- [x] **4.10 Look at the 20 surveyed servers again** (iteration 19, [result](server-checks.md#result)). In 7 of them a tool can refuse an outdated change by version, in 2 more only by comparing the old content. Even in those 7, only 38 of 571 writing tools can. So the remedy exists outside benchmarks, but it is not usual.
- [ ] **4.11 Team: make six decisions** ([one-page overview](team-decisions.md), [background](order-study-plan.md#11-decisions-for-the-team)). Two of them fall away if the team takes the draft of new rules (4.16).
  - [ ] Is the backup paper now the main paper? DPOR would then be one of its testing methods (step 4.28), not the headline.
  - [ ] Where do the final runs happen, so that we may publish the replies? **Claude Code recommends Kaggle's free GPUs,** because the trial in step 4.38 worked. But the pilot's best model does not fit there. The other ways are to ask NVIDIA, to ask the institute for a GPU, or to pay a host about $60 to $240.
  - [ ] Do we draw the pairs by group?
  - [ ] Is ICSE 2028 the target?
  - [ ] Do double bookings get their own group?
  - [ ] Does the limit rise from 100 to 300 requests per search?
- [x] **4.12 Team: answer two questions that no plan covered.** There is enough time for the BTech report, so it sets no date here. The repository stays public for now. (Answered by the user on 24 December.)
- [ ] **4.13 Choose two more models** from other families, by the tasks they can do alone. The two we tried besides Inkling did only 18 and 12 of 28. Needs the host from 4.11. If that is Kaggle, Nemotron 3.5 Lightning and Qwen3.5-35B-A3B are ready (step 4.38).
- [ ] **4.14 Check that the host sends a fresh reply to a repeated request.** The statistics depend on it. For the two models on Kaggle this is shown (step 4.38). The program does this in its stage `service` (step 4.16), before any other request.
- [x] **4.15 Extend the live test's runner to the whole study** (iteration 21, [description](order-study-program.md)). It covers all three benchmarks, the draw and the analysis. With stand-in models it gives the known answers. The tests also showed that two rules of the study plan can mislead us and that two of its settings [cost more than expected](order-study-program.md#what-the-tests-showed). DPOR as a testing method is left for step 4.28.
- [ ] **4.16 Freeze the rules:** what counts as a result, groups, seed, limit and analysis. Commit them, put a git tag on the commit, and push both before the first request. Nine [open details](order-study-program.md#details-to-settle-in-step-416) have to be settled here.
  - [x] A [draft](order-study-rules-draft.md) by Claude Code (iteration 26), built around steps 4.35 and 4.36. It covers all pairs instead of 48 for about 38,000 requests, and no longer needs two of the six decisions in 4.11.
  - [x] The program for it (iteration 27, [description](order-study-program.md#the-new-rules-as-a-program)), tested with stand-in models. Building it showed [where the first version of the draft would have failed](order-study-rules-draft.md#what-changed-since-the-first-version).
  - [x] Check the size of the forecast test (question L2) again after the live trial (27 December, [numbers](order-study-program.md#what-testing-them-showed)). With few pairs it would often have ended without an answer. More runs alone repair that for about 1,000 requests. The program does it already.
  - [ ] Team: change the draft or accept it. Then the freeze.
- [ ] **4.17 Go or no-go: may the study start?** Only if the team chose this paper and we may publish the replies. If the runs happen on Kaggle, the study's program must first learn to work there in sessions of at most 12 hours, as the trial's scripts already do (step 4.38).

**4b. Every task alone, then all pairs, 18 January – 7 February**

- [ ] **4.18 Run every task alone, three times,** with the main model. Up to 951 tasks, about 18,000 requests.
- [ ] **4.19 Find all pairs that can affect each other,** on the stored replies. This answers RQ1: how often can order matter between two ordinary tasks?
- [ ] **4.20 Search for new papers again.** Repeat this at every go/no-go point. Last done on 25 December ([related-work.md](related-work.md)). We found no paper that foretells errors of overlapping agents from runs alone, but every single idea of ours has an older relative.
- [ ] **4.21 Go or no-go on 8 February: are there 48 usable pairs?** If yes, draw them, plus 6 control pairs that cannot affect each other. If not, add the AppWorld benchmark or publish RQ1 as a short paper.

**4c. Main runs, 9 February – 14 March**

- [ ] **4.22 Run the pairs with the main model,** ten sets of replies each.
- [ ] **4.23 Go or no-go: order must change nothing in the control pairs.** If it does, find the fault before any other run.
- [ ] **4.24 Repeat with the two other models.** About 34,000 requests for all three.

**4d. Confirm and analyse, 15 March – 18 April**

- [ ] **4.25 Confirm every pair with errors** on 20 fresh sets of replies. About 4,000 requests.
- [ ] **4.26 RQ2: order or luck?** How much of the difference between runs comes from order, and how much from the model's own randomness?
- [ ] **4.27 RQ3: how often is the result wrong?** Did a tool or an agent notice? Was the agent shown the other one's change? Would a write check have helped?
- [ ] **4.28 RQ4: which testing method finds the errors with the fewest requests?** With and without DPOR. This is where our explorer enters the paper.
  - [x] Build the methods and try them on the stored replies of the pilot (iteration 22, [result](order-study-program.md#testing-methods-rq4)). DPOR saves no requests, only tool calls. Counted from nothing, predicting an error from runs of single agents takes 10 and 11 requests in the median, against 33 and 20 for natural runs. It finds the error in 14 of 16 pairs.
  - [ ] Answer the question with the main runs.
- [ ] **4.29 Repeat the analysis with four other timings,** to see whether the result depends on ours.
- [ ] **4.30 Team: two people read up to 100 final messages** independently and note whether an agent saw the problem.
- [ ] **4.31 Team: someone recounts the main numbers** from the raw logs with their own code.
- [ ] **4.32 If time allows: a few groups of three agents.**
- [ ] **4.33 Proposal: test the checks live with more models.** So far only one good model has shown that it recovers. Best inside the main study, on the pairs with confirmed errors.
- [ ] **4.34 Proposal: let the agent pass the version itself,** as almost all real tools do. Does it pass the right one, and how often does it leave out a check that is optional?

**4e. Steps added since 25 December**

- [ ] **4.35 Work out from public recorded runs what overlapping agents would have done wrong.** The three benchmarks publish runs of about 50 models, and most overlap errors can be foretold from runs of single agents (step 4.28). No model is asked, and it costs nothing.
  - [x] Count them (iteration 24, [result](recorded-runs.md#result)). It can carry the paper. In WorkBench, all 24 models have pairs that are right alone and go wrong together, although neither agent could notice. These pairs are rare (0.03%), and we see no sign that better models are safer. Two simple checks in the tools would stop 82% of these errors, and a third one provably stops all of them.
  - [ ] Team: a second person repeats the [reading by hand](recorded-runs.md#read-by-hand) and confirms which errors do real harm.
- [x] **4.36 Ask the model only from the first news on** (iteration 26, [description](order-study-program.md#asking-only-after-the-first-news), [proof](order-theory.md#t10-ask-the-model-only-from-the-first-news-on)). Until an agent is told something new, its stored replies say what it does. So a live run can start there. A few hundred such runs then give the rate of errors over all pairs. On the pilots' 108 usable reply sets, both ways end the same every time.
- [ ] **4.37 Proposal: go on from the runs that WorkBench publishes.** This would show what 24 known models do after news, for about 800 to 1,400 requests per model. The program is ready and tested without a model. It needs a paid host, so **the team decides.** For one of the 24 there may be a free way: Qwen3.5-Flash is the hosted version of Qwen3.5-35B-A3B, which runs on Kaggle. Ours is a 4-bit version, so this would only be an approximation.
- [x] **4.38 Small trial on Kaggle's free GPUs** (iteration 28, [rules and result](kaggle-trial-protocol.md#result)). **It works, at no cost.** Nemotron 3.5 Lightning does 17 of the pilot's 28 tasks at 7.0 seconds per request, and Qwen3.5-35B-A3B does 18 at 4.4 seconds. Both pass the limits that we had fixed. The whole study would take two to three weeks of free hours per model, and as far as we can tell we may publish the replies. Our own seeds give separate replies, but the same seed does not bring a reply back.
- [x] **4.39 Live trial: two agents that really act at the same time** (iteration 30, [rules and result](live-trial-protocol.md#result)). **They do go wrong, but we cannot tell how exact the forecast is.** In 240 runs of ten risky pairs, 43% ended wrong without anybody being told anything new, and 37% were foretold. The difference of 6 points has a 95% interval from −2.6 to 14.7, and the rules asked for ±10. The model was Qwen3.5-35B-A3B on Kaggle's free GPUs, for two and a half hours.
  - [x] Fix the [rules](live-trial-protocol.md) before the first request. The live pilot has only three pairs with a forecast for this model, too few for a test. So the pairs come from 28 other tasks, for which the [public runs](recorded-runs.md) of the same model's hosted version foretell errors.
  - [x] Write the program and test it with a stand-in model, whose forecast has to be exactly right.
  - [x] Rehearse it on a Kaggle machine without a GPU, then run it.
  - [x] Check the result a second way and write it up. A second program finds the same errors in all ten pairs.
- [ ] **4.40 Proposal: a second, larger live trial.** Same question, with new rules, fresh replies, and more pairs or more runs alone. To give a clear answer it has to be as large as question L2 of the [draft of new rules](order-study-rules-draft.md): with ten pairs, 600 runs together and 30 runs alone of each agent. That is about 8,000 requests or 6.5 free GPU hours. **Recommendation:** if the team takes the new rules and this model, L2 of the main study answers the same question, and this step is not needed.

## Part 5: Paper and submission

19 April – 2 July 2027.

- [ ] **5.1 Team: read the closest papers in full.** CoAgent, TMerge, Khan and Copula first, because so far they were read only in part. This can start now.
- [ ] **5.2 Decide what the paper can claim,** as in M19, together with the strongest counterexample.
- [ ] **5.3 Prove that DPOR saves no model requests when replies are stored** (T1 in the [updated plan](updated_plan.md#5-the-recommended-paper)), and have someone check the proof.
  - [x] Write the proofs (iterations 22 and 24, [theory](order-theory.md)). It also covers what runs of single agents say about the same agents together, why testing pairs is not enough, and which check in the tools is enough for two agents. Every statement is tested on random small worlds.
  - [ ] Team: someone checks the proofs.
- [ ] **5.4 Write the paper.** Use the [paper checklist](research-paper-checklist.md) while editing.
  - [x] First draft, as a proposal (iteration 25, [paper/](../paper)). It is built around the public recorded runs and the theory. Title, structure and research questions are suggestions.
  - [ ] Team: decide whether this is the main paper (step 4.11), read the draft, and build the PDF. LaTeX is not installed on this Mac.
  - [ ] Add the main live study.
- [ ] **5.5 Trace every number to a committed file.** Done for the draft: a script writes every measured number, and a test notices if a report has changed since. Repeat for the final version.
- [ ] **5.6 Prepare the package for readers:** code, data, instructions and licences, and the replies if we may publish them.
- [ ] **5.7 Team: someone who did not write the code repeats the main results** on a clean computer.
- [ ] **5.8 Check the official ICSE 2028 call** for dates, anonymity and rules on AI use.
- [ ] **5.9 Proposal: post a preprint** once the main runs are checked. The groups behind TMerge and CoAgent could publish similar results first.
- [ ] **5.10 Team: approval** by the supervisor and all authors.
- [ ] **5.11 Submit.** Abstract 24 June, paper 2 July 2027. These dates come from a [community list](https://se-deadlines.github.io/) and are not official yet.
- [ ] **5.12 Answer the reviews.** If ICSE says no, the journal EMSE accepts papers at any time.
- [ ] **5.13 Strict review of our paper draft.** Claude Code reads the [draft](../paper) twice as a strict ICSE reviewer: once for methods and claims, once for framing, related work and presentation. Each review ends with a score and a list of what must be fixed. We fix these points or write down why not. This does not replace a human reader.
  - [x] Round 1 (iteration 29, [result](../paper/reviews/round-1.md)). Before: reject. Now: major revision at best. 23 of 32 points are fixed. The other nine wait for the live study, for a person or for a decision of the team.
  - [ ] Round 2, before the submission.

## Set aside

Not planned at the moment, so these have no box.

- **The first idea: treat replies as equal if they lead to the same decision.** This includes K2 on a second model, K3, K4, the proofs T2 and T3, its own experiments, and a comparison with the real Nidhugg and TLC tools. It comes back if a steadier model clearly ignores such fields.
- **A paper on regression testing** (Fallback B, with T4). Our examples are too simple to support it.
- **M14 and M16 with live agents.**
- **Ranking, more caching and more workflows that we write ourselves.** They would not make the paper stronger.

## Changes to the plan

| Date | Change | Reason | Agreed? |
| --- | --- | --- | --- |
| 23 December | New plan instead of the December roadmap | The old headline is not strong enough for a top venue | The user asked for it. The team has not signed it off |
| 24 December | K1 and K2 decide together | K1 alone tests only replies without times or IDs | Yes, by the user |
| 24 December | K1 runs on NVIDIA's free service, not on Gemini | A free Gemini key allows 20 requests a day | Yes, by the user |
| 24 December | K1 uses Nemotron 3.5 Lightning, not Qwen | Qwen never answered | Chosen by Claude Code before the run, then reported |
| 24 December | K2 also tests the last-changed time | Real servers return it | Yes, by the user |
| 24 December | Backup paper instead of the first idea | K2 did not pass | Follows from the agreed rule. The team has to confirm |
| 24 December | Four proposals: 4.9, 4.10, 5.9 and the second check in 4.8 | They would make the paper stronger | **Not yet** for 5.9, the preprint. The other three are agreed (next rows) |
| 25 December | Step 4.8 tests both checks | The first one cannot stop double bookings | Yes, by the user |
| 25 December | Step 4.9 runs both checks with live agents, and a broader calendar check | Only live agents show what happens after a refusal. Step 4.8 showed damage that gets past both checks | Yes, by the user |
| 25 December | Step 4.10 looks at the 20 surveyed servers again, while the live run of 4.9 goes on | It shows whether the remedy exists outside benchmarks. It only reads public source code | Yes, by the user |
| 25 December | Step 3.9 also covers the table of step 4.10 | That table, too, has had only one reader | Added by Claude Code, then reported |
| 25 December | Step 4.6 also covers the runs of step 4.9 | The rules of that step ask a person to repeat the reading | Added by Claude Code, then reported |
| 25 December | Two proposals: 4.33 and 4.34 | Steps 4.9 and 4.10 leave open whether other models recover, and whether agents use the checks that real tools have | **Not yet** |
| 25 December | Four more details for step 4.16: the method for the intervals, which excess error decides, fewer timed runs for very long pairs, and which average is the main one | The tests of step 4.15 showed that the study plan's rules can mislead or cost too much there | **Not yet** |
| 25 December | Step 4.28 compares four more testing methods: PCT, DPOR, and two that first predict errors from the runs alone. It also counts tool calls and further requests | Prediction finds most overlap errors almost for free. PCT is the usual baseline for concurrency bugs | The user allowed changes to the plan on 25 December, if they are reported. This is the report |
| 25 December | Step 5.3 proves more than T1: what runs alone can foretell, that nothing else can be, and that pairs are not enough | These statements carry the new idea | As above |
| 25 December | New step 4.35: predict overlap errors from the runs that the benchmarks publish | It gives results for about 50 models without a request, and without the licence question of step 4.11 | As above |
| 25 December | Step 2.13 also repairs a gap in the textbook argument for DPOR. The order study now uses the repaired and proved version | One tool call can touch several records, and what it finds in the first can decide which others it touches. Then a textbook search can miss a result | As above |
| 25 December | Step 4.35 got a third check that repeats all looks, with a proof that it is enough for two agents (T9) | The two simple checks let some errors through. This one shows what a complete check needs | As above |
| 25 December | Step 4.35 also sorts the errors by the harm they do, and asks which models double-book even when they take turns | "Wrong" by the benchmark is not always harm. Without this the paper would claim too much. Both were added after a first count, and the page says so | As above |
| 25 December | Two comparisons more in step 4.35: with a textbook DPOR search, and with a number that TMerge reports | A reviewer would ask for both | As above |
| 25 December | Step 2.15 became a larger tidy-up: a new README, two maps, and tests for the documents | The user asked us to learn from the habits of two other repositories | Asked for by the user |
| 25 December | A first draft of the paper already now, with its own working title, structure and research questions | Writing shows what is missing. Whether this is the main paper stays a decision of the team (step 4.11) | The user allowed changes on 25 December, if they are reported. This is the report |
| 25 December | New step 4.36: live runs that start at the first news | The first part of a run is known from the stored replies, so asking again wastes requests | As above |
| 25 December | New step 4.37: go on from the runs that WorkBench publishes | It would show what 24 known models do after news, for a few dollars per model. It needs a paid host | **Not yet.** Only the program exists |
| 25 December | A draft of new rules for the live study: the errors over all pairs including after news, a test of the forecast, and the effect of two checks, instead of 48 drawn pairs in ten reply sets | Steps 4.35 and 4.36 answer most of the old questions with far fewer requests. Order against luck (RQ2) would no longer be a main result | **Not yet.** The study plan stays as it is until the team decides |
| 25 December | The draft of new rules changed while its program was built: 600 instead of 400 runs that really overlap, on 8 to 20 pairs, 1,000 instead of 200 runs after news on WorkBench, a new interval for the effect of the checks, and a stricter number next to the rate | The first version could not have shown that the checks help, and it would have needed more pairs than most models give ([list](order-study-rules-draft.md#what-changed-since-the-first-version)) | **Not yet,** like the draft itself. The user agreed to building the program |
| 25 December | The result page and the paper say that an overlap error could sometimes happen in turn, too | The pilot shows it in 425 of 1,130 errors of one model. Without this, the paper would claim too much | The user allowed changes on 25 December, if they are reported. This is the report |
| 25 December | New proposal 4.39: a small live trial of two agents at once | Reviewers will ask whether the forecast holds for agents that really overlap. The trial is free, and the team would know before it decides on the new rules | **Not yet** |
| 25 December | New step 4.38: a small trial on Kaggle's free GPUs | With an open model on a GPU of our own we could publish the replies, which NVIDIA's terms may not allow. One of the two reference repositories ran models with 7 and 8 billion parameters there for about 40 hours at no cost | Yes, by the user |
| 25 December | New step 5.13: Claude Code reviews the draft as a strict reviewer | It is free and finds weak points before a real reviewer does. The other reference repository did this | Yes, by the user |
| 25 December | New step 2.16 for the rules that are already frozen, and a git tag in step 4.16 | Anyone can then check that the rules are older than the results | Yes, by the user |
| 26 December | Step 4.38 tried two models instead of one | Qwen3.5-35B-A3B comes from another family, and WorkBench publishes runs of its hosted version. Everything together took 1.8 free GPU hours | The user allowed the trial. This is the report on the second model |
| 27 December | The steps of this list now stand in the order of their numbers, with a table "Now" at the top. Steps 4.35 to 4.39 moved to 4e | The user could not find 5.13 and 4.39, because new steps stood between old ones | Asked for by the user |
| 27 December | Three claims are weaker, in the draft and on all pages: better models, recovery after a refusal, and what "silent" means. The comparison of requests now counts everything from nothing | The strict review (5.13) found that we said more than we know. No measured number of the study changed | The user allowed changes on 25 December, if they are reported. This is the report |
| 27 December | Step 4.39, the live trial, is no longer a proposal | The forecast has never been tested on agents that really overlap | Yes, by the user |
| 27 December | The draft of new rules: no margin of error for other tasks if one template is part of all errors, or if there is no error. It also says now how every margin is computed | In made-up studies, even the widest margin held the truth in only 64% of such cases. And a second person could not have recomputed our numbers from the text ([log](research-log.md)) | **Not yet,** like the draft itself |
| 27 December | The team summary, until now only an online document, is also a [page here](team-summary.md) | Teammates see it next to the code, and every change to it is in the history | Asked for by the user |
| 27 December | Step 2.10 now covers all result tables of the BTech report, not only the live numbers | One table turned out to show older code (2.12), and the check found two more | Yes, by the user |
| 27 December | New step 2.17: an audit of the finished steps | The code has changed since most results were made, and the direction of the paper, too | Yes, by the user |
| 27 December | New proposal 4.40: a second, larger live trial | The first one could not tell how exact the forecast is. Its runs may not be extended, because we know the result now | **Not yet** |
| 27 December | The draft of new rules: 600 fresh runs alone, shared among the pairs, instead of ten per task. That is about 1,000 requests more | In the live trial, single runs alone differed five times as much as in the pilots. With few pairs, a right forecast would often not have been recognised | Asked for by the user. The team decides about the draft |
