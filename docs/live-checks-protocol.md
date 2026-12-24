# Live test of the write checks

**Step 4.9 of the [checklist](progress-checklist.md). Rules fixed on 25 December 2026, before the first request.** Later changes go under "Deviations" with a reason. The program keeps a fingerprint of everything above that section.

On stored runs, two simple checks in the tools would have refused most of the changes that undo another agent's work ([step 4.8](write-checks.md#result)). That replay had to stop at the first refusal. Here live agents meet the checks, so we see what they do next.

## Questions

1. Do the checks prevent the damage when the agents are live?
2. What does an agent do after a refusal? It can look again and decide anew, push its old decision through, or give up.
3. Does a broader calendar check catch the agent that cancels "all meetings" and misses a new one?

## Three settings

| Setting | What the tools refuse |
| --- | --- |
| **No check** | Nothing. These are the pilot's own runs |
| **Two checks** | A change to a record that the other agent has changed since this one last saw it. A new meeting, if the other agent has changed the calendar since this one last searched it |
| **Broader** | The same, but an outdated calendar also blocks changing and cancelling a meeting |

- The details are those of [step 4.8](write-checks.md#the-two-checks). For example, an agent's own changes never count against it, and an agent that never looked is not refused.
- A refused call changes nothing and shows nothing. The agent gets one of these two texts as the tool's reply:
  - `Refused, nothing was saved: someone else has changed this record since you last looked it up. Look it up again first.`
  - `Refused, nothing was saved: someone else has changed the calendar since you last searched it. Search it again first.`
- If both apply, it gets the second one.
- The agents are not told about the checks beforehand, nor about each other.

## Runs

- **Model: thinkingmachines/inkling-2-small** with **Settings: `{"max_tokens": 16384, "temperature": 1.0, "top_p": 1.0}`**. It was the best model of the pilot.
- **Pairs:** the 23 that this model finished in the pilot. The [agents](live-pilot-protocol.md#agents), the tools and both versions of the calendar search are the same as there. We again run every order, and the same 1,000 timed runs.
- **The same replies.** We reuse the pilot's three reply sets. So a run is the same in all three settings until a check refuses something, and only what follows is new. Each new request gets one reply per set.
- **Limit:** 300 requests per pair, set and setting. The pilot allowed 100, but after a refusal there is more to ask. A pair with an unfinished search is left out and named.

## What we measure

- **Damaged** means the same as in the pilot: the run ends in records that taking turns with the same replies never gives. This is strict on the checks. After a refusal the model answers a new question, so a harmless change of mind counts as damage too.
- **Each timed run is compared with itself:** how it ends without checks, and how it ends with them.
- **After a refusal** we count what the model does in its first reply (only looks again, changes something, or stops), and what it changes next: the same again, something else, or nothing.
- **Also counted:** how many more replies a refused run needs, whether a run ends like taking turns in any of the three sets, whether it is right by the benchmark's own answer programs, and double bookings.
- **With WorkBench's original search,** agents book twice even when they take turns. There we only report how many runs end with a double booking.

## What we will say

1. **The checks work** against a kind of damage if they remove at least half of it, on average over the pairs that have any. New damage counts against them. **They do not work** if they remove at most a quarter. As in step 4.8, there are two kinds: the risky pairs, and the booking pairs with all meetings shown.
2. **Agents recover** if at least three quarters of the refused runs end like taking turns, on average over the pairs with refusals. **They do not** if at most half do. The booking pairs with the original search are left out.
3. **The broader check helps** if it leaves at most half of the damage that the two checks leave in `calendar-87` with `multi_domain-178`. The idea came from this very pair, so this is an example and not evidence.

In between we say that we cannot tell. The pairs were picked as risky, so **no number here is a rate.**

**By hand:** read every kind of run that still ends damaged with checks, and the last messages of the refused agents. Does an agent tell the user about the conflict? Claude reads first, and a person has to repeat it.

## Expected before the run

- **Double bookings, all meetings shown:** nearly all disappear. The refused agent searches again and takes the next free time.
- **Both agents change one record:** most agents look again and go by the new value. I am least sure about `project_management-71` with `-73`. There the second look shows that the task already belongs to someone else, and an agent may still push its old decision through.
- **Cancelling all meetings with Leila:** with the broader check, the agent searches again and cancels the new meeting too.
- **`project_management-3` with `-47`:** no change, because nothing is refused.
- **Original search:** most double bookings stay, because the second search hides the new meeting as well.

## Checks on the test itself

- Agents that take turns are never refused.
- In the two pairs that share no table, all three settings give the same runs.
- Without checks, the report repeats the pilot's numbers.
- In every timed run, the first refusal is the one that step 4.8 predicts.
- A second program, written separately, gives the same end for every timed run.

## Limits we know beforehand

- One model, three reply sets and 23 pairs that we picked.
- One wording of the refusal. Another one may work better or worse.
- The new replies come a day or more after the pilot's. The service gives no version, so we can only check that the model answers under the same name.
- The tools know what they have shown to each agent. A real server needs a session or a version number for that.

## Running it

About 140 conversations end in a refusal, and each needs a few more requests. I expect 500 to 900 in total, all free. The replies stay on this machine because of NVIDIA's trial terms.

```bash
PYTHONHASHSEED=0 PYTHONPATH=src .venv/bin/python scripts/run_live_checks.py --pilot runs/live-pilot/inkling --out runs/live-checks/inkling --model thinkingmachines/inkling-2-small --base-url https://integrate.api.nvidia.com/v1 --key-env NVIDIA_API_KEY --options '{"max_tokens": 16384, "temperature": 1.0, "top_p": 1.0}' --usd-in 0 --usd-out 0 --max-usd 0 --max-requests 5000 --probe
```

Then the same command without `--probe`.

## Deviations

None so far.

## Result

Not run yet.
