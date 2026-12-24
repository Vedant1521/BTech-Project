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

None of them changes a rule.

- **The first 21 replies went to the wrong folder.** Loading a benchmark changes the program's folder for a moment. Two threads did this at once, so the log ended up in the WorkBench folder. I stopped the run, moved the replies into the project and repaired the program. A clean program asks for exactly these 21 requests.
- **A new order of work after 99 replies.** Most threads were waiting for the same replies. The program now keeps related pairs apart. It sends the same requests, and the rehearsal gives the same results.
- **More requests at once:** 8 in the first part, then 12. The command above sends 6.
- **Refused requests.** The service refused 15 requests because we sent too many at once, and broke off one connection. They were repeated until each had its reply. A refused request has no reply, so nothing was chosen. No request was answered twice.

## Result

**Run on 25 December 2026, from 01:48 to 02:47.** 518 new replies, all free. The [report](../runs/live-checks/inkling/report.json) holds counts, labels and hashes.

**The checks prevent most of the damage, and every refused agent recovers.** Over all pairs, 9,850 of 69,000 timed runs end damaged without checks, 403 with the two checks and 32 with the broader one.

| Statement | Two checks | Broader |
| --- | --- | --- |
| The checks work: risky pairs | **Yes.** 76% of the damage is gone | **Yes.** 83% |
| The checks work: booking pairs, all meetings shown | **Yes.** 100% | **Yes.** 100% |
| Agents recover | **Yes.** 100% of the refused runs end like taking turns with the same replies | **Yes.** 100% |
| The broader check helps (one example) | – | **Yes.** No damage left, instead of 12.4% |

### Pair by pair

In percent of the timed runs. "More replies" is per refused run.

| Pair | Damaged, no check | Two checks | Broader | Refused, two checks | Broader | More replies, two checks | Broader |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `customer_relationship_manager-9` with `-70` | 39.9 | 0 | 0 | 50 | 50 | 1.3 | 1.3 |
| `project_management-71` with `-73` | 37.8 | 0 | 0 | 37.8 | 37.8 | 3.9 | 3.9 |
| `calendar-87` with `multi_domain-178` | 26.7 | 12.4 | 0 | 14.5 | 26.9 | 2 | 2.6 |
| `customer_relationship_manager-30` with `-40` | 16 | 0 | 0 | 28.8 | 28.8 | 1.6 | 1.6 |
| `calendar-26` with `-29` | 10 | 0 | 0 | 34.2 | 34.2 | 4 | 2.3 |
| `project_management-3` with `-47` | 1.1 | 1.1 | 1.1 | 0 | 0 | – | – |
| `project_management-26` with `-70` | 0 | 0 | 0 | 27.9 | 27.9 | 3.1 | 3.1 |
| **Booking pairs, all meetings shown** | | | | | | | |
| `multi_domain-174` with `-195` | 42.8 | 0 | 0 | 42.8 | 42.8 | 2 | 2 |
| `multi_domain-195` with `-201` | 41.3 | 0 | 0 | 41.3 | 41.3 | 2 | 2 |
| `calendar-64` with `multi_domain-174` | 32.3 | 0 | 0 | 32.3 | 32.3 | 2.2 | 2.2 |
| `multi_domain-157` with `-9` | 28.1 | 0 | 0 | 28.1 | 28.1 | 2 | 2 |
| `multi_domain-9` with `-80` | 27.3 | 0 | 0 | 27.3 | 27.3 | 2 | 2 |
| `multi_domain-80` with `calendar-64` | 25.1 | 0 | 0 | 25.1 | 25.1 | 2 | 2 |

- **Over every order,** not only the timed runs: without checks, 13 of 15 pairs have an order that ends damaged. (This leaves out the original search and the two pairs that share no table.) With the two checks it is 3, and with the broader one 2. In no order at all does a refused run end damaged.
- **The e-mail pair** is missing, because Inkling did not finish it in the pilot.

### What agents do after a refusal

- **They look again first.** All 146 first replies after a refusal only look something up. With the broader check it is all 169.
- **They change their mind when they have to.** Take the 12,155 runs that the two checks refuse, without the original search. In the 9,447 of them that ended damaged without checks, no agent made its old change again. It did something else in 82% and changed nothing more in 18%. In the 2,708 that were fine anyway, every agent made the same change again.
- **Why this counts.** An agent that just repeats its change would end where it ends without checks. So recovering takes a new decision.
- **It costs little:** 1.3 to 4 more replies per refused run, depending on the pair.
- **They tell the user.** With the two checks, the refused agents end with 108 different messages. I read all of them, and each one mentions the change or the refusal. In the pilot, one of 148 messages suspected a change from outside. With the broader check, 3 of 121 messages leave it out. One of them cancelled a meeting that the other agent had just booked, and only names it in its list. One found nothing new on its day. The third gives its user outdated information, see below.

### What still goes wrong

- **What no check sees.** None of the damaged runs that are left had a refusal. I read every kind of them. They have two causes that step 4.8 already found: an agent cancels from its old list (12.4% of `calendar-87` with `multi_domain-178`, gone with the broader check), or it reads in the middle of the other's bulk change (1.1% of `project_management-3` with `-47`). In all of them both agents report success. Over every order there is one more case, `calendar-70` with `-79`. It has the second cause too, and it never came up in the timed runs.
- **The refusal does not say what changed.** In two of three sets of `project_management-26` with `-70`, an agent looked up only fields that were still the same. It missed that the task had a new owner and moved it anyway. That ends like taking turns only because both changes fit together. In the third set it noticed this afterwards and took its change back. Another agent, stopped by the broader check, only searched its own day again. Then it told its user about two meetings on another day that the other agent had just cancelled.
- **Hidden meetings stay hidden.** With WorkBench's original search, 93% of the runs end with a double booking without checks and 95% with them. In one reply set a check even did harm. Without it, the agent looked again after booking, saw the clash and moved its meeting. With it, the agent had just searched again, as it was told, and trusted the result.
- **Like taking turns is not always right.** By the benchmark's own answers, 74% of the refused runs in the risky pairs are right, and all in the booking pairs with all meetings shown. The rest come from tasks that leave something open, as in the [pilot](live-pilot-protocol.md#read-by-hand). In `calendar-26` with `-29`, for example, one task does not say in which direction to move the meeting.
- **Needless refusals.** In the risky pairs 11% of the runs, with either check. In the two harmless pairs 15.2% and 0% with the two checks, but 30.8% and 33.6% with the broader one. None of these runs ends damaged.

### Against what I expected

- **Right:** nearly all double bookings disappear, the cancelling agent also cancels the new meeting, `project_management-3` with `-47` does not change, and the original search keeps its double bookings.
- **Better than I expected:** I thought that most agents would go by the new value. All of them did, also in `project_management-71` with `-73`, where I was least sure.
- **Not expected:** the case in which a check did harm.

### Is it right?

- Agents that take turns are never refused, and the two pairs that share no table are the same in all settings.
- Without checks, the report repeats the pilot's numbers in all 69 searches.
- In all 138,000 timed runs with checks, the first refusal is the one that the rules of step 4.8 give. A test compares the counts of refused runs with [that step's report](../runs/live-pilot/inkling/write-checks.json).
- A second program shares no code with the first for searching, for the agents, for the timing or for the checks. It gives the same end for all 207,000 timed runs, and the same number of possible ends over every order.

### What it means for the study

- **The replay of step 4.8 was a good forecast.** It said that the two checks stop 76% of the damaged runs in the risky pairs and all in the booking pairs. Live, 76% and 100% of the damage is gone, because every refused agent recovers. So for a model like this one, the study can tell from stored runs what a check would have prevented. A weaker model has to show this first.
- **Four things a tool needs.** It refuses an outdated change. It checks the whole list if the decision depends on the list. Its search shows what changed. Its message tells the agent to look again. It should probably also say what has changed, but we have not tested that.
- **The check is not our idea.** Seven of 20 real servers [have one in some of their tools](server-checks.md#result). We can say how much it helps, what it costs and what agents do next.

### What this does not show

- **100% is not a guarantee.** The timed runs repeat the same conversations. Behind the 12,155 runs that the two checks refuse, without the original search, are only 81 different conversations, from three reply sets of one good model. Rarer failures can be missing.
- The message tells the agent what to do. Whether agents recover from a bare error is not tested.
- Our tools remember what each agent has seen. Most real ones leave that to the agent.
- The pairs were picked as risky, so **no number here is a rate.** A person still has to repeat the reading, with [read_live_pair.py](../scripts/read_live_pair.py) on the machine that holds the replies.
