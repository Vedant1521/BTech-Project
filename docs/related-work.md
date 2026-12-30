# What others have done, and what is ours (step 4.20)

**Last search: 31 December 2026.** Search again before every go/no-go point and before submission. This page replaces the novelty tables in [updated_plan.md](updated_plan.md#6-novelty-analysis) and [order-study-plan.md](order-study-plan.md#3-what-others-have-shown-and-what-is-left), which stay as a record of what we knew on 23 and 24 December.

## In short

- **We found no paper that works out the overlap errors of LLM agents from runs in which each agent worked alone.** We also found none that counts such errors for all pairs of ordinary tasks, or that searches every order of tool calls with DPOR while storing the agents' replies.
- **Every single idea in ours has an older relative.** Using runs that were recorded alone is known from web shops, kernels and Java classes. Repeating stored replies while an agent's input stays the same is known from TMerge. The paper has to say so itself, before a reviewer does.
- **What makes agents different** is that the next step comes from a random model that costs money, not from code that can be run again for free. So there is a sharp line between what runs alone can tell and what they cannot. [T5 to T7](order-theory.md) prove where it lies, and we measure how much is on each side.

"We found none" means that our searches found none. It is no proof, so the paper should not say "the first".

## Our claims

| Claim | Closest earlier work | What is different in ours | Risk |
| --- | --- | --- | --- |
| **1. Overlap errors can be foretold from runs alone.** N runs cover all pairs and groups, with the right chance and without a model request, as long as nobody is told anything new | [ACIDRain](https://doi.org/10.1145/3035918.3064037), [Snowboard](https://doi.org/10.1145/3477132.3483549), [Synthesizing racy tests](https://doi.org/10.1145/2737924.2737998), [Augur](https://doi.org/10.1145/3839480), [TMerge](https://arxiv.org/abs/2612.14219) | Those work on programs. They find candidates that somebody must run together, or they need an observed run of all parties. Ours gives the exact outcome and its chance, because an agent that is told the same makes the same calls | Medium |
| **2. How often this happens** for all pairs of ordinary benchmark tasks, for models from GPT-3.5 to those of June 2026 | TMerge (36 random groups and a sweep of start times for 15, one model), [CoAgent](https://arxiv.org/abs/2606.15376) (15 pairs made to conflict), [Khan](https://arxiv.org/abs/2606.17182), [CloudGym](https://arxiv.org/abs/2612.19067), [EnterpriseSim](https://arxiv.org/abs/2612.01881) | All pairs instead of a few groups. No task was made to conflict. Every order, not a sample. The same tasks for every model | Low |
| **3. The forecast is right,** and what it misses is measured with live agents | Predictive race detection checks its forecasts by running the program | An agent cannot simply be run again: it may answer differently. We compare with every order of stored live replies | Low |
| **4. DPOR for tool calls.** One call can touch several records, and that breaks an assumption of the usual proof. We give an example, a remedy and a proof | [Optimal DPOR](https://doi.org/10.1145/2535838.2535845), [DPOR for transactions](https://doi.org/10.1145/3591243), [Refining dependencies](https://doi.org/10.1007/3-540-56922-7_36), CoAgent's search of all orders | They assume steps whose conflicts last, or transactions with a known isolation level. CoAgent searches without leaving anything out, and with ideal agents | Medium: experts may find the remedy simple |
| **5. What checks in the tools can do.** Which errors each check stops, what it refuses without need, and a check that is proved to be enough for two agents | [Optimistic concurrency control](https://doi.org/10.1145/319566.319567) (1981), [S-Bus](https://arxiv.org/abs/2605.17076), [Stale Does Not Mean Unsafe](https://arxiv.org/abs/2609.29522), [Selective revalidation](https://arxiv.org/abs/2609.08015), TMerge | Measured on errors of real models in ordinary tasks, without transactions, and live agents show whether they recover | Medium: the checks themselves are old |
| **6. The full rate with few requests.** Runs alone give the errors without news, and only runs with news go on with the model, from the first news on ([T10](order-theory.md#t10-ask-the-model-only-from-the-first-news-on)) | [DIVERT](https://arxiv.org/abs/2604.21480), [Chronicle](https://arxiv.org/abs/2609.20625), [SWE-Replay](https://arxiv.org/abs/2601.22129), TMerge, estimates of [rare failures](https://arxiv.org/abs/2604.22167) | Those start from a stored point to save requests or to repeat a failure. We found none that proves when this leaves the chances as they are, and joins it with an exact part into a rate over all pairs | Medium: both halves are standard. Use it as our method, not as a main claim |

## Closest work by topic

"Text" means that Claude Code searched the full text for what matters to us. "Abstract" means only that. A person still has to read the closest ones in full (step 5.1).

### Runs that were recorded alone

| Paper | What it does | Read |
| --- | --- | --- |
| [ACIDRain](https://doi.org/10.1145/3035918.3064037) (SIGMOD 2017) | Takes a log of a web shop in normal use and works out which clashes other orders of its requests could cause. It covers all orders at once, but only says what is possible. The authors then verified 22 attacks | Text |
| [Snowboard](https://doi.org/10.1145/3477132.3483549) (SOSP 2021) | Runs kernel tests one by one from the same start and notes which memory each touches. Then it runs the pairs that touch the same place together. **Closest to our "N runs for all pairs".** [A later paper](https://arxiv.org/abs/2610.30813) says that only about 36% of its tests really used the foretold memory. That is second-hand, so look it up in the original before anyone cites it (step 5.1) | Abstract |
| [Synthesizing racy tests](https://doi.org/10.1145/2737924.2737998) (PLDI 2015) | Builds a test with several threads from runs with one | Abstract |
| [IsoPredict](https://doi.org/10.1145/3656391) (PLDI 2024), [Augur](https://doi.org/10.1145/3839480) (OOPSLA 2026) | Take one harmless run of a database application and look for another order that no turn explains | Text of Augur |
| [Maximal causal models](https://doi.org/10.1007/978-3-642-35632-2_16) (RV 2012), [race detection](https://doi.org/10.1145/2594291.2594315) (PLDI 2014) | Show how much one run of threads can say about other orders. Our T5 and T6 are the same kind of statement for random agents | Abstract |
| [Passes Alone, Fails Together](https://arxiv.org/abs/2609.25396) (2026) | Merges code changes that two agents made alone and runs the tests. 1 of 834 runs on mined Django pairs failed, and 97% on tasks made for it. One merge, no order of steps | Text |

### Several agents on the same records

| Paper | What it does | Read |
| --- | --- | --- |
| [TMerge](https://arxiv.org/abs/2612.14219) (December 2026) | Lets agents work on copies, then repeats their tool calls on the newest records and keeps every model reply whose input is unchanged. **The same principle as our T5,** used to merge work and not to foretell errors. It says that the later task saw something new in 62% of its WorkBench runs. Its evaluation uses ten random groups. On all pairs of tasks from the same application we get 10.7% for the same model, and 2.3% without the numbers of new records ([details](recorded-runs.md#compared-with-tmerge)). It also starts 15 groups of AppWorld tasks at different moments without any control: where one task's answer depends on what the other wrote, nearly a third of the runs fail | Text |
| [CoAgent](https://arxiv.org/abs/2606.15376) | Detects conflicts while agents work and lets them repair the damage. Checks every order of small programs with ideal agents. On five pairs of WorkBench tasks made to conflict, a recent model without any control mostly corrected itself if a later reply showed it the other one's change, and failed every time if none did. An older model rarely corrected itself. **This is the line that our T5 and T6 draw,** seen in an experiment | Text |
| [Khan](https://arxiv.org/abs/2606.17182) | Detectors for five kinds of errors in logs of agents that worked together, with proofs. It also proves ways to prevent such errors, and shows a real failure in a public agent system. Its test with one agent alone finds nothing, as it must. Runs of agents alone show errors only when they are put together, as we do | Text |
| [S-Bus](https://arxiv.org/abs/2605.17076), [Atomix](https://arxiv.org/abs/2602.14849), [Cordon](https://arxiv.org/abs/2606.17573), [MasuGate](https://arxiv.org/abs/2608.02764), [Mnemosyne](https://arxiv.org/abs/2607.00269), [ATCC](https://arxiv.org/abs/2603.13906), [Cognitive serializability](https://arxiv.org/abs/2609.20261) | Systems that keep agents from disturbing each other | Text of S-Bus, MasuGate and the last. Else abstract or title |
| [Position paper](https://arxiv.org/abs/2608.18092), [State footprints](https://arxiv.org/abs/2610.03140) | Ask for concurrency control and for tests of it. Good motivation for us | Text, abstract |
| [Anomalies at the agent-tool boundary](https://arxiv.org/abs/2609.15397) (workshop at NeurIPS 2026) | Names eight ways in which effects of tool calls go wrong although each call succeeds, for example after a repeated or withdrawn call. Counts which hints 98,291 public tools give about their effects. The abstract forecasts nothing | Abstract. The full text could not be opened |
| [TraceFix](https://arxiv.org/abs/2605.07935) (CAIS 2026) | Lets a model write a protocol for several agents, checks every order of its steps and repairs it. It checks the plan of the cooperation. We look at agents that do not know of each other | Abstract |
| [TomasuLLM](https://arxiv.org/abs/2609.38201) (September 2026) | Runs the tool calls of **one** agent out of order to save time and checks them before they count. We compare whole agents that share records | Abstract |

### Benchmarks and measurements

| Paper | What it does | Read |
| --- | --- | --- |
| [CloudGym](https://arxiv.org/abs/2612.19067), [EnterpriseSim](https://arxiv.org/abs/2612.01881) | One agent, while scripted others change the same records at chosen moments | Text |
| [CLASHarness](https://arxiv.org/abs/2610.19128), [DPBench](https://arxiv.org/abs/2602.13255), [ParallACT](https://arxiv.org/abs/2611.00314) | Tasks made so that agents contradict, block or undo each other | Text of the first. Else abstract |
| [Agent pull requests](https://arxiv.org/abs/2607.04697), [AgenticFlict](https://arxiv.org/abs/2604.03551) | 20% to 42% of overlapping code changes conflict as text | Text |
| [FLARE](https://arxiv.org/abs/2604.05289), [Mutation testing](https://arxiv.org/abs/2611.09895) | Testing tools for systems of agents. Order plays no part | Abstract |

### Checks before a change

| Paper | What it does | Read |
| --- | --- | --- |
| [Kung and Robinson](https://doi.org/10.1145/319566.319567) (1981) | Check at the end whether anything that a transaction read has changed. The ancestor of all such checks, ours included | Known result |
| [Stale Does Not Mean Unsafe](https://arxiv.org/abs/2609.29522) | How many harmless changes each kind of check refuses: 80% to 100% for version numbers, none for a check that looks only at the condition that matters. **Closest to our cost of a check** | Text |
| [Selective revalidation](https://arxiv.org/abs/2609.08015) | Repeats only the conditions that a developer wrote down for a change | Text |

### Repeating stored model replies

| Paper | What it does | Read |
| --- | --- | --- |
| [Copula](https://arxiv.org/abs/2612.00629) | When stored replies may be shared between runs, and what that does to the statistics. **We use its method** | Part |
| [The Replay Gap](https://arxiv.org/abs/2608.08239) | Stored replies of another model give wrong answers. We only repeat a reply for the same model with the same input | Abstract |
| [Instrument errors](https://arxiv.org/abs/2611.04399) | Some published recordings of another collection hold steps that the grader made, not the agent. Our readers take the calls from the agents' own messages, so this cannot happen here. It also explains why some τ²-bench verdicts differ from ours: 14 airline tasks were corrected after the runs | Text |
| [WorkBench Revisited](https://arxiv.org/abs/2606.13715) | Published the 24 recorded models that our main result rests on | Text |

### Going on from a stored point, and rates of rare failures

| Paper | What it does | Read |
| --- | --- | --- |
| [DIVERT](https://arxiv.org/abs/2604.21480) | Stores the state of a conversation between an agent and a simulated user and starts several continuations from it, so that the beginning is paid for once | Abstract |
| [Chronicle](https://arxiv.org/abs/2609.20625) | Records an agent and repeats a chosen part from the record while the rest runs live. Made for tests after a change of the code | Abstract |
| [SWE-Replay](https://arxiv.org/abs/2601.22129), [ReplayRCA](https://arxiv.org/abs/2610.41025), [PCCC-RL](https://arxiv.org/abs/2606.05263), [Calibration Is Not Control](https://arxiv.org/abs/2606.21399) | Continue recorded runs of one agent, to find better solutions, causes of failures or the value of a single step | Abstract |
| [Tail risks](https://arxiv.org/abs/2604.22167), [Five-nines reliability](https://arxiv.org/abs/2605.11209), [SCARCE](https://arxiv.org/abs/2606.29623) | Estimate how often one model fails if failures are rare, by asking more often where they are likely. We need no guess about where: replaying the runs alone shows which runs have news | Abstract |

## What we must not claim

- To be the first to show that agents on the same records go wrong, to pair ordinary tasks, to control their timing, to repeat stored replies, or to work with runs that were recorded alone.
- That checking what was read before a change is our idea, or that our rates hold for real companies.
- That our DPOR reduces model requests. [T1](order-theory.md) proves that no search can, once replies are stored.

## Risks, and what we do about them

1. **TMerge's authors add a study.** They have the tasks, the runs and the principle. Our lead is the exact statement, all pairs, 24 models and the free forecast. An early preprint would protect it.
2. **"This is predictive analysis for agents."** Correct, and the paper should open with it. What a reader learns is where the line lies for agents, how much is on the safe side of it, and that we see no sign of better models making the problem go away.
3. **"The benchmarks were not made for this."** True. That is why we report pairs, kinds of errors and harm separately, and claim nothing about companies.
4. **Our numbers differ from TMerge's:** 10.7% or 2.3% instead of 62%. Their evaluation uses ten groups of WorkBench tasks that the paper does not name, so we cannot say where the difference comes from. The paper prints both. Asking the authors for the groups would settle it.

## How we searched

Search engines and arXiv, on 24 December (twice), 25 December (five times) and 27 December 2026 (three queries, for the [review of our draft](../paper/reviews/round-1.md)). The largest round used 14 queries, among them: foretelling conflicts from runs alone; lost updates, write skew and double bookings by agents; serialisability, isolation levels and tool servers; replay and partial-order reduction for agents; schedule exploration of agent systems; interference between tasks of WorkBench, AgentDojo and τ-bench; reuse of published runs; conflict rates in practice. The last round asked again for overlap errors foretold from runs of single agents, for studies of December, for clashes between pairs of benchmark tasks, and for our working title. It found nothing that changes this page. On 31 December, three queries asked for a comparison of such a forecast with a simple filter for shared records, for ways to choose risky pairs of agent tasks, and for how often Snowboard's foretold pairs really meet. We found no paper that makes this comparison for agents. Later that day, six more queries asked for silent errors of agents that share records, for forecasts from traces of single agents, for version checks tested on WorkBench or τ-bench, for searches of schedules, for measured double bookings, and for tests of write skew. They brought two papers that stood only in our older plan and are now in the tables, and nothing that changes our claims. A separate round looked for runs that go on from a stored point and for rates of rare failures (claim 6). Titles, authors and dates of all papers above were checked at arXiv or Crossref.
