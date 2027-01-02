# Map of the documents

**New here?** Read the [README](../README.md) first, then the [team summary](team-summary.md) for the whole story. Every decision and every run is in the [research log](research-log.md), including the failed ones.

**Which plan do we follow?** The [checklist](progress-checklist.md) has every step, and the next one always comes from there. Behind it stands the [study plan](order-study-plan.md), with [new rules](order-study-rules-draft.md) that the team has agreed to but not frozen yet. All other plans are [older](team-summary.md#which-files-we-follow).

## The paper that we are writing

| Question | Document | Answer so far |
| --- | --- | --- |
| What have others done, and what is ours? | [related-work.md](related-work.md) | Every single idea has an older relative. Foretelling errors of agents from runs alone appears to be new |
| What can runs of single agents say about the same agents together? | [order-theory.md](order-theory.md) | Everything, as long as nobody is told something new. Nothing beyond that. Eleven statements with proofs, one of them about how to ask the model only from there on, and one about overlapping against working in turn |
| What would recorded agents have done wrong together? | [recorded-runs.md](recorded-runs.md) | Silent errors are possible in 0.03% of the pairs of WorkBench tasks, but with every one of 24 models. No sign that better models are safer |
| When does DPOR miss nothing if agents call tools? | [dpor-for-tool-calls.md](dpor-for-tool-calls.md) | The textbook version can miss a result. A small change repairs it, with a proof. On recorded agents the textbook version missed nothing |
| What has the team decided about the main study? | [team-decisions.md](team-decisions.md) | Everything it needed, on 29 December: main paper, Kaggle, ICSE 2028. With the overview of the options from before |
| What would count as a failure of the main study? | [made-up-results.md](made-up-results.md) | Open. Result tables with invented numbers for eight outcomes, and six questions that the team answers before the freeze |
| Which free GPUs can we use, and may we use NVIDIA's replies? | [free-gpus.md](free-gpus.md) | For now only Kaggle, with teammates' accounts if we need them. AMD's one-time credit is kept for later. NVIDIA's replies stay private until there is a written yes |
| What should change before we freeze the live study? | [Independent study review](independent-study-review.md) | A second AI opinion on decisions A–G, a check using only solo timings, and questions for the supervisor |
| Is that second opinion right? | [Response to the review](response-to-independent-review.md) | Mostly. Its numbers hold, and several of our own points were wrong. But its new design needs two repairs, and fresh risky pairs are scarce. The team follows this page |
| Which decisions remain before the freeze? | [Codex review of the open decisions](codex-on-open-decisions.md) | Recommendations on twelve questions, a recount of the ten trial pairs and the checks the team still needs to make |
| When can we trust replay and continuation? | [Codex proof check](codex-proof-check.md) | Proposed corrections to T5, T7 and T10, counterexamples and implications for the study rules |
| Is Codex right about the open decisions and the proofs? | [Response to the decisions](response-to-codex-decisions.md) | Mostly. Six repairs followed from it, and they are finished. One of them neither review had named. The team decides the rest |
| What should the team decide in January? | [January decision memo](codex-january-review.md) | Six proposals, claims for seven possible outcomes, and checks for the session budget and filter comparison |
| What still needs a human proof check? | [January proof review](codex-january-proofs.md) | Comments on the revised T5, T7 and T10 and the assumptions behind the damage estimate |
| Is the January review right? | [Response to the January review](response-to-codex-january-review.md) | Mostly. I recommend a second main number and a later freeze. The user accepted both for the draft. Not for the two readers or the recount programmer before their answers are locked |
| What changed after the January review, and what must the team decide? | [Implementation report](implementation-report-january.md) | A second main number and nine other points. The user accepted all ten for the draft on 1 January, and the program has them. Nothing is frozen. **Not for the two readers or the recount programmer** before their answers are locked |
| What do the two readers of the 20 cases do? | [Handout for the readers](pilot-reading-handout.md) | Five steps for each reader, and what the third person decides. It says nothing about the answers |
| How does an independent programmer recount the live trial? | [Instructions to send](live-trial-recount-handout.md), [all definitions](live-trial-recount-timing.md) | Complete since 1 January, without any result. Send only these two pages and the two reply files |
| Is the draft ready? | [research-paper-checklist.md](research-paper-checklist.md), [research-writing-guide.md](research-writing-guide.md) | Lists for the authors |

## Studies with live or scripted agents

Each study fixed its rules before its first request or result. We never edit a record afterwards, and corrections stand apart.

| Step | Question | Rules and result | Records |
| --- | --- | --- | --- |
| 4.1, 4.16 | How much does order matter when agents work at the same time? **Not run yet** | [Study plan](order-study-plan.md), [draft of new rules](order-study-rules-draft.md), [the program for both](order-study-program.md) | [order-study](../runs/order-study), [order-study-sizing](../runs/order-study-sizing) |
| 4.2, 4.3, 4.7 | In which pairs of ordinary tasks can order matter? | [What we already know](order-study-plan.md#4-what-we-already-know) | [original-tasks](../runs/original-tasks) |
| 4.4, 4.5 | Do live agents undo each other's work? **Yes,** in most of the risky pairs | [Live pilot](live-pilot-protocol.md) | [live-pilot](../runs/live-pilot) |
| 4.8 | Would a check in the tools have stopped it? **Mostly,** and each check stops something else | [Write checks](write-checks.md) | [live-pilot](../runs/live-pilot) |
| 4.9 | Do refused agents recover? **Yes,** if the tools show what changed | [Live checks](live-checks-protocol.md) | [live-checks](../runs/live-checks) |
| 4.10 | Do real tool servers have such checks? 7 of 20, for a few of their tools | [Server checks](server-checks.md) | – |
| 4.35 | What would recorded agents of about 50 models have done wrong together? **Little, but every model something** | [Recorded runs](recorded-runs.md) | [recorded-runs](../runs/recorded-runs) |
| 4.38 | Can we run a model ourselves at no cost, so that we may publish its replies? **Yes,** two open models are good enough and fast enough on Kaggle's free GPUs | [Kaggle trial](kaggle-trial-protocol.md) | [kaggle-trial](../runs/kaggle-trial) |
| 4.39 | Is the forecast right for two agents that really act at the same time? **We cannot tell yet.** They do go wrong, in 43% of the runs with 37% foretold, but ten pairs are too few | [Live trial](live-trial-protocol.md) | [live-trial](../runs/live-trial) |
| 4.43 | Does the study's program work with the real model? **Not run yet.** Its runs will not count | [Technical test](order-study-technical-test.md) | – |

## The frozen rules

Every set of rules has a git tag on the commit that changed it last before the first result. For example, `git show rules-live-pilot:docs/live-pilot-protocol.md` shows the rules of the live pilot as they were then. A [test](../tests/test_documents.py) checks that they still read the same.

| Tag | Rules | Commit |
| --- | --- | --- |
| `rules-k1` | [K1](k1-protocol.md) | `47116eb` |
| `rules-k2` | [K2](k2-protocol.md) | `47116eb` |
| `rules-reply-survey` | [Survey of 20 tool servers](reply-survey.md) | `70db9e4` |
| `rules-live-pilot` | [Live pilot](live-pilot-protocol.md) | `2dac599` |
| `rules-write-checks` | [Write checks](write-checks.md) | `4278a2b` |
| `rules-live-checks` | [Live checks](live-checks-protocol.md) | `1543ff8` |
| `rules-server-checks` | [Second look at the servers](server-checks.md) | `ee14275` |
| `rules-recorded-runs` | [Recorded runs](recorded-runs.md) | `eb877f3` |
| `rules-kaggle-trial` | [Kaggle trial](kaggle-trial-protocol.md) | `747dcad` |
| `rules-live-trial` | [Live trial](live-trial-protocol.md) | `d9d5e4a` |
| `rules-repeat` | [Repeat of the December run](protocol-v2.2.md) | `fec099f` |

**What this shows, and what it does not.** In our history, each of these commits comes before the first result of its study. But the dates are those of our own computer, and the first nine tags were set on 26 December, after most of the results. Only the rules of K2 were on GitHub before their first result, the others came with it. So an outsider has to trust our dates. For the main study, the tag goes to GitHub before the first request (step 4.16).

## The first idea, set aside on 24 December

It asked whether two replies can count as equal if they lead to the same decision. The tests did not support it, by a rule agreed beforehand.

| Step | Question | Document | Outcome |
| --- | --- | --- | --- |
| 2.1, 2.2 | Is the first version good enough for a top venue? | [updated_plan.md](updated_plan.md) | No. It lists eleven problems and a new plan |
| 3.4 | Do real servers return fields that differ between orders? | [reply-survey.md](reply-survey.md) | 10 of 20 return such a time |
| 3.5 | K1: could the idea save enough requests? | [k1-protocol.md](k1-protocol.md) | 1.28 times instead of 3. The run does not count, because too few agents did their task |
| 3.7 | K2: do agents ignore times and IDs? | [k2-protocol.md](k2-protocol.md) | Not shown. The model is too noisy |

## The first version, November and December

| Document | What it is |
| --- | --- |
| [plan.md](plan.md), [milestones.md](milestones.md) | The first plan with milestones M01 to M21 |
| [soundness-theorem.md](soundness-theorem.md) | Proofs for the DPOR explorer, with a correction of 24 December |
| [protocol-v2.1.md](protocol-v2.1.md) | The frozen rules of the December run. [Version 1](protocol-v1.md) and [version 2](protocol.md) came before it |
| [protocol-v2.2.md](protocol-v2.2.md) | The December run, repeated with the repaired explorer: rules and result (step 2.12) |
| [btech-report-check.md](btech-report-check.md) | Which tables of the BTech report still hold, and what to change (step 2.10) |
| [m19-claim-decision.md](m19-claim-decision.md) | Why we withdrew the claim that DPOR is faster |
| [m02-challenge-matrix.md](m02-challenge-matrix.md), [m11-pasc-qualification.md](m11-pasc-qualification.md) | The first novelty check, and an outside case that only partly worked |
| [research-ideation.md](research-ideation.md), [first-paper-roadmap.md](first-paper-roadmap.md) | Ideas and a teaching example |

**Replaced or historical.** Kept because other documents and the log refer to them: [updated_plan_vedant.md](updated_plan_vedant.md) (by the updated plan), [baseline-2026-12.md](baseline-2026-12.md), [findings.md](findings.md), [footprint-inference-decision.md](footprint-inference-decision.md), [revision-evidence-map.md](revision-evidence-map.md), and in the main folder [current_state.md](../current_state.md), [execution.md](../execution.md), [feedback.md](../feedback.md), [findings.md](../findings.md), [suggestion.md](../suggestion.md) and [recreating_result_plan.md](../recreating_result_plan.md).
