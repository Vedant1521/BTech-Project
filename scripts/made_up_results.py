"""Invented studies: what the result tables would look like for seven different outcomes.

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
from order_study.databases import Database
from result_tables import Row, tables
from run_order_study import Study, stage_answers
from study_together import against_a_filter, compare_all, compare_with_turns, what_was_missed

PAGE = ROOT / "docs/made-up-results.md"
NAME, STUDY = "invented", Study(by_group=False, booking_apart=True, most_requests=300)  # these three belong to the old study plan
FEWEST_PAIRS = STUDY.fewest_live_pairs

# The invented database is as large as WorkBench: 69 templates with ten tasks each. An agent does seven of the ten alone.
TEMPLATES, EACH, DONE = 69, 10, 7
FORETOLD = (0.60, 0.55, 0.50, 0.46, 0.42, 0.39, 0.36, 0.33, 0.30, 0.28, 0.25, 0.22, 0.20, 0.18, 0.16, 0.14, 0.12, 0.10, 0.08, 0.06)  # for the pairs at risk, highest first
BOOKS_TWICE = (4, 11, 16)  # so many of them, by their place in this list, go wrong by a double booking
STOPPED = 0.85  # of the errors, a check refuses a call
WITH_NEWS, NEWS = 14, 0.93  # so many pairs of templates, and how often one of their pairs of tasks gets news
NEEDLESS = 2, 0.75  # the same for calls that a check refuses needlessly
OTHER_TIMES = {"general_times": 0.5, "random_starts": 0.25}


class Outcome(NamedTuple):
    name: str
    gap: float = 0.01  # how many more overlapping runs go wrong than foretold
    spread: float = 0.05  # how far single pairs are off around this
    all_alike: bool = False  # every pair goes wrong equally often, whatever was foretold for it
    pairs: int = 20  # at risk
    after_news: int = 20  # of 1,000 runs with news, so many do damage
    recovered: int = 88  # of 100 runs that go wrong on the way to a refusal, so many end right with the checks
    harmed: tuple[int, int] = (1, 3)  # wrong only because of the checks: of 1,000 runs with news, and of 500 with a needless refusal
    missed: int = 0  # errors in the 200 runs of pairs without risk


OUTCOMES = (
    Outcome("A. All goes well"),
    Outcome("B. Many errors after news", after_news=300, missed=4),
    Outcome("C. Right on average, but not about single pairs", gap=0.0, all_alike=True),
    Outcome("D. Few pairs, so we cannot tell", gap=0.04, spread=0.12, pairs=10),
    Outcome("E. The forecast is wrong", gap=0.18, spread=0.08, missed=9),
    Outcome("F. The checks do as much harm as good", gap=0.055, spread=0.086, recovered=70, harmed=(6, 5)),
    Outcome("G. Hardly any risk", pairs=6, after_news=0),
)


def task(template: int, number: int) -> str:
    return f"t{template:02}-{number}"


KINDS = {task(template, number): f"t{template:02}" for template in range(TEMPLATES) for number in range(EACH)}
DATABASE = Database(
    "WorkBench", NAME, SimpleNamespace(double_bookings=None), "", {one: ("",) for one in KINDS}, 0, lambda _changed: "", lambda *_run: True, kinds=KINDS,  # type: ignore[arg-type]
)


# --- What the runs alone say


def pairs_at_risk(number: int) -> list[tuple[str, str]]:
    """No task twice, and two pairs of each kind. Every other kind is one template with itself."""
    pairs = []
    for place in range(number):
        first, second = place // 2 * 2, place // 2 * 2 + place // 2 % 2
        pairs.append((task(first, 2 * (place % 2)), task(second, 2 * (place % 2) + 1)))
    return pairs


def between_templates(start: int, number: int) -> Iterator[tuple[str, str]]:
    """All pairs of tasks between two neighbouring templates, for so many pairs of templates."""
    for first in range(start, start + 2 * number, 2):
        for one, other in product(range(DONE), repeat=2):
            yield task(first, one), task(first + 1, other)


def forecast_of(outcome: Outcome) -> dict[str, Any]:
    def row(pair: tuple[str, str], **shares: float) -> dict[str, Any]:
        """With general reply times, half as many runs go wrong, and with random starts a quarter."""
        of_all = {**dict.fromkeys(study_after_news.SHARES, 0.0), **shares}
        return {"database": NAME, "tasks": list(pair), **of_all, "beside": {times: {what: part * of_all[what] for what in study_after_news.BESIDE.values()} for times, part in OTHER_TIMES.items()}}

    rows = [
        row(pair, error=chance, refused_in_error=STOPPED * chance, **({"double_booking": chance} if place in BOOKS_TWICE else {"other_error": chance, "refused_other_error": STOPPED * chance}))
        for place, (pair, chance) in enumerate(zip(pairs_at_risk(outcome.pairs), FORETOLD))
    ]
    rows += [row(pair, news=NEWS) for pair in between_templates(24, WITH_NEWS)]
    rows += [row(pair, refused_needlessly=NEEDLESS[1]) for pair in between_templates(24 + 2 * WITH_NEWS, NEEDLESS[0])]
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
    return [
        *({**row, "error": n < errors, "damage": n < damage, "double_booking": n < errors and n % 10 == 0, **cost} for n, row in enumerate(news)),
        *({**row, "error": True, "damage": n % 10 != 0, "double_booking": row["twice"], **cost} for n, row in enumerate(silent)),
    ]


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


# --- The pairs that really run together


def overlapping(outcome: Outcome) -> list[dict[str, Any]]:
    """Each pair is off by the same amount, and by a part of a normal curve that has nothing to do with its forecast."""
    number, foretold = outcome.pairs, FORETOLD[: outcome.pairs]
    runs, rows = STUDY.live_runs // number, []
    off = [NormalDist().inv_cdf((n * 7 % number + 0.5) / number) for n in range(number)]
    for place, (pair, chance) in enumerate(zip(pairs_at_risk(number), foretold)):
        truth = fmean(foretold) + outcome.gap if outcome.all_alike else chance + outcome.gap + outcome.spread * off[place]
        errors, twice = round(runs * min(1.0, max(0.0, truth))), place in BOOKS_TWICE
        rows.append({
            "database": NAME, "tasks": list(pair), "in_the_trial": place % 3 != 0, "runs": runs, "errors": errors, "errors_by_double_booking": errors if twice else 0, "runs_with_news": runs // 5,
            "requests": 9 * runs, "runs_without_news_in_which_an_agent_failed": runs // 20, "forecast": chance, "forecast_of_double_bookings": chance if twice else 0.0, "forecast_of_news": 0.2,
            "with_general_times": chance / 2, "forecast_with_the_times_of_these_runs": chance, "share_in_which_both_do_their_task": 0.95,
        })
    return rows


def in_turn(row: dict[str, Any], turns: int) -> dict[str, Any]:
    """In turn, agents go wrong in one of twenty runs because one fails alone. A pair that books twice also does so in every second turn, because the search hides new meetings."""
    failed, twice = turns // 20, turns // 2 if row["errors_by_double_booking"] else 0
    ends = {"runs": row["runs"], "wrong": min(row["runs"], row["errors"] + row["runs"] // 20), "double_bookings": row["errors_by_double_booking"]}
    return {"database": NAME, "tasks": row["tasks"], "overlapping": ends, "in_turn": {"runs": turns, "wrong": failed + twice, "double_bookings": twice, "with_news": turns // 2, "requests": 2 * turns}}


def pairs_without_risk(outcome: Outcome) -> list[dict[str, Any]]:
    """Forty pairs. In the first twenty, one agent changes a record that the other one touches, and the errors are among them."""
    return [
        {"shares_a_record": n < STUDY.pairs_that_share_a_record, "runs": STUDY.runs_without_risk, "errors": int(n < outcome.missed), "errors_by_double_booking": 0, "runs_with_news": 1, "runs_without_news_in_which_an_agent_failed": 0, "requests": 45}
        for n in range(STUDY.pairs_without_risk)
    ]


def together(outcome: Outcome) -> dict[str, Any]:
    if outcome.pairs < FEWEST_PAIRS:  # the study then leaves out all that belongs to L2
        return {"gate": {NAME: f"not passed: only {outcome.pairs} pairs, and {FEWEST_PAIRS} are needed"}, "summary": {}, "summary_without_risk": {}, "summary_against_a_filter": {}, "summary_of_turns": {}}
    rows = overlapping(outcome)
    turns, calm = [in_turn(row, STUDY.fresh_runs_alone // len(rows)) for row in rows], pairs_without_risk(outcome)
    filtered = {"share_a_record": 450, "share_a_record_and_an_error_is_foretold": outcome.pairs}  # about as in the recorded runs of a good model
    return {
        "gate": {NAME: "passed"}, "summary": {NAME: compare_all(rows)}, "pairs": rows, "summary_without_risk": {NAME: what_was_missed(calm)}, "summary_against_a_filter": {NAME: against_a_filter(rows, calm, filtered)}, "summary_of_turns": {NAME: compare_with_turns(turns)},
    }


# --- The whole study


def study(outcome: Outcome) -> dict[str, dict[str, Any]]:
    """The files that the stages of a real study would leave, as far as the tables need them."""
    rng, forecast = random.Random(f"invented/{outcome.name}"), forecast_of(outcome)
    news, silent = drawn(forecast, "news", STUDY.continued_runs_with_checks, rng), drawn(forecast, "in_error", STUDY.errors_checked, rng)
    refused, needless = drawn(forecast, "refused_in_error", STUDY.refused_in_error, rng), drawn(forecast, "refused_needlessly", STUDY.refused_needlessly, rng)
    went_on = runs_that_went_on(outcome, news, silent)
    with ExitStack() as patches:
        for module in (study_after_news, study_checks):
            patches.enter_context(mock.patch.object(module, "database", lambda _name: DATABASE))  # the program only knows real databases
        stages = {
            "continue": {"summary": {NAME: study_after_news.both_parts(NAME, forecast, went_on)}},
            "checks": {"summary": {NAME: study_checks.what_checks_change(NAME, forecast, runs_with_checks(outcome, news, refused, needless), [row for row in went_on if row["kind"] == "in_error"])}}, "together": together(outcome),
        }
    return {**stages, "answers": stage_answers(SimpleNamespace(names=[NAME], read=stages.__getitem__))}  # type: ignore[arg-type]


def every_study() -> list[Row]:
    with ProcessPoolExecutor(4) as pool:
        return [Row(outcome.name, NAME, stages) for outcome, stages in zip(OUTCOMES, pool.map(study, OUTCOMES))]


def every_table(rows: list[Row]) -> dict[str, str]:
    """By a short name, which also marks its place on the page."""
    return dict(zip(("L1", "L2", "L3", "beside", "filter", "otherwise"), (table.text("Invented outcome") for table in tables(rows)), strict=True))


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
