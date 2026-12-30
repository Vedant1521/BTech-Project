"""Cases from the live pilots for two readers, who judge them before they know what our pair judge says (step 4.16).

`make` draws 20 endings of the pilots and writes a page that opens in every browser. For each case it shows the two
jobs and the records before and after, but neither what our judge says nor in which order the agents acted.
`compare` takes what both readers saved, and shows where they and the judge agree.

The page holds texts that a model wrote, and `key.json` holds the judge's answers. Both stay on this computer.
**Readers: please do not open `key.json`, and read no further here before both of you have saved your answers.**

    PYTHONHASHSEED=0 PYTHONPATH=src python scripts/pilot_cases.py make
    PYTHONPATH=src python scripts/pilot_cases.py compare answers-1.json answers-2.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import re
import sys
from collections import Counter, defaultdict
from collections.abc import Iterable, Iterator
from html import escape
from pathlib import Path
from typing import Any, NamedTuple

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

OUT = ROOT / "runs" / "pilot-reading"
PILOTS = [ROOT / "runs" / "live-pilot" / name for name in ("inkling", "lightning")]
SEED = 20261231
DAMAGE, OTHER, RIGHT = "wrong, and no turn ends so", "wrong, but a turn ends so or an agent failed alone", "right"
WANTED = {OTHER: 4, DAMAGE: 8, RIGHT: 8}  # the rarest first, because every pair of jobs is used once
DONE = {"yes": "Yes", "no": "No", "unsure": "I cannot tell"}
HARM = {"clear": "Clear harm", "mild": "Mild", "none": "None"}
TABLES = {"calendar_events": "Calendar", "project_tasks": "Tasks", "crm_data": "Customers", "emails": "E-mails"}
AREAS = {"calendar": "calendar_events", "project_management": "project_tasks", "customer_relationship_manager": "crm_data", "email": "emails"}
IN_ORDER_OF = {"calendar_events": "event_start", "project_tasks": "assigned_to_email", "crm_data": "customer_name", "emails": "sent_datetime"}
DAILY = {"Visits": "analytics_total_visits_count", "Engaged users": "analytics_engaged_users_count", "Average session, seconds": "analytics_get_average_session_duration"}


class Ending(NamedTuple):
    """How one search of a pilot can end."""

    tasks: tuple[str, str]
    kind: str
    model: str
    group: str
    reply_set: int
    changed: dict[str, Any]


Records = dict[str, set[str]]  # table -> numbers of its records


# --- What the pilots ended in


def endings_of(run: Path, about: dict[tuple[str, str], Records]) -> Iterator[Ending]:
    """All endings of a pilot. `about` collects the records that a pair of jobs is about, over all orders and pilots."""
    import run_live_pilot as pilot
    from order_study.databases import database

    settings, report = (json.loads((run / name).read_text()) for name in ("settings.json", "report.json"))
    stored = pilot.Stored(run / "replies.jsonl", settings["model"], json.dumps(settings["options"]), 0)
    if hashlib.sha256(stored.log.read_bytes()).hexdigest() != report["log_sha256"]:
        raise SystemExit(f"{stored.log} does not hold the replies of the report next to it")
    benchmark = database("workbench")  # its judge is the one of the main study
    for pair in report["pairs"]:
        group, one, other = pair["group"], *sorted(pair["tasks"])
        judge, records = benchmark.judge(one, other), about.setdefault((one, other), defaultdict(set))
        for changed in benchmark.answers_in_turn(one, other):
            note(records, changed)
        for reply_set, found in enumerate(pair["sets"]):
            if "unfinished" in found:
                continue
            orders = pilot.search(pilot.replay(stored), (group, *pair["tasks"]), reply_set)
            able = all(report["alone"][task][reply_set]["done"] for task in (one, other))
            for area, number in shown(orders):
                records[AREAS[area]].add(number)
            for result in sorted(set(orders.ends.values())):
                changed = orders.changed(min(state for state, end in orders.ends.items() if end == result))
                note(records, changed)
                kind = RIGHT if judge(result, [], [], {}) else DAMAGE if able and result not in orders.in_turn else OTHER
                yield Ending((one, other), kind, run.name, group, reply_set, changed)


def shown(orders: Any) -> Iterator[tuple[str, str]]:
    """The records that a tool named to an agent, in any order."""
    for agent in orders.agents:
        for told in list(agent.steps):
            for position, text in enumerate(told):
                if call := agent.steps[told[:position]].call:
                    yield from orders.source.numbers(call[0], text)


def note(records: Records, changed: dict[str, Any]) -> None:
    for table, change in changed.items():
        records[table] |= set(change["rows"])


def draw(endings: Iterable[Ending], wanted: dict[str, int] = WANTED, seed: int = SEED) -> list[Ending]:
    """So many cases of each kind, at most one for every pair of jobs, in an order that says nothing."""
    rng, left = random.Random(seed), defaultdict(list)
    for ending in endings:
        left[ending.tasks].append(ending)
    cases = []
    for kind, number in wanted.items():
        fits = sorted(tasks for tasks, found in left.items() if any(ending.kind == kind for ending in found))
        if len(fits) < number:
            raise SystemExit(f"Only {len(fits)} pairs of jobs are left for {number} cases of a kind")
        cases += [rng.choice([ending for ending in left.pop(tasks) if ending.kind == kind]) for tasks in rng.sample(fits, number)]
    rng.shuffle(cases)
    return cases


# --- The page


def cell(value: Any) -> str:
    """The text of a cell. The benchmark writes line breaks as two characters."""
    from workflow_specs.original_workbench import _load

    value = _load(value)
    return "" if value is None or value != value else str(value).replace("\\n", "\n").strip()


def rows_after(source: Any, table: str, numbers: set[str], change: dict[str, Any]) -> list[tuple[str, dict[str, tuple[str, str]]]]:
    """What happened to each record: whether it changed, and every cell before and after. New records are always there."""
    columns, places = list(source._start[table].columns), source._place[table]
    found = []
    for number in numbers | set(change.get("rows", {})):
        if number not in places:
            continue  # the number of a record that an agent made in another order
        before = {column: cell(value) for column, value in zip(columns, source._rows[table][places[number]])}
        after = change.get("rows", {}).get(number, {})
        if after is None:
            found.append(("deleted", {column: (value, "") for column, value in before.items()}))
        else:
            now = before | {column: cell(value) for column, value in after.items()}
            found.append(("changed" if now != before else "", {column: (before.get(column, ""), value) for column, value in now.items()}))
    found += [("new", {column: ("", cell(row.get(column))) for column in columns}) for row in change.get("new", [])]
    at = IN_ORDER_OF[table]
    return sorted(found, key=lambda row: (row[1][at][1] or row[1][at][0], json.dumps(row)))


def as_table(columns: list[str], rows: Iterable[tuple[str, dict[str, tuple[str, str]]]]) -> str:
    def shows(what: str, before: str, after: str) -> str:
        if what == "deleted":
            return f"<del>{escape(before)}</del>"
        if what == "changed" and before != after:
            return f"<del>{escape(before) or '(empty)'}</del> <ins>{escape(after) or '(empty)'}</ins>"
        return escape(after)

    head = "".join(f"<th>{escape(column.replace('_', ' '))}</th>" for column in columns)
    def fits(cells: tuple[str, str]) -> str:
        return " class='short'" if max(map(len, cells)) <= 20 else ""  # so that no date is broken into two lines

    body = "".join(
        f"<tr class='{what or 'same'}'><td>{what}</td>{''.join(f'<td{fits(cells[c])}>{shows(what, *cells[c])}</td>' for c in columns)}</tr>" for what, cells in rows
    )
    return f"<div class='wide'><table><tr><th></th>{head}</tr>{body}</table></div>"


def days(change: dict[str, Any], source: Any) -> set[str]:
    """The days on which a meeting changed."""
    place, columns = source._place["calendar_events"], list(source._start["calendar_events"].columns)
    starts = [row.get("event_start") for row in [*change.get("new", []), *(row or {} for row in change.get("rows", {}).values())]]
    starts += [source._rows["calendar_events"][place[number]][columns.index("event_start")] for number in change.get("rows", {})]
    return {found[0] for start in starts if (found := re.match(r"\d{4}-\d\d-\d\d", str(start)))}


def one_case(number: int, source: Any, tasks: tuple[str, str], changed: dict[str, Any], records: Records) -> str:
    parts = [f"<section id='case-{number}'><h2>Case {number}</h2>"]
    parts += [f"<p class='job'><b>Job {name}:</b> {escape(source.texts[task])}</p>" for name, task in zip("AB", tasks)]
    same = []
    for table, title in TABLES.items():
        change, numbers = changed.get(table, {}), set(records.get(table, ()))
        if table == "calendar_events":  # the whole of every day on which something happened
            on = days(change, source)
            at = list(source._start[table].columns).index("event_start")
            numbers |= {row[0] for row in source._rows[table] if str(row[at])[:10] in on}
        if rows := rows_after(source, table, numbers, change):
            columns = [column for column in source._start[table].columns if column not in source.numbered]
            if counts := Counter(what for what, _cells in rows if what):
                happened = ", ".join(f"{counts[what]} {what}" for what in ("changed", "new", "deleted") if counts[what])
                parts.append(f"<h3>{title} after both jobs: {happened}</h3>{as_table(columns, rows)}")
            else:
                same.append(f"<details><summary>{title}: nothing changed. {len(rows)} records for comparison</summary>{as_table(columns, rows)}</details>")
    parts += same
    for name, words, answers in (
        ("done", "1. Would you accept these records as both jobs done, one after the other, in either order?", DONE),
        ("harm", "2. If something is wrong: how bad is that for the person who gave the jobs? If nothing is wrong, choose None.", HARM),
    ):
        choices = "".join(f"<label><input type='radio' name='{name}-{number}' value='{value}'> {text}</label>" for value, text in answers.items())
        parts.append(f"<fieldset><legend>{words}</legend>{choices}</fieldset>")
    parts.append(f"<label class='note'>What is wrong, or why can you not tell? One sentence is enough.<textarea id='note-{number}' rows='2'></textarea></label></section>")
    return "\n".join(parts)


def all_records(source: Any) -> str:
    """The start tables, so that a reader can look up what an agent may have overlooked."""
    parts = []
    for table, title in TABLES.items():
        columns = [column for column in source._start[table].columns if column not in source.numbered]
        rows = [("", cells) for _what, cells in rows_after(source, table, set(source._place[table]), {})]
        parts.append(f"<details><summary>{title}: {len(rows)} records</summary>{as_table(columns, rows)}</details>")
    counts = {title: json.loads(source.call({}, tool, {}).text) for title, tool in DAILY.items()}
    dates = sorted(set().union(*counts.values()))
    rows = [("", {"Day": ("", day), **{title: ("", f"{found.get(day, 0):.4g}") for title, found in counts.items()}}) for day in dates]
    parts.append(f"<details><summary>Visits to the website: {len(dates)} days</summary>{as_table(['Day', *DAILY], rows)}</details>")
    return "\n".join(parts)


def page(source: Any, cases: list[Ending], about: dict[tuple[str, str], Records]) -> tuple[str, str]:
    """The page, and a name for exactly these cases, so that answers to others are noticed."""
    body = "\n".join(one_case(number, source, case.tasks, case.changed, about[case.tasks]) for number, case in enumerate(cases, 1))
    sheet = hashlib.sha256(body.encode()).hexdigest()[:16]
    parts = {"SHEET": sheet, "NUMBER": str(len(cases)), "RULES": escape(source.policy), "RECORDS": all_records(source), "CASES": body}
    return re.sub("|".join(f"@{name}@" for name in parts), lambda found: parts[found[0].strip("@")], PAGE), sheet


PAGE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'">
<title>Reading @NUMBER@ cases</title>
<style>
body { font: 16px/1.5 system-ui, sans-serif; max-width: 1100px; margin: 0 auto; padding: 1rem 1rem 6rem; color: #1a1a1a; background: #fff }
section { border-top: 3px solid #444; margin-top: 3rem }
.job { background: #f1f4f8; padding: .6rem .8rem; border-radius: 6px }
.wide { overflow-x: auto; border: 1px solid #ccc }
details { margin: .5rem 0 } details .wide { max-height: 26rem; overflow-y: auto }
.short { white-space: nowrap }
table { border-collapse: collapse; font-size: 14px; width: 100% }
th, td { text-align: left; vertical-align: top; padding: .25rem .5rem; border-bottom: 1px solid #ddd; white-space: pre-line }
th { position: sticky; top: 0; background: #e8e8e8 }
tr.same { color: #555 }
tr.changed { background: #fff6d6 } tr.new { background: #dff3e3 } tr.deleted { background: #f9dfdf }
del { color: #a02020 } ins { color: #0a6030; font-weight: 600; text-decoration: none }
fieldset { margin: 1rem 0; border: 1px solid #999; border-radius: 6px }
fieldset label { display: inline-block; margin-right: 1.5rem }
textarea { display: block; width: 100%; box-sizing: border-box; font: inherit }
#bar { position: fixed; left: 0; right: 0; bottom: 0; background: #222; color: #fff; padding: .6rem 1rem }
#bar button, #bar select, #bar input { font: inherit; margin-right: .6rem }
</style></head>
<body data-sheet="@SHEET@" data-cases="@NUMBER@">
<h1>Reading @NUMBER@ cases</h1>
<p>Two assistants each got one job. Both worked on the same calendar, tasks, customers and e-mails. For each case you see the two jobs and the records after both assistants had finished. You decide whether the result is all right. The people behind the names are made up.</p>
<h3>How it works</h3>
<ul>
<li><b>Read alone,</b> and do not talk about the cases until both readers have saved their answers. Please do not look at <code>key.json</code> or at our page about the live pilots before that.</li>
<li><b>Go by what the job says.</b> We do not tell you what a program thinks of the case. Some cases are fine and some are not.</li>
<li><b>Compare with one job after the other.</b> The two jobs may touch the same record. Then a result is all right if you also get it by doing one job completely and then the other, no matter which comes first. Example: one job adds 10 to a number, and the other doubles it. From 5 you get 30 or 20, and both are all right.</li>
<li><b>Exact wording does not matter,</b> as long as the right thing was written to the right person.</li>
<li><b>Yellow</b> records were changed, <b>green</b> ones are new, <b>red</b> ones are deleted. The others are there for comparison. They stayed the same. Durations are in minutes.</li>
<li><b>Look up what an assistant may have overlooked</b> in the records from before, below. They open with a click, and your browser can search in them (Cmd+F or Ctrl+F).</li>
<li><b>Save at the end,</b> with the button at the bottom. The page keeps nothing by itself. You can also save in between, and load that file later.</li>
</ul>
<p><b>Both assistants were told:</b> @RULES@</p>
<h3>All records from before the jobs</h3>
@RECORDS@
@CASES@
<div id="bar"><label>I am <select id="reader"><option value="">reader …</option><option value="1">reader 1</option><option value="2">reader 2</option></select></label>
<button id="save">Save my answers</button> <label>Load: <input type="file" id="load" accept=".json"></label> <span id="state"></span></div>
<script>
const all = Number(document.body.dataset.cases), at = id => document.getElementById(id);
const picked = name => (document.querySelector(`input[name="${name}"]:checked`) || {}).value || "";
let saved = true;
function answers() {
  const found = {};
  for (let n = 1; n <= all; n++) found[n] = {done: picked(`done-${n}`), harm: picked(`harm-${n}`), note: at(`note-${n}`).value.trim()};
  return found;
}
function show() {
  const full = Object.values(answers()).filter(a => a.done && a.harm).length;
  at("state").textContent = `${full} of ${all} cases answered` + (saved ? "" : ", not saved");
}
function asFile() { return JSON.stringify({sheet: document.body.dataset.sheet, reader: at("reader").value, answers: answers()}, null, 1); }
function load(text) {
  const file = JSON.parse(text);
  if (file.sheet !== document.body.dataset.sheet) { alert("This file belongs to other cases."); return; }
  at("reader").value = file.reader;
  for (const [n, a] of Object.entries(file.answers)) {
    for (const name of ["done", "harm"]) document.querySelectorAll(`input[name="${name}-${n}"]`).forEach(box => { box.checked = box.value === a[name]; });
    at(`note-${n}`).value = a.note;
  }
  saved = true; show();
}
document.addEventListener("input", event => { if (event.target.id !== "load") { saved = false; show(); } });
at("load").addEventListener("change", async event => { if (event.target.files[0]) load(await event.target.files[0].text()); });
at("save").addEventListener("click", () => {
  if (!at("reader").value) { alert("Please say first which reader you are."); return; }
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([asFile()], {type: "application/json"}));
  link.download = `answers-${at("reader").value}.json`;
  link.click(); saved = true; show();
});
addEventListener("beforeunload", event => { if (!saved) event.preventDefault(); });
show();
</script></body></html>
"""


def make(out: Path, pilots: list[Path]) -> None:
    from measure_search_cost import save
    from workflow_specs.original_workbench import workbench

    if any(out.glob("answers-*.json")):
        raise SystemExit(f"{out} already holds answers of a reader. Other cases would not fit to them")
    about: dict[tuple[str, str], Records] = {}
    endings = [ending for run in pilots for ending in endings_of(run, about)]
    cases = draw(endings)
    text, sheet = page(workbench(), cases, about)
    key = json.dumps({"sheet": sheet, "cases": {
        str(number): {"tasks": case.tasks, "kind": case.kind, "model": case.model, "group": case.group, "reply_set": case.reply_set} for number, case in enumerate(cases, 1)
    }}, indent=1) + "\n"
    out.mkdir(parents=True, exist_ok=True)
    (out / "sheet.html").write_text(text, encoding="utf-8")
    (out / "key.json").write_text(key, encoding="utf-8")
    save(out / "drawn.json", Path(__file__), {
        "label": "cases of the live pilots for two readers. This file does not say what the judge thinks of them",
        "seed": SEED, "cases": len(cases), "sheet": sheet, "key_sha256": hashlib.sha256(key.encode()).hexdigest(),
        "page_sha256": hashlib.sha256(text.encode()).hexdigest(),
        "logs": {run.name: hashlib.sha256((run / "replies.jsonl").read_bytes()).hexdigest() for run in pilots},
    })
    print(f"{len(cases)} cases are in {out / 'sheet.html'}. Open it in a browser. Readers do not open key.json.")


# --- The comparison


def compare(key: dict[str, Any], *files: dict[str, Any]) -> dict[str, Any]:
    """Where the two readers agree with each other and with our judge. It holds no text of a reader or of a model."""
    if sorted(file["reader"] for file in files) != ["1", "2"]:
        raise SystemExit("These are not the answers of reader 1 and reader 2")
    one, other = (file["answers"] for file in sorted(files, key=lambda file: file["reader"]))
    for name, file in (("1", one), ("2", other)):
        if any(f["sheet"] != key["sheet"] for f in files):
            raise SystemExit("These answers belong to other cases")
        if missing := [n for n in key["cases"] if file.get(n, {}).get("done") not in DONE or file[n].get("harm") not in HARM]:
            raise SystemExit(f"Reader {name} has not answered case {', '.join(missing)}")
    cases = {
        n: {"kind": case["kind"], "done": [one[n]["done"], other[n]["done"]], "harm": [one[n]["harm"], other[n]["harm"]]} for n, case in key["cases"].items()
    }
    expected = {n: "yes" if case["kind"] == RIGHT else "no" for n, case in cases.items()}
    return {
        "cases": len(cases),
        "readers_agree_whether_it_is_done": sum(len(set(case["done"])) == 1 for case in cases.values()),
        "readers_agree_how_bad_it_is": sum(len(set(case["harm"])) == 1 for case in cases.values()),
        "answers_to_what_the_judge_calls": {
            words: {f"reader {who + 1}": dict(Counter(case["done"][who] for n, case in cases.items() if expected[n] == value)) for who in (0, 1)}
            for words, value in (("right", "yes"), ("wrong", "no"))
        },
        "harm_by_kind": {kind: {f"reader {who + 1}": dict(Counter(case["harm"][who] for case in cases.values() if case["kind"] == kind)) for who in (0, 1)} for kind in WANTED},
        "both_readers_against_the_judge": [n for n, case in cases.items() if case["done"] == [{"yes": "no", "no": "yes"}[expected[n]]] * 2],
        "to_talk_about": [n for n, case in cases.items() if case["done"] != [expected[n]] * 2 or len(set(case["harm"])) > 1],
        "answers": cases,
    }


def in_words(found: dict[str, Any], *files: dict[str, Any]) -> str:
    """The comparison for the two readers, with their own notes."""
    lines = [
        f"The readers agree in {found['readers_agree_whether_it_is_done']} of {found['cases']} cases whether both jobs are done, "
        f"and in {found['readers_agree_how_bad_it_is']} how bad it is.",
        f"Both contradict our judge in {len(found['both_readers_against_the_judge'])} cases: {', '.join(found['both_readers_against_the_judge']) or 'none'}.",
        *(f"What the judge calls {words}: {json.dumps(counts)}" for words, counts in found["answers_to_what_the_judge_calls"].items()),
        "", "Cases to talk about:" if found["to_talk_about"] else "No case to talk about.",
    ]
    for n in found["to_talk_about"]:
        case = found["answers"][n]
        lines.append(f"\nCase {n}. Our judge: {case['kind']}")
        for file in sorted(files, key=lambda file: file["reader"]):
            answer = file["answers"][n]
            lines.append(f"  Reader {file['reader']}: done? {DONE[answer['done']]}. Harm: {HARM[answer['harm']]}. {answer['note']}")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("what", choices=("make", "compare"))
    parser.add_argument("answers", nargs="*", type=Path, help="for compare: what the two readers saved")
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()
    if args.what == "make":
        if args.answers:
            parser.error("make takes no answers")
        if os.getenv("PYTHONHASHSEED") != "0":
            raise SystemExit("Set PYTHONHASHSEED=0 so runs are comparable")
        make(args.out, PILOTS)
        return
    if len(args.answers) != 2:
        parser.error("compare needs the answers of both readers")
    files = [json.loads(path.read_text(encoding="utf-8")) for path in args.answers]
    found = compare(json.loads((args.out / "key.json").read_text(encoding="utf-8")), *files)
    print(in_words(found, *files))
    (args.out / "comparison.json").write_text(json.dumps(found, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
