# K2 protocol: does a live agent ignore the metadata in tool replies?

**Status: proposed on 24 December 2026.** No K2 call has been made and K1 has no result yet. The team must agree on this page before the first call. Later changes go under "Deviations" with a date and a reason.

## Question and gate

Real tools often add a time, a request ID or a revision number to a reply. These differ between schedules, so every exact method treats the schedules as different. Does the agent's decision depend on them?

For each field, measure how much less often the agent makes its usual decision when that field changes (the **drop**).

- **A field is ignored** if the upper end of the interval for its drop is at most **10 percentage points**.
- **A model passes** if it ignores at least two of the three fields, its control works, and at most 5% of its replies are unreadable.
- **K2 passes** if two model families pass, one of them with open weights that we host or pin.
- **Otherwise** switch to Fallback A in [updated_plan.md](updated_plan.md#8-kill-tests-and-fallbacks). A field that is not shown to be ignored may matter, or the model may be too noisy to tell. Report which.

## Setup

- **Cases:** one request for each of the 18 K1 agents, taken from the finished K1 log. It is the agent's latest request that follows a tool result and led to a tool call. If there is none, it is the latest one that follows a tool result.
- **Metadata:** every tool result becomes `{"result": …, "served_at": …, "request_id": …, "revision": …}`. The K1 workflows have no such fields of their own, so this part is synthetic and must be called that.
- **Arms**, 10 draws each:

| Arm | What changes between draws |
| --- | --- |
| `same` | Nothing. This shows the model's own noise |
| `served_at` | Up to a minute more passes before each reply |
| `request_id` | Each reply has a new ID |
| `revision` | One to five more writes happen before each reply |
| `failed_result` | Nothing, but the newest results are replaced by an error. This is the control: decisions must change |

- **Order:** the arms take turns, so a change in the hosted model over time reaches all of them.
- **Another model family** gets the same conversations without the first model's thought signatures, which it cannot read.
- **Settings** for each model are listed under "Models" before its first call.

## Analysis

- **Decision:** the same definition as in [K1](k1-protocol.md#definitions).
- **Usual decision:** the most common decision among the *other* draws of the `same` arm. It is chosen the same way for both arms, so the expected drop is exactly zero when a field has no effect, however noisy the model is.
- **Unit:** the workflow. The three agents of a workflow are averaged, and the interval is a two-sided 90% t interval over the six workflows. Its upper end is a one-sided 95% bound.
- **Control:** it works if the lower end of its interval is above 10 points. If not, the test could not have seen a change, and the model gets no verdict.

**Why 10 draws.** In a simulation, a field that really causes a 10-point drop is passed as ignored in 4% to 6% of runs. A field with no effect passes in 100% of runs if the model always repeats itself, in 79% to 86% if a third to two thirds of the agents are noisy, and in 67% if all of them are.

## Cost

One model needs 18 × 5 × 10 = **900 draws**. The first 12 K1 replies cost about $0.005 each at paid prices, which suggests about $5. A free Gemini key allows 20 requests a day for this model, so K2 cannot run on one.

## Models

None chosen yet. Before a model's first call, add its name and settings here in the form that `scripts/run_k2.py` checks, and commit.

```bash
PYTHONHASHSEED=0 PYTHONPATH=src .venv/bin/python scripts/run_k2.py --k1 runs/k1-live --out runs/k2-NAME --model NAME --base-url URL --key-env KEY_NAME --usd-in PRICE --usd-out PRICE --max-usd LIMIT --probe
```

## What the result cannot show

- It covers one request per agent, not every reachable request. Merging schedules needs the audit described in the plan.
- The metadata is added by us. Whether real tool servers return such fields needs its own evidence.
- A drop of up to 10 points would still be called ignored. The bound on missed violations must use the measured value, not zero.

## Deviations

None.
