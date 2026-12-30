"""What Kaggle's machine does in the trial (docs/kaggle-trial-protocol.md).

scripts/send_to_kaggle.py fills in SETTINGS and uploads this file as a private script. It unpacks our
code, sets up our locked environment, fetches the model and the program that serves it, and lets
one of our programs ask that server, scripts/run_own_model.py unless SETTINGS names another one. What is worth keeping goes into OUT, also after a failure.

A session after the first one goes on from what the session before has left. If Kaggle ends a session by force, it keeps
nothing of it. So this script ends by itself before that, and a session that was lost is sent again.

It needs only Python's own library, because nothing of ours is there when it starts.
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import os
import shutil
import signal
import subprocess
import sys
import tarfile
import threading
import time
import traceback
import urllib.request
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

SETTINGS: dict[str, Any] = {}

IN = Path(os.environ.get("TRIAL_IN", "/kaggle/input"))
OUT = Path(os.environ.get("TRIAL_OUT", "/kaggle/working"))
WORK = Path(os.environ.get("TRIAL_WORK", "/tmp/trial"))  # not kept, so the model goes here
SERVERS = 3  # if the server breaks down, it is started again so many times in all. Stored replies are kept
STARTED = time.time()
FACTS: dict[str, Any] = {"seconds": {}}
ENVIRONMENT = {
    **os.environ, "PYTHONHASHSEED": "0", "PYTHONPATH": "src",
    # llama.cpp comes with its own CUDA files. Without this line, it would take those of Kaggle.
    "LD_LIBRARY_PATH": ":".join(filter(None, [f"{WORK}/llama", os.environ.get("LD_LIBRARY_PATH")])),
}


@contextlib.contextmanager
def timed(name: str) -> Iterator[None]:
    before = time.time()
    yield
    FACTS["seconds"][name] = round(time.time() - before, 1)
    print(f"{name}: {FACTS['seconds'][name]} s", flush=True)


def said(*command: str) -> str:
    try:
        return subprocess.run(command, capture_output=True, text=True, timeout=60).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return ""


def look() -> None:
    top = said("nvidia-smi")
    FACTS["machine"] = {
        "gpus": said("nvidia-smi", "--query-gpu=name,memory.total,driver_version", "--format=csv,noheader").splitlines(),
        "newest_cuda_of_the_driver": top.partition("CUDA Version:")[2].split("|")[0].strip(),
        "processors": os.cpu_count(), "memory_gb": round(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 1e9),
        "free_disk_gb": round(shutil.disk_usage(WORK).free / 1e9), "python": sys.version.split()[0],
    }
    print(json.dumps(FACTS["machine"], indent=1), flush=True)


def check(path: Path, sha256: str) -> None:
    with path.open("rb") as file:
        if (found := hashlib.file_digest(file, "sha256").hexdigest()) != sha256:
            raise ValueError(f"{path.name} is not the file that we expect. Its SHA-256 is {found}")


def unpack() -> Path:
    found = sorted(IN.rglob(SETTINGS["code"]["name"]))
    if not found:
        raise FileNotFoundError(f"{SETTINGS['code']['name']} is not in the input folder")
    check(found[0], SETTINGS["code"]["sha256"])
    with tarfile.open(found[0]) as pack:
        pack.extractall(WORK, filter="data")
    return WORK / SETTINGS["code"]["folder"]


def environment(code: Path) -> str:
    """The versions in uv.lock, as on our own machine."""
    if SETTINGS.get("python"):
        return str(SETTINGS["python"])
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", f"uv=={SETTINGS['uv']}"], check=True)
    sync = ["sync", "--frozen", "--no-progress", "--extra", "benchmarks", "--python", SETTINGS["python_version"]]
    subprocess.run([sys.executable, "-m", "uv", *sync], cwd=code, check=True)
    return str(code / ".venv/bin/python")


def fetch(file: dict[str, str]) -> None:
    path = WORK / file["name"]
    with timed(f"fetch {file['name']}"):
        subprocess.run(["curl", "-fsSL", "--retry", "5", "--retry-delay", "5", "-o", str(path), file["url"]], check=True)
        check(path, file["sha256"])
    if folder := file.get("unpack"):
        (WORK / folder).mkdir(exist_ok=True)
        subprocess.run(["tar", "-xzf", str(path), "--strip-components=1", "-C", str(WORK / folder)], check=True)


def try_out(command: list[str], places: dict[str, str]) -> None:
    """Does the program that we fetched run on this machine at all?"""
    done = subprocess.run([part.format(**places) for part in command], env=ENVIRONMENT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=600)
    FACTS["program_says"] = done.stdout.strip()[-1000:]
    if done.returncode:
        raise RuntimeError(f"{Path(command[0]).name} does not run here. facts.json has its words")


def serve(places: dict[str, str]) -> subprocess.Popen[bytes]:
    """Try the commands in their order. The later ones need less memory."""
    for number, command in enumerate(SETTINGS["server"]):
        with (OUT / "server.log").open("ab") as log:
            server = subprocess.Popen([part.format(**places) for part in command], cwd=places["code"], stdout=log, stderr=log, env=ENVIRONMENT, start_new_session=True)
        until = time.time() + 60 * SETTINGS["minutes_to_start"]
        while server.poll() is None and time.time() < until:
            with contextlib.suppress(OSError), urllib.request.urlopen(f"http://127.0.0.1:{places['port']}/health", timeout=5) as answer:
                if answer.status == 200:
                    FACTS["server_command"] = command
                    return server
            time.sleep(1)
        end(server)
        FACTS.setdefault("servers_that_did_not_start", []).append(number)
    raise RuntimeError("no server started. server.log says why")


def end(program: subprocess.Popen[bytes]) -> None:
    """Also its workers. They would go on without it."""
    with contextlib.suppress(ProcessLookupError, PermissionError):  # macOS says the second one if all of them have ended already
        os.killpg(program.pid, signal.SIGKILL)
    program.wait()


def watch_gpus(stop: threading.Event) -> None:
    with (OUT / "gpus.csv").open("a", encoding="utf-8") as out:
        out.write("time, gpu, percent busy, memory used in MiB\n")
        while not stop.wait(20):
            rows = said("nvidia-smi", "--query-gpu=index,utilization.gpu,memory.used", "--format=csv,noheader,nounits")
            out.writelines(f"{time.time():.0f}, {row}\n" for row in rows.splitlines())
            out.flush()


def ask(places: dict[str, str]) -> None:
    until, program_name = STARTED + 3600 * SETTINGS["most_hours"], SETTINGS.get("program", "scripts/run_own_model.py")
    command = [
        places["python"], program_name, "--base-url", f"http://127.0.0.1:{places['port']}/v1", "--out", str(OUT / "trial"),
        "--model", SETTINGS["model"], "--options", json.dumps(SETTINGS["options"]), "--parallel", str(SETTINGS["parallel"]), *SETTINGS.get("more", []),
    ]
    if "minutes_to_finish" in SETTINGS:  # this program stops by itself, so nothing that it has begun gets lost
        command += ["--machine", str(SETTINGS["session"]), "--until", f"{until - 60 * SETTINGS['minutes_to_finish']:.0f}"]
    for _attempt in range(SERVERS):
        with timed("start the server"):
            server = serve(places)
        program = subprocess.Popen(command, cwd=places["code"], env=ENVIRONMENT, start_new_session=True)
        try:
            while program.poll() is None and server.poll() is None and time.time() < until:
                time.sleep(0.5)
            if program.poll() == 0:
                return
            if program.poll() is not None:
                raise RuntimeError(f"{Path(program_name).name} ended with {program.poll()}")
            if server.poll() is None:
                raise TimeoutError(f"stopped after {SETTINGS['most_hours']} hours, as the rules say")
            FACTS["servers_that_broke_down"] = FACTS.get("servers_that_broke_down", 0) + 1
        finally:
            end(program)
            end(server)
    raise RuntimeError(f"the server broke down {SERVERS} times")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    WORK.mkdir(parents=True, exist_ok=True)
    stop = threading.Event()
    try:
        look()
        FACTS["our_commit"] = ENVIRONMENT["OUR_COMMIT"] = SETTINGS["code"]["commit"]
        FACTS["session"] = SETTINGS["session"]
        code = unpack()
        earlier = sorted(IN.rglob("trial/settings.json"))
        if len(earlier) != (SETTINGS["session"] > 1):  # otherwise it would start from the beginning, or mix two studies
            raise FileNotFoundError(f"session {SETTINGS['session']} found the results of {len(earlier)} earlier sessions")
        for settings in earlier:
            shutil.copytree(settings.parent, OUT / "trial", dirs_exist_ok=True)
        with timed("get everything ready"), ThreadPoolExecutor() as pool:
            python, files = pool.submit(environment, code), [pool.submit(fetch, file) for file in SETTINGS["files"]]
            places = {"python": python.result(), "code": str(code), "work": str(WORK), "port": str(SETTINGS["port"]), "model": SETTINGS["model"]}
            for file in files:
                file.result()
        if SETTINGS.get("try"):
            try_out(SETTINGS["try"], places)
        if FACTS["machine"]["gpus"]:
            threading.Thread(target=watch_gpus, args=(stop,), daemon=True).start()
        with timed("ask the model"):
            ask(places)
    except Exception as problem:  # the results so far are kept only if this script ends normally
        traceback.print_exc()
        FACTS["problem"] = f"{type(problem).__name__}: {problem}"
    stop.set()
    FACTS["seconds"]["everything"] = round(time.time() - STARTED, 1)
    (OUT / "facts.json").write_text(json.dumps(FACTS, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(FACTS, indent=1))


if __name__ == "__main__":
    main()
