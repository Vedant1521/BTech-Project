"""Rule 23 of docs/order-study-rules-draft.md: a study that is stopped by force has to end with the same numbers as one that was not.

    PYTHONHASHSEED=0 PYTHONPATH=src python scripts/rehearse_sessions.py --seed 1 --out runs/order-study-rehearsal/forced-stops-1.json

It plays Kaggle on this machine: each session runs scripts/on_kaggle.py in new folders and gets what the session before
has left. A server without a model answers, on the made-up store whose numbers are known. The sessions are stopped at
moments that chance picks, and in five ways, all five also while question L2 runs. Without any stop, a session ends when
it has made one session of question L2:

    finish      the time is almost up, so the program finishes what it has begun and stops
    cut         the time is up while runs are going on, so they are killed
    server      the server breaks down, so the program is killed, and both start again on the same machine
    program     the program breaks down
    lost        the whole session is gone with all its results, so the next one starts from the session before

Then the same study runs once more without a stop. Reply and reply time follow from the seed of a request, so both must
end with the same numbers. An overlapping run that was cut off is no exception, although it starts again with new seeds:
the second study is told how often each run was cut off, and uses the same seeds.

Who acts first depends on the clock of this machine, so it should have nothing else to do. Every pause is a whole number
of steps, and two agents of a pair never act in the same step. So the order can only change if an agent falls behind by a
whole step. The server says how many steps each reply takes, and the program measures how far any agent fell behind. If
numbers are different, this says whether the clock can be the reason. Only
the side analysis with random start times depends on single milliseconds. It is compared after both studies got the times
that the server had planned.

`--stand-in PORT` is that server alone. It also serves the rehearsal on Kaggle (`study-rehearsal` in scripts/send_to_kaggle.py).
"""
from __future__ import annotations

import argparse
import json
import os
import random
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

import send_to_kaggle as sender
from measure_search_cost import save
from order_study import practice
from order_study.databases import NAMES
from run_k1 import PROBE_TOOL
from run_order_study import stand_in
from study_sessions import Start

STAGES = ("service", "alone", "forecast", "choose", "continue", "excess", "checks", "together", "again", "answers")
STEP = 0.05  # seconds. All pauses are whole steps, and agents of one pair are often planned only one step apart
KINDS = ("Add 5", "Add 7", "Set", "Look")  # no two tasks of one kind share an item
STUDY = {**sender.SMALL, "live_runs": 40, "fresh_runs_alone": 40, "continued_runs_with_checks": 25, "errors_checked": 10, "refused_in_error": 10, "refused_needlessly": 15, "forecast_timings": 10, "news_runs_also_in_turn": 20, "runs_with_news_only_in_a_turn": 20, "runs_after_a_failure_alone": 20}
# What happens in each session, one after the other. Every session goes on until its last stop.
SESSIONS: tuple[tuple[str, ...], ...] = (("server", "cut"), ("finish",), ("lost",), ("program",), ("server", "lost"), ("cut",), ("server", "finish"), ("program",), ("server",))
IN_L2: tuple[tuple[str, ...], ...] = (("server",), ("program",), ("cut",), ("finish",), ("lost",))  # and then, as soon as only question L2 is left. Otherwise the stops could all come before it
# These say how a study was made, and not what came out.
BY_THE_CLOCK = "random_starts"  # they shift the agents by any number of milliseconds, so these values depend on every millisecond of the clock
HOW = {"log_sha256_of_parts", "revision", "sources", "python", "platform", "jsonschema", "log_sha256", "replies", "attempts", "tokens", "machines_of_each_session", "median_ms_by_round",
       "seconds_then", "seconds_again", "median_seconds_then", "median_seconds_again", "more_seconds_again"}


# --- A server without a model


def steps_of(body: dict[str, Any]) -> int:
    """How long the reply takes. It follows from the seed.

    After the same number of replies or after different ones, two agents of one pair never act at the same moment: their
    first replies differ by one to three steps, and everything else takes four steps or eight. So it does not matter that
    this machine is a little faster or slower.
    """
    steps = 4 * random.Random(f"{body['seed']}/pause").randint(1, 2)
    if not any(message["role"] == "tool" for message in body["messages"]):
        steps += next((n for n, kind in enumerate(KINDS) if body["messages"][-1]["content"].startswith(kind)), 0)
    return steps


def pause_until(moment: float) -> None:
    """In several pieces, because macOS makes a single long pause about 5 ms longer."""
    while (left := moment - time.monotonic()) > 0:
        time.sleep(0.8 * left if left > 0.002 else 0.0002)


def answer_with(transport: httpx.MockTransport, body: dict[str, Any], step: float) -> bytes:
    """It says how many steps it took in the place where a real server counts the tokens of the reply."""
    came = time.monotonic()
    if body.get("tools") == [PROBE_TOOL]:  # the check before the first request
        wanted = body["messages"][-1]["role"] == "user" and "P-17" in body["messages"][-1]["content"]
        return practice.chat_reply(body["model"], [("parcel_status", {"parcel_id": "P-17"})] if wanted else [], "In transit, due Friday.").content
    reply = json.loads(transport.handle_request(httpx.Request("POST", "http://stand-in/v1/chat/completions", json=body)).content)
    reply["usage"]["completion_tokens"] = steps = steps_of(body)
    pause_until(came + step * steps)
    return json.dumps(reply).encode()


def serve(port: int, names: list[str], step: float) -> None:
    transport = stand_in(names)

    class Answer(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self.say(b'{"status": "ok"}')

        def do_POST(self) -> None:
            self.say(answer_with(transport, json.loads(self.rfile.read(int(self.headers["Content-Length"]))), step))

        def say(self, raw: bytes) -> None:
            self.send_response(200)
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

    ThreadingHTTPServer(("127.0.0.1", port), Answer).serve_forever()


# --- One session


def children_of(pid: int) -> dict[int, str]:
    """All programs that this one has started, and those that they have started."""
    rows = [line.split(None, 2) for line in subprocess.check_output(["ps", "-axo", "pid=,ppid=,command="], text=True).splitlines()]
    found: dict[int, str] = {}
    while more := {int(one): command for one, parent, command in rows if int(parent) in (pid, *found) and int(one) not in found}:
        found |= more
    return found


def kill(pids: list[int]) -> None:
    for pid in pids:
        try:
            os.kill(pid, signal.SIGKILL)
        except ProcessLookupError:
            pass


def as_on_kaggle(port: int) -> dict[str, Any]:
    """The rehearsal's trial without what only Kaggle's machine needs."""
    return {
        **sender.TRIALS["study-rehearsal"], "files": [], "try": None, "python": sys.executable, "port": port, "minutes_to_finish": 0,
        "more": ["--rehearse", "--databases", "practice_checks", "--study", json.dumps(STUDY)],
    }


def one_session(top: Path, packed: bytes, session: int, earlier: Path | None, port: int, stops: list[tuple[str, float]] | None = None, stages: tuple[str, ...] = STAGES, l2_sessions: tuple[int, ...] = (), hit: list[str] | None = None) -> Path | None:
    """Returns the folder with what the session has left, or nothing if it was lost.

    Each stop comes so many seconds after the one before. `hit` gets those that found the session still at work.
    """
    stops, hit = stops or [], [] if hit is None else hit
    code = top / "in" / "code"
    code.mkdir(parents=True)
    (code / sender.CODE_FILE).write_bytes(packed)
    if earlier:
        shutil.copytree(earlier, top / "in" / "session-before" / "trial")
    trial = as_on_kaggle(port)
    trial["more"] = [*stages, *trial["more"], *(["--l2-sessions", *map(str, l2_sessions)] if l2_sessions else [])]
    time_is_up, last = sum(after for _how, after in stops), stops[-1][0] if stops else ""
    if last == "cut":  # the program believes that it has a minute more, as if it had begun something that takes too long
        trial |= {"most_hours": time_is_up / 3600, "minutes_to_finish": -1}
    if last == "finish":  # so the program has half a minute for what it has begun
        trial |= {"most_hours": (time_is_up + 30) / 3600, "minutes_to_finish": 0.5}
    (top / "trial.py").write_text(sender.script_for(trial, packed, (ROOT / "scripts/on_kaggle.py").read_text(encoding="utf-8"), "rehearsal", session), encoding="utf-8")
    places = {"TRIAL_IN": str(top / "in"), "TRIAL_OUT": str(top / "out"), "TRIAL_WORK": str(top / "work")}
    with (top / "said.txt").open("w") as said:
        machine = subprocess.Popen([sys.executable, "-I", str(top / "trial.py")], env={"PATH": os.environ["PATH"], "HOME": os.environ.get("HOME", ""), **places}, stdout=said, stderr=said)
        started = time.monotonic()
        for how, after in stops:
            if how in ("cut", "finish"):
                machine.wait()  # it ends by itself
                hit += [how] if time.monotonic() - started >= time_is_up else []
                break
            try:
                machine.wait(after)
                break
            except subprocess.TimeoutExpired:
                running = children_of(machine.pid)
                hit.append(how)
            if how == "lost":
                kill([machine.pid, *running])
                machine.wait()
                return None
            wanted = "--stand-in" if how == "server" else "run_order_study.py"
            kill([pid for pid, command in running.items() if wanted in command])
        machine.wait()
    return top / "out" / "trial"


def finished(trial: Path) -> bool:
    return (trial / f"{STAGES[-1]}.json").exists()


# --- Are the numbers the same?


def numbers_in(value: Any, where: str = "") -> dict[str, Any]:
    if isinstance(value, dict):
        return {name: found for key, one in value.items() if key not in HOW for name, found in numbers_in(one, f"{where}/{key}").items()}
    if isinstance(value, list):
        return {name: found for n, one in enumerate(value) for name, found in numbers_in(one, f"{where}/{n}").items()}
    return {where: value}


def results_of(trial: Path) -> dict[str, dict[str, Any]]:
    files = [trial / f"{stage}.json" for stage in STAGES] + sorted((trial / "forecasts").glob("*.json"))
    return {str(path.relative_to(trial)): numbers_in(json.loads(path.read_text(encoding="utf-8"))) for path in files}


def compare(one: Path, other: Path) -> dict[str, Any]:
    first, second = results_of(one), results_of(other)
    assert first.keys() == second.keys()
    found = {}
    for name in first:
        places = first[name].keys() | second[name].keys()
        different = sorted(where for where in places if first[name].get(where, "none") != second[name].get(where, "none"))
        found[name] = {
            "values": len(places), "different": [where for where in different if BY_THE_CLOCK not in where],
            "of_these_by_the_clock": sum(BY_THE_CLOCK in where for where in places), "by_the_clock_and_different": sum(BY_THE_CLOCK in where for where in different),
        }
    return found


def late(line: dict[str, Any]) -> float:
    """By how many steps the reply came later than the server had planned."""
    return float(line["ms"]) / (1000 * STEP) - int(line["usage"]["completion_tokens"])


def furthest_behind(trial: Path) -> float:
    """The most steps by which an agent fell behind, with all its replies of one run together, alone or not."""
    behind: Counter[tuple[str, int]] = Counter()
    for line in lines_of(trial / "replies.jsonl"):
        if "message" in line:
            behind[line["agent"], line["draw"]] += late(line)  # type: ignore[assignment]
    return round(max(behind.values()), 2)


def forecast_as_planned(trial: Path, folder: Path) -> dict[str, Any]:
    """The stage `forecast` once more, from the same replies, but each one takes exactly as long as the server had planned."""
    folder.mkdir(parents=True)
    for name in ("settings.json", "alone.json"):
        shutil.copy(trial / name, folder)
    with (folder / "replies.jsonl").open("w", encoding="utf-8") as out:
        for line in lines_of(trial / "replies.jsonl"):
            out.write(json.dumps({**line, "ms": round(1000 * STEP * line["usage"]["completion_tokens"])} if "message" in line else line, sort_keys=True, ensure_ascii=False) + "\n")
    settings = json.loads((folder / "settings.json").read_text(encoding="utf-8"))
    command = ["scripts/run_order_study.py", "forecast", "--out", str(folder), "--rehearse", "--databases", *settings["databases"], "--study", json.dumps(STUDY), "--base-url", settings["base_url"], "--options", json.dumps(settings["options"])]
    subprocess.run([sys.executable, *command], cwd=ROOT, env={**os.environ, "PYTHONPATH": "src", "PYTHONHASHSEED": "0"}, check=True, stdout=subprocess.DEVNULL)
    return numbers_in(json.loads((folder / "forecast.json").read_text(encoding="utf-8")))


def lines_of(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []


def requests_answered(out: Path) -> int:
    """By the server of this session, with the three small ones after each start."""
    return (out / "server.log").read_text(encoding="utf-8").count('"POST /v1/chat/completions') if (out / "server.log").exists() else 0


def without_a_stop(top: Path, packed: bytes, port: int, settings: Path, runs: list[dict[str, Any]]) -> tuple[Path, Counter[str]]:
    """The same study, but nothing stops it by force. Only each session of L2 still needs a machine of its own. It knows how often each run was cut off, so that it uses the same seeds."""
    before = top / "before" / "trial"
    before.mkdir(parents=True)
    shutil.copy(settings, before)
    cut_off = Counter(line["run"] for line in runs if "run" in line and "acts" not in line)
    cut_off.subtract(line["run"] for line in runs if "acts" in line)
    (before / "together.jsonl").write_text("".join(json.dumps({"run": name}) + "\n" for name, times in cut_off.items() for _ in range(times)), encoding="utf-8")
    whole: Path | None = before
    for session in range(2, 2 + STUDY["sessions"]):
        whole = one_session(top / f"whole-{session}", packed, session, whole, port)
        assert whole
        if finished(whole):
            return whole, cut_off
    raise SystemExit(f"The study without a stop did not reach its end. {top}/whole-{session}/said.txt says why")


def rehearse(files: dict[str, bytes], top: Path, port: int, seed: int, shortest: float, longest: float) -> dict[str, Any]:
    packed, rng = sender.pack(files), random.Random(seed)
    stopped: list[dict[str, Any]] = []
    kept: Path | None = None
    session, answered, waiting, waiting_for_l2 = 1, 0, list(SESSIONS), list(IN_L2)
    for number in range(len(SESSIONS) + len(IN_L2) + 2 * STUDY["sessions"]):  # after all stops, it may go on as long as it needs
        only_l2 = kept is not None and (kept / "checks.json").exists()
        kinds = waiting.pop(0) if waiting else waiting_for_l2.pop(0) if waiting_for_l2 and only_l2 else ()
        stops = [(how, round(rng.uniform(shortest, longest), 2)) for how in kinds]
        here = top / f"{number:02}"
        hit: list[str] = []
        left = one_session(here, packed, session, kept, port, stops, hit=hit)
        answered += requests_answered(here / "out") if left else 0
        facts = json.loads(path.read_text(encoding="utf-8")) if (path := here / "out" / "facts.json").exists() else {}
        stopped.append({"session": session, "only_l2_was_left": only_l2, "stops": stops, "stops_that_found_it_at_work": hit, "ended_with": facts.get("problem", "") if left else "lost", "servers_that_broke_down": facts.get("servers_that_broke_down", 0), "stages_finished": [stage for stage in STAGES if left and (left / f"{stage}.json").exists()]})
        print(json.dumps(stopped[-1]), flush=True)
        if left:
            kept, session = left, session + 1
            if finished(left):
                break
    assert kept
    if not finished(kept):
        raise SystemExit(f"The study did not reach its end. {here}/said.txt says why")

    runs = lines_of(kept / "together.jsonl")
    whole, cut_off = without_a_stop(top, packed, port, kept / "settings.json", runs)
    exact = [forecast_as_planned(trial, top / name) for name, trial in (("exact", kept), ("exact-whole", whole))]
    replies, again = ({line["key"]: line["message"] for line in lines_of(trial / "replies.jsonl") if "message" in line} for trial in (kept, whole))
    starts = Start.lines(kept)
    behind = [furthest_behind(trial) for trial in (kept, whole)]
    return {
        "steps_that_an_agent_fell_behind_at_most": behind,
        "study": STUDY, "seed": seed, "sessions": stopped, "sessions_that_were_kept": session - 1, "starts_of_the_program": sum("ended" not in line for line in starts),
        "bytes_cut_off": [line["bytes_cut_off"] for line in starts if line.get("bytes_cut_off")], "overlapping_runs": sum("acts" in line for line in runs), "overlapping_runs_cut_off": sum(cut_off.values()),
        "replies": len(replies), "requests_answered_in_the_sessions_that_were_kept": answered, "replies_of_the_study_without_a_stop": len(again), "of_these_different": sum(replies.get(key) != message for key, message in again.items()),
        "compared": compare(kept, whole), "forecast_as_planned": {"values": len(exact[0]), "different": sorted(where for where in exact[0].keys() | exact[1].keys() if exact[0].get(where, "none") != exact[1].get(where, "none"))},
    }


def verdict(different: int, behind: float) -> str | None:
    """If all numbers are the same, it does not matter how late anybody was."""
    if not different:
        return None
    if behind >= 1:
        return f"{different} numbers are different, but an agent fell behind by {behind} steps, so this may be the clock's fault. Give this machine nothing else to do and start again"
    return f"{different} numbers are different, and the clock is not the reason"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--stand-in", type=int, metavar="PORT", help="be a server without a model")
    parser.add_argument("--databases", nargs="+", default=["practice_checks"], help=f"practice, practice_checks, {', '.join(NAMES)}")
    parser.add_argument("--step", type=float, default=STEP, metavar="SECONDS", help="with --stand-in: a reply takes 4 to 11 of these steps")
    parser.add_argument("--out", type=Path, help="write what came out into this file")
    parser.add_argument("--port", type=int, default=18300)
    parser.add_argument("--seed", type=int, default=1, help="of the moments at which it is stopped")
    parser.add_argument("--between", type=float, nargs=2, default=(4.0, 16.0), metavar="SECONDS", help="each session is stopped after a time between these two")
    parser.add_argument("--not-committed", action="store_true", help="use the files of this folder as they are now")
    parser.add_argument("--keep", type=Path, help="an empty folder for everything that the sessions leave")
    args = parser.parse_args()
    if args.stand_in:
        serve(args.stand_in, args.databases, args.step)
    if os.getenv("PYTHONHASHSEED") != "0":
        raise SystemExit("Set PYTHONHASHSEED=0 so runs are comparable")
    files = sender.files_here() if args.not_committed else sender.committed(sender.last_commit())
    with tempfile.TemporaryDirectory() as folder:
        found = rehearse(files, args.keep or Path(folder), args.port, args.seed, *args.between)
    different = sum(len(one["different"]) for one in (*found["compared"].values(), found["forecast_as_planned"])) + found["of_these_different"]
    print(json.dumps({key: value for key, value in found.items() if key not in ("compared", "sessions", "study")}, indent=1))
    print(json.dumps({name: [one["values"], one["by_the_clock_and_different"], one["different"][:5]] for name, one in found["compared"].items()}))
    if args.out:
        save(args.out, Path(__file__), found)
    if problem := verdict(different, max(found["steps_that_an_agent_fell_behind_at_most"])):
        raise SystemExit(problem)


if __name__ == "__main__":
    main()
