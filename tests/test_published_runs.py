"""Step 4.37: agents that go on from the runs that WorkBench publishes (src/order_study/published.py). No model is called."""
from __future__ import annotations

import ast
import copy
import json
import random
import re
import sys
import tempfile
import time
import unittest
from collections import Counter
from collections.abc import Callable
from concurrent.futures import Executor, ThreadPoolExecutor
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

import httpx

REPO_ROOT = Path(__file__).resolve().parents[1]
for folder in ("src", "scripts", "tests"):
    if str(REPO_ROOT / folder) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT / folder))

from live_agents.k1 import Limits, NotRecorded, ReplyLog
from live_agents.task_agent import OneReplyPerSet
from workflow_specs.original_tools import BENCHMARKS

try:
    import check_after_news
    from order_study.databases import PUBLISHED, database
    from order_study.published import CRASHED, SAYS_NOTHING, PublishedAgent, Talk, assistant, names, stand_in
    from order_study.recorded import FOLDER
    from run_order_study import Context, Study, follow_stage
    from study_after_news import ForecastJob, forecast_pairs, take, timing_of
    from study_orders import Timing, Unaware, run_alone, timed_steps
    from study_recorded_runs import SEED, TIMED_RUNS

    MISSING = "" if (BENCHMARKS / "WorkBench").is_dir() and (FOLDER / "WorkBench").is_dir() else "the benchmarks or their recorded runs are not downloaded"
except ImportError as problem:
    MISSING = f"the benchmark packages are not installed ({problem})"

MODEL = "kimi-k2.6"
REPORTS = REPO_ROOT / "runs" / "recorded-runs"


# --- WorkBench's own program next to ours


def original_program(ask: Callable[..., dict[str, Any]]) -> Callable[..., Any]:
    """`run_agent_structured` from WorkBench's pinned source. Only the call to a model is ours."""
    program = ast.parse((BENCHMARKS / "WorkBench/src/evals/agent.py").read_text())
    wanted = {"TraceStep", "AgentResult", "_sanitize_tool_name", "_sanitized_tool_schemas", "run_agent_structured", "ACT_WITHOUT_CONFIRMATION_SUFFIX", "AGENT_STOPPED_MESSAGE", "FINAL_ANSWER"}
    parts = [node for node in program.body if getattr(node, "name", "") in wanted or isinstance(node, ast.Assign) and ast.unparse(node.targets[0]) in wanted]
    space = {
        "dataclass": dataclass, "field": field, "json": json, "re": re, "time": time, "Any": Any, "Tool": object,
        "tool_to_openai_schema": database("workbench").tools._describe, "resolve_route": lambda _model: None, "_call_llm_structured_with_retry": ask,  # type: ignore[attr-defined]
    }
    exec(compile(ast.Module(parts, []), "agent.py", "exec"), space)
    return space["run_agent_structured"]


class Script:
    """A made-up model and made-up tools. Both answer by chance, but give the same answer to the same question."""

    def __init__(self, seed: int, tools: list[str]) -> None:
        self.seed, self.tools, self.ends = seed, tools, random.Random(seed).choice([0.02, 0.3])

    def reply(self, talk: list[dict[str, Any]]) -> dict[str, Any]:
        rng = random.Random(f"{self.seed}/{json.dumps(talk)}")
        said: dict[str, Any] = {"role": "assistant", "content": rng.choice([None, "", "I look first.", 'Zoë: "done"\n'])}
        if rng.random() >= self.ends:
            said["tool_calls"] = [
                {"id": f"call-{rng.randrange(10**6)}:{n}", "type": "function", "function": {"name": self.name(rng), "arguments": self.arguments(rng)}} for n in range(rng.choice([1, 1, 2, 3]))
            ]
        return said

    def name(self, rng: random.Random) -> str:
        name = rng.choice(self.tools)
        return rng.choice([name, name, name, name.replace("_", ".", 1), "calendar.fly"])  # some models write the dot, or make up a tool

    @staticmethod
    def arguments(rng: random.Random) -> str:
        return rng.choice(['{"event_id": "00000256"}', '{ "limit":5, "query":"Zoë" }', "{}", '["x"]', '{"a": null, "b": [1, 2.0]}'] * 40 + ["{not JSON"])

    def text(self, number: int) -> str:
        return f"What tool call {number} says, {random.Random(f'{self.seed}/{number}').random()}"


class OurModel:
    """Asks the script, and notes every request once."""

    def __init__(self, script: Script) -> None:
        self.script, self.requests = script, []  # type: ignore[var-annotated]

    def reply(self, talk: list[dict[str, Any]], tools: list[dict[str, Any]], _label: dict[str, Any], _reply_set: int) -> dict[str, Any]:
        if (request := copy.deepcopy([talk, tools])) not in self.requests:
            self.requests.append(request)
        return {"key": str(self.requests.index(request)), "message": self.script.reply(talk), "finish_reason": "stop"}


@unittest.skipIf(MISSING, MISSING)
class SameAsWorkBenchTests(unittest.TestCase):
    def original(self, script: Script, prompt: str) -> tuple[list[Any], list[str], str]:
        """Every request of WorkBench's program, the tools that it ran, and how it ended."""
        requests, ran, own = [], [], database("workbench").tools._tools  # type: ignore[attr-defined, var-annotated]

        def ask(_route: None, system: str, messages: list[dict[str, Any]], tools: list[dict[str, Any]], temperature: float) -> dict[str, Any]:
            self.assertEqual(temperature, 0)
            requests.append(copy.deepcopy([[{"role": "system", "content": system}, *messages], tools]))
            reply = script.reply(requests[-1][0])
            calls = [{"id": call["id"], "name": call["function"]["name"], "arguments": json.loads(call["function"]["arguments"])} for call in reply.get("tool_calls", [])]
            return {"content": reply["content"] or "", "tool_calls": calls}

        class Tool(SimpleNamespace):
            def __call__(self, **_given: str) -> str:
                ran.append(self.plain)
                return script.text(len(ran))

        tools = [Tool(plain=plain, name=own[plain].name, description=own[plain].description, args_schema=own[plain].args_schema) for plain in script.tools]
        try:
            return requests, ran, original_program(ask)("a model", tools, "Do it.", prompt, act_without_confirmation=True).output
        except ValueError:
            return requests, ran, CRASHED

    def test_the_tools_are_in_the_order_of_workbench(self) -> None:
        """Read off its source by hand: the areas as in `_TOOLKIT_MAP`, then the directory. In each area, the tools that change something come first."""
        by_area = {
            "email": "send_email delete_email forward_email reply_email get_email_information_by_id search_emails",
            "calendar": "create_event delete_event update_event get_event_information_by_id search_events",
            "analytics": "create_plot engaged_users_count get_visitor_information_by_id traffic_source_count total_visits_count get_average_session_duration",
            "project_management": "create_task delete_task update_task get_task_information_by_id search_tasks",
            "customer_relationship_manager": "update_customer add_customer delete_customer search_customers",
            "company_directory": "find_email_address",
        }
        tools, dotted = database("workbench").tools.as_sent()  # type: ignore[attr-defined]
        self.assertEqual(list(dotted.values()), [f"{area}.{name}" for area, some in by_area.items() for name in some.split()])
        self.assertEqual([tool["function"]["name"] for tool in tools], list(dotted))

    def test_our_agent_does_what_workbench_does(self) -> None:
        source, endings = database("workbench"), set()
        tools, dotted = source.tools.as_sent()  # type: ignore[attr-defined]
        for seed in range(150):
            script = Script(seed, list(dotted))
            requests, ran, end = self.original(script, source.tools.policy)
            model, texts, calls = OurModel(script), [], []  # type: ignore[var-annotated]
            agent = PublishedAgent(model, 0, {}, source.system, "Do it.", tools, dotted, Talk([], [], True))  # type: ignore[arg-type]
            while (step := agent.step(texts)).call:
                calls.append(step.call[0])
                texts.append(script.text(len(texts) + 1))
            self.assertEqual((model.requests, calls), (requests, ran), seed)
            self.assertEqual(CRASHED if step.note == CRASHED else agent.last_words[tuple(texts)], end, seed)
            self.assertEqual(step.replies, len(requests), seed)
            endings.add(step.note)
        self.assertEqual(endings, {"", SAYS_NOTHING, "stopped", CRASHED})  # everything that can happen did


# --- The published runs


@unittest.skipIf(MISSING, MISSING)
class PublishedRunTests(unittest.TestCase):
    @cached_property
    def source(self) -> Any:
        return database(PUBLISHED + MODEL)

    def silent(self) -> OneReplyPerSet:
        """Knows no reply and cannot ask for one."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        return OneReplyPerSet(ReplyLog(Path(folder.name) / "none.jsonl"), "nobody", {})

    def alone(self, task: str) -> Any:
        return run_alone(self.source, self.source.agent(self.silent(), task, 0))

    def test_alone_nothing_has_to_be_asked(self) -> None:
        """All requests of all runs are rebuilt here, because an agent that would ask something else has no reply to it."""
        official, right = json.loads((REPORTS / "report.json").read_text())["runs"]["workbench"][MODEL], 0
        for task in self.source.tasks:
            run, talk = self.alone(task), self.source.talks[task]
            self.assertEqual((run.texts, run.said, run.replies), (talk.texts, talk.replies[-1]["content"], len(talk.replies)), task)
            self.assertEqual(run.note, "" if run.said else SAYS_NOTHING, task)
            right += self.source.done(task, run.said, run.calls, run.changed)
        self.assertEqual((len(self.source.tasks), right), (official["what_became_of_them"]["usable"], official["right"]))
        self.assertEqual(len(names()), 24)

    def test_the_forecast_agrees_with_the_official_count(self) -> None:
        """The committed report comes from another way to read the same files."""
        rows = [row for row in json.loads((REPORTS / "pairs-at-risk.json").read_text()) if row["database"] == "workbench" and MODEL in row["chance"]]
        self.assertGreater(len(rows), 20)
        for row in rows[::4]:
            alone = Unaware(self.source, *map(self.alone, row["tasks"]), every_order=False)
            judge, errors = self.source.judge(*row["tasks"]), 0
            for number in range(200):
                end = alone.end(timed_steps(alone, timing_of(SEED, self.source, row["tasks"], number)))
                errors += alone.is_settled(end) and not alone.explained(alone.ends[end]) and not judge(alone.ends[end], [], [], {})
            self.assertAlmostEqual(errors / 200, row["chance"][MODEL], msg=row["tasks"])

    def test_after_news_the_model_is_asked(self) -> None:
        task = next(task for task in self.source.tasks if len(self.source.talks[task].texts) > 1)
        with self.assertRaises(NotRecorded):
            self.source.agent(self.silent(), task, 0).step(["Something new."])

    def test_a_run_with_a_missing_tool_reply_is_refused(self) -> None:
        said = assistant("", [("1", "calendar_search_events", {"query": "x"})])
        self.assertEqual(said["tool_calls"][0]["function"]["arguments"], '{"query": "x"}')
        with self.assertRaises(ValueError):
            PublishedAgent(None, 0, {}, "", "", [], {}, Talk([said], [], True))  # type: ignore[arg-type]


# --- The stages, with a stand-in that goes on whatever it is told


# Agents that ignore the news do harm in some pairs of these tasks: they clear days and book meetings.
GO_WRONG_AFTER_NEWS = ("calendar-72", "calendar-87", "multi_domain-82", "multi_domain-104", "multi_domain-107", "multi_domain-151", "multi_domain-198", "multi_domain-208")


def stubborn_agents(source: Any, tasks: tuple[str, str], timing: Timing | None, first: int = 0) -> tuple[list[list[str]], str]:
    """What such agents are told and the result, worked out with the tools alone. Without a timing they take turns."""
    calls = [
        [(call["function"]["name"], json.loads(call["function"]["arguments"]), n == 0) for reply in source.talks[task].replies for n, call in enumerate(reply.get("tool_calls", []))]
        for task in tasks
    ]
    changed: dict[str, Any] = {}
    told: list[list[str]] = [[], []]
    due, replies = [timing.reply(agent, 0) + timing.tool(agent, 0) if timing else 0.0 for agent in (0, 1)], [1, 1]
    while left := [agent for agent in (0, 1) if len(told[agent]) < len(calls[agent])]:
        agent = min(left, key=due.__getitem__) if timing else first if first in left else left[0]
        name, arguments, _first_of_a_reply = calls[agent][len(told[agent])]
        reply = source.tools.call(changed, name, arguments)
        changed = reply.changed
        told[agent].append(source.tools.told(reply))
        if timing and len(told[agent]) < len(calls[agent]):
            if calls[agent][len(told[agent])][2]:
                due[agent] += timing.reply(agent, replies[agent])
                replies[agent] += 1
            due[agent] += timing.tool(agent, len(told[agent]))
    return told, source.result(changed)


class InThisProcess(Context if not MISSING else object):  # type: ignore[misc]
    """Other processes would not know that only some of the tasks are left."""

    def pool(self, **settings: Any) -> Executor:
        return ThreadPoolExecutor(1, **settings)


@unittest.skipIf(MISSING, MISSING)
class PublishedStageTests(unittest.TestCase):
    def test_agents_that_ignore_the_news(self) -> None:
        name = PUBLISHED + MODEL
        source, study = database(name), Study(by_group=True, booking_apart=True, most_requests=300, sets_alone=1, forecast_timings=40, continued_runs=80, errors_checked=20, another_number_then_calls=15, another_number_at_the_end=15)
        few = {task: source.says[task] for task in GO_WRONG_AFTER_NEWS}
        with (
            tempfile.TemporaryDirectory() as folder, httpx.Client(base_url="https://rehearsal.invalid/v1", transport=stand_in([source])) as client,  # type: ignore[list-item]
            patch.dict(source.says, few, clear=True),
        ):
            at = InThisProcess(Path(folder), study, [name], "stand-in", {"max_tokens": 10}, label="test", parallel=4)  # the judge must not mix them up
            at.client, at.limits = client, Limits(float("inf"), 10**7, 0.0, 0.0)
            forecast = follow_stage(at, "forecast")
            self.assertEqual(at.model.log.attempts, 0)  # the published runs are enough
            found = follow_stage(at, "continue")
        self.assertGreater(at.model.log.attempts, 0)
        self.assertEqual(Counter(row["kind"] for row in found["runs"]), {"news": 80, "in_error": 20, "number_then_calls": 15, "number_at_the_end": 15})  # not the larger number that the checks need
        errors, news = 0, {tuple(row["tasks"]): row["news"] for row in forecast["pairs"]}
        for row in found["runs"]:
            tasks = tuple(row["tasks"])
            overlap = stubborn_agents(source, tasks, timing_of(study.seed, source, tasks, row["timing"]))
            in_turn = [stubborn_agents(source, tasks, None, first) for first in (0, 1)]
            wrong = not source.judge(*tasks)(overlap[1], [], [], {}) and overlap not in in_turn  # type: ignore[misc]
            self.assertEqual(row["error"], wrong, (tasks, row["timing"]))
            if row["kind"] != "news":  # an error without news stays one, and another number alone makes none
                self.assertEqual(wrong, row["kind"] == "in_error")
                continue
            self.assertGreater(news[tasks], 0)
            errors += wrong
        self.assertGreater(errors, 0)
        self.assertLess(errors, 80)


@unittest.skipIf(MISSING, MISSING)
class AllModelsAtOnceTests(unittest.TestCase):
    """scripts/check_after_news.py follows what several models did at once. One model at a time has to say the same."""

    TASKS = ("calendar-87", "multi_domain-29", "multi_domain-88", "multi_domain-103", "multi_domain-176", "multi_domain-200")

    def setUp(self) -> None:
        self.addCleanup(take, {})
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.kept = check_after_news.Kept(self.folder / "pieces", 4)
        self.models = [PUBLISHED + model for model in ("gemini-3.5-flash", "gpt-5.5", "claude-fable-5")]
        for says in {id(some): some for some in (database(name).says for name in self.models)}.values():
            few = patch.dict(says, {task: says[task] for task in self.TASKS}, clear=True)
            few.start()
            self.addCleanup(few.stop)

    def one_at_a_time(self, name: str, runs: dict[str, Any]) -> list[dict[str, Any]]:
        take({(name, task): [run] for task, run in runs.items()})
        tasks, same_job = list(runs), database(name).same_job
        jobs = [ForecastJob(name, task, tuple(other for other in tasks[n + 1 :] if frozenset((task, other)) not in same_job), SEED, TIMED_RUNS) for n, task in enumerate(tasks)]
        rows = check_after_news.after_the_news(check_after_news.NewsJob(name, [row for job in jobs for row in forecast_pairs(job)]))
        return [*(row for row in rows if not row["news"]), *(row for row in rows if row["news"])]

    def test_the_same_as_one_at_a_time(self) -> None:
        runs = {name: check_after_news.right_alone(name) for name in self.models}
        twin, compared = PUBLISHED + "twin", []  # it makes the same calls as the first model. No such model exists, so nobody could ask what it does
        runs[twin] = runs[self.models[0]]
        with patch.multiple(
            check_after_news, right_alone=runs.__getitem__, ProcessPoolExecutor=lambda _workers, **settings: ThreadPoolExecutor(1, **settings), compare=lambda *what: compared.append(what),
        ):
            found = check_after_news.everything([*self.models, twin], self.kept)
        for name in self.models:
            pairs = self.one_at_a_time(name, runs[name])
            self.assertEqual(found[name], {"tasks": {name: list(runs[name])}, "pairs": pairs})
            self.assertTrue(any(row["refused_needlessly"] and not row["news"] and not row["error"] for row in pairs), name)  # such pairs were once missing
        self.assertEqual(found[twin]["pairs"], [{**row, "database": twin} for row in found[self.models[0]]["pairs"]])
        self.assertTrue(any(any(row["wrong"]) for one in found.values() for row in one["pairs"]))
        self.assertEqual([(name, len(tasks)) for name, tasks, _rows in compared], [(name, len(some)) for name, some in runs.items()])
        self.assertEqual([len(rows) for _name, _tasks, rows in compared], [len(one["pairs"]) for one in found.values()])

    def test_the_whole_check(self) -> None:
        def run(name: str) -> tuple[dict[str, Any], dict[str, Any]]:
            check_after_news.both_parts(self.folder / name, ["gpt-5.5"], 8, self.kept)
            return tuple(json.loads((self.folder / name / f"{part}.json").read_text()) for part in ("report", "intervals"))  # type: ignore[return-value]

        with patch.multiple(check_after_news, ProcessPoolExecutor=lambda _workers, **settings: ThreadPoolExecutor(1, **settings), compare=lambda *_what: None):
            report, intervals = run("first")
            with patch.object(ThreadPoolExecutor, "submit", side_effect=AssertionError("every piece should be there already")):
                self.assertEqual(run("again"), (report, intervals))
        sizes = list(check_after_news.SIZES)
        self.assertEqual([case["runs_that_go_on"] for case in report["same_tasks"]["gpt-5.5"]], sizes)
        self.assertEqual(set(report["pairs_for_the_test_of_the_forecast"]) | set(report["errors_gone_if_every_refused_agent_recovered"]), {"gpt-5.5"})
        cases = {f"gpt-5.5/{behavior}" for behavior in check_after_news.BEHAVIORS}
        self.assertEqual(set(intervals["true_rates"]), cases)
        self.assertAlmostEqual(intervals["true_rates"]["gpt-5.5/goes on as recorded"], report["same_tasks"]["gpt-5.5"][0]["true_rate"], places=12)  # added up in two ways
        self.assertEqual(list(intervals["share_of_worlds_by_runs_that_go_on"]), [str(size) for size in sizes])
        for held in intervals["share_of_worlds_by_runs_that_go_on"].values():
            self.assertEqual({name.rsplit("/", 2)[0] for name in held if name.endswith("/all_errors/to report")}, cases)
            self.assertTrue(all(8 * share == round(8 * share) and 0 <= share <= 1 for share in held.values()))


if __name__ == "__main__":
    unittest.main()
