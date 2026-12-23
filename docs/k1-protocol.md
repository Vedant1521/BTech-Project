# K1 protocol: is there room to merge schedules by decision?

Fixed on 23 December 2026, before the runner was written and before any live call. The scripted counts from iteration 5 were already known (median 1.96). Any later change goes under "Deviations" with a date and a reason.

## Question and gate

Over the six workflows in `src/workflow_specs/ported.py`, how many distinct requests lead to each distinct decision when a live model runs the agents?

- **Continue** if the median of the six ratios is at least **3**.
- **Otherwise** switch to Fallback A in [updated_plan.md](updated_plan.md#8-kill-tests-and-fallbacks).
- **No verdict** until all six workflows are complete.

## Definitions

- **Request:** the exact JSON body sent to the model.
- **Position:** how many replies the agent had already received from the model in that conversation.
- **Decision:** the tool names and arguments in the reply, with numbers compared by value. A reply without a tool call is one decision, whatever its text says.
- **Ratio:** distinct requests ÷ distinct (agent, position, decision).
- **Most possible:** distinct requests ÷ distinct (agent, position). It is the ratio if the agent always decided the same thing at each position, so noise in the model cannot explain a low value.

Also reported, but not used for the gate: the ratio when the free-text arguments `subject` and `body` are ignored.

## Setup

- **Model:** one model, written here before the first live call. **Model: nvidia/nemotron-3.5-lightning-30b-a3b**
- **Settings:** the sampling values its developer recommends for thinking, room for long thinking, and one draw per distinct request. A repeated request reuses the stored reply. **Settings: `{"max_tokens": 16384, "temperature": 1.0, "top_p": 0.95}`**
- **Texts:** system prompts, task texts, pages and files come from the pinned upstream commits and are checked by SHA-256.
  - τ²-bench simulates its customer with a second model. Here the customer's notes are the first message. If the agent then replies without a tool call, it gets one fixed answer: "Yes, I confirm. Please go ahead with anything that is still left to do."
  - BFCL's later user messages are sent one by one, each after the agent replies without a tool call.
  - WorkBench uses its own "act without confirmation" text.
- **Tools and data:** those of the ports. Agents see only the tools that the three reference tasks use.
- **Limit per agent:** its reference number of tool calls plus 5. An agent that asks for more is stopped and counted.
- **Bad calls:** an unknown tool or invalid arguments gets an error message, as agent frameworks do, and the agent continues. A reply that cannot be read at all stops the agent and is counted.

## Collecting requests

Field-level DPOR explores each workflow and calls the model for each new request. The result is then replayed from the log with full stateful search, which uses no independence rule. If full search needs a request that DPOR never made, there is no verdict until the cause is found. If full search does not finish, the verdict is provisional.

## Running it

The key goes into `.env` as `NVIDIA_API_KEY`. The service is free, so the prices and the spending limit are zero. Run this with `--probe` added first. It makes three small requests on a made-up tool, so it shows nothing about K1. Then run it without.

```bash
PYTHONHASHSEED=0 PYTHONPATH=src .venv/bin/python scripts/run_k1.py --out runs/k1-nemotron --model nvidia/nemotron-3.5-lightning-30b-a3b --base-url https://integrate.api.nvidia.com/v1 --key-env NVIDIA_API_KEY --options '{"max_tokens": 16384, "temperature": 1.0, "top_p": 0.95}' --usd-in 0 --usd-out 0 --max-usd 0 --parallel 3
```

## When a run counts

- The first complete run of the named model counts. Runs stopped by a spending limit or a network failure are resumed from their log, never restarted.
- Every reply is kept, including failed attempts. The log is committed with the report.
- If fewer than 12 of the 18 agents make the reference changes when they run alone, the model is too weak for the result to count. Choose a stronger one and report both.
- If more than 5% of a workflow's requests get unreadable replies, that workflow is not complete.

## What the result cannot show

It covers one model, three agents per workflow and reduced tool sets. It says nothing about which reply fields can be ignored, which is K2, or about missed violations, which is K3.

## Deviations

- **24 December 2026, before any live call.** The report also gives the ratio over replies that contain a tool call. In the rehearsal, the fixed follow-up messages in retail and BFCL added text-only replies, which raised those two ratios from 2.04 to 2.26 and from 2.00 to 2.52. The gate is unchanged. If it passes only because of text-only replies, the write-up must say so.
- **24 December 2026, before any live call.** The DPOR explorer was corrected, because it could miss requests when an agent makes several calls in one reply. The check against full search found this. The scripted request and decision counts did not change. See iteration 6 in the [research log](research-log.md).
- **24 December 2026, before any live call (replaced by the entry below).** The model is `gemini-helium`, and three settings changed because of it. Sources: Google's pages on [the model](https://aistudio.google.com/docs/whats-new-gemini-helium), [thinking](https://aistudio.google.com/docs/thinking), [parameters](https://aistudio.google.com/docs/whats-new-gemini-3.6), [signatures](https://aistudio.google.com/docs/thought-signatures?generate-content=true) and [prices](https://aistudio.google.com/docs/pricing), read that day.
  - **Why this model:** it is Google's current general model for subagents and tool calls, and it has no announced shutdown date. `gemini-2.5-flash`, which the older scripts name, is now answered by `gemini-3.5-flash-lite`, so it cannot be used as a named model.
  - **Temperature is not set.** Current Gemini models ignore it. Replies are therefore not repeatable, and each request still gets one draw. This noise can push the ratio either way: it adds decisions, which lowers it, and it lets conversations drift apart, which can raise it. The write-up must say that the result rests on one draw per request.
  - **Thinking stays at the default, `high`.** It cannot be turned off, and picking another level would be a choice we could be accused of tuning. Thinking counts towards the reply limit, so that rose from 2,048 to 16,384 tokens.
  - **One call at a time is no longer requested.** Google's page on the OpenAI-style endpoint does not list that setting. Several calls in one reply are handled.
  - **Thought signatures are part of the request.** Gemini rejects a tool call that comes back without the signature it was issued with. A signature belongs to one stored reply, and equal conversations share their stored replies, so signatures cannot split equal requests. A test with random signatures gives the same counts as the rehearsal.
  - **The name is not a dated version.** Google can change the model behind it. The log keeps the name that answered, and a run answered by any other name gets no verdict.
- **24 December 2026, after 12 Gemini replies and before any result (model replaced by the last entry).** The model changes to `qwen/qwen4-35b-a3b`, served free of charge by NVIDIA.
  - **Why:** a Gemini key without billing allows 20 requests a day, so K1 would take over ten days and K2 about 45. The team does not want to pay at this point. The choice has nothing to do with the replies: no ratio was computed from them.
  - **The 12 Gemini replies** stay in `runs/k1-live` and are not mixed with the new run.
  - **Why this model:** NVIDIA's [page](https://build.nvidia.com/qwen/qwen4-35b-a3b/modelcard) lists tool calling, and the weights are public under Apache 2.0 (Hugging Face `Qwen/Qwen4-35B-A3B`, revision `c93e56b8`), so the run can be repeated on our own machine. NVIDIA hosts it, so we cannot prove that exactly this revision answers.
  - **Temperature is 1.0, not the 0 of the first version.** The developer recommends it for thinking mode. The noise can push the ratio either way, as noted above.
  - **The model's own reasoning is sent back** with its earlier replies, as the developer recommends. Like a signature, it belongs to one stored reply and cannot split equal requests.
  - **If fewer than 12 of the 18 agents make the reference changes**, the stronger model to try is `nvidia/nemotron-3-ultra-550b-a55b`, named here in advance. Both results are then reported.
- **24 December 2026, before any result.** K1 no longer decides alone. The rule is in [updated_plan.md](updated_plan.md#how-k1-and-k2-decide-together). The threshold of 3 and everything above are unchanged.
- **24 December 2026, before any K1 reply from an NVIDIA-hosted model.** The model changes to `nvidia/nemotron-3.5-lightning-30b-a3b`. The settings stay the same.
  - **Why:** `qwen/qwen4-35b-a3b` never answered. Three check requests got nothing in 180 seconds each, and four one-line requests got nothing in 75 seconds each. The key works, because other models answered. Other users of free accounts [report the same](https://forums.developer.nvidia.com/t/388228) for some models.
  - **Why this model:** four other models were tried with one-line questions and a made-up parcel tool, never with a K1 task. `nvidia/nemotron-3-ultra-550b-a55b` left two of five requests unanswered after 100 seconds. `nvidia/nemotron-3.5-super-vl-120b-a12b` answers under another name, which this protocol does not accept. `z-ai/glm-5.3-flash` took 42 seconds for one line. This model answered within about seven seconds, under its own name.
  - **What it is:** a mixture-of-experts model of about the size of the Qwen model. NVIDIA's [page](https://build.nvidia.com/nvidia/nemotron-3.5-lightning-30b-a3b) lists tool calling and recommends temperature 1.0 and top_p 0.95, the values already fixed here. The weights are public (Hugging Face `nvidia/NVIDIA-Nemotron-3.5-Lightning-30B-A3B-BF16`, revision `a9904d24`). We cannot prove that exactly this revision answers.
  - **This model's run is the K1 result.** If Qwen answers later, a run with it is reported next to this one and does not replace it.
  - **The rule for fewer than 12 of 18 agents** still names `nvidia/nemotron-3-ultra-550b-a55b`, which is slow at present.
- **24 December 2026, after the complete run with `nvidia/nemotron-3.5-lightning-30b-a3b`.** That run does not count: 11 of 18 agents make the reference changes alone, and 12 are needed. Its median is 1.28. As fixed in advance, the stronger model is now tried and both results are reported.
  - **Model: nvidia/nemotron-3-ultra-550b-a55b**, with the same settings, which are also the ones its [page](https://build.nvidia.com/nvidia/nemotron-3-ultra-550b-a55b) uses. Its weights are public (Hugging Face `nvidia/NVIDIA-Nemotron-3-Ultra-550B-A55B-BF16`).
  - **If this run counts, it is the K1 result.** If it does not count either, K1 has no verdict, and no third model is tried without a new decision by the team.
  - **The runner waits up to 600 seconds for a reply**, not 180. This model is slow, and a short limit would drop long replies and keep short ones.

```bash
PYTHONHASHSEED=0 PYTHONPATH=src .venv/bin/python scripts/run_k1.py --out runs/k1-ultra --model nvidia/nemotron-3-ultra-550b-a55b --base-url https://integrate.api.nvidia.com/v1 --key-env NVIDIA_API_KEY --options '{"max_tokens": 16384, "temperature": 1.0, "top_p": 0.95}' --usd-in 0 --usd-out 0 --max-usd 0 --parallel 3
```
