"""Files that survive a program which is killed at any moment."""
from __future__ import annotations

import os
from pathlib import Path


def write_whole(path: Path, text: str) -> None:
    """The file has either its old content or all of the new one, never half of it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    beside = path.with_name(f".{path.name}.new")
    beside.write_text(text, encoding="utf-8")
    os.replace(beside, path)


def whole_lines(data: bytes) -> bytes:
    """Without a last line that was cut off."""
    return data[: data.rfind(b"\n") + 1]


def in_parts(path: Path) -> list[Path]:
    """The same file in the parts of a study that other people made. Each part keeps its own folder, as it came."""
    return sorted(path.parent.glob(f"parts/*/{path.name}"))


def mend(path: Path) -> int:
    """Take a last line that was cut off out of a log. Returns how many bytes that were."""
    data = path.read_bytes() if path.exists() else b""
    if broken := len(data) - len(whole := whole_lines(data)):
        os.truncate(path, len(whole))
    return broken
