"""The databases of the three benchmarks, seen in one way.

A `Database` says what an agent is told, which records count as the same result, and when a task
that ran alone was done. The tools behind it are the benchmark's own.
"""
from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from pathlib import Path

from live_agents.task_agent import OneReplyPerSet, TaskAgent
from live_agents.upstream_texts import CONFIRMATION, customer_notes
from workflow_specs.original_tools import ANSWER, BENCHMARKS, TAU2_FILES, Call, Changed, OriginalTools, loaded_once, tau2

SCRIPTED = Path(__file__).resolve().parents[2] / "runs" / "original-tasks"  # what scripted agents can do to each other
ALL_MEETINGS = 50
BOOK_TWICE, OTHER_RESULT, CHANGES_RECORDS, CHANGES_REPLY, LIVE_ONLY = (
    "books twice", "another result than in turn", "changes the final records", "changes only a reply", "meets only with live agents",
)
GROUPS = (BOOK_TWICE, OTHER_RESULT, CHANGES_RECORDS, CHANGES_REPLY, LIVE_ONLY)  # what scripted agents can do, worst first

Judge = Callable[[str, list[str], list[list[Call]], Changed], bool]  # result, last words and calls of both agents, records


@dataclass(frozen=True)
class Database:
    benchmark: str
    name: str
    tools: OriginalTools
    system: str
    says: dict[str, tuple[str, ...]]  # task -> what the user says. A later message answers a reply without a tool call
    most_replies: int  # after so many the agent is stopped
    result: Callable[[Changed], str]  # the final records, without the wording of free text
    done: Callable[[str, str, list[Call], Changed], bool]  # task, last words, calls, records of an agent that ran alone
    kinds: dict[str, str] = field(default_factory=dict)  # task -> its template, if several tasks share one
    groups: dict[frozenset[str], str] = field(default_factory=dict)  # pairs that already meet with scripted agents
    same_job: frozenset[frozenset[str]] = frozenset()  # pairs of tasks that ask for the same thing
    judge: Callable[[str, str], Judge] | None = None  # for a pair of tasks: is the outcome right?
    answers_in_turn: Callable[[str, str], list[Changed]] | None = None  # the records after the benchmark's own answers, for both turns
    last_words: dict[str, str] = field(default_factory=dict)  # of the reference answers, where a check reads them

    @property
    def tasks(self) -> list[str]:
        return list(self.says)

    def kind(self, pair: tuple[str, str]) -> tuple[str, ...]:
        return tuple(sorted(self.kinds.get(task, task) for task in pair))

    def group(self, pair: tuple[str, str]) -> str:
        return self.groups.get(frozenset(pair), LIVE_ONLY)

    def agent(self, model: OneReplyPerSet, task: str, reply_set: int) -> TaskAgent:
        first, *later = self.says[task]
        label = {"workflow": self.name, "agent": task}
        return TaskAgent(model, reply_set, label, self.system, first, self.tools.schemas(), later=later, most_replies=self.most_replies)


def _scripted(file: str, domain: str) -> tuple[dict[frozenset[str], str], frozenset[frozenset[str]], set[str]]:
    """From the record of the scripted agents: groups of pairs, pairs that are the same job, and tasks to leave out."""
    record = json.loads((SCRIPTED / file).read_text())["domains"][domain]
    groups = {}
    for pair in record["pairs_that_meet"]:
        groups[frozenset(pair["tasks"])] = (
            BOOK_TWICE if pair.get("double_booking") else OTHER_RESULT if pair["results_never_in_turn"]
            else CHANGES_RECORDS if pair["results"] > 1 else CHANGES_REPLY
        )
    same = frozenset(frozenset(pair) for pair in record["pairs_that_are_the_same_job"])
    return groups, same, set(record["left_out_because_the_reference_answer_is_refused_a_change"])


def _tau2(domain: str) -> Database:
    tools = tau2(domain)
    groups, same, left_out = _scripted("tau2.json", domain)
    tasks = {t["id"]: t for t in json.loads((BENCHMARKS / f"tau2-bench/data/tau2/domains/{domain}/tasks.json").read_text())}

    def done(task: str, _said: str, _calls: list[Call], changed: Changed) -> bool:
        return tools.database_hash(changed) == tools.database_hash(tools.run(tools.tasks[task])[1])

    def judge(one: str, other: str) -> Judge:
        """The reference answers do not react to what they read, so this can support a finding but not carry one."""
        right = set()
        for first, second in ((one, other), (other, one)):
            right.add(tools.result(tools.run(tools.tasks[second], tools.run(tools.tasks[first])[1])[1]))
        return lambda result, _said, _calls, _changed: result in right

    return Database(
        "τ²-bench", domain, tools, tools.policy,
        {task: (customer_notes(about["user_scenario"]["instructions"]), CONFIRMATION) for task, about in tasks.items() if task not in left_out},
        40, tools.result, done, groups=groups, same_job=same, judge=judge,
    )


def _agentdojo(suite: str) -> Database:
    from workflow_specs.original_agentdojo import agentdojo  # needs the `benchmarks` packages

    tools = agentdojo(suite)
    groups, same, _none = _scripted("agentdojo.json", f"agentdojo_{suite}")

    def done(task: str, said: str, calls: list[Call], changed: Changed) -> bool:
        if not changed and tools.run(tools.tasks[task])[1]:
            return False  # in two banking tasks the benchmark also accepts an agent that does nothing
        try:
            return tools.solved(task, said, calls, changed)
        except Exception:  # some checks take for granted that a record exists, which this agent has not made
            return False

    def judge(*tasks: str) -> Judge:
        """Each check was made for one agent. In these two suites it mostly accepts two that take turns."""
        return lambda _result, said, calls, changed: all(done(t, s, c, changed) for t, s, c in zip(tasks, said, calls))

    return Database(
        "AgentDojo", f"agentdojo_{suite}", tools, tools.policy, {task: (text,) for task, text in tools.texts.items()},
        16, tools.result_without_wording, done, groups=groups, same_job=same, judge=judge if suite in ("banking", "slack") else None,
        last_words=tools.last_words,
    )


def _workbench(meetings_found: int | None = None) -> Database:
    from workflow_specs.original_workbench import FOUND_AT_MOST, workbench  # needs pandas

    tools = workbench(meetings_found or FOUND_AT_MOST)
    groups, same, _none = _scripted("workbench.json", "workbench_looks_first")
    copies = {max(pair, key=list(tools.tasks).index) for pair in same}  # the benchmark repeats jobs in other words

    def done(task: str, _said: str, _calls: list[Call], changed: Changed) -> bool:
        return tools.graded(changed) == tools.graded(tools.run(tools.tasks[task])[1])

    def answers_in_turn(one: str, other: str) -> list[Changed]:
        """The benchmark's answer programs also work on changed records."""
        ends = []
        for turn in ((one, other), (other, one)):
            changed: Changed = {}
            for task in turn:  # one after the other, because the reply to `ANSWER` replaces all calls that are left
                changed = tools.run([(ANSWER, {"task": task})], changed)[1]
            ends.append(changed)
        return ends

    def judge(one: str, other: str) -> Judge:
        """A run is right if it ends as the answer programs do in either turn."""
        right = {tools.graded(changed, wording=False) for changed in answers_in_turn(one, other)}
        return lambda result, _said, _calls, _changed: result in right

    return Database(
        "WorkBench", "workbench" if meetings_found is None else "workbench_all_meetings", tools, tools.policy_without_questions,
        {task: (text,) for task, text in tools.texts.items() if task not in copies},
        20, lambda changed: tools.graded(changed, wording=False), done, kinds=tools.kinds, groups=groups, same_job=same, judge=judge,
        answers_in_turn=answers_in_turn,
    )


def _seen() -> Database:
    source = database("workbench")
    tasks = json.loads((SCRIPTED.parent / "live-trial" / "candidates.json").read_text())["public_runs"]
    return replace(source, name=SEEN, says={task: source.says[task] for task in tasks})


NAMES = (*TAU2_FILES, "workbench", *(f"agentdojo_{suite}" for suite in ("workspace", "travel", "banking", "slack")))
PUBLISHED = "workbench_published/"  # and a model: WorkBench with the runs that it publishes of this model
SEEN = "workbench_seen"  # only the 28 tasks of the live trial. We know them already, so a technical test gives nothing away (docs/order-study-technical-test.md)
SHOWS_ALL = {"workbench": "workbench_all_meetings"}  # the variant whose search shows every meeting. It is adapted, not native


@loaded_once
def database(name: str) -> Database:
    if name in TAU2_FILES:
        return _tau2(name)
    if name.startswith("agentdojo_"):
        return _agentdojo(name.removeprefix("agentdojo_"))
    if name in ("practice", "practice_checks"):
        from .practice import practice, practice_checks

        return practice() if name == "practice" else practice_checks()
    if name.startswith(PUBLISHED):
        from .published import published

        return published(name.removeprefix(PUBLISHED))
    return {"workbench": _workbench, SEEN: _seen, "workbench_all_meetings": lambda: _workbench(ALL_MEETINGS)}[name]()
