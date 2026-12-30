"""Is the forecast right for agents that really run at the same time? (L2, rules 7, 8, 12, 20, 21 and 23 of docs/order-study-rules-draft.md)

Two more stages of scripts/run_order_study.py, after `forecast`:

    choose      picks the pairs with the highest forecast, and some for which no error is foretold. No model is asked
    together    five sessions. Each one runs the tasks alone in fresh reply sets, saves what these runs foretell, and
                only then lets both agents of a pair work at the same time, again and again

The forecast takes what an agent did alone together with how long it took there, and nothing from an overlapping run.
together.jsonl holds the hash of every saved forecast before the first run of its session, and the program starts no
such run without it. At the end, the forecasts are worked out once more and have to be the same.

In an overlapping run each agent has its own thread. Both start at once, every request is new, and a tool acts when
its call arrives. The program writes down who acted when. With these times and the stored replies, each run is
followed once more afterwards, and has to come out the same.

Only errors without news count, because only those are foretold. In a run without news, both agents did what they
do alone, so the run itself shows whether each did its task right. If one did not, the run counts as no error. The
forecast treats its runs alone in the same way.

The pairs without risk (rule 20) take part in every session. They need no fresh runs alone, because their forecast is 0.
Their runs show whether the forecast misses errors. They are no part of the test of L2.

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
from collections import Counter, defaultdict
from collections.abc import Callable
from functools import lru_cache, partial
from itertools import combinations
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
from study_pairs import Stored, alone_job, replay, share_a_record, touched
from study_sessions import MadeElsewhere, TimeIsUp
from workflow_specs.original_tools import AdapterFault, Changed

if TYPE_CHECKING:
    from run_order_study import Context

FRESH = 1000  # the numbers of the fresh reply sets begin here
TOGETHER = 10_000  # and those of the overlapping runs here
BEYOND = min(OWN.values())  # from here on they belong to the drawn runs of other stages
TURNS = max(OWN.values()) + 100_000  # and here begin those of the replies after news in a turn
CLOSE = 0.10  # a forecast that is this close counts as right
FEWEST = 0.05  # if it foretells fewer errors than this, being close proves nothing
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


Pairs = list[tuple[str, str]]


def without_risk(source: Database, runs: dict[str, list[Run | None]], at_risk: set[tuple[str, str]], news: dict[tuple[str, str], float]) -> tuple[Pairs, Pairs, int]:
    """Rule 20: pairs for which no error is foretold, although the agents do affect each other. `runs` are those alone that did their task.

    In the first ones, one agent changes a record that the other one touches. In the second ones they share no record,
    but the runs alone foretell news, for example because a search shows a new meeting. The number says in how many
    pairs of the first kind an error is foretold.

    Until 31 December the first kind compared the logs of the tools, and those of WorkBench only name whole tables. So
    most of these pairs had nothing in common.
    """
    records = {task: touched(source, runs[task]) for task in source.tasks if any(runs[task])}
    pairs = [pair for pair in combinations(records, 2) if frozenset(pair) not in source.same_job]
    share = [pair for pair in pairs if share_a_record(*(records[task] for task in pair))]
    calm, known = [pair for pair in share if pair not in at_risk], set(share)
    return calm, [pair for pair in pairs if news.get(pair, 0) > 0 and pair not in at_risk and pair not in known], len(share) - len(calm)


def draw_apart(pairs: list[tuple[str, str]], number: int, used: set[str], rng: random.Random) -> list[tuple[str, str]]:
    """By chance, and no task twice. `used` are the tasks that are taken already."""
    drawn: list[tuple[str, str]] = []
    used = set(used)
    for pair in rng.sample(pairs, len(pairs)):
        if len(drawn) < number and not used & set(pair):
            drawn.append(pair)
            used |= set(pair)
    return drawn


def draw_without_risk(share: Pairs, only_news: Pairs, study: Any, used: set[str], rng: random.Random) -> Pairs:
    """Rule 20: some of either kind. If one has too few, the other one fills up. Mixed, so that both kinds run all over a session."""
    some = draw_apart(share, study.pairs_that_share_a_record, used, rng)
    some += draw_apart(only_news, study.pairs_without_risk - len(some), used | {task for pair in some for task in pair}, rng)
    some += draw_apart([pair for pair in share if pair not in some], study.pairs_without_risk - len(some), used | {task for pair in some for task in pair}, rng)
    return rng.sample(some, len(some))


def in_sessions(number: int, sessions: int) -> int:
    """At least so many, and equally many in every session."""
    return math.ceil(number / sessions) * sessions


def spread(runs_each: list[int], session: int) -> list[tuple[int, int]]:
    """Which pair overlaps when in this session, and the number of the run.

    Pairs with equally many runs take turns, and each such group is spread over the whole session. So 40 pairs with one
    run do not all come at the same time.
    """
    order = []
    for each in set(runs_each):
        group = [pair for pair, runs in enumerate(runs_each) if runs == each]
        order += [((number + (place + 0.5) / len(group)) / each, pair, session * each + number) for place, pair in enumerate(group) for number in range(each)]
    return [(pair, number) for _when, pair, number in sorted(order)]


def tasks_of_the_trial() -> set[tuple[str, str]]:
    """Rule 7: the live trial has shown us how pairs with these tasks end."""
    return {("workbench", task) for task in json.loads(TRIAL.read_text(encoding="utf-8"))["public_runs"]}


def stage_choose(at: Context) -> dict[str, Any]:
    study, forecast, pairs, gates, seen = at.study, at.read("forecast"), [], {}, tasks_of_the_trial()
    runs, calm, candidates = right_alone(at), [], {}
    for name in (name for name in at.names if database(name).benchmark in HAVE_A_JUDGE):
        rows = [row for row in forecast["pairs"] if row["database"] == name]
        news = {tuple(row["tasks"]): row["news"] for row in rows}
        general = {tuple(row["tasks"]): row["beside"].get("general_times", row)["error"] for row in rows}  # published runs have no other times
        chosen = choose(rows, database(name).kind, study.live_pairs, study.same_kind, study.least_forecast, random.Random(f"{study.seed}/choose/{name}"))
        pairs += [{
            **row, "first_forecast_with_general_times": general[tuple(row["tasks"])], "in_the_trial": any((name, task) in seen for task in row["tasks"]),
            "runs": in_sessions(math.ceil(study.live_runs / len(chosen)), study.sessions), "fresh_sets": in_sessions(math.ceil(study.fresh_runs_alone / (2 * len(chosen))), study.sessions),
        } for row in chosen]
        gates[name] = "passed" if len(chosen) >= study.fewest_live_pairs else f"not passed: only {len(chosen)} pairs, and {study.fewest_live_pairs} are needed"
        share, only_news, at_risk = without_risk(database(name), {task: runs[name, task] for task in database(name).tasks}, {tuple(row["tasks"]) for row in rows if row["error"]}, news)
        candidates[name] = {"share_a_record": len(share), "only_news": len(only_news), "share_a_record_and_an_error_is_foretold": at_risk}
        known = set(share)
        calm += [{
            "database": name, "tasks": list(pair), "kind": list(database(name).kind(pair)), "first_forecast": 0.0, "first_forecast_of_news": news.get(pair, 0.0), "first_forecast_with_general_times": general.get(pair, 0.0),
            "in_the_trial": any((name, task) in seen for task in pair), "shares_a_record": pair in known, "runs": in_sessions(study.runs_without_risk, study.sessions),
        } for pair in draw_without_risk(share, only_news, study, {task for row in chosen for task in row["tasks"]}, random.Random(f"{study.seed}/without risk/{name}"))]
    return {"gate": gates, "pairs": pairs, "candidates_without_risk": candidates, "pairs_without_risk": calm}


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
    names = {(row["database"], task): f"{row['database']}/{'/'.join(row['tasks'])}" for row in pairs for task in row["tasks"]}
    for key, entry in at.model.log.replies.items():
        reply_set, name = int(key.rsplit("/", 1)[1]), names.get((entry.get("workflow"), entry.get("agent")))
        number, attempt = divmod(reply_set - TOGETHER, 100)
        if name and TOGETHER <= reply_set < BEYOND and attempt >= log.starts[f"{name}/{number}"]:
            raise SystemExit(f"{at.model.log.path} has replies of the overlapping run {name}/{number}, but {log.path} does not know this run. Bring back the log that belongs to these replies")


def sessions_begun(at: Context, log: RunLog, pairs: list[dict[str, Any]], sets_each: list[int]) -> set[int]:
    """Those of which something is stored."""
    each = {(row["database"], task): number for row, number in zip(pairs, sets_each) for task in row["tasks"]}
    drawn = ((entry.get("draw", 0) - FRESH, each.get((entry.get("workflow"), entry.get("agent")), 0)) for entry in at.model.log.replies.values())
    return {*log.sessions, *(number // sets for number, sets in drawn if sets and 0 <= number < TOGETHER - FRESH)}


def machines_of_each_session(at: Context, log: RunLog, every: list[dict[str, Any]], sets_each: list[int], runs_each: list[int]) -> list[list[int]]:
    """On which machines the runs were made that the test compares: those alone and those that overlapped. Another machine has other reply times."""
    where: dict[tuple[str, str, int], set[int]] = defaultdict(set)
    for entry in at.model.log.replies.values():
        if "machine" in entry:
            where[entry["workflow"], entry["agent"], entry["draw"]].add(entry["machine"])
    found: list[set[int]] = [set() for _ in range(at.study.sessions)]
    for n, row in enumerate(every):
        names = [(row["database"], task) for task in row["tasks"]]
        for session, machines in enumerate(found):
            sets = [FRESH + session * sets_each[n] + number for number in range(sets_each[n])] if n < len(sets_each) else []
            runs = [log.done.get(f"{row['database']}/{'/'.join(row['tasks'])}/{session * runs_each[n] + number}") for number in range(runs_each[n])]
            machines |= {machine for name in names for one in [*sets, *(run["reply_set"] for run in runs if run)] for machine in where.get((*name, one), ())}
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


def foretell_session(at: Context, log: RunLog, session: int, jobs: list[SessionJob], calm: list[dict[str, Any]]) -> dict[str, Any]:
    """Works out the forecast of a session, or checks the one that was saved. The first time, its hash goes into the log of the runs."""
    with at.pool() as pool:
        rows = list(pool.map(foretell_pair, jobs))
    if None in rows:
        raise SystemExit(f"Session {session + 1}: a run alone misses a reply, so there is no forecast. Run this stage again")
    no_error = [[row["database"], *row["tasks"]] for row in calm]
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


def as_alone(source: Database, orders: StudyOrders, agent: int, acts: list[tuple[str, int]]) -> Run | None:
    """What this agent did in the overlapping run, if it was told nothing new. Then it did the same as alone.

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
            return None
        numbers = new_numbers(source.tools, call[0], now.text, reply.text, numbers)
        changed = reply.changed
        told.append(now.text)
        run = run._replace(
            calls=[*run.calls, mine], texts=[*run.texts, reply.text], told=[*run.told, source.tools.told(reply)], reads=run.reads | reply.reads, writes=run.writes | reply.writes,
            changed=changed, refused=run.refused + reply.refused, thinks=[*run.thinks, move.thinks],
        )
    step = orders.agents[agent].step(told)
    return run._replace(replies=step.replies, note=step.note, said=orders.agents[agent].last_words[tuple(told)])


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
    alone = [as_alone(source, orders, agent, steps) for agent in (0, 1)]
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
    study, chosen = at.study, at.read("choose")
    pairs, calm = ([row for row in chosen[which] if chosen["gate"][row["database"]] == "passed"] for which in ("pairs", "pairs_without_risk"))
    every = [*pairs, *calm]  # those that are tested come first
    names, log = {row["database"] for row in pairs}, RunLog(at.out / "together.jsonl")
    runs_each, sets_each = [row["runs"] // study.sessions for row in every], [row["fresh_sets"] // study.sessions for row in pairs]
    forecasts: dict[int, dict[str, Any]] = {}
    check_runs_are_known(at, log, every)
    begun = sessions_begun(at, log, pairs, sets_each)
    ours = range(study.sessions) if at.l2_sessions is None else sorted(number - 1 for number in at.l2_sessions)

    def at_home(n: int) -> Database:
        return database(every[n]["database"])

    def tasks(n: int) -> tuple[str, str]:
        return tuple(every[n]["tasks"])  # type: ignore[return-value]

    def sets_of(session: int) -> list[tuple[int, ...]]:
        return [tuple(range(FRESH + session * each, FRESH + (session + 1) * each)) for each in sets_each]

    def foretold(session: int) -> dict[str, Any]:
        jobs = [SessionJob(at.stored(), row["database"], tasks(n), sets_of(session)[n], study.seed, study.forecast_timings) for n, row in enumerate(pairs)]
        return foretell_session(at, log, session, jobs, calm)

    for session in ours if pairs else ():
        sets = sets_of(session)
        if session not in begun and time.time() + 3600 * at.hours_for_a_session > at.until:  # its forecast and its overlapping runs should come from the same machine
            raise TimeIsUp(f"Session {session + 1} would need up to {at.hours_for_a_session:g} hours")
        # The pairs take turns, so a change of the service over time reaches all of them. Both halves send as many requests at once.
        alone = sorted((reply_set, n, task) for n in range(len(pairs)) for reply_set in sets[n] for task in tasks(n))
        at.ask(lambda job: run_alone(at_home(job[1]), at_home(job[1]).agent(at.model, job[2], job[0])), alone, names)
        forecasts[session] = foretold(session)
        at.ask(lambda job: log.follow(at_home(job[0]), at.model, tasks(job[0]), job[1], session), spread(runs_each, session), names, parallel=max(1, at.parallel // 2))  # `ask` waits for all of them
        # The turns come last, because their times do not matter. So the two halves above keep the service equally busy.
        turns = sorted((reply_set, n) for n in range(len(pairs)) for reply_set in sets[n])
        at.ask(lambda job: both_turns(at_home(job[1]), at.model, tasks(job[1]), job[0]), turns, names)

    done = [[log.done.get(f"{row['database']}/{'/'.join(row['tasks'])}/{number}") for number in range(row["runs"])] for row in every]
    elsewhere = {number // runs_each[n] for n, runs in enumerate(done) for number, run in enumerate(runs) if run is None} - set(ours)
    if elsewhere:
        raise MadeElsewhere(f"Not here yet: session {', '.join(str(session + 1) for session in sorted(elsewhere))} of question L2")
    at.missing("overlapping runs", sum(run is None for runs in done for run in runs))
    saved_ones = [forecasts[session] if session in forecasts else foretold(session) for session in range(study.sessions if pairs else 0)]
    jobs = [TogetherJob(at.stored(), row["database"], tasks(n), [run for run in done[n] if run], tuple(range(FRESH, FRESH + row["fresh_sets"])), study.seed) for n, row in enumerate(pairs)]
    calm_jobs = [TogetherJob(at.stored(), row["database"], tasks(n), [run for run in done[n] if run], (), study.seed) for n, row in enumerate(calm, len(pairs))]
    turn_jobs = [TurnsJob(at.stored(), row["database"], tasks(n), jobs[n].sets) for n, row in enumerate(pairs)]
    with at.pool() as pool:
        found, looked, in_turn = list(pool.map(follow_pair, jobs)), list(pool.map(look_at_all, calm_jobs)), list(pool.map(turns_of_pair, turn_jobs))
    at.missing("pairs in turn", in_turn.count(None))
    at.missing("pairs", sum("unfinished" in one for one, _seen in found) + looked.count(None))
    no_error = [{**row, **({"unfinished": "an overlapping run misses a reply"} if seen is None else count(seen))} for row, seen in zip(calm, looked)]
    rows = [{**row, **with_the_saved_forecast(one, seen, jobs[n].runs, [saved["pairs"][n] for saved in saved_ones], runs_each[n])} for n, (row, (one, seen)) in enumerate(zip(pairs, found))]
    whole, whole_calm = ([row for row in some if "errors" in row] for some in (rows, no_error))
    both_ways = [
        {"database": row["database"], "tasks": row["tasks"], "in_turn": turns, "overlapping": ends_of(seen)}
        for row, (_one, seen), turns in zip(pairs, found, in_turn) if seen and turns
    ]
    return {
        "gate": chosen["gate"], "summary": {name: compare_all([row for row in whole if row["database"] == name]) for name in sorted(names)},
        "runs_that_were_cut_off": sum(log.starts.values()) - len(log.done), "machines_of_each_session": machines_of_each_session(at, log, every, sets_each, runs_each), "forecasts_sha256": [log.sessions[session]["forecast_sha256"] for session in sorted(log.sessions)], "pairs": rows,
        "summary_without_risk": {name: what_was_missed([row for row in whole_calm if row["database"] == name]) for name in sorted(names)}, "pairs_without_risk": no_error,
        "summary_against_a_filter": {
            name: against_a_filter(*([row for row in some if row["database"] == name] for some in (whole, whole_calm)), chosen["candidates_without_risk"][name]) for name in sorted(names)
        },
        "summary_of_turns": {name: compare_with_turns([row for row in both_ways if row["database"] == name]) for name in sorted(names)}, "pairs_in_turn": both_ways,
    }


def what_was_missed(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Rule 20: errors in pairs for which none was foretold.

    The first limit is about these pairs only: if each went wrong with its own chance, the average of these chances is
    below it. The other two are about all pairs from which they were drawn: so many of them could show an error in as many
    runs. They count pairs and not runs, because more runs of the same few pairs say little about the others. The two
    kinds are not drawn as often as they occur, so each one has its own limit, and there is none for both.
    """
    if not sum(row["runs"] for row in rows):
        return {"pairs": len(rows)}
    kinds = {"share_a_record": [row for row in rows if row["shares_a_record"]], "only_news": [row for row in rows if not row["shares_a_record"]]}
    found = {name: {**add_up(some), "highest_share_of_such_pairs_with_an_error": highest_chance(sum(row["errors"] > 0 for row in some), len(some))} for name, some in kinds.items() if some}
    return {**add_up(rows), "by_kind": found}


def against_a_filter(rows: list[dict[str, Any]], calm: list[dict[str, Any]], candidates: dict[str, int]) -> dict[str, Any]:
    """Does the forecast find more errors in as many test runs than a simple filter that needs no theory?

    Both know only the runs alone. The filter keeps every pair in which one agent changes a record that the other one
    touches, and a tester then takes any of them. `rows` are the pairs of the test, `calm` those of rule 20. The runs
    of the filter's pairs with a foretold error count as if they went wrong as often as those of the test. That favours
    the filter, because the test has the pairs with the highest forecast. So if a share w of the filter's pairs is of
    this kind, the forecast is ahead by (1 - w) times the difference of the two averages. The interval is Welch's.
    """
    ours, others = ([row["errors"] / row["runs"] for row in some] for some in (rows, [row for row in calm if row["shares_a_record"]]))
    if min(len(ours), len(others)) < 2:
        return {"pairs": len(ours), "other_pairs_of_the_filter": len(others)}
    at_risk = candidates["share_a_record_and_an_error_is_foretold"]
    rest = candidates["share_a_record"] / (candidates["share_a_record"] + at_risk)
    parts = [stdev(some) ** 2 / len(some) for some in (ours, others)]
    ahead, error, wide = rest * (fmean(ours) - fmean(others)), rest * math.sqrt(sum(parts)), 0.0
    if error:
        free = sum(parts) ** 2 / sum(part**2 / (len(some) - 1) for part, some in zip(parts, (ours, others)))
        wide = t_quantile(0.975, free) * error
    return {
        "pairs": len(ours), "other_pairs_of_the_filter": len(others), "share_of_the_filter_with_a_foretold_error": 1 - rest,
        "errors_per_run": {"forecast": fmean(ours), "filter": fmean(ours) - ahead}, "ahead_by": ahead, "interval_95": [ahead - wide, ahead + wide],
        "the_forecast_is": "ahead" if ahead - wide > 0 else "behind" if ahead + wide < 0 else "cannot tell",
    }


def add_up(rows: list[dict[str, Any]]) -> dict[str, Any]:
    runs = sum(row["runs"] for row in rows)
    every = {what: sum(row[what] for row in rows) for what in ("runs", "errors", "errors_by_double_booking", "runs_with_news", "runs_without_news_in_which_an_agent_failed", "requests")}
    both_right = runs - every["runs_with_news"] - every["runs_without_news_in_which_an_agent_failed"]
    return {
        "pairs": len(rows), **every, "runs_without_news_in_which_both_did_their_task": both_right, "pairs_with_errors": sum(row["errors"] > 0 for row in rows),
        "share_of_errors": every["errors"] / runs, "share_of_errors_without_double_bookings": (every["errors"] - every["errors_by_double_booking"]) / runs, "highest_chance_in_these_pairs": highest_chance(every["errors"], runs),
    }


def with_the_saved_forecast(found: dict[str, Any], seen: list[dict[str, Any]], runs: list[dict[str, Any]], saved: list[dict[str, Any]], each: int) -> dict[str, Any]:
    """What the test uses is the average of the forecasts that were saved before the runs."""
    if "unfinished" in found:
        return found
    in_session = [int(run["run"].rsplit("/", 1)[1]) // each for run in runs]
    return {
        **found, "forecast_with_the_times_of_these_runs": found["forecast"], "forecast_of_news_with_the_times_of_these_runs": found["forecast_of_news"],
        **{what: fmean(one[what] for one in saved) for what in ("forecast", "forecast_of_double_bookings", "forecast_of_news", "with_general_times", "share_in_which_both_do_their_task")},
        "sessions": [
            {"forecast": one["forecast"], "runs": in_session.count(session), "errors": sum(run["error"] for run, when in zip(seen, in_session) if when == session)}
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
        return self.foretold >= FEWEST and -CLOSE < low and high < CLOSE

    def verdict(self, level: float, by_the_middle: bool = False) -> str:
        """Rule 12. By the older rules of the live trial, the middle of the interval decided about "wrong"."""
        low, high = self.interval(level)
        wrong = abs(self.value) > CLOSE and not low <= 0 <= high if by_the_middle else low > CLOSE or high < -CLOSE
        return "right" if self.is_close(level) else "wrong" if wrong else "cannot tell"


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


def compare_all(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """The test (rule 12), and what stands next to it: other forecasts, and the pairs that the live trial did not know."""
    found = compare(rows)
    if len(rows) < 2:
        return found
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
        found[name] = compare([row for row in rows if row["in_the_trial"] is some])
    return found
