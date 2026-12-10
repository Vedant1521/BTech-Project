"""OpenAI-compatible policy for every configured actor of a staged workflow."""
import json

from real_systems.staged import MalformedOutput


class LiveRealAgentProgram:
    def __init__(self, client):
        self.client = client

    def __call__(self, request):
        tools = [{"type": "function", "function": {"name": s["name"], "parameters": s["inputSchema"]}}
                 for s in request["tool_schemas"]]
        stop = {"name": "stop", "parameters": {"type": "object", "additionalProperties": False}}
        if any(s["name"] == "stop" for s in request["tool_schemas"]):
            raise ValueError("stop is reserved for explicit termination")
        messages = [{"role": "system", "content": request["system"]},
                    {"role": "user", "content": json.dumps(request, ensure_ascii=False, sort_keys=True)}]
        response = self.client.post("chat/completions", json={
            "model": request["model"], "messages": messages, "temperature": request["temperature"],
            "seed": request["policy_rng"][0] + request["policy_rng"][1] + request["sample_index"],
            "tools": [*tools, {"type": "function", "function": stop}], "tool_choice": "required"})
        response.raise_for_status()
        data = response.json()
        if data.get("model") != request["model"]:
            raise ValueError(f"Model identity differs from requested revision {request['model']}")
        try:
            calls = data["choices"][0]["message"]["tool_calls"]
            if not isinstance(calls, list) or not calls:
                raise ValueError("Missing tools")
            parsed = [{"name": c["function"]["name"], "arguments": json.loads(c["function"]["arguments"])}
                      for c in calls]
            if parsed == [{"name": "stop", "arguments": {}}]:
                return []
            if any(c["name"] == "stop" for c in parsed):
                raise ValueError("Stop cannot share a batch")
            return parsed
        except (IndexError, KeyError, TypeError, ValueError) as exc:
            raise MalformedOutput("MALFORMED_MODEL_OUTPUT") from exc
