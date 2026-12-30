"""Let a teammate make a part of the study on their own Kaggle account (docs/free-gpus.md#when-teammates-run-a-part).

    PYTHONPATH=src python scripts/kaggle_parts.py make study --l2-session 3      one .py file that the teammate starts on Kaggle
    PYTHONPATH=src python scripts/kaggle_parts.py take-in study results.zip      check what came back, and put it next to ours
    PYTHONPATH=src python scripts/kaggle_parts.py state study                    who makes which session
    PYTHONPATH=src python scripts/kaggle_parts.py finish study                   when all sessions are here: the stages `together` and `answers`

A part is one complete session of question L2, because its forecast and its overlapping runs have to come from the same
machine (rule 8 of docs/order-study-rules-draft.md). Our own machine makes all other stages, because each of them needs
the replies of the ones before.

The file holds no key and no reply. It fetches our code and the benchmarks from their public repositories at fixed commits
and checks every file. So our last commit must be on GitHub.

What comes back keeps its own folder, parts/l2-session-3, and is never changed. The study's program reads it next to our
own logs. A part that did not finish goes to failed-parts/ and is not used. Then `make` it again as a whole, with the reason
in --again. parts.jsonl notes every file that was made and what came of it, so nobody can pick the better one of two.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path
from typing import Any, NamedTuple

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

import send_to_kaggle as sender
from live_agents.files import write_whole
from live_agents.k1 import ReplyLog
from run_order_study import PART_FINISHED, REHEARSAL
from study_pairs import all_replies
from study_together import RunLog, check_forecast
from workflow_specs.original_tools import BENCHMARKS

GIVEN = ("settings.json", "service.json", "choose.json")  # what the stage `together` needs of the stages before it. No replies are among them
LARGEST = 900_000  # bytes. Kaggle's pages do not say how large a script may be, so we stay below 1 MB
SAYS = '''"""Session {session} of question L2, for one teammate. {costs}

Only you can start this, on your own Kaggle account. It needs no key and no password, so please give none to anybody.

 1. On kaggle.com, create a new notebook, and keep it private. Then choose File > Editor Type > Script.
 2. Delete everything in the editor, and paste this whole file.
 3. In the settings, turn on `Internet`, and choose the accelerator `{accelerator}`. Without a verified phone number, Kaggle
    gives you neither.
 4. Do not press Run. Press `Save Version`, and choose `Save & Run All`. Now you can close the page.
 5. When it has ended, open the version. The last lines of its log say whether it finished.
 6. Under `Output`, download {results}. If it is not there, Kaggle ended the run by force. Then just say so.
    Send it back to the person who gave you this file. Please do not put it anywhere public. It holds the model's replies.

Please start it once only, also if it fails. Then send back what it left. We repeat a part that failed as a whole, and
nobody may choose between two results. The one exception: if the last lines say THE MODEL WAS NOT ASKED YET, change what
they name, for example a missing GPU, and start it again.
"""'''


class Place(NamedTuple):
    url: str
    commit: str


class Refused(SystemExit):
    """This is not what the part should have left. Nothing was copied."""


# --- The notes about all parts


def lines_of(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []


def note(out: Path, **entry: Any) -> None:
    with (out / "parts.jsonl").open("a", encoding="utf-8") as file:
        file.write(json.dumps({**entry, "time": round(time.time())}, sort_keys=True) + "\n")


def folder_of(name: str) -> Path:
    if "folder" not in sender.TRIALS[name]:
        raise SystemExit(f"{name} has no sessions of question L2")
    return Path(sender.ROOT / sender.TRIALS[name]["folder"])


def called(session: int) -> str:
    return f"l2-session-{session}"


def ours(out: Path) -> set[int]:
    """The sessions that have begun in our own folder, and those that our last session on Kaggle may be making now."""
    begun = {session + 1 for session, folder in RunLog(out / "together.jsonl").made_in.items() if folder == out}
    if (sent := lines_of(out / "sent.jsonl")) and "together" in (sent[-1]["stages"] or []) and not (out / "machines" / f"session-{sent[-1]['session']}").exists():
        begun |= set(sent[-1]["l2_sessions"] or set(sender.L2_SESSIONS) - sender.with_teammates(out))
    return begun


# --- The file for the teammate


def places_on_github(commit: str) -> dict[str, Place]:
    """Where a teammate's machine finds our code and the three benchmarks, in the versions that we have here."""

    def git(folder: Path, *command: str) -> str:
        return subprocess.check_output(["git", "-C", str(folder), *command], text=True).strip()

    def public(url: str) -> str:
        return re.sub(r"^git@github\.com:", "https://github.com/", url)

    if not git(ROOT, "branch", "--remotes", "--contains", commit):
        raise SystemExit("Our last commit is not on GitHub yet, so nobody else could fetch it. Push it first")
    theirs = {f"{ROOT.name}-benchmarks/{name}": BENCHMARKS / name for name in ("WorkBench", "tau2-bench", "agentdojo")}
    return {
        ROOT.name: Place(public(git(ROOT, "remote", "get-url", "origin")), commit),
        **{name: Place(public(git(folder, "remote", "get-url", "origin")), git(folder, "rev-parse", "HEAD")) for name, folder in theirs.items()},
    }


def sources(files: dict[str, bytes], places: dict[str, Place]) -> list[dict[str, Any]]:
    """Every file that has to be there, with its hash, by repository."""
    found: dict[str, dict[str, str]] = {folder: {} for folder in places}
    for name, raw in files.items():
        folder = next(folder for folder in places if name.startswith(f"{folder}/"))
        inside = name.removeprefix(f"{folder}/")
        if not re.fullmatch(r"[\w./-]+", inside):  # git reads some other signs as patterns
            raise SystemExit(f"{name} has a name that we cannot fetch by itself")
        found[folder][inside] = hashlib.sha256(raw).hexdigest()
    return [{"folder": folder, "url": place.url, "commit": place.commit, "files": found[folder]} for folder, place in places.items()]


def given(out: Path) -> dict[str, str]:
    """Our results so far that the part needs. It may only begin if we have chosen the pairs, and if the forecast can be tested."""
    if missing := [name for name in GIVEN if not (out / name).exists()]:
        raise SystemExit(f"{out} has no {', '.join(missing)}. Finish our own stages up to `choose` first")
    texts = {name: (out / name).read_text(encoding="utf-8") for name in GIVEN}
    chosen, service = json.loads(texts["choose.json"]), json.loads(texts["service.json"])
    if json.loads(texts["settings.json"])["model"] != REHEARSAL and service["gate"] != "passed":
        raise SystemExit(f"The test of the service says: {service['gate']}")
    if "passed" not in chosen["gate"].values():
        raise SystemExit(f"Question L2 is not tested: {chosen['gate']}")
    return texts


class Rehearsal(NamedTuple):
    """Stand-ins for GitHub, what is in them, and what else is different on this machine."""

    places: dict[str, Place]
    files: dict[str, bytes]
    changes: dict[str, Any]


def make(name: str, session: int, again: str = "", rehearsal: Rehearsal | None = None) -> Path:
    trial, out = {**sender.TRIALS[name], **(rehearsal.changes if rehearsal else {})}, folder_of(name)
    sender.check_rules(trial)
    texts = given(out)
    sessions = json.loads(texts["settings.json"])["study"]["sessions"]
    if not 1 <= session <= sessions:
        raise SystemExit(f"This study has sessions 1 to {sessions}")
    if session in ours(out):
        raise SystemExit(f"Our own machine has begun session {session} already, or may be making it now")
    before = [line for line in lines_of(out / "parts.jsonl") if line["l2_session"] == session]
    if before and before[-1]["what"] == "taken in":
        raise SystemExit(f"Session {session} is here already")
    if before and before[-1]["what"] == "made":
        if not again:
            raise SystemExit(f"There is a file for session {session} already. If it was lost or never started, say so with --again, and make sure that nobody uses the old one")
        note(out, what="failed", l2_session=session, attempt=before[-1]["attempt"], why=again)
    elif before and not again:
        raise SystemExit(f"Session {session} failed before. Say with --again why it is repeated")

    commit = sender.last_commit()
    committed = {} if rehearsal else sender.committed(commit)
    script = (ROOT / "scripts/on_kaggle.py").read_text(encoding="utf-8") if rehearsal else committed["scripts/on_kaggle.py"].decode()
    fetched = sources(rehearsal.files, rehearsal.places) if rehearsal else sources(sender.files_for(committed), places_on_github(commit))
    attempt = 1 + sum(line["what"] == "made" for line in before)
    results = f"results-{called(session)}-attempt-{attempt}.zip"
    settings = {
        **sender.COMMON, **trial, "more": ["together", *trial["more"], "--l2-sessions", str(session)], "session": 1, "machine": 100 * session + attempt,
        "code": {"folder": ROOT.name, "commit": commit}, "sources": fetched, "given": texts,
        "part": {"l2_session": session, "attempt": attempt, "results": results, "ends_with": PART_FINISHED},
    }
    text = sender.with_settings(script, settings)
    costs, accelerator = ("It takes about 5 of your free GPU hours of this week.", "GPU T4 x2") if trial["gpu"] else ("This is only a rehearsal. It uses no GPU hours.", "None")
    says = SAYS.format(session=session, costs=costs, accelerator=accelerator, results=results)
    text = says + "\n" + text[text.index("from __future__"):]
    if (size := len(text.encode())) > LARGEST or sender.KEYS.search(text.encode()):
        raise SystemExit(f"This file must not go out. It has {size} bytes, or it holds a key")
    path = out / "for-teammates" / f"{name}-{called(session)}-attempt-{attempt}.py"
    write_whole(path, text)
    note(out, what="made", l2_session=session, attempt=attempt, commit=commit, machine=settings["machine"], file_sha256=hashlib.sha256(text.encode()).hexdigest(), **({"again": again} if again else {}))
    return path


# --- What came back


def opened(results: Path, to: Path) -> Path:
    """The folder with facts.json. Some browsers unpack a zip file by themselves, and Kaggle may pack ours into another one."""
    if results.is_dir():
        shutil.copytree(results, to)
    else:
        with zipfile.ZipFile(results) as pack:
            pack.extractall(to)  # it keeps every file inside this folder
    for inner in sorted(to.rglob("results-*.zip")):
        with zipfile.ZipFile(inner) as pack:
            pack.extractall(to / inner.stem)
    found = sorted(to.rglob("facts.json"))
    if len(found) != 1:
        raise Refused(f"{results} holds the results of {len(found)} parts, and not of one")
    return found[0].parent


def belongs_to(there: Path, out: Path) -> dict[str, Any]:
    """Our note about this part. Anything that does not fit to it is refused."""
    facts = json.loads((there / "facts.json").read_text(encoding="utf-8"))
    part, notes = facts.get("part") or {}, lines_of(out / "parts.jsonl")
    made = next((line for line in notes if line["what"] == "made" and (line["l2_session"], line["attempt"]) == (part.get("l2_session"), part.get("attempt"))), None)
    if not made:
        raise Refused(f"These results are of {part or 'no part'}, and we made no file for that")
    last = [line for line in notes if line["l2_session"] == made["l2_session"]][-1]
    if (last["what"], last["attempt"]) != ("made", made["attempt"]):
        raise Refused(f"Session {made['l2_session']} was {last['what']} already (attempt {last['attempt']}). Nobody may choose between two results")
    if facts.get("our_commit") not in (None, made["commit"]):  # it has none if it stopped before
        raise Refused(f"The part ran our code at {facts['our_commit']}, and not at {made['commit']}")
    for name in GIVEN:
        if (path := there / "trial" / name).exists() and path.read_bytes() != (out / name).read_bytes():
            raise Refused(f"The part ran with another {name} than ours")
    return {**made, "problem": facts.get("problem")}


def what_is_missing(there: Path, out: Path, made: dict[str, Any]) -> str:
    """Nothing if the session is complete. Its logs are read as the study's program reads them."""
    trial, session = there / "trial", made["l2_session"] - 1
    if made["problem"]:
        return str(made["problem"])
    settings, chosen = (json.loads((out / name).read_text(encoding="utf-8")) for name in ("settings.json", "choose.json"))
    log, replies = RunLog(trial / "together.jsonl"), ReplyLog(trial / "replies.jsonl").replies
    planned = set()
    for row in [*chosen["pairs"], *chosen["pairs_without_risk"]]:
        if chosen["gate"][row["database"]] == "passed":
            each = row["runs"] // settings["study"]["sessions"]
            planned |= {f"{row['database']}/{'/'.join(row['tasks'])}/{number}" for number in range(session * each, (session + 1) * each)}
    if set(log.sessions) != {session}:
        return f"it holds the forecasts of session {', '.join(str(one + 1) for one in sorted(log.sessions)) or 'none'}"
    if log.done.keys() != planned:
        return f"{len(planned - log.done.keys())} of its {len(planned)} overlapping runs are missing, and {len(log.done.keys() - planned)} belong to other sessions"
    check_forecast(trial, log.sessions[session])
    if machines := {entry.get("machine") for entry in replies.values()} - {made["machine"]}:
        return f"some replies were made on machine {', '.join(sorted(map(str, machines)))}, and not on {made['machine']}"
    if twice := replies.keys() & all_replies(out / "replies.jsonl").replies.keys():
        return f"we have {len(twice)} of its replies already"
    return ""


def take_in(name: str, results: Path) -> str:
    """Returns what was wrong, or nothing."""
    out = folder_of(name)
    with tempfile.TemporaryDirectory(dir=out) as folder:
        there = opened(results, Path(folder) / "part")
        made = belongs_to(there, out)
        try:
            problem = what_is_missing(there, out, made)
        except (SystemExit, ValueError, OSError, KeyError) as reason:  # a log that is cut off, or a forecast that was changed
            problem = f"{type(reason).__name__}: {reason}"
        to = out / ("failed-parts" if problem else "parts") / (f"{called(made['l2_session'])}-attempt-{made['attempt']}" if problem else called(made["l2_session"]))
        ready = Path(folder) / "ready"
        if (there / "trial").exists():
            (there / "trial").rename(ready)  # the program looks for the logs right here
        ready.mkdir(exist_ok=True)
        there.rename(ready / "machine")
        to.parent.mkdir(exist_ok=True)
        ready.rename(to)
    said = {"why": problem} if problem else {}
    note(out, what="failed" if problem else "taken in", l2_session=made["l2_session"], attempt=made["attempt"], **said)
    return problem


def finish(name: str) -> None:
    """Works the answers out from what is stored. No model is asked."""
    out = folder_of(name)
    settings = json.loads((out / "settings.json").read_text(encoding="utf-8"))
    command = [
        "scripts/run_order_study.py", "together", "answers", "--stored", "--out", str(out), "--study", json.dumps(settings["study"]), "--databases", *settings["databases"],
        "--base-url", settings["base_url"], "--options", json.dumps(settings["options"]), *(["--rehearse"] if settings["model"] == REHEARSAL else ["--model", settings["model"]]),
    ]
    done = subprocess.run([sys.executable, *command], cwd=ROOT, env={**os.environ, "PYTHONPATH": "src", "PYTHONHASHSEED": "0"})
    if done.returncode:
        raise SystemExit("The answers are not finished. See above")


def state(name: str) -> str:
    out = folder_of(name)
    sessions = json.loads((out / "settings.json").read_text(encoding="utf-8"))["study"]["sessions"] if (out / "settings.json").exists() else max(sender.L2_SESSIONS)
    here, last = ours(out), {line["l2_session"]: line for line in lines_of(out / "parts.jsonl")}

    def about(session: int) -> str:
        if session in here:
            return "ours"
        if not (line := last.get(session)):
            return "nobody has it yet"
        words = {"made": "a teammate has the file", "taken in": "a teammate made it, and it is here", "failed": f"failed: {line.get('why')}"}
        return f"{words[line['what']]} (attempt {line['attempt']})"

    return "\n".join(f"Session {session}: {about(session)}" for session in range(1, sessions + 1))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("what", choices=("make", "take-in", "state", "finish"))
    parser.add_argument("trial", choices=[name for name, trial in sender.TRIALS.items() if "folder" in trial])
    parser.add_argument("results", type=Path, nargs="?", help="for `take-in`: the zip file from the teammate, or its folder")
    parser.add_argument("--l2-session", type=int, help="for `make`: the session of question L2")
    parser.add_argument("--again", default="", metavar="WHY", help="for `make`: repeat a part that failed, was lost or never started")
    args = parser.parse_args()
    if args.what == "make":
        if args.l2_session is None:
            raise SystemExit("Say with --l2-session which one")
        print(f"Give this file to one teammate: {make(args.trial, args.l2_session, args.again)}")
    elif args.what == "take-in":
        if args.results is None:
            raise SystemExit("Say which file came back")
        if problem := take_in(args.trial, args.results):
            raise SystemExit(f"This part is not complete, so it is not used: {problem}\nIt is in failed-parts/. Make it again with --again")
        print("The part is complete.")
    elif args.what == "finish":
        finish(args.trial)
        return
    print(state(args.trial))


if __name__ == "__main__":
    main()
