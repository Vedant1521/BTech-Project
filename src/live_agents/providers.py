"""Live LLM tool-calling clients & LazyDecisionBank for M17 (Groq and Gemini)."""
from __future__ import annotations

import hashlib
import json
import os
import random
import tempfile
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Callable

import httpx
from groq import Groq

from checkpoint_replay.snapshot import RequestByteMismatchError, canonical_request_bytes


@dataclass(frozen=True)
class ToolSpec:
    """Provider-neutral JSON-schema definition of one callable agent tool."""

    name: str
    description: str
    parameters: dict[str, Any]
    return_schema: dict[str, Any] | None = None


@dataclass(frozen=True)
class LiveToolDecision:
    """Structured tool call returned by a live LLM for one agent turn."""

    provider: str
    requested_model: str
    model: str
    tool_name: str
    arguments: dict[str, Any]
    latency_ms: float
    prompt_tokens: int
    completion_tokens: int
    raw_content: str | None = None
    error: str | None = None


class LiveApiCallError(RuntimeError):
    """Raised when a live LLM API call fails after retries; never cached as an action."""

    def __init__(self, decision: LiveToolDecision) -> None:
        self.decision = decision
        super().__init__(decision.error or "Live API call failed")


class LazyDecisionBank:
    """Canonical-request-bytes-keyed cache that lazily invokes live LLMs on a miss.

    Uses `canonical_request_bytes` + SHA-256 + byte-equality check (matching M07).
    API/transport errors are never stored in the bank; callers receive
    `LiveApiCallError` so quota/network failures stay excluded cleanly.
    """

    def __init__(self, persist_path: Path | None = None, *, provider: str, model: str, temperature: float = 0.2, draw: int = 0) -> None:
        if not provider or not model:
            raise ValueError("A pinned provider and model are required")
        self.provider = provider
        self.model = model
        self.temperature = temperature
        self.draw = draw
        self.persist_path = persist_path
        self._entries: dict[str, tuple[bytes, LiveToolDecision]] = {}
        self.cache_hits = 0
        self.cache_misses = 0
        self.api_errors = 0
        if persist_path is not None and persist_path.exists():
            self._load(persist_path)

    def _load(self, path: Path) -> None:
        data = json.loads(path.read_text(encoding="utf-8"))
        for digest, item in data.items():
            raw = item["canonical_json"].encode("utf-8")
            dec = LiveToolDecision(**item["decision"])
            if dec.error is None and dec.tool_name not in ("api_error", "no_tool_call") and hashlib.sha256(raw).hexdigest() == digest:
                self._entries[digest] = (raw, dec)

    def save(self) -> None:
        if self.persist_path is None:
            return
        self.persist_path.parent.mkdir(parents=True, exist_ok=True)
        serializable = {
            digest: {
                "canonical_json": raw.decode("utf-8"),
                "decision": asdict(dec),
            }
            for digest, (raw, dec) in self._entries.items()
        }
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=self.persist_path.parent,
                                         delete=False) as out:
            pending = Path(out.name)
            try:
                json.dump(serializable, out)
            except BaseException:
                out.close()
                pending.unlink(missing_ok=True)
                raise
        try:
            pending.replace(self.persist_path)
        finally:
            pending.unlink(missing_ok=True)

    def check_identity(self, decision: LiveToolDecision) -> None:
        if self.model and (decision.model != self.model or decision.provider != self.provider):
            raise ValueError(f"Expected {self.provider}/{self.model}, received {decision.provider}/{decision.model}")

    def decide(
        self,
        request_payload: dict[str, Any],
        *,
        call_fn: Callable[[str, str, list[ToolSpec]], LiveToolDecision],
        system_prompt: str,
        user_prompt: str,
        tools: list[ToolSpec],
    ) -> tuple[LiveToolDecision, bool]:
        """Look up by canonical request bytes; lazily invoke `call_fn` on a miss."""
        raw = canonical_request_bytes({
            "version": 2, "provider": self.provider, "pinned_model": self.model,
            "temperature": self.temperature, "policy_draw": self.draw,
            "system": system_prompt, "user": user_prompt,
            "tools": [asdict(tool) for tool in tools], "request": request_payload,
        })
        digest = hashlib.sha256(raw).hexdigest()
        existing = self._entries.get(digest)
        if existing is not None:
            stored_raw, cached_dec = existing
            if stored_raw != raw:
                raise RequestByteMismatchError(digest)
            self.check_identity(cached_dec)
            self.cache_hits += 1
            return cached_dec, True

        self.cache_misses += 1
        dec = call_fn(system_prompt, user_prompt, tools)
        if dec.error is not None or dec.tool_name in ("api_error", "no_tool_call"):
            self.api_errors += 1
            raise LiveApiCallError(dec)

        self.check_identity(dec)
        self._entries[digest] = (raw, dec)
        self.save()
        return dec, False


def load_dotenv_quietly(env_path: Path | str) -> dict[str, bool]:
    """Load `KEY=VALUE` entries from `.env` into `os.environ` without exposing values."""
    path = Path(env_path)
    loaded: dict[str, bool] = {}
    if not path.exists():
        return loaded
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export ") :].strip()
        if "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in ('"', "'"):
            val = val[1:-1]
        if key:
            os.environ.setdefault(key, val)
            loaded[key] = bool(val)
    return loaded


def list_groq_models() -> list[str]:
    client = Groq(api_key=os.environ["GROQ_API_KEY"])
    return sorted(m.id for m in client.models.list().data)


def list_gemini_models() -> list[str]:
    resp = httpx.get(
        "https://generativelanguage.googleapis.com/v1beta/models",
        headers={"x-goog-api-key": os.environ["GEMINI_API_KEY"]},
        timeout=20.0,
    )
    resp.raise_for_status()
    models = resp.json().get("models", [])
    out: list[str] = []
    for m in models:
        methods = m.get("supportedGenerationMethods", [])
        if "generateContent" in methods:
            out.append(m["name"].replace("models/", ""))
    return sorted(out)


def _to_groq_tools(tools: list[ToolSpec]) -> list[dict[str, Any]]:
    return [
        {
            "type": "function",
            "function": {
                "name": t.name,
                "description": t.description,
                "parameters": t.parameters,
            },
        }
        for t in tools
    ]


def _to_gemini_tools(tools: list[ToolSpec]) -> list[dict[str, Any]]:
    return [
        {
            "functionDeclarations": [
                {
                    "name": t.name,
                    "description": t.description,
                    "parameters": t.parameters,
                }
                for t in tools
            ]
        }
    ]


def call_groq_tool(
    *,
    model: str,
    system_prompt: str,
    user_prompt: str,
    tools: list[ToolSpec],
    temperature: float = 0.2,
    max_retries: int = 4,
) -> LiveToolDecision:
    """Execute one real Groq chat completion with required tool selection."""
    client = Groq(api_key=os.environ["GROQ_API_KEY"])
    groq_tools = _to_groq_tools(tools)

    last_err: str | None = None
    for attempt in range(max_retries):
        t0 = time.perf_counter()
        try:
            resp = client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                tools=groq_tools,
                tool_choice="required",
                temperature=temperature,
                max_tokens=1024,
            )
            lat = (time.perf_counter() - t0) * 1000.0
            msg = resp.choices[0].message
            usage = resp.usage
            ptoks = int(getattr(usage, "prompt_tokens", 0) or 0)
            ctoks = int(getattr(usage, "completion_tokens", 0) or 0)
            resolved = str(getattr(resp, "model", None) or "")
            if msg.tool_calls:
                tc = msg.tool_calls[0]
                args = json.loads(tc.function.arguments or "{}")
                return LiveToolDecision(
                    provider="groq",
                    requested_model=model,
                    model=resolved,
                    tool_name=tc.function.name,
                    arguments=args,
                    latency_ms=lat,
                    prompt_tokens=ptoks,
                    completion_tokens=ctoks,
                    raw_content=msg.content,
                )
            return LiveToolDecision(
                provider="groq",
                requested_model=model,
                model=resolved,
                tool_name="no_tool_call",
                arguments={},
                latency_ms=lat,
                prompt_tokens=ptoks,
                completion_tokens=ctoks,
                raw_content=msg.content,
                error="no_tool_call_returned",
            )
        except Exception as exc:  # noqa: BLE001
            last_err = f"{type(exc).__name__}: {exc}"
            if attempt + 1 < max_retries:
                resp_obj = getattr(exc, "response", None)
                retry_after = (
                    resp_obj.headers.get("retry-after")
                    if (resp_obj is not None and hasattr(resp_obj, "headers"))
                    else None
                )
                delay = (
                    float(retry_after)
                    if (retry_after and str(retry_after).replace(".", "", 1).isdigit())
                    else 2.5 * (2**attempt)
                )
                time.sleep(min(45.0, delay + random.uniform(0.2, 0.9)))

    return LiveToolDecision(
        provider="groq",
        requested_model=model,
        model=model,
        tool_name="api_error",
        arguments={},
        latency_ms=0.0,
        prompt_tokens=0,
        completion_tokens=0,
        error=last_err,
    )


def call_gemini_tool(
    *,
    model: str,
    system_prompt: str,
    user_prompt: str,
    tools: list[ToolSpec],
    temperature: float = 0.2,
    max_retries: int = 5,
) -> LiveToolDecision:
    """Execute one real Gemini generateContent call with required function calling."""
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    headers = {
        "Content-Type": "application/json",
        "x-goog-api-key": os.environ["GEMINI_API_KEY"],
    }
    payload = {
        "systemInstruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
        "tools": _to_gemini_tools(tools),
        "toolConfig": {"functionCallingConfig": {"mode": "ANY"}},
        "generationConfig": {"temperature": temperature, "maxOutputTokens": 512},
    }

    last_err: str | None = None
    for attempt in range(max_retries):
        t0 = time.perf_counter()
        try:
            resp = httpx.post(url, headers=headers, json=payload, timeout=30.0)
            lat = (time.perf_counter() - t0) * 1000.0
            if resp.status_code == 429 or resp.status_code >= 500:
                last_err = f"HTTP {resp.status_code}: {resp.text[:200]}"
                if attempt + 1 < max_retries:
                    retry_after = resp.headers.get("Retry-After")
                    delay = (
                        float(retry_after)
                        if (retry_after and retry_after.replace(".", "", 1).isdigit())
                        else 3.5 * (2**attempt)
                    )
                    time.sleep(min(45.0, delay + random.uniform(0.2, 1.0)))
                    continue
                return LiveToolDecision(
                    provider="gemini",
                    requested_model=model,
                    model=model,
                    tool_name="api_error",
                    arguments={},
                    latency_ms=lat,
                    prompt_tokens=0,
                    completion_tokens=0,
                    error=last_err,
                )
            resp.raise_for_status()
            data = resp.json()
            meta = data.get("usageMetadata", {})
            ptoks = int(meta.get("promptTokenCount", 0) or 0)
            ctoks = int(meta.get("candidatesTokenCount", 0) or 0)
            resolved = str(data.get("modelVersion") or "")
            cands = data.get("candidates", [])
            parts = cands[0].get("content", {}).get("parts", []) if cands else []
            for part in parts:
                if "functionCall" in part:
                    fc = part["functionCall"]
                    return LiveToolDecision(
                        provider="gemini",
                        requested_model=model,
                        model=resolved,
                        tool_name=fc.get("name", "unknown"),
                        arguments=dict(fc.get("args", {})),
                        latency_ms=lat,
                        prompt_tokens=ptoks,
                        completion_tokens=ctoks,
                    )
            return LiveToolDecision(
                provider="gemini",
                requested_model=model,
                model=resolved,
                tool_name="no_tool_call",
                arguments={},
                latency_ms=lat,
                prompt_tokens=ptoks,
                completion_tokens=ctoks,
                raw_content=json.dumps(parts),
                error="no_function_call_returned",
            )
        except Exception as exc:  # noqa: BLE001
            last_err = f"{type(exc).__name__}: {exc}"
            if attempt + 1 < max_retries:
                time.sleep(3.0 * (2**attempt) + random.uniform(0.2, 0.8))

    return LiveToolDecision(
        provider="gemini",
        requested_model=model,
        model=model,
        tool_name="api_error",
        arguments={},
        latency_ms=0.0,
        prompt_tokens=0,
        completion_tokens=0,
        error=last_err,
    )


def call_openai_compat_tool(
    *,
    base_url: str,
    model: str,
    system_prompt: str,
    user_prompt: str,
    tools: list[ToolSpec],
    api_key: str | None = None,
    provider_name: str = "http_openai",
    temperature: float = 0.2,
    timeout_s: float = 30.0,
    seed: int | None = None,
    transport: httpx.BaseTransport | None = None,
) -> LiveToolDecision:
    """Execute one OpenAI-compatible HTTP chat/completions required tool call (Ollama, llama.cpp, vLLM, etc.)."""
    url = base_url.rstrip("/") + "/chat/completions"
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    payload: dict[str, Any] = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "tools": _to_groq_tools(tools),
        "tool_choice": "required",
        "temperature": temperature,
    }
    if seed is not None:
        payload["seed"] = seed

    t0 = time.perf_counter()
    try:
        with httpx.Client(timeout=timeout_s, transport=transport) as client:
            resp = client.post(url, headers=headers, json=payload)
        lat = (time.perf_counter() - t0) * 1000.0
        if resp.status_code == 429 or resp.status_code >= 500:
            return LiveToolDecision(
                provider=provider_name,
                requested_model=model,
                model=model,
                tool_name="api_error",
                arguments={},
                latency_ms=lat,
                prompt_tokens=0,
                completion_tokens=0,
                error=f"HTTP {resp.status_code}: {resp.text[:200]}",
            )
        resp.raise_for_status()
        data = resp.json()
        usage = data.get("usage") or {}
        ptoks = int(usage.get("prompt_tokens", 0) or 0)
        ctoks = int(usage.get("completion_tokens", 0) or 0)
        resolved = str(data.get("model") or model)
        choices = data.get("choices") or []
        msg = choices[0].get("message", {}) if choices else {}
        tcalls = msg.get("tool_calls") or []
        if not tcalls:
            return LiveToolDecision(
                provider=provider_name,
                requested_model=model,
                model=resolved,
                tool_name="no_tool_call",
                arguments={},
                latency_ms=lat,
                prompt_tokens=ptoks,
                completion_tokens=ctoks,
                raw_content=json.dumps(msg),
                error="no_function_call_returned",
            )
        fn = tcalls[0]["function"]
        raw_args = fn.get("arguments", "{}")
        args = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args or {})
        return LiveToolDecision(
            provider=provider_name,
            requested_model=model,
            model=resolved,
            tool_name=str(fn.get("name", "unknown")),
            arguments=args,
            latency_ms=lat,
            prompt_tokens=ptoks,
            completion_tokens=ctoks,
        )
    except Exception as exc:  # noqa: BLE001
        return LiveToolDecision(
            provider=provider_name,
            requested_model=model,
            model=model,
            tool_name="api_error",
            arguments={},
            latency_ms=(time.perf_counter() - t0) * 1000.0,
            prompt_tokens=0,
            completion_tokens=0,
            error=f"{type(exc).__name__}: {exc}",
        )
