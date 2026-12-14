"""OpenAI-compatible policy (with optional canonical byte cache) for every actor of a staged workflow."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from checkpoint_replay.snapshot import RequestByteMismatchError, canonical_request_bytes
from real_systems.staged import MalformedOutput


class LiveRealAgentProgram:
    """Calls an OpenAI-compatible HTTP endpoint on AgentDecide, with optional canonical request cache."""

    def __init__(self, client: Any, *, cache_path: Path | None = None, base_seed: int = 0) -> None:
        self.client = client
        self.base_seed = base_seed
        self.cache_path = Path(cache_path) if cache_path is not None else None
        self._cache: dict[str, tuple[bytes, list[dict[str, Any]]]] = {}
        self.cache_hits = 0
        self.cache_misses = 0
        if self.cache_path is not None and self.cache_path.exists():
            data = json.loads(self.cache_path.read_text(encoding="utf-8"))
            for digest, item in data.items():
                raw = item["canonical_json"].encode("utf-8")
                if hashlib.sha256(raw).hexdigest() == digest:
                    self._cache[digest] = (raw, item["calls"])

    def _save_cache(self) -> None:
        if self.cache_path is None:
            return
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            d: {"canonical_json": raw.decode("utf-8"), "calls": calls}
            for d, (raw, calls) in self._cache.items()
        }
        self.cache_path.write_text(json.dumps(payload), encoding="utf-8")

    def __call__(self, request: dict[str, Any]) -> list[dict[str, Any]]:
        if any(s["name"] == "stop" for s in request["tool_schemas"]):
            raise ValueError("stop is reserved for explicit termination")
        raw = canonical_request_bytes(request)
        digest = hashlib.sha256(raw).hexdigest()
        if digest in self._cache:
            stored_raw, cached_calls = self._cache[digest]
            if stored_raw != raw:
                raise RequestByteMismatchError(digest)
            self.cache_hits += 1
            return cached_calls

        self.cache_misses += 1
        tools = [
            {"type": "function", "function": {"name": s["name"], "parameters": s["inputSchema"]}}
            for s in request["tool_schemas"]
        ]
        stop = {"name": "stop", "parameters": {"type": "object", "additionalProperties": False}}
        messages = [
            {"role": "system", "content": request["system"]},
            {"role": "user", "content": json.dumps(request, ensure_ascii=False, sort_keys=True)},
        ]
        response = self.client.post(
            "chat/completions",
            json={
                "model": request["model"],
                "messages": messages,
                "temperature": request["temperature"],
                "seed": self.base_seed + int(request.get("turn", 0)) + int(request.get("sample_index", 0)),
                "tools": [*tools, {"type": "function", "function": stop}],
                "tool_choice": "required",
            },
        )
        response.raise_for_status()
        data = response.json()
        if data.get("model") != request["model"]:
            raise ValueError(f"Model identity differs from requested revision {request['model']}")
        try:
            calls = data["choices"][0]["message"]["tool_calls"]
            if not isinstance(calls, list) or not calls:
                raise ValueError("Missing tools")
            parsed = [
                {"name": c["function"]["name"], "arguments": json.loads(c["function"]["arguments"])}
                for c in calls
            ]
            if parsed == [{"name": "stop", "arguments": {}}]:
                out: list[dict[str, Any]] = []
            elif any(c["name"] == "stop" for c in parsed):
                raise ValueError("Stop cannot share a batch")
            else:
                out = parsed
        except (IndexError, KeyError, TypeError, ValueError) as exc:
            raise MalformedOutput("MALFORMED_MODEL_OUTPUT") from exc

        self._cache[digest] = (raw, out)
        self._save_cache()
        return out
