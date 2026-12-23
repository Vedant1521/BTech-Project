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

- **Model:** one model, written here before the first live call. **Model: not chosen yet.**
- **Settings:** temperature 0, one tool call at a time where the provider supports it, and one draw per distinct request. A repeated request reuses the stored reply.
- **Texts:** system prompts, task texts, pages and files come from the pinned upstream commits and are checked by SHA-256.
  - τ²-bench simulates its customer with a second model. Here the customer's notes are the first message. If the agent then replies without a tool call, it gets one fixed answer: "Yes, I confirm. Please go ahead with anything that is still left to do."
  - BFCL's later user messages are sent one by one, each after the agent replies without a tool call.
  - WorkBench uses its own "act without confirmation" text.
- **Tools and data:** those of the ports. Agents see only the tools that the three reference tasks use.
- **Limit per agent:** its reference number of tool calls plus 5. An agent that asks for more is stopped and counted.
- **Bad calls:** an unknown tool or invalid arguments gets an error message, as agent frameworks do, and the agent continues. A reply that cannot be read at all stops the agent and is counted.

## Collecting requests

Field-level DPOR explores each workflow and calls the model for each new request. The result is then replayed from the log with full stateful search, which uses no independence rule. If full search needs a request that DPOR never made, there is no verdict until the cause is found. If full search does not finish, the verdict is provisional.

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
