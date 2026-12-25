# The study's program (step 4.15)

**Status, 25 December 2026: built and tested with stand-in models. No live request has been made with it.** It turns the method in the [study plan](order-study-plan.md#7-method) into a program. It does not freeze any rule. That is step 4.16, after the team's decisions in step 4.11.

The main program is [run_order_study.py](../scripts/run_order_study.py). Three parts matter most to a reader in a hurry:

- [What the tests showed](#what-the-tests-showed) questions four points of the study plan. Please read it before step 4.16.
- [Testing methods](#testing-methods-rq4) has a result on real replies: most overlap errors of our live pilot could have been foretold from runs in which each agent worked alone.
- [Asking only after the first news](#asking-only-after-the-first-news) gives the rate of errors over *all* pairs with a few hundred requests.

## Stages

Each stage reads the stored replies and the output of the stage before. A stopped run continues with the same command, and no stored reply is asked for twice.

| Stage | What it does | Needs a model |
| --- | --- | --- |
| `alone` | Every task alone, in 3 reply sets | Yes |
| `pairs` | Finds all pairs that meet, from the runs alone. Gives RQ1 | No |
| `draw` | Draws the sample and the control pairs with the committed seed | No |
| `run` | Every order of each drawn pair, in 10 reply sets | Yes |
| `confirm` | 20 fresh reply sets for each pair with excess error | Yes |
| `report` | All measures, from the stored replies alone | No |
| `forecast` | How often each pair ends in an error, and how often an agent is told something new. Needs only `alone` | No |
| `continue` | Draws runs with news and lets the agents go on from there ([why this is enough](#asking-only-after-the-first-news)) | Yes, few requests |

- **No live request before the rules are frozen.** The program reads `docs/order-study-protocol.md`, which step 4.16 will write. Without that file only a rehearsal with a stand-in model works.
- **The second and third model** use the sample drawn for the main model.
- **Controls come first.** If order changes something in a control pair, the program stops before it asks for anything else.
- **A missing reply stops the stage.** With `--allow-missing` it goes on and reports how many are missing.

This rehearses a stage on the made-up store. It sends nothing and needs no benchmark:

```bash
PYTHONHASHSEED=0 PYTHONPATH=src .venv/bin/python scripts/run_order_study.py alone --out runs/order-study/practice --rehearse --databases practice --study '{"by_group": true, "booking_apart": true, "most_requests": 300}'
```

Without `--databases` it uses all seven databases of the three benchmarks, and the stand-in repeats their reference answers.

## Settings that wait for the team

| Setting | Choices | Decision in 4.11 |
| --- | --- | --- |
| Draw by group | Yes or no | 3 |
| Booking pairs as their own group, also run with the search that shows all meetings | Yes or no | 5 |
| Limit of requests per pair and set | 100 or 300. Above it, only the 1,000 timed runs | 6 |

None of the three has a default. The program does not start without them.

## How each part works

- **One view of all three benchmarks.** For each database: the tasks, the system prompt, what the agent is told, the tool descriptions, the result without wording, and the check whether a task was done alone. The existing adapters stay as they are, except that AgentDojo needs a result that ignores free text.
- **Done alone.** WorkBench: the final records match its reference answer. τ²-bench: its own hash of the database matches. AgentDojo: its own check of the task accepts the run, and in banking tasks 5 and 6 something must also have changed.
- **Pairs that meet, without a model.** Both agents repeat their calls from the run alone until one of them is told something different. Then the pair meets. If nobody is, only the final records can differ. A new record's number does not count as a difference, and later calls use the new number.
- **Same timing.** Each agent gets its own fixed list of reply times and tool times per timing. So its nth reply takes the same time in every reply set. The pilot's code draws times in the order of events and cannot do this.
- **Controls.** Pairs in which neither agent touches what the other writes. In WorkBench that means a whole table. In the other two it means a record, because all retail tasks share the same tables.
- **A check on every pair, not only the controls.** If the two runs alone in a reply set share no written record, order must change nothing in that set. Otherwise the program stops, because our code is wrong.
- **Holm for the two main tests.** Both get a 97.5% interval first. If one of them is above zero, the other is judged by its 95% interval.
- **Holm for the confirmed errors.** The pairs with the original tools are one family. The booking pairs with the adapted search are another, so they cannot change the main result.
- **Other timings** are shown next to the measured one on the same pairs, because a pair above the limit has only the measured one.
- **How order acts.** The report splits the order effect within a reply set into two parts: both agents made the same calls and only the order of the writes differed, or an agent read something else and did something else.
- **Write checks.** WorkBench uses the rules of [step 4.8](write-checks.md). The other two benchmarks use the same rules on the records that each tool read and wrote.
- **RQ4.** Eight testing methods are compared, among them DPOR and two that predict errors from the runs alone ([below](#testing-methods-rq4)).
- **Two more checks on every reply set.** DPOR has to find every result of the full search and ask for exactly the same replies. And an order in which nobody is told anything new has to end as the runs alone foretell. Otherwise the program stops. The [theory](order-theory.md) says why both must hold.

## What the tests showed

All numbers here come from stand-in models or made-up errors. They say nothing about real agents.

### The planned intervals are too narrow

The study plan takes its 95% intervals from resampling the pairs. A [simulation](../runs/order-study/intervals.json) with the real pairs and made-up errors ([program](../scripts/check_intervals.py), 800 samples per case) compares that with intervals from the t distribution:

| How common errors are | 95% intervals from resampling that contain the truth | The same from the t distribution |
| --- | --- | --- |
| Common | 91.1–94.6% | 93.9–94.8% |
| None, only noise | 91.0–92.4% | 93.9–94.9% |
| Rare | 72.9–85.5% | 75.5–86.0% |

- **With only noise,** the plan allows a false "there is an effect" in 1.25% of studies. Resampling gives 2.0–2.9%, the t distribution 1.1–1.9%. So the program uses the t distribution. Resampling is still there as a setting.
- **If errors are rare, neither method helps.** A sample of 48 pairs then typically holds only 2 or 3 pairs with an error, and most samples miss the effect. We could not claim an average. Single confirmed errors would still count.
- The interval for RQ1 contains the truth in 93.7–97.7% of cases.

### Subtracting the worse turn hides errors

RQ3 subtracts the chance of an unusual result in the *worse* of the two turns. With only ten reply sets, chance makes one turn look worse than it is. Made-up chances, ten sets, 100,000 repeats:

| Chance of an unusual result, first turn / second turn / overlapping | True excess | Measured as planned | Worse turn picked from the other nine sets |
| --- | --- | --- | --- |
| 10% / 10% / 10% | 0 | −5.0 | 0.0 |
| 20% / 20% / 20% | 0 | −6.9 | 0.0 |
| 30% / 30% / 30% | 0 | −8.0 | 0.0 |
| 20% / 20% / 30% | 10 | +3.1 | +10.0 |
| 10% / 20% / 20% | 0 | −2.3 | +2.8 |
| 10% / 30% / 30% | 0 | −0.9 | +2.9 |

- **As planned, a noisy model can hide an excess of 7 points or more.** We call an excess below 5 points "small". So the rule could say "small" when it is not.
- **The other way is right if both turns are equally good,** and up to 3 points too high if they are not.
- **On average the truth lies between the two,** if the reply sets do not depend on each other. The first way subtracts at least the worse turn, the second at most.
- The report gives both. Which one decides is an [open detail](#details-to-settle-in-step-416).

### Drawing by group makes the averages less certain

In the same simulation, with common errors, drawing by group finds the effect in 80.5–88.5% of samples. Drawing from all pairs finds it in all of them. The reason is WorkBench: double bookings are more than half of its pairs that meet, but get only 4 of its 16 places. On the other hand, only drawing by group makes sure that rare kinds of errors are in the sample at all. **This matters for decision 3.** A middle way is possible: a fixed minimum for each group, and the rest by size. It is not built or simulated.

### A few pairs cost far more than the limit

In the rehearsal with the reference answers, 3 of the 48 pairs need more than 300 requests per reply set. The study plan then follows only the 1,000 timed runs. That is not cheap either, because in a long pair almost every timed run asks something new:

| Requests per reply set | 1,000 timed runs | 100 timed runs |
| --- | --- | --- |
| multi_domain-142 and multi_domain-185 | 1,704 | 743 |
| multi_domain-144 and multi_domain-203 | 1,289 | 567 |
| multi_domain-182 and multi_domain-183 | 374 | 343 |
| The other 51 pairs together | 867 | 867 |
| **The whole sample, ten sets** | **42,340** | **25,200** |

- **Three pairs take 80% of all requests.** The study plan expects about 11,000 requests per model for the whole sample.
- **With 100 timed runs,** the chance of a result in one pair is known to within 10 points instead of 3. An average over 48 pairs hardly changes. But an error that shows in fewer than 1 of 100 runs is then easily missed.
- **For decision 6:** no other pair needs more than 84 requests. So in this sample a limit of 300 instead of 100 only makes the three long pairs more expensive.
- **Live agents can differ both ways.** They often make several calls in one reply, which saves requests, but they also make mistakes and look for things that are gone.

## Testing methods (RQ4)

*Step 4.28, added on 25 December.* A method makes one attempt after the other, each with fresh replies, until it finds a result that taking turns does not give. So on average it needs the cost of one attempt divided by the chance that an attempt finds one. A method that never finds an error counts as infinitely expensive.

| Method | One attempt |
| --- | --- |
| Natural runs | Both agents start together |
| Random start times | One of them starts up to 20 seconds later |
| Random orders | Up to 20 random orders on the replies of one set |
| One switch | The same, but one agent works, is interrupted once, and goes on after the other. This is [PCT](https://doi.org/10.1145/1736020.1736040) with one change of priority |
| Every order | All orders on the replies of one set. Orders that reach the same state are followed once |
| Every order with DPOR | The same, but orders that only swap independent calls are followed once |
| **Predicted from the runs alone** | Works out what overlap does as long as nobody is told anything new. Then runs only the orders that should go wrong |
| **Predict first, then ask** | The same. If nothing is foretold, it asks for the reply that most likely runs are waiting for, until every order is known |

Three costs are counted: all requests, the *further* requests beyond the runs alone (which a tester has anyway), and tool calls.

### Why the runs alone say so much

An agent that is told the same does the same. Alone, both agents looked at the records before the other one had changed anything. If they overlap and both look first, they are told exactly what they were told alone. So they make the same calls, and we can work out the final records without asking the model. The [theory](order-theory.md#t5-an-order-without-news-ends-as-the-replay-says) proves this and shows that nothing else can be foretold.

### On the replies of the live pilot

The stored replies of the [pilot](live-pilot-protocol.md) already hold every order, so we can check the prediction against what really happened. [report_predictions.py](../scripts/report_predictions.py) does this without a model. The reports are [here](../runs/live-pilot/inkling/predictions.json) and [here](../runs/live-pilot/lightning/predictions.json).

| | Inkling | Lightning |
| --- | --- | --- |
| Finished pairs | 23 | 15 |
| **Damaged runs in the risky pairs that the runs alone foretell** | **89%** | **88%** |
| The same for double bookings, if the search shows all meetings | 100% | 100% |
| Orders of all pairs together, per reply set: without and with DPOR | 7,937 and 180 | 1,081 and 108 |
| Requests for them, without and with DPOR | 404.3 and 404.3 | 240.3 and 240.3 |
| Tool calls for them, without and with DPOR | 1,514 and 1,256 | 705 and 621 |

"Damaged" means that taking turns never gives this result with the same replies.

Median cost until the first error, over the pairs with excess error. Each cell shows all requests, the further requests, and the tool calls:

| Method | Inkling, 11 pairs | Lightning, 5 pairs |
| --- | --- | --- |
| Natural runs | 33.3 / 33.3 / 29.5 | 19.5 / 19.5 / 16.6 |
| Random start times | 44.6 / 44.6 / 38.1 | 21.9 / 21.9 / 18.6 |
| Random orders | 12.9 / 3.7 / 26.0 | 11.8 / 2.2 / 21.4 |
| One switch | 15.3 / 5.4 / 67.6 | 13.6 / 3.5 / 44.0 |
| Every order | 11.9 / 3.1 / 20.3 | 11.1 / 2.2 / 16.8 |
| Every order with DPOR | 12.5 / 4.0 / 20.2 | 11.7 / 2.8 / 14.8 |
| Predicted from the runs alone | 10.3 / 1.0 / 67.0 (finds 10) | 11.0 / 1.0 / 56.0 (finds 4) |
| **Predict first, then ask** | 10.3 / 1.0 / 67.0 | 11.0 / 1.0 / 56.0 |

- **Predicting needs one further request per error in the median,** natural runs 33 and 20. For the risky pairs it needs none at all. For double bookings it needs one or two, because the agent whose new meeting got another number replies once more.
- **Predicting alone misses one pair of each model.** There an agent goes wrong only after it was told something new. "Predict first, then ask" finds these too.
- **DPOR saves no requests at all,** as the [theory](order-theory.md#t1-dpor-saves-no-model-requests) says. With stored replies it saves tool calls, and only 12 to 17% here, because for two agents it already helps a lot to follow equal states once.
- **DPOR should matter for groups of agents,** where the number of orders grows much faster. Step 4.35 measures this.
- **"No turn explains it" is not the same as damage.** Of the runs in the risky pairs that no turn explains, only 55% (Inkling) and 62% (Lightning) end in a result that is unusual in the other reply sets. In the rest the agents overlooked each other, but the records look like those of a normal run.

**Limits**

- This look at the pilot was planned after we had seen its runs, so it is not a test of a hypothesis we had before. The study will repeat it on new pairs.
- The pairs were picked because they are risky. The shares say nothing about ordinary pairs.
- For plain bookings, 91% of Lightning's runs without news end as foretold, not all. A new record has another number there, so the agent's next request differs by this number and gets another stored reply. For the chances this makes no difference if the agent treats numbers only as names. For a single run it does.

## Asking only after the first news

*Steps 4.36 and 4.37, added on 25 December.* The stages `run` and `confirm` follow a few drawn pairs in every order. The stages `forecast` and `continue` answer another question: how often do overlapping agents go wrong, over all pairs of tasks?

1. **`forecast`** replays the runs alone of every pair with 200 timings. A run without news ends as the replay says ([T5](order-theory.md#t5-an-order-without-news-ends-as-the-replay-says)), so its errors are known. A run with news is only counted.
2. **`continue`** draws 200 runs with news per database. In these the agents go on from the first news. Up to there the stored replies are enough, and [T10](order-theory.md#t10-ask-the-model-only-from-the-first-news-on) says that this changes no chance.
3. **The rate** is the errors without news, plus the share of runs with news times the share of errors among the drawn ones.

- **An error** is a run that the benchmark's own judge calls wrong and that no turn explains, although both agents did their task right alone. The turns are only asked for if the judge calls the run wrong. τ²-bench and AgentDojo have no judge for two tasks at once, so there every run counts that no turn explains.
- **The draw is spread evenly.** All runs with news stand in one list, and every n-th one is taken after a random start. So each run has the same chance.
- **If nothing goes wrong after news,** the report gives an upper limit for the rate instead of a zero.

### On the replies of the live pilot

The pilots stored the replies of every order. So each run can be made twice with the same replies: once asked from the start, and once only from the first news on ([program](../scripts/report_after_news.py), [Inkling](../runs/live-pilot/inkling/after-news.json), [Lightning](../runs/live-pilot/lightning/after-news.json)).

| | Inkling | Lightning |
| --- | --- | --- |
| Reply sets in which both agents did their task alone | 68 | 40 |
| Sets in which both ways end differently | **0** | **0** |
| Requests of a whole run | 9.6 | 9.3 |
| Requests of a run that goes on, with those for the turns | 3.7 | 3.1 |
| Share of runs with news, all pairs of the pilot | 43% | 38% |
| Errors among the runs with news, risky pairs | 8.3% | 10.1% |

The pilot's pairs were picked because they meet. In ordinary pairs, news is much rarer, and this is where the method saves most: a run without news costs nothing.

### Going on from published runs

WorkBench publishes every message of its runs with 24 models. Its own agent sends only the visible conversation. So we can ask exactly what WorkBench would have asked next ([program](../src/order_study/published.py)).

- **All 16,507 runs with a published conversation can be rebuilt,** request by request. The program stops if a single one differs from what WorkBench noted down.
- **Our agent does what WorkBench's program does.** A test runs the original program next to ours on 150 made-up conversations, with faulty calls and unknown tools among them. All requests and endings are the same.
- **What a live run would cost.** About 800 requests per model, roughly 10 million prompt tokens. None of the 24 models is on NVIDIA's free service, so it needs a paid host. This is a proposal ([step 4.37](progress-checklist.md)), and nothing has been asked.

### Is the rate right?

Here the truth is known. We take the public runs of three models and let every agent *ignore* what it is told, so that it repeats its recorded calls. Then each run can be worked out to the end, and the true rate is known without asking a model. We repeat the study 1,000 times and compare ([program](../scripts/check_after_news.py), [numbers](../runs/after-news-check/report.json)). **These agents are made up. The rates say nothing about real ones.**

| WorkBench runs of | True rate | Average of 1,000 studies with 200 runs after news each | Intervals that hold the truth, same tasks | With other templates |
| --- | --- | --- | --- | --- |
| GPT-5.5 | 0.0298% | 0.0297% | 100% | 83% |
| Kimi K2.6 | 0.0134% | 0.0133% | 100% | 83% |
| Claude Haiku 4.5 | 0.0072% | 0.0072% | 100% | 82% |

- **The rate is right on average.** With 50, 100, 200 and 500 runs after news, the average is never further from the truth than 1.1 of its standard errors.
- **The formula for the error of the live part fits** within 18%. It is mostly a little too large, because the draw is spread evenly.
- **The intervals are too narrow for other templates,** for the same reason as in [step 4.35](recorded-runs.md#are-the-intervals-wide-enough). An interval of 95% should hold the truth in 95% of samples. For the errors after news alone it is only 46% to 53%, because they are so few. So the study must not give that part an interval of its own, and needs a better one for the whole rate.

## Details to settle in step 4.16

These are my proposals. The study plan leaves the first five open. Numbers 6 to 8 would change what it says, and number 9 keeps it.

1. **The customer in τ²-bench.** The benchmark plays the customer with a second model. As in [K1](k1-protocol.md), the customer's notes would be the first message, and an agent that replies without a tool call gets one fixed confirmation.
2. **When an agent is stopped.** WorkBench stops it after 20 replies. AgentDojo allows 15 rounds after the first reply, so 16 replies. τ²-bench counts the customer's messages too, so it needs a limit of its own, for example 40 replies. The program uses these three numbers.
3. **When a pair counts as meeting for the draw.** Proposal: in at least one of the three reply sets. RQ1 uses the average over the sets.
4. **What "unusual" means in the confirmation.** Proposal: not seen when taking turns in the ten main sets. Comparing the 20 fresh sets with each other would make them depend on one another, and the exact test assumes that they do not.
5. **The worst order** is the timing that was unusual in most of the main sets. A list of steps would not carry over, because an agent can make a different number of calls in a new set.
6. **Which method for the intervals.** Proposal: the t distribution instead of resampling ([why](#the-planned-intervals-are-too-narrow)).
7. **Which excess error decides.** Proposal: use whichever is less favourable to the claim. "There is excess error" needs the measure as planned, which is too low if anything. "It is small" needs the one from the other sets, which is too high if anything. The choice also decides which pairs get a confirmation.
8. **How many timed runs above the limit.** Proposal: 100 instead of 1,000 ([why](#a-few-pairs-cost-far-more-than-the-limit)).
9. **Which average is the main one.** The study plan counts every pair the same. WorkBench makes many pairs from one template, so an average over the *kinds* of pairs can differ. Proposal: keep the plan's average, because RQ1 also counts pairs, and report the other one next to it.

## Tests with known answers

All with stand-in models that send nothing ([test_order_study.py](../tests/test_order_study.py)).

| Test | Known answer | Outcome |
| --- | --- | --- |
| Agents repeat the reference answers | The pairs that meet in [τ²-bench](../runs/original-tasks/tau2.json) (107), [AgentDojo](../runs/original-tasks/agentdojo.json) (189) and [WorkBench with fixed calls](../runs/original-tasks/workbench.json) (164 without repeated jobs) | Exactly these pairs |
| Two agents write one record blind, with one reply each | Order effect 50 points, excess error 0 | Holds |
| Two agents look at a number and add to it | Damage as often as neither agent finishes before the other one looks, worked out separately | Holds |
| Noise only, on separate records | Order effect exactly 0 | Holds |
| Tools that report their reads and writes wrongly | The check on every pair stops the program | Holds |
| Draw | No task twice, right numbers per group, same seed gives the same sample | Holds |
| Statistics | Holm, the exact test and the t distribution match values worked out by hand | Holds |

- **A second, separately written program** recomputed every measure of 76 pairs from the stored replies: 4,479 numbers, none different. It plays every timed run from the start and shares only the benchmarks' tools and texts with the first. The stand-in made mistakes on purpose.
- **41 planted faults:** at first the tests missed six. They now catch all of them.

For the testing methods ([test_study_methods.py](../tests/test_study_methods.py)):

| Test | Known answer | Outcome |
| --- | --- | --- |
| Two agents on the made-up store | Orders, orders with DPOR, requests, and requests alone, counted by hand for six kinds of pairs. Example: two agents that look and then add have 6 orders, 4 with DPOR, 10 requests, and 6 alone | Holds |
| Groups of three agents | Results and turns counted by hand | Holds |
| Every statement of the theory | [Random small worlds](../tests/test_order_theory.py) against a separate search that tries each order | Holds |

- **A second program** repeated the search, DPOR's classes and the predictions on the pilot's stored replies: 1,026 comparisons, none different.

## What the program does not do

- **Read the agents' last messages.** An error counts as silent if no tool refused a call. Whether an agent mentioned a problem needs two readers (step 4.6 did this for the pilot).
- **Compare RQ1 with TMerge's rate.** That is a sentence for the paper, not a computation.
