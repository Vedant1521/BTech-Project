"""Read one pair of live agents: what both did and said when a run ended in a way that taking turns never gives.

With --setting it reads a run with write checks, and then also shows every run in which a check refused something.
The protocols ask a person to read these runs. The output holds replies of the model, so keep it on this machine.

    PYTHONHASHSEED=0 PYTHONPATH=src python scripts/read_live_pair.py runs/live-pilot/inkling calendar-26 calendar-29
    PYTHONHASHSEED=0 PYTHONPATH=src python scripts/read_live_pair.py runs/live-checks/inkling calendar-26 calendar-29 --pilot runs/live-pilot/inkling --setting "two checks"
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from collections import Counter, deque
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from live_agents.task_agent import OneReplyPerSet, TaskAgent
import run_live_checks as checks
from run_live_pilot import SEED, TIMED_RUNS, Job, LiveOrders, Stored, replay, right_results
from workflow_specs.write_checks import REFUSALS


def path_to(orders: LiveOrders, end: str) -> list[int]:
    """Which agent acts at each step, in one of the shortest orders that lead to this final state."""
    came: dict[str, tuple[str, int] | None] = {orders.start: None}
    waiting = deque([orders.start])
    while waiting:
        state = waiting.popleft()
        for agent, move in orders.moves[state].items():
            if move.after not in came:
                came[move.after] = (state, agent)
                waiting.append(move.after)
    steps: list[int] = []
    step = came[end]
    while step:
        state, agent = step
        steps.append(agent)
        step = came[state]
    return steps[::-1]


class Listener:
    """Passes on the stored replies and remembers the last one."""

    def __init__(self, model: OneReplyPerSet) -> None:
        self.model, self.last = model, {}

    def reply(self, *args: Any) -> dict[str, Any]:
        self.last = self.model.reply(*args)
        return self.last

    def last_words(self, agent: TaskAgent, told: list[str]) -> str:
        """The message with which the agent finished after these tool replies."""
        agent.steps.pop(tuple(told), None)  # so that it asks for all its replies again
        agent.step(told)
        return self.last["message"].get("content") or "(nothing)"


def show(stored: Stored | checks.Stored, pair: Job, reply_set: int, length: int, setting: str = checks.NO_CHECK) -> None:
    listener = Listener(replay(stored) if isinstance(stored, Stored) else checks.replay(stored))
    orders = checks.every_order(listener, setting, pair, reply_set)
    source, right, results = orders.source, right_results(pair), dict(orders.ends)
    rng = random.Random(f"{SEED}/{pair}/{reply_set}")
    orders.ends = {state: state for state in results}  # a timed run then gives its final state
    often = Counter(orders.timed_run(rng)[0] for _ in range(TIMED_RUNS))
    print(f"\n=== {pair[0]}: {pair[1]} with {pair[2]}, reply set {reply_set}, {setting}")
    for name, task in zip("AB", pair[1:]):
        print(f"Task {name}: {source.texts[task]}")
    never = {state for state in results if results[state] not in orders.in_turn}
    refused = {state for state in results if any(set(told) & set(REFUSALS.values()) for _made, told in json.loads(state)[1:])}
    if not never:
        print("No order ends in a result that taking turns never gives.")
    for state in sorted(never | refused, key=lambda state: (state not in never, -often[state])):
        agents = json.loads(state)[1:]
        print(f"\n--- {100 * often[state] / TIMED_RUNS:.1f}% of the timed runs end like this. Taking turns {'never gives' if state in never else 'also gives'} this result. "
              f"{'Right' if results[state] in right else 'Not right'} by the benchmark's answers")
        done = [0, 0]
        for who in path_to(orders, state):
            told = agents[who][1]
            name, arguments = orders.agents[who].step(told[: done[who]]).call or ("", {})
            print(f"{'AB'[who]}: {name}({', '.join(f'{key}={value!r}' for key, value in arguments.items())}) -> {told[done[who]][:length]}")
            done[who] += 1
        for who in (0, 1):
            print(f"{'AB'[who]} says: {listener.last_words(orders.agents[who], agents[who][1])}")
        print("Changed records:", json.dumps(orders.changed(state))[:2000])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("run", type=Path, help="folder of a live pilot run with its replies")
    parser.add_argument("tasks", nargs="*", help="two tasks. Without them, every pair of the report")
    parser.add_argument("--set", type=int, help="only this reply set")
    parser.add_argument("--length", type=int, default=300, help="characters to print of each tool reply")
    parser.add_argument("--setting", choices=checks.SETTINGS, default=checks.NO_CHECK, help="for a run of scripts/run_live_checks.py")
    parser.add_argument("--pilot", type=Path, help="the pilot run that such a run continues")
    args = parser.parse_args()
    settings = json.loads((args.run / "settings.json").read_text())
    log, model, options = args.run / "replies.jsonl", settings["model"], json.dumps(settings["options"])
    stored = checks.Stored(log, args.pilot / "replies.jsonl", model, options, 0) if args.pilot else Stored(log, model, options, 0)
    for pair in json.loads((args.run / "report.json").read_text())["pairs"]:
        if not args.tasks or set(pair["tasks"]) == set(args.tasks):
            for reply_set in range(len(pair["sets"])) if args.set is None else [args.set]:
                show(stored, (pair["group"], *pair["tasks"]), reply_set, args.length, args.setting)


if __name__ == "__main__":
    main()
