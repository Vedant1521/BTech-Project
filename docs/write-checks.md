# Would a check in the tools have stopped the damage?

**Step 4.8 of the [checklist](progress-checklist.md). Rules fixed on 25 December 2026, before the first replay.** Later changes go under "Deviations" with a reason.

In the [live pilot](live-pilot-protocol.md#result), agents that worked at the same time undid each other's work, and almost no tool complained. Here we take the stored runs and ask whether a simple check inside the tools would have stopped that. It needs no model request.

## The two checks

1. **Changed record.** A tool refuses to change or delete a record if the other agent has changed it since this agent last saw it.
2. **Changed calendar.** The calendar refuses a new meeting if the other agent has changed the calendar in any way since this agent last searched it. The first check cannot stop a double booking, because a new meeting is a new record.

Details:

- An agent has **seen** a record if a tool reply showed it, or if the agent wrote to it itself. Looking up one field counts.
- An agent that has never seen the record, or never searched the calendar, is not refused.
- Its own changes never count against it.
- What the other agent did counts as a change only if the record is different afterwards.
- A write to a changed record is refused even if it writes what is already there. Otherwise two agents that both move a task one list further would lose one of the two moves.
- If WorkBench's own tool refuses a call, the checks have nothing to do.

## How the runs are replayed

- **The same runs as in the pilot:** every order of each pair in each of the three reply sets, and the same 1,000 timed runs per set, for both models.
- **A run is followed only to its first refusal.** The tool remembers what it has shown to each agent, and its replies stay the same. So the stored replies are valid until a check refuses something. After that the agent would read something new, and nobody knows what it would do.
- **A run is damaged** if it ends in records that taking turns with the same replies never gives. This is the pilot's own measure.
- Each damaged run is one of three:
  - **Stopped before any change.** The refused agent had not changed anything yet. If it starts over once the other one has finished, the run ends as if they had taken turns.
  - **Stopped halfway.** The refused agent had already changed something.
  - **Let through.** No check refused anything.
- If a check refuses something in a run that is not damaged, that is a **needless refusal**.
- We test the first check alone, the second alone, and both together.

## What we will say

- **A check helps** against a kind of damage if it stops at least half of the damaged runs, on average over the pairs that have any. **It does not help** if it stops at most a quarter. In between we say that we cannot tell. There are two kinds of damage: the pilot's risky pairs, and its booking pairs with all meetings shown. Inkling, the best model, decides. Lightning is reported next to it.
- **A check is complete** for a pair if no order that it lets through ends in damage, in any of the three sets.
- For needless refusals and for runs stopped halfway we only give numbers. The pairs were picked as risky, so **no number here is a rate.**

## Expected before the replay

This follows from reading the runs by hand in step 4.4.

- The first check stops most of the damage in the four risky pairs in which both agents change the same record: `calendar-26` with `-29`, `customer_relationship_manager-9` with `-70`, `customer_relationship_manager-30` with `-40`, and `project_management-71` with `-73`. It lets some runs through in which an agent was shown the newer record and still went by the older one.
- The second check stops the damage in `calendar-87` with `multi_domain-178`, and every double booking with all meetings shown.
- Neither helps in `project_management-3` with `-47`, where one agent reads in the middle of the other's bulk change.
- With WorkBench's original search, the second check refuses many bookings but cannot prevent the double ones. That search hides new meetings even from agents that take turns.

## Tests of the replay itself

- Agents that take turns are never refused.
- Pairs that share no table are never refused.
- The share of damaged runs is the one in the pilot's report, pair by pair and set by set.
- A second program, written separately, gives the same verdict for every run.

## Limits we know beforehand

- The replay shows whether a check would have refused the bad change. It does not show what the agent does next. Only live agents can show that (step 4.9, a proposal).
- It assumes that the tool knows what each agent has seen. A real server would get this from the agent, for example as a version number that the agent sends back with its change.
- It covers the one pair that did not finish only for Lightning, not for Inkling.
- Neither check covers a meeting that is moved to a time that has just been taken.
- An agent can send several calls in one reply. If a search and a change come together, the tool counts the record as seen, although the agent decided on the change before it read the search result.

## Deviations

None so far.
