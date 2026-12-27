"""The numbers, tables and figures of the paper, worked out from the committed reports (paper/README.md).

Nobody types a measured number into the paper. The text uses macros such as \\WBMeet, and this script
writes them to paper/generated, together with a list that says which file each one comes from. It also
fills in tables of two pages in docs, between marks such as <!-- table: runs --> and <!-- end -->.

    python scripts/make_paper.py            writes both
    python scripts/make_paper.py --check    writes nothing, and fails if something is out of date
"""
from __future__ import annotations

import argparse
import json
import math
import re
from collections.abc import Callable
from datetime import date
from functools import cache
from pathlib import Path
from statistics import fmean
from typing import Any, NamedTuple

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "paper/generated"
DRAFT = date(2026, 12, 27)

RECORDED = "runs/recorded-runs/report.json"
AT_RISK = "runs/recorded-runs/pairs-at-risk.json"
TWICE_FILE = "runs/recorded-runs/double-bookings.json"
LATER = "runs/recorded-runs/later-task.json"
INTERVALS = "runs/recorded-runs/intervals.json"
TEXTBOOK = "runs/recorded-runs/plain-dpor.json"
REVIEW = "runs/recorded-runs/draft-checks.json"  # what the strict review of the draft asked for
CHECKS_LIVE = "runs/live-checks/inkling/report.json"
SURVEY = "docs/server-checks.md"
LIVE = {"Inkling": "runs/live-pilot/inkling/predictions.json", "Lightning": "runs/live-pilot/lightning/predictions.json"}
TRIAL = "runs/live-trial/live/report.json"  # two agents that really act at the same time
TRIAL_CHANCE = "runs/order-study-sizing/forecast-again.json"  # how much of its gap may be chance
GO_ON = ["runs/live-pilot/inkling/after-news.json", "runs/live-pilot/lightning/after-news.json"]  # their program stops if a single run ends differently

DATABASES = {  # as in the report: as in the paper
    "workbench": "WorkBench", "agentdojo_banking": "AgentDojo banking", "agentdojo_slack": "AgentDojo Slack", "agentdojo_travel": "AgentDojo travel",
    "agentdojo_workspace": "AgentDojo Workspace", "retail": r"$\tau^2$-bench retail", "airline": r"$\tau^2$-bench airline",
}
KINDS = ("two meetings at one time", "a change is gone", "a record as after neither turn", "part of each turn")
CLEAR_HARM = KINDS[:2]
CLEAN_UP = {"cancel_events_on_day", "cancel_all_future_meetings_with_person"}  # templates
WEIGHTS = ("Two meetings at one time", "A change is gone", "A booking and a clean-up miss each other", "Another mixture of both tasks")
CHECKS = {"record": "Changed record", "calendar": "Changed calendar", "both": "Both", "all looks": "All looks"}
METHODS = {"Foretell": "predicted from the runs alone", "EveryOrder": "every order with DPOR", "Natural": "natural runs"}  # to find an error with live agents
TIMINGS = ("equal reply times", "one agent three times slower", "random start times", "random choice at every step")


@cache
def load(file: str) -> Any:
    text = (ROOT / file).read_text(encoding="utf-8")
    return json.loads(text) if file.endswith(".json") else text


def at(file: str, *where: str) -> Any:
    found = load(file)
    for step in where:
        found = found[step]
    return found


# --- How numbers look


def percent(share: float) -> str:
    value = 100 * share
    digits = 0 if value >= 9.95 else 1 if value >= 0.95 else 2
    return rf"{value:.{digits}f}\%" if value else r"0\%"


def bare(share: float) -> str:
    return percent(share).removesuffix(r"\%")


def interval(ends: list[float] | None) -> str:
    return f"[{bare(ends[0])}, {bare(ends[1])}]" if ends else "--"


def log_interval(ends: list[float]) -> str:
    """In percent with two digits that count, because such an interval never touches 0."""
    return "[" + ", ".join(f"{float(f'{100 * end:.1e}'):g}" for end in ends) + "]"


def whole(value: float) -> str:
    return f"{round(value):,}".replace(",", "{,}")


def decimal(value: float, digits: int = 1) -> str:
    return f"{value:.{digits}f}".replace("-", "$-$")


def correlation_interval(ends: list[float]) -> str:
    return f"{decimal(ends[0], 2)} to {decimal(ends[1], 2)}"


def p_value(value: float) -> str:
    return "<0.001" if value < 0.001 else f"={value:.2f}"


# --- The macros


class Number(NamedTuple):
    macro: str
    shown: str
    meaning: str
    file: str
    where: str


def mean(database: str, measure: str) -> float:
    return at(RECORDED, "databases", database, "mean_of_the_models", measure, "value")


def weight(row: dict[str, Any]) -> str:
    """How much an error in this pair of WorkBench tasks matters. Every pair at risk has one kind of error."""
    (kind,) = row["what_is_wrong"]
    if kind in CLEAR_HARM:
        return WEIGHTS[KINDS.index(kind)]
    return WEIGHTS[2] if kind == KINDS[2] and CLEAN_UP & set(row["templates"]) else WEIGHTS[3]


@cache
def cases() -> dict[str, dict[str, Any]]:
    """By weight: the pairs of tasks, the pairs of each model, and the share of all pairs of a model, averaged over the models."""
    models = at(RECORDED, "databases", "workbench", "by_model")
    found = {}
    for name in WEIGHTS:
        rows = [row for row in load(AT_RISK) if row["database"] == "workbench" and weight(row) == name]
        of = {model: sum(model in row["chance"] for row in rows) for model in models}
        found[name] = {"pairs": len(rows), "of": of, "share": fmean(of[model] / models[model]["number_of_pairs_right_alone"] for model in models)}
    return found


def survey(pattern: str) -> tuple[int, ...]:
    found = re.search(pattern, load(SURVEY))
    if not found:
        raise SystemExit(f"{SURVEY} has no text like {pattern!r}")
    return tuple(map(int, found.groups()))


def numbers() -> list[Number]:
    found: list[Number] = []

    def add(macro: str, shown: str, meaning: str, file: str = RECORDED, where: str = "") -> None:
        found.append(Number(macro, shown, meaning, file, where))

    def average(macro: str, database: str, measure: str, meaning: str) -> None:
        add(macro, percent(mean(database, measure)), meaning, where=f"databases/{database}/mean_of_the_models/{measure}")

    add("DraftDate", f"{DRAFT.day} {DRAFT:%B %Y}", "day of this draft", "scripts/make_paper.py", "DRAFT")
    counts = {(database, model): row for database, models in at(RECORDED, "runs").items() for model, row in models.items()}
    used = {key: row for key, row in counts.items() if not row["left_out"]}
    add("UsableRuns", whole(sum(row["what_became_of_them"].get("usable", 0) for row in used.values())), "usable recorded runs", where="runs, sum of `usable` without those that are left out")
    for macro, start in (("ADModels", ("agentdojo",)), ("TauModels", ("retail", "airline"))):
        add(macro, str(len({model for database, model in used if database.startswith(start)})), f"models in {start[0]}", where="runs, without those that are left out")
    add("TimedRuns", whole(at(RECORDED, "settings", "timed_runs")), "timed runs per pair", where="settings/timed_runs")
    of_models = {name: at(RECORDED, "databases", name, "by_model") for name in at(RECORDED, "databases")}
    add("AllPairs", whole(sum(row["number_of_pairs"] for models in of_models.values() for row in models.values())), "pairs of tasks, summed over models", where="databases/*/by_model/*/number_of_pairs")

    work = "workbench"
    add("WBModels", str(at(RECORDED, "databases", work, "models")), "models in WorkBench", where=f"databases/{work}/models")
    average("WBMeet", work, "order_can_matter", "pairs in which order can matter")
    average("WBNoTurn", work, "no_turn_explains_it", "pairs in which no turn explains some order")
    average("WBAtRisk", work, "at_risk", "pairs at risk")
    average("WBChance", work, "chance", "runs of two tasks that end in an error")
    average("WBNews", work, "news", "runs with news")
    average("WBUpper", work, "upper_bound", "runs with an error or news")
    average("WBChanceAtRisk", work, "chance_at_risk, measured", "runs that end in an error, in pairs at risk")
    others = [mean(work, f"chance_at_risk, {kind}") for kind in TIMINGS]
    add("WBChanceLowest", percent(min(others)), "the same, lowest of the other timings", where=f"databases/{work}/mean_of_the_models/chance_at_risk, *")
    add("WBChanceHighest", percent(max(others)), "the same, highest of the other timings", where=f"databases/{work}/mean_of_the_models/chance_at_risk, *")
    met = {model: row["number_of_pairs"] * row["order_can_matter"] for model, row in of_models[work].items()}
    add("WBAtRiskOfMeeting", percent(fmean(row["number_of_pairs_at_risk"] / met[model] for model, row in of_models[work].items())), "pairs at risk per pair in which order can matter, mean of the models", where=f"databases/{work}/by_model/*/number_of_pairs_at_risk, order_can_matter")
    average("WBStoppedBoth", work, "errors_stopped_by_check, both", "errors that the two simple checks stop")
    average("WBNeedlessBoth", work, "needlessly_stopped_by_check, both", "runs that they refuse without need")
    average("WBNeedlessLooks", work, "needlessly_stopped_by_check, all looks", "runs that the check of all looks refuses without need")
    rows = [row for row in load(AT_RISK) if row["database"] == work]
    add("WBPairsAtRiskSomeModel", whole(len(rows)), "pairs of tasks at risk with some model", AT_RISK, "rows of WorkBench")
    add("WBKindsAtRisk", str(len({tuple(sorted(row["templates"])) for row in rows})), "pairs of templates among them", AT_RISK, "templates")
    add("WBTemplates", str(at(INTERVALS, "templates")), "templates in WorkBench", INTERVALS, "templates")
    add("WBTemplatesAtRisk", str(len({template for row in rows for template in row["templates"]})), "of them in a pair at risk", AT_RISK, "templates")
    every_case = sum(sum(some["of"].values()) for some in cases().values())
    harm = [cases()[name] for name in WEIGHTS[:2]]
    add("WBCases", whole(every_case), "pairs at risk, summed over the models", AT_RISK, "chance")
    add("WBHarm", percent(sum(some["share"] for some in harm)), "pairs at risk of a double booking or a lost change, mean of the models", AT_RISK, "what_is_wrong, chance")
    add("WBHarmModels", str(sum(any(some["of"][model] for some in harm) for model in of_models[work])), "models with such a pair", AT_RISK, "what_is_wrong, chance")
    add("WBHarmCases", percent(sum(sum(some["of"].values()) for some in harm) / every_case), "their share of all cases", AT_RISK, "what_is_wrong, chance")
    add("WBMildCases", percent(sum(cases()[WEIGHTS[2]]["of"].values()) / every_case), "share of the cases in which a booking and a clean-up miss each other", AT_RISK, "what_is_wrong, templates, chance")
    same = [row for row in rows if len(row["chance"]) == row["right_alone"]]
    add("WBPairsEveryModel", str(len(same)), "pairs of tasks at risk with every model that did both right", AT_RISK, "chance, right_alone")
    every = at(REVIEW, "pairs_in_which_every_model_is_at_risk")
    assert every["pairs"] == len(same)
    add("EveryModelMedian", whole(every["median_of_the_models_that_did_both_right"]), "models that did both tasks of such a pair right, median", REVIEW, "pairs_in_which_every_model_is_at_risk/median_of_the_models_that_did_both_right")
    for macro, what in (("All", "all"), ("Twice", "double bookings")):
        checked = at(REVIEW, "chance_in_a_pair_at_risk", what)
        if macro == "Twice":
            add("OwnChanceTwice", percent(checked["chance"]), "chance of the models that picked the pair, double bookings", REVIEW, f"chance_in_a_pair_at_risk/{what}/chance")
        add(f"OthersChance{macro}", percent(checked["chance_of_the_other_models"]), f"chance of the other models in the same pairs, {what}", REVIEW, f"chance_in_a_pair_at_risk/{what}/chance_of_the_other_models")
    apart, shared = at(REVIEW, "pairs_that_share_nothing"), at(REVIEW, "pairs_that_share_something")
    assert all(row["order_changes"]["nothing"] == row["pairs"] for row in apart.values())  # the paper says so
    assert not any(row["only_the_study_says_so"] for row in shared.values())  # this, too
    add("ApartPairs", whole(sum(row["pairs"] for row in apart.values())), "random pairs of runs that share no written record, followed in every order", REVIEW, "pairs_that_share_nothing/*/pairs")
    add("ApartWB", whole(apart[work]["pairs"]), "of them in WorkBench", REVIEW, f"pairs_that_share_nothing/{work}/pairs")
    add("ApartShare", percent(apart[work]["share_of_random_pairs_that_share_nothing"]), "share of WorkBench's pairs that share no written record", REVIEW, f"pairs_that_share_nothing/{work}/share_of_random_pairs_that_share_nothing")
    add("ApartMissed", percent(apart[work]["at_most_with_95_percent"]), "the largest share of them in which order could matter, with 95% confidence", REVIEW, f"pairs_that_share_nothing/{work}/at_most_with_95_percent")
    add("SharedAlarms", str(sum(row["only_this_test_says_so"] for row in shared.values())), "of the pairs that share a record, those in which only this check raises an alarm", REVIEW, "pairs_that_share_something/*/only_this_test_says_so")
    add("SharedPairs", whole(sum(row["pairs"] for row in shared.values())), "pairs that share a written record, for the same check", REVIEW, "pairs_that_share_something/*/pairs")
    twice = at(TWICE_FILE, "all_models")
    together = sum(twice.values())
    add("TwicePairs", str(at(TWICE_FILE, "pairs_of_tasks")), "pairs of tasks at risk of a double booking", TWICE_FILE, "pairs_of_tasks")
    add("TwiceOnlyOverlap", percent(twice["only_when_they_overlap"] / together), "models that book twice in such a pair only when they overlap", TWICE_FILE, "all_models")
    few = sorted((row.get("only_when_they_overlap", 0) for row in at(TWICE_FILE, "by_model").values()), reverse=True)
    add("TwiceTwoModels", percent(sum(few[:2]) / sum(few)), "share of these cases that come from two models", TWICE_FILE, "by_model/*/only_when_they_overlap")
    add("TwiceEvenInTurn", percent(twice["even_in_turn"] / together), "models that do so even in turn", TWICE_FILE, "all_models")
    for macro, name in (("BankMeet", "agentdojo_banking"), ("SlackMeet", "agentdojo_slack"), ("RetailMeet", "retail"), ("AirlineMeet", "airline")):
        average(macro, name, "order_can_matter", f"pairs in which order can matter, {name}")

    better = at(RECORDED, "better_models")
    for macro, what in (("All", "all_pairs"), ("Common", "common_pairs")):
        add(f"Cor{macro}", decimal(better[what]["at_risk"]["correlation"], 2), f"rank correlation of tasks done right alone and pairs at risk, {what}", where=f"better_models/{what}/at_risk/correlation")
        add(f"P{macro}", p_value(better[what]["at_risk"]["p"]), "its p-value (permutations, two-sided)", where=f"better_models/{what}/at_risk/p")
    add("CorCommonEnds", correlation_interval(at(REVIEW, "rank_correlation", "common_pairs", "interval_95")), "95% interval of this correlation, common_pairs", REVIEW, "rank_correlation/common_pairs/interval_95")
    add("CommonPairs", whole(better["number_of_common_pairs"]), "pairs that at least three quarters of the models did right", where="better_models/number_of_common_pairs")

    groups = at(RECORDED, "groups").values()
    add("GroupsPerSize", str(at(RECORDED, "settings", "groups_per_size")), "groups drawn per size and database", where="settings/groups_per_size")
    add("GroupsAll", whole(sum(row["groups"] for row in groups)), "groups drawn", where="groups/*/groups")
    add("GroupsSearched", whole(sum(row["groups"] - row["searched_in_neither_way"] for row in groups)), "groups searched completely", where="groups/*/searched_in_neither_way")
    add("GroupsNotSearched", whole(sum(row["searched_in_neither_way"] for row in groups)), "groups that were too large", where="groups/*/searched_in_neither_way")
    add("GroupsWithDpor", whole(sum(row["searched_with_dpor"] for row in groups)), "groups searched with DPOR", where="groups/*/searched_with_dpor")
    add("GroupsSearchedAgain", whole(sum(row["searched_again_for_a_late_conflict"] for row in groups)), "groups in which DPOR had to start again", where="groups/*/searched_again_for_a_late_conflict")
    add("GroupsUnexplained", whole(sum(row["no_turn_explains_some_order"] for row in groups)), "groups in which no turn explains some order", where="groups/*/no_turn_explains_some_order")
    add("GroupsNew", str(sum(n for row in groups for part, n in row["smallest_part_with_such_an_order"].items() if part != "2")), "of these, groups in which no two agents alone show it", where="groups/*/smallest_part_with_such_an_order")

    textbook = {name: at(TEXTBOOK, "textbook", name, "all") for name in at(TEXTBOOK, "textbook")}
    record, sets = textbook["by record"], textbook["source sets"]
    assert record["groups"] == sum(row["searched_with_dpor"] for row in groups)  # the paper says that these are the same groups
    add("TextbookDepends", whole(record["a_conflict_depends_on_the_order"]), "groups in which two calls conflict only in some orders", TEXTBOOK, "textbook/by record/all/a_conflict_depends_on_the_order")
    add("TextbookMisses", whole(record["misses_an_end"]), "groups in which it misses an end", TEXTBOOK, "textbook/by record/all/misses_an_end")
    add("TextbookMissesSets", whole(sets["misses_an_end"]), "the same with source sets", TEXTBOOK, "textbook/source sets/all/misses_an_end")
    add("ProvedCosts", percent(record["calls_of_the_proved_search"] / record["calls"] - 1), "more tool calls with the proved search", TEXTBOOK, "textbook/by record/all/calls_of_the_proved_search, calls")

    later = at(LATER, "by_application", "all")
    add("LaterLetter", percent(later["share_with_another_letter"]), "later tasks that hear something that differs by at least a letter, GPT-5.4", LATER, "by_application/all/share_with_another_letter")
    add("LaterNews", percent(later["share_with_news"]), "later tasks that hear real news, GPT-5.4", LATER, "by_application/all/share_with_news")

    for model, file in LIVE.items():
        add(f"LiveForetold{model}", percent(at(file, "by_group", "risky", "of_the_runs_never_in_turn_foretold")), f"damaged runs in the risky pairs that runs alone foretell, {model}", file, "by_group/risky/of_the_runs_never_in_turn_foretold")
        add(f"NotForetold{model}", percent(1 - at(file, "by_group", "risky", "of_the_runs_never_in_turn_foretold")), f"the rest of them, {model}", file, "by_group/risky/of_the_runs_never_in_turn_foretold")
        for macro, method in METHODS.items():
            median_ = at(file, "requests_until_the_first_error", method, "requests", "median")
            add(f"{macro}{model}", str(math.floor(median_ + 0.5)), f"requests from nothing until the first error, median, {method}, {model}", file, f"requests_until_the_first_error/{method}/requests/median")
    trial = at(TRIAL, "summary", "errors")
    add("TrialPairsForecast", str(len(at(TRIAL, "pairs_with_a_forecast"))), "pairs of the live trial with a forecast", TRIAL, "pairs_with_a_forecast")
    add("TrialPairs", str(at(TRIAL, "pairs_chosen")), "pairs of the live trial", TRIAL, "pairs_chosen")
    add("TrialRuns", str(at(TRIAL, "summary", "runs")), "runs of two agents that really act at the same time", TRIAL, "summary/runs")
    add("TrialErrors", percent(trial["in_overlapping_runs"]), "of these runs, silent errors", TRIAL, "summary/errors/in_overlapping_runs")
    add("TrialForetold", percent(trial["foretold"]), "the forecast for them", TRIAL, "summary/errors/foretold")
    add("TrialDifference", decimal(100 * trial["difference"]), "the difference in points", TRIAL, "summary/errors/difference")
    add("TrialLowest", decimal(100 * trial["interval_95"][0]), "its 95% interval, lower end", TRIAL, "summary/errors/interval_95")
    add("TrialHighest", decimal(100 * trial["interval_95"][1]), "its 95% interval, upper end", TRIAL, "summary/errors/interval_95")
    add("TrialLuck", percent(at(TRIAL_CHANCE, "the_trial", "chance_of_such_a_gap_if_the_forecast_is_right")), "trials with such a gap or a larger one if the forecast is exactly right", TRIAL_CHANCE, "the_trial/chance_of_such_a_gap_if_the_forecast_is_right")
    add("TrialForetoldGeneral", percent(at(TRIAL, "forecast_without_their_times")), "the forecast with general reply times", TRIAL, "forecast_without_their_times")
    add("TrialRight", percent(at(TRIAL, "right_ends")), "of these runs, right at the end", TRIAL, "right_ends")
    add("TrialRightApart", percent(at(TRIAL, "right_ends_if_nobody_overlapped")), "the same if nobody had overlapped", TRIAL, "right_ends_if_nobody_overlapped")
    tried = [at(file, "requests_until_the_first_error") for file in LIVE.values()]
    assert all(some[METHODS[macro]]["pairs"] == some[METHODS[macro]]["pairs_where_it_finds_the_error"] for some in tried for macro in ("Natural", "EveryOrder"))  # the paper says so
    add("ErrorPairs", str(sum(some[METHODS["Foretell"]]["pairs"] for some in tried)), "pairs of both pilots with an error", " and ".join(LIVE.values()), "requests_until_the_first_error/*/pairs")
    add("ErrorPairsForetold", str(sum(some[METHODS["Foretell"]]["pairs_where_it_finds_the_error"] for some in tried)), "of them, pairs in which the forecast finds one", " and ".join(LIVE.values()), "requests_until_the_first_error/predicted from the runs alone/pairs_where_it_finds_the_error")
    for model, file in zip(LIVE, GO_ON):
        left, errors = at(file, "by_group", "risky", "errors_that_a_turn_leaves_too", "errors_without_news").split(" of ")
        where = "by_group/risky/errors_that_a_turn_leaves_too/errors_without_news"
        add(f"TurnLeaves{model}", whole(int(left)), f"errors without news in the risky pairs whose records a turn leaves too, {model}", file, where)
        add(f"UnseenErrors{model}", whole(int(errors)), f"all errors without news in the risky pairs, {model}", file, where)
    add("GoOnSets", str(sum(at(file, "all", "reply_sets") for file in GO_ON)), "reply sets of both pilots on which agents that go on were compared", " and ".join(GO_ON), "all/reply_sets")
    held, log = at(INTERVALS, "share_of_intervals_that_hold_the_truth"), "interval_95_on_a_log_scale"
    add("IntervalSamples", whole(at(INTERVALS, "samples")), "samples of templates in the test of the intervals", INTERVALS, "samples")
    for macro, measure in (("AtRisk", "at_risk"), ("Chance", "chance"), ("News", "news")):
        add(f"Holds{macro}", percent(held[f"average/{measure}/usual"]), f"of our 95% intervals for this average hold the truth: {measure}", INTERVALS, f"share_of_intervals_that_hold_the_truth/average/{measure}/usual")
        add(f"HoldsLog{macro}", percent(held[f"average/{measure}/log"]), f"the same with intervals on a logarithmic scale: {measure}", INTERVALS, f"share_of_intervals_that_hold_the_truth/average/{measure}/log")
    add("LogIntervalChance", log_interval(at(INTERVALS, "mean_of_the_models", "chance", log)), "95% interval on a logarithmic scale, in percent: chance", INTERVALS, f"mean_of_the_models/chance/{log}")
    pairs = [row["together"]["two checks"] for row in at(CHECKS_LIVE, "pairs") if row["group"] == "risky" and "unfinished" not in row["together"]["two checks"]]
    add("LiveRemoved", percent(fmean(row["percent_of_the_damage_removed"] for row in pairs if row["percent_of_the_damage_removed"] is not None) / 100), "damage in the risky pairs that is gone with two checks", CHECKS_LIVE, "pairs/*/together/two checks/percent_of_the_damage_removed")
    add("LiveRefusedRight", percent(at(CHECKS_LIVE, "summary", "two checks", "risky", "percent_of_refused_runs_right") / 100), "refused runs in the risky pairs that are right by the benchmark", CHECKS_LIVE, "summary/two checks/risky/percent_of_refused_runs_right")
    more = [row["more_replies_per_refused_run"] for row in pairs if row["more_replies_per_refused_run"]]
    add("LiveMoreRepliesLowest", decimal(min(more)), "more replies per refused run, lowest pair", CHECKS_LIVE, "pairs/*/together/two checks/more_replies_per_refused_run")
    add("LiveMoreRepliesHighest", decimal(max(more)).removesuffix(".0"), "the same, highest pair", CHECKS_LIVE, "pairs/*/together/two checks/more_replies_per_refused_run")

    servers = survey(r"In (\d+) of the (\d+) servers")
    tools = survey(r"Only (\d+) of their (\d+) writing tools")
    for macro, value, meaning in (("ServersWithCheck", servers[0], "servers with a tool that can refuse an outdated change"), ("Servers", servers[1], "servers read"), ("ToolsWithCheck", tools[0], "writing tools with such a check"), ("ToolsWriting", tools[1], "writing tools of these servers")):
        add(macro, str(value), meaning, SURVEY, "Result")
    return found


# --- Tables and figures


def table(label: str, caption: str, columns: str, head: list[str], rows: list[list[str]], *, wide: bool = False, last: int = 0) -> str:
    """`last` rows at the end stand below a line of their own."""
    body = [" & ".join(row) + r" \\" for row in rows]
    if last:
        body.insert(len(body) - last, r"\midrule")
    star = "*" if wide else ""
    return "\n".join([
        rf"\begin{{table{star}}}[t]", r"\centering\small", rf"\caption{{{caption}}}", rf"\label{{tab:{label}}}",
        rf"\begin{{tabular}}{{{columns}}}", r"\toprule", " & ".join(head) + r" \\", r"\midrule", *body, r"\bottomrule", r"\end{tabular}", rf"\end{{table{star}}}", "",
    ])


def table_runs() -> str:
    rows = []
    for name, shown in DATABASES.items():
        models = [row for row in at(RECORDED, "runs", name).values()]
        kept = [row for row in models if not row["left_out"]]
        rows.append([shown, f"{len(kept)} of {len(models)}" if len(kept) < len(models) else str(len(kept)), whole(sum(row["runs"] for row in kept)), whole(sum(row["what_became_of_them"].get("usable", 0) for row in kept)), whole(sum(row["right"] for row in kept))])
    total = [r"Together", "", *[whole(sum(int(row[column].replace("{,}", "")) for row in rows)) for column in (2, 3, 4)]]
    return table("runs", "Recorded runs. \\emph{Right}: usable, and right by the benchmark's published verdict and by our own check.", "lrrrr", ["Database", "Models", "Runs", "Usable", "Right"], [*rows, total], last=1)


def table_databases() -> str:
    rows = []
    for name, shown in DATABASES.items():
        found, some = at(RECORDED, "databases", name), means(name)
        cell = lambda measure, some=some: with_interval(some.get(measure))  # noqa: E731
        rows.append([shown, f"{found['models_with_pairs_at_risk']} of {found['models']}", cell("order_can_matter"), cell("no_turn_explains_it"), cell("at_risk") if name == "workbench" else "no judge", cell("news"), cell("upper_bound") if name == "workbench" else "no judge"])
        if name == "workbench":
            rows.append([r"\quad on a log scale", "", *[
                bare(some[measure]["value"]) + " " + log_interval(at(INTERVALS, "mean_of_the_models", measure, "interval_95_on_a_log_scale"))
                for measure in ("order_can_matter", "no_turn_explains_it", "at_risk", "news", "upper_bound")
            ]])
    return table(
        "databases",
        "Pairs of tasks done by the same model, in percent, averaged over the models, with 95\\% intervals. \\emph{Order can matter}: of all pairs. The other columns: of the pairs that were right alone. \\emph{News} and \\emph{upper bound}: share of runs in which both agents start together. \\emph{Models}: with at least one pair that no turn explains, and in WorkBench with at least one pair at risk. Intervals of the small databases rest on a few pairs and say little. The usual intervals of WorkBench are too short, so its second line repeats the values with intervals on a logarithmic scale (\\autoref{sec:method}). In $\\tau^2$-bench, a pair counts under \\emph{no turn explains it} if any combination of its runs does.",
        "llrrrrr", ["Database", "Models", "Order can matter", "No turn explains it", "At risk", "News", "Upper bound"], rows, wide=True,
    )


def table_kinds() -> str:
    example = {
        "two meetings at one time": "both book 13:00 (phantom)", "a change is gone": "one of two moves of a meeting (lost update)",
        "a record as after neither turn": "a booking and a clean-up miss each other", "part of each turn": "leads split between two owners",
    }
    rows = [[kind[0].upper() + kind[1:], example[kind], bare(means("workbench")[f"share_of_errors, {kind}"]["value"])] for kind in KINDS]
    return table("kinds", "What is wrong with the records after an error in WorkBench, in percent of the errors, averaged over the models.", "llr", ["Kind", "Example", "Share"], rows)


def table_checks() -> str:
    def cell(measure: str) -> str:
        value = means("workbench").get(measure)
        return bare(value["value"]) if value and value["value"] is not None else "0"

    rows = [[kind[0].upper() + kind[1:], *[cell(f"errors_stopped_by_check, {check}, {kind}") for check in CHECKS]] for kind in KINDS]
    rows.append(["All errors", *[cell(f"errors_stopped_by_check, {check}") for check in CHECKS]])
    rows.append(["Refused without need, of all runs", *[cell(f"needlessly_stopped_by_check, {check}") for check in CHECKS]])
    return table("checks", "What each check would have refused in WorkBench. First rows: percent of the errors of this kind. Last row: percent of all runs of pairs that were right alone.", "lrrrr", ["", *CHECKS.values()], rows, wide=True, last=2)


def table_live() -> str:
    rows = []
    for group, shown in (("risky", "Risky pairs"), ("book, all meetings shown", "Two bookings, all meetings shown"), ("share no table", "Controls that share no table")):
        row = [shown]
        for file in LIVE.values():
            found = at(file, "by_group", group)
            foretold = found["of_the_runs_never_in_turn_foretold"]
            row += [str(found["pairs"]), bare(found["never_in_turn"]), bare(foretold) if foretold is not None else "--"]
        rows.append(row)
    return table("live", "Live agents, and what their runs alone foretell. \\emph{Damaged}: percent of the runs that start together and end as no turn does with the same replies. \\emph{Foretold}: percent of the damaged runs.", "l" + "rrr" * len(LIVE), ["", *[f"{model}: {what}" if what == "pairs" else what for model in LIVE for what in ("pairs", "damaged", "foretold")]], rows, wide=True)


def table_groups() -> str:
    groups, rows = at(RECORDED, "groups"), []
    for name, shown in DATABASES.items():
        row = [shown]
        for size in (3, 4, 5):
            found = groups.get(f"{name}, {size} agents")
            row += [whole(found["median_calls_with_dpor"]), whole(found["median_calls_if_equal_states_are_joined"])] if found and found["searched_in_both_ways"] else ["--", "--"]
        if any(cell != "--" for cell in row[1:]):
            rows.append(row)
    return table("groups", "Tool calls to follow every order without news of a group of agents: with DPOR, and with a search that joins equal states. Median over the groups that both searches finished. Dashes: none did, or none was drawn.", "lrrrrrr", ["Database", "3: DPOR", "joined", "4: DPOR", "joined", "5: DPOR", "joined"], rows, wide=True)


def figure_models() -> str:
    right, models = at(RECORDED, "better_models", "right_alone"), at(RECORDED, "databases", "workbench", "by_model")
    points = "\n".join(f"  ({100 * right[model]:.1f}, {100 * models[model]['at_risk']:.4f})  % {model}" for model in sorted(models, key=lambda model: right[model]))
    return "\n".join([
        r"\begin{figure}[t]", r"\centering", r"\begin{tikzpicture}",
        r"\begin{axis}[width=\columnwidth, height=0.62\columnwidth, xlabel={Tasks done right alone (\%)}, ylabel={Pairs at risk (\%)}, ymin=0, xmin=0, xmax=100, grid=major, grid style={gray!25}, tick label style={font=\footnotesize}, label style={font=\footnotesize}, scaled y ticks=false, yticklabel style={/pgf/number format/fixed, /pgf/number format/precision=2}]",
        r"\addplot[only marks, mark=*, mark size=1.6pt, color=blue!60!black] coordinates {", points, "};",
        r"\end{axis}", r"\end{tikzpicture}",
        rf"\caption{{Every dot is one of the {len(models)} models in WorkBench. Models that do more tasks right have a larger share of pairs at risk.}}", r"\label{fig:models}", r"\end{figure}", "",
    ])


# --- The tables of the pages in docs


def markdown(head: list[str], rows: list[list[str]]) -> str:
    return "\n".join("| " + " | ".join(row) + " |" for row in [head, ["---"] * len(head), *rows])


def plain(text: str) -> str:
    return text.replace("{,}", ",").replace(r"\%", "%").replace("$-$", "−").replace(r"$\tau^2$", "τ²")


def with_interval(value: dict[str, Any] | None) -> str:
    """In percent, like the captions say."""
    if not value or value["value"] is None:
        return "0"
    return bare(value["value"]) + (f" {interval(value['interval_95'])}" if value["value"] and value["interval_95"] else "")


def means(database: str) -> dict[str, Any]:
    return at(RECORDED, "databases", database, "mean_of_the_models")


def shown_runs() -> str:
    rows = []
    for name, shown in DATABASES.items():
        models = list(at(RECORDED, "runs", name).values())
        kept = [row for row in models if not row["left_out"]]
        usable = sum(row["what_became_of_them"].get("usable", 0) for row in kept)
        number = sum(row["runs"] for row in kept)
        rows.append([plain(shown), f"{len(kept)}" + (f" of {len(models)}" if len(kept) < len(models) else ""), f"{number:,}", f"{usable:,} ({100 * usable / number:.1f}%)", f"{sum(row['right'] for row in kept):,}"])
    return markdown(["Database", "Models", "Runs", "Usable", "Right alone"], rows)


def shown_databases() -> str:
    rows = []
    for name, shown in DATABASES.items():
        found, some, judged = at(RECORDED, "databases", name), means(name), name == "workbench"
        rows.append([
            plain(shown), f"{found['models_with_pairs_at_risk']} of {found['models']}", with_interval(some.get("order_can_matter")), with_interval(some.get("no_turn_explains_it")),
            with_interval(some.get("at_risk")) if judged else "–", with_interval(some.get("chance")), with_interval(some.get("news")), with_interval(some.get("upper_bound")),
        ])
    return markdown(["Database", "Models with pairs at risk", "Order can matter", "No turn explains it", "Errors: pairs at risk", "Chance", "News", "Upper bound"], rows)


def shown_checks() -> str:
    some = means("workbench")
    cell = lambda measure: bare(some[measure]["value"]) if some.get(measure) and some[measure]["value"] is not None else "0"  # noqa: E731
    rows = [[kind[0].upper() + kind[1:], cell(f"share_of_errors, {kind}"), *[cell(f"errors_stopped_by_check, {check}, {kind}") for check in CHECKS]] for kind in KINDS]
    rows += [
        ["**All errors**", "100", *[with_interval(some.get(f"errors_stopped_by_check, {check}")) for check in CHECKS]],
        ["Pairs that stay at risk in some order", "–", *[cell(f"at_risk_with_check, {check}") for check in CHECKS]],
        ["Runs refused without need, of all runs", "–", *[cell(f"needlessly_stopped_by_check, {check}") for check in CHECKS]],
    ]
    return markdown(["", "Share of the errors", *[f"Stopped: {check.lower()}" if check != "Both" else "Stopped: both" for check in CHECKS.values()]], rows)


def shown_timings() -> str:
    rows = []
    for name, shown in DATABASES.items():
        some = means(name)
        if at(RECORDED, "databases", name, "models_with_pairs_at_risk"):
            rows.append([plain(shown), *[with_interval(some.get(f"chance_at_risk, {kind}")) if kind == "measured" else bare(some[f"chance_at_risk, {kind}"]["value"]) for kind in ("measured", *TIMINGS)]])
    return markdown(["Database", "Measured times", *[kind[0].upper() + kind[1:] for kind in TIMINGS]], rows)


def shown_better() -> str:
    rows = []
    for what, shown in (("all_pairs", "All pairs that the model did right alone"), ("common_pairs", "Only pairs that at least 18 of 24 models did right")):
        for measure, name in (("at_risk", "Pairs at risk"), ("chance", "Chance"), ("chance_at_risk", "Chance, within pairs at risk")):
            row = at(RECORDED, "better_models", what, measure)
            rows.append([shown, name, plain(decimal(row["correlation"], 2)), f"{row['p']:.5f}".rstrip("0") if row["p"] < 0.001 else f"{row['p']:.2f}"])
    return markdown(["Pairs", "Compared with", "Rank correlation", "p"], rows)


def shown_groups() -> str:
    rows = []
    for name, shown in DATABASES.items():
        for size in (3, 4, 5):
            if not (row := at(RECORDED, "groups").get(f"{name}, {size} agents")) or not row["groups"]:
                continue
            new = sum(n for part, n in row["smallest_part_with_such_an_order"].items() if part != "2")
            calls = [f"{round(row[what]):,}" if what in row else "–" for what in ("median_calls_with_dpor", "median_calls_if_equal_states_are_joined")]
            rows.append([plain(shown), str(size), str(row["groups"]), str(row["groups"] - row["searched_in_neither_way"]), str(row["no_turn_explains_some_order"]), str(new), *calls, str(row["searched_again_for_a_late_conflict"])])
    return markdown(["Database", "Agents", "Groups", "Searched completely", "No turn explains some order", "New", "Calls with DPOR", "Calls if equal states are joined", "DPOR started again"], rows)


def shown_weights() -> str:
    every = sum(sum(some["of"].values()) for some in cases().values())
    rows = []
    for name, how in zip(WEIGHTS, ("Clear harm", "Clear harm", "Mild", "Open to debate")):
        some = cases()[name]
        number = sum(some["of"].values())
        rows.append([name, how, str(some["pairs"]), f"{number} ({100 * number / every:.0f}%)", f"{sum(value > 0 for value in some['of'].values())} of {len(some['of'])}"])
    return markdown(["What happens", "Weight", "Pairs of tasks", "Pairs of all models together", "Models with such a pair"], rows)


def shown_twice() -> str:
    found = at(TWICE_FILE, "all_models")
    shown = {
        "only_when_they_overlap": "Only when the agents overlap. In turn, the second one is shown the other meeting before it books", "even_in_turn": "Even in turn, because the calendar search hides the other meeting",
        "never": "Never, as long as nobody hears anything new",
    }
    return markdown(["When does the model book two meetings at one time?", "Pairs of all models together"], [[text, f"{found[what]:,} ({100 * found[what] / sum(found.values()):.0f}%)"] for what, text in shown.items() if what in found])


def shown_textbook() -> str:
    found, rows = at(TEXTBOOK, "textbook"), []
    lines = [(plain(shown), "by record", [f"{name}, {size} agents" for size in (3, 4, 5)]) for name, shown in DATABASES.items()]
    lines += [("**All**", "by record", ["all"]), ("All, with source sets", "source sets", ["all"])]
    for shown, mode, places in lines:
        if some := [found[mode][place] for place in places if place in found[mode]]:
            sums = [sum(row[what] for row in some) for what in ("groups", "a_conflict_depends_on_the_order", "misses_an_end", "calls", "calls_of_the_proved_search")]
            rows.append([shown, *[f"{number:,}" for number in sums]])
    return markdown(["Database", "Groups", "Two calls conflict in some orders only", "The textbook search misses an end", "Its tool calls", "Those of the proved search"], rows)


def shown_intervals() -> str:
    names = {
        "order_can_matter": "Order can matter", "no_turn_explains_it": "No turn explains it", "at_risk": "Pairs at risk", "chance": "Chance", "news": "News", "upper_bound": "Upper bound",
        "chance_at_risk, measured": "Chance in a pair at risk",
    }
    held, rows = at(INTERVALS, "share_of_intervals_that_hold_the_truth"), []
    for measure, name in names.items():
        some = at(INTERVALS, "mean_of_the_models", measure)
        share = lambda kind, measure=measure: f"{100 * held[f'average/{measure}/{kind}']:.0f}%"  # noqa: E731
        log = some["interval_95_on_a_log_scale"]
        rows.append([name, with_interval(some), share("usual"), log_interval(log) if log else "–", share("log")])
    return markdown(["WorkBench, average of the models", "Interval of our rules", "Holds the truth in", "On a log scale", "Holds the truth in"], rows)


PAGES: dict[str, dict[str, Callable[[], str]]] = {
    "docs/recorded-runs.md": {
        "runs": shown_runs, "databases": shown_databases, "weights": shown_weights, "timings": shown_timings, "double bookings": shown_twice,
        "better models": shown_better, "intervals": shown_intervals, "checks": shown_checks, "groups": shown_groups,
    },
    "docs/dpor-for-tool-calls.md": {"textbook": shown_textbook},
}


def with_tables(page: str) -> str:
    """The text of this page with new tables."""
    text = (ROOT / page).read_text(encoding="utf-8")
    for name, make in PAGES[page].items():
        text, found = re.subn(rf"(<!-- table: {name} -->\n).*?(\n<!-- end -->)", lambda marks, make=make: marks[1] + make() + marks[2], text, flags=re.S)
        if found != 1:
            raise SystemExit(f"{page} needs exactly one place for the table {name!r}, and has {found}")
    return text


# --- Write or check


FILES: dict[str, Callable[[], str]] = {
    "table-runs.tex": table_runs, "table-databases.tex": table_databases, "table-kinds.tex": table_kinds, "table-checks.tex": table_checks,
    "table-live.tex": table_live, "table-groups.tex": table_groups, "figure-models.tex": figure_models,
}


def files(named: str) -> str:
    """A link to each of these files."""
    return " and ".join(f"[{Path(file).name}](../../{file})" for file in named.split(" and "))


def generated() -> dict[str, str]:
    """Every file of paper/generated with its text."""
    found = numbers()
    if len({number.macro for number in found}) < len(found):
        raise SystemExit("two numbers have the same name")
    note = "% Written by scripts/make_paper.py. Do not edit.\n"
    ledger = [
        "# Where the numbers of the paper come from", "", "Written by [make_paper.py](../../scripts/make_paper.py). Do not edit. The tables and the figure read the same files.", "",
        "| Macro | Value | Meaning | File | Where |", "| --- | --- | --- | --- | --- |",
        *[f"| `\\{n.macro}` | {plain(n.shown)} | {n.meaning} | {files(n.file)} | {n.where.replace('*', chr(92) + '*')} |" for n in found], "",
    ]
    return {
        "numbers.tex": note + "".join(f"\\newcommand{{\\{n.macro}}}{{{n.shown}}}\n" for n in found),
        "numbers.md": "\n".join(ledger),
        **{name: note + make() for name, make in FILES.items()},
    }


def out_of_date() -> list[str]:
    files = generated()
    there = {path.name for path in OUT.glob("*")} if OUT.is_dir() else set()
    stale = {name for name, text in files.items() if name not in there or (OUT / name).read_text(encoding="utf-8") != text} | (there - set(files))
    return sorted(stale | {page for page in PAGES if with_tables(page) != (ROOT / page).read_text(encoding="utf-8")})


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="write nothing, and fail if a file is out of date")
    if parser.parse_args().check:
        if stale := out_of_date():
            raise SystemExit(f"Out of date: {', '.join(stale)}")
        print("The paper's numbers agree with the reports.")
        return
    OUT.mkdir(parents=True, exist_ok=True)
    for name, text in generated().items():
        (OUT / name).write_text(text, encoding="utf-8")
    for page in PAGES:
        (ROOT / page).write_text(with_tables(page), encoding="utf-8")
    print(f"{len(FILES) + 2} files written to {OUT.relative_to(ROOT)}, and {sum(map(len, PAGES.values()))} tables to {' and '.join(PAGES)}")


if __name__ == "__main__":
    main()
