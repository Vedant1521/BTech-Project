# K2 protocol: does a live agent ignore the metadata in tool replies?

**Fixed on 24 December 2026**, before any K2 call and before K1 had a result. Changed once on the same day, also before both. Later changes go under "Deviations" with a date and a reason.

## Question and gate

Real tools often add a time, a request ID or a revision number to a reply. The kind that turned up in the [survey](reply-survey.md#result) is a time that belongs to the record, mostly when it was last changed. These differ between schedules, so every exact method treats the schedules as different. Does the agent's decision depend on them?

For each field, measure how much less often the agent makes its usual decision when that field changes (the **drop**).

- **A field is ignored** if the upper end of the interval for its drop is at most **10 percentage points**.
- **A model passes** if it ignores `updated_at` and at least two of the other three fields, its control works, and at most 5% of its replies are unreadable.
- **K2 passes** if two model families pass, one of them with public weights. We cannot check which revision a free host runs, and the write-up must say so.
- **What follows** is in [updated_plan.md](updated_plan.md#how-k1-and-k2-decide-together). A field that is not shown to be ignored may matter, or the model may be too noisy to tell. Report which.

## Setup

- **Cases:** one request for each of the 18 K1 agents, taken from the finished K1 log. It is the agent's latest request that follows a tool result and led to a tool call. If there is none, it is the latest one that follows a tool result.
- **Metadata:** every tool result becomes `{"result": …, "served_at": …, "request_id": …, "revision": …}`. Every record that a read returns also gets `updated_at`, the time it was last changed. For a list, each record gets its own. For plain text, the time stands beside the text. Replies to writes and errors get none. The K1 workflows have no such fields of their own, so this part is synthetic and must be called that.
- **Arms**, 10 draws each:

| Arm | What changes between draws |
| --- | --- |
| `same` | Nothing. This shows the model's own noise |
| `served_at` | Up to a minute more passes before each reply |
| `request_id` | Each reply has a new ID |
| `revision` | One to five more writes happen before each reply |
| `updated_at` | Each record was last changed at another moment, at most ten minutes before the conversation starts and never after the reply |
| `failed_result` | Nothing, but the newest results are replaced by an error. This is the control: decisions must change |

- **Order:** the arms take turns, so a change in the hosted model over time reaches all of them.
- **Another model family** gets the same conversations without the first model's thought signatures, which it cannot read.
- **Settings** for each model are listed under "Models" before its first call.

## Analysis

- **Decision:** the same definition as in [K1](k1-protocol.md#definitions).
- **Usual decision:** the most common decision among the *other* draws of the `same` arm. It is chosen the same way for both arms, so the expected drop is exactly zero when a field has no effect, however noisy the model is.
- **Unit:** the workflow. The three agents of a workflow are averaged, and the interval is a two-sided 90% t interval over the six workflows. Its upper end is a one-sided 95% bound. The bound holds for each field on its own.
- **Control:** it works if the lower end of its interval is above 10 points. If not, the test could not have seen a change, and the model gets no verdict.

**Why 10 draws.** In a simulation, a field that really causes a 10-point drop is passed as ignored in 4% to 6% of runs. A field with no effect passes in 100% of runs if the model always repeats itself, in 79% to 86% if a third to two thirds of the agents are noisy, and in 67% if all of them are.

The gate as a whole was simulated again after `updated_at` was added. If that field really causes a 10-point drop, a model passes in 4% to 6% of runs. If no field has an effect, it passes in 100% of runs when the model always repeats itself, in 87% to 96% when a third of the agents are noisy, in 70% when two thirds are, and in 52% when all are. A noisy model can therefore fail although it ignores the fields. That error is on the safe side.

## Cost

One model needs 18 × 6 × 10 = **1,080 draws**. The first 12 K1 replies cost about $0.005 each at paid prices, which suggests about $5 to $6 there. NVIDIA's free service should allow it at no cost.

## Models

The first family is NVIDIA's Nemotron, with the model and settings of K1. The second is Qwen, planned as `qwen/qwen4-35b-a3b`, if it answers by then. If not, it is `z-ai/glm-5.3-flash`. Before a model's first call, add its name and settings here in the form that `scripts/run_k2.py` checks, and commit.

- **Model: nvidia/nemotron-3.5-lightning-30b-a3b** with **Settings: `{"max_tokens": 16384, "temperature": 1.0, "top_p": 0.95}`**

```bash
PYTHONHASHSEED=0 PYTHONPATH=src .venv/bin/python scripts/run_k2.py --k1 runs/k1-nemotron --out runs/k2-nemotron --model nvidia/nemotron-3.5-lightning-30b-a3b --base-url https://integrate.api.nvidia.com/v1 --key-env NVIDIA_API_KEY --options '{"max_tokens": 16384, "temperature": 1.0, "top_p": 0.95}' --usd-in 0 --usd-out 0 --max-usd 0 --probe
```

## Result of the first family

**Nemotron 3.5 Lightning does not pass** (24 December 2026, 1,080 draws, [report](../runs/k2-nemotron/report.json)). It would have to ignore `updated_at` and two other fields. It is shown to ignore `updated_at` and one other.

| Field | Drop in points | 90% interval | At most 10? |
| --- | --- | --- | --- |
| `updated_at` | −2.2 | −13.4 to +9.0 | Yes, ignored |
| `served_at` | +0.5 | −8.1 to +9.1 | Yes, ignored |
| `request_id` | +2.7 | −8.2 to +13.6 | Not shown |
| `revision` | +1.8 | −10.4 to +14.0 | Not shown |
| `failed_result` (control) | +47.7 | +23.7 to +71.7 | The control works |

- **The model is too noisy to tell.** No field shows a clear effect. But 14 of the 18 agents changed their decision at least once over ten identical requests, and two identical requests get the same decision only 57% of the time. In the simulation above, a model this noisy fails in 30% to 48% of runs even if it ignores every field.
- **Ties do not decide it.** This page did not say what to do when two decisions are equally common. The runner takes the first in alphabetical order. With 400 other ways of breaking ties, the model never passes either.
- **"Ignored" means small shifts only.** The agent that pays a bill had no date except the ones in these time fields. All 50 payments use that date, and the model's reasoning names `served_at` in 49 of them. The test moved that time by up to a minute. A shift past midnight would have changed the payment.
- **K2 can no longer pass with the two planned families,** so the [agreed rule](updated_plan.md#how-k1-and-k2-decide-together) gives Fallback A. The second family was not run, because its result cannot change that. Adding a third would be a new decision by the team, made after one failure is known.

## What the result cannot show

- It covers one request per agent, not every reachable request. Merging schedules needs the audit described in the plan.
- The metadata is added by us. The survey found `updated_at` or a similar time in 10 of 20 servers, and none of the other three fields.
- Two tools that show the same record in different forms give it different times here. A real server would give one.
- A drop of up to 10 points would still be called ignored. The bound on missed violations must use the measured value, not zero.

## Deviations

- **24 December 2026, before any K2 call and before K1 had a result.** `updated_at` is a fourth field, and a model must ignore it to pass. The survey found this kind of field in real servers and none of the three tested before. The gate was "at least two of three" and is now stricter. The user made this decision. Draws per model rise from 900 to 1,080.
- **24 December 2026, after the first family was complete.** The report names each decision by its tools and a short code instead of quoting it, because NVIDIA's terms may not allow us to publish what the model wrote. It was rebuilt from the stored replies with the same numbers. The runner now also stops at the first refusal, see iteration 12 in the [research log](research-log.md). Neither changes any result.
- **24 December 2026, before any K2 call and before K1 had a result.** The order of the two model families is swapped, because the hosted Qwen model does not answer. See the last deviation in [k1-protocol.md](k1-protocol.md).
