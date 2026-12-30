# BTech-Project: when LLM agents work on the same records at the same time

Two agents share a calendar. Each looks for the first free hour, finds 13:00 and books it. Alone, both would have been right. Together they have booked the same hour twice, and no tool complained.

```mermaid
sequenceDiagram
    participant A as Agent A
    participant C as Calendar
    participant B as Agent B
    A->>C: Which hour is free?
    C-->>A: 13:00
    B->>C: Which hour is free?
    C-->>B: 13:00
    A->>C: Book 13:00
    C-->>A: Booked
    B->>C: Book 13:00
    C-->>B: Booked
    Note over C: Two meetings at 13:00
```

We ask three questions:

1. How often do agents with ordinary tasks do this to each other?
2. Can we find it without running every pair of tasks together?
3. What stops it?

We want to publish the answers at a top conference. The target is ICSE 2028, with a deadline on 30 June 2027.

**State on 31 December 2026.** The tools are built and tested. Two live pilots, a live trial and a study of public recorded runs are done, and a [first draft of the paper](paper) exists. The team has [decided](docs/team-decisions.md) how the main live study is done. Its program now follows the [agreed rules](docs/order-study-rules-draft.md), apart from a rehearsal on a real Kaggle machine, and the study is to start on 18 January. Nothing has been submitted.

| You want to | Go to |
| --- | --- |
| Know what we found | [Results](#what-we-have-found-so-far), and [how we work them out](#how-it-works) |
| Know what the downloaded benchmarks are for, and get them | [Benchmarks and models](#the-benchmarks-and-models-and-how-to-get-them) |
| See what is done and what is missing | [Done](#what-is-done), [missing](#what-is-still-missing-for-a-strong-paper), and every single step in the [checklist](docs/progress-checklist.md) |
| Run it yourself | [Set up and test](#set-up-and-test), [repeat our results](#repeat-our-results) |
| Find a file | [Folders](#repository-layout), [map of the documents](docs/README.md), [map of the recorded runs](runs/README.md) |
| Read the whole story since 23 December on one page | [Team summary](docs/team-summary.md) |
| Know what others have done, and what is new here | [Related work](docs/related-work.md) |
| Know why we decided something | [Research log](docs/research-log.md) |

## What we have found so far

| Question | Answer | How we know |
| --- | --- | --- |
| Does it matter which agent goes first? | **Seldom.** In 1.6% of the pairs of WorkBench tasks, on average over 24 models. In a small database it is far more, for example 26% in AgentDojo's Slack | [Public recorded runs](docs/recorded-runs.md#result) |
| Do agents that are right alone go wrong together? | **Rarely, but every model has such pairs.** In 0.03% of the pairs of WorkBench tasks, some order ends wrong although both agents were right alone and neither was told anything new. In such a pair, 29% of the overlapping runs end wrong. We see no sign that better models are safer | [Public recorded runs](docs/recorded-runs.md#result) |
| Does it happen with live agents? | **Yes.** In 6 of the 7 risky pairs that finished, one agent could undo the other's work. With a weaker model it was 4 of 5. We picked these pairs because they are risky, so this is not a rate | [Live pilots](docs/live-pilot-protocol.md#result) with two models |
| Can we foretell it without running the agents together? | **Mostly.** Runs of single agents foretell 88% to 89% of what went wrong in the risky pairs of the pilots. Finding an error that way takes 10 or 11 model requests in the median, runs alone included, instead of 33 or 20 if both agents simply run together. But it finds errors in only 14 of the 16 pairs that have one. We can prove what runs alone can say and what they cannot | [Proofs](docs/order-theory.md), [comparison with the pilots](docs/order-study-program.md#testing-methods-rq4) |
| Is it enough to look at two agents at a time? | **Nearly.** In 1,064 of the 4,493 groups of three to five agents that we searched, some order ends as taking turns never would. In all but 2 of them, two of the agents already show it | [Public recorded runs](docs/recorded-runs.md#result) |
| Do simple checks in the tools stop it? | **Mostly.** One check refuses a change to a record that has changed since the agent saw it. The other refuses a booking if the calendar has changed. Live, they removed 76% of the damage in the risky pairs, and every refused agent looked again. They fail if a search hides records from the agent | [Live test](docs/live-checks-protocol.md#result) with one model |
| Do real tool servers have such checks? | **Rarely.** 7 of 20 servers do, for 38 of their 571 tools that write | [Their source code](docs/server-checks.md#result) |

**What did not work**

- **Dynamic partial-order reduction (DPOR) saves no model requests** if every reply is stored. We expected the opposite at first, and can now [prove it](docs/order-theory.md#t1-dpor-saves-no-model-requests). It does save tool calls, above all for groups of three or more agents.
- **Our first idea,** to treat two replies as equal if they lead to the same decision, [did not pass its tests](docs/updated_plan.md#how-k1-and-k2-decide-together). We set it aside by a rule that was fixed beforehand.
- **The claim of December that DPOR is faster** is [withdrawn](docs/m19-claim-decision.md).
- **The textbook version of DPOR can miss errors** if one tool call touches several records. Our own explorer could too. Both are [repaired, with a proof](docs/dpor-for-tool-calls.md). On 4,226 groups of recorded agents the textbook version missed nothing, so the repair is a guarantee and not a gain.

## How it works

1. **Each agent does its task alone.** Every reply of the model and every tool call is stored.
2. **We put two of these runs together** and make their tool calls in every possible order, on the benchmark's own tools. No model is asked for this.
3. **As long as no tool tells an agent anything new, it does what it did alone.** So we know how the pair ends, and can [prove it](docs/order-theory.md#t5-an-order-without-news-ends-as-the-replay-says).
4. **We compare the final records with taking turns,** where one agent finishes before the other one starts. If no turn explains the records and the benchmark calls them wrong, we count an *overlap error*.
5. **If an agent is told something new, only the model knows what it does next.** Then we have to ask a live model, but only [from that moment on](docs/order-theory.md#t10-ask-the-model-only-from-the-first-news-on).

DPOR is a way to search all orders without following those that cannot make a difference. The project began with it, and today it is one of the [testing methods](docs/order-study-program.md#testing-methods-rq4) that we compare.

## The benchmarks and models, and how to get them

A benchmark is a set of test tasks for agents. It brings the tasks, the tools, made-up data, and a way to tell whether the result is right. We use three public ones, all made by other researchers. The links lead to the exact versions that we use:

| Benchmark | What its tasks are about | Tasks we use | Models with public runs that we use |
| --- | --- | --- | --- |
| [WorkBench](https://github.com/olly-styles/WorkBench/tree/49c7dfd00c03d384ec59ea57374f50b766aa5613) ([paper](https://arxiv.org/abs/2405.00823)) | Office work: calendar, e-mail, customers, projects, website visits | 631 | 24 |
| [AgentDojo](https://github.com/ethz-spylab/agentdojo/tree/089ed468cf3ed0322acc66b0211f26d9d90dbf60) ([paper](https://arxiv.org/abs/2406.13352)) | An office, travel, a bank account and Slack. We leave out the attacks that it is known for | 97 | 22 |
| [τ²-bench](https://github.com/sierra-research/tau2-bench/tree/9daa383b5fe51615248e320759c86a9e100ba5fa) ([paper](https://arxiv.org/abs/2506.07982)) | Customer service of a shop and an airline | 162 | 4 |

### What we use them for

- **Tasks that we did not write.** We wrote the test cases of our first version ourselves, so a reviewer could say that we picked what suits us.
- **Tools with data.** Our checker lets two agents work on the benchmark's own tools at the same time. We do this with [scripted agents](docs/order-study-plan.md#4-what-we-already-know), with [recorded ones](docs/recorded-runs.md) and with [live ones](docs/live-pilot-protocol.md).
- **A judge that is not us.** The benchmark says whether the final records are right. Only WorkBench can judge two tasks at once, so it carries the main result.
- **Public runs of about 50 models.** The authors recorded what each model did when it worked alone. From 19,165 of these runs we work out [what would have gone wrong](docs/recorded-runs.md) if two agents had overlapped. That costs nothing, because no model is asked.

### How to get them

They are public and free, and you need no account. All three have the MIT licence. You need Git 2.35 or newer and about 300 MB of space. [Get our code](#set-up-and-test) first, then run this in its folder:

```bash
scripts/get_benchmarks.sh
```

```bash
scripts/get_benchmarks.sh --recorded-runs
```

The first command fetches the tools, the data and the tasks (about 64 MB). The second one fetches the public runs (about 195 MB). Both take fixed versions, so everybody gets the same files.

- **Where they go:** into a folder next to this one, with the same name and `-benchmarks` at the end, for example `BTech-Project-benchmarks`. Our programs look for them there. To use another place, set `BENCHMARKS_DIR` to it.
- **Without them** you can still read everything and test most of the code. About 160 tests are skipped, and you cannot work out the numbers of the benchmarks again.
- **Why they are not in this repository:** they are other people's work, and more than 30 times as large as everything on this branch. Please don't copy them in, and don't change anything in that folder. What we adapted for our own small workflows is listed in the [third-party notices](THIRD_PARTY_NOTICES.md).

### Live models

The pilots asked open models on [NVIDIA's free service](https://build.nvidia.com): Inkling 2 Small, Nemotron 3.5 Lightning and, for single tasks only, Nemotron 3 Nano Omni ([exact names and settings](docs/live-pilot-protocol.md#models)).

- **You need this only for a new live run.** It takes a free key of your own. Copy [.env.example](.env.example) with `cp -n .env.example .env` and fill in `NVIDIA_API_KEY` in the copy. Git ignores `.env`. Never commit a key.
- **The replies of the pilots are not in this repository,** because the terms of the free service may not allow it. The reports hold counts, labels and hashes.
- **We can also run two open models ourselves,** on Kaggle's free GPUs ([rules, commands and result](docs/kaggle-trial-protocol.md)). This takes a free Kaggle account of your own, with its token in `.env` as `KAGGLE_API_TOKEN`.

## What is done

| When | What we did | What came out |
| --- | --- | --- |
| 28 November – 15 December | **First version:** a DPOR checker, a separate search that tries every order, exact replay, and small workflows that we wrote ourselves | 15 of 21 [milestones](docs/milestones.md) done, 6 partly |
| 23–24 December | **Check and repair:** the code, the draft and the BTech report against the plan and against the closest papers | [Eleven problems](docs/updated_plan.md#3-corrections-needed-before-anything-else), most of them fixed. Five faults in the DPOR explorer are repaired, and it has missed nothing in 40,000 random tests since |
| 24 December | **Test of the first idea** with live models ([K1](docs/k1-protocol.md), [K2](docs/k2-protocol.md)) | It did not pass, so we changed the question to the ones above |
| 24–25 December | **The benchmarks' own tools** in our checker, with scripted agents | Order can matter in [1% to 15% of the pairs](docs/order-study-plan.md#4-what-we-already-know), depending on the benchmark |
| 24–25 December | **Live pilots** with two models | [Live agents undo each other's work](docs/live-pilot-protocol.md#result), and the tools hardly ever complain |
| 25 December | **Checks in the tools:** [replayed](docs/write-checks.md), [tested live](docs/live-checks-protocol.md), and [looked for in 20 real servers](docs/server-checks.md) | They help a lot, but few real tools have them |
| 25 December | **Theory:** [what runs alone can foretell](docs/order-theory.md), and [when DPOR misses nothing](docs/dpor-for-tool-calls.md) if agents call tools | Statements with proofs, each one also tested on random small examples |
| 25 December | **Study of public recorded runs** | The [main result](docs/recorded-runs.md#result) so far |
| 25–27 December | **Program for the live study** ([description](docs/order-study-program.md)) | Built for the study plan and for the [draft of new rules](docs/order-study-rules-draft.md), and tested with stand-in models whose answers we know. It asks a model only once an agent is told something new, which takes about a third of the requests |
| 25 December | **First draft of the paper** and a page on [related work](docs/related-work.md) | A [proposal](paper/README.md). Nobody has built the PDF yet |
| 26 December | **Trial on Kaggle's free GPUs** with two open models that we run ourselves | [Both are good enough and fast enough](docs/kaggle-trial-protocol.md#result). So the main study could run there at no cost |
| 27 December | **Live trial:** two agents of an open model that really act at the same time | They [go wrong](docs/live-trial-protocol.md#result) in 43% of the runs of ten risky pairs, and 37% were foretold. Ten pairs are too few to say how exact the forecast is |

## What is still missing for a strong paper

The results so far carry a first draft. A careful reviewer would still ask:

| Question of a reviewer | Where we stand | What we plan |
| --- | --- | --- |
| Does it hold for more models and more pairs? | Two live models, on 23 and 15 pairs that we picked ourselves, and a third on ten pairs. Only with the third did two agents really act at once | The main live study, with one model in full and a smaller part with a second one (4.13, 4.18 to 4.24) |
| Can I see what the models replied? | No. The free service may not let us publish the replies | The final runs happen on Kaggle's free GPUs. There we run open models ourselves, and as far as we can tell we may publish the replies ([trial](docs/kaggle-trial-protocol.md#result)). A person still has to read the terms (4.17) |
| Who has checked this? | Claude Code wrote nearly everything since 23 December, and checked it itself | People check the proofs, the DPOR code and the readings by hand, and someone recounts the main numbers (2.9, 3.9, 4.6, 4.31, 4.35, 5.3) |
| How exact are the numbers? | Less exact than planned. Our 95% intervals for the share of pairs at risk hold the true value in [only 88% of samples](docs/recorded-runs.md#are-the-intervals-wide-enough), so wider ones stand next to them | The live study will use better intervals. In made-up studies they typically hold the true value in 94% of cases, and the plain ones in 88% ([numbers](docs/order-study-program.md#is-the-rate-right)) |
| How bad and how common are these errors? | About a third is clear harm, as Claude Code reads them. They are rare here, but these benchmarks were not made for agents that share records | A second person reads them (4.35). The live study adds the errors that come after an agent was told something new |
| Is it new? | Four rounds of searches found no paper that works out such errors from runs of single agents. That is no proof, and every single idea has an older relative | Read the closest papers in full (5.1), and search again before every go/no-go decision (4.20) |

The numbers in brackets are steps in the [checklist](docs/progress-checklist.md), which has the details of each.

### The steps, in order

**Now: change the program to the agreed rules** (4.41)

- [x] The forecast is made and saved before the agents overlap. Until then it used reply times of the very runs that it was compared with
- [x] 40 pairs for which no error is foretold, to see what the forecast misses
- [x] Real turns of the same agents, to see how much of the damage is the overlap's fault
- [x] A stricter count of damage, with the times that each agent really needed
- [x] What the two write checks cost: new errors, needless refusals and extra replies
- [x] How many runs the test of the forecast needs. The agreed number is enough, but with only about ten pairs the answer may still be "cannot tell"
- [x] A rehearsal that is cut off by force and goes on. It ends with the same numbers as one that was not ([result](docs/order-study-program.md#on-kaggle-in-sessions))
- [x] One `.py` file for each part that a teammate runs on their own Kaggle account ([steps](docs/free-gpus.md#when-teammates-run-a-part))
- [x] [Made-up result tables](docs/made-up-results.md) for the team, with six questions about what would count as a failure
- [ ] A rehearsal of one part on a real Kaggle machine without a GPU. It needs a yes first

**Now: checks that only a person can do.** They need no key and no money. The first three have to be done before the rules are frozen (4.16).

- [ ] The proofs of T5, T7 and T10 (5.3), about 20 cases of the pilots, and Kaggle's terms (4.17)
- [ ] A recount of the live trial's ten pairs with other code
- [ ] Two questions for the supervisor (4.16)
- [ ] What would count as a failure? Six questions with [made-up result tables](docs/made-up-results.md) (4.16)
- [ ] The other proofs (5.3) and the [DPOR explorer](src/dpor_explorer/explorer.py) (2.9)
- [ ] The errors in the recorded runs (4.35) and in the live runs (4.6, only on the Mac that holds the replies). So far only Claude Code has read them
- [ ] The two tables about real tool servers (3.9)
- [ ] The closest papers in full: CoAgent, TMerge, Khan and Copula (5.1)

**Until 17 January: get ready**

- [ ] Claude Code reviews the [draft](paper) twice as a strict reviewer, and we fix what it finds (5.13). [Round 1](paper/reviews/round-1.md) is done: 23 of 32 points are fixed. Round 2 comes before the submission
- [ ] Settle how small the study with the second model is (4.13), and test that the service gives a fresh reply to a repeated request (4.14)
- [ ] Freeze the rules before the first request (4.16), and decide whether the study may start (4.17)

**18 January to 18 April: the live study**

- [ ] The main model does every task alone, three times. That is up to 951 tasks and about 18,000 requests (4.18)
- [ ] Work out the forecast for all pairs from these runs (4.19), and decide on 8 February whether enough pairs are at risk (4.21)
- [ ] Main runs with this model, then a smaller part with the second one (4.22 to 4.24)
- [ ] Compare overlapping runs with real turns (4.26), work out the main numbers (4.27), and try other timings (4.29)
- [ ] Two people judge how bad the errors are, and someone recounts the main numbers with their own code (4.30, 4.31)

These steps follow the [agreed rules](docs/order-study-rules-draft.md).

**19 April to 30 June: the paper**

- [ ] Decide what we can claim, together with the strongest counterexample (5.2)
- [ ] Add the live study to the [draft](paper), and trace every number to a file (5.4, 5.5)
- [ ] Prepare code, data, licence and instructions for readers (5.6). Someone who did not write the code repeats the main results on a clean computer (5.7)
- [ ] Get the approval of the supervisor and all authors (5.10), and submit (5.11). If ICSE says no, the journal EMSE accepts papers at any time (5.12)

**Ideas that nobody has agreed to yet**

- Let the agent pass the version of a record itself, as almost all real tools with such a check do (4.34).
- Go on from WorkBench's public runs with the same 24 models. About 800 to 1,400 requests per model, on a paid host (4.37).
- Post a preprint once the main runs are checked, because other groups work on similar questions. ICSE advises against it (5.9).

**Open, but this paper does not need it**

- For the BTech report: settle its old live numbers and correct [several tables](docs/btech-report-check.md) (2.10), and build the PDF of the old draft again (2.14).
- Finish the audit of the finished steps: two of the long results are still to be repeated (2.17).
- For the first idea, which we set aside: an official result of K1 (3.6), and a comparison of our last copied workflow with its original (3.10).

## Set up and test

You need Git and [uv](https://docs.astral.sh/uv/), which also fetches Python 3.12 if it is missing.

```bash
git clone https://github.com/Vedant1521/BTech-Project.git
```

```bash
cd BTech-Project
```

**If there is no file `scripts/get_benchmarks.sh` in it,** our branch is not merged yet, and you have the [first version](#the-first-version-november-and-december). Then take the branch:

```bash
git switch fix/u3-monitor-and-claims
```

Now install the packages and run the tests:

```bash
uv sync --locked --all-extras
```

```bash
PYTHONHASHSEED=0 .venv/bin/python -m pytest -p no:cacheprovider -q -rs
```

- **Tests that need the benchmarks are skipped** until you [download them](#how-to-get-them).
- **Six tests need small parts of two other projects,** [PASC](https://github.com/hasenoz/PASC) and [Sieve](https://github.com/sieve-project/sieve). They are skipped, too, until you run `scripts/get_benchmarks.sh --outside-cases`. It puts 5.5 MB into the folders `PASC` and `sieve` of this project, and Git ignores both.
- **On Windows,** use `.venv\Scripts\python.exe`, and set the variables with `$env:NAME="value"`. The download script should run in Git Bash, but we have not tried that.

## Repeat our results

Nothing here asks a model, so it is free and gives the same numbers every time.

| Result | Script | You need | Time |
| --- | --- | --- | --- |
| Errors in the public recorded runs | `scripts/study_recorded_runs.py OUT` | Both downloads | 34 minutes with 7 processes |
| Two further questions about them | `scripts/study_double_bookings.py OUT`, `scripts/study_later_task.py OUT` | Both downloads | Minutes |
| Would a textbook DPOR search have missed something? | `scripts/study_plain_dpor.py OUT` | Both downloads | 42 minutes with 6 processes |
| Pairs of tasks in which order can matter | `scripts/measure_original_tasks.py BENCHMARK --out OUT` | The first download | Minutes |
| The program of the main study, with stand-in models | `scripts/run_order_study.py`, one stage after the other ([commands](docs/order-study-program.md#stages)) | Nothing for the practice store | Minutes |
| Tables and numbers of the paper | `scripts/make_paper.py` | Nothing | Seconds |

One program repeats 27 stored results and compares them with the files in [runs](runs), value by value. It changes no stored file, and says what it leaves out because a download is missing:

```bash
.venv/bin/python scripts/repeat_results.py run --quick
```

With `--all` it takes about two hours. `list` shows which results were made by older code.

Run a single script like this:

```bash
PYTHONHASHSEED=0 PYTHONPATH=src .venv/bin/python scripts/make_paper.py --check
```

The numbers of the live pilots cannot be worked out again from this repository, because the replies are missing. A new live run gives different replies.

## Repository layout

| Folder | What is in it |
| --- | --- |
| [src/workflow_specs](src/workflow_specs) | The benchmarks' own tools behind one interface, and our own small workflows |
| [src/order_study](src/order_study) | The databases, tasks and recorded runs of the study |
| [src/live_agents](src/live_agents) | Agents that ask a live model |
| [src/dpor_explorer](src/dpor_explorer), [src/exhaustive_ref](src/exhaustive_ref) | The DPOR search, and a separate one that tries every order and shares no code with it |
| [src/checkpoint_replay](src/checkpoint_replay), [src/real_systems](src/real_systems), [src/external_cases](src/external_cases) | Parts of the first version: exact replay, real databases and Git, outside cases |
| [scripts](scripts) | One script per result. The start of each one says what it does |
| [tests](tests) | The tests |
| [runs](runs) | What the scripts recorded |
| [docs](docs) | Plans, rules, results and proofs |
| [paper](paper) | The paper that we are writing |
| [paper_prewrite](paper_prewrite) | The draft of December, about the first version |
| [.claude/skills](.claude/skills) | How AI agents have to work on the paper: the [paper-orchestra skill](.claude/skills/paper-orchestra/SKILL.md) |
| `BTech-Project-benchmarks`, next to this folder | The [downloaded benchmarks](#the-benchmarks-and-models-and-how-to-get-them). Not in this repository |

The main folder also holds the rules for AI agents ([AGENTS.md](AGENTS.md)), the [third-party notices](THIRD_PARTY_NOTICES.md), and notes from the [first version](docs/README.md#the-first-version-november-and-december) that older documents still refer to.

## If you work on this project

- **Take one step of the [checklist](docs/progress-checklist.md) at a time,** and write into the [research log](docs/research-log.md) what you did, also if it failed.
- **Fix the rules before you see a result.** Finished rules and records stay as they are. A correction gets its own entry.
- **Run the tests before you commit.** When a step is done, update the checklist, the [team summary](docs/team-summary.md) and this page. Tests notice when one of them falls behind.
- **Working on the paper with an AI agent?** It has to follow the [paper-orchestra skill](.claude/skills/paper-orchestra/SKILL.md). [AGENTS.md](AGENTS.md) tells it so.
- **Keep private things out:** no keys, no `.env`, no replies of the free service. A test looks for them.

## The first version, November and December

It asked which tool replies make the order of steps matter, and used DPOR to test small workflows that we wrote ourselves. Its [frozen rules](docs/protocol-v2.1.md) and [records](runs/confirmatory-v2.1) are unchanged, and its [proofs](docs/soundness-theorem.md) got corrections in December. A [repeat](docs/protocol-v2.2.md) with the repaired code gave the same results. To check the old records, go to commit `bc47d97` and run:

```bash
PYTHONHASHSEED=0 .venv/bin/python scripts/reproduce_from_manifests.py --verify-confirmatory runs/confirmatory-v2.1 --sha256 e5c97811f464edaabfcd05f549ec713b83f26f9bc35781ac58f5d4641be1b2be
```

## Who did what

The authors are Vedant Gupta, Virat Gupta and Utkarsh Pandey (Delhi Technological University). Since 23 December, Claude Code has written most of the code and documents, and the [research log](docs/research-log.md) says so for each step. A person still has to check the proofs, the explorer and what was read by hand. These steps are marked **Team** in the [checklist](docs/progress-checklist.md).
