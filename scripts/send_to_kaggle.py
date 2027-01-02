"""Send a trial to Kaggle and bring its results back (docs/kaggle-trial-protocol.md, docs/live-trial-protocol.md).

    PYTHONPATH=src python scripts/send_to_kaggle.py pack rehearsal --to /some/folder    show what would go out, and send nothing
    PYTHONPATH=src python scripts/send_to_kaggle.py send rehearsal                      upload it to private pages and start it
    PYTHONPATH=src python scripts/send_to_kaggle.py state rehearsal
    PYTHONPATH=src python scripts/send_to_kaggle.py fetch rehearsal                     results go to runs/kaggle-trial/rehearsal

`rehearsal` has a stand-in for the model and needs no GPU. `lightning` and `qwen` use Kaggle's free GPU
hours. `live` lets two agents of Qwen act at the same time (step 4.39), and `live-rehearsal` does it with
a stand-in. Their results go to runs/live-trial. With --session 2, a trial goes on from the replies that
its first session has stored.

`study` is the order study, which takes several sessions. It says with --stages what it shall do, and with
--hours how long it may take. A session goes on from the one before, so fetch each one before you send the
next. If a session is lost, or if Kaggle ended it by force, send the same one again. `study-rehearsal` does it with a stand-in and no GPU:

    PYTHONPATH=src python scripts/send_to_kaggle.py send study --session 1 --stages service alone forecast choose --hours 11

`technical-test` is a short run of the same program with the real model (docs/order-study-technical-test.md). It has two sessions:

    PYTHONPATH=src python scripts/send_to_kaggle.py send technical-test --session 1 --stages service alone forecast choose continue excess checks together again answers

If teammates make some sessions of question L2 (scripts/kaggle_parts.py), say with --l2-sessions which ones are ours.

Our code is taken from the last commit, so nothing else can get out. The
token is KAGGLE_API_TOKEN in .env. Kaggle's own tool has a folder of its own, so our locked environment
stays as it is:

    .venv/bin/python -m venv .venv-kaggle && .venv-kaggle/bin/pip install kaggle==2.2.6
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from live_agents.files import whole_lines
from live_agents.providers import load_dotenv_quietly
from study_sessions import LOGS
from workflow_specs.original_agentdojo import _agentdojo_files
from workflow_specs.original_tools import BENCHMARKS, TAU2_FILES, _tau2_files
from workflow_specs.original_workbench import _workbench_files

PROTOCOL, RESULTS = "docs/kaggle-trial-protocol.md", "runs/kaggle-trial"  # unless a trial names others
TOOL = ROOT / ".venv-kaggle" / "bin" / "kaggle"
CODE_PAGE, CODE_FILE = "btech-trial-code", "code.pack"  # Kaggle unpacks files that end in .tar.gz
OURS = (
    "src", "scripts", "pyproject.toml", "uv.lock", "THIRD_PARTY_NOTICES.md",
    "docs/kaggle-trial-protocol.md", "docs/live-pilot-protocol.md", "docs/live-trial-protocol.md", "docs/order-study-protocol.md", "docs/order-study-technical-test.md",
    "runs/original-tasks", "runs/live-trial/candidates.json",
)
TAU2_LOADS_TOO = ("src/tau2/config.py", "src/tau2/voice_config.py", "src/tau2/domains/__init__.py")  # our list of its files leaves these out
KEYS = re.compile(rb"nvapi-[\w-]{20}|AIza[\w-]{30}|\bAQ\.[\w-]{30}|\bsk-[\w-]{20}|gsk_\w{20}|gh[pousr]_\w{30}|KGAT_\w{20}|-----BEGIN [A-Z ]*PRIVATE KEY")

# --- The trials. The rules name every file and setting below that can change what the model says

BUILD = "b13712"
RELEASE = f"https://github.com/ggml-org/llama.cpp/releases/download/{BUILD}"
LLAMA = [
    {
        "name": "llama.tar.gz", "unpack": "llama", "url": f"{RELEASE}/llama-{BUILD}-bin-ubuntu-cuda-12.8-x64.tar.gz",
        "sha256": "4def28d6cc87846414c502ff105a03d93e961e9f8079830963d03a3331cafeb2",
    },
    {
        "name": "cuda.tar.gz", "unpack": "llama", "url": f"{RELEASE}/cudart-llama-{BUILD}-bin-ubuntu-cuda-12.8-x64.tar.gz",
        "sha256": "0053e9a6df6bca6922854aede7ac79cf4783828a6c3188dd7afef788ca34fcda",
    },
]
LLAMA_SERVER = "{work}/llama/llama-server"
LONGEST_TALK = 40_960  # tokens. The longest one of the pilot had 27,099


def llama(slots: int, read_at_once: int) -> list[str]:
    return [
        LLAMA_SERVER, "-m", "{work}/model.gguf", "-a", "{model}", "--host", "127.0.0.1", "--port", "{port}", "-fit", "off", "-fa", "on",
        "-dev", "CUDA0,CUDA1", "-ngl", "all",  # without these two GPUs it must not start, because it would go on without any
        "-np", str(slots), "-c", str(slots * LONGEST_TALK), "-b", "2048", "-ub", str(read_at_once), "-to", "3600", "--jinja", "--no-ui", "--metrics",
    ]


SERVERS = [llama(4, 2048), llama(4, 512), llama(2, 512)]  # the next one if the memory was too small
COMMON = {"uv": "0.14.0", "python_version": "3.12.13", "port": 8080, "parallel": 4, "minutes_to_start": 15, "most_hours": 5}
TRIALS: dict[str, dict[str, Any]] = {
    "rehearsal": {
        "gpu": False, "model": "stand-in", "options": {"max_tokens": 16384}, "files": LLAMA, "try": [LLAMA_SERVER, "--version"],
        "server": [["{python}", "scripts/run_own_model.py", "--stand-in", "{port}", "--model", "{model}"]],
    },
    "lightning": {
        "gpu": True, "model": "nemotron-3.5-lightning-30b-a3b-nvfp4", "server": SERVERS, "try": [LLAMA_SERVER, "--list-devices"],
        "options": {"max_tokens": 16384, "min_p": 0.0, "parallel_tool_calls": True, "temperature": 1.0, "top_k": 0, "top_p": 0.95},
        "files": [*LLAMA, {
            "name": "model.gguf", "sha256": "d713d93d5c9fc5ee4c3e9db1f04577d58eca4c9af6379de9e55c43cecd7c5491",
            "url": "https://huggingface.co/ggml-org/NVIDIA-Nemotron-3.5-Lightning-30B-A3B-GGUF/resolve/75d8aba6a80eb9481ae3802f39ed8abb06d6e2e0/NVIDIA-Nemotron-3.5-Lightning-30B-A3B-NVFP4.gguf",
        }],
    },
    "qwen": {
        "gpu": True, "model": "qwen3.5-35b-a3b-q4-k-m", "server": SERVERS, "try": [LLAMA_SERVER, "--list-devices"],
        "options": {"max_tokens": 16384, "min_p": 0.0, "parallel_tool_calls": True, "temperature": 0.6, "top_k": 20, "top_p": 0.95},
        "files": [*LLAMA, {
            "name": "model.gguf", "sha256": "3b46d1066bc91cc2d613e3bc22ce691dd77e6f0d33c9060690d24ce6de494375",
            "url": "https://huggingface.co/unsloth/Qwen3.5-35B-A3B-GGUF/resolve/bc014a17be43adabd7066b7a86075ff935c6a4e2/Qwen3.5-35B-A3B-Q4_K_M.gguf",
        }],
    },
}
LIVE = {"program": "scripts/run_live_trial.py", "rules": "docs/live-trial-protocol.md", "results": "runs/live-trial"}
TRIALS["live"] = {**TRIALS["qwen"], **LIVE}
TRIALS["live-rehearsal"] = {**TRIALS["rehearsal"], **LIVE, "server": [["{python}", LIVE["program"], "--stand-in", "{port}", "--model", "{model}"]]}

STUDY = {"program": "scripts/run_order_study.py", "rules": "docs/order-study-protocol.md", "most_hours": 11, "minutes_to_finish": 20}  # Kaggle ends a session after 12 hours
L2_SESSIONS = range(1, 11)  # rule 8
AGREED = {"by_group": False, "booking_apart": True, "most_requests": 100}  # the rest is in `Study`
TRIALS["study"] = {
    **TRIALS["qwen"], **STUDY, "folder": "runs/order-study/qwen",
    "more": ["--study", json.dumps(AGREED), "--hours-for-a-session", "3.5"],  # at the speed of the trial, a session of question L2 takes two and a half
}
SMALL = {"by_group": True, "booking_apart": True, "most_requests": 300, "service_minutes": 0, "sets_alone": 6, "fewest_live_pairs": 3, "live_runs": 60, "fresh_runs_alone": 60,
         "sessions": 5, "fewest_starts": 5, "pairs_of_each_group": 2, "runs_beside": 5, "runs_again": 20, "another_number_then_calls": 10, "another_number_at_the_end": 10}
TRIALS["study-rehearsal"] = {
    **TRIALS["rehearsal"], **STUDY, "folder": "runs/order-study/rehearsal-on-kaggle", "model": "scripted-rehearsal", "most_hours": 1,
    "server": [["{python}", "scripts/rehearse_sessions.py", "--stand-in", "{port}", "--databases", "practice_checks"]],
    "more": ["--rehearse", "--databases", "practice_checks", "--study", json.dumps(SMALL), "--hours-for-a-session", "0.05"],
}
TECHNICAL = {**AGREED, "seed": "technical-test", "service_requests": 10, "service_minutes": 0, "live_pairs": 4, "fewest_live_pairs": 2, "sessions": 2, "fewest_starts": 2, "live_runs": 16, "fresh_runs_alone": 32,
             "pairs_of_each_group": 1, "runs_beside": 2, "runs_again": 4, "continued_runs_with_checks": 10, "errors_checked": 5, "another_number_then_calls": 5, "another_number_at_the_end": 5, "refused_in_error": 5,
             "refused_needlessly": 5, "news_runs_also_in_turn": 5, "runs_with_news_only_in_a_turn": 5, "runs_after_a_failure_alone": 5}
TRIALS["technical-test"] = {
    **TRIALS["qwen"], **STUDY, "rules": "docs/order-study-technical-test.md", "folder": "runs/order-study/technical-test", "most_hours": 3,
    "more": ["--databases", "workbench_seen", "--study", json.dumps(TECHNICAL), "--hours-for-a-session", "0.75"],
}


def check_rules(trial: dict[str, Any]) -> None:
    """Nothing runs that the rules do not name."""
    if not trial["gpu"]:
        return  # no model runs there
    page = trial.get("rules", PROTOCOL)
    if not (ROOT / page).exists():
        raise SystemExit(f"The rules are not frozen yet, because {page} does not exist")
    rules = (ROOT / page).read_text(encoding="utf-8")
    needed = [f"`{json.dumps(trial['options'], sort_keys=True)}`", *(file["sha256"] for file in trial["files"] if file["name"] == "model.gguf"), BUILD]
    if missing := [text for text in needed if text not in rules]:
        raise SystemExit(f"{page} does not name {missing}")


# --- What goes out


def last_commit() -> str:
    return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()


def committed(commit: str) -> dict[str, bytes]:
    there = [name for name in OURS if subprocess.run(["git", "cat-file", "-e", f"{commit}:{name}"], cwd=ROOT, capture_output=True).returncode == 0]  # the rules of the study come later
    raw = subprocess.check_output(["git", "archive", "--format=tar", commit, "--", *there], cwd=ROOT)
    with tarfile.open(fileobj=io.BytesIO(raw)) as tar:
        return {member.name: tar.extractfile(member).read() for member in tar if member.isfile()}  # type: ignore[union-attr]


def files_here() -> dict[str, bytes]:
    """The same files, also those that are not committed yet. Only for tests on this machine."""
    paths = [path for name in OURS for path in ([ROOT / name] if (ROOT / name).is_file() else (ROOT / name).rglob("*"))]
    return {path.relative_to(ROOT).as_posix(): path.read_bytes() for path in paths if path.is_file() and "__pycache__" not in path.parts}


def files_for(ours: dict[str, bytes]) -> dict[str, bytes]:
    """Our code and the parts of the benchmarks that it runs, side by side as here."""
    workbench, tau2, agentdojo = (BENCHMARKS / name for name in ("WorkBench", "tau2-bench", "agentdojo"))
    theirs = [
        *_workbench_files(workbench), *(path for domain in TAU2_FILES for path in _tau2_files(tau2, domain)), *(tau2 / name for name in TAU2_LOADS_TOO), *_agentdojo_files(agentdojo),
        *(folder / "LICENSE" for folder in (workbench, tau2, agentdojo)),
    ]
    files = {
        **{f"{ROOT.name}/{name}": raw for name, raw in ours.items()},
        **{f"{ROOT.name}-benchmarks/{path.relative_to(BENCHMARKS)}": path.read_bytes() for path in theirs},
    }
    if private := [name for name, raw in files.items() if Path(name).name.startswith(".env") or name.endswith(".jsonl") or KEYS.search(raw)]:
        raise SystemExit(f"These files must not go out: {private}")
    return files


def pack(ours: dict[str, bytes]) -> bytes:
    """The same files always give the same bytes."""
    files, packed = files_for(ours), io.BytesIO()
    with gzip.GzipFile(fileobj=packed, mode="wb", mtime=0) as zipped, tarfile.open(fileobj=zipped, mode="w") as tar:
        for name in sorted(files):
            entry = tarfile.TarInfo(name)
            entry.size = len(files[name])
            tar.addfile(entry, io.BytesIO(files[name]))
    return packed.getvalue()


def script_for(trial: dict[str, Any], packed: bytes, text: str, commit: str, session: int = 1) -> str:
    """scripts/on_kaggle.py with its settings filled in."""
    code = {"name": CODE_FILE, "folder": ROOT.name, "sha256": hashlib.sha256(packed).hexdigest(), "commit": commit}
    return with_settings(text, {**COMMON, **trial, "code": code, "session": session})


def with_settings(text: str, some: dict[str, Any]) -> str:
    settings = json.dumps(some, sort_keys=True)
    empty = "SETTINGS: dict[str, Any] = {}\n"
    if text.count(empty) != 1:
        raise ValueError("scripts/on_kaggle.py has no single place for its settings")
    return text.replace(empty, f"SETTINGS: dict[str, Any] = json.loads({settings!r})\n")


def page(name: str, session: int) -> str:
    return f"btech-trial-{name}" + (f"-{session}" if session > 1 else "")


def with_teammates(out: Path) -> set[int]:
    """The sessions of question L2 for which a teammate has a file, or which came back from one. A part that failed is free again."""
    path = out / "parts.jsonl"
    lines = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []
    return {number for number, how in {line["l2_session"]: line["what"] for line in lines}.items() if how != "failed"}


def l2_sessions_of(name: str, stages: list[str], chosen: list[int]) -> list[int]:
    """Those that this session of ours may make. None of them can belong to a teammate."""
    if chosen and "together" not in stages:
        raise SystemExit("--l2-sessions is only for the stage `together`")
    if "together" not in stages:
        return []
    ours, theirs = set(chosen or L2_SESSIONS), with_teammates(ROOT / TRIALS[name]["folder"])
    if both := sorted(ours & theirs):
        raise SystemExit(f"Teammates make session {', '.join(map(str, both))} of question L2. Name ours with --l2-sessions")
    return sorted(chosen)


def this_time(name: str, stages: list[str], hours: float | None, l2_sessions: list[int] | None = None) -> dict[str, Any]:
    """The trial with what we chose for this session."""
    trial = dict(TRIALS[name])
    if ("folder" in trial) != bool(stages):
        raise SystemExit("Say with --stages what this session of the study shall do" if "folder" in trial else "--stages is only for the study")
    if stages:
        ours = l2_sessions_of(name, stages, l2_sessions or [])
        trial["more"] = [*stages, *trial["more"], *(["--l2-sessions", *map(str, ours)] if ours else [])]
    if hours is not None:
        if not 0 < hours <= trial.get("most_hours", COMMON["most_hours"]):
            raise SystemExit(f"--hours must be above 0, and at most {trial.get('most_hours', COMMON['most_hours'])}")
        trial["most_hours"] = hours
    return trial


def write(name: str, folder: Path, user: str, session: int = 1, stages: list[str] | None = None, hours: float | None = None, l2_sessions: list[int] | None = None) -> None:
    """Two folders in the form that Kaggle's tool wants: one with the code, one with the script."""
    trial = this_time(name, stages or [], hours, l2_sessions)
    ours = committed(commit := last_commit())
    packed, code, script = pack(ours), folder / "code", folder / "script"
    code.mkdir(parents=True)
    script.mkdir()
    (code / CODE_FILE).write_bytes(packed)
    about = {"id": f"{user}/{CODE_PAGE}", "title": CODE_PAGE, "licenses": [{"name": "other"}]}
    (code / "dataset-metadata.json").write_text(json.dumps(about), encoding="utf-8")
    (script / "trial.py").write_text(script_for(trial, packed, ours["scripts/on_kaggle.py"].decode(), commit, session), encoding="utf-8")
    (script / "kernel-metadata.json").write_text(json.dumps({
        "id": f"{user}/{page(name, session)}", "title": page(name, session), "code_file": "trial.py", "language": "python", "kernel_type": "script",
        "is_private": True, "enable_gpu": trial["gpu"], "enable_internet": True, "dataset_sources": [f"{user}/{CODE_PAGE}"],
        "kernel_sources": [f"{user}/{page(name, session - 1)}"] if session > 1 else [],
        **({"machine_shape": "NvidiaTeslaT4"} if trial["gpu"] else {}),
    }), encoding="utf-8")


# --- Kaggle


def kaggle(*command: str, may_fail: bool = False) -> str:
    """Run Kaggle's tool. It gets its token, and no other key from .env."""
    if not TOOL.exists():
        raise SystemExit(f"Kaggle's tool is not installed. See the top of {Path(__file__).name}")
    load_dotenv_quietly(ROOT / ".env")
    if not (token := os.environ.get("KAGGLE_API_TOKEN")):
        raise SystemExit("KAGGLE_API_TOKEN in .env is empty")
    own = {"PATH": os.environ["PATH"], "HOME": os.environ["HOME"], "KAGGLE_CONFIG_DIR": str(TOOL.parents[1] / "config"), "KAGGLE_API_TOKEN": token}
    done = subprocess.run([str(TOOL), *command], env=own, capture_output=True, text=True)
    said = (done.stdout + done.stderr).replace(token, "(token)")
    if done.returncode and not may_fail:
        raise SystemExit(f"kaggle {' '.join(command[:2])} failed:\n{said[-2000:]}")
    return said


def user_name() -> str:
    found = re.search(r"username: (\S+)", kaggle("config", "view"))
    if not found or found[1] == "None":
        raise SystemExit("Kaggle does not know this token")
    return found[1]


def version_of_our_code(user: str) -> int:
    """The version that a script would get. 0 if there is none, or if Kaggle is still working on it."""
    said = kaggle("datasets", "status", f"{user}/{CODE_PAGE}", "--format", "json", may_fail=True)
    about = json.loads(found[0]) if (found := re.search(r"\{.*\}", said)) else {}
    return int(about["current_version_number"] or 0) if about.get("status") == "ready" else 0


def is_private(user: str) -> bool:
    with tempfile.TemporaryDirectory() as folder:
        kaggle("datasets", "metadata", f"{user}/{CODE_PAGE}", "-p", folder)
        found = json.loads((Path(folder) / "dataset-metadata.json").read_text(encoding="utf-8"))
    return bool((found.get("info") or found).get("isPrivate"))


def check_folder(out: Path, session: int) -> None:
    """Results of another study must not get mixed with these. And a session goes on from the one before, so none may be left out or made twice."""
    kept = {int(folder.name.removeprefix("session-")) for folder in (out / "machines").glob("session-*")}
    if not kept and (there := [file for file in ("settings.json", *LOGS) if (out / file).exists()]):
        raise SystemExit(f"{out} holds {there[0]} of another study. Put that somewhere else first")
    if session != (following := max(kept, default=0) + 1):
        raise SystemExit(f"The next session is {following}. The last one that is here is {following - 1}, so fetch the others first")


def send(name: str, session: int, stages: list[str] | None = None, hours: float | None = None, l2_sessions: list[int] | None = None) -> None:
    check_rules(TRIALS[name])
    if "folder" in TRIALS[name]:
        check_folder(ROOT / TRIALS[name]["folder"], session)
    most_hours = this_time(name, stages or [], hours, l2_sessions).get("most_hours", COMMON["most_hours"])
    user = user_name()
    with tempfile.TemporaryDirectory() as folder:
        write(name, Path(folder), user, session, stages, hours, l2_sessions)
        before = version_of_our_code(user)
        print(kaggle("datasets", *(("version", "-m", last_commit()) if before else ("create",)), "-p", f"{folder}/code", "-q"))
        for _ in range(60):
            time.sleep(5)
            if version_of_our_code(user) > before:
                break
        else:
            raise SystemExit("Kaggle did not make our code ready within five minutes, so nothing was started")
        if not is_private(user):
            raise SystemExit("Kaggle does not say that the folder with our code is private, so nothing was started")
        said = kaggle("kernels", "push", "-p", f"{folder}/script", "-t", str(round(3600 * (most_hours + 1))))
        print(said)
        if "successfully pushed" not in said or "not valid" in said:  # the tool calls this a success
            raise SystemExit("Kaggle did not take the script as it is")
    if "folder" in TRIALS[name]:  # so we can say later how many sessions were lost
        note = ROOT / TRIALS[name]["folder"] / "sent.jsonl"
        note.parent.mkdir(parents=True, exist_ok=True)
        with note.open("a", encoding="utf-8") as out:
            out.write(json.dumps({"session": session, "commit": last_commit(), "stages": stages, "l2_sessions": l2_sessions or None, "hours": most_hours, "time": round(time.time())}, sort_keys=True) + "\n")


def take_over(there: Path, out: Path, session: int) -> list[str]:
    """Put the results of a session of the study over those of the sessions before. Returns what was new.

    The logs only ever grow, and a saved forecast never changes. Otherwise these are the results of another study, or of
    a session that somebody ran twice, and nothing is copied.
    """
    results = there / "trial"
    for path in [*(out / name for name in LOGS), *sorted((out / "forecasts").glob("*.json"))]:
        new = results / path.relative_to(out)
        before = path.read_bytes() if path.exists() else b""
        now = new.read_bytes() if new.exists() else b""
        if not (now.startswith(whole_lines(before)) if path.name in LOGS else now == before):
            raise SystemExit(f"{path.relative_to(out)} of session {session} does not go on from the one in {out}. Nothing was copied")
    said = []
    for path in sorted(there.rglob("*")):
        if path.is_file():
            inside = results in path.parents
            to = out / path.relative_to(results) if inside else out / "machines" / f"session-{session}" / path.relative_to(there)
            if not to.exists() or to.read_bytes() != path.read_bytes():
                said.append(f"{path.stat().st_size:>10}  {to.relative_to(out)}")
                to.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(path, to)
    return said


def fetch(name: str, session: int) -> None:
    """The replies stay on this machine until we decide to publish them. Git ignores new files under runs/."""
    if "folder" in TRIALS[name]:
        with tempfile.TemporaryDirectory() as folder:
            kaggle("kernels", "output", f"{user_name()}/{page(name, session)}", "-p", folder, "-q")
            if not (Path(folder) / "facts.json").exists():  # our script on Kaggle writes it last
                raise SystemExit(f"Session {session} is still running, or it was ended by force. Kaggle lets no other session go on from such a one, so nothing was copied. If it was ended, send it again")
            print("\n".join(take_over(Path(folder), ROOT / TRIALS[name]["folder"], session)))
        return
    out = ROOT / TRIALS[name].get("results", RESULTS) / name.removeprefix("live-")
    with tempfile.TemporaryDirectory() as folder:
        kaggle("kernels", "output", f"{user_name()}/{page(name, session)}", "-p", folder, "-q")
        out.mkdir(parents=True, exist_ok=True)
        for path in sorted(Path(folder).rglob("*")):
            if path.is_file():
                shutil.copy(path, out / path.name)
                print(f"{path.stat().st_size:>10}  {(out / path.name).relative_to(ROOT)}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("what", choices=("pack", "send", "state", "fetch"))
    parser.add_argument("trial", choices=TRIALS)
    parser.add_argument("--to", type=Path, help="an empty folder for `pack`")
    parser.add_argument("--session", type=int, default=1)
    parser.add_argument("--stages", nargs="+", default=[], help="for the study: what this session shall do. What is finished already is left out")
    parser.add_argument("--hours", type=float, help="end this session after so many hours, for example because the week has no more")
    parser.add_argument("--l2-sessions", type=int, nargs="+", default=[], choices=L2_SESSIONS, help="for the stage `together`: make only these sessions of question L2")
    args = parser.parse_args()
    if args.what == "pack":
        if not args.to:
            raise SystemExit("Say with --to where the files shall go")
        write(args.trial, args.to, "somebody", args.session, args.stages, args.hours, args.l2_sessions)
        with tarfile.open(args.to / "code" / CODE_FILE) as tar:
            for member in tar:
                print(f"{member.size:>10}  {member.name}")
    elif args.what == "send":
        send(args.trial, args.session, args.stages, args.hours, args.l2_sessions)
    elif args.what == "state":
        print(kaggle("kernels", "status", f"{user_name()}/{page(args.trial, args.session)}"), kaggle("quota", may_fail=True))
    else:
        fetch(args.trial, args.session)


if __name__ == "__main__":
    main()
