# BTech-Project: when LLM agents work on the same records at the same time

Two agents share a calendar. Each looks for the first free hour, finds 13:00 and books it. Alone, both would have been right. Together they have booked the same hour twice, and no tool complained.

We ask three questions:

1. How often do agents with ordinary tasks do this to each other?
2. Can we find it without running every pair of tasks together?
3. What stops it?

**State on 25 December 2026.** The tools are built and tested. Two live pilots and a study of public recorded runs are done. The main live study waits for [six decisions of the team](docs/order-study-plan.md#11-decisions-for-the-team). The [paper](paper) is a first draft, and nothing has been submitted.

## What we have found so far

| Question | Answer | Read more |
| --- | --- | --- |
| Does it matter which agent goes first? | **Seldom.** In 1.6% of the pairs of WorkBench tasks, on average over 24 models. In a small database it is far more, for example 26% in AgentDojo's Slack | [Recorded runs](docs/recorded-runs.md#result) |
| Do agents that are right alone go wrong together? | **Rarely, but every model has such pairs.** In 0.03% of the pairs of WorkBench tasks, some order ends wrong although both agents were right alone and neither was told anything new. In such a pair, 29% of the overlapping runs end wrong. Better models are not safer | [Recorded runs](docs/recorded-runs.md#result) |
| Does it happen with live agents? | **Yes.** In 6 of the 7 risky pairs that finished, one agent could undo the other's work. We picked these pairs because they are risky, so this is not a rate | [Live pilot](docs/live-pilot-protocol.md#result) |
| Can we foretell it without running the agents together? | **Mostly.** Runs of single agents foretell 88% to 89% of what went wrong in the live pilot. We can prove what they can say and what they cannot | [Theory](docs/order-theory.md), [test](docs/order-study-program.md#testing-methods-rq4) |
| Do simple checks in the tools stop it? | **Mostly.** Two checks removed 76% of the damage in the risky pairs. Every refused agent looked again, and those runs ended as if the agents had taken turns. The checks fail if a search hides records from the agent | [Live checks](docs/live-checks-protocol.md#result) |
| Do real tool servers have such checks? | **Rarely.** 7 of 20 servers do, for 38 of their 571 tools that write | [Survey](docs/server-checks.md#result) |

**What did not work**

- **Dynamic partial-order reduction (DPOR) saves no model requests** if every reply is stored. We expected the opposite at first, and can now [prove it](docs/order-theory.md#t1-dpor-saves-no-model-requests). It does save tool calls, above all for groups of three or more agents.
- **Our first idea,** to treat two replies as equal if they lead to the same decision, [did not pass its tests](docs/updated_plan.md#how-k1-and-k2-decide-together). We set it aside by a rule that was fixed beforehand.
- **The claim of December that DPOR is faster** is [withdrawn](docs/m19-claim-decision.md).
- **The textbook version of DPOR can miss errors** if one tool call touches several records. Our own explorer could too. Both are [repaired, with a proof](docs/dpor-for-tool-calls.md). On 4,226 groups of recorded agents the textbook version missed nothing, so the repair is a guarantee and not a gain.

## Where to start

| You want to | Go to |
| --- | --- |
| See what is done and what comes next | [Checklist](docs/progress-checklist.md) |
| Find a document | [Map of the documents](docs/README.md) |
| Find the file behind a number | [Map of the recorded runs](runs/README.md) |
| Know what others have done, and what is new here | [Related work](docs/related-work.md) |
| Read or build the paper | [paper/](paper) |
| Know why we decided something | [Research log](docs/research-log.md) |

## Set up and test

You need Python 3.12 and [uv](https://docs.astral.sh/uv/).

```bash
uv sync --locked --all-extras
```

```bash
PYTHONHASHSEED=0 .venv/bin/python -m pytest -p no:cacheprovider -q -rs
```

- **One test fails** until the `PASC/` folder is there (step 2.11 of the checklist).
- **Tests that need the three benchmarks are skipped** until you download them. They go into a folder next to this one:

```bash
scripts/get_benchmarks.sh
```

```bash
scripts/get_benchmarks.sh --recorded-runs
```

## Repeat our results

Nothing here asks a model, so it is free and gives the same numbers every time.

| Result | Script | Time |
| --- | --- | --- |
| Errors in the public recorded runs | `scripts/study_recorded_runs.py OUT` | 34 minutes with 7 processes |
| Two further questions about them | `scripts/study_double_bookings.py OUT`, `scripts/study_later_task.py OUT` | Minutes |
| Would a textbook DPOR search have missed something? | `scripts/study_plain_dpor.py OUT` | 42 minutes with 6 processes |
| Pairs of tasks in which order can matter | `scripts/measure_original_tasks.py BENCHMARK --out OUT` | Minutes |
| The program of the main study, with stand-in models | `scripts/run_order_study.py`, one stage after the other ([commands](docs/order-study-program.md#stages)) | Minutes |
| Tables and numbers of the paper | `scripts/make_paper.py` | Seconds |

Run each one like this:

```bash
PYTHONHASHSEED=0 PYTHONPATH=src .venv/bin/python scripts/make_paper.py --check
```

The live pilots need a key for a model in `.env`. Their replies are not in this repository, because the terms of the free service may not allow it. The reports hold counts, labels and hashes.

On Windows, use `.venv\Scripts\python.exe` and set the variables with `$env:NAME="value"`.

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

## The first version, November and December

It asked which tool replies make the order of steps matter, and used DPOR to test small workflows that we wrote ourselves. Its [frozen rules](docs/protocol-v2.1.md), [proofs](docs/soundness-theorem.md) and [records](runs/confirmatory-v2.1) are unchanged. To check the records, go to commit `bc47d97` and run:

```bash
PYTHONHASHSEED=0 .venv/bin/python scripts/reproduce_from_manifests.py --verify-confirmatory runs/confirmatory-v2.1 --sha256 e5c97811f464edaabfcd05f549ec713b83f26f9bc35781ac58f5d4641be1b2be
```

## Who did what

The authors are Vedant Gupta, Virat Gupta and Utkarsh Pandey (Delhi Technological University). Since 23 December, Claude Code has written most of the code and documents, and the [research log](docs/research-log.md) says so for each step. A person still has to check the proofs, the explorer and what was read by hand. These steps are marked **Team** in the [checklist](docs/progress-checklist.md).
