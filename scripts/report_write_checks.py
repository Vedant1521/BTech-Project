"""Would a simple check in the tools have stopped the damage in the live pilot?

The two checks and the rules are in docs/write-checks.md. This follows the stored runs of a model, the
same ones as in the pilot's report, and notes in each the first call that a check would have refused.
It needs no model call. After that call the run is not followed further, because the agent would have
read something new.

    PYTHONHASHSEED=0 PYTHONPATH=src python scripts/report_write_checks.py runs/live-pilot/inkling
"""
from __future__ import annotations

import argparse
import json
import os
import random
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from statistics import mean
from typing import Any, NamedTuple

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from live_agents.k1 import NotRecorded
from measure_original_tasks import EveryOrder, _call
from report_shown_changes import stored_run
from run_live_pilot import BOOK_ALL_SHOWN, RISKY, SEED, TIMED_RUNS, Job, Stored, Unfinished, replay, search
from workflow_specs.original_tools import Call, Changed

RECORD, CALENDAR = "changed record", "changed calendar"
CHECKS = {RECORD: (RECORD,), CALENDAR: (CALENDAR,), "both": (RECORD, CALENDAR)}
BEFORE, HALFWAY, THROUGH = "stopped before any change", "stopped halfway", "let through"
ID = {"calendar_events": "event_id", "crm_data": "customer_id", "emails": "email_id", "plots_data": "file_path", "project_tasks": "task_id"}
HELPS, DOES_NOT = 50, 25  # percent of the damaged runs that are stopped

Record = tuple[str, str]  # table and ID
WHOLE_CALENDAR = ("calendar_events", "")  # counts as one more record, for the second check
Step = tuple[str, int]  # a state and the agent that acts in it


class Effect(NamedTuple):
    """What one call means for the checks."""

    seen: frozenset[Record]  # shown in the reply, or written by the agent itself
    changed: frozenset[Record]  # different afterwards
    must_be_current: dict[str, frozenset[Record]]  # check -> what the other agent must not have changed since this one saw it


class Knowledge(NamedTuple):
    """What the tools know about one agent."""

    seen: frozenset[Record] = frozenset()
    outdated: frozenset[Record] = frozenset()  # changed by the other agent since this one last saw it


def records(changed: Changed) -> tuple[dict[Record, Any], set[Record]]:
    """How each changed record differs from the start, and which ones are new."""
    held, new = {}, set()
    for table, change in changed.items():
        held |= {(table, record): row for record, row in change["rows"].items()}
        for row in change["new"]:
            new.add((table, row[ID[table]]))
            held[table, row[ID[table]]] = row
    return held, new


def shown(call: Call, text: str) -> set[Record]:
    """The records in a reply. A search of the calendar also shows the calendar as a whole."""
    name, arguments = call
    try:
        reply = json.loads(text)
    except ValueError:
        return set()  # a message, or the ID of a new record
    if isinstance(reply, dict):
        reply = [arguments]  # one field of the record that the agent named
    found = {(table, row[key]) for row in reply if isinstance(row, dict) for table, key in ID.items() if key in row}
    return found | {WHOLE_CALENDAR} if name == "calendar_search_events" else found


def effect(before: Changed, after: Changed, call: Call, text: str) -> Effect:
    (held, new), (held_after, new_after) = records(before), records(after)
    different = {r for r in held.keys() | held_after.keys() if held.get(r, "as at the start") != held_after.get(r, "as at the start")}
    meetings = {r for r in different if r[0] == "calendar_events"}
    name, arguments = call
    written = set()  # existing records, even if they already were as this call wants them
    if ("_update_" in name or "_delete_" in name) and text.endswith("successfully."):
        written = {(table, str(arguments[key])) for table, key in ID.items() if key in arguments}
    return Effect(
        seen=frozenset(shown(call, text) | different | written),
        changed=frozenset(different | {WHOLE_CALENDAR} if meetings else different),
        must_be_current={RECORD: frozenset(written), CALENDAR: frozenset({WHOLE_CALENDAR} if meetings & new_after - new else ())},
    )


class CheckedOrders:
    """The checks on every order of one pair."""

    def __init__(self, orders: EveryOrder) -> None:
        self.orders = orders
        self.effects = {(state, agent): self._effect(state, agent) for state, moves in orders.moves.items() for agent in moves}

    def _effect(self, state: str, agent: int) -> Effect:
        changed, *agents = json.loads(state)
        call = self.orders.next_call(agent, agents[agent][1])
        assert call
        text, _told, after, _refused = _call(self.orders.source, changed, json.dumps(call))
        return effect(json.loads(changed), json.loads(after), call, text)

    def damaged(self, state: str) -> bool:
        return self.orders.ends[state] not in self.orders.in_turn

    def end(self, steps: list[Step]) -> str:
        if not steps:
            return self.orders.start
        state, agent = steps[-1]
        return self.orders.moves[state][agent].after

    def steps_in_turn(self, agents: tuple[int, int]) -> list[Step]:
        """One agent finishes before the other one starts."""
        steps: list[Step] = []
        for agent in agents:
            while agent in self.orders.moves[self.end(steps)]:
                steps.append((self.end(steps), agent))
        return steps

    def refuses(self, check: str, step: Step, known: Knowledge) -> bool:
        return any(self.effects[step].must_be_current[one] & known.outdated for one in CHECKS[check])

    def learn(self, known: tuple[Knowledge, ...], step: Step) -> tuple[Knowledge, ...]:
        call, agent = self.effects[step], step[1]
        return tuple(
            Knowledge(k.seen | call.seen, k.outdated - call.seen) if who == agent else k._replace(outdated=k.outdated | call.changed & k.seen)
            for who, k in enumerate(known)
        )

    def verdicts(self, steps: list[Step]) -> dict[str, str]:
        """What each check does in one run, which is followed to the first refusal."""
        found: dict[str, str] = {}
        known: tuple[Knowledge, ...] = (Knowledge(), Knowledge())
        has_changed_something = [False, False]
        for step in steps:
            agent = step[1]
            for check in CHECKS:
                if check not in found and self.refuses(check, step, known[agent]):
                    found[check] = HALFWAY if has_changed_something[agent] else BEFORE
            has_changed_something[agent] |= bool(self.effects[step].changed)
            known = self.learn(known, step)
        return {check: found.get(check, THROUGH) for check in CHECKS}

    def is_complete(self, check: str) -> bool:
        """No order that the check lets through ends in damage."""
        todo, done = [(self.orders.start, (Knowledge(), Knowledge()))], set()
        while todo:
            if (node := todo.pop()) in done:
                continue
            done.add(node)
            state, known = node
            if state in self.orders.ends and self.damaged(state):
                return False
            for agent, move in self.orders.moves[state].items():
                if not self.refuses(check, (state, agent), known[agent]):
                    todo.append((move.after, self.learn(known, (state, agent))))
        return True

    def report(self, rng: random.Random, runs: int = TIMED_RUNS) -> dict[str, Any]:
        """Timed runs by whether they end in damage and by what each check does."""
        counts: dict[str, dict[str, Counter[str]]] = {check: {"damaged": Counter(), "not damaged": Counter()} for check in CHECKS}
        for _ in range(runs):
            steps = self.orders.timed_steps(rng)
            for check, verdict in self.verdicts(steps).items():
                counts[check]["damaged" if self.damaged(self.end(steps)) else "not damaged"][verdict] += 1
        in_turn = [self.verdicts(self.steps_in_turn(agents)) for agents in ((0, 1), (1, 0))]
        return {
            check: {
                "runs": {end: dict(by_verdict) for end, by_verdict in counts[check].items()},
                "complete": self.is_complete(check),
                "turn_taking_runs_refused": sum(verdicts[check] != THROUGH for verdicts in in_turn),
            }
            for check in CHECKS
        }


def report_one(job: tuple[Stored, Job, int]) -> dict[str, Any]:
    stored, pair, reply_set = job
    try:
        orders = search(replay(stored), pair, reply_set)
    except (NotRecorded, Unfinished):
        return {"unfinished": True}
    return CheckedOrders(orders).report(random.Random(f"{SEED}/{pair}/{reply_set}"))


def together(sets: list[dict[str, Any]]) -> dict[str, Any]:
    """What the reply sets of one pair say together about each check. Percentages are of the timed runs in all sets."""
    if any("unfinished" in s for s in sets):
        return {"unfinished": True}
    found = {}
    for check in CHECKS:
        damaged, fine = (sum((Counter(s[check]["runs"][end]) for s in sets), Counter()) for end in ("damaged", "not damaged"))
        percent = 100 / (damaged.total() + fine.total())
        found[check] = {
            "percent_damaged": percent * damaged.total(),
            **{f"percent_damaged_and_{verdict.replace(' ', '_')}": percent * damaged[verdict] for verdict in (BEFORE, HALFWAY, THROUGH)},
            "percent_refused_needlessly": percent * (fine.total() - fine[THROUGH]),
            "percent_of_the_damaged_runs_stopped": 100 * (1 - damaged[THROUGH] / damaged.total()) if damaged else None,
            "complete": all(s[check]["complete"] for s in sets),
            "turn_taking_runs_refused": sum(s[check]["turn_taking_runs_refused"] for s in sets),
        }
    return found


def verdict(stopped: float) -> str:
    return "helps" if stopped >= HELPS else "does not help" if stopped <= DOES_NOT else "cannot tell"


def summary(pairs: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """For each group and check, the average over the pairs that have damaged runs."""
    found: dict[str, dict[str, Any]] = {}
    for group in dict.fromkeys(pair["group"] for pair in pairs):
        rows = [pair["together"] for pair in pairs if pair["group"] == group and "unfinished" not in pair["together"]]
        for check in CHECKS:
            bad = [row[check] for row in rows if row[check]["percent_damaged"]]
            stopped = mean(row["percent_of_the_damaged_runs_stopped"] for row in bad) if bad else None
            early = mean(100 * row["percent_damaged_and_stopped_before_any_change"] / row["percent_damaged"] for row in bad) if bad else None
            found.setdefault(group, {})[check] = {
                "pairs": len(rows),
                "pairs_with_damaged_runs": len(bad),
                "percent_of_the_damaged_runs_stopped": stopped,
                "percent_of_the_damaged_runs_stopped_before_any_change": early,
                "pairs_without_damage_in_any_order_let_through": sum(row[check]["complete"] for row in rows),
                "percent_refused_needlessly": mean(row[check]["percent_refused_needlessly"] for row in rows) if rows else None,
                "turn_taking_runs_refused": sum(row[check]["turn_taking_runs_refused"] for row in rows),
                **({"verdict": verdict(stopped)} if stopped is not None and group in (RISKY, BOOK_ALL_SHOWN) else {}),
            }
    return found


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("run", type=Path, help="folder of a finished live pilot run with its replies")
    folder = parser.parse_args().run
    pilot, jobs = stored_run(folder)
    with ProcessPoolExecutor(min(4, os.cpu_count() or 1)) as pool:
        found = pool.map(report_one, jobs, chunksize=2)
        by_pair = [(pair, [next(found) for _ in pair["sets"]]) for pair in pilot["pairs"]]
    pairs = [{"group": pair["group"], "tasks": pair["tasks"], "together": together(sets), "sets": sets} for pair, sets in by_pair]
    out = {
        "label": "replay of the live pilot, not part of the study's data. Rules: docs/write-checks.md",
        "log_sha256": pilot["log_sha256"],
        "timed_runs_per_pair_and_set": TIMED_RUNS,
        "summary": summary(pairs),
        "pairs": pairs,
    }
    out = json.loads(json.dumps(out), parse_float=lambda number: round(float(number), 1))
    (folder / "write-checks.json").write_text(json.dumps(out, indent=2, sort_keys=True) + "\n")
    print(json.dumps(out["summary"], indent=1))


if __name__ == "__main__":
    main()
