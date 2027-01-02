# The study's program (step 4.15)

**Status, 1 January 2027: built and tested with stand-in models. No live request has been made with it.** It turns the method in the [study plan](order-study-plan.md#7-method) into a program. It does not freeze any rule. That is step 4.16, after the team's decisions in step 4.11.

The main program is [run_order_study.py](../scripts/run_order_study.py). Four parts matter most to a reader in a hurry:

- [What the tests showed](#what-the-tests-showed) questions four points of the study plan. Please read it before step 4.16.
- [Testing methods](#testing-methods-rq4) has a result on real replies: most overlap errors of our live pilot could have been foretold from runs in which each agent worked alone.
- [Asking only after the first news](#asking-only-after-the-first-news) gives the rate of errors over *all* pairs with a few hundred requests.
- [The new rules as a program](#the-new-rules-as-a-program) describes the stages for the [draft of new rules](order-study-rules-draft.md), and what testing them changed in that draft.

## Stages

Each stage reads the stored replies and the output of the stage before. A stopped run continues with the same command, and no stored reply is asked for twice.

These six follow the study plan:

| Stage | What it does | Needs a model |
| --- | --- | --- |
| `alone` | Every task alone, in 3 reply sets | Yes |
| `pairs` | Finds all pairs that meet, from the runs alone. Gives RQ1 | No |
| `draw` | Draws the sample and the control pairs with the committed seed | No |
| `run` | Every order of each drawn pair, in 10 reply sets | Yes |
| `confirm` | 20 fresh reply sets for each pair with excess error | Yes |
| `report` | All measures, from the stored replies alone | No |

The [draft of new rules](order-study-rules-draft.md) needs only `alone` of these, and nine more:

| Stage | What it does | Needs a model |
| --- | --- | --- |
| `service` | Sends 20 first requests twice. Does the service give new replies, and does it keep its thoughts to itself? | Yes |
| `forecast` | How often each pair ends in an error, and how often an agent is told something new, with the times of the runs themselves. Before that, control pairs show whether our code works | No |
| `continue` | Draws runs with news and lets the agents go on from there ([why this is enough](#asking-only-after-the-first-news)). Gives L1a | Yes, few requests |
| `excess` | The same agents take turns, in either order, wherever the runs alone do not say how that ends. Gives L1b ([how](#how-the-new-parts-work)) | Yes, few requests |
| `checks` | Drawn runs with and without the two write checks. Gives L3 | Yes, few requests |
| `choose` | The pairs with the highest forecast, and 40 others from four groups. Notes what is left out if the hours are not enough | No |
| `together` | Ten sessions, each on its own start of a machine. Each saves a forecast from fresh runs alone, then the agents of these pairs really run at the same time, then 30 of these runs go on once more from their first news, and then the agents take turns. Gives L2 | Yes |
| `again` | Compares the runs that went on once more with the first time. Is a reply after news a fresh draw (A7)? | No |
| `answers` | L1 to L3 on one page, with both main tests judged together. It names every stage that is missing | No |

- **No live request before the rules are frozen.** The program reads `docs/order-study-protocol.md`, which step 4.16 will write. Without that file only a rehearsal with a stand-in model works.
- **No other live stage before the service has passed its test.**
- **The second and third model** use the sample drawn for the main model.
- **Controls come first.** If order changes something in a control pair, the program stops before it asks for anything else.
- **A missing reply stops the stage.** With `--allow-missing` it goes on and reports how many are missing.
- **You can name several stages.** Then the program follows them in this order and leaves out those that are finished already.

This rehearses a stage on the made-up store. It sends nothing and needs no benchmark:

```bash
PYTHONHASHSEED=0 PYTHONPATH=src .venv/bin/python scripts/run_order_study.py alone --out runs/order-study/practice --rehearse --databases practice --study '{"by_group": true, "booking_apart": true, "most_requests": 300}'
```

And this rehearses all ten stages of the new rules, in about five minutes:

```bash
for stage in service alone forecast continue excess checks choose together again answers; do PYTHONHASHSEED=0 PYTHONPATH=src .venv/bin/python scripts/run_order_study.py $stage --out runs/order-study/new-rules --rehearse --databases practice_checks --study '{"by_group": true, "booking_apart": true, "most_requests": 300, "service_minutes": 0, "sets_alone": 6, "fewest_live_pairs": 3}' || break; done
```

- **Three settings differ from the rules.** `service_minutes` 0 skips the five minutes between the two rounds of the service test. The made-up store has only four pairs at risk without a common task, so `fewest_live_pairs` 3 lets L2 run. And with `sets_alone` 6 instead of 3, chance rarely leaves out one of them.
- **Two answers can look like failures and are right.** The stand-in always gives the same first reply, so the test of the service does not pass. And with three or four pairs, L2 can also say "cannot tell".

Without `--databases` the program uses all seven databases of the three benchmarks, and the stand-in repeats their reference answers.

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

- **Predicting needs 10 to 11 requests per error in the median, and natural runs 33 and 20.** Once the runs alone exist, it needs one further request. But then the comparison is no longer fair, because natural runs start from nothing. For the risky pairs it needs none at all. For double bookings it needs one or two, because the agent whose new meeting got another number replies once more.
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

1. **`forecast`** replays the runs alone of every pair, each with its own reply times. Published runs have none, so they get 200 general timings. A run without news ends as the replay says ([T5](order-theory.md#t5-an-order-without-news-ends-as-the-replay-says)), so its errors are known. A run with news is only counted.
2. **`continue`** draws 200 runs with news per database, and 1,000 for WorkBench. In these the agents go on from the first news. Up to there the stored replies are enough, and [T10](order-theory.md#t10-ask-the-model-only-from-the-first-news-on) says that this changes no chance.
3. **The rate** is the errors without news, plus the share of runs with news times the share of errors among the drawn ones.

- **An error** is a run that the benchmark's own judge calls wrong and that no turn explains, although both agents did their task right alone. The turns are only asked for if the judge calls the run wrong. τ²-bench and AgentDojo have no judge for two tasks at once, so there every run counts that no turn explains.
- **Every draw is independent.** All runs with news stand in one list, and each draw takes any of them, with the chance that belongs to it in the average over all pairs. Until 31 December, every n-th one was taken after a random start ([why that changed](response-to-codex-decisions.md#the-draw-of-the-runs)).
- **Each drawn run has its own replies** for everything after its runs alone. Two drawn runs can begin with the same runs alone. If they then made the same request, they would otherwise get the same stored reply and still count as two.
- **If nothing goes wrong after news,** the report gives an upper limit for the rate instead of a zero.
- **The main number is damage,** which leaves out errors that a turn leaves, too ([terms](order-study-rules-draft.md#terms)). It stands next to all errors. How these rates are counted is [explained below](#how-the-new-parts-work).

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
- **What a live run would cost.** About 800 requests per model for 200 runs with news, roughly 10 million prompt tokens. The [stricter number](order-study-rules-draft.md#terms) needs about 600 more, because each of 100 errors is followed in both turns (6 requests per error on the pilots' replies). None of the 24 models is on NVIDIA's free service, so it needs a paid host. This is a proposal ([step 4.37](progress-checklist.md)), and nothing has been asked.

### Is the rate right?

Here the truth is known. We take the public runs of WorkBench's 24 models and let every agent *ignore* what it is told, so that it repeats its recorded calls. Then each run can be worked out to the end, and the true rate is known without asking a model ([program](../scripts/check_after_news.py)). **These agents are made up. The rates say nothing about real ones.**

**On the same tasks,** we repeat the study 2,000 times for each model with 50, 100, 200 and 1,000 runs after news ([numbers](../runs/after-news-check/report.json)).

- **The rate is right on average.** In all 96 cases the average lies within 2.7 of its standard errors of the truth. That is what chance alone does in so many cases.
- **The formula for the error of the live part fits.** The real spread is 0.94 to 1.05 times what it says, and 1.00 in the median. We repeated this check after the [repair of 31 December](order-study-rules-draft.md#what-changed-on-31-december). With the old draw in equal steps it was 0.69 to 1.08, so the formula did not describe that draw.

**With other templates,** the interval is what matters. WorkBench made its tasks from 69 templates. We draw as many of them anew, 2,000 times, and ask how often the interval holds the true rate ([numbers](../runs/after-news-check/intervals.json)). After news, the agents go wrong in one of four ways: like the recorded calls, in 1 of 20 runs, in 3 of 10, or often for a few templates and rarely for the others. With 24 models this makes 96 kinds of agents. An interval of 95% should hold the truth in 95% of studies.

| Runs after news | Plain interval, worst kind | Median kind | The one we give, worst kind | Median kind | Studies without one |
| --- | --- | --- | --- | --- | --- |
| 50 | 45.2% | 88.6% | 91.8% | 98.9% | 3.9% |
| 100 | 52.8% | 89.8% | 89.1% | 98.2% | 2.9% |
| 200 | 52.8% | 89.2% | 86.3% | 96.7% | 2.5% |
| 1,000 | 52.8% | 87.6% | 85.0% | 94.2% | 2.3% |

- **The plain interval is too short.** With 1,000 runs it holds the truth in less than 90% of studies for 72 of the 96 kinds of agents. The one that we give does so for 6.
- **Sometimes we give none.** If one template is part of all errors, or there is no error at all, the study cannot say anything about other tasks. With 1,000 runs, even the widest interval that the draw allows would hold the truth in only 64% of such studies. This happens mostly with models that do few tasks right: in 21% of the studies with GPT-3.5's runs and in 12% with Mistral Small's, but in at most 2.3% for each of the 20 models that are least affected.
- **A weak spot stays.** In five of the six kinds below 90%, the agents go wrong in 3 of 10 runs after news. The worst is GPT-4 Turbo's with 85.0%. When this interval misses the truth, the truth lies above it in 78% of cases. So if a rate that we report is off, it is more likely too low.
- **The errors after news get no interval of their own.** With 200 runs it held the truth in only 46% to 53% of samples, because there are so few such errors ([first version of this check](https://github.com/Vedant1521/BTech-Project/blob/b8c1bc5/runs/after-news-check/report.json), three models).
- **More runs do not make it safer.** They only narrow the live part. With 50 runs the interval is mostly too wide, because it allows for harm that nobody has seen.
- **A second program,** written separately, gives the same numbers for all 96 kinds and all four sizes, as far as chance allows.

## The new rules as a program

*Step 4.16, added on 25 December.* The [draft of new rules](order-study-rules-draft.md) asks three questions: how often overlapping agents go wrong (L1), whether the forecast is right (L2), and what two write checks change (L3). The program is built and tested with stand-in models. It follows the changes of 29 and 31 December and the [ten points of 1 January](order-study-rules-draft.md#accepted-on-1-january) ([what is open](order-study-rules-draft.md#what-is-not-built-yet)). **No live request has been made.**

### How the new parts work

- **Test of the service** ([study_service.py](../scripts/study_service.py)). The rules need a new reply each time that depends only on the request. So the stage compares two rounds of the same 20 requests. It also looks for thoughts that the service counts but does not show, and for fields that our next request would leave out. After a restart the five minutes between the rounds are not waited for twice.
- **Control pairs.** Both agents change something, but nothing that the other one touches. Here the program follows every timing, although it could skip such pairs. If anybody is told something new, or a run goes wrong, our log of the records has a gap, and the study stops.
- **Agents that really run together** ([study_together.py](../scripts/study_together.py)). Each agent has its own thread, and both start at once. The tools handle one call at a time, in the order in which the calls arrive, and the program writes down who acted when. Later it follows each run once more from the stored replies and these times. It has to come out the same, and a run without news has to end as the runs alone say. Otherwise the program stops.
- **The forecast that L2 tests is saved before the runs that test it** (29 December). A session first runs the tasks alone. Then the program lets every run alone of one agent meet every run alone of the other, each with the calls *and* the times that it had alone. The share of errors is the forecast.
  - It goes into a file, and its hash into `together.jsonl`, the log of the overlapping runs. The program starts no overlapping run of a session without this line, and reading the log fails if a run stands before it.
  - A saved forecast never changes. When the stage goes on after a stop, and at the end, it is worked out again from the stored replies and has to be the same, letter by letter.
  - A run alone counts the durations of its requests. The clock of an overlapping run also counts pauses between them, for example when a request has to be repeated. In the live trial, on our own server, these pauses were 0.3% of the time. With a service that often refuses requests, the comparison would not be fair.
  - If replies of overlapping runs are there but their log is not, the program stops. Otherwise it would follow these runs with replies that come back at once, so with wrong times.
- **The rates of L1 with the times of the runs themselves** (30 December, rules 5, 6, 16 and 22, [study_after_news.py](../scripts/study_after_news.py)). A pair has one timing for each combination of its runs alone, so nine with three sets. Both agents start at once, and every reply takes as long as it took when the agent was alone. After news, each new reply brings its own measured time.
  - *Example:* an agent looks after 2 seconds and writes after 4. If the other one looks after 1 second and writes after 3, one change is lost. If it looks after 5 seconds, it sees the change and gets it right. With general times, both combinations would count as the same.
  - **Damage is the main number.** All errors stand next to it, and for both the part without news and the part after news stand on their own.
  - **Every total stands there twice, with and without double bookings.** This holds for L1, the test of the forecast and the write checks. The two main tests still use all runs, as the rules say.
  - **Both denominators.** The main rate counts combinations in which both agents did their task alone. `over_all_combinations` divides by all of them, also for tasks that never worked. For L2 it is the other way round, because its overlapping runs include those in which an agent fails.
  - **Next to it stand two other kinds of times:** 200 general timings, and the own times with 200 random starts, in which each agent begins at any moment of the first 20 seconds. In the live trial's pairs, 97% of such runs still overlap, so this says little about agents that start minutes apart. Both only change the part that the runs alone tell, because anything more would need new requests.
- **Overlapping against working in turn** (1 January, [study_excess.py](../scripts/study_excess.py), question L1b). Every pair of runs alone stands for three runs: overlapping, and both turns. The [pair judge](order-study-rules-draft.md#terms) says for each whether its final records are wrong. **It does not ask here whether a turn explains the result,** so this is not the error count of L1a. Then the program subtracts the average of both turns from the overlapping run.
  - *Known for free:* every order in which nobody is told anything new. All combinations are counted, none is drawn.
  - *Drawn:* 500 of the runs with news of the stage `continue`, whose agents now also take turns. 500 combinations in which only a turn has news. And 500 in which an agent fails its task alone and some order has news. The chance to be drawn is known for each, and the estimate divides by it.
  - *Shortcut:* if two runs alone share no written record, all three orders end alike ([T11](order-theory.md#t11-how-much-worse-is-overlapping-than-working-in-turn), part 3), so the pair adds 0. `study_after_news.py` calls such a pair right, because both agents did their task. That would be wrong here for agents that fail alone. L1b therefore never asks this shortcut *whether* the records are right, only whether the orders differ.
  - *Three groups of runs* stand next to each other: all runs, tasks weighted by how often the model does them, and only runs in which both agents did their task alone. The [theory](order-theory.md#which-runs-count-all-or-only-agents-that-can-do-their-task) says why the last one misleads.
  - *Same replies:* if an overlapping run and a turn give an agent the same history, both get the same stored reply. After that they are independent.
- **Next to the forecast stand three others,** each with its average squared error for single runs (Brier score) and an interval for the difference: with general reply times, with one number for all pairs, and with the times of the overlapping runs themselves. The last one was the test until 27 December. It is no real forecast, but it helps to find out why a forecast was wrong: if it is right, only the times were different.
- **Ten sessions** (1 January, rules 8 and 12, [study_repairs.py](../scripts/study_repairs.py)). `choose` shares all runs so that every session does the same work and every pair takes part in each, up to one run more or less. If the settings are too small for that, it says so there and not hours later. A new session of L2 only begins on a machine that has made no other one. The interval over machines takes sessions on the same start as one.
- **The pairs next to L2** (1 January, rule 20). `choose` makes the calls of every run alone once more and notes each single record that the agent looks up or changes. Records that an agent adds itself do not count. Then it puts every pair into the first of the four groups that fits, and draws ten of each. Each of the 40 pairs runs once in five of the ten sessions, mixed and spread over their whole length. Each saved forecast names the pairs for which it foretells no error, so nobody can swap them later. They do not count in the test of L2. The result has one limit for the runs of these pairs, and a wider one for all pairs like them.
- **The forecast against two simple filters** (1 January, rule 20). A filter keeps every pair with some property. Its errors per test run are an average over the groups, and each group counts as often as its pairs occur among those that the filter keeps. So we need no guess about the pairs that L2 leaves out. The version of 31 December needed one, and that could favour either side. The interval counts the chance of the draw and of the runs.
- **Another number** (1 January, rule 6). The runs alone say how often an agent hears only another number of a new record. 430 of these runs go on with new replies: 100 in which that agent still makes a call, and 330 in which only its last words are left. If one of them goes wrong, L1 stands there a second time, without assumption A6. If none does, the result says how much the draw leaves open.
- **Once more from the news** (1 January, rule 28, [study_again.py](../scripts/study_again.py)). Each session draws 30 of its overlapping runs in which somebody heard something new. Until its first news, each agent repeats what it did, at the same moment. From there on the replies are new. The result compares damage, all errors and the seconds that the replies took, each with an interval.
- **Other reply times after news** (1 January, rule 28). The drawn runs of `continue` are followed six times more, as if each reply after news took 1.5, 3 or 5 seconds longer or shorter. The model is only asked where an agent then hears something that it has not heard before. In four recorded models that is 0 to 24 requests in all, because the other agent has nearly always finished by then ([count](../runs/order-study-sizing/checks-after-news.json), [program](../scripts/size_checks_after_news.py)).
- **Real turns** (30 December, rule 21). At the end of a session, each fresh run alone is used once in either order. The first agent has done its part already, because it was alone then, too. The second one goes on from its own run alone. If it is told nothing new, it does the same as alone, and nobody asks the model. The number of a new record does not count as news (A6). Otherwise the model is asked from there on, and these replies belong to this turn only.
  - The result says how often the final records are wrong in turn and how often when the agents overlap, and gives the difference with an interval over the pairs. It counts every run, also those in which an agent fails by itself. It is no test, so it has no verdict.
  - **All of this stands there twice, with and without double bookings.** WorkBench's search hides new meetings, so two agents book the same time in turn as well. That is the tool's fault and not the overlap's.
- **Write checks on drawn runs** ([study_checks.py](../scripts/study_checks.py)). A run can only end differently with the checks if somebody is told something new or a call is refused. The runs alone tell how common the three kinds of such runs are, so only some of each kind have to be drawn. Each one is followed with and without checks, with the same replies until the first refusal. Next to the difference stand both rates. Since 31 December they count only damage, as in L1.
- **What the checks cost** (30 December, rule 9). Three numbers, each over all runs:
  - **New errors:** runs that go wrong only with the checks. With a 95% interval, and also without double bookings.
  - **Needless refusals:** runs in which a check refuses a call although nothing goes wrong without the checks. A run with two refusals counts once. For one of the three kinds the runs alone already say this, so only the other two add doubt to the interval.
  - **Extra replies:** the replies of the whole run with checks minus those without, per run and per refused run. An agent that gives up after a refusal needs fewer replies, not more. So a small average can also mean that agents give up. The results therefore also say how many runs need how many more.
  - **What one prevented damage costs** (1 January): the extra replies divided by the damage that the checks prevent minus the damage that they cause, and the seconds per run if one check takes 0, 0.5 or 2 seconds.
- **Both main tests together.** `answers` applies Holm's rule to L2 and L3, for both ends: "wrong" and "they do harm" need the same strictness as "right" and "they help". A test that could not be carried out counts as one that shows nothing.
- **Rates where the order can matter** (1 January). Next to every rate over all pairs stands the same rate among the runs in which somebody hears news or the two orders end differently.
- **Scheduling conflicts** (1 January, rule 27) are listed by what the two tasks ask for: a free time, a fixed time, or moving a meeting.
- **The tables of the paper** come from [result_tables.py](../scripts/result_tables.py), which reads the files of these stages and works out nothing itself. We laid them out before there was any result. Until then, [invented studies](made-up-results.md) fill them.

### What testing them showed

- **The first version of L3 could hardly have found anything.** It took its interval from leaving out one template at a time. A few templates hold most of the errors, so that interval is very wide. For 22 of the 24 recorded models the interval would have begun at 0, even if every refused agent had recovered. The new version makes a statement about WorkBench's own pairs only, and there it works ([numbers](../runs/order-study-sizing/check-test.json), [program](../scripts/size_check_test.py)).

| Made-up agents, on the shares of the 24 recorded models | Studies that say "the checks help", median model | Least favourable model | Models for which at least 80% of studies say so |
| --- | --- | --- | --- |
| Every refused agent recovers | 100% | 0% | 23 |
| Nine of ten recover, and the checks also do a little harm | 96% | 46% | 14 |
| Two of three recover, and the checks also do a little harm | 83% | 21% | 13 |
| The checks do as much harm as good (three ways) | at most 1% | at most 4% | 0 |
| The checks often do harm and as often good, 30% each after news | 2% | 3% | 0 |

*Repeated on 31 December, with the dependence between "better" and "worse".* In the last case, the interval holds the truth in 95% of studies. Before the repair it was 91%.

Two of three is the realistic case: an error that a turn leaves, too, does not count as repaired.

- **Two shortcuts of L1a may not be used for L1b** (1 January). `study_after_news.py` calls every combination without shared records right, and it drops every combination in which an agent failed alone. Both are correct for damage. For the excess, the first one would hide wrong records that all three orders leave. That changes nothing in the difference, but it does change the two rates. And the second one gives a [false excess](order-theory.md#which-runs-count-all-or-only-agents-that-can-do-their-task).
- **Another number never sets off the check on control pairs** (1 January). In 5,000 drawn pairs of runs of ten recorded models that share no record, no agent was told a new record's number that differs from its run alone, neither overlapping nor in turn ([count](../runs/order-study-sizing/recorded-pairs.json), [program](../scripts/check_recorded_pairs.py)). Two agents that both add a record count as sharing one, so they are no control pair.
- **With fewer pairs, the test of the forecast needs more runs.** Of the 24 recorded models, only 4 would give 20 pairs that go wrong often enough, and 15 would give at least 8. My first estimate also treated the uncertainty of the pairs as known, which is too optimistic for so few. So it became 600 runs instead of 400 ([numbers](../runs/order-study-sizing/forecast-test.json), [program](../scripts/size_forecast_test.py)).
- **It needs more runs alone, too** (27 December, after the [live trial](live-trial-protocol.md#result)). A forecast from a few runs alone is itself a matter of luck. The pilots had shown little of that, but in the trial it was five times as much. With ten runs alone of each agent and few pairs, that would be too much. So it became 600 runs alone over all pairs, and with fewer pairs each agent gets more of them ([numbers](../runs/order-study-sizing/forecast-again.json), [program](../scripts/size_forecast_again.py)). We worked it out with a formula and with made-up studies that draw from the trial's runs. The table shows the lower of the two shares.
- **Since 29 December it is 1,000 overlapping runs and 1,200 alone,** because the forecast no longer knows the times of the runs that test it. The next table is older and holds for the old forecast. The numbers for the new one [come after it](#how-large-the-test-of-the-new-forecast-has-to-be).

How often a right forecast was recognised by the old test, with 600 overlapping runs:

| Pairs | Ten runs alone per agent, as the pilots suggested | The same, with the chance of the trial | 600 runs alone, shared | The same, if the other main test shows nothing |
| --- | --- | --- | --- | --- |
| 8 | 94% | 61% | 97% | 91% |
| 10 | 97% | 77% | 98% | 95% |
| 12 | 98% | 86% | 98% | 96% |
| 15 | 99% | 93% | 99% | 97% |
| 20 | over 99% | 97% | over 99% | 98% |

- **The pairs next to the forecast test: how many there are, and what they can tell** (29 December to 1 January, [numbers](../runs/order-study-sizing/without-risk.json), [program](../scripts/size_without_risk.py)). In the 24 recorded models, 0.1% to 0.9% of all pairs share a record that one of the agents changes. For nearly all of them the runs alone foretell news.
  - **Since 1 January there are four groups,** with ten pairs of each and 5 runs per pair. A pair belongs to the first group that fits:

    | Group | Pairs per model, median (lowest to highest) |
    | --- | --- |
    | An error is foretold, but the pair is not in the forecast test | 7 (0 to 173) |
    | Both change one record | 75 (15 to 145) |
    | One changes what the other touches | 356 (15 to 1,426) |
    | Only news is foretold | 839 (51 to 2,118), estimated from 1,500 pairs |

  - **Are there enough of them?** All 24 models give 40 pairs without using a task twice. But 13 of them have fewer than ten pairs of the first group, so the next groups fill up.
  - **What "no error" would say.** The number of pairs decides what we learn about all the others. If none of ten pairs goes wrong, up to 26% of all pairs of this group could still show an error. For the three groups without a foretold error together, 30 pairs, it is 10%. With two groups of 20 pairs, as planned until 31 December, it was 14% for each.
  - **Every pair has to be able to go wrong.** Until 31 December our program compared whole tables of WorkBench. Then 22% to 23% of all pairs seemed to share a record in the three models that we looked at, and 20 of the 40 pairs would have been agents that have nothing to do with each other. "No error" there would have looked like support for the forecast.
  - **There is no number for all pairs together,** because pairs with news are drawn far more often than they occur.
- **The forecast should beat a simple filter by far** (31 December, the same record). The filter keeps every pair in which one agent changes a record that the other one touches. If the forecast is right, 5 to 26 of 1,000 test runs go wrong with the filter, and 167 to 381 with the forecast. That is 8 to 32 times as many (median 20). The filter also misses double bookings, because two new meetings are no shared record. **This proves nothing yet:** here the forecast is judged by itself. Rule 20 asks the same with real agents.
  - **Smarter filters are harder to beat.** We added two that need no theory either. All numbers in the table are medians over the 24 models:

    | The filter keeps a pair if | Pairs it keeps | Errors in 1,000 test runs | The forecast finds | Share of the foretold errors that it keeps |
    | --- | --- | --- | --- | --- |
    | one agent changes what the other touches | 452 | 15 | 20 times as many (8 to 32) | 100% |
    | both change the same record | 86 | 43 | 7 times as many (5 to 13) | 66% |
    | both change exactly the same records | 35 | 81 | 4 times as many (2 to 9) | 52% |

    So a filter that wastes fewer runs misses more errors. For 10 of the 24 models, "both change the same record" keeps less than half of the foretold errors. For GPT-5.5 it is 12%. It cannot see an agent that decides by what the other one changes: one looks for a free slot while the other deletes meetings.
- **The new code for turns agrees with real ones** (30 December). The pilots followed both agents in every order, so their real turns are on record. On these replies, all 228 turns are judged as in the pilots' own report, which has code of its own for them (Inkling 138, Lightning 90).
  - In the risky pairs, 35 of 42 turns end right (Inkling) and 23 of 30 (Lightning). The second agent is told something new in 66 of these 72 turns.
  - Where both agents book a meeting, 58 of 60 turns end wrong, all by double bookings. With the variant of the search that shows every meeting, it is 9 of 60. So this damage comes from the search, and taking turns does not help against it.
  - A turn needs 2.8 new replies in Inkling's risky pairs and 2.1 in Lightning's. The [cost table](order-study-rules-draft.md#what-it-costs) expects 2.25.
- **Own times say something else than general ones** (30 December). We worked out the ten pairs of the live trial once more. With the times of its five fresh runs alone, the forecast is 42.0%, with general times 23.3%, and with random starts 39.3%. In the real overlapping runs, 42.9% went wrong. The general times come from another model on another service. We had worked out the 42.0% and the 23.3% before, with older code, and got the same. These pairs were picked because they are risky, so this says nothing about ordinary ones. And for published runs, general times are all we have.
- **Some errors are not the fault of the overlap alone.** On the pilot's stored replies, one of the two turns leaves the same wrong records in 425 of 1,130 errors of Inkling's risky pairs. The agents did overlook each other there, but the damage is one that taking turns can cause as well. The program now reports the number without these errors next to L1, and L3 uses only that sense.
- **Equal replies are not always old ones.** In the pilot, Inkling gave the same first reply again in 28 of 105 cases. The calls had new ids and the replies took 19 seconds in the median, so they were not stored ones. The model simply says little. So the test of the service only fails if *all* replies are equal, and shows how many came with their old ids.

### How large the test of the new forecast has to be

30 December, counted again on 1 January for ten sessions, [program](../scripts/size_forecast_own_times.py), [numbers](../runs/order-study-sizing/forecast-own-times.json). We made up 10,000 studies for every case. Their runs are drawn from the ten pairs of the [live trial](live-trial-protocol.md#result), each with its own times, and the study's own code judges them. "Right" needs two intervals, one over the pairs and one over the sessions. For the first one, a formula gives nearly the same, at most 3 points apart for the agreed size and 6 for the others.

**The number of runs is enough. What decides now is the number of pairs, and how far single pairs are off.** "Off" means that a pair goes wrong more or less often than its forecast says, however often it runs. The table shows how often the test says "right" if the forecast is right on average:

| Overlapping runs and runs alone | 10 pairs, none is off | 10 pairs, off by about 5 points | 10 pairs, off by about 10 | 10 pairs, off by about 15 | 20 pairs, off by about 10 |
| --- | --- | --- | --- | --- | --- |
| 400 and 480 | 75% | 60% | 26% | 7% | 59% |
| 600 and 720 | 92% | 78% | 34% | 8% | 69% |
| **1,000 and 1,200, as agreed** | over 99% | 92% | 43% | 10% | 82% |
| 2,000 and 2,400 | over 99% | 98% | 52% | 12% | 92% |

- **How far are single pairs really off?** Nobody knows yet. In the live trial, the gaps differ by 20.9 points from pair to pair, and chance alone would make it 16.6. The best guess is that pairs are off by about 13 points. But if no pair were off, 11% of such trials would still look like this or worse. And if pairs were off by 20 points, 28% would look like this or better.
- **If something shifts both halves of a session alike,** it cancels out. That is why each session makes its own forecast.
- **If something shifts only the overlapping runs, for all pairs alike, but anew in every session,** the interval over the sessions sees it. We tried a shift of about 5 points. With a new shift in each of the ten sessions, a forecast that is off by 10 points passes in 3% of studies with 10 pairs and in 3% with 20. Over the pairs alone it would be 6% and 6%.
- **The second interval costs little.** If sessions differ like this, a right forecast passes in 84% and 90% instead of 88% and 96%. Without any shift it is 92% and 98% instead of 92% and 99%. On 30 December we had advised against it. That was for five sessions, where it cost about a third of the right forecasts.
- **If one shift lasts for the whole study,** neither interval can see it. With one shift of about 5 points for the whole study, a forecast that is off by 10 points passes in 16% and 20%. That is a limit of the study. Ten new starts of a machine make such a shift less likely, but the same software runs on all of them.

All this rests on ten pairs of one model.

### On Kaggle, in sessions

*30 December, rule 23.* Kaggle ends a session after 12 hours, and the study needs about 60. So the study has to stop and go on many times, and nothing may get lost or change on the way.

**One session.** After the freeze, three commands on our Mac do one session. The second one says how far it is:

```bash
.venv/bin/python scripts/send_to_kaggle.py send study --session 1 --stages service alone
.venv/bin/python scripts/send_to_kaggle.py state study --session 1
.venv/bin/python scripts/send_to_kaggle.py fetch study --session 1
```

- **`send`** uploads our code at the last commit and the parts of the three benchmarks that it runs, into a private folder. No key and no reply goes out. It refuses to start as long as the rules are not frozen. `--hours 6` makes a session shorter, for example if the week has no more free hours.
- **There,** [on_kaggle.py](../scripts/on_kaggle.py) takes the results of the session before, starts the model, and starts the study's program with the number of the session. Session 2 without the results of session 1 stops at once. Otherwise it would start from the beginning.
- **`fetch`** brings the results back. The logs may only have grown, and a saved forecast may not have changed. Otherwise nothing is copied.
- **No session can be left out or made twice.** `send` starts only the session after the last one that we have fetched, and never one whose folder holds another study.

**What happens when something stops:**

| What stops | What the program does | What is lost |
| --- | --- | --- |
| The time is nearly up, after 10 hours and 40 minutes | It starts nothing new, finishes what it has begun, and ends by itself | Nothing |
| That takes longer than 20 minutes | Our script on Kaggle ends it | The replies that had not arrived. Overlapping runs that were going on start again |
| The model's server | Our script starts it again, and the program goes on. After the third breakdown the session ends, because then something is wrong | The same |
| The program itself | The session ends, and we send the next one | The same |
| Kaggle ends the session by force | We send the same session again | Everything since that session began. That is why we stop earlier by ourselves |

- **Kaggle keeps the files of a session that it ended by force, but no other session can go on from them.** We saw this on 31 December. So `fetch` refuses such a session, and we send it again. If we took its files over, the repeated session would no longer fit to them.
- **A line that was cut off** when the program was killed is taken out of the logs at the next start. The file `starts.jsonl` has one line for every start: the session, our commit, and how many bytes were cut off.
- **Other result files are written in one go.** So a file is there completely or not at all.
- **A session of question L2 only begins if three and a half hours are left, and only as the first one on its machine.** Its forecast and its overlapping runs should come from the same machine, and no other session may. At the speed of our trial it takes about two and a half hours, so there is one per session on Kaggle. Three of them fit into one day, if the week has enough free hours. If it is stopped all the same, it goes on in the next one. The result names the machines of every session.
- **Every reply says in which session it was made.**

**The rehearsal.** [rehearse_sessions.py](../scripts/rehearse_sessions.py) plays all this on our Mac, with the made-up store and a server without a model. Every session runs our script for Kaggle in new folders. We did it three times ([records](../runs/order-study-rehearsal)), and chance picked the moments of the stops:

- 8 times the time was nearly up, and the program finished what it had begun.
- 9 times our script had to end it, because that took too long.
- 15 times the server broke down.
- 9 times the program broke down.
- 9 times the whole session was lost with everything in it.

14 of these 50 stops came when only question L2 was left. It is the largest part of the study, so each kind of stop has to hit it, too.

**Each study ended with the same numbers as one without any stop.** We compared 17,887 numbers per study: all rates, intervals, pairs, saved forecasts and answers. 17,809 were the same at once, and the other 78 once single milliseconds were taken out (see below). 16 of 240 overlapping runs were cut off and started again. This is the rehearsal of the night to 2 January, with all ten stages and the ten accepted points. Earlier ones had 5,523 numbers (30 December) and 15,476 (the night to 1 January), with the same outcome. Only the seconds that a reply really took are left out of the comparison, because no two runs agree on them.

- **What "the same" means here.** A run that starts again gets new replies, so it may end differently. We therefore told the undisturbed study which runs had been cut off, and it used the same new seeds. The real model does not repeat itself even with the same seed, so only a stand-in can show this at all.
- **78 numbers depend on single milliseconds,** because they belong to the side analysis with random start times. Up to eight of these were different at first. If every reply takes exactly as long as the server had planned, that analysis comes out the same, too.
- **The Mac has to be quick enough.** All pauses are whole steps of 50 milliseconds, and two agents of a pair never act in the same step. So their order can only change if one of them falls behind by a whole step. The program measures this. In these three rehearsals an agent was up to 1.7 steps late, and still no number was different. But the clock alone can change numbers: with steps of 2 milliseconds, two studies that nobody stopped differed in 89 numbers. So if numbers differ, the program says whether the clock can be the reason.
- **It took several tries on 1 January.** With steps of 30 milliseconds, as before, and our tests running next to it, 611 to 1,095 numbers were different. They all began with one pair in the first forecast. On a quiet Mac it was still 14 numbers in two of three studies, all from one run that goes on a second time. In this run, both agents act only one step apart, so a delay of one step can swap them. That fits, but it is not proven: when we repeated one of these rehearsals and kept all its files, no number was different. With the planned times, the forecasts were the same each time. Since then a step has 50 milliseconds. Every stage then took longer, so all stops came before question L2. That is why five more stops now wait for it. Only the rehearsals with both changes count.
- **A small doubt stays.** A long run is more likely to be cut off than a short one, and its replacement may be shorter. This only happens after a stop by force, to at most two runs each time. The result says how many there were.

### Parts that teammates make

*30 December, rule 24.* A teammate can make a complete session of question L2 on their own Kaggle account. They get one `.py` file and send back one zip file. [Their steps](free-gpus.md#when-teammates-run-a-part) are on the page about free GPUs. This is the way of the data:

| Step | Who | What happens |
| --- | --- | --- |
| 1 | Our account | All stages up to `choose`. Its own sessions of L2 are named, for example `--stages together --l2-sessions 1`, one after the other |
| 2 | We | `make` writes the file for one session. It holds our settings, the chosen pairs and the test of the service, but no reply and no key |
| 3 | The teammate's machine | It fetches our code, the benchmarks and the model, checks every file, and makes this one session |
| 4 | We | `take-in` checks what came back, and puts it next to our own results |
| 5 | Our Mac | `finish` works out the result of L2 and the answers from what is stored. No model is asked |

- **[kaggle_parts.py](../scripts/kaggle_parts.py) does steps 2, 4 and 5.** The teammate's file is our script for Kaggle with other settings, so both machines work alike.
- **Two people cannot make the same session.** `make` refuses a session that we have begun, that may be running on our own account, or that a teammate has. `send_to_kaggle.py` refuses it the other way round.
- **`take-in` refuses what does not belong here:** results without a file from us, of other code, with other settings or pairs, or a second result for the same session.
- **It keeps what is not complete, but does not use it.** That is the case if a run is missing, a log is cut off, the saved forecast was changed, or the machine is not the one we expect. These results go to `failed-parts/`, and the reason is noted.
- **A part does not go on after a stop,** unlike our own sessions. It is repeated as a whole with new requests. Otherwise a teammate would have to hand its replies back and forth. A breakdown of the model's server does not end it, because the file starts the server again.
- **Nothing is mixed.** Every part keeps its own folder, byte for byte. The program reads its logs next to ours, and it checks each saved forecast against the replies of its own folder. The results name the hash of every log.
- **The machine has to be the same kind.** Without two T4 GPUs, the file stops before it downloads anything, because another GPU has other reply times.

**The rehearsal.** [rehearse_parts.py](../scripts/rehearse_parts.py) plays the whole way on our Mac, with the made-up store and a server without a model ([record](../runs/order-study-rehearsal/parts.json)). Our own machine did every stage up to session 1 of L2. The other four sessions were files for teammates, which fetched everything from copies of the four repositories on this Mac:

- One file ended without any results, as if Kaggle had stopped it by force. We made it again.
- One ran out of time. `take-in` did not accept it, and we made it again.
- In one, the model's server broke down. The file started it again and finished by itself.

**All 17,887 numbers were the same as in a study that was made in one piece** (repeated in the night to 2 January with all ten stages), among them all pairs, saved forecasts and answers. 78 of them depend on single milliseconds (see above), and they were the same at once, too. The two studies also got the same reply to every request that both made. 2 of 80 overlapping runs were cut off and started again. As above, this says that the program works, and nothing about a real model. On 31 December a Kaggle machine ran such a file, too (next section).

### On real Kaggle machines

*31 December.* A small study with the made-up store and the server without a model ran on private pages of our own Kaggle account, without a GPU ([record](../runs/order-study-rehearsal/on-kaggle.json)). It used no GPU hours.

| Session | What we wanted to see | What happened |
| --- | --- | --- |
| 1 | A normal start | Our environment was ready after 18 seconds. The first four stages finished |
| 2 | The time runs out in the middle of a stage | It finished what it had begun and ended by itself |
| 3, first try | Kaggle ends it by force. We had set its time limit to 75 seconds | Kaggle kept the files, but let no other session go on from them |
| 3, again | The same session once more | It went on from session 2 and finished our part |
| A teammate's file | One session of L2, with nothing of ours on the page | It fetched our code and the benchmarks from GitHub and finished. `take-in` accepted the zip file |

**All 48,354 numbers were the same as in a study made in one piece on our Mac, 17 of them only once single milliseconds were taken out.** None of the 80 overlapping runs was cut off. As above, this says that the program works, and nothing about a real model.

**It showed two mistakes of ours,** and both are repaired:

- `fetch` took over the files of the session that Kaggle had ended by force. The repeated session would not have fitted to them.
- The results of the rehearsal would have gone into a folder with an older study.

**What it did not show.** The parts of 2 January are newer than this rehearsal, so they have not run on a Kaggle machine yet. Our program started the teammate's file. Nobody has pasted it into Kaggle's editor by hand yet. No real model took part, so the study's program has not run on the two GPUs yet. The [technical test](order-study-technical-test.md) will show that (step 4.43). And we have not seen what happens when Kaggle's own limit of 12 hours ends a session.

### Rehearsals

- **On the made-up store,** all numbers are known and come out right.
- **All ten stages in full size on the made-up store** (1 January, with the command [above](#stages)). Four pairs were chosen. Their forecasts said 14.1% on average, and 112 of 1,000 overlapping runs went wrong (11.2%). Of 300 runs that went on once more, 81 ended wrong the first time and 74 the second time. That is 2.3 points less, and the interval goes from 10.0 less to 5.3 more, as it should around 0 for agents that always answer anew. None of 1,200 turns ended wrong, against 341 of the 1,000 overlapping runs. The comparison with the filters worked with groups of 6, 2, 12 and 0 pairs, because this store has no more.
- **All ten stages on WorkBench's real tools** (1 January). Three pairs could go wrong with the stand-in's reference answers, so L2 had only these. The forecasts said 48.0% on average, and 49.8% of the 1,000 overlapping runs went wrong. None of 1,200 runs in turn did, and they needed no request. Of 200 runs of 40 other pairs, 70 had news. All of them went on once more, and the 25 that had ended wrong did so again. No run was cut off.
- **On WorkBench's real tools,** a stand-in repeated the reference answers through all eight stages. The 20 control pairs stayed silent. Of 198,765 pairs, 12 can go wrong without news. In five of them, really concurrent agents went wrong in 30.0% of 160 runs, and the forecast from the same reply times says 30.0%.
- **With a known excess** (1 January). A stand-in repeats the published calls of four models on WorkBench's real tools, whatever it is told, but uses the numbers of new records that it hears. [check_excess.py](../scripts/check_excess.py) then plays every pair to its end with code of its own ([record](../runs/order-study-sizing/excess-check.json)). The true excess was between 0.0 and 1.1 in 100,000, and the study's interval held it for all four models. The study left out none of the 58 pairs in which some run ends differently. All of these excesses are close to 0, so this is no test of a large one.
- **The new forecast on WorkBench's real tools** (29 December). The same five pairs, with a stand-in whose replies take about 60 ms and differ by chance. Before the runs, the forecasts said 36% on average, and 35% of 750 runs went wrong. This only shows that the program works, because the stand-in always makes the same calls.
- **Pairs without risk on WorkBench's real tools** (30 December, still with the old rule that compared tables). The stand-in found 30,303 such pairs in 4 seconds, 126 of them with foretold news, and drew 20 of either kind. None of the 200 overlapping runs went wrong. In 58 of them an agent was told something new, all in the first kind. With ten pairs drawn from all, that had happened in no run at all.
- **Real turns on the made-up store** (30 December). In full size, 1,200 turns needed three new requests each, as counted by hand. None ended wrong, against 364 of 1,000 overlapping runs.
- **Real turns on WorkBench's real tools** (30 December). The stand-in ran the five pairs from above 100 times at once and 50 times in turn. At once, 38 runs ended wrong, and in turn none. No agent was told anything new in turn, so the turns needed no request. This, too, only shows that the program works.
- **Own times on the made-up store** (30 December), all eight stages. With three sets, four pairs were chosen. Their forecasts said 14.3% on average, and 117 of 1,000 overlapping runs went wrong (11.7%).
- **Own times on WorkBench's real tools** (30 December), with replies of about 60 ms and two sets. Seven pairs could go wrong with own times and 12 with general ones. In the three pairs that were chosen, the forecasts said 30% on average, and 33 of 105 overlapping runs went wrong (31%). The stage `forecast` took six minutes for 198,765 pairs, once per model.
- **The costs of the checks on the made-up store** (30 December), all eight stages. A check refused something in 7.6% of all runs, and in 5.0% needlessly. 1.0% of all runs went wrong only because of the checks. A refused run needed only 0.15 replies more on average, because this stand-in gives up after every third refusal. On WorkBench's real tools, the stand-in repeats fixed answers, and no check refused anything. So that rehearsal says nothing about the costs.
- **All seven databases from the package for Kaggle** (30 December). The stand-in did all 890 tasks alone, three times each. Then `forecast` and `choose` took about eight minutes on this Mac, with other work going on at the same time. On Kaggle the two GPUs wait during that time, so it costs some free minutes.
- **On retail and AgentDojo's workspace,** the stages for WorkBench alone stay empty, as they should.
- **On the stored live replies of [step 4.9](live-checks-protocol.md),** the new program for write checks and the old one end the same in all 13,800 runs. They also count the same extra replies. In the 69,000 timed runs of step 4.9, a check refused something in 16,948, and these needed 36,958 more replies, 2.2 each.

## Details to settle in step 4.16

These are my proposals. The study plan leaves the first five open. Numbers 6 to 8 would change what it says, and number 9 keeps it.

1. **The customer in τ²-bench.** The benchmark plays the customer with a second model. As in [K1](k1-protocol.md), the customer's notes would be the first message, and an agent that replies without a tool call gets one fixed confirmation.
2. **When an agent is stopped.** WorkBench stops it after 20 replies. AgentDojo allows 15 rounds after the first reply, so 16 replies. τ²-bench counts the customer's messages too, so it needs a limit of its own, for example 40 replies. The program uses these three numbers.

   [Codex](codex-on-open-decisions.md) agrees with 1 and 2 and asks how often they matter. The stage `alone` says so for each database: how many runs were cut off, and since 31 December in how many an agent made a call only after the scripted "yes" (`runs_that_needed_a_yes_of_the_customer`). If these are many, the paper has to give the results without them, too.
3. **When a pair counts as meeting for the draw.** Proposal: in at least one of the three reply sets. RQ1 uses the average over the sets.
4. **What "unusual" means in the confirmation.** Proposal: not seen when taking turns in the ten main sets. Comparing the 20 fresh sets with each other would make them depend on one another, and the exact test assumes that they do not.
5. **The worst order** is the timing that was unusual in most of the main sets. A list of steps would not carry over, because an agent can make a different number of calls in a new set.
6. **Which method for the intervals.** Proposal: the t distribution instead of resampling ([why](#the-planned-intervals-are-too-narrow)).
7. **Which excess error decides.** Proposal: use whichever is less favourable to the claim. "There is excess error" needs the measure as planned, which is too low if anything. "It is small" needs the one from the other sets, which is too high if anything. The choice also decides which pairs get a confirmation.
8. **How many timed runs above the limit.** Proposal: 100 instead of 1,000 ([why](#a-few-pairs-cost-far-more-than-the-limit)).
9. **Which average is the main one.** The study plan counts every pair the same. WorkBench makes many pairs from one template, so an average over the *kinds* of pairs can differ. Proposal: keep the plan's average, because RQ1 also counts pairs, and report the other one next to it.

## Cases for the two readers

*31 December, step 4.16.* Our [pair judge](order-study-rules-draft.md#terms) is our own work. So before the freeze, two people check it on 20 cases of the live pilots. [pilot_cases.py](../scripts/pilot_cases.py) makes a page for them.

**For the readers.** The page is on the Mac that holds the replies, because it shows texts that the models wrote. It takes about an hour, by our guess.

1. Open the page there:

   ```bash
   open runs/pilot-reading/sheet.html
   ```

2. Read alone, and answer two questions for each case. Are both jobs done? If not, how bad is it: clear harm, mild, or none?
3. Press **Save my answers.** The browser puts the file into its folder for downloads. Move it into `runs/pilot-reading/`.
4. When both files are there, compare them:

   ```bash
   PYTHONPATH=src .venv/bin/python scripts/pilot_cases.py compare runs/pilot-reading/answers-1.json runs/pilot-reading/answers-2.json
   ```

5. Talk about the cases that it lists. Then write down together what counts as clear harm, as mild and as none (rule 18).

**Before both have saved,** please do not open `key.json`, the script, or the page about the [live pilots](live-pilot-protocol.md). They say, or hint at, what we think of these cases.

**How the cases are chosen**

- **At random with a fixed seed,** from all 254 ways in which a search of the two pilots ended. So nobody picked them, and the program draws the same ones again.
- **Every pair of jobs is used once at most.** The judge can be wrong because of how a job is worded, so another ending of the same pair would say little that is new.
- **Some are right by our judge and some are wrong.** The page does not say which, or how many. It does not say either which model it was, or in which order the agents acted.
- **For each case the page shows** the two jobs, every record that changed, and the records that the agents were shown. On days with a changed meeting, it shows the whole calendar. All other records can be looked up, so a reader can find what an agent overlooked.

**What the check can say.** It finds a judge that is often wrong, not one that is seldom wrong. If it were wrong in 14% of such cases, 20 cases would still all look right in one of 20 tries. The cases are drawn by kind, so they do not say how often agents go wrong.

**Open:** the rules do not say how many disagreements are too many. Please agree on that before you run the comparison.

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
