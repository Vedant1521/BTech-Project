"""Send a trial to Kaggle and bring its results back (docs/kaggle-trial-protocol.md, docs/live-trial-protocol.md).

    PYTHONPATH=src python scripts/send_to_kaggle.py pack rehearsal --to /some/folder    show what would go out, and send nothing
    PYTHONPATH=src python scripts/send_to_kaggle.py send rehearsal                      upload it to private pages and start it
    PYTHONPATH=src python scripts/send_to_kaggle.py state rehearsal
    PYTHONPATH=src python scripts/send_to_kaggle.py fetch rehearsal                     results go to runs/kaggle-trial/rehearsal

`rehearsal` has a stand-in for the model and needs no GPU. `lightning` and `qwen` use Kaggle's free GPU
hours. `live` lets two agents of Qwen act at the same time (step 4.39), and `live-rehearsal` does it with
a stand-in. Their results go to runs/live-trial. With --session 2, a trial goes on from the replies that
its first session has stored. Our code is taken from the last commit, so nothing else can get out. The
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

from live_agents.providers import load_dotenv_quietly
from workflow_specs.original_tools import BENCHMARKS
from workflow_specs.original_workbench import _workbench_files

PROTOCOL, RESULTS = "docs/kaggle-trial-protocol.md", "runs/kaggle-trial"  # unless a trial names others
TOOL = ROOT / ".venv-kaggle" / "bin" / "kaggle"
CODE_PAGE, CODE_FILE = "btech-trial-code", "code.pack"  # Kaggle unpacks files that end in .tar.gz
OURS = (
    "src", "scripts", "pyproject.toml", "uv.lock", "THIRD_PARTY_NOTICES.md",
    "docs/kaggle-trial-protocol.md", "docs/live-pilot-protocol.md", "docs/live-trial-protocol.md", "runs/original-tasks/workbench.json", "runs/live-trial/candidates.json",
)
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


def check_rules(trial: dict[str, Any]) -> None:
    """Nothing runs that the rules do not name."""
    page = trial.get("rules", PROTOCOL)
    rules = (ROOT / page).read_text(encoding="utf-8")
    needed = [f"`{json.dumps(trial['options'], sort_keys=True)}`", *(file["sha256"] for file in trial["files"] if file["name"] == "model.gguf"), BUILD]
    if trial["gpu"] and (missing := [text for text in needed if text not in rules]):
        raise SystemExit(f"{page} does not name {missing}")


# --- What goes out


def last_commit() -> str:
    return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()


def committed(commit: str) -> dict[str, bytes]:
    raw = subprocess.check_output(["git", "archive", "--format=tar", commit, "--", *OURS], cwd=ROOT)
    with tarfile.open(fileobj=io.BytesIO(raw)) as tar:
        return {member.name: tar.extractfile(member).read() for member in tar if member.isfile()}  # type: ignore[union-attr]


def pack(ours: dict[str, bytes]) -> bytes:
    """Our code and the part of WorkBench that it runs, side by side as here. The same files always give the same bytes."""
    workbench = BENCHMARKS / "WorkBench"
    files = {
        **{f"{ROOT.name}/{name}": raw for name, raw in ours.items()},
        **{f"{ROOT.name}-benchmarks/WorkBench/{path.relative_to(workbench)}": path.read_bytes() for path in (workbench / "LICENSE", *_workbench_files(workbench))},
    }
    if private := [name for name, raw in files.items() if Path(name).name.startswith(".env") or name.endswith(".jsonl") or KEYS.search(raw)]:
        raise SystemExit(f"These files must not go out: {private}")
    packed = io.BytesIO()
    with gzip.GzipFile(fileobj=packed, mode="wb", mtime=0) as zipped, tarfile.open(fileobj=zipped, mode="w") as tar:
        for name in sorted(files):
            entry = tarfile.TarInfo(name)
            entry.size = len(files[name])
            tar.addfile(entry, io.BytesIO(files[name]))
    return packed.getvalue()


def script_for(trial: dict[str, Any], packed: bytes, text: str, commit: str) -> str:
    """scripts/on_kaggle.py with its settings filled in."""
    code = {"name": CODE_FILE, "folder": ROOT.name, "sha256": hashlib.sha256(packed).hexdigest(), "commit": commit}
    settings = json.dumps({**COMMON, **trial, "code": code}, sort_keys=True)
    empty = "SETTINGS: dict[str, Any] = {}\n"
    if text.count(empty) != 1:
        raise ValueError("scripts/on_kaggle.py has no single place for its settings")
    return text.replace(empty, f"SETTINGS: dict[str, Any] = json.loads({settings!r})\n")


def page(name: str, session: int) -> str:
    return f"btech-trial-{name}" + (f"-{session}" if session > 1 else "")


def write(name: str, folder: Path, user: str, session: int = 1) -> None:
    """Two folders in the form that Kaggle's tool wants: one with the code, one with the script."""
    ours = committed(commit := last_commit())
    packed, code, script = pack(ours), folder / "code", folder / "script"
    code.mkdir(parents=True)
    script.mkdir()
    (code / CODE_FILE).write_bytes(packed)
    about = {"id": f"{user}/{CODE_PAGE}", "title": CODE_PAGE, "licenses": [{"name": "other"}]}
    (code / "dataset-metadata.json").write_text(json.dumps(about), encoding="utf-8")
    (script / "trial.py").write_text(script_for(TRIALS[name], packed, ours["scripts/on_kaggle.py"].decode(), commit), encoding="utf-8")
    (script / "kernel-metadata.json").write_text(json.dumps({
        "id": f"{user}/{page(name, session)}", "title": page(name, session), "code_file": "trial.py", "language": "python", "kernel_type": "script",
        "is_private": True, "enable_gpu": TRIALS[name]["gpu"], "enable_internet": True, "dataset_sources": [f"{user}/{CODE_PAGE}"],
        "kernel_sources": [f"{user}/{page(name, session - 1)}"] if session > 1 else [],
        **({"machine_shape": "NvidiaTeslaT4"} if TRIALS[name]["gpu"] else {}),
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


def send(name: str, session: int) -> None:
    check_rules(TRIALS[name])
    user = user_name()
    with tempfile.TemporaryDirectory() as folder:
        write(name, Path(folder), user, session)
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
        said = kaggle("kernels", "push", "-p", f"{folder}/script", "-t", str(3600 * (COMMON["most_hours"] + 1)))
        print(said)
        if "successfully pushed" not in said or "not valid" in said:  # the tool calls this a success
            raise SystemExit("Kaggle did not take the script as it is")


def fetch(name: str, session: int) -> None:
    """The replies stay on this machine until we decide to publish them. Git ignores new files under runs/."""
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
    args = parser.parse_args()
    if args.what == "pack":
        if not args.to:
            raise SystemExit("Say with --to where the files shall go")
        write(args.trial, args.to, "somebody")
        with tarfile.open(args.to / "code" / CODE_FILE) as tar:
            for member in tar:
                print(f"{member.size:>10}  {member.name}")
    elif args.what == "send":
        send(args.trial, args.session)
    elif args.what == "state":
        print(kaggle("kernels", "status", f"{user_name()}/{page(args.trial, args.session)}"), kaggle("quota", may_fail=True))
    else:
        fetch(args.trial, args.session)


if __name__ == "__main__":
    main()
