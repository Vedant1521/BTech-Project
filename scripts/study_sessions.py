"""The order study on a machine that we only have for some hours, such as Kaggle's (rule 23 of docs/order-study-rules-draft.md).

scripts/run_order_study.py uses this when it gets --machine, the number of that machine. Then

- the model runs on the same machine, and three small requests check its server at every start,
- every stored reply says on which machine it was made,
- a last line that was cut off when the program was killed is taken out of the logs, and
- nothing new starts after --until. What has started by then is finished, so nothing gets lost.

A killed program loses only what it was doing: replies that had not arrived yet are asked for again, and an overlapping
run starts anew with new requests. `starts.jsonl` counts the starts and says how each of them ended.
"""
from __future__ import annotations

import json
import os
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from live_agents.files import mend, write_whole
from live_agents.k1 import Limits
from run_k1 import probe
from run_own_model import LONGEST_REPLY_S, SeededReplies, seed_of

LOGS = ("replies.jsonl", "together.jsonl", "starts.jsonl")  # they only ever grow
MOST_ATTEMPTS = 200_000  # four times what the whole study needs


class TimeIsUp(Exception):
    """The next machine goes on from here."""


class MadeElsewhere(TimeIsUp):
    """This folder has done its part. Other machines make the rest."""


class OnThisMachine(SeededReplies):
    """Our own server. The seed of a request follows from its reply set and from the study.

    The trials before had the same requests and the same numbers of reply sets. Without the name of the study, the
    server would get their seeds once more, and then its replies are not quite new (scripts/check_seeds.py).
    """

    def __init__(self, *args: Any, machine: int, study: str, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._machine, self._study = machine, study

    def _seed(self, key: str) -> int:
        return seed_of(f"{self._study}/{key}")

    def _send(self, key: str, raw: bytes, label: dict[str, Any]) -> dict[str, Any]:
        return super()._send(key, raw, {**label, "machine": self._machine})


def unless_late(work: Callable[[Any], Any], until: float) -> tuple[Callable[[Any], Any], list[Any]]:
    """`work`, but it does nothing any more once the time is up, and a list of what was left."""
    left: list[Any] = []

    def do(job: Any) -> None:
        if time.time() < until:
            work(job)
        else:
            left.append(job)

    return do, left


class Start:
    """One line when the program starts, and one when it ends by itself."""

    def __init__(self, out: Path, machine: int, stages: list[str]) -> None:
        out.mkdir(parents=True, exist_ok=True)
        self.path = out / "starts.jsonl"
        cut = {name: broken for name in LOGS if (broken := mend(out / name))}
        self.number = 1 + sum("ended" not in line for line in self.lines(out))
        self._add({"machine": machine, "time": round(time.time()), "commit": os.environ.get("OUR_COMMIT", ""), "stages": stages, "bytes_cut_off": cut})

    @staticmethod
    def lines(out: Path) -> list[dict[str, Any]]:
        path = out / "starts.jsonl"
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []

    def _add(self, entry: dict[str, Any]) -> None:
        with self.path.open("a", encoding="utf-8") as out:
            out.write(json.dumps({"start": self.number, **entry}, sort_keys=True) + "\n")

    def ended(self, how: str) -> None:
        self._add({"ended": how, "time": round(time.time())})


def check_own_server(out: Path, start: int, base_url: str | None, model: str, options: dict[str, Any]) -> tuple[dict[str, Any], Limits]:
    """What the client needs, and the limits. The server was started a moment ago, so it is checked each time."""
    if urlsplit(base_url or "").hostname not in ("127.0.0.1", "localhost"):
        raise SystemExit(f"--machine is for a server on this machine, and not for {base_url}")
    client, limits = {"base_url": base_url, "timeout": LONGEST_REPLY_S}, Limits(0.0, MOST_ATTEMPTS, 0.0, 0.0)
    with httpx.Client(**client) as one:
        problems = probe(out / "probes" / f"start-{start}.jsonl", model, options, one, limits)
    write_whole(out / "probe.json", json.dumps({"model": model, "base_url": base_url, "options": options, "start": start, "passed": not any(problems.values()), "problems": problems}, indent=1, sort_keys=True) + "\n")
    if any(problems.values()):
        raise SystemExit(f"The server failed the check: {problems}")
    return client, limits
