# Live trial protocol: is the forecast right for agents that really act at the same time?

**Fixed on 27 December 2026**, before any request of this trial. Later changes go under "Deviations" with a date and a reason.

This is step 4.39 of the [checklist](progress-checklist.md). Our main idea says that runs in which each agent worked alone foretell how often two agents go wrong together. So far, only stored replies in different orders have tested this. **No two live agents have ever acted at the same moment.** Now they do. The trial is small. It does not replace question L2 of the [draft of new rules](order-study-rules-draft.md), and its replies will not be part of the study's data.

## Question

**Do overlapping agents go wrong as often as the runs alone foretell?** Only errors count in which nobody is told anything new, because only those can be foretold ([T5 and T7](order-theory.md)).

A run without news has to end as the calls of its two agents say, and the program checks that in every run. So this is what the trial really tests:

- Does an agent act the same when another one is working and the server has to answer both? The theory assumes that neither agent's replies depend on the other one (A5).
- Is every reply a new draw, so that a few runs alone show what later runs will do (A7)?
- Do our tools, our clock and our program give the same picture when two agents really run in parallel?

## Model

Qwen3.5-35B-A3B on Kaggle's two free T4 GPUs, exactly as in the [Kaggle trial](kaggle-trial-protocol.md#models): the file `Qwen3.5-35B-A3B-Q4_K_M.gguf`, commit `bc014a1`, SHA-256 `3b46d1066bc91cc2d613e3bc22ce691dd77e6f0d33c9060690d24ce6de494375`, llama.cpp build b13712, four requests at once and a seed of its own for every request.

Settings: `{"max_tokens": 16384, "min_p": 0.0, "parallel_tool_calls": true, "temperature": 0.6, "top_k": 20, "top_p": 0.95}`

We take Qwen and not Nemotron 3.5 Lightning, because it is faster (4.4 instead of 7.0 seconds per request), did one task more, and has a hosted version with public runs, Qwen3.5-Flash.

## Procedure

1. **Candidates come from public runs.** WorkBench publishes what Qwen3.5-Flash did alone. In 18 pairs of tasks, these runs [foretell errors](recorded-runs.md) in at least 5% of overlapping runs. The [list](../runs/live-trial/candidates.json) has these pairs and their 28 tasks.
2. **Every one of these tasks alone, in 3 reply sets,** by our own model.
3. **Choice of the pairs,** by rule 7 of the draft: from all pairs of the 28 tasks, those with the highest forecast from step 2. No task twice, at most 2 pairs of the same kind, none with a forecast below 5%, and at most 12 pairs. Chance decides between equals. With fewer than 5 pairs, the trial ends here without an answer.
4. **The tasks of the chosen pairs alone again, in 5 fresh reply sets.** Only these give the forecast that is tested. Otherwise pairs that were unlucky in step 2 would look worse than they are.
5. **Both agents at the same time: 240 runs** over all pairs, which take turns. Every pair gets equally many, so with 7 pairs it is 245. Both agents start at the same moment in threads of their own. Every request is new, and a tool acts when its call arrives. Two pairs run side by side, so the server has four agents at once, as in steps 2 and 4.
6. **One session of five hours at most.** If the time runs out, the finished runs count. Because the pairs take turns, all of them have then lost about the same. If the server breaks down, a run that was cut off starts anew with new requests, and we say how many there were. If Kaggle loses the whole session, it starts anew once.

**The forecast** is the share of errors among all combinations of the fresh runs alone, with the reply times of the real runs (rule 8). If an agent did its task wrong alone, that combination counts as "no error". The same holds for a real run without news in which an agent did its task wrong.

## What we will say

By rule 12 of the draft. The unit is the pair, because runs of one pair are alike.

- **Right,** if the 95% interval of the difference between real runs and forecast lies within ±10 points.
- **Wrong,** if the interval does not contain 0 and its middle is beyond 10 points.
- **We cannot tell** in all other cases, and also if the forecast is below 5% on average, because then being close proves nothing.

By the [Kaggle trial](kaggle-trial-protocol.md#result) and the [pilots](live-pilot-protocol.md), a right forecast would be recognised as right in about 96% of such trials with 12 pairs, 87% with 8, and 59% with 5.

**Also reported, without a verdict:** each pair by itself, how often somebody is told something new, how often the final records are right although agents overlapped, compared with the same agents if nobody had overlapped, and a second forecast that does not use the times of the real runs.

**Expected before the run:** the forecast is right. About a quarter of the runs go wrong without news. At least 8 pairs are left. It takes three to four and a half hours.

**What we already know.** In the Kaggle trial, this model was given 11 of these 28 tasks alone, among them both tasks of three of the 18 pairs. From those runs, 13% to 43% of the overlapping runs of these three pairs should go wrong without news. No agents of this model have run together before.

## Rehearsal

First on this Mac and then on a Kaggle machine without a GPU, with a stand-in that repeats the public runs whatever it is told. Its agents always do the same, so the forecast has to be exactly right.

## What goes to Kaggle

The same private folder as in the Kaggle trial, with our committed code and the part of WorkBench that it runs, plus this page and the list of candidates. No keys and no replies of other services, except the public runs in the list. It costs nothing.

```bash
PYTHONPATH=src .venv/bin/python scripts/send_to_kaggle.py send live
```

This works out the report again from the stored replies and times:

```bash
PYTHONHASHSEED=0 PYTHONPATH=src .venv/bin/python scripts/run_live_trial.py --out runs/live-trial/live
```

## What the trial cannot show

- **How common such errors are.** The pairs were picked because they are risky.
- **What happens after news.** We see how such runs end, but nothing foretells it.
- **Anything about other models, other tools, or more than two agents.**
- **That a forecast from another model's runs is right.** The public runs only choose the candidates.

## Deviations

None yet.

## Result

**27 December 2026: we cannot tell.** Overlapping agents went wrong a little more often than foretold, and ten pairs are too few to say whether that is chance. The session ended normally after 2 hours and 32 minutes, and nothing was spent.

| | Real runs | Foretold | Difference | 95% interval |
| --- | --- | --- | --- | --- |
| **Errors in which nobody was told anything new** | **42.9%** | **36.9%** | **+6.0 points** | **−2.6 to +14.7** |
| Runs in which somebody was told something new | 40.0% | 44.8% | −4.8 points | −13.4 to +3.8 |

"Right" needed an interval within ±10 points, and this one reaches 14.7. "Wrong" needed an interval without 0. So by the rules it is neither.

1. **Agents that really act at the same time do go wrong.** This is the first time that we have seen it live and not in replayed orders. In 103 of 240 runs the records ended wrong although neither agent was told anything new. These pairs were picked because they are risky, so this is not a rate for ordinary tasks.
2. **In 44% of the runs the final records were right.** *Corrected on 29 December:* this point used to say that overlap halves the good results, because without overlap it would have been 86%. That number is no measurement. It multiplies how often each agent is right alone, but the second agent in a turn starts from changed records. How many of these pairs end right when the agents take turns, nobody has measured yet. The main study will (rule 21 of the [new rules](order-study-rules-draft.md#added-on-29-december)).
3. **The forecast finds the right pairs.** The two pairs with the highest forecast are among the three with the most errors, and the three with the lowest have one error in 72 runs.
4. **The forecast needs realistic times.** With general reply times instead of those of the real runs, it says 23% and not 37%. Two agents that start together with one model overlap more than our general times assume. This difference of 19.6 points is not certain either (−1.3 to 40.6). But the forecast that we test here takes the times from the real runs, so **it is not a pure prediction.**

**Each pair, of 24 runs**

| The two tasks | Errors | Foretold | Runs with news | Right at the end |
| --- | --- | --- | --- | --- |
| Both reassign Anaya's most urgent task | 23 | 19.2 | 1 | 0 |
| Both move the same meeting | 20 | 21.8 | 3 | 1 |
| One moves Dmitri's tasks to review, one hands them over | 14 | 12.8 | 10 | 1 |
| One renames an event, one deletes it | 4 | 4.2 | 18 | 15 |
| Both rename the same event | 0 | 0.0 | 4 | 24 |
| One moves Yuki's tasks to review, one hands them over | 21 | 13.8 | 3 | 2 |
| One deletes Friday's meetings, one may book a new one | 0 | 1.2 | 15 | 22 |
| One hands over a customer, one hands over all of Sofia's | 8 | 8.0 | 11 | 15 |
| One marks a customer as a lead, one moves silent ones to lost | 1 | 0.4 | 19 | 18 |
| The same, with another customer and product | 12 | 7.2 | 12 | 7 |

**Why it may differ.** Most of the gap comes from two pairs, with 21 errors against 13.8 and 12 against 7.2. The forecast of a pair rests on only five runs of each agent alone, so chance moves it a lot. We also looked for another reason, by comparing how the agents act: how many tool calls does an agent make before its first change, if nobody has told it anything new until then? In 401 of 414 cases, it is a number that we had also seen in its eight runs alone. So we see no sign that agents act differently next to another one. This look was not in the rules.

**Is the gap chance?** It may well be. We can split the chance into its sources, because the program has every combination of the runs alone ([numbers](../runs/order-study-sizing/forecast-again.json), [program](../scripts/size_forecast_again.py), not in the rules). If the forecast is exactly right, the gap should differ by about 13 points from pair to pair, and it differed by 12. A gap of 6 points or more would then turn up in 14% of such trials. **71% of this chance comes from having only five runs alone of each agent.**

**Our plan was too optimistic.** The rules said that ten pairs would nearly always be enough to recognise a right forecast. With the chance that we now see, it works in only 25% to 37% of such trials. The pilots had led us to expect far less luck in the runs alone. The [draft of new rules](order-study-rules-draft.md) had the same weak point and plans more runs alone now.

**What we expected.** At least 8 pairs: yes, 10. About a quarter of the runs go wrong: no, 43%. Three to four and a half hours: no, two and a half. A right forecast: open.

**How it ran.** 2,921 requests at 2.9 seconds each, all answered by the model that the rules name. The model did 24 of the 28 tasks in at least two of three sets. 16 pairs had a forecast, and rule 7 left 10 of them. No run was cut off.

**How we checked this.** The report made on Kaggle and the one worked out again here are the same. A second program without our code replays the raw replies on WorkBench's own tools. It finds the same number of runs with news and of failed agents in all ten pairs. Its first version counted more errors in two pairs, because it did not accept a result that the benchmark calls right. So we wrote down by hand, for nine pairs, which final records are right. With these rules it finds the same errors in all ten pairs, and a difference of 6.3 points instead of 6.0. We also read one error of each of the eight pairs that have any, and all eight are real: the second agent acts on what it read before the first one's change. Claude Code did this reading, so a person should repeat it.

**What it means.** The idea has passed a first live test in the direction that matters: the errors are there, in the pairs that were named beforehand. How exact the forecast is stays open. More runs may not be added to this trial, because we know its result now. A larger one needs new rules and new replies. The [report](../runs/live-trial/live/report.json) is in the repository. The replies stay on this Mac until the team decides.
