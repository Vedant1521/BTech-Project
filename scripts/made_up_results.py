"""Invented studies: what the result tables would look like for eight different outcomes.

    PYTHONPATH=src .venv/bin/python scripts/made_up_results.py [--write]

EVERY NUMBER IS INVENTED. The team uses these tables before the freeze to say what would count as a failure
(docs/made-up-results.md). With --write, the tables on that page are replaced.

Only the runs are invented: their number and how they end. The study's own program adds them up, works out the
intervals and gives the verdicts. So this is also a test of whether each outcome can be told from the others.
The rates without news lie near those of the recorded models (docs/recorded-runs.md), so that the tables have a
realistic size. That does not make them results.
"""

import random
import re
import sys
import tempfile
from collections.abc import Iterator
from concurrent.futures import ProcessPoolExecutor
from contextlib import ExitStack
from itertools import product
from pathlib import Path
from statistics import NormalDist, fmean
from types import SimpleNamespace
from typing import Any, NamedTuple
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

import study_after_news
import study_checks
import study_excess
from order_study.databases import Database
from result_tables import Row, tables
from run_order_study import Study, stage_answers
from study_again import compare as compare_again
from study_repairs import CHOSEN, FILTERS, FORETOLD as ALSO_FORETOLD, ONLY_NEWS, SAME_RECORD, TOUCHES, draw_groups, plan_of_sessions
from study_together import against_filters, compare_all, compare_with_turns, what_was_missed

PAGE = ROOT / "docs/made-up-results.md"
NAME, STUDY = "invented", Study(by_group=False, booking_apart=True, most_requests=300)  # these three belong to the old study plan
FEWEST_PAIRS = STUDY.fewest_live_pairs

# The invented database is as large as WorkBench: 69 templates with ten tasks each. An agent does seven of the ten alone.
TEMPLATES, EACH, DONE = 69, 10, 7
FORETOLD = (0.60, 0.55, 0.50, 0.46, 0.42, 0.39, 0.36, 0.33, 0.30, 0.28, 0.25, 0.22, 0.20, 0.18, 0.16, 0.14, 0.12, 0.10, 0.08, 0.06)  # for the pairs at risk, highest first
OTHERS = (0.15, 0.12, 0.10, 0.08, 0.07, 0.06, 0.05)  # L2 has room for 20 pairs, and these are left over
BOOKS_TWICE = (4, 11, 16)  # so many of them, by their place in this list, go wrong by a double booking
STOPPED = 0.85  # of the errors, a check refuses a call
WITH_NEWS, NEWS = 14, 0.93  # so many pairs of templates, and how often one of their pairs of tasks gets news
NEEDLESS = 2, 0.75  # the same for calls that a check refuses needlessly
WITH_NUMBERS, ANOTHER_NUMBER = 20, {"number_then_calls": 0.3, "number_at_the_end": 0.6}  # in so many pairs of templates, and how often, an agent only hears another number of a new record
OTHER_TIMES = {"general_times": 0.5, "random_starts": 0.25}
MATTERS = 0.95  # in so many runs of a pair, the order can matter, if it ever does
GROUPS = {SAME_RECORD: 75, TOUCHES: 356, ONLY_NEWS: 839}  # so many pairs have the middle ones of the 24 recorded models (scripts/size_without_risk.py)
CHANGES = 2.8  # so many calls of a run does a check look at
SAYS = ("Book a meeting at the first time I'm free.", "Schedule a meeting at 10:00 on Friday.", "Move my next meeting by an hour.")  # the templates take turns


class Outcome(NamedTuple):
    name: str
    gap: float = 0.01  # how many more overlapping runs go wrong than foretold
    spread: float = 0.05  # how far single pairs are off around this
    all_alike: bool = False  # every pair goes wrong equally often, whatever was foretold for it
    pairs: int = 20  # at risk
    after_news: int = 20  # of 1,000 runs with news, so many do damage
    in_turn: int = 10  # of 1,000 turns of the same agents, so many end wrong
    recovered: int = 88  # of 100 runs that go wrong on the way to a refusal, so many end right with the checks
    harmed: tuple[int, int] = (1, 3)  # wrong only because of the checks: of 1,000 runs with news, and of 500 with a needless refusal
    missed: int = 0  # errors in the runs of pairs without a foretold error, each in another pair
    another_number: int = 0  # of 150 agents that only hear another number and still have something to do, so many then do damage
    machines: float = 0.02  # every second machine is off by so much more, and the others by so much less
    again: int = 31  # of 100 runs that go on a second time from their first news, so many end wrong. Then it were 30


OUTCOMES = (
    Outcome("A. All goes well"),
    Outcome("B. Many errors after news", after_news=300, missed=4, another_number=3),
    Outcome("C. Right on average, but not about single pairs", gap=0.0, all_alike=True),
    Outcome("D. Few pairs, so we cannot tell", gap=0.04, spread=0.12, pairs=10),
    Outcome("E. The forecast is wrong", gap=0.18, spread=0.08, missed=9, again=48),
    Outcome("F. The checks do as much harm as good", gap=0.055, spread=0.086, recovered=70, harmed=(6, 5)),
    Outcome("G. Hardly any risk", pairs=6, after_news=0),
    Outcome("H. Much damage, but agents in turn do no better", after_news=300, in_turn=400, missed=4),
)


def task(template: int, number: int) -> str:
    return f"t{template:02}-{number}"


KINDS = {task(template, number): f"t{template:02}" for template in range(TEMPLATES) for number in range(EACH)}
DATABASE = Database(
    "WorkBench", NAME, SimpleNamespace(double_bookings=None), "", {one: (SAYS[int(kind[1:]) % 3],) for one, kind in KINDS.items()}, 0, lambda _changed: "", lambda *_run: True, kinds=KINDS,  # type: ignore[arg-type]
)


# --- What the runs alone say


def pairs_at_risk(number: int) -> list[tuple[str, str]]:
    """No task twice, and two pairs of each kind. Every other kind is one template with itself."""
    pairs = []
    for place in range(number):
        first, second = place // 2 * 2, place // 2 * 2 + place // 2 % 2
        pairs.append((task(first, 2 * (place % 2)), task(second, 2 * (place % 2) + 1)))
    return pairs


def left_over(outcome: Outcome) -> list[tuple[tuple[str, str], float]]:
    """If there are enough pairs at risk for L2, some are left over. They are a third pair of the first kinds."""
    return [((task(2 * n, 4), task(2 * n + n % 2, 5)), chance) for n, chance in enumerate(OTHERS)] if outcome.pairs == STUDY.live_pairs else []


def between_templates(start: int, number: int, apart: int = 1) -> Iterator[tuple[str, str]]:
    """All pairs of tasks between two neighbouring templates, or two that are further apart, for so many pairs of templates."""
    for first in range(start, start + 2 * number, 2):
        for one, other in product(range(DONE), repeat=2):
            yield task(first, one), task(first + apart, other)


def forecast_of(outcome: Outcome) -> dict[str, Any]:
    def row(pair: tuple[str, str], **shares: float) -> dict[str, Any]:
        """With general reply times, half as many runs go wrong, and with random starts a quarter."""
        of_all = {**dict.fromkeys(study_after_news.SHARES, 0.0), **shares}
        return {"database": NAME, "tasks": list(pair), **of_all, "beside": {times: {what: part * of_all[what] for what in study_after_news.BESIDE.values()} for times, part in OTHER_TIMES.items()}}

    rows = [
        row(pair, error=chance, refused_in_error=STOPPED * chance, order_can_matter=MATTERS, **({"double_booking": chance} if place in BOOKS_TWICE else {"other_error": chance, "refused_other_error": STOPPED * chance}))
        for place, (pair, chance) in enumerate([*zip(pairs_at_risk(outcome.pairs), FORETOLD), *left_over(outcome)])
    ]
    rows += [row(pair, news=NEWS, order_can_matter=MATTERS) for pair in between_templates(24, WITH_NEWS)]
    rows += [row(pair, refused_needlessly=NEEDLESS[1], order_can_matter=MATTERS) for pair in between_templates(24 + 2 * WITH_NEWS, NEEDLESS[0])]
    rows += [row(pair, **ANOTHER_NUMBER) for pair in between_templates(24, WITH_NUMBERS, apart=3)]
    return {
        "tasks": {NAME: [task(template, number) for template in range(TEMPLATES) for number in range(DONE)]},
        "right_alone": {NAME: {one: [3 if int(one[-1]) < DONE else 0, 3] for one in KINDS}}, "pairs": rows,
    }


# --- The drawn runs


def drawn(forecast: dict[str, Any], kind: str, number: int, rng: random.Random) -> list[dict[str, Any]]:
    """So many runs of one kind, each as often as it counts."""
    rows = [row for row in forecast["pairs"] if row["error" if kind == "in_error" else kind]]
    some = rng.choices(rows, [row["error" if kind == "in_error" else kind] for row in rows], k=number)
    return [{"kind": kind, "database": NAME, "tasks": row["tasks"], "twice": bool(row["double_booking"]), "notes": []} for row in some]


def runs_that_went_on(outcome: Outcome, news: list[dict[str, Any]], silent: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The first ones go wrong. After news, one in five errors leaves the records of a turn, and one in ten books twice. Of the errors without news, one in ten leaves the records of a turn."""
    damage, errors = outcome.after_news, outcome.after_news * 5 // 4
    cost = {"requests": 3, "requests_for_the_turns": 2, "requests_of_the_whole_run": 9}

    def if_replies_are_slower(n: int, seconds: float) -> dict[str, bool]:
        """The sooner the replies after news come, the more often both agents overlook each other: by 4% for every second."""
        much = 1 - 0.04 * seconds
        return {"other_order": n % 20 < 2 * abs(seconds), "error": n < round(errors * much), "damage": n < round(damage * much)}

    return [
        *({
            **row, "error": n < errors, "damage": n < damage, "double_booking": n < errors and n % 10 == 0, **cost,
            "with_other_times": {f"{seconds:+g}": if_replies_are_slower(n, seconds) for seconds in study_after_news.OTHER_TIMES}, "requests_for_other_times": 1,
        } for n, row in enumerate(news)),
        *({**row, "error": True, "damage": n % 10 != 0, "double_booking": row["twice"], **cost} for n, row in enumerate(silent)),
    ]


def runs_with_another_number(outcome: Outcome, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """If A6 is wrong, then for agents that still have something to do."""
    return [{**row, **dict.fromkeys(("error", "damage"), row["kind"] == "number_then_calls" and n < outcome.another_number), "double_booking": False, "requests": 2, "requests_for_the_turns": 0} for n, row in enumerate(rows)]


def runs_with_checks(outcome: Outcome, news: list[dict[str, Any]], in_error: list[dict[str, Any]], needless: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The same runs with and without checks. After news, the checks repair one damage in ten. They refuse a call in one of ten runs with news, and in all runs of the other two kinds."""
    found = []
    for rows, wrong, better, worse, refused in ((news, outcome.after_news, outcome.after_news // 10, outcome.harmed[0], 100), (in_error, 90, outcome.recovered, 0, 100), (needless, 0, 0, outcome.harmed[1], 500)):
        for n, row in enumerate(rows):
            without, harmed = n < wrong, wrong <= n < wrong + worse
            with_checks, touched = harmed or better <= n < wrong, n < better or harmed or n < refused
            found.append({
                **row, "wrong_without": without, "wrong_with": with_checks, "double_booking_without": without and n % 10 == 0, "double_booking_with": with_checks and n % 10 == 0, "refusals": int(touched),
                "replies_without": 9, "replies_with": 9 + (2 + n % 2 if touched else 0), "requests_without": 3, "requests_with": 5 if touched else 0, "requests_for_the_turns": 2,
            })
    return found


# --- The same agents in turn


def how_all_orders_end(outcome: Outcome, went_on: list[dict[str, Any]]) -> dict[str, Any]:
    """For L1b. Without news, agents in turn are right, so there each foretold error is one more. A few pairs get news only in a turn. If an agent fails alone, every order ends wrong."""
    alone = {one: [int(one[-1]) < DONE] * 3 for one in KINDS}  # each agent does its task always or never

    def row(pair: tuple[str, str], known: float = 0.0, twice: bool = False, **weights: float) -> dict[str, Any]:
        """In a pair that has news in a turn only, every run can depend on the order."""
        kinds = tuple(weights.get(name, 0.0) for name in ("news", "turn", "failed"))
        news = (kinds[0] + kinds[2], sum(kinds), sum(kinds))
        return {"tasks": list(pair), "combinations": [study_excess.Combination(a, b, kinds, (known, 0.0 if twice else known), news, max(MATTERS, *news)) for a, b in product(range(3), repeat=2)]}  # type: ignore[arg-type]

    only_in_turn = list(between_templates(24 + 2 * (WITH_NEWS + NEEDLESS[0]), 3))
    fail = [(task(first, one), task(first + 1, other)) for first in range(24, 24 + 2 * WITH_NEWS, 2) for one, other in product(range(EACH), repeat=2) if max(one, other) >= DONE]
    pairs = [row(pair, chance, twice=place in BOOKS_TWICE) for place, (pair, chance) in enumerate([*zip(pairs_at_risk(outcome.pairs), FORETOLD), *left_over(outcome)])]
    pairs += [row(pair, news=NEWS) for pair in between_templates(24, WITH_NEWS)] + [row(pair) for pair in between_templates(24 + 2 * WITH_NEWS, NEEDLESS[0])] + [row(pair, turn=1.0) for pair in only_in_turn] + [row(pair, failed=NEWS) for pair in fail]

    def ends(kind: str, pair: list[str], n: int, wrong: tuple[bool, bool, bool], twice: bool = False) -> dict[str, Any]:
        three = [(one, one and not (twice and place == 0)) for place, one in enumerate(wrong)]
        news = [kind != study_excess.TURN, True, True]
        return {
            "kind": kind, "tasks": pair, "sets": (n % 3, n // 3 % 3), "wrong": list(wrong), "news": news, **dict(zip(study_excess.MEASURES, study_excess.difference(three))),
            **dict(zip(study_excess.AFTER_NEWS, study_excess.difference([one if new else None for one, new in zip(three, news)]))), "requests_when_overlapping": 3, "requests_in_turn": 5,
        }

    def in_turn(n: int) -> tuple[bool, bool]:
        """Spread over the runs, and not the same ones in both orders."""
        return (7 * n + 3) % 1000 < outcome.in_turn, (11 * n + 5) % 1000 < outcome.in_turn

    drawn = [ends(study_excess.OVERLAP, one["tasks"], n, (one["error"], *in_turn(n)), one["double_booking"]) for n, one in enumerate([one for one in went_on if one["kind"] == "news"][:: STUDY.continued_runs_with_checks // STUDY.news_runs_also_in_turn])]  # the invented errors come first in this list, so take every second run
    drawn += [ends(study_excess.TURN, list(only_in_turn[n % len(only_in_turn)]), n, (False, *in_turn(n))) for n in range(STUDY.runs_with_news_only_in_a_turn)]
    drawn += [ends(study_excess.FAILED, list(fail[n % len(fail)]), n, (True, True, True)) for n in range(STUDY.runs_after_a_failure_alone)]
    return study_excess.excess(NAME, alone, pairs, drawn)


# --- The pairs that really run together


def in_sessions(rates: list[float], runs: list[int], later: int) -> list[int]:
    """Whole errors, whose sum is right after every session. `later` moves the places where the sum jumps, or all pairs would jump in the same sessions."""
    sessions, found, due, given = len(runs), [0] * len(runs), 0.0, 0
    for n in range(sessions):
        session = (n + later) % sessions
        due += rates[session] * runs[session]
        found[session] = min(runs[session], max(0, round(due) - given))
        given += found[session]
    return found


def overlapping(outcome: Outcome) -> list[dict[str, Any]]:
    """Each pair is off by the same amount, and by a part of a normal curve that has nothing to do with its forecast. So is every machine."""
    number, foretold, plan = outcome.pairs, FORETOLD[: outcome.pairs], plan_of_sessions(outcome.pairs, sessions=STUDY.sessions, together=STUDY.live_runs)
    rows, off = [], [NormalDist().inv_cdf((n * 7 % number + 0.5) / number) for n in range(number)]
    for place, (pair, chance) in enumerate(zip(pairs_at_risk(number), foretold)):
        truth = fmean(foretold) + outcome.gap if outcome.all_alike else chance + outcome.gap + outcome.spread * off[place]
        runs = [session.together[place] for session in plan]
        ends = in_sessions([min(1.0, max(0.0, truth + (-1) ** session * outcome.machines)) for session in range(STUDY.sessions)], runs, place)
        errors, twice = sum(ends), place in BOOKS_TWICE
        rows.append({
            "database": NAME, "tasks": list(pair), "group": CHOSEN, **dict.fromkeys(FILTERS, True), "in_the_trial": place % 3 != 0, "runs": sum(runs), "errors": errors, "errors_by_double_booking": errors if twice else 0,
            "runs_with_news": sum(runs) // 5, "requests": 9 * sum(runs), "runs_without_news_in_which_an_agent_failed": sum(runs) // 20, "forecast": chance, "forecast_of_double_bookings": chance if twice else 0.0,
            "forecast_of_news": 0.2, "with_general_times": chance / 2, "forecast_with_the_times_of_these_runs": chance, "share_in_which_both_do_their_task": 0.95,
            "sessions": [{"forecast": chance, "forecast_of_news": 0.2, "runs": some, "errors": wrong, "runs_with_news": some // 5} for some, wrong in zip(runs, ends)],
        })
    return rows


def in_turn(row: dict[str, Any], turns: int) -> dict[str, Any]:
    """In turn, agents go wrong in one of twenty runs because one fails alone. A pair that books twice also does so in every second turn, because the search hides new meetings."""
    failed, twice = turns // 20, turns // 2 if row["errors_by_double_booking"] else 0
    ends = {"runs": row["runs"], "wrong": min(row["runs"], row["errors"] + row["runs"] // 20), "double_bookings": row["errors_by_double_booking"]}
    return {"database": NAME, "tasks": row["tasks"], "overlapping": ends, "in_turn": {"runs": turns, "wrong": failed + twice, "double_bookings": twice, "with_news": turns // 2, "requests": 2 * turns}}


def pairs_beside(outcome: Outcome) -> tuple[list[dict[str, Any]], dict[str, int], dict[str, int]]:
    """Forty pairs, the sizes of their groups, and how many pairs each filter keeps. Errors that nobody foretold are in pairs with a common record, by turns in both groups of this kind."""
    also = left_over(outcome)
    every = [{name: True} for name, size in {CHOSEN: outcome.pairs, ALSO_FORETOLD: len(also), **GROUPS}.items() for _pair in range(size)]
    drawn = draw_groups(every, STUDY.pairs_of_each_group, random.Random(f"invented/{outcome.name}/beside"))
    sizes, rows = {name: size for name, (size, _some) in drawn.items()}, []
    for name, (_size, some) in drawn.items():
        for n in range(len(some) if name != CHOSEN else 0):
            first = also[n][1] if name == ALSO_FORETOLD else 0.0
            nobody_foretold = {SAME_RECORD: n < (outcome.missed + 1) // 2, TOUCHES: n < outcome.missed // 2}.get(name, False)
            rows.append({
                "group": name, SAME_RECORD: name in (ALSO_FORETOLD, SAME_RECORD), TOUCHES: name != ONLY_NEWS, "first_forecast": first, "runs": STUDY.runs_beside, "errors": round(STUDY.runs_beside * (first + outcome.gap)) if first else int(nobody_foretold),
                "errors_by_double_booking": 0, "runs_with_news": 1, "runs_without_news_in_which_an_agent_failed": 0, "requests": 45,
            })
    both_change = outcome.pairs + len(also) + GROUPS[SAME_RECORD]
    return rows, sizes, {TOUCHES: both_change + GROUPS[TOUCHES], SAME_RECORD: both_change}


def together(outcome: Outcome) -> dict[str, Any]:
    if outcome.pairs < FEWEST_PAIRS:  # the study then leaves out all that belongs to L2
        return {"gate": {NAME: f"not passed: only {outcome.pairs} pairs, and {FEWEST_PAIRS} are needed"}, "summary": {}, "summary_beside": {}, "summary_against_filters": {}, "summary_of_turns": {}}
    rows, (others, sizes, kept) = overlapping(outcome), pairs_beside(outcome)
    turns = [in_turn(row, STUDY.fresh_runs_alone // len(rows)) for row in rows]
    return {
        "gate": {NAME: "passed"}, "summary": {NAME: compare_all(rows, [*range(STUDY.sessions)], STUDY)}, "pairs": rows, "summary_beside": {NAME: what_was_missed(others)}, "pairs_beside": others,
        "summary_against_filters": {NAME: against_filters(rows, others, sizes, kept)}, "summary_of_turns": {NAME: compare_with_turns(turns)},
    }


def twice_from_the_news(outcome: Outcome) -> dict[str, Any]:
    """Our server needs longer for the first reply after news if it has to read the history again."""
    if outcome.pairs < FEWEST_PAIRS:
        return {"summary": {}}
    pairs = pairs_at_risk(outcome.pairs)
    return {"summary": {NAME: compare_again([{
        "tasks": list(pairs[n % len(pairs)]), "wrong_then": (7 * n + 3) % 100 < 30, "wrong_again": (11 * n + 5) % 100 < outcome.again, "double_booking_then": False, "double_booking_again": False,
        "seconds_then": 1.5 + n % 5 / 10, "seconds_again": 3.5 + n % 7 / 10, "requests": 3,
    } for n in range(STUDY.runs_again)])}}


# --- The whole study


def study(outcome: Outcome) -> dict[str, dict[str, Any]]:
    """The files that the stages of a real study would leave, as far as the tables need them."""
    rng, forecast = random.Random(f"invented/{outcome.name}"), forecast_of(outcome)
    news, silent = drawn(forecast, "news", STUDY.continued_runs_with_checks, rng), drawn(forecast, "in_error", STUDY.errors_checked, rng)
    refused, needless = drawn(forecast, "refused_in_error", STUDY.refused_in_error, rng), drawn(forecast, "refused_needlessly", STUDY.refused_needlessly, rng)
    numbers = [row for kind, number in (("number_then_calls", STUDY.another_number_then_calls), ("number_at_the_end", STUDY.another_number_at_the_end)) for row in drawn(forecast, kind, number, rng)]
    went_on = runs_that_went_on(outcome, news, silent)
    with ExitStack() as patches:
        for module in (study_after_news, study_checks, study_excess):
            patches.enter_context(mock.patch.object(module, "database", lambda _name: DATABASE))  # the program only knows real databases
        stages = {
            "continue": {"summary": {NAME: study_after_news.both_parts(NAME, forecast, [*went_on, *runs_with_another_number(outcome, numbers)])}},
            "excess": {"summary": {NAME: how_all_orders_end(outcome, went_on)}},
            "checks": {"summary": {NAME: study_checks.what_checks_change(NAME, forecast, runs_with_checks(outcome, news, refused, needless), [row for row in went_on if row["kind"] == "in_error"], CHANGES)}},
            "choose": {"left_out": []}, "together": together(outcome), "again": twice_from_the_news(outcome),
        }
        with tempfile.TemporaryDirectory() as folder:  # the program looks which files are there
            for stage in stages:
                (Path(folder) / f"{stage}.json").touch()
            answers = stage_answers(SimpleNamespace(names=[NAME], read=stages.__getitem__, out=Path(folder)))  # type: ignore[arg-type]
    return {**stages, "answers": answers}


def every_study() -> list[Row]:
    with ProcessPoolExecutor(4) as pool:
        return [Row(outcome.name, NAME, stages) for outcome, stages in zip(OUTCOMES, pool.map(study, OUTCOMES))]


def every_table(rows: list[Row]) -> dict[str, str]:
    """By a short name, which also marks its place on the page."""
    return dict(zip(("L1", "L1b", "L2", "L3", "costs", "beside", "filters", "assumptions", "otherwise"), (table.text("Invented outcome") for table in tables(rows)), strict=True))


def with_tables(page: str, rows: list[Row]) -> str:
    for name, text in every_table(rows).items():
        page, found = re.subn(rf"(<!-- invented: {name} -->\n)(?:(?!<!--).)*(<!-- end -->)", lambda place, text=text: f"{place[1]}{text}\n{place[2]}", page, flags=re.DOTALL)  # type: ignore[misc]
        if found != 1:
            raise SystemExit(f"{PAGE.name} has {found} places for the table {name}")
    return page


def main() -> None:
    if "--write" in sys.argv:
        PAGE.write_text(with_tables(PAGE.read_text(encoding="utf-8"), every_study()), encoding="utf-8")
    else:
        print("EVERY NUMBER IS INVENTED\n\n" + "\n\n".join(every_table(every_study()).values()))


if __name__ == "__main__":
    main()
