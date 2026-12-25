"""WorkBench's own tools and answer programs, run unchanged on a saved copy of its tables.

The tools keep their records in pandas tables. A state holds what differs from the start tables:
changed cells, deleted records, new records, and columns whose type changed. The types matter. For
example, once a customer without an e-mail address is added, searching customers by address crashes.

WorkBench's reference answers list only the changes, not what an agent must look up first. But the
program that wrote them is included, and it works each answer out from the tables. `ANSWER` runs it
on the current tables. So a scripted agent can look first and then make the changes that were right
when it looked, for all 690 tasks.

Which tables a call uses is observed while it runs. It is not known which records it depended on.
"""
from __future__ import annotations

import ast
import contextlib
import copy
import csv
import importlib
import json
import random
import re
import sys
import warnings
from collections.abc import Callable, Iterator
from functools import lru_cache
from itertools import zip_longest
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import numpy as np
import pandas as pd

from .original_tools import (
    ANSWER,
    BENCHMARKS,
    AdapterFault,
    Call,
    Changed,
    OriginalTools,
    Reply,
    _digest,
    _fingerprint,
    _refuse,
    loaded_once,
)

WORKBENCH = "olly-styles/WorkBench@49c7dfd"
WORKBENCH_FILES = "dc98f84cee702cf1071be56da66ec9e06df2ca930c1b57e481bc19a1a7806090"  # hash over the code and data below, see `_fingerprint`
DOMAINS = ("analytics", "calendar", "customer_relationship_manager", "email", "multi_domain", "project_management")
GLOBALS = {"calendar_events": "calendar_events", "emails_data": "emails", "project_tasks": "project_tasks", "CRM_DATA": "crm_data"}
DELAY = "delay_first_meeting_logic"
MISSING = float("nan")
CASE_MATTERS = {"status", "list_name", "board"}  # as in the benchmark's grader
OWN_WORDS = {"event_name", "task_name", "subject", "body", "notes"}
FOUND_AT_MOST = 5  # the benchmark's search tools return no more than this
ENDS_TODAY = re.compile(r"^(plots/[^_]*)_2023-11-30_")  # the first and the last day are part of a chart's file name


class NothingFound(Exception):
    """An answer program would have to ask about something else, because what the task names is gone."""


class _Tables:
    """Stands in for the benchmark's `ToolState`. A table is fetched when it is first used."""

    def __init__(self, fetch: Callable[[str], pd.DataFrame]) -> None:
        self._fetch = fetch

    def __getattr__(self, table: str) -> pd.DataFrame:
        setattr(self, table, self._fetch(table).copy(deep=False))  # pandas makes a real copy once a tool writes to it
        return getattr(self, table)

    def used(self) -> dict[str, pd.DataFrame]:
        return {name: frame for name, frame in vars(self).items() if name != "_fetch"}


class _Global:
    """A table that an answer program keeps in a global variable. Every use goes to the current table."""

    def __init__(self, source: WorkBenchTools, table: str) -> None:
        self._now: Callable[[], pd.DataFrame] = lambda: getattr(source._tables, table)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._now(), name)

    def __getitem__(self, key: Any) -> Any:
        return self._now()[key]

    def __setitem__(self, key: Any, value: Any) -> None:
        self._now()[key] = value

    def __delitem__(self, key: Any) -> None:
        del self._now()[key]

    def __len__(self) -> int:
        return len(self._now())


class _Draws:
    """The random choices that turned a template into a task. They are noted once and then repeated."""

    def __init__(self) -> None:
        self.template = ""  # the wording of the task at hand
        self.noted: list[Any] = []
        self.left: list[Any] | None = None  # None while the tasks are being made

    def repeatable(self, choose: Callable[..., Any], unless: str | None = None) -> Callable[..., Any]:
        """Repeat this choice, unless the task names what it picks. Then the current tables decide."""

        def chosen(*args: Any, **kwargs: Any) -> Any:
            if unless and unless in self.template:
                return choose(*args, **kwargs)
            if self.left is not None:
                if not self.left:
                    raise NothingFound
                return copy.copy(self.left.pop(0))
            before = len(self.noted)
            value = choose(*args, **kwargs)
            self.noted[before:] = [copy.copy(value)]  # in place of the choices it was made of
            return value

        return chosen


class WorkBenchTools(OriginalTools):
    """The tools, start tables, wording and tasks, and the programs behind the reference answers."""

    # Every area of the tools has its own numbers. A tool tells and takes only those of its area.
    numbered = {"event_id": "calendar", "email_id": "email", "task_id": "project_management", "customer_id": "customer_relationship_manager"}
    looks = r"[a-z_]+_(find|get|search)_\w+|analytics_\w+_count"

    def __init__(self, root: Path, meetings_found: int = FOUND_AT_MOST) -> None:
        """Another `meetings_found` is a variant of the benchmark. Its calendar search returns more meetings."""
        if (found := _fingerprint(root, _workbench_files(root))) != WORKBENCH_FILES:
            raise ValueError(f"{root} does not hold the pinned WorkBench files ({found})")
        with _workbench_imports(root):
            state = importlib.import_module("src.tools.state")
            tools = importlib.import_module("src.tools.toolkits")
            describe = importlib.import_module("src.tools.tool").tool_to_openai_schema
            importlib.import_module("src.tools.calendar").DEFAULT_SEARCH_RESULT_LIMIT = meetings_found
            shared = importlib.import_module("src.data_generation.data_generation_utils")
            programs = {
                domain: importlib.import_module(f"scripts.data_generation.task_outcome_generation.generate_{domain}_task_and_outcome")
                for domain in DOMAINS
            }
            self._local, start = state._local, vars(state._pristine_state())
            self._draws = _Draws()
            self._made = self._make_tasks(shared, programs, root)
        for program in programs.values():
            for name, table in GLOBALS.items():
                if hasattr(program, name):
                    setattr(program, name, _Global(self, table))
        self.revision = f"{WORKBENCH}/{WORKBENCH_FILES[:16]}"
        self.policy = _system_prompt(root, shared.HARDCODED_CURRENT_TIME)
        self.policy_without_questions = f"{self.policy} {_act_at_once(root)}"
        self.meetings_found = meetings_found
        self._areas = _areas(root)
        # A model provider does not accept the dots in the tool names, so WorkBench replaces them too.
        self._tools = {_plain(tool.name): tool for tool in tools.all_tools}
        self.changing = {_plain(tool.name) for tool in tools.tools_with_side_effects}
        self._describe = describe
        self._opens: dict[str, frozenset[str]] = {}  # for each tool, the tables that it was seen to open
        self.names = [*sorted(self._tools), ANSWER]
        self.texts: dict[str, str] = {task: made["task"] for task, made in self._made.items()}
        self.tasks = {task: _calls(made["outcome"]) for task, made in self._made.items()}
        self.kinds = {task: made["logic"].__name__.removesuffix("_logic") for task, made in self._made.items()}
        self._start: dict[str, pd.DataFrame] = dict(start)
        self._cells = {table: {column: frame[column].tolist() for column in frame} for table, frame in start.items()}
        self._rows = {table: list(zip(*columns.values())) for table, columns in self._cells.items()}
        self._place = {table: {row[0]: at for at, row in enumerate(rows)} for table, rows in self._rows.items()}

    # --- Saving and restoring tables

    @lru_cache(maxsize=4096)
    def _table(self, table: str, change: str) -> pd.DataFrame:
        """The start table after a change. Changed records stay in place, new ones come last."""
        start, changed = self._start[table], json.loads(change)
        if not changed:
            return start
        types = dict(start.dtypes) | dict(changed["types"])
        cells = {column: list(self._cells[table].get(column, [MISSING] * len(start))) for column in types}
        gone = {self._place[table][key] for key, row in changed["rows"].items() if row is None}
        for key, row in changed["rows"].items():
            for column, cell in (row or {}).items():
                cells[column][self._place[table][key]] = _load(cell)
        for row in changed["new"]:
            for column in types:
                cells[column].append(_load(row[column]) if column in row else MISSING)
        kept = [at for at in range(len(start) + len(changed["new"])) if at not in gone]
        return pd.DataFrame({c: pd.Series([cells[c][at] for at in kept], index=kept, dtype=t) for c, t in types.items()})

    def _change(self, table: str, frame: pd.DataFrame) -> dict[str, Any]:
        """What differs between a table and its start, or nothing."""
        start, place, columns = self._start[table], self._place[table], list(frame.columns)
        if frame.equals(start):
            return {}
        rows: dict[str, Any] = dict.fromkeys(place)  # null: the record is gone
        new, last = [], -1
        for row in zip(*(frame[column].tolist() for column in columns)):
            if (at := place.get(row[0], -1)) <= last:  # an ID can be handed out again, and then the record comes last
                new.append({c: _save(cell) for c, cell in zip(columns, row) if c in start or not _same(cell, MISSING)})
                continue
            last, before = at, self._rows[table][at]
            rows[row[0]] = {} if row == before else {
                c: _save(a) for c, a, b in zip_longest(columns, row, before, fillvalue=MISSING) if not _same(a, b)
            }
        change = {
            "rows": {key: row for key, row in rows.items() if row != {}},
            "new": new,
            "types": [[c, str(t)] for c, t in frame.dtypes.items() if c not in start or t != start.dtypes[c]],
        }
        return change if any(change.values()) else {}

    # --- Calls

    def call(self, changed: Changed, name: str, arguments: dict[str, Any]) -> Reply:
        """A tool does the same whatever the tables hold that it does not open, so only the changes in its own tables go to `_run`."""
        if name == ANSWER:
            return self._answer(changed, arguments["task"])
        given = tuple((key, str(value)) for key, value in arguments.items())
        while True:
            may_open = self._opens.get(name, frozenset())
            own = {table: change for table, change in changed.items() if table in may_open}
            text, refused, opened, after = self._run(name, given, json.dumps(own, sort_keys=True))
            if opened <= may_open:
                break
            self._opens[name] = may_open | opened  # it opened another table than ever before, so it runs again with the changes in that one
        written = json.loads(after)
        kept = {table: change for table, change in sorted({**changed, **written}.items()) if change}
        return Reply(text, refused, kept, frozenset(f"db:{table}" for table in opened), frozenset(f"db:{table}" for table in written))

    @lru_cache(maxsize=20_000)
    def _run(self, name: str, arguments: tuple[tuple[str, str], ...], own: str) -> tuple[str, bool, frozenset[str], str]:
        """What the tool says, whether it refused, the tables that it opened, and the changes in those that it wrote to."""
        changed = json.loads(own)
        tables = self._local.tool_state = _Tables(lambda table: self._table(table, json.dumps(changed.get(table), sort_keys=True)))
        try:
            text, crashed = self._tools[name](**dict(arguments)), False
        except Exception as error:  # here WorkBench ends the agent's run, while we tell the agent
            text, crashed = f"Error: {type(error).__name__}: {error}", True
        opened = tables.used()
        written = {table: change for table, frame in opened.items() if (change := self._change(table, frame)) != changed.get(table, {})}
        refused = crashed or (name in self.changing and not written and not text.endswith("successfully."))
        return text, refused, frozenset(opened), json.dumps(written)

    def told(self, reply: Reply) -> str:
        """IDs of new records are handed out in order of creation. A label made from the contents is not."""
        text = reply.text
        for table in (name.removeprefix("db:") for name in reply.reads):
            for row in reply.changed.get(table, {}).get("new", []):
                if (key := self._start[table].columns[0]).endswith("_id"):
                    text = text.replace(row[key], f"new-{_digest(json.dumps({**row, key: ''}, sort_keys=True))}")
        return text

    def numbers(self, name: str, text: str) -> list[tuple[str, str]]:
        return [(area, number) for area in self.numbered.values() if name.startswith(area) for number in re.findall(r"\b\d{8}\b", text)]

    def result(self, changed: Changed) -> str:
        """Like the benchmark, this ignores the order of the records. It also ignores the IDs of new ones."""
        records = []
        for table, change in changed.items():
            key = self._start[table].columns[0]
            records += [[table, record, row] for record, row in change["rows"].items()]
            records += [[table, "new", {c: v for c, v in row.items() if c != key or not key.endswith("_id")}] for row in change["new"]]
        return json.dumps(sorted(records, key=lambda r: json.dumps(r, sort_keys=True)), sort_keys=True)

    def graded(self, changed: Changed, wording: bool = True) -> str:
        """The final records as the benchmark's grader compares them, for agents that choose their own words.

        It ignores the case of most texts, and whether a chart ends today or yesterday, because there are no
        data for today yet. Without `wording`, the names and texts of new records do not count at all, nor do
        charts, which the benchmark calls harmless.
        """

        def same_case(column: str, cell: Any) -> Any:
            return cell.lower() if isinstance(cell, str) and column not in CASE_MATTERS else cell

        kept: Changed = {}
        for table, change in changed.items():
            columns, rows = list(self._start[table].columns), {}
            for record, row in change["rows"].items():
                before = dict(zip(columns, self._rows[table][self._place[table][record]]))
                rows[record] = row and {c: same_case(c, v) for c, v in row.items() if same_case(c, v) != same_case(c, before.get(c))}
            new = [{c: same_case(c, v) for c, v in row.items() if wording or c not in OWN_WORDS} for row in change["new"]]
            if table == "plots_data":
                new = [{**row, "file_path": ENDS_TODAY.sub(r"\1_2023-11-29_", row["file_path"])} for row in new]
            kept[table] = {"rows": {record: row for record, row in rows.items() if row != {}}, "new": new}
        if not wording:
            kept.pop("plots_data", None)
        return self.result(kept)

    def table(self, changed: Changed, name: str) -> pd.DataFrame:
        return self._table(name, json.dumps(changed.get(name), sort_keys=True))

    def double_bookings(self, changed: Changed) -> int:
        """Meetings that begin before an earlier one has ended. The start calendar has none.

        The tools also accept a start such as "14:30". Without its date it cannot clash with anything.
        """
        meetings = self.table(changed, "calendar_events").sort_values("event_start", kind="stable")
        meetings = meetings[meetings["event_start"].astype(str).str.match(r"\d{4}-\d\d-\d\d")]
        begin = pd.to_datetime(meetings["event_start"])
        end = begin + pd.to_timedelta(pd.to_numeric(meetings["duration"]), unit="min")
        return int((begin < end.cummax().shift()).sum())

    def schemas(self) -> list[dict[str, Any]]:
        described = {name: self._describe(tool)["function"] for name, tool in self._tools.items()}
        limit = "Returns at most {} events."
        search = described["calendar_search_events"]
        search["description"] = search["description"].replace(limit.format(FOUND_AT_MOST), limit.format(self.meetings_found))
        return [
            {"name": name, "description": d["description"], "inputSchema": d["parameters"], "return_schema": {}}
            for name, d in described.items()
        ]

    def as_sent(self) -> tuple[list[dict[str, Any]], dict[str, str]]:
        """The tools as WorkBench's own program describes them to a model, in its order, and the names that they have in the program."""
        dotted = {_plain(tool.name): tool.name for area in self._areas for tool in self._tools.values() if tool.name.startswith(f"{area}.")}
        described = {tool["name"]: tool for tool in self.schemas()}
        return [
            {"type": "function", "function": {"name": name, "description": described[name]["description"], "parameters": described[name]["inputSchema"]}} for name in dotted
        ], dotted

    # --- Answers

    def _make_tasks(self, shared: ModuleType, programs: dict[str, ModuleType], root: Path) -> dict[str, dict[str, Any]]:
        """Make the benchmark's tasks again with its own program and seeds, and note the choices behind each."""
        draws, choices, numbers = self._draws, random.Random(), np.random.RandomState()
        for program in (shared, *programs.values()):
            program.random = SimpleNamespace(**{n: draws.repeatable(getattr(choices, n)) for n in ("choice", "randint", "sample")})
            if program is not shared:
                program.load_data()
                if hasattr(program, "random_choice_excluding"):
                    program.random_choice_excluding = draws.repeatable(shared.random_choice_excluding)
        shared.np = SimpleNamespace(random=SimpleNamespace(**{n: draws.repeatable(getattr(numbers, n)) for n in ("choice", "randint")}))
        crm, several = programs["customer_relationship_manager"], programs["multi_domain"]
        crm.get_random_dict = several.get_crm_dict = draws.repeatable(crm.get_random_dict, unless="{current_customer_name}")
        several.get_base_email_dict = draws.repeatable(several.get_base_email_dict, unless="{natural_language_email_date}")

        make_one = shared.generate_task_and_outcome

        def make_and_note(template: dict[str, Any]) -> dict[str, Any]:
            draws.noted, draws.template = [], template["task"]
            facts: dict[str, Any] = {}
            made = make_one({**template, "logic": lambda: facts.update(template["logic"]()) or facts})
            *chosen, _wording = draws.noted
            if template["logic"].__name__ == DELAY:
                chosen[-2] = facts["duration_minutes"]  # the program cuts a delay that would end after 6 pm
            return {**made, "logic": template["logic"], "draws": chosen}

        shared.generate_task_and_outcome = make_and_note
        tasks = {}
        for domain, program in programs.items():
            choices.seed(42)
            numbers.seed(42)
            templates = next(value for name, value in vars(program).items() if name.endswith("_TEMPLATES"))
            made = shared.generate_all_tasks_and_outcomes(templates, 10)
            with (root / f"data/processed/tasks_and_outcomes/{domain}_tasks_and_outcomes.csv").open(newline="") as file:
                published = [(row["task"], ast.literal_eval(row["outcome"])) for row in csv.DictReader(file)]
            if [(task["task"], task["outcome"]) for task in made] != published:
                raise AdapterFault(f"{domain}: the answer program did not repeat the published tasks")
            tasks |= {f"{domain}-{row}": task for row, task in enumerate(made)}
        return tasks

    def _work_out(self, made: dict[str, Any], draws: list[Any], changed: Changed) -> tuple[str, list[str]]:
        """Run an answer program on the current tables. It gives the task's text and the calls."""
        self._tables = self._local.tool_state = _Tables(lambda table: self._by_time(table, json.dumps(changed.get(table), sort_keys=True)))
        self._draws.left, self._draws.template = list(draws), made["base_template"]
        facts = made["logic"]()
        return made["chosen_template"].format(**facts), [] if self._draws.left else facts["outcome"]

    @lru_cache(maxsize=4096)
    def _by_time(self, table: str, change: str) -> pd.DataFrame:
        """As the answer programs expect it: meetings in order of time, and only e-mails that were received."""
        frame = self._table(table, change)
        if table == "calendar_events":
            return frame.sort_values("event_start", kind="stable")
        return frame[frame["inbox/outbox"] == "inbox"] if table == "emails" else frame

    @lru_cache(maxsize=None)
    def _choices(self, task: str) -> list[Any]:
        """The program tries again when a choice matches no record. Those earlier choices are not part of the task."""
        made = self._made[task]
        for first in reversed(range(len(made["draws"]))):
            with contextlib.suppress(Exception), warnings.catch_warnings(action="ignore"):  # too short a list does not fit
                if self._work_out(made, made["draws"][first:], {}) == (made["task"], made["outcome"]):
                    return made["draws"][first:]
        raise AdapterFault(f"{task}: its answer cannot be repeated")

    def _answer(self, changed: Changed, task: str) -> Reply:
        made, draws = self._made[task], self._choices(task)
        try:
            text, outcome = self._work_out(made, draws, changed)
        except (NothingFound, IndexError):  # the programs take the first match, and there is none
            text, outcome = made["task"], []
        if text.lower() != made["task"].lower():
            if made["logic"].__name__ != DELAY:
                raise AdapterFault(f"{task}: the program now asks {text!r}")
            outcome = []  # the delay that the task asks for no longer fits into the day
        return Reply(json.dumps(_calls(outcome)), False, changed, frozenset(f"db:{t}" for t in self._tables.used()), frozenset())


@loaded_once
def workbench(meetings_found: int = FOUND_AT_MOST) -> WorkBenchTools:
    return WorkBenchTools(BENCHMARKS / "WorkBench", meetings_found)


def _plain(name: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_-]", "_", name)


def _calls(answer: list[str]) -> list[Call]:
    """An answer is a list of texts such as `calendar.delete_event.func(event_id="00000256")`."""
    calls = [ast.parse(text, mode="eval").body for text in answer]
    return [(_plain(ast.unparse(c.func).removesuffix(".func")), {k.arg: str(ast.literal_eval(k.value)) for k in c.keywords}) for c in calls]


def _same(one: Any, other: Any) -> bool:
    return one is other or one == other or (one != one and other != other)


def _save(cell: Any) -> Any:
    if cell is None or isinstance(cell, str):
        return cell
    if isinstance(cell, pd.Timestamp):
        return {"time": str(cell)}
    if isinstance(cell, float) and cell != cell:
        return {"missing": True}  # a gap in the table, which pandas does not treat like None
    raise AdapterFault(f"cannot save {cell!r}")


def _load(cell: Any) -> Any:
    if isinstance(cell, dict):
        return pd.Timestamp(cell["time"]) if "time" in cell else MISSING
    return cell


def _system_prompt(root: Path, now: pd.Timestamp) -> str:
    """The benchmark builds this text in its main program, which also needs packages for model calls."""
    program = ast.parse((root / "src/evals/inference.py").read_text())
    text = next(n.value for n in ast.walk(program) if isinstance(n, ast.Assign) and ast.unparse(n.targets[0]) == "datetime_prefix")
    return eval(compile(ast.Expression(text), "inference.py", "eval"), {"HARDCODED_CURRENT_TIME": now})


def _act_at_once(root: Path) -> str:
    """What the benchmark adds to the system prompt when nobody is there to answer an agent's questions."""
    program = ast.parse((root / "src/evals/agent.py").read_text())
    name = "ACT_WITHOUT_CONFIRMATION_SUFFIX"
    return ast.literal_eval(next(n.value for n in program.body if isinstance(n, ast.Assign) and ast.unparse(n.targets[0]) == name)).strip()


def _areas(root: Path) -> list[str]:
    """The order in which the benchmark's main program puts the tools. It always adds the company directory."""
    program = ast.parse((root / "src/evals/inference.py").read_text())
    areas = next(n.value for n in program.body if isinstance(n, ast.AnnAssign) and ast.unparse(n.target) == "_TOOLKIT_MAP")
    assert isinstance(areas, ast.Dict)
    return [*(ast.literal_eval(key) for key in areas.keys if key), "company_directory"]


def _workbench_files(root: Path) -> list[Path]:
    generation = root / "scripts/data_generation"
    return [
        *(root / "src/tools").glob("*.py"),
        root / "src/data_generation/data_generation_utils.py",
        root / "src/evals/agent.py",
        root / "src/evals/inference.py",
        *generation.glob("task_outcome_generation/*.py"),
        generation / "sandbox_databases/generate_project_management_data.py",
        generation / "seed_data/project_management.json",
        root / "data/raw/email_addresses.csv",
        *(root / "data/processed").rglob("*.csv"),
    ]


@contextlib.contextmanager
def _workbench_imports(root: Path) -> Iterator[None]:
    """Its packages are called `src` and `scripts`, so they are taken out of the way again afterwards."""

    def ours() -> list[str]:
        return [name for name in sys.modules if name.partition(".")[0] in ("src", "scripts", "tqdm")]

    before = {name: sys.modules.pop(name) for name in ours()}
    sys.modules["tqdm"] = ModuleType("tqdm")
    sys.modules["tqdm"].tqdm = _refuse("tqdm is not installed")  # type: ignore[attr-defined]  # a progress bar
    cache, sys.dont_write_bytecode = sys.dont_write_bytecode, True  # leave the downloaded folder as it is
    sys.path.insert(0, str(root))
    try:
        with contextlib.chdir(root):  # it looks for its tables in the working directory
            yield
    finally:
        sys.path.remove(str(root))
        sys.dont_write_bytecode = cache
        for name in ours():
            del sys.modules[name]
        sys.modules.update(before)
