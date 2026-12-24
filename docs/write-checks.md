# Would a check in the tools have stopped the damage?

**Step 4.8 of the [checklist](progress-checklist.md). Rules fixed on 25 December 2026, before the first replay.** Later changes go under "Deviations" with a reason. [Result](#result)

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

None since the first replay. Before it, writing the tests led to one correction: a write is now refused even if it writes what is already there. The last two limits were added at the same time.

## Result

**Replayed on 25 December 2026. Both checks are needed: each one stops one kind of damage and hardly touches the other.** The reports hold only counts: [Inkling](../runs/live-pilot/inkling/write-checks.json), [Lightning](../runs/live-pilot/lightning/write-checks.json). The script is [report_write_checks.py](../scripts/report_write_checks.py).

Share of the damaged runs that a check stops, on average over the pairs that have any. Inkling first, Lightning in brackets:

| Check | Risky pairs | Booking pairs, all meetings shown |
| --- | --- | --- |
| Changed record | 67% (74%), **helps** | 0% (0%), does not help |
| Changed calendar | 9% (0%), does not help | 100% (100%), **helps** |
| Both | 76% (74%), **helps** | 100% (100%), **helps** |

Inkling has six risky and six booking pairs with damaged runs, Lightning four and four. Over all pairs, both checks together let 403 of Inkling's 9,850 damaged runs through, and 278 of Lightning's 5,756.

### Pair by pair

With both checks, in percent of the timed runs. Inkling first, Lightning in brackets where it ran the pair:

| Risky pair | Damaged | Stopped | Let through | Refused needlessly |
| --- | --- | --- | --- | --- |
| `customer_relationship_manager-9` with `-70` | 39.9 (16.3) | all (all) | 0 (0) | 10.0 (18.1) |
| `project_management-71` with `-73` | 37.8 (28.6) | all (all) | 0 (0) | 0 (0) |
| `calendar-87` with `multi_domain-178` | 26.7 | 14.4 | **12.4** | 0.1 |
| `customer_relationship_manager-30` with `-40` | 16.0 | all | 0 | 12.8 |
| `calendar-26` with `-29` | 10.0 (50.8) | all (49.0) | 0 **(1.8)** | 24.2 (0) |
| `project_management-3` with `-47` | 1.1 (7.5) | none (none) | **1.1 (7.5)** | 0 (0) |
| `project_management-26` with `-70` | 0 | – | – | 27.9 |

- **All booking pairs are complete:** no order that the calendar check lets through ends in damage, in any set of either model. The same holds for the record check in Inkling's first, second, fourth, fifth and last pair above, and in Lightning's first two.
- **The e-mail pair** did not finish for Inkling. For Lightning, none of its timed runs is damaged. A few rare orders are, and the checks do not stop all of them.

### What gets through both checks

Three causes cover all 681 runs that got through. I read the most common ones by hand, and a script found the same causes in all the others.

- **Cancelling all.** In `calendar-87` with `multi_domain-178`, one agent cancels all future meetings with Leila, from the list it has found. The other one books a new meeting with Leila in between. None of the meetings on the list has changed, so nothing is refused, and the new meeting stays.
- **Reading in the middle of a bulk change.** In `project_management-3` with `-47`, one agent moves all of Dmitri's tasks while the other is still handing tasks over to Dmitri. The first one sees only some of them.
- **Repairing what is not broken.** In one set of `calendar-26` with `-29`, a Lightning agent checks its own work, finds the other agent's newer time, and sets its own time again. That undoes the other agent's move. (It also leaves out the date, but with the date the move would be lost just the same.) It had seen the newest record, so no check of this kind can object.

### What the checks cost

- **Needless refusals.** In the risky pairs 11% of Inkling's runs and 4% of Lightning's. In the booking pairs with all meetings shown, none for Inkling and 7% for Lightning.
- **Why they happen.** In `project_management-26` with `-70`, the two agents change different fields of the same task. In the other pairs, the late write happens to end like taking turns.
- **With WorkBench's original search,** the calendar check refuses 27% of the runs of either model. That cannot prevent the double bookings, because this search hides new meetings even from an agent that looks again.

### Stopped halfway

In three of Inkling's six booking pairs and in `calendar-87` with `multi_domain-178`, the refused agent had already created a to-do task. If it simply started over, it would create the task twice. So an agent has to go on from the refused call. In `customer_relationship_manager-30` with `-40` it had already handed over two customers, which it could repeat without harm.

If only the runs that were stopped before any change count, both checks together still stop 61% in Inkling's risky pairs and 56% in its booking pairs. No verdict changes.

### Against what I expected

- **Right:** the record check in the four pairs that change the same record, the calendar check against every double booking, no help in `project_management-3` with `-47`, and no help with the original search.
- **Wrong:** the calendar check stops only half of the damage in `calendar-87` with `multi_domain-178`. I had overlooked the agent that cancels.
- **Only partly:** an agent that goes by an older record although it was shown the newer one. This appears in one set of one pair, and only with Lightning.

### Is the replay right?

- None of the 228 turn-taking runs is refused, and none of the 12,000 timed runs of pairs that share no table.
- The share of damaged runs is the one in the pilot's report in all 114 finished searches.
- A second program shares no code with the first for searching, for the agents, for the timing or for the rules. It gives the same verdict for all 114,000 timed runs and for every order.
- Whenever a run was stopped before any change, the other agent had so far had exactly the replies that it gets when it goes first. So starting over does end like taking turns.

### What it means for the study

- **A version number per record** stops agents from overwriting each other. Ten of the 20 servers in [our survey](reply-survey.md) return a time that could serve as one. Seven of the 20 [already check a version](server-checks.md#result), but only in a few of their tools.
- **Bookings need a check on the whole calendar,** and a search that shows every meeting.
- **"All of them" tasks need more.** A calendar check that covers every change, not only new meetings, also stops the cancelling agent, as the [live test](live-checks-protocol.md#result) shows. It refuses more harmless changes.
- **Not shown here:** whether an agent recovers after a refusal. In the [live test](live-checks-protocol.md#result) every refused agent did. The pairs were picked as risky, so no number here is a rate.
