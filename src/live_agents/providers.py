"""Live LLM tool-calling clients for M17 (Groq and Google Gemini)."""
from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx
from groq import Groq


@dataclass(frozen=True)
class ToolSpec:
    """Provider-neutral JSON-schema definition of one callable agent tool."""

    name: str
    description: str
    parameters: dict[str, Any]


@dataclass(frozen=True)
class LiveToolDecision:
    """Structured tool call returned by a live LLM for one agent turn."""

    provider: str
    model: str
    tool_name: str
    arguments: dict[str, Any]
    latency_ms: float
    prompt_tokens: int
    completion_tokens: int
    raw_content: str | None = None
    error: str | None = None


def load_dotenv_quietly(env_path: Path) -> dict[str, bool]:
    """Load `KEY=VALUE` entries from `.env` into `os.environ` without exposing values."""
    loaded: dict[str, bool] = {}
    if not env_path.exists():
        return loaded
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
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
    temperature: float = 0.0,
    max_retries: int = 3,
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
            if msg.tool_calls:
                tc = msg.tool_calls[0]
                args = json.loads(tc.function.arguments or "{}")
                return LiveToolDecision(
                    provider="groq",
                    model=resp.model or model,
                    tool_name=tc.function.name,
                    arguments=args,
                    latency_ms=lat,
                    prompt_tokens=ptoks,
                    completion_tokens=ctoks,
                    raw_content=msg.content,
                )
            return LiveToolDecision(
                provider="groq",
                model=resp.model or model,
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
                time.sleep(1.5 * (2**attempt))

    return LiveToolDecision(
        provider="groq",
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
    temperature: float = 0.0,
    max_retries: int = 4,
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
                    time.sleep(2.5 * (2**attempt))
                    continue
                return LiveToolDecision(
                    provider="gemini",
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
            cands = data.get("candidates", [])
            parts = cands[0].get("content", {}).get("parts", []) if cands else []
            for part in parts:
                if "functionCall" in part:
                    fc = part["functionCall"]
                    return LiveToolDecision(
                        provider="gemini",
                        model=data.get("modelVersion", model),
                        tool_name=fc.get("name", "unknown"),
                        arguments=dict(fc.get("args", {})),
                        latency_ms=lat,
                        prompt_tokens=ptoks,
                        completion_tokens=ctoks,
                    )
            return LiveToolDecision(
                provider="gemini",
                model=data.get("modelVersion", model),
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
                time.sleep(2.0 * (2**attempt))

    return LiveToolDecision(
        provider="gemini",
        model=model,
        tool_name="api_error",
        arguments={},
        latency_ms=0.0,
        prompt_tokens=0,
        completion_tokens=0,
        error=last_err,
    )
