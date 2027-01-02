"""The result tables of the live study, from the files that its stages leave (rules: docs/order-study-rules-draft.md).

    PYTHONPATH=src .venv/bin/python scripts/result_tables.py runs/order-study/some-study [another-study ...]

This script only prints the tables. All totals, intervals and verdicts come from the study's program. The tables were laid out before
there was any result, and scripts/made_up_results.py fills them with invented studies (docs/made-up-results.md).
"""

import json
import sys
from pathlib import Path
from typing import Any, NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parent))

from study_after_news import CAN_MATTER, highest_chance
from study_repairs import FORETOLD, LEAVE_OUT, NOT_TESTED, ONLY_NEWS, SAME_RECORD, TOUCHES, UNKNOWN

STAGES = ("continue", "excess", "checks", "together", "again", "answers")  # the second model has only some of them
MANY = 100_000  # errors are so rare over all pairs that a percentage would only show zeros
NONE = "–"
ONLY_ALONE = "not together with the other test"  # it holds at 95%, but rule 14 asks for more

Interval = list[float] | None


class Row(NamedTuple):
    """One database of one study."""

    label: str
    database: str
    stages: dict[str, dict[str, Any]]

    def summary(self, stage: str, which: str = "summary") -> dict[str, Any]:
        return self.stages.get(stage, {}).get(which, {}).get(self.database) or {}

    def holds(self, question: str) -> str:
        """What we may say about a question although there are two tests."""
        return str(self.stages["answers"]["answers"][self.database]["what_holds"][question])


class Table(NamedTuple):
    title: str
    about: str
    columns: tuple[str, ...]
    rows: list[list[str]]

    def text(self, first: str) -> str:
        lines = [[first, *self.columns], ["---"] * (len(self.columns) + 1), *self.rows]
        assert len({len(line) for line in lines}) == 1, self.title
        return f"**{self.title}** {self.about}\n\n" + "\n".join(f"| {' | '.join(line)} |" for line in lines)


# --- Numbers


def signed(value: float, digits: int = 1) -> str:
    text = f"{value:+.{digits}f}"
    return text.lstrip("+-") if float(text) == 0 else text.replace("-", "−")


def of_many(value: float | None) -> str:
    return NONE if value is None else f"{MANY * value:.1f}"


def percent(value: float) -> str:
    return f"{100 * value:.1f}%"


def between(ends: Interval, times: float, sign: bool = False) -> str:
    if ends is None:
        return "no interval"
    low, high = (signed(times * end) if sign else f"{times * end:.1f}" for end in ends)
    return f"{low} to {high}"


# --- What the tests say


def with_both_tests(row: Row, question: str, alone: str) -> str:
    """Rule 14. `alone` is what the test says by itself, and the two tests together may ask for more. That goes for every claim, also for a bad one."""
    return alone if alone in (UNKNOWN, NOT_TESTED, row.holds(question)) else f"{alone}, but {ONLY_ALONE}"


def forecast_is(row: Row) -> str:
    """Rules 12 and 14."""
    return with_both_tests(row, "the forecast is", row.summary("together").get("errors", {}).get("verdict", NOT_TESTED))


def checks_help(row: Row) -> str:
    """Rules 13 and 14. One test with two sides, so the checks can also turn out to do harm."""
    return with_both_tests(row, "the checks", row.summary("checks").get("difference", {}).get("verdict", NOT_TESTED))


def compared_with(row: Row, other: str) -> str:
    """The Brier score of the forecast next to another one. Compared with its own average for every pair, it says if the forecast knows *which* pairs go wrong."""
    found = row.summary("together").get("brier_score", {}).get(other)
    if not found:
        return NONE
    low, high = found["interval_95"]
    said = "better" if low > 0 else "worse" if high < 0 else "cannot tell"
    return f"{said} ({signed(found['ours_is_lower_by'], 3)}, {signed(low, 3)} to {signed(high, 3)})"


# --- The tables


def how_often(rows: list[Row]) -> Table:
    def line(row: Row) -> list[str]:
        if not (found := row.summary("continue")):
            return [row.label, *[NONE] * 8]
        if "all_errors" not in found:  # nobody was ever told anything new, so the runs alone say everything
            silent = found["errors_without_news"]
            return [row.label, f"{found['pairs']:,}", *[NONE] * 4, f"{of_many(silent['value'])} ({between(silent['interval_95_on_a_log_scale'], MANY)})", *[NONE] * 2]
        main = "damage" if "damage" in found else "all_errors"  # only WorkBench can judge two tasks at once
        others = found["over_all_combinations"], found["over_kinds_of_pairs"]
        plain = found.get(f"{main}_without_double_bookings")
        went_on = NONE
        if "runs_that_went_on" in found:
            wrong, runs = found["damage_among_them" if main == "damage" else "errors_among_them"], found["runs_that_went_on"]
            went_on = f"{wrong} of {runs:,}" + ("" if wrong else f" (below {percent(highest_chance(0, runs))})")  # rule 17: a limit, not zero
        return [
            row.label, f"{found['pairs']:,}", f"{of_many(found[main]['value'])} ({between(found[main]['interval_95_to_report'], MANY)})" + ("" if main == "damage" else " *"),
            of_many(found["damage_after_news" if main == "damage" else "errors_after_news"]["value"]), went_on, of_many(plain["value"]) if plain else NONE,
            of_many(found["all_errors"]["value"]), of_many(others[0][main]["value"]), of_many(others[1][main]),
        ]

    lines = [line(row) for row in rows]
    star = " With a star: all errors, because this benchmark cannot judge two tasks at once." if any(one[2].endswith("*") for one in lines) else ""
    return Table(
        "L1. How often do overlapping agents do damage?", f"Runs in {MANY:,}, over all pairs of tasks that the model does alone. In brackets: 95% interval.{star}",
        ("Pairs", "Damage", "Of it after news", "Damage in the runs that went on after news", "Without double bookings", "All errors", "Also counting agents that fail alone", "Every kind of pair counts the same"), lines,
    )


def against_turns(rows: list[Row]) -> Table:
    def line(row: Row) -> list[str]:
        found = row.summary("excess")
        if not found:  # only WorkBench can judge two tasks at once
            return [row.label, *[NONE] * 8]
        every, went_on = found["every_run"], found["drawn"].values()

        def more(some: dict[str, Any]) -> str:
            return f"{signed(MANY * some['value'])} ({between(some['interval_95'], MANY, sign=True)})" if some["value"] is not None else NONE

        news = [f"{MANY * share:.0f}" for share in every["share_of_runs_with_news"]]

        runs = sum(some["runs"] for some in went_on)
        return [
            row.label, more(every["excess"]), between(every["excess"]["interval_95_for_these_tasks"], MANY, sign=True), more(found["done_often"]["excess"]), " / ".join(news), f"{sum(some['wrong_when_overlapping'] for some in went_on):,} of {runs:,}" if runs else NONE,
            f"{sum(sum(some['wrong_in_turn']) for some in went_on):,} of {2 * runs:,}" if runs else NONE, f"{sum(some['worse'] for some in went_on)} and {sum(some['better'] for some in went_on)}" if runs else NONE,
            more(every["excess_without_double_bookings"]),
        ]

    return Table(
        "L1b. Do overlapping agents leave wrong records more often than agents in turn?", f"Runs in {MANY:,}, over all pairs of tasks. A minus sign means that overlapping was better. In brackets: 95% interval.",
        (
            "More wrong runs when overlapping", "The same interval for exactly these tasks", "Only tasks that the model can do", "Runs with news: overlapping / first turn / second turn", "Wrong when overlapping, of the runs that went on after news", "Wrong in turn, of the same runs in both orders",
            "Of them worse and better when overlapping", "Without double bookings",
        ), [line(row) for row in rows],
    )


def is_it_right(rows: list[Row]) -> Table:
    def line(row: Row) -> list[str]:
        found = row.summary("together")
        if "errors" not in found:
            return [row.label, row.stages.get("together", {}).get("gate", {}).get(row.database, NOT_TESTED), *[NONE] * 5, forecast_is(row), NONE]
        errors, other = found["errors"], found["counted_otherwise"]["without_double_bookings"]
        return [
            row.label, f"{found['pairs']} pairs, {found['runs']:,} runs, {errors['machines_started']} machines", percent(errors["in_overlapping_runs"]), percent(errors["foretold"]),
            f"{signed(100 * errors['difference'])} ({between(errors['interval_95'], 100, sign=True)})", between(errors["interval_95_over_machines"], 100, sign=True),
            f"{signed(100 * other['difference'])} ({between(other['interval_95'], 100, sign=True)})", forecast_is(row), compared_with(row, "one_guess_for_all_pairs"),
        ]

    return Table(
        "L2. Is the forecast right?", "Only the pairs with the highest forecast. Differences in points, with 95% intervals. The forecast is only right or wrong if both intervals say so, the one over the pairs and the one over the machines.",
        ("Sample", "Went wrong", "Foretold", "Difference, with the interval over the pairs", "The interval over the machines", "The same without double bookings", "The forecast is", "Compared with one guess for all pairs (Brier score)"), [line(row) for row in rows],
    )


def do_checks_help(rows: list[Row]) -> Table:
    def line(row: Row) -> list[str]:
        found = row.summary("checks")
        if "difference" not in found:
            return [row.label, *[NONE] * 3, checks_help(row), *[NONE] * 4]
        change, more = found["difference"], found["more_replies"]["per_refused_run"]
        return [
            row.label, of_many(found["errors_without_checks"]), of_many(found["errors_with_checks"]), f"{signed(MANY * change['value'])} ({between(change['interval_95'], MANY, sign=True)})", checks_help(row),
            between(change["without_any_one_group"], MANY, sign=True), of_many(found["new_errors"]["value"]), of_many(found["needless_refusals"]["value"]), NONE if more is None else signed(more),
        ]

    return Table(
        "L3. Do the two write checks help?", f"Runs in {MANY:,}, over the same pairs as in L1.",
        ("Damage without checks", "Damage with checks", "Difference", "The checks", "Difference if any one template is left out", "Damage only because of the checks", "Refused needlessly", "Replies more in a refused run"), [line(row) for row in rows],
    )


def what_checks_cost(rows: list[Row]) -> Table:
    """Rule 26. Each number stands by itself, because we do not know what a damage costs."""
    def line(row: Row) -> list[str]:
        if not (found := row.summary("checks").get("what_it_costs")):
            return [row.label, *[NONE] * 6]
        every, among, worth = found["per_100_000_runs"], found["per_100_runs_in_which_the_order_can_matter"], found["one_damage_must_be_worth_so_many_replies"]
        what = "damage prevented", "damage caused", "needless refusals", "more replies"
        return [
            row.label, " and ".join(f"{every[one]:.1f}" for one in what[:2]), f"{every[what[2]]:.1f}", f"{every[what[3]]:.0f}", " / ".join(f"{among[one]:.1f}" for one in what) if among else NONE,
            f"{found['changes_to_check_per_run']:.1f}", "nothing is gained" if worth is None else f"{worth:.0f}",
        ]

    return Table(
        "Next to L3. What do the checks cost?", f"The first three columns are about {MANY:,} runs.",
        (
            "Damage prevented and caused", "Needless refusals", "More replies", "The same four numbers in 100 runs in which the order can matter", "Changes that the checks look at in one run", "One prevented damage has to be worth so many replies",
        ), [line(row) for row in rows],
    )


def beside(rows: list[Row]) -> Table:
    calm = SAME_RECORD, TOUCHES, ONLY_NEWS

    def line(row: Row) -> list[str]:
        missed, turns = row.summary("together", "summary_beside"), row.summary("together", "summary_of_turns").get("wrong")
        of, cells = missed.get("by_group", {}), [NONE] * 5
        if "runs" in missed:
            cells[:2] = f"{missed['errors']} of {missed['runs']}", f"below {percent(missed['highest_chance_in_these_pairs'])}"
            cells[2] = " / ".join(f"{of[name]['pairs_with_errors']} of {of[name]['pairs']}" if name in of else NONE for name in calm)
            cells[3] = " / ".join(percent(of[name]["highest_share_of_such_pairs_with_an_error"]) if name in of else NONE for name in calm)
        if some := of.get(FORETOLD):
            cells[4] = f"{percent(some['share_of_errors'])} / {percent(some['foretold_by_the_first_runs_alone'])}"
        if not turns:
            return [row.label, *cells, *[NONE] * 3]
        return [row.label, *cells, percent(turns["in_turn"]), percent(turns["when_overlapping"]), f"{signed(100 * turns['more_by_the_overlap'])} ({between(turns['interval_95'], 100, sign=True)})"]

    return Table(
        "Next to L2. What does the forecast miss, and is the overlap to blame?",
        "The first four columns are about pairs without a foretold error, and three groups of them: both agents change one record / one changes what the other touches / an agent is only told something new. The last three are about the pairs of L2, and count every wrong end, also if an agent fails alone.",
        (
            "Errors in their runs", "Their chance of an error", "Pairs with an error, in the three groups", "At most so many of all such pairs", "Foretold, but not in L2: went wrong / foretold",
            "Wrong in turn", "Wrong when overlapping", "More by the overlap, in points",
        ), [line(row) for row in rows],
    )


def against_filters(rows: list[Row]) -> Table:
    def line(row: Row) -> list[str]:
        found = row.summary("together", "summary_against_filters")
        ours = [f"{100 * some['errors_per_run']['forecast']:.1f}" for some in found.values() if "ahead_by" in some] if "not_compared" not in found else []
        if not ours:
            return [row.label, *[NONE] * 7]
        cells = ours[:1]
        for name in (TOUCHES, SAME_RECORD):
            some = found[name]
            cells += [f"{100 * some['errors_per_run']['filter']:.1f}", f"{signed(100 * some['ahead_by'])} ({between(some['interval_95'], 100, sign=True)})", some["the_forecast_is"]] if "ahead_by" in some else [NONE] * 3
        return [row.label, *cells]

    return Table(
        "Next to L2. Does the forecast beat a simple filter?",
        "Errors in 100 test runs. The first filter keeps every pair in which one agent changes a record that the other one touches, and the second one only pairs in which both change it. They need no theory.",
        ("Pairs chosen by the forecast", "Pairs of the first filter", "The forecast finds more", "It is", "Pairs of the second filter", "The forecast finds more here", "Here it is"), [line(row) for row in rows],
    )


def with_other_assumptions(rows: list[Row]) -> Table:
    """Rule 27 and assumptions A6 and A7."""
    def rate(found: dict[str, Any] | None, ends: str, sign: bool = False) -> str:
        if not found or found["value"] is None:
            return NONE
        value = signed(100 * found["value"]) if sign else f"{100 * found['value']:.1f}"
        return f"{value} ({between(found[ends], 100, sign=sign)})"

    def another_number(found: dict[str, Any] | None, main: str) -> str:
        if not found:
            return NONE
        runs, wrong = (sum(one[what] for one in found["by_kind"].values()) for what in ("runs", "damage" if main == "damage" else "errors"))
        if found["these_numbers_count"]:
            return f"{wrong} of {runs} do: {of_many(found[main]['value'])} ({between(found[main]['interval_95'], MANY)}), and this counts"
        return f"none of {runs} does: at most {of_many(found[main]['adds']['interval_95'][1])} more"

    def line(row: Row) -> list[str]:
        often, excess, again = row.summary("continue"), row.summary("excess").get("every_run", {}), row.summary("again")
        main, times, by_request = "damage" if "damage" in often else "all_errors", often.get("with_other_times_after_news"), often.get("double_bookings_by_request")
        most = next(iter(by_request.items())) if by_request else None
        return [
            row.label, of_many(often.get(CAN_MATTER, {}).get("value")), rate(often.get(main, {}).get("where_the_order_can_matter"), "interval_95_to_report"),
            rate(excess.get("excess", {}).get("where_the_order_can_matter"), "interval_95", sign=True), another_number(often.get("another_number"), main),
            " / ".join(of_many(some[main]) for more, some in sorted(((float(more), some) for more, some in times.items() if more != "requests"), key=lambda one: one[0])) if times else NONE,
            f"{again['wrong_then']} and {again['wrong_again']} of {again['runs']}: {rate(again['more_wrong_again'], 'interval_95', sign=True)}" if again.get("runs") else NONE,
            f"{most[0]}: {of_many(most[1])} of {of_many(sum(by_request.values()))}" if most else NONE,
        ]

    return Table(
        "L1 and L1b in other lights.", f"The first column and all rates without a note are runs in {MANY:,}. The second and the third column are about 100 runs in which the order can matter.",
        (
            "Runs in which the order can matter", "L1: damage in 100 of them", "L1b: more wrong runs in 100 of them", "Does an agent that hears another number do damage (A6)?", "L1, if every reply after news takes 5 / 3 / 1.5 s less, or 1.5 / 3 / 5 s more (A7)",
            "Runs of L2 that went on twice: wrong then and again, difference in points (A7)", "Most double bookings, by what both tasks ask for",
        ), [line(row) for row in rows],
    )


def counted_otherwise(rows: list[Row]) -> Table:
    """What the rules want next to the main numbers: other reply times (5 and 12), pairs of the live trial (7), double bookings (16) and the other denominator (22)."""
    def points(found: dict[str, Any] | None, value: str = "difference") -> str:
        return f"{signed(100 * found[value])} ({between(found['interval_95'], 100, sign=True)})" if found and value in found else NONE

    def line(row: Row) -> list[str]:
        often, together, checks = row.summary("continue"), row.summary("together"), row.summary("checks").get("without_double_bookings", {}).get("difference")
        times = [often, *(often.get("with_other_times", {}).get(name) for name in ("general_times", "random_starts"))]
        silent = [one["errors_without_news"] if one else None for one in times]
        return [
            row.label, " / ".join(of_many(one["value"] if isinstance(one, dict) else one) for one in silent), points(together.get("counted_otherwise", {}).get("where_both_do_their_task")),
            *(points(together.get(which, {}).get("errors")) for which in ("pairs_of_the_trial", "other_pairs")),
            compared_with(row, "with_general_times"), f"{signed(MANY * checks['value'])} ({between(checks['interval_95'], MANY, sign=True)})" if checks else NONE, points(row.summary("together", "summary_of_turns").get("wrong_without_double_bookings"), "more_by_the_overlap"),
        ]

    return Table(
        "The same, counted in other ways.", f"The first and the sixth column are runs in {MANY:,}, the others points. L1 and L2 without double bookings stand in their own tables.",
        (
            "L1: errors without news, with own times / general times / random starts", "L2: difference if both agents do their task alone", "L2: only pairs of the live trial", "L2: only other pairs", "L2: compared with general times (Brier score)",
            "L3: difference without double bookings", "Turns: more by the overlap, without double bookings",
        ), [line(row) for row in rows],
    )


def tables(rows: list[Row]) -> list[Table]:
    return [how_often(rows), against_turns(rows), is_it_right(rows), do_checks_help(rows), what_checks_cost(rows), beside(rows), against_filters(rows), with_other_assumptions(rows), counted_otherwise(rows)]


def read(folder: Path) -> list[Row]:
    stages = {stage: json.loads(path.read_text(encoding="utf-8")) for stage in STAGES if (path := folder / f"{stage}.json").exists()}
    if "answers" not in stages:
        raise SystemExit(f"{folder} has no answers.json yet. Run the stage `answers` first")
    label = "" if stages["answers"]["label"] == "order study" else f" ({stages['answers']['label']})"
    return [Row(f"{folder.name}, {name}{label}", name, stages) for name in stages["answers"]["answers"]]


def what_is_missing(row: Row) -> list[str]:
    """Nobody should have to guess why a place is empty."""
    found = row.stages["answers"]
    return [
        *([f"{row.label}: these stages were not run: {', '.join(found['not_run'])}."] if found["not_run"] else []),
        *(f"{row.label}: {LEAVE_OUT[one['point']]} went, because {one['hours_needed']:g} hours were needed and {one['hours_left']:g} were left." for one in found["left_out"]),
    ]


def main() -> None:
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    rows = [row for folder in sys.argv[1:] for row in read(Path(folder))]
    print("\n\n".join([*(table.text("Study") for table in tables(rows)), *(line for row in rows for line in what_is_missing(row))]))


if __name__ == "__main__":
    main()
