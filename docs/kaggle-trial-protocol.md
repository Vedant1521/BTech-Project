# Kaggle trial protocol: can we run a model ourselves, at no cost?

**Fixed on 26 December 2026**, before any request to a model on Kaggle. Later changes go under "Deviations" with a date and a reason.

This is step 4.38 of the [checklist](progress-checklist.md). NVIDIA's terms may not let us publish what the models on its free service reply. With a model of our own on Kaggle's free GPUs we could. The trial shows whether that works. **None of its replies will be part of the study's data.**

## Questions

1. **Good enough?** How many of the pilot's 28 tasks does the model do alone?
2. **Fast enough?** Would the study fit into Kaggle's free hours, [about 30 a week](https://www.kaggle.com/docs/efficient-gpu-usage)?
3. **May we publish the replies?**
4. **Do our own seeds work?** Another seed has to give another reply. It would also help if the same seed gave the same reply again.

## Models

Two open models from different families, both in a 4-bit version. Kaggle's two T4 GPUs have 31 GB together.

| | Nemotron 3.5 Lightning, first | Qwen3.5-35B-A3B, second |
| --- | --- | --- |
| Why this one | It was second-best in the [pilot](live-pilot-protocol.md#which-model), so we can compare: on NVIDIA's service it did 18 of the 28 tasks and 53 of 84 runs | According to [its page](https://huggingface.co/Qwen/Qwen3.5-35B-A3B), Qwen3.5-Flash is the hosted version of it. WorkBench publishes runs of that model, which did 17 of the 28 tasks, one run each |
| File | `NVIDIA-Nemotron-3.5-Lightning-30B-A3B-NVFP4.gguf`, 19.8 GB, [ggml-org](https://huggingface.co/ggml-org/NVIDIA-Nemotron-3.5-Lightning-30B-A3B-GGUF), commit `75d8aba`. NVIDIA's own 4-bit version, in the file format of llama.cpp | `Qwen3.5-35B-A3B-Q4_K_M.gguf`, 22.0 GB, [unsloth](https://huggingface.co/unsloth/Qwen3.5-35B-A3B-GGUF), commit `bc014a1` |
| SHA-256 | `d713d93d5c9fc5ee4c3e9db1f04577d58eca4c9af6379de9e55c43cecd7c5491` | `3b46d1066bc91cc2d613e3bc22ce691dd77e6f0d33c9060690d24ce6de494375` |
| Settings | `{"max_tokens": 16384, "min_p": 0.0, "parallel_tool_calls": true, "temperature": 1.0, "top_k": 0, "top_p": 0.95}` | `{"max_tokens": 16384, "min_p": 0.0, "parallel_tool_calls": true, "temperature": 0.6, "top_k": 20, "top_p": 0.95}` |
| Licence | [OpenMDW 1.1](https://openmdw.ai/license/1-1/). It sets no conditions on using, changing or sharing the outputs | Apache 2.0. It says nothing about outputs |

- **`temperature`, `top_p` and `top_k`** are the ones on each model's page, and `max_tokens` is the pilot's. Qwen's page has two sets for a model that thinks. We take the one for precise work, because the other one discourages words that were just used, and agents have to repeat IDs and dates exactly.
- `top_k` and `min_p` are always sent, because llama.cpp would otherwise use values of its own. Lightning's page names neither, so both are switched off there.
- **The program** is [llama.cpp](https://github.com/ggml-org/llama.cpp/releases/tag/b13712), build b13712, from its own release page. Its checksums are in [send_to_kaggle.py](../scripts/send_to_kaggle.py).
- **More models can follow.** Each one gets its column here before its first request.

## Procedure

1. **Rehearsal** on a Kaggle machine without a GPU, with a stand-in for the model. It has to end with 28 of 28 tasks. It also shows whether llama.cpp runs on Kaggle's Linux.
2. **One session per model** with both GPUs. If one of them is missing, the server does not start. Before the first task, three small requests check that it answers, calls a tool and keeps to a limit.
3. **Every task of the pilot alone, in three reply sets.** Agents, tools, tasks and judge are those of the [pilot](live-pilot-protocol.md#agents). The model can do a task if it does it in at least two of the three sets. If the server cannot read what the model wrote, this counts as the model's fault. The agent stops there, and we do not ask again.
4. **Seeds.** Every request carries a seed that follows from the request and its reply set. Afterwards, 20 first requests go out again with the same seeds.
5. **Four requests at once,** each with room for 40,960 tokens. If the memory is too small, the server starts again with less: first it reads 512 instead of 2,048 tokens at a time, then it also takes only two requests at once.
6. **Five hours at most** per session, so that a fault cannot use up the week. If a trial needs longer, a second session goes on from the stored replies.

## What we will say

- **Good enough** if the model can do at least half of the 28 tasks. The pilot used the same limit. For comparison: the 24 models with public WorkBench runs did 15 of them in the median, with one run per task.
- **Fast enough for the whole study** if a request takes at most 20 seconds. The main runs are planned for eight weeks, so there are 240 free hours, or 43,000 such requests. The [draft of the rules](order-study-rules-draft.md#what-it-costs) needs fewer than 40,000 for the main model.
- **Fast enough for a small version** if it takes at most 60 seconds. Every WorkBench task alone in two sets and 200 runs that go on after news are about 7,000 requests, or four weeks. Above that, it is too slow.
- The seconds per request are the time in which the server was answering at least one request, divided by the number of requests. The minutes for fetching and starting the model are reported separately.
- **If a model is good enough and fast enough, I recommend Kaggle for it.** The team decides in step 4.11.

**Expected before the run:** Lightning does about as many tasks as on NVIDIA's service, and a request takes 5 to 15 seconds.

## What goes to Kaggle

A private folder with our committed code and the part of WorkBench that it runs (MIT licence), and one private script per session. No keys, no replies of other services and no documents except two protocols. The script fetches the model and llama.cpp onto Kaggle's machine, where both are deleted when the session ends. It costs nothing.

```bash
PYTHONPATH=src .venv/bin/python scripts/send_to_kaggle.py send rehearsal
```

Then `state` and `fetch` instead of `send`, and the same with `lightning` and `qwen`. This works out the report again from the stored replies:

```bash
PYTHONHASHSEED=0 PYTHONPATH=src .venv/bin/python scripts/run_own_model.py --out runs/kaggle-trial/lightning --against runs/live-pilot/lightning/report.json
```

## What the trial cannot show

- 28 tasks that were chosen for another purpose are too few to say that one model is better than another.
- A 4-bit version is not the same model as the hosted one. For the study this does no harm, because everyone can fetch exactly this file.

## Deviations

- **26 December, 02:31: the first session with Lightning stopped before its first task.** The server answered with the path of its file instead of the model's name, and our check refuses that. Since then the server gets the name, and the stand-in answers like the real server, so a rehearsal would notice it. No rule changed. Only the three small requests of the check had been answered. This cost ten minutes of GPU time.
- **26 December, 02:48, before Qwen's first task: one more comparison.** The report can now also compare a model with the runs that WorkBench publishes: `--against qwen-3.5-flash`.

## Result

**26 December 2026: both models are good enough and fast enough, so I recommend Kaggle for them.** Both sessions ended normally. With the failed first one they took 1.8 free GPU hours, and nothing was spent.

| | Nemotron 3.5 Lightning | Qwen3.5-35B-A3B |
| --- | --- | --- |
| **Tasks it can do** (at least 14 needed) | **17 of 28** | **18 of 28** |
| Runs that did their task | 50 of 84 | 55 of 84 |
| The same tasks elsewhere | 18 on NVIDIA's service, 16 in common | 17 in WorkBench's public run, 14 in common |
| **Seconds per request** (at most 20 allowed) | **7.0** | **4.4** |
| Seconds until the reply, median | 17 | 10 |
| Requests | 376 | 415 |
| Tokens read and written per request, median | 9,690 and 351 | 9,200 and 275 |
| Minutes to fetch and start the model | 7 | 8 |
| First replies that differ if the seed differs | in all 28 tasks | in all 28 tasks |
| Same reply again if the seed is the same | 0 of 20 | 1 of 20 |

1. **Good enough? Yes, both.** As expected, Lightning does about as many tasks as on NVIDIA's service. Typical failures are a wrong due date, a wrong hour, or too many records changed. The server could read every reply.
2. **Fast enough? Yes, for the whole study.** 40,000 requests would take 78 hours with Lightning and 49 with Qwen. That is 2.6 and 1.6 weeks of free hours.
3. **May we publish the replies? As far as we can tell, yes.** Lightning's licence sets no conditions on outputs, and Qwen's does not mention them. Kaggle's [terms](https://www.kaggle.com/terms) of 22 June 2025 only ask for the rights that it needs to run its service. They allow personal, non-commercial use, and nobody may share an account. They also exclude use for the benefit of a third party (added on 29 December). We cannot say whether a university is one. Its [rules of use](https://www.kaggle.com/aup) forbid work that has nothing to do with machine learning. This is our own reading. The team should read both pages before weeks of the study run there.
4. **Do our own seeds work? Only half.** Another seed gives another reply, so the three sets are separate draws. But the same seed brought the same reply back only once in 40 times, and the same tool calls 21 times. The replies part after about 200 characters. A likely reason is that the server works on four requests at once, which changes how tiny fractions are rounded. So nobody can make our replies again from their seeds. We have to keep them and publish them.

**What stays open.** The pilot's best model, Inkling 2 Small, did all 28 tasks, but it needs about 500 GB of GPU memory. With Lightning or Qwen as the main model, 11 or 10 of these 28 tasks would drop out, because the study only uses tasks that the model can do alone.

**How we checked this.** The report made on Kaggle and the one worked out again here are the same. A second program gets the same tasks, times and seeds from the raw replies. In all 168 runs, the judge agrees with a plain comparison of the changes with the reference answer. The [records](../runs/kaggle-trial) hold the reports, the settings and the facts about the machines. The replies are only on our computer so far.
