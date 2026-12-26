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

Not run yet.
