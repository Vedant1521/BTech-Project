"""Is the forecast right for agents that really run at the same time? (L2, rules 7, 8, 12, 20, 21 and 23 of docs/order-study-rules-draft.md)

Two more stages of scripts/run_order_study.py, after `forecast`:

    choose      picks the pairs with the highest forecast, and some others next to them. No model is asked
    together    ten sessions, each on a machine of its own. Each one runs the tasks alone in fresh reply sets, saves what
                these runs foretell, and only then lets both agents of a pair work at the same time, again and again

The forecast takes what an agent did alone together with how long it took there, and nothing from an overlapping run.
together.jsonl holds the hash of every saved forecast before the first run of its session, and the program starts no
such run without it. At the end, the forecasts are worked out once more and have to be the same.

In an overlapping run each agent has its own thread. Both start at once, every request is new, and a tool acts when
its call arrives. The program writes down who acted when. With these times and the stored replies, each run is
followed once more afterwards, and has to come out the same.

Only errors without news count, because only those are foretold. In a run without news, both agents did what they
do alone, so the run itself shows whether each did its task right. If one did not, the run counts as no error. The
forecast treats its runs alone in the same way.

The pairs next to those of L2 (rule 20) come from four groups, and they are no part of its test. They need no fresh runs
alone. For three groups no error is foretold, so their runs show what the forecast misses. All four together say whether a
tester who knows nothing of our theory would find as many errors with a simple filter.

At the end of each session, the same agents take real turns (rule 21). Each fresh run alone is used once in either order.
The first agent did its part alone already. The second one goes on from its own run alone, and the model is asked only if
it is told something new. How often both tasks end right in turn, compared with the overlapping runs, says how much of the
damage is the overlap's fault.
"""
from __future__ import annotations

import hashlib
import json
import math
import random
import sys
import threading
import time
from bisect import bisect_right
from collections import Counter, defaultdict
from collections.abc import Callable
from functools import lru_cache, partial
from itertools import accumulate, combinations
from pathlib import Path
from statistics import fmean, stdev
from typing import TYPE_CHECKING, Any, NamedTuple

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from live_agents.files import in_parts, write_whole
from live_agents.k1 import NotRecorded
from live_agents.task_agent import OneReplyPerSet
from measure_original_tasks import ONE_AT_A_TIME
from order_study.databases import Database, database
from order_study.measures import chance_by_luck, t_quantile
from study_after_news import HAVE_A_JUDGE, OWN, agents_of, books_twice, foretell, highest_chance, judge_of, right_alone, timing_of
from study_orders import Run, StudyOrders, Timing, Unaware, new_numbers, run_alone, timed_steps
from study_pairs import Stored, Touched, alone_job, replay, share_a_record, touched
from study_repairs import (
    CHOSEN, FILTERS, FORETOLD, LEAST_FORECAST, MARGIN, NOT_TESTED, ONLY_NEWS, RIGHT, SAME_RECORD, TOUCHES, UNKNOWN, WRONG, Drawn, Gaps, ahead, check_left_out, claims, draw_groups, group, plan_of_sessions, same_start,
)
from study_sessions import MadeElsewhere, TimeIsUp
from workflow_specs.original_tools import AdapterFault, Changed

if TYPE_CHECKING:
    from run_order_study import Context

FRESH = 1000  # the numbers of the fresh reply sets begin here
TOGETHER = 10_000  # and those of the overlapping runs here
BEYOND = min(OWN.values())  # from here on they belong to the drawn runs of other stages
TURNS = max(OWN.values()) + 100_000  # and here begin those of the replies after news in a turn
TRIAL = ROOT / "runs/live-trial/candidates.json"
Act = tuple[int, float, bool]  # which agent, when after the start, and whether a new reply of the model came before


# --- Which pairs


def choose(rows: list[dict[str, Any]], kind: Callable[[tuple[str, str]], tuple[str, ...]], number: int, same_kind: int, least: float, rng: random.Random) -> list[dict[str, Any]]:
    """The pairs with the highest forecast. No task twice, and not too many of one kind. Chance decides between equals."""
    chosen: list[dict[str, Any]] = []
    used: set[str] = set()
    kinds: Counter[tuple[str, ...]] = Counter()
    for row in sorted(rng.sample(rows, len(rows)), key=lambda row: -row["error"]):
        pair = (row["tasks"][0], row["tasks"][1])
        if len(chosen) == number or row["error"] < least:
            break
        if not used & set(pair) and kinds[kind(pair)] < same_kind:
            chosen.append({"database": row["database"], "tasks": list(pair), "kind": list(kind(pair)), "first_forecast": row["error"]})
            used |= set(pair)
            kinds[kind(pair)] += 1
    return chosen


def with_their_groups(source: Database, records: dict[str, Touched], forecast: dict[tuple[str, str], dict[str, Any]], chosen: set[tuple[str, str]]) -> list[dict[str, Any]]:
    """Rule 20: all pairs in which the agents have anything to do with each other, and what the runs alone say about them.

    `records` are those that an agent touches alone. Single records count, and not the tables in the logs of the tools:
    those of WorkBench only name whole tables, and then most pairs with a common one have nothing in common.
    """
    found = []
    for pair in combinations(records, 2):
        one, other = (records[task] for task in pair)
        said = forecast.get(pair, {"error": 0.0, "news": 0.0})
        row = {"tasks": list(pair), CHOSEN: pair in chosen, FORETOLD: said["error"] > 0, SAME_RECORD: bool(one.changed & other.changed), TOUCHES: share_a_record(one, other), ONLY_NEWS: said["news"] > 0}
        if frozenset(pair) not in source.same_job and any(value is True for value in row.values()):
            found.append(row)
    return found


def sets_of(row: dict[str, Any], session: int) -> tuple[int, ...]:
    """The fresh reply sets of a pair in this session. The pairs next to L2 have none."""
    each = row.get("fresh_sets_in_each_session", [0] * (session + 1))
    return tuple(range(FRESH + sum(each[:session]), FRESH + sum(each[: session + 1])))


def in_turn_of(row: dict[str, Any], session: int) -> tuple[int, ...]:
    """Those of them that also take turns. If the hours are not enough, it is every second one."""
    return tuple(reply_set for reply_set in sets_of(row, session) if (reply_set - FRESH) % row["turns_of_every"] == 0)


def runs_of(row: dict[str, Any], session: int) -> range:
    """The numbers of a pair's overlapping runs in this session.

    Two pairs next to L2 may have a task in common. So no two pairs of a database use the same numbers, unless they
    have no common task. Otherwise the stored reply of one pair would come back at once in the other one's run.
    """
    first, each = row["first_run"], row["runs_in_each_session"]
    return range(first + sum(each[:session]), first + sum(each[: session + 1]))


def session_of(row: dict[str, Any], number: int) -> int:
    """In which session this run of a pair has its place."""
    return bisect_right([*accumulate(row["runs_in_each_session"])], number - row["first_run"])


def name_of(row: dict[str, Any], number: int) -> str:
    return f"{row['database']}/{'/'.join(row['tasks'])}/{number}"


def spread(numbers: list[range]) -> list[tuple[int, int]]:
    """Which pair overlaps when in a session, and the number of the run. `numbers` are those of each pair.

    Pairs with equally many runs take turns, and each such group is spread over the whole session. So pairs with one
    run do not all come at the same time.
    """
    order = []
    for each in {len(some) for some in numbers} - {0}:
        alike = [pair for pair, some in enumerate(numbers) if len(some) == each]
        order += [((place + (turn + 0.5) / len(alike)) / each, pair, numbers[pair][place]) for turn, pair in enumerate(alike) for place in range(each)]
    return [(pair, number) for _when, pair, number in sorted(order)]


def tasks_of_the_trial() -> set[tuple[str, str]]:
    """Rule 7: the live trial has shown us how pairs with these tasks end."""
    return {("workbench", task) for task in json.loads(TRIAL.read_text(encoding="utf-8"))["public_runs"]}


def stage_choose(at: Context) -> dict[str, Any]:
    study, forecast, seen, runs = at.study, at.read("forecast"), tasks_of_the_trial(), right_alone(at)
    left_out = check_left_out(at.left_out)
    if RunLog(at.out / "together.jsonl").sessions and at.read("choose")["left_out"] != at.left_out:
        raise SystemExit("Agents of question L2 have overlapped already, so nothing of it can be left out any more")
    found: dict[str, Any] = {"gate": {}, "groups": {}, "kept_by_a_filter": {}, "left_out": at.left_out, "pairs": [], "pairs_beside": []}
    for name in (name for name in at.names if database(name).benchmark in HAVE_A_JUDGE):
        source, rows = database(name), {tuple(row["tasks"]): row for row in forecast["pairs"] if row["database"] == name}
        chosen = choose([*rows.values()], source.kind, study.live_pairs, study.same_kind, study.least_forecast, random.Random(f"{study.seed}/choose/{name}"))
        found["gate"][name] = "passed" if len(chosen) >= study.fewest_live_pairs else f"not passed: only {len(chosen)} pairs, and {study.fewest_live_pairs} are needed"
        if 5 in left_out:
            found["gate"][name] = "left out, because the hours were not enough"
        records = {task: touched(source, runs[name, task]) for task in source.tasks if any(runs[name, task])}
        every = with_their_groups(source, records, rows, {tuple(row["tasks"]) for row in chosen})
        drawn = draw_groups(every, 0 if 3 in left_out else study.pairs_of_each_group, random.Random(f"{study.seed}/beside/{name}"))
        found["groups"][name] = {which: size for which, (size, _some) in drawn.items()}
        found["kept_by_a_filter"][name] = {which: sum(row[which] for row in every) for which in FILTERS}
        beside = [every[n] for which, (_size, some) in drawn.items() if which != CHOSEN for n in some]
        beside = random.Random(f"{study.seed}/order/{name}").sample(beside, len(beside))  # so that the groups take turns
        plan = plan_of_sessions(max(1, len(chosen)), max(1, len(beside)), study.sessions, study.live_runs, study.fresh_runs_alone // 2, study.runs_beside)
        if found["gate"][name] == "passed" and not all(number for session in plan for each in (session.together, session.alone) for number in each):
            raise SystemExit(f"{name}: {len(chosen)} pairs in {study.sessions} sessions are too many for {study.live_runs} overlapping runs and {study.fresh_runs_alone} runs alone. Each pair needs some of both in every session")
        of = {tuple(row["tasks"]): row for row in every}

        def about(pair: tuple[str, str], each: list[int], first_run: int = 0, name: str = name, rows: dict[Any, Any] = rows, of: dict[Any, Any] = of) -> dict[str, Any]:
            said = rows.get(pair, {"error": 0.0, "news": 0.0})
            return {
                "database": name, "tasks": list(pair), "group": group(of[pair]), **{which: of[pair][which] for which in FILTERS}, "first_forecast": said["error"], "first_forecast_of_news": said["news"],
                "first_forecast_with_general_times": said.get("beside", {}).get("general_times", said)["error"],  # published runs have no other times
                "in_the_trial": any((name, task) in seen for task in pair), "runs": sum(each), "runs_in_each_session": each, "first_run": first_run,
            }

        for place, row in enumerate(chosen):
            fresh = [session.alone[place] for session in plan]
            found["pairs"].append({**row, **about(tuple(row["tasks"]), [session.together[place] for session in plan]), "fresh_sets": sum(fresh), "fresh_sets_in_each_session": fresh, "turns_of_every": 2 if 2 in left_out else 1})
        first_run = max((row["runs"] for row in found["pairs"] if row["database"] == name), default=0)
        for place, row in enumerate(beside):
            pair = tuple(row["tasks"])
            found["pairs_beside"].append({**about(pair, [session.beside[place] for session in plan], first_run), "kind": list(source.kind(pair))})
            first_run = runs_of(found["pairs_beside"][-1], study.sessions).stop
    return found


# --- Two agents at the same time


class Stopped(Exception):
    """The other agent could not go on."""


def run_together(source: Database, model: OneReplyPerSet, tasks: tuple[str, str], reply_set: int) -> list[Act]:
    """Both agents start at once. A tool acts as soon as its call arrives, but never two at a time."""
    agents = [source.agent(model, task, reply_set) for task in tasks]
    records: list[Changed] = [{}]
    acts: list[Act] = []
    failed: list[BaseException] = []
    ready, at_the_tools, begin = threading.Barrier(2), threading.Lock(), [0.0, 0.0]

    def work(number: int) -> None:
        told: list[str] = []
        try:
            ready.wait()
            begin[number] = time.monotonic()
            while (step := agents[number].step(told)).call:
                with at_the_tools:
                    if failed:
                        raise Stopped
                    with ONE_AT_A_TIME:
                        reply = source.tools.call(records[-1], *step.call)
                    records.append(reply.changed)
                    acts.append((number, time.monotonic(), step.thinks))
                told.append(reply.text)
        except BaseException as problem:
            failed.append(problem)

    threads = [threading.Thread(target=work, args=(number,)) for number in (0, 1)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    if failed:
        raise failed[0]
    return [(agent, moment - min(begin), thinks) for agent, moment, thinks in acts]


class RunLog:
    """One line when a run starts and one when it ends. A run that was cut off starts anew, with new requests.

    A session has a line of its own with the hash of its forecast. No run of the session can come before this line.
    Sessions that a teammate made have their own log, in their own folder. It is read, too, but nothing is written there.
    """

    def __init__(self, path: Path) -> None:
        self.path, self._lock = path, threading.Lock()
        self.starts: Counter[str] = Counter()
        self.done: dict[str, dict[str, Any]] = {}
        self.sessions: dict[int, dict[str, Any]] = {}
        self.made_in: dict[int, Path] = {}  # the folder of each session
        for log in (path, *in_parts(path)):
            text = log.read_text(encoding="utf-8") if log.exists() else ""
            if text and not text.endswith("\n"):
                raise ValueError(f"{log} ends in a partial line. Check it, then remove that line by hand.")
            for line in text.splitlines():
                self._take(json.loads(line), log.parent)

    def _take(self, entry: dict[str, Any], folder: Path) -> None:
        if "forecast_sha256" in entry:
            if entry["session"] in self.sessions:
                raise ValueError(f"{folder}: session {entry['session']} has two forecasts")
            self.sessions[entry["session"]], self.made_in[entry["session"]] = entry, folder
        elif entry.get("session", None) not in (None, *self.sessions):
            raise ValueError(f"{self.path}: {entry['run']} has no saved forecast before it")
        elif "acts" in entry:
            self.done[entry["run"]] = entry
        else:
            self.starts[entry["run"]] += 1

    def add(self, entry: dict[str, Any]) -> None:
        with self._lock:
            self._take(entry, self.path.parent)  # first, because it refuses what must not be written
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as out:
                out.write(json.dumps(entry, sort_keys=True) + "\n")

    def follow(self, source: Database, model: OneReplyPerSet, tasks: tuple[str, str], number: int, session: int | None = None) -> None:
        name = f"{source.name}/{'/'.join(tasks)}/{number}"
        if name in self.done:
            return
        attempt = self.starts[name]
        if attempt >= 100:
            raise RuntimeError(f"{name} was cut off 100 times")
        reply_set = TOGETHER + 100 * number + attempt  # so no stored reply of a run that was cut off is used
        if reply_set >= BEYOND:
            raise RuntimeError(f"{name}: there are no numbers for so many runs")
        self.add({"run": name} if session is None else {"run": name, "session": session})
        self.add({"run": name, "reply_set": reply_set, "acts": run_together(source, model, tasks, reply_set)})


# --- What the runs alone of one session foretell


class SessionJob(NamedTuple):
    stored: Stored
    database: str
    tasks: tuple[str, str]
    sets: tuple[int, ...]  # the fresh ones of this session
    seed: str
    general: int  # so many general timings, to compare with


def foretell_pair(job: SessionJob) -> dict[str, Any] | None:
    """What the runs alone of this session say about one pair. Nothing if a reply is missing."""
    source, judge, twice = database(job.database), *(lru_cache(partial(what, database(job.database), job.tasks)) for what in (judge_of, books_twice))
    alone = [[alone_job((job.stored, job.database, task, reply_set)) for reply_set in job.sets] for task in job.tasks]
    if any(one is None for some in alone for one in some):
        return None
    right = [[bool(one and source.done(task, one.said, one.calls, one.changed)) for one in some] for task, some in zip(job.tasks, alone)]
    timings = [timing_of(job.seed, source, job.tasks, number) for number in (None, *range(job.general))]  # first both as long as they really took
    found: Counter[str] = Counter()
    for one, one_right in zip(alone[0], right[0]):
        for other, other_right in zip(alone[1], right[1]):
            assert one and other
            said = foretell(source, one, other, timings, judge, twice=twice)
            found["news"] += 0 in said.news
            found["double booking"] += one_right and other_right and 0 in said.double_bookings
            for number in said.in_error if one_right and other_right else ():
                found["general error" if number else "error"] += 1
    ways = len(job.sets) ** 2
    return {
        "database": job.database, "tasks": list(job.tasks), "right_alone": [sum(some) for some in right], "share_in_which_both_do_their_task": math.prod(map(sum, right)) / ways,
        "forecast": found["error"] / ways, "forecast_of_double_bookings": found["double booking"] / ways, "forecast_of_news": found["news"] / ways,
        "with_general_times": found["general error"] / (ways * job.general) if job.general else None,
    }


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def check_runs_are_known(at: Context, log: RunLog, pairs: list[dict[str, Any]]) -> None:
    """The replies of a run that the log does not know would come back at once, so nobody would notice that its times are wrong."""
    of: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in pairs:
        for task in row["tasks"]:
            of[row["database"], task].append(row)
    for key, entry in at.model.log.replies.items():
        reply_set = int(key.rsplit("/", 1)[1])
        number, attempt = divmod(reply_set - TOGETHER, 100)
        for row in of[entry.get("workflow", ""), entry.get("agent", "")] if TOGETHER <= reply_set < BEYOND else ():
            if row["first_run"] <= number < row["first_run"] + row["runs"] and attempt >= log.starts[name_of(row, number)]:
                raise SystemExit(f"{at.model.log.path} has replies of the overlapping run {name_of(row, number)}, but {log.path} does not know this run. Bring back the log that belongs to these replies")


def sessions_begun(at: Context, log: RunLog, pairs: list[dict[str, Any]]) -> set[int]:
    """Those of which something is stored."""
    ends = {(row["database"], task): [*accumulate(row["fresh_sets_in_each_session"])] for row in pairs for task in row["tasks"]}
    drawn = ((entry.get("draw", 0) - FRESH, ends.get((entry.get("workflow"), entry.get("agent")))) for entry in at.model.log.replies.values())
    return {*log.sessions, *(bisect_right(some, number) for number, some in drawn if some and 0 <= number < some[-1])}


def machines_of_each_session(at: Context, log: RunLog, every: list[dict[str, Any]]) -> list[list[int]]:
    """On which machines the runs were made that the test compares: those alone and those that overlapped. Another machine has other reply times."""
    where: dict[tuple[str, str, int], set[int]] = defaultdict(set)
    for entry in at.model.log.replies.values():
        if "machine" in entry:
            where[entry["workflow"], entry["agent"], entry["draw"]].add(entry["machine"])
    found: list[set[int]] = [set() for _ in range(at.study.sessions)]
    for row in every:
        names = [(row["database"], task) for task in row["tasks"]]
        for session, machines in enumerate(found):
            runs = [log.done.get(name_of(row, number)) for number in runs_of(row, session)]
            machines |= {machine for name in names for one in [*sets_of(row, session), *(run["reply_set"] for run in runs if run)] for machine in where.get((*name, one), ())}
    return [sorted(machines) for machines in found]


def check_forecast(folder: Path, entry: dict[str, Any]) -> Path:
    """The saved forecast of a session and the replies from before it are still those of its line in the log."""
    path = folder / "forecasts" / f"session-{entry['session'] + 1}.json"
    if not path.exists() or sha256(path.read_bytes()) != entry["forecast_sha256"]:
        raise SystemExit(f"{path} is not the forecast that was saved before the runs of this session")
    with (folder / "replies.jsonl").open("rb") as replies_then:
        if sha256(replies_then.read(entry["replies_bytes"])) != entry["replies_sha256"]:
            raise SystemExit(f"The replies from before session {entry['session'] + 1} are not the same any more")
    return path


def foretell_session(at: Context, log: RunLog, session: int, jobs: list[SessionJob], beside: list[dict[str, Any]]) -> dict[str, Any]:
    """Works out the forecast of a session, or checks the one that was saved. The first time, its hash goes into the log of the runs."""
    with at.pool() as pool:
        rows = list(pool.map(foretell_pair, jobs))
    if None in rows:
        raise SystemExit(f"Session {session + 1}: a run alone misses a reply, so there is no forecast. Run this stage again")
    no_error = [[row["database"], *row["tasks"]] for row in beside if row["group"] != FORETOLD]
    text = json.dumps({"session": session + 1, "sets": [job.sets for job in jobs], "pairs": rows, "no_error_foretold": no_error}, indent=1, sort_keys=True) + "\n"
    if (entry := log.sessions.get(session)) is None:  # no agents of this session have met yet
        write_whole(at.out / "forecasts" / f"session-{session + 1}.json", text)
        replies = at.model.log.path.read_bytes()
        log.add({"session": session, "forecast_sha256": sha256(text.encode()), "replies_bytes": len(replies), "replies_sha256": sha256(replies)})
    else:
        path = check_forecast(log.made_in[session], entry)
        if text != path.read_text(encoding="utf-8"):
            raise AdapterFault(f"{path}: the stored replies now give another forecast")
    return dict(json.loads(text))


# --- The same run once more, from what was stored


class Recorded(Timing):
    """The times of a real run. After its last act, an agent takes as long as in some other act of the same pair."""

    def __init__(self, acts: list[Act], others: list[float], seed: str) -> None:
        super().__init__(seed, 0)
        self._others = others
        self._waits: list[list[tuple[float, bool]]] = [[], []]
        last = [0.0, 0.0]
        for agent, moment, thinks in acts:
            self._waits[agent].append((moment - last[agent], thinks))
            last[agent] = moment

    def reply(self, agent: int, n: int) -> float:
        waits = [seconds for seconds, thinks in self._waits[agent] if thinks]
        return waits[n] if n < len(waits) else self._nth(agent, "reply", n, lambda rng: rng.choice(self._others))

    def tool(self, agent: int, n: int) -> float:
        waits = self._waits[agent]
        return waits[n][0] if n < len(waits) and not waits[n][1] else 0.0


def thinking_times(runs: list[list[Act]]) -> list[float]:
    """How long the agents of one pair took for a reply, over all its runs."""
    found = []
    for acts in runs:
        last = [0.0, 0.0]
        for agent, moment, thinks in acts:
            found += [moment - last[agent]] if thinks else []
            last[agent] = moment
    return found or [0.0]


def until_news(source: Database, orders: StudyOrders, agent: int, acts: list[tuple[str, int]]) -> tuple[Run, bool]:
    """What this agent did in the overlapping run before it was told something new, and whether it ever was. Up to then it did the same as alone.

    Its calls are made again on records that hold only its own changes.
    """
    changed: Changed = {}
    run = Run([], [], [], frozenset(), frozenset(), {}, 0, 0, "", "", [])
    numbers: dict[str, dict[str, str]] = {}
    told: list[str] = []
    for state, who in acts:
        if who != agent:
            continue
        call, move = orders.next_call(agent, json.loads(state)[1 + agent][1]), orders.moves[state][agent]
        assert call
        now = source.tools.call(orders.changed(state), *call)
        mine = source.tools.renumbered(call, numbers)
        reply = source.tools.call(changed, *mine)
        if source.tools.told(reply) != source.tools.told(now):
            return run, True
        numbers = new_numbers(source.tools, call[0], now.text, reply.text, numbers)
        changed = reply.changed
        told.append(now.text)
        run = run._replace(
            calls=[*run.calls, mine], texts=[*run.texts, reply.text], told=[*run.told, source.tools.told(reply)], reads=run.reads | reply.reads, writes=run.writes | reply.writes,
            changed=changed, refused=run.refused + reply.refused, thinks=[*run.thinks, move.thinks],
        )
    step = orders.agents[agent].step(told)
    return run._replace(replies=step.replies, note=step.note, said=orders.agents[agent].last_words[tuple(told)]), False


def how_it_ends(result: str, changed: Changed, judge: Any, twice: Any) -> dict[str, bool]:
    """Are both tasks done in the final records? If not, are two meetings at one time the reason (rule 16)? WorkBench's search hides new meetings, so that happens in turn as well."""
    right = bool(judge and judge(result, [], [], {}))
    return {"ends_right": right, "double_booking": bool(twice and not right and twice(changed))}


def look_at(source: Database, model: OneReplyPerSet, tasks: tuple[str, str], run: dict[str, Any], judge: Any, twice: Any = None) -> dict[str, Any]:
    """One finished run: was somebody told something new, did both do their task right, and is the end an overlap error?"""
    acts: list[Act] = [(agent, moment, thinks) for agent, moment, thinks in run["acts"]]
    orders = StudyOrders(source, tuple(source.agent(model, task, run["reply_set"]) for task in tasks), 0, every_order=False)  # type: ignore[arg-type]
    timing = Recorded(acts, [0.0], "")
    steps = timed_steps(orders, timing)
    if [agent for _state, agent in steps] != [agent for agent, *_more in acts] or [orders.moves[state][agent].thinks for state, agent in steps] != [thinks for *_more, thinks in acts]:
        raise AdapterFault(f"{run['run']} does not come out the same when it is followed again")
    alone = [None if news else run for run, news in (until_news(source, orders, agent, steps) for agent in (0, 1))]
    end = orders.end(steps)
    found = {"news": None in alone, "right": None, "error": False, "requests": orders.replies_used(end), **how_it_ends(orders.ends[end], orders.changed(end), judge, twice)}
    if alone[0] and alone[1]:
        found["right"] = all(source.done(task, one.said, one.calls, one.changed) for task, one in zip(tasks, alone) if one)
        said, again = foretell(source, alone[0], alone[1], [timing], lambda: judge), Unaware(source, alone[0], alone[1], every_order=False)
        if said.news or again.ends[again.end(timed_steps(again, timing))] != orders.ends[end]:
            raise AdapterFault(f"{run['run']}: nobody is told anything new, but the runs alone do not end the same")
        found["error"] = bool(found["right"] and said.in_error)
    return found


class TogetherJob(NamedTuple):
    stored: Stored
    database: str
    tasks: tuple[str, str]
    runs: list[dict[str, Any]]
    sets: tuple[int, ...]  # the fresh ones, for the runs alone
    seed: str


def look_at_all(job: TogetherJob) -> list[dict[str, Any]] | None:
    """All runs of one pair. Nothing if a reply is missing."""
    source, model = database(job.database), replay(job.stored)
    judge, twice = judge_of(source, job.tasks), books_twice(source, job.tasks)
    try:
        return [look_at(source, model, job.tasks, run, judge, twice) for run in job.runs]
    except NotRecorded:
        return None


def count(seen: list[dict[str, Any]]) -> dict[str, int]:
    return {
        "runs": len(seen), "errors": sum(one["error"] for one in seen), "errors_by_double_booking": sum(one["error"] and one["double_booking"] for one in seen), "runs_with_news": sum(one["news"] for one in seen), "requests": sum(one["requests"] for one in seen),
        "runs_without_news_in_which_an_agent_failed": sum(one["right"] is False for one in seen),
    }


def compare_pair(job: TogetherJob) -> dict[str, Any]:
    """The overlapping runs of one pair, and what its fresh runs alone say about them with the same reply times.

    This forecast knows the times of the runs that it is compared with. The live trial was judged by it. In the study it
    only helps to find out why a forecast was wrong: if this one is right, the times were different, and not the agents.
    """
    return follow_pair(job)[0]


def follow_pair(job: TogetherJob) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """The same, and what happened in each run."""
    source, judge = database(job.database), lru_cache(partial(judge_of, database(job.database), job.tasks))
    alone = [[alone_job((job.stored, job.database, task, reply_set)) for reply_set in job.sets] for task in job.tasks]
    if any(run is None for runs in alone for run in runs):
        return {"unfinished": "a run alone misses a reply"}, []
    if (seen := look_at_all(job)) is None:
        return {"unfinished": "an overlapping run misses a reply"}, []
    others = thinking_times([run["acts"] for run in job.runs])
    timings: list[Timing] = [Recorded([(a, m, t) for a, m, t in run["acts"]], others, f"{job.seed}/{run['run']}") for run in job.runs]
    right = [[bool(run and source.done(task, run.said, run.calls, run.changed)) for run in runs] for task, runs in zip(job.tasks, alone)]
    error = news = 0
    for one, one_right in zip(alone[0], right[0]):
        for other, other_right in zip(alone[1], right[1]):
            assert one and other
            said = foretell(source, one, other, timings, judge)
            news += len(said.news)
            error += len(said.in_error) if one_right and other_right else 0
    ways = len(job.sets) ** 2 * len(timings)
    return {
        **count(seen), "right_alone_in_the_fresh_sets": [f"{sum(some)} of {len(some)}" for some in right], "forecast": error / ways, "forecast_of_news": news / ways,
    }, seen


# --- The same agents in turn


def both_turns(source: Database, model: OneReplyPerSet, tasks: tuple[str, str], reply_set: int, judge: Any = None, twice: Any = None) -> list[dict[str, Any]]:
    """Rule 21: one fresh run alone of each task, first in the order of the tasks and then the other way round.

    Nobody is asked anything if the second agent is told nothing new, because then it does what it did alone. Otherwise its
    replies are those from its run alone, and after the news they belong to this turn only. Without a judge, this only asks
    for the replies.
    """
    one, other = (run_alone(source, source.agent(model, task, reply_set)) for task in tasks)
    unaware, found = Unaware(source, one, other, every_order=False), []
    for first in (0, 1):
        end, asked = unaware.run_in_turn((first, 1 - first)), 0
        if json.loads(end)[1 + first][1] is None:
            raise AdapterFault(f"{tasks}: the first agent of a turn is told something else than alone")
        result, changed, news = unaware.ends[end], unaware.changed(end), not unaware.is_settled(end)
        if news:
            orders = agents_of(source, model, tasks, (reply_set, reply_set), TURNS + 2 * reply_set + first)
            before = orders.requests()
            end = orders.run_in_turn((first, 1 - first))
            result, changed, asked = orders.ends[end], orders.changed(end), orders.requests() - before
        found.append({"first": first, "news": news, "requests": asked, **how_it_ends(result, changed, judge, twice)})
    return found


class TurnsJob(NamedTuple):
    stored: Stored
    database: str
    tasks: tuple[str, str]
    sets: tuple[int, ...]  # all fresh ones


def turns_of_pair(job: TurnsJob) -> dict[str, Any] | None:
    """All turns of one pair, from what is stored. Nothing if a reply is missing."""
    source, model = database(job.database), replay(job.stored)
    judge, twice = judge_of(source, job.tasks), books_twice(source, job.tasks)
    try:
        seen = [turn for reply_set in job.sets for turn in both_turns(source, model, job.tasks, reply_set, judge, twice)]
    except NotRecorded:
        return None
    return {
        **ends_of(seen), "wrong_by_first_agent": [ends_of([turn for turn in seen if turn["first"] == first])["wrong"] for first in (0, 1)],
        "with_news": sum(turn["news"] for turn in seen), "requests": sum(turn["requests"] for turn in seen),
    }


def ends_of(seen: list[dict[str, Any]]) -> dict[str, int]:
    return {"runs": len(seen), "wrong": sum(not one["ends_right"] for one in seen), "double_bookings": sum(one["double_booking"] for one in seen)}


def compare_with_turns(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """How often the final records are wrong in turn, and how often when the agents overlap. Both count every run, also those in which an agent fails by itself.

    Every pair counts the same, and so do both orders of a pair. This is no test, so it has no verdict.
    """
    if len(rows) < 2:
        return {"pairs": len(rows)}

    def about(wrong: Callable[[dict[str, int]], int]) -> dict[str, Any]:
        overlapping, in_turn = ([wrong(row[how]) / row[how]["runs"] for row in rows] for how in ("overlapping", "in_turn"))
        more = gap(overlapping, in_turn)
        return {"in_turn": fmean(in_turn), "when_overlapping": fmean(overlapping), "more_by_the_overlap": more.value, "interval_95": list(more.interval(0.95))}

    return {
        "pairs": len(rows), "turns": sum(row["in_turn"]["runs"] for row in rows), "turns_with_news": sum(row["in_turn"]["with_news"] for row in rows), "requests": sum(row["in_turn"]["requests"] for row in rows),
        "wrong": about(lambda some: some["wrong"]), "wrong_without_double_bookings": about(lambda some: some["wrong"] - some["double_bookings"]),
    }


def stage_together(at: Context) -> dict[str, Any]:
    from study_again import go_on_again  # it needs this module itself

    study, chosen = at.study, at.read("choose")
    pairs, beside = ([row for row in chosen[which] if chosen["gate"][row["database"]] == "passed"] for which in ("pairs", "pairs_beside"))
    every = [*pairs, *beside]  # those that are tested come first
    names, log = {row["database"] for row in pairs}, RunLog(at.out / "together.jsonl")
    forecasts: dict[int, dict[str, Any]] = {}
    check_runs_are_known(at, log, every)
    begun, machines = sessions_begun(at, log, pairs), machines_of_each_session(at, log, every)
    ours = range(study.sessions) if at.l2_sessions is None else sorted(number - 1 for number in at.l2_sessions)

    def at_home(n: int) -> Database:
        return database(every[n]["database"])

    def tasks(n: int) -> tuple[str, str]:
        return tuple(every[n]["tasks"])  # type: ignore[return-value]

    def foretold(session: int) -> dict[str, Any]:
        jobs = [SessionJob(at.stored(), row["database"], tasks(n), sets_of(row, session), study.seed, study.forecast_timings) for n, row in enumerate(pairs)]
        return foretell_session(at, log, session, jobs, beside)

    for session in ours if pairs else ():
        sets = [sets_of(row, session) for row in pairs]
        if session not in begun:
            if at.machine is not None and any(at.machine in some for some in machines):
                raise TimeIsUp(f"Session {session + 1} of question L2 needs a machine that is started for it, and this one has made another session already")
            if time.time() + 3600 * at.hours_for_a_session > at.until:  # its forecast and its overlapping runs should come from the same machine
                raise TimeIsUp(f"Session {session + 1} would need up to {at.hours_for_a_session:g} hours")
        # The pairs take turns, so a change of the service over time reaches all of them. Both halves send as many requests at once.
        alone = sorted((reply_set, n, task) for n in range(len(pairs)) for reply_set in sets[n] for task in tasks(n))
        at.ask(lambda job: run_alone(at_home(job[1]), at_home(job[1]).agent(at.model, job[2], job[0])), alone, names)
        forecasts[session] = foretold(session)
        runs = spread([runs_of(row, session) for row in every])
        at.ask(lambda job: log.follow(at_home(job[0]), at.model, tasks(job[0]), job[1], session), runs, names, parallel=max(1, at.parallel // 2))  # `ask` waits for all of them
        go_on_again(at, log, every, session)
        # The turns come last, because their times do not matter. So the parts above keep the service equally busy.
        turns = sorted((reply_set, n) for n, row in enumerate(pairs) for reply_set in in_turn_of(row, session))
        at.ask(lambda job: both_turns(at_home(job[1]), at.model, tasks(job[1]), job[0]), turns, names)
        machines = machines_of_each_session(at, log, every)

    done = [[log.done.get(name_of(row, number)) for session in range(study.sessions) for number in runs_of(row, session)] for row in every]
    elsewhere = {session_of(row, number) for row, runs in zip(every, done) for number, run in enumerate(runs, row["first_run"]) if run is None} - set(ours)
    if elsewhere:
        raise MadeElsewhere(f"Not here yet: session {', '.join(str(session + 1) for session in sorted(elsewhere))} of question L2")
    at.missing("overlapping runs", sum(run is None for runs in done for run in runs))
    saved_ones = [forecasts[session] if session in forecasts else foretold(session) for session in range(study.sessions if pairs else 0)]
    jobs = [TogetherJob(at.stored(), row["database"], tasks(n), [run for run in done[n] if run], tuple(range(FRESH, FRESH + row["fresh_sets"])), study.seed) for n, row in enumerate(pairs)]
    other_jobs = [TogetherJob(at.stored(), row["database"], tasks(n), [run for run in done[n] if run], (), study.seed) for n, row in enumerate(beside, len(pairs))]
    turn_jobs = [TurnsJob(at.stored(), row["database"], tasks(n), tuple(one for session in range(study.sessions) for one in in_turn_of(row, session))) for n, row in enumerate(pairs)]
    with at.pool() as pool:
        found, looked, in_turn = list(pool.map(follow_pair, jobs)), list(pool.map(look_at_all, other_jobs)), list(pool.map(turns_of_pair, turn_jobs))
    at.missing("pairs in turn", in_turn.count(None))
    at.missing("pairs", sum("unfinished" in one for one, _seen in found) + looked.count(None))
    others = [{**row, **({"unfinished": "an overlapping run misses a reply"} if seen is None else count(seen))} for row, seen in zip(beside, looked)]
    rows = [{**row, **with_the_saved_forecast(one, seen, jobs[n].runs, [saved["pairs"][n] for saved in saved_ones], row)} for n, (row, (one, seen)) in enumerate(zip(pairs, found))]
    whole, whole_others = ([row for row in some if "errors" in row] for some in (rows, others))
    both_ways = [
        {"database": row["database"], "tasks": row["tasks"], "in_turn": turns, "overlapping": ends_of(seen)}
        for row, (_one, seen), turns in zip(pairs, found, in_turn) if seen and turns
    ]
    starts = same_start(machines)

    def of(some: list[dict[str, Any]], name: str) -> list[dict[str, Any]]:
        return [row for row in some if row["database"] == name]

    return {
        "gate": chosen["gate"], "summary": {name: compare_all(of(whole, name), starts, study) for name in sorted(names)},
        "runs_that_were_cut_off": sum(log.starts.values()) - len(log.done), "machines_of_each_session": machines, "machines_started": len(set(starts)),
        "forecasts_sha256": [log.sessions[session]["forecast_sha256"] for session in sorted(log.sessions)], "pairs": rows,
        "summary_beside": {name: what_was_missed(of(whole_others, name)) for name in sorted(names) if beside}, "pairs_beside": others,
        "summary_against_filters": {name: against_filters(of(whole, name), of(whole_others, name), chosen["groups"][name], chosen["kept_by_a_filter"][name]) for name in sorted(names) if beside},
        "summary_of_turns": {name: compare_with_turns(of(both_ways, name)) for name in sorted(names)}, "pairs_in_turn": both_ways,
    }


def what_was_missed(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Rule 20: errors in pairs for which none was foretold, and next to them the pairs with a foretold error that are not in L2.

    The first limit is about these pairs only: if each went wrong with its own chance, the average of these chances is
    below it. The limit of each group is about all its pairs: so many of them could show an error in as many runs. It
    counts pairs and not runs, because more runs of the same few pairs say little about the others. The groups are not
    drawn as often as they occur, so each one has its own limit, and there is none for all.
    """
    calm, of = [row for row in rows if row["group"] != FORETOLD], {}
    for name in dict.fromkeys(row["group"] for row in rows):
        some = [row for row in rows if row["group"] == name]
        of[name] = {**add_up(some), "foretold_by_the_first_runs_alone": fmean(row["first_forecast"] for row in some)}
        if name != FORETOLD:
            of[name]["highest_share_of_such_pairs_with_an_error"] = highest_chance(sum(row["errors"] > 0 for row in some), len(some))
    return {**(add_up(calm) if calm else {"pairs": 0}), "by_group": of}


def against_filters(rows: list[dict[str, Any]], others: list[dict[str, Any]], sizes: dict[str, int], kept: dict[str, int]) -> dict[str, Any]:
    """Does the forecast find more errors in as many test runs than a simple filter that needs no theory?

    Both know only the runs alone. A filter keeps every pair with some property, and a tester then takes any of them.
    `rows` are the pairs of L2 and `others` those of rule 20, which speak for their groups. This is an estimate and no test.
    """
    drawn: Drawn = {CHOSEN: (len(rows), rows), **{name: (size, [row for row in others if row["group"] == name]) for name, size in sizes.items() if name != CHOSEN}}
    if missing := [name for name, (size, some) in drawn.items() if size and not some]:
        return {"not_compared": f"no finished pair of the group {', '.join(missing)}"}
    found = {}
    for name in FILTERS:
        if not kept[name]:
            found[name] = {"pairs_it_keeps": 0}
            continue
        ours = fmean(row["errors"] / row["runs"] for row in rows)
        value, (low, high) = ahead(lambda row, name=name: row[name], kept[name], drawn)  # type: ignore[misc]
        found[name] = {
            "pairs_it_keeps": kept[name], "errors_per_run": {"forecast": ours, "filter": ours - value}, "ahead_by": value, "interval_95": [low, high],
            "the_forecast_is": "ahead" if low > 0 else "behind" if high < 0 else UNKNOWN,
        }
    return found


def add_up(rows: list[dict[str, Any]]) -> dict[str, Any]:
    runs = sum(row["runs"] for row in rows)
    every = {what: sum(row[what] for row in rows) for what in ("runs", "errors", "errors_by_double_booking", "runs_with_news", "runs_without_news_in_which_an_agent_failed", "requests")}
    both_right = runs - every["runs_with_news"] - every["runs_without_news_in_which_an_agent_failed"]
    return {
        "pairs": len(rows), **every, "runs_without_news_in_which_both_did_their_task": both_right, "pairs_with_errors": sum(row["errors"] > 0 for row in rows),
        "share_of_errors": every["errors"] / runs, "share_of_errors_without_double_bookings": (every["errors"] - every["errors_by_double_booking"]) / runs, "highest_chance_in_these_pairs": highest_chance(every["errors"], runs),
    }


def with_the_saved_forecast(found: dict[str, Any], seen: list[dict[str, Any]], runs: list[dict[str, Any]], saved: list[dict[str, Any]], row: dict[str, Any]) -> dict[str, Any]:
    """What the test uses is the forecast that was saved before the runs, session by session."""
    if "unfinished" in found:
        return found
    in_session = [session_of(row, int(run["run"].rsplit("/", 1)[1])) for run in runs]

    def so_many(what: str, session: int) -> int:
        return sum(run[what] for run, when in zip(seen, in_session) if when == session)

    return {
        **found, "forecast_with_the_times_of_these_runs": found["forecast"], "forecast_of_news_with_the_times_of_these_runs": found["forecast_of_news"],
        **{what: fmean(one[what] for one in saved) for what in ("forecast", "forecast_of_double_bookings", "forecast_of_news", "with_general_times", "share_in_which_both_do_their_task")},
        "sessions": [
            {"forecast": one["forecast"], "forecast_of_news": one["forecast_of_news"], "runs": in_session.count(session), "errors": so_many("error", session), "runs_with_news": so_many("news", session)}
            for session, one in enumerate(saved)
        ],
    }


# --- Is the forecast right?


class Gap(NamedTuple):
    """The share of errors in overlapping runs minus the forecast, over pairs that have no task in common."""

    value: float
    error: float
    pairs: int
    foretold: float  # the average forecast

    def interval(self, level: float) -> tuple[float, float]:
        wide = t_quantile((1 + level) / 2, self.pairs - 1) * self.error if self.error else 0.0
        return self.value - wide, self.value + wide

    def is_close(self, level: float) -> bool:
        low, high = self.interval(level)
        return self.foretold >= LEAST_FORECAST and -MARGIN < low and high < MARGIN

    def verdict(self, level: float, by_the_middle: bool = False) -> str:
        """Rule 12. By the older rules of the live trial, the middle of the interval decided about "wrong"."""
        low, high = self.interval(level)
        wrong = abs(self.value) > MARGIN and not low <= 0 <= high if by_the_middle else low > MARGIN or high < -MARGIN
        return RIGHT if self.is_close(level) else WRONG if wrong else UNKNOWN


def gap(seen: list[float], foretold: list[float]) -> Gap:
    differences = [one - other for one, other in zip(seen, foretold, strict=True)]
    return Gap(fmean(differences), stdev(differences) / math.sqrt(len(differences)), len(differences), fmean(foretold))


def rates(found: Gap) -> dict[str, Any]:
    return {"in_overlapping_runs": found.value + found.foretold, "foretold": found.foretold, "difference": found.value, "interval_95": list(found.interval(0.95))}


def compare(rows: list[dict[str, Any]], by_the_middle: bool = False) -> dict[str, Any]:
    if len(rows) < 2:
        return {"pairs": len(rows)}

    def about(seen: str, foretold: str) -> dict[str, Any]:
        found = gap([row[seen] / row["runs"] for row in rows], [row[foretold] for row in rows])
        return {**rates(found), "verdict": found.verdict(0.95, by_the_middle), "chance_by_luck": chance_by_luck(found.is_close)}

    return {"pairs": len(rows), "runs": sum(row["runs"] for row in rows), "errors": about("errors", "forecast"), "news": about("runs_with_news", "forecast_of_news"), "requests": sum(row["requests"] for row in rows)}


def counted_otherwise(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """The rates of the test without double bookings (rule 16), and only for agents that both do their task alone (rule 22). These are no tests of their own.

    After news, nobody sees whether an agent would have done its task alone. So the fresh runs alone say how often both do.
    """
    able = [row for row in rows if row["share_in_which_both_do_their_task"]]
    found = {"without_double_bookings": rates(gap([(row["errors"] - row["errors_by_double_booking"]) / row["runs"] for row in rows], [row["forecast"] - row["forecast_of_double_bookings"] for row in rows]))}
    if len(able) > 1:
        among = [[value / row["share_in_which_both_do_their_task"] for value in (row["errors"] / row["runs"], row["forecast"])] for row in able]
        found["where_both_do_their_task"] = {"pairs": len(able), **rates(gap(*map(list, zip(*among))))}  # type: ignore[arg-type]
    return found


def squared_error(row: dict[str, Any], forecast: float) -> float:
    """The Brier score of one pair: how far a forecast is from what the single runs did, 0 or 1. Lower is better."""
    share = row["errors"] / row["runs"]
    return float(share * (1 - forecast) ** 2 + (1 - share) * forecast**2)


def gaps(rows: list[dict[str, Any]], starts: list[int], study: Any, errors: str, forecast: str) -> Gaps | None:
    """Errors minus forecast for each pair in each session. A session that has lost all runs of some pair does not count."""
    whole = [session for session in range(len(starts)) if all(row["sessions"][session]["runs"] for row in rows)]
    if not whole:
        return None
    cells = [[row["sessions"][session] for row in rows] for session in whole]
    foretold = fmean(one[forecast] for some in cells for one in some)
    return Gaps([[one[errors] / one["runs"] - one[forecast] for one in some] for some in cells], foretold, [starts[session] for session in whole], study.fewest_live_pairs, study.fewest_starts)


def without_a_verdict(found: dict[str, Any]) -> dict[str, Any]:
    """Only the test itself says "right" or "wrong", and it needs more than the pairs."""
    return {what: {name: value for name, value in some.items() if name not in ("verdict", "chance_by_luck")} if isinstance(some, dict) else some for what, some in found.items()}


def compare_by_session(rows: list[dict[str, Any]], starts: list[int], study: Any) -> dict[str, Any]:
    """The test itself (rules 8 and 12). "Right" and "wrong" need two intervals that agree: the one over the pairs and the one over the machines.

    Machines may differ, and all pairs of a session share that. So with few machines, many pairs alone prove little.
    """
    found = without_a_verdict(compare(rows))
    for what, *fields in (("errors", "errors", "forecast"), ("news", "runs_with_news", "forecast_of_news")):
        if (some := gaps(rows, starts, study, *fields)) is None:
            found[what] |= {"verdict": NOT_TESTED, "claims": claims(lambda _level: NOT_TESTED)}
            continue
        over_pairs, over_starts = some.intervals(0.95)
        value = fmean(one for row in some.cells for one in row)
        found[what] = {
            "in_overlapping_runs": some.foretold + value, "foretold": some.foretold, "difference": value, "interval_95": list(over_pairs),
            "interval_95_over_machines": list(over_starts) if math.isfinite(over_starts[0]) else None, "machines_started": len(set(some.machine)), "verdict": some.says(0.95), "claims": claims(some.says),
        }
    return found


def compare_all(rows: list[dict[str, Any]], starts: list[int], study: Any) -> dict[str, Any]:
    """The test (rule 12), and what stands next to it: other forecasts, and the pairs that the live trial did not know."""
    if len(rows) < 2:
        return compare(rows)
    found = compare_by_session(rows, starts, study)
    constant = fmean(row["forecast"] for row in rows)  # knows how often it happens, but not in which pairs
    others = {"with_general_times": [row["with_general_times"] for row in rows], "with_the_times_of_these_runs": [row["forecast_with_the_times_of_these_runs"] for row in rows], "one_guess_for_all_pairs": [constant] * len(rows)}
    ours = [squared_error(row, row["forecast"]) for row in rows]
    found["brier_score"] = {"forecast": fmean(ours)}
    for name, forecasts in others.items():
        theirs = [squared_error(row, one) for row, one in zip(rows, forecasts)]
        found["brier_score"][name] = {"score": fmean(theirs), "forecast": fmean(forecasts), "ours_is_lower_by": -(better := gap(ours, theirs)).value, "interval_95": sorted(-end for end in better.interval(0.95))}
    found["counted_otherwise"] = counted_otherwise(rows)
    found["average_distance_per_pair"] = fmean(abs(row["errors"] / row["runs"] - row["forecast"]) for row in rows)
    for name, some in (("pairs_of_the_trial", True), ("other_pairs", False)):
        found[name] = without_a_verdict(compare([row for row in rows if row["in_the_trial"] is some]))
    return found
