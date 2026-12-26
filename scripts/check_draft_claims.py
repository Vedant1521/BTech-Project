"""Checks that the strict review of our paper draft asked for (paper/reviews, step 5.13). No model is asked.

    PYTHONHASHSEED=0 PYTHONPATH=src python scripts/check_draft_claims.py runs/recorded-runs/draft-checks.json

1. **Pairs that share nothing.** The study of public runs never ran the pairs of agents whose logs share no written
   record. It took from the logs that order cannot matter there, and that is nearly all pairs. So we draw such pairs
   at random and follow every order of their calls, without using the logs. Rule, fixed before the first run: if one
   order changes a reply or the final records, a log has a gap, and the public runs have to be counted again.
   To see that this test can raise an alarm, it also gets pairs that do share a written record. There it must find
   every pair in which order matters by the program of the study. It may raise an alarm in a few more, because it does
   not translate the numbers of new records, and because it compares the records on the way and not only at the end.
2. **The chance in a pair at risk, on other runs.** The same runs picked the pairs and measured the chance, which can
   make it too high. So for every model that picks a pair, we take the chance of the other models that did it right.
3. **"Every model is at risk"** says little if only one or two models did both tasks right. So we count them.
4. **How sure is "no relation"?** The interval of a rank correlation (Bonett and Wright, 2000).
"""
from __future__ import annotations

import json
import math
import os
import random
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from statistics import fmean, median
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

import study_recorded_runs as study
from measure_original_tasks import WORKERS
from measure_search_cost import save
from order_study.databases import Database, database
from study_orders import share_a_written_record

SEED = "draft-checks/1"
DRAWN = {"workbench": 10_000}  # pairs that share nothing. WorkBench carries the main result
DRAWN_ELSEWHERE = 2_000
CONTROLS = 300  # pairs that do share a written record, for every database
SOURCE = ROOT / "runs" / "recorded-runs"
NOTHING, NUMBERS, REPLY, RECORDS = "nothing", "only the numbers or places of new records", "a reply", "the records"


# --- 1. Pairs that share nothing


def what_order_changes(source: Database, one: study.Alone, other: study.Alone) -> str:
    """Every order of the calls of two agents. The logs are not used, so a gap in them shows.

    The agents have made `made` and `others` calls. If all is well, the records then do not depend on the order in
    which they did. So it is enough to come to each such point from both sides. If only the number of a new record
    or its place in a list differs, we go on from one of the sides, because the study takes a number for a mere name.
    """
    tools, found = source.tools, NOTHING
    runs = (one, other)

    def step(who: int, made: int, changed: Any) -> Any:
        reply = tools.call(changed, *runs[who].run.calls[made])
        return reply.changed if tools.told(reply) == runs[who].run.told[made] else None

    row: list[Any] = [{}]
    for call in range(len(other.run.calls)):
        row.append(step(1, call, row[-1]))
    for made in range(len(one.run.calls)):
        below = [step(0, made, row[0])]
        for others in range(1, len(row)):
            down, right = step(0, made, row[others]), step(1, others - 1, below[-1])
            if down is None or right is None:
                return REPLY
            if not tools.same_records(down, right):
                if source.result(down) != source.result(right):
                    return RECORDS
                found = NUMBERS
            below.append(down)
        row = below
    return found


def draw(name: str, number: int, runs: study.Runs, share: bool = False) -> tuple[list[tuple[int, int]], Counter[str]]:
    """Two runs of one model in different tasks that share no written record, or do. At least one of them changed something."""
    source, chance = database(name), random.Random(f"{SEED}/{name}/{share}")
    of: dict[str, dict[str, list[int]]] = defaultdict(lambda: defaultdict(list))
    for (where, task), members in sorted(runs.of.items()):
        if where == name:
            for member in members:
                of[member.model][task].append(member.alone)
    found, tried = [], Counter()  # type: ignore[var-annotated]
    models = sorted(of)
    while len(found) < number:
        tried["tries"] += 1
        tasks = of[chance.choice(models)]
        one, other = chance.sample(sorted(tasks), 2)
        if frozenset((one, other)) in source.same_job:
            continue
        a, b = chance.choice(tasks[one]), chance.choice(tasks[other])
        tried["different tasks"] += 1
        shares = share_a_written_record(runs.alone[a].run, runs.alone[b].run)
        tried["share nothing"] += not shares
        if shares != share:
            continue
        if all(runs.alone[run].records[-1] == runs.alone[run].records[0] for run in (a, b)):
            continue  # neither changed anything, so nothing can happen
        found.append((a, b))
    return found, tried


def look(job: tuple[str, list[tuple[int, int]]]) -> list[str]:
    name, some = job
    return [what_order_changes(database(name), study.RUNS.alone[a], study.RUNS.alone[b]) for a, b in some]


def compare(job: tuple[str, list[tuple[int, int]]]) -> list[tuple[bool, bool]]:
    """Does order matter? What this test says, and what the program of the study says."""
    name, some = job
    source, found = database(name), look(job)
    return [
        (what in (REPLY, RECORDS), bool(study.two_agents(source, study.RUNS.alone[a], study.RUNS.alone[b], False, lambda _kind: [], lambda: None).get("meets")))
        for what, (a, b) in zip(found, some)
    ]


def in_parts(drawn: dict[str, list[tuple[int, int]]]) -> list[tuple[str, list[tuple[int, int]]]]:
    return [(name, some[n : n + 50]) for name, some in drawn.items() for n in range(0, len(some), 50)]


def pairs_that_share_nothing(runs: study.Runs, share_of_the_pairs: float = 1.0) -> tuple[dict[str, Any], dict[str, Any]]:
    """The test, and the same test on pairs that do share something."""
    names = list(dict.fromkeys(name for name, _task in sorted(runs.of)))
    drawn = {name: draw(name, round(share_of_the_pairs * DRAWN.get(name, DRAWN_ELSEWHERE)), runs) for name in names}
    controls = {name: draw(name, round(share_of_the_pairs * CONTROLS), runs, share=True)[0] for name in names}
    outcomes: dict[str, Counter[str]] = defaultdict(Counter)
    said: dict[str, Counter[tuple[bool, bool]]] = defaultdict(Counter)
    with ProcessPoolExecutor(WORKERS, initializer=study.take, initargs=(runs,)) as pool:
        for (name, _some), found in zip(jobs := in_parts({name: some for name, (some, _tried) in drawn.items()}), pool.map(look, jobs)):
            outcomes[name].update(found)
        for (name, _some), both in zip(jobs := in_parts(controls), pool.map(compare, jobs)):
            said[name].update(both)
    return {
        name: {
            "pairs": len(some), "different_pairs_of_runs": len(set(some)), "calls_of_both_agents": sum(len(runs.alone[run].run.calls) for pair in some for run in pair),
            "order_changes": {what: outcomes[name][what] for what in (NOTHING, NUMBERS, REPLY, RECORDS)},
            "share_of_random_pairs_that_share_nothing": tried["share nothing"] / tried["different tasks"],
            "at_most_with_95_percent": 1 - 0.05 ** (1 / len(some)) if outcomes[name][NOTHING] == len(some) else None,
        }
        for name, (some, tried) in drawn.items()
    }, {
        name: {"pairs": len(controls[name]), "order_matters": said[name][True, True], "only_this_test_says_so": said[name][True, False], "only_the_study_says_so": said[name][False, True]}
        for name in names
    }


# --- 2 to 4. From the stored report


def on_other_models(pairs: list[dict[str, Any]]) -> dict[str, Any]:
    """The mean of the models, as in the paper. A model that did both tasks right and is not named has no error there."""
    own, others, alone = defaultdict(list), defaultdict(list), 0
    for pair in pairs:
        chances, able = pair["chance"], pair["right_alone"]
        for model, chance in chances.items():
            own[model].append(chance)
            if able > 1:
                others[model].append((sum(chances.values()) - chance) / (able - 1))
            else:
                alone += 1
    average = {name: fmean(map(fmean, some.values())) for name, some in (("own", own), ("others", others))}
    return {"cases": sum(map(len, own.values())), "cases_that_no_other_model_can_check": alone, "chance": average["own"], "chance_of_the_other_models": average["others"]}


def interval_of_a_rank_correlation(found: float, number: int) -> list[float]:
    wide = 1.959964 * math.sqrt((1 + found**2 / 2) / (number - 3))
    return [math.tanh(math.atanh(found) - wide), math.tanh(math.atanh(found) + wide)]


def from_the_report() -> dict[str, Any]:
    pairs = [pair for pair in json.loads((SOURCE / "pairs-at-risk.json").read_text(encoding="utf-8")) if pair["database"] == "workbench"]
    better = json.loads((SOURCE / "report.json").read_text(encoding="utf-8"))["better_models"]
    twice = [pair for pair in pairs if pair["what_is_wrong"] == [study.TWICE]]
    every = [pair["right_alone"] for pair in pairs if len(pair["chance"]) == pair["right_alone"]]
    return {
        "chance_in_a_pair_at_risk": {"all": on_other_models(pairs), "double bookings": on_other_models(twice), "all other errors": on_other_models([pair for pair in pairs if pair not in twice])},
        "pairs_in_which_every_model_is_at_risk": {
            "pairs": len(every), "median_of_the_models_that_did_both_right": median(every), "with_one_or_two_models": sum(number <= 2 for number in every),
        },
        "rank_correlation": {
            name: {"correlation": found["correlation"], "interval_95": interval_of_a_rank_correlation(found["correlation"], found["models"])}
            for name, found in ((name, better[name]["at_risk"]) for name in ("all_pairs", "common_pairs"))
        },
    }


def main() -> None:
    if os.getenv("PYTHONHASHSEED") != "0":
        raise SystemExit("Set PYTHONHASHSEED=0 so runs are comparable")
    out = Path(sys.argv[1])
    with ProcessPoolExecutor(WORKERS) as pool:
        runs, _counts = study.everything(pool, (study.WORKBENCH, study.AGENTDOJO, study.TAU2))
    apart, controls = pairs_that_share_nothing(runs)
    found = {"pairs_that_share_nothing": apart, "pairs_that_share_something": controls, **from_the_report()}
    save(out, Path(__file__), {"settings": {"seed": SEED}, **found})
    if any(row["order_changes"][NOTHING] < row["pairs"] for row in found["pairs_that_share_nothing"].values()):
        raise SystemExit("Order changes something although the logs share nothing. A log has a gap, so the public runs have to be counted again")


if __name__ == "__main__":
    main()
