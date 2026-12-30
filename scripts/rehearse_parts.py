"""Rehearse the parts that teammates make (scripts/kaggle_parts.py), on this machine and without a model.

    PYTHONHASHSEED=0 PYTHONPATH=src python scripts/rehearse_parts.py --out runs/order-study-rehearsal/parts.json

One small study is made in pieces. "Our" machine makes every stage up to session 1 of question L2. Each other session is
the file that a teammate would get. It runs as it would on Kaggle, in new folders, and fetches everything with git from
stand-ins for the four public repositories. On the way,

- one file ends without any results, as if Kaggle had stopped it by force,
- one runs out of time, so its results are not complete, and
- the model's server breaks down in one, which goes on by itself.

The first two are made again as a whole. Then the answers are worked out here, from what is stored, and compared with the
same study made in one piece. All numbers have to be the same. See rehearse_sessions.py for the server and the clock.

With --made-on-kaggle, the pieces were made on real machines of Kaggle (`study-rehearsal` in send_to_kaggle.py), and only
the study in one piece is made here:

    PYTHONHASHSEED=0 PYTHONPATH=src python scripts/rehearse_parts.py --made-on-kaggle runs/order-study/rehearsal-on-kaggle \\
        --out runs/order-study-rehearsal/on-kaggle.json
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

import kaggle_parts as parts
import rehearse_sessions as rehearsal
import send_to_kaggle as sender
from measure_search_cost import save

NAME = "study-rehearsal"
OURS, THEIRS = 1, (2, 3, 4, 5)
STOPS = {3: ("lost", 6.0), 4: ("time", 8.0), 5: ("server", 6.0)}  # what happens in which session, after how many seconds


def stand_in_for_github(files: dict[str, bytes], top: Path) -> dict[str, parts.Place]:
    """One repository for each folder, with one more file that nobody needs."""
    places = {}
    for folder in (ROOT.name, *(f"{ROOT.name}-benchmarks/{name}" for name in ("WorkBench", "tau2-bench", "agentdojo"))):
        there = top / folder
        for name, raw in files.items():
            if name.startswith(f"{folder}/"):
                (path := there / name.removeprefix(f"{folder}/")).parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(raw)
        (there / "not-needed.txt").write_text("not needed\n", encoding="utf-8")

        def git(*command: str, there: Path = there) -> str:
            who = ("-c", "user.name=rehearsal", "-c", "user.email=rehearsal@example.invalid", "-c", "commit.gpgsign=false", "-c", "core.autocrlf=false", "-c", "core.excludesFile=")
            return subprocess.check_output(["git", "-C", str(there), *who, *command], text=True).strip()

        git("init", "-q")
        git("config", "uploadpack.allowFilter", "true")
        git("add", "--all", "--force")
        git("commit", "-q", "-m", "stand-in")
        places[folder] = parts.Place(there.as_uri(), git("rev-parse", "HEAD"))
    return places


def on_the_teammates_machine(script: Path, top: Path, stop: tuple[str, float] | None = None) -> Path | None:
    """Returns the zip file that the part has left, or nothing if it was lost."""
    top.mkdir(parents=True)
    places = {"TRIAL_IN": str(top / "in"), "TRIAL_OUT": str(top / "out"), "TRIAL_WORK": str(top / "work"), "KAGGLE_KERNEL_RUN_TYPE": "Batch"}
    with (top / "said.txt").open("w") as said:
        machine = subprocess.Popen([sys.executable, "-I", str(script)], env={"PATH": os.environ["PATH"], "HOME": os.environ.get("HOME", ""), **places}, stdout=said, stderr=said)
        if stop and stop[0] != "time":
            wait_until(lambda: (top / "out" / "trial" / "together.jsonl").exists(), machine)
            try:
                machine.wait(stop[1] / 4)
            except subprocess.TimeoutExpired:
                running = rehearsal.children_of(machine.pid)
                if stop[0] == "lost":
                    rehearsal.kill([machine.pid, *running])
                    machine.wait()
                    return None
                rehearsal.kill([pid for pid, command in running.items() if "--stand-in" in command])
        machine.wait()
    found = sorted((top / "out").iterdir())
    if [path.suffix for path in found] != [".zip"]:
        raise SystemExit(f"The part should leave one zip file, and not {[path.name for path in found]}. {top}/said.txt says why")
    return found[0]


def wait_until(ready: Callable[[], bool], machine: subprocess.Popen[bytes]) -> None:
    while not ready() and machine.poll() is None:
        try:
            machine.wait(0.05)
        except subprocess.TimeoutExpired:
            pass


def rehearse(ours: dict[str, bytes], top: Path, port: int) -> dict[str, Any]:
    packed, files = sender.pack(ours), sender.files_for(ours)
    places, out, story = stand_in_for_github(files, top / "github"), top / "study", []
    first = rehearsal.one_session(top / "ours", packed, 1, None, port, stages=rehearsal.STAGES[:-1], l2_sessions=(OURS,))
    assert first
    sender.take_over(first.parent, out, 1)
    with mock.patch.dict(sender.TRIALS, {NAME: {**sender.TRIALS[NAME], "folder": str(out)}}):
        for session in THEIRS:
            stop, again = STOPS.get(session), ""
            while True:
                changes = {**rehearsal.as_on_kaggle(port), "folder": str(out), "waits": []}
                if stop and stop[0] == "time":
                    changes |= {"most_hours": stop[1] / 3600, "minutes_to_finish": 0.02}
                script = parts.make(NAME, session, again, parts.Rehearsal(places, files, changes))
                left = on_the_teammates_machine(script, top / script.stem, stop)
                problem = parts.take_in(NAME, left) if left else "lost"
                story.append({"session": session, "file": script.name, "bytes": script.stat().st_size, "stop": stop and stop[0], "problem": problem})
                print(json.dumps(story[-1]), flush=True)
                if not problem:
                    break
                if not again:
                    stop, again = None, problem
                else:
                    raise SystemExit(f"Session {session} failed twice. {top / script.stem}/said.txt says why")
        parts.finish(NAME)
        said = parts.state(NAME)
    print(said)
    return {"study": rehearsal.STUDY, "parts": story, "state": said.splitlines(), **next_to_one_piece(out, top, packed, port)}


def next_to_one_piece(out: Path, top: Path, packed: bytes, port: int) -> dict[str, Any]:
    """Put everything into one folder, make the same study in one piece, and compare the two."""
    folders, together = [out, *sorted((out / "parts").iterdir())], top / "together"
    shutil.copytree(out, together, ignore=shutil.ignore_patterns("parts", "failed-parts", "for-teammates", "machines"))
    for folder in folders[1:]:
        shutil.copytree(folder / "forecasts", together / "forecasts", dirs_exist_ok=True)
    runs = [line for folder in folders for line in rehearsal.lines_of(folder / "together.jsonl")]
    whole, cut_off = rehearsal.without_a_stop(top, packed, port, out / "settings.json", runs)
    replies = {line["key"]: line["message"] for folder in folders for line in rehearsal.lines_of(folder / "replies.jsonl") if "message" in line}
    again_there = {line["key"]: line["message"] for line in rehearsal.lines_of(whole / "replies.jsonl") if "message" in line}
    exact = [rehearsal.forecast_as_planned(folder, top / name) for name, folder in (("exact", out), ("exact-whole", whole))]
    return {
        "steps_that_an_agent_fell_behind_at_most": [max(map(rehearsal.furthest_behind, folders)), rehearsal.furthest_behind(whole)],
        "overlapping_runs": sum("acts" in line for line in runs), "overlapping_runs_cut_off": sum(cut_off.values()),
        "machines_of_each_session": json.loads((out / "together.json").read_text(encoding="utf-8"))["machines_of_each_session"],
        "replies": len(replies), "replies_of_the_study_in_one_piece": len(again_there), "of_these_different": sum(replies.get(key) != message for key, message in again_there.items()),
        "compared": rehearsal.compare(together, whole), "forecast_as_planned": {"values": len(exact[0]), "different": sorted(where for where in exact[0].keys() | exact[1].keys() if exact[0].get(where, "none") != exact[1].get(where, "none"))},
    }


def made_on_kaggle(out: Path, top: Path, packed: bytes) -> dict[str, Any]:
    settings = json.loads((out / "settings.json").read_text(encoding="utf-8"))
    machines = {**{path.name: path / "facts.json" for path in (out / "machines").iterdir()}, **{path.name: path / "machine" / "facts.json" for path in (out / "parts").iterdir()}}
    with mock.patch.object(rehearsal, "STUDY", settings["study"]):
        found = next_to_one_piece(out, top, packed, int(settings["base_url"].split(":")[-1].split("/")[0]))  # the port belongs to the settings, which have to be the same
    return {
        "study": settings["study"], "sent": [{key: line[key] for key in ("session", "stages", "l2_sessions", "hours", "commit")} for line in rehearsal.lines_of(out / "sent.jsonl")],
        "machines": {name: {key: facts.get(key) for key in ("seconds", "problem", "our_commit", "servers_that_broke_down")} | {"processors": facts["machine"]["processors"]} for name, path in sorted(machines.items()) for facts in [json.loads(path.read_text(encoding="utf-8"))]},
        "starts": [{key: value for key, value in line.items() if key != "time"} for line in rehearsal.lines_of(out / "starts.jsonl")], **found,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, help="write what came out into this file")
    parser.add_argument("--port", type=int, default=18400)
    parser.add_argument("--made-on-kaggle", type=Path, metavar="FOLDER", help="a finished study whose pieces were made there")
    parser.add_argument("--not-committed", action="store_true", help="use the files of this folder as they are now")
    parser.add_argument("--keep", type=Path, help="an empty folder for everything that the machines leave")
    args = parser.parse_args()
    if os.getenv("PYTHONHASHSEED") != "0":
        raise SystemExit("Set PYTHONHASHSEED=0 so runs are comparable")
    with tempfile.TemporaryDirectory() as folder:
        ours, top = sender.files_here() if args.not_committed else sender.committed(sender.last_commit()), (args.keep or Path(folder)).resolve()
        found = made_on_kaggle(args.made_on_kaggle.resolve(), top, sender.pack(ours)) if args.made_on_kaggle else rehearse(ours, top, args.port)
    different = sum(len(one["different"]) for one in (*found["compared"].values(), found["forecast_as_planned"])) + found["of_these_different"]
    print(json.dumps({key: value for key, value in found.items() if key not in ("compared", "study", "parts", "state", "sent", "machines", "starts")}, indent=1))
    print(json.dumps({name: [one["values"], one["by_the_clock_and_different"], one["different"][:5]] for name, one in found["compared"].items()}))
    if args.out:
        save(args.out, Path(__file__), found)
    if problem := rehearsal.verdict(different, max(found["steps_that_an_agent_fell_behind_at_most"])):
        raise SystemExit(problem)


if __name__ == "__main__":
    main()
