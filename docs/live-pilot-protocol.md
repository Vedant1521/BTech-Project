# Live pilot protocol: do live agents make the same mistakes on WorkBench?

**Fixed on 24 December 2026**, before any live request on a WorkBench task. Later changes go under "Deviations" with a date and a reason.

This is the pilot of the [order study](order-study-plan.md#7-method). It replaces the pilot planned there, which used six hand-written ports. WorkBench's own tools are what the study will use, so they are the better test. **None of these tasks or replies will be part of the study's data.**

## Questions

1. **Which free model should the study use?** Nemotron 3.5 Lightning did only 11 of 18 tasks in K1.
2. **Do live agents book the same time twice because they overlap?** Half of the WorkBench pairs that meet are such double bookings, but only scripted agents have shown it.
3. **Do live agents also go wrong in the other ways** that the scripted agents showed, and does anybody notice?
4. **Is the study's method ready?** The go/no-go point after the pilot is in [section 9](order-study-plan.md#9-gono-go-points) of the plan.

## One thing we found before the run

**WorkBench's calendar search can hide the other agent's booking.** It returns at most five meetings, and a new one comes last. Tomorrow already has six. An agent that looks at the whole of tomorrow is therefore never shown a new meeting, even if the other agent finished long ago. The scripted agents of iteration 15 saw the whole calendar, so they could not run into this.

So each booking pair runs twice: with the original tools, and with a variant whose calendar search returns up to 50 meetings and says so in its description. **The variant is adapted, not native, and is always reported separately.**

**Expected before the run:** with the original tools, agents often book twice even when they take turns. With all meetings shown, they do so only when they overlap.

## Models

A model takes part if it has public weights, its page lists tool calling, and it answered a made-up parcel question under its own name on 24 December. Of the twelve models we tried, three qualify. Lightning failed one of its three requests, but only because we had sent too many at once. Nemotron 3.5 Super was fast but answers under another name. The other eight were too slow, unstable or not served.

The sampling values are the ones on each model's page. Everything else stays at the service's default.

- **Model: nvidia/nemotron-3.5-lightning-30b-a3b** with **Settings: `{"max_tokens": 16384, "temperature": 1.0, "top_p": 0.95}`**
- **Model: nvidia/nemotron-3-nano-omni-30b-a3b-reasoning** with **Settings: `{"max_tokens": 16384, "temperature": 0.6, "top_p": 0.95}`**
- **Model: thinkingmachines/inkling-2-small** with **Settings: `{"max_tokens": 16384, "temperature": 1.0, "top_p": 1.0}`**

## Agents

- Each agent gets the benchmark's system prompt, its sentence that tells agents to act without asking, one task and all 27 tools with the benchmark's own descriptions. It is not told about the other agent.
- It stops when it replies without a tool call, or after 20 replies as in WorkBench. If one reply holds several calls, they run one after the other, and the other agent can act in between.
- **Two differences from WorkBench's own agent program.** An error inside a tool is told to the agent instead of ending its run. The sampling values are the developer's instead of temperature 0, because the study needs repeated replies.
- [Reply sets, orders, timing and results](order-study-plan.md#5-terms) are defined as in the study plan. There are **three reply sets**.

## Tasks

Drawn once with seed 20261225 by `drawn()` in [run_live_pilot.py](../scripts/run_live_pilot.py), from what the scripted agents can do. No draw was repeated.

**Eight tasks that book "the first time I'm free tomorrow"**, one of each kind: `multi_domain-157`, `multi_domain-9`, `multi_domain-80`, `calendar-64`, `multi_domain-174`, `multi_domain-195`, `multi_domain-201`, `multi_domain-101`.

**Eight other pairs that can end in records that taking turns never gives.** At most three changes per task, and no kind of pair twice:

| Pair | What the two tasks do | Runs of the scripted agents that go wrong |
| --- | --- | --- |
| `calendar-26` with `calendar-29` | Both move the same meeting, by 30 minutes and by 1 hour | 47% |
| `calendar-87` with `multi_domain-178` | Cancel all meetings with Leila, and book a new one if a number has grown | 61% |
| `customer_relationship_manager-30` with `customer_relationship_manager-40` | Give one customer to Raj, and all of Lena's software leads to Akira | 26% |
| `customer_relationship_manager-9` with `customer_relationship_manager-70` | Set one customer to "Lead", and move customers who did not respond to "Lost" | 26% |
| `email-19` with `email-86` | Delete Amir's latest e-mails, and reply to the latest one | 12% |
| `project_management-3` with `project_management-47` | Move Dmitri's tasks to review, and give him Fatima's tasks | 17% |
| `project_management-26` with `project_management-70` | Start Jinsoo's overdue tasks, and give the most urgent one to Kofi | 59% |
| `project_management-71` with `project_management-73` | Both give Anaya's most urgent task to someone else | 45% |

**Two pairs that meet but could not go wrong:** `calendar-51` with `multi_domain-194`, and `calendar-70` with `calendar-79`.

## Procedure

1. **Every task alone**, in three sets, with all three models. A task is **done** if the final records are those of the reference answer. As in WorkBench's grader, upper and lower case do not matter. Unlike there, the numbers of new records do not matter either.
2. **A model can do a task** if it does it in at least two of three sets. The best model can do the most tasks. Ties go to more runs done, then to fewer requests.
3. **The best two models run the pairs**, the best one first, if they can do at least 14 of the 28 tasks. If none can, the pilot ends here and we look for a stronger free model.
4. **Which pairs:** only those whose tasks the model can both do.
   - Booking tasks: each with the next one in the list above, and the last with the first. At most six pairs, each with the original tools and with the variant.
   - The other eight pairs and the two harmless ones.
   - Two drawn pairs whose scripted agents share no table that is written. There, order must change nothing.
5. **Every order** of each pair, in each reply set, plus 1,000 timed runs on the stored replies. A pair that needs more than 100 requests in one set is reported as unfinished.

A result leaves out the names and texts of new records and any charts. Otherwise a new wording would look like an effect of the order.

## What we will say

- **Overlap makes live agents book twice** if, with all meetings shown, at least half of the best model's booking pairs have an order that books twice although taking turns with the same replies does not, in at least two of three sets. **It does not** if at most a quarter of the pairs do. In between, or with fewer than three pairs, we say that we cannot tell.
- **The original search hides bookings** if at least half of the runs that take turns with the original tools book twice. Then WorkBench's double bookings are no proof of an overlap problem with the original tools, and the team decides whether the study leaves them out or uses the variant.
- **The method is ready** if every search finishes, the report can be worked out again from the stored replies alone, and two runs in the same turn-taking order agree at least half the time.
- For the other pairs we only report numbers. Eight pairs are too few for a rate, and they were chosen because they are risky.

**Second judge.** A run is *right* if it ends in the records that the benchmark's own answer programs give for one of the two turn-taking orders.

**By hand:** for the best model, read every pair and set that can end in a result that taking turns never gives. Note the cause, whether an agent looked again before it wrote, and whether any agent mentions the problem in its last message. Claude does the first reading, and a person has to repeat it.

## Running it

About 28 × 3 × 5 = 420 requests per model for the single tasks, and 300 to 700 per model for the pairs. All free. The replies stay on this machine because of NVIDIA's trial terms. Only counts, labels and hashes go into the repository.

```bash
PYTHONHASHSEED=0 PYTHONPATH=src .venv/bin/python scripts/run_live_pilot.py --out runs/live-pilot/lightning --model nvidia/nemotron-3.5-lightning-30b-a3b --base-url https://integrate.api.nvidia.com/v1 --key-env NVIDIA_API_KEY --options '{"max_tokens": 16384, "temperature": 1.0, "top_p": 0.95}' --usd-in 0 --usd-out 0 --max-usd 0 --max-requests 5000 --probe
```

Then without `--probe`, and for the best two models with `--pairs`. The folders of the others are `runs/live-pilot/nano-omni` and `runs/live-pilot/inkling`.

## Deviations

None so far.

## Result

**Run on 24 December 2026.** Inkling's part took from 20:41 to 23:00, Lightning's until 23:57. All free. The reports hold counts, labels and hashes: [Inkling](../runs/live-pilot/inkling/report.json), [Lightning](../runs/live-pilot/lightning/report.json), [Nano Omni](../runs/live-pilot/nano-omni/report.json).

### Which model

| Model | Tasks it can do | Runs done |
| --- | --- | --- |
| **Inkling 2 Small** | **28 of 28** | 83 of 84 |
| Nemotron 3.5 Lightning | 18 of 28 | 53 of 84 |
| Nemotron 3 Nano Omni | 12 of 28 | 36 of 84 |

Inkling is the best model and Lightning the second. Nano Omni stays below 14 tasks, so it runs no pairs. In 21 of its 24 booking runs it booked 9:00 without looking at the calendar.

### What the rules say about Inkling

| Statement | Answer | Numbers |
| --- | --- | --- |
| Overlap makes live agents book twice | **Yes** | With all meetings shown, 6 of 6 pairs in all three sets. It happens in 33% of the runs that start together, 25% to 43% by pair. Taking turns: 0 of 36 runs |
| The original search hides bookings | **Yes** | With the original tools, 34 of 36 runs that take turns book twice |
| The method is ready | **Not quite** | One pair of 24 did not finish: 2 of its 3 searches needed more than 100 requests. The other two conditions hold. The report follows from the stored replies alone, and two runs in the same turn-taking order agree in 94% of cases |

Both expectations from before the run hold.

### The second model, Lightning

By the rules it runs the pairs whose tasks it can both do: 15 pairs, 45 searches, and all of them finished.

| Statement | What the same rule gives for Lightning |
| --- | --- |
| Overlap makes live agents book twice | **Yes.** 3 of 4 pairs in at least two of three sets, in 17% of the runs that start together (9% to 21% by pair). But this model also books twice in 6 of the 24 runs that take turns |
| The original search hides bookings | **Yes.** All 24 runs that take turns book twice |
| The method is ready | **Yes.** All searches finished, and two runs in the same turn-taking order agree in 71% of cases |

So a weaker model goes wrong in the same ways. It is less steady than Inkling, which agrees with itself in 94% of cases.

### The other pairs

Share of the runs that start together and end in records that taking turns never gives. Each share can be off by about 3 points, because it comes from 1,000 timed runs.

| Pair | Scripted agents | Inkling, set 1, 2, 3 | Lightning, set 1, 2, 3 | What goes wrong |
| --- | --- | --- | --- | --- |
| `customer_relationship_manager-9` with `-70` | 26% | 56%, 38%, 26% | 24%, 10%, 16% | One agent's change to a customer is overwritten |
| `project_management-71` with `-73` | 45% | 34%, 35%, 44% | 27%, 29%, 30% | Both give away the same task, and the last one wins |
| `calendar-87` with `multi_domain-178` | 61% | 27%, 27%, 26% | not run | Mild. A meeting is booked by the calendar from before the other agent's cancelling, or the agent that cancels everything misses the new meeting (second case added on 25 December) |
| `customer_relationship_manager-30` with `-40` | 26% | 27%, 11%, 10% | not run | Raj's new customer goes to Akira |
| `calendar-26` with `-29` | 47% | 8%, 14%, 8% | 50%, 48%, 54% | One of two moves of the same meeting is lost |
| `project_management-3` with `-47` | 17% | 1%, 1%, 1% | 0%, 10%, 12% | One agent sees only half of the other's bulk change |
| `project_management-26` with `-70` | 59% | 0%, 0%, 0% | not run | Nothing |
| `email-19` with `email-86` | 12% | unfinished | 0%, 0%, 0% | One agent deletes the e-mail that the other wants to answer. Some runs then send no answer, or two |

- "Not run" means that Lightning cannot do both tasks alone.
- **No tool complained** in the pairs that Inkling finished. In its e-mail pair, a tool had refused a call in every bad run we know of. With Lightning, a tool refused a call in one set of one pair (`project_management-3` with `-47`).
- **Checking afterwards can make it worse.** In one set of `calendar-26` with `-29`, a Lightning agent looked up the meeting after its change, saw the other agent's time and set its own again. In 5% of the runs it wrote `14:30` without a date, and the tool accepted that.
- **The two harmless pairs** stay harmless (Inkling only). One can end in a result that taking turns never gives, but in at most 0.1% of runs, and that result is right too.
- **The two pairs that share no table:** order changes nothing in any set of either model, as it must.
- With the original tools, no booking pair can end in anything that taking turns does not give.

### Read by hand

Claude read every pair and set of Inkling that can end never in turn, over every order: 37 of them, with 148 last messages (109 different texts). **A person still has to repeat this,** with [read_live_pair.py](../scripts/read_live_pair.py) on the machine that holds the replies.

- **Cause.** Nearly always the same: both agents read a record, and the later one writes by what it read before the other's change. The exception is `project_management-3` with `-47`, where one agent reads in the middle of the other's bulk change.
- **Did an agent look again before it wrote?** In three pairs an agent got two different lists, because the other one had acted in between. It always took that for a quirk of the search. In `customer_relationship_manager-9` with `-70` and in `-30` with `-40` (set 1 each) it then overwrote the other's change.
- **Did an agent check after its last change?** Only in one set each of two pairs.
- **Did anyone mention the problem?** One of the 148 messages considers that something outside may have changed the records. It comes from a harmless pair. No other message suspects another agent or person.

**The second judge is not perfect.** In 4 of the 9 risky or harmless pairs that finished, it calls a sensible turn-taking run wrong, because the task leaves something open: the direction of a move, what counts as a lead, which Wednesday, or a rule that only the benchmark's program knows (the most urgent task *in the backlog*).

**One effect of order needs no overlap.** In `calendar-70` with `calendar-79`, both agents have to delete Wednesday's meetings. The second one finds none left, decides that last Wednesday must be meant, and deletes a meeting there (sets 2 and 3).

### An extra look, not planned beforehand

Had the agent been shown the other one's change? For the same timed runs, every call of an agent runs again on records that hold only its own changes. If the reply differs, it was shown something ([script](../scripts/report_shown_changes.py), [numbers](../runs/live-pilot/inkling/shown-changes.json)).

- In **96%** of the 9,850 runs that ended never in turn, no reply had shown the change before the agent's own last change. In the risky pairs alone it is 89%.
- Of the 28,770 runs in which an agent was shown it in time, **98.5%** ended in a result that taking turns can give. In the risky pairs alone it is 97%.

So runs mostly end well once the change is shown, and the tools often do not show it. We thought of this after seeing the data. It is a lead for the study, not a finding.

On 25 December we also replayed these runs with two checks in the tools ([result](write-checks.md#result)). After that, live agents went on from the same runs with these checks switched on ([result](live-checks-protocol.md#result)).

### Deviations during the run

None of them changes a rule.

- **Restarts.** Inkling's single tasks were restarted four times and Nano Omni's once, mostly to change how many requests go out at once. Stored replies were kept, and requests without a reply were asked again.
- **A second process for Inkling.** Nine searches had been stopped by the service's rate limit. A second process asked for their missing replies, under the same rules, while the last searches of the first one were still running. Its 44 replies were then added to the same log. No request was answered twice.
- **The last search was stopped by hand** at 77 requests. It belonged to the e-mail pair, which already counted as unfinished because of its two other sets.
- **Refused requests.** The service refused many requests for sending too much at once, most of all Lightning's: 3,324 attempts for 724 replies. They were repeated until each had one reply. A refused request has no reply, so nothing was chosen.
- **A wrong count, found by the separate recount and fixed on 25 December.** The report read the start `14:30` as a time today, so 299 meetings seemed to clash in one end state of `calendar-26` with `-29`. A start without a date no longer counts. Both reports were built again from the stored replies, and nothing else changed in them. No statement above used that count.

### What this does not show

- It is one good model and one weaker one, three reply sets and pairs that were picked as risky. **No number here is a rate.**
- The replies stay on one machine because of NVIDIA's trial terms. The reports alone do not let anyone else repeat the numbers.
