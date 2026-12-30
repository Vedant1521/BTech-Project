"""The result tables of the live study, from the files that its stages leave (rules: docs/order-study-rules-draft.md).

    PYTHONPATH=src .venv/bin/python scripts/result_tables.py runs/order-study/some-study [another-study ...]

This script only prints five tables. All totals, intervals and verdicts come from the study's program. The tables were laid out before
there was any result, and scripts/made_up_results.py fills them with invented studies (docs/made-up-results.md).
"""

import json
import sys
from pathlib import Path
from typing import Any, NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parent))

from study_after_news import highest_chance

STAGES = ("continue", "checks", "together", "answers")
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
        return self.stages[stage][which].get(self.database) or {}

    def holds(self, statement: str) -> bool:
        return bool(self.stages["answers"]["answers"][self.database]["what_holds"][statement])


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


def forecast_is(row: Row) -> str:
    """Rules 12 and 14."""
    found = row.summary("together").get("errors")
    if not found:
        return "not tested"
    return f"right, but {ONLY_ALONE}" if found["verdict"] == "right" and not row.holds("the forecast is right") else str(found["verdict"])


def checks_help(row: Row) -> str:
    """Rules 13 and 14. One test with two sides, so the checks can also turn out to do harm."""
    found = row.summary("checks").get("difference")
    if not found:
        return "not tested"
    verdict = str(found["verdict"])
    return verdict if verdict == "cannot tell" or row.holds("the checks change something") else f"{verdict}, but {ONLY_ALONE}"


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
        found = row.summary("continue")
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


def is_it_right(rows: list[Row]) -> Table:
    def line(row: Row) -> list[str]:
        found = row.summary("together")
        if "errors" not in found:
            return [row.label, row.stages["together"]["gate"].get(row.database, "not tested"), *[NONE] * 4, forecast_is(row), NONE]
        errors, other = found["errors"], found["counted_otherwise"]["without_double_bookings"]
        return [
            row.label, f"{found['pairs']} pairs, {found['runs']:,} runs", percent(errors["in_overlapping_runs"]), percent(errors["foretold"]), f"{signed(100 * errors['difference'])} ({between(errors['interval_95'], 100, sign=True)})",
            f"{signed(100 * other['difference'])} ({between(other['interval_95'], 100, sign=True)})", forecast_is(row), compared_with(row, "one_guess_for_all_pairs"),
        ]

    return Table(
        "L2. Is the forecast right?", "Only the pairs with the highest forecast. Differences in points, with 95% intervals.",
        ("Sample", "Went wrong", "Foretold", "Difference", "The same without double bookings", "The forecast is", "Compared with one guess for all pairs (Brier score)"), [line(row) for row in rows],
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


def beside(rows: list[Row]) -> Table:
    def line(row: Row) -> list[str]:
        missed, turns = row.summary("together", "summary_without_risk"), row.summary("together", "summary_of_turns").get("wrong")
        calm = [NONE] * 3
        if "runs" in missed:
            kinds = [missed["by_kind"].get(kind) for kind in ("share_a_record", "only_news")]
            calm = [f"{missed['errors']} of {missed['runs']}", f"below {percent(missed['highest_chance_in_these_pairs'])}", " and ".join(f"{kind['pairs_with_errors']} of {kind['pairs']}" if kind else NONE for kind in kinds)]
        if not turns:
            return [row.label, *calm, *[NONE] * 3]
        return [row.label, *calm, percent(turns["in_turn"]), percent(turns["when_overlapping"]), f"{signed(100 * turns['more_by_the_overlap'])} ({between(turns['interval_95'], 100, sign=True)})"]

    return Table(
        "Next to L2. What does the forecast miss, and is the overlap to blame?", "The first three columns are about pairs without a foretold error, the last three about the pairs of L2. They count every wrong end, also if an agent fails alone.",
        ("Errors in pairs without risk", "Their chance of an error", "Pairs with an error, with and without a shared record", "Wrong in turn", "Wrong when overlapping", "More by the overlap, in points"), [line(row) for row in rows],
    )


def against_a_filter(rows: list[Row]) -> Table:
    def line(row: Row) -> list[str]:
        found = row.summary("together", "summary_against_a_filter")
        if "ahead_by" not in found:
            return [row.label, *[NONE] * 5]
        ours, theirs = (100 * found["errors_per_run"][which] for which in ("forecast", "filter"))
        return [
            row.label, f"{ours:.1f}", f"{theirs:.1f}", f"{signed(100 * found['ahead_by'])} ({between(found['interval_95'], 100, sign=True)})", found["the_forecast_is"],
            percent(found["share_of_the_filter_with_a_foretold_error"]),
        ]

    return Table(
        "Next to L2. Does the forecast beat a simple filter?", "Errors in 100 test runs. The filter keeps every pair in which one agent changes a record that the other one touches. It needs no theory.",
        ("Pairs chosen by the forecast", "Pairs chosen by the filter", "The forecast finds more", "The forecast is", "Pairs of the filter with a foretold error"), [line(row) for row in rows],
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
    return [how_often(rows), is_it_right(rows), do_checks_help(rows), beside(rows), against_a_filter(rows), counted_otherwise(rows)]


def read(folder: Path) -> list[Row]:
    stages = {stage: json.loads((folder / f"{stage}.json").read_text(encoding="utf-8")) for stage in STAGES}
    label = "" if stages["answers"]["label"] == "order study" else f" ({stages['answers']['label']})"
    return [Row(f"{folder.name}, {name}{label}", name, stages) for name in stages["answers"]["answers"]]


def main() -> None:
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    print("\n\n".join(table.text("Study") for table in tables([row for folder in sys.argv[1:] for row in read(Path(folder))])))


if __name__ == "__main__":
    main()
