"""Flow-agnostic multi-actor LLM agent driver & automatic stateless fork evaluation."""
from __future__ import annotations

import json
import random
from dataclasses import asdict, dataclass
from itertools import combinations, product
from statistics import mean
from typing import Any, Callable, Sequence

from real_systems.gateway import BackendAdapter, MCPGateway, PendingToolCall
from real_systems.stateless_dpor import (
    StatelessActionStep,
    explore_real_system,
    replay_actor_recipes,
)

from .providers import LazyDecisionBank, LiveToolDecision, ToolSpec

LiveCallFn = Callable[[str, str, list[ToolSpec]], LiveToolDecision]


def canonicalize_tool_call(
    tools: Sequence[ToolSpec] | Sequence[dict[str, Any]],
    tool_name: str,
    arguments: dict[str, Any],
    *,
    non_semantic_fields: Sequence[str] = ("reason", "rationale", "explanation"),
    set_fields: Sequence[str] = (),
) -> tuple[str, tuple[tuple[str, Any], ...]]:
    """Validate and canonicalize ANY MCP tool decision strictly from its JSON schema."""
    if not isinstance(arguments, dict):
        raise ValueError(f"Tool arguments must be an object, got {type(arguments).__name__}")

    tool_map: dict[str, dict[str, Any]] = {}
    for t in tools:
        if isinstance(t, ToolSpec):
            tool_map[t.name] = {"parameters": t.parameters, "x_dpor": {}}
        else:
            tool_map[str(t["name"])] = {
                "parameters": dict(t.get("parameters", {})),
                "x_dpor": dict(t.get("x_dpor", {})),
            }

    if tool_name not in tool_map:
        raise ValueError(f"Unrecognized tool {tool_name!r}; allowed={sorted(tool_map)}")

    meta = tool_map[tool_name]
    schema = meta["parameters"]
    x_meta = meta["x_dpor"]
    ignored = set(non_semantic_fields) | set(x_meta.get("non_semantic_fields", ()))
    sets = set(set_fields) | set(x_meta.get("set_fields", ()))

    props = dict(schema.get("properties", {}))
    required = list(schema.get("required", ()))
    for req_key in required:
        if req_key not in arguments:
            raise ValueError(f"Missing required argument {req_key!r} for {tool_name}")

    if props:
        extra_keys = set(arguments.keys()) - set(props.keys())
        if extra_keys:
            raise ValueError(f"Unexpected arguments {sorted(extra_keys)} for {tool_name}")

    for k, v in arguments.items():
        if k in props:
            pschema = props[k]
            if "enum" in pschema and v not in pschema["enum"]:
                raise ValueError(f"Invalid value {v!r} for {tool_name}.{k}; expected {pschema['enum']}")
            ptype = pschema.get("type")
            if ptype == "string" and not isinstance(v, str):
                raise ValueError(f"Expected string for {tool_name}.{k}")
            if ptype == "integer" and (isinstance(v, bool) or not isinstance(v, int)):
                raise ValueError(f"Expected integer for {tool_name}.{k}")
            if ptype == "boolean" and not isinstance(v, bool):
                raise ValueError(f"Expected boolean for {tool_name}.{k}")
            if ptype == "array" and not isinstance(v, list):
                raise ValueError(f"Expected array for {tool_name}.{k}")

    def _canon(val: Any, is_set: bool = False) -> Any:
        if isinstance(val, list):
            items = tuple(_canon(x) for x in val)
            return tuple(sorted(set(items), key=repr)) if is_set else items
        if isinstance(val, dict):
            return tuple((str(dk), _canon(dv)) for dk, dv in sorted(val.items()))
        return val

    canon_items = tuple(
        (str(k), _canon(v, is_set=(k in sets)))
        for k, v in sorted(arguments.items())
        if k not in ignored
    )
    return tool_name, canon_items


@dataclass(frozen=True)
class LLMActorSpec:
    """Configuration for a fully LLM-driven actor participating in multi-agent runs."""

    role_goal: str
    allowed_tools: tuple[str, ...] | None = None
    max_turns: int = 4
    terminal_tools: tuple[str, ...] = ()
    # Optional deterministic pre-LLM steps (e.g. an initial read/observe call) or None for pure LLM.
    initial_tool: str | None = None
    initial_args: dict[str, Any] | None = None
    non_semantic_fields: tuple[str, ...] = ("reason", "rationale", "explanation")
    set_fields: tuple[str, ...] = ()


class MultiActorAgentProgram:
    """General multi-actor driver mixing arbitrary scripted actors and multi-turn LLM actors."""

    def __init__(
        self,
        backend: BackendAdapter,
        actor_specs: dict[str, LLMActorSpec | Callable[..., tuple[str, dict[str, Any]] | None]],
        *,
        bank: LazyDecisionBank | None = None,
        call_fn: LiveCallFn | None = None,
        capture_hook: Callable[[str, dict[str, Any], str, str, list[ToolSpec]], None] | None = None,
        unfinished_fn: Callable[[str, list[tuple[PendingToolCall, dict[str, Any]]], list[dict[str, Any]]], bool] | None = None,
    ) -> None:
        self.backend = backend
        self.actors = tuple(actor_specs.keys())
        self._specs = dict(actor_specs)
        self._bank = bank
        self._call_fn = call_fn
        self._capture_hook = capture_hook
        self._unfinished_fn = unfinished_fn

        raw_tools = backend.list_tools()
        self._raw_tool_meta = {str(t["name"]): t for t in raw_tools}
        self._tool_specs = {
            str(t["name"]): ToolSpec(
                name=str(t["name"]),
                description=str(t.get("description", "")),
                parameters=dict(t.get("parameters", {"type": "object", "properties": {}})),
            )
            for t in raw_tools
        }

    def _tools_for(self, spec: LLMActorSpec) -> list[ToolSpec]:
        names = spec.allowed_tools if spec.allowed_tools is not None else tuple(self._tool_specs.keys())
        return [self._tool_specs[n] for n in names if n in self._tool_specs]

    def _raw_metas_for(self, spec: LLMActorSpec) -> list[dict[str, Any]]:
        names = spec.allowed_tools if spec.allowed_tools is not None else tuple(self._raw_tool_meta.keys())
        return [self._raw_tool_meta[n] for n in names if n in self._raw_tool_meta]

    def next_request(
        self, actor: str, history: list[tuple[PendingToolCall, dict[str, Any]]]
    ) -> tuple[str, dict[str, Any]] | None:
        return self.next_request_with_messages(actor, history, [])

    def next_request_with_messages(
        self,
        actor: str,
        history: list[tuple[PendingToolCall, dict[str, Any]]],
        delivered_messages: list[dict[str, Any]],
    ) -> tuple[str, dict[str, Any]] | None:
        spec = self._specs[actor]
        if callable(spec):
            return spec(history, delivered_messages)

        if len(history) >= spec.max_turns:
            return None
        if history and history[-1][0].tool_name in spec.terminal_tools:
            return None
        if not history and spec.initial_tool is not None:
            return spec.initial_tool, dict(spec.initial_args or {})

        tools = self._tools_for(spec)
        raw_metas = self._raw_metas_for(spec)
        obs_history = [
            {
                "tool": call.tool_name,
                "arguments": call.arguments,
                "result": resp.get("structuredContent", resp),
            }
            for call, resp in history
        ]
        request_payload = {
            "actor": actor,
            "history": obs_history,
            "delivered_messages": list(delivered_messages),
        }
        sys_prompt = (
            f"You are agent `{actor}`. Goal: {spec.role_goal}\n"
            "Inspect your chronological tool observations and delivered messages, then select "
            "exactly one tool call that advances your goal safely."
        )
        usr_prompt = (
            f"Agent state:\n{json.dumps(request_payload, sort_keys=True)}\n"
            "Choose your next tool call."
        )
        if self._capture_hook is not None and self._capture_hook(actor, request_payload, sys_prompt, usr_prompt, tools):
            return None

        if self._bank is None or self._call_fn is None:
            raise RuntimeError(f"Actor {actor!r} requires LazyDecisionBank and call_fn")

        def _checked_call(sp: str, up: str, tspecs: list[ToolSpec]) -> LiveToolDecision:
            dec = self._call_fn(sp, up, tspecs)
            if dec.error is None and dec.tool_name not in ("api_error", "no_tool_call"):
                canonicalize_tool_call(
                    raw_metas,
                    dec.tool_name,
                    dec.arguments,
                    non_semantic_fields=spec.non_semantic_fields,
                    set_fields=spec.set_fields,
                )
            return dec

        decision, _hit = self._bank.decide(
            request_payload,
            call_fn=_checked_call,
            system_prompt=sys_prompt,
            user_prompt=usr_prompt,
            tools=tools,
        )
        return decision.tool_name, dict(decision.arguments)

    def has_unfinished_work(
        self, history: list[tuple[PendingToolCall, dict[str, Any]]]
    ) -> bool:
        return not history

    def has_unfinished_work_for_actor(
        self,
        actor: str,
        history: list[tuple[PendingToolCall, dict[str, Any]]],
        delivered_messages: list[dict[str, Any]],
    ) -> bool:
        if self._unfinished_fn is not None:
            return self._unfinished_fn(actor, history, delivered_messages)
        spec = self._specs[actor]
        if isinstance(spec, LLMActorSpec):
            if spec.terminal_tools:
                return not any(call.tool_name in spec.terminal_tools for call, _ in history)
            return not history
        return not history


@dataclass(frozen=True)
class DiscoveredStatelessFork:
    """A reachable co-enabled cross-actor fork automatically extracted from backend traces."""

    prefix_keys: tuple[tuple[str, int, str], ...]
    call_a: tuple[str, int, str]
    call_b: tuple[str, int, str]
    target_actor: str


def discover_stateless_forks(
    backend: BackendAdapter,
    program_factory: Callable[[], Any],
    *,
    max_schedules: int | None = 64,
    target_actors: set[str] | None = None,
) -> tuple[DiscoveredStatelessFork, ...]:
    """Automatically discover co-enabled cross-actor forks from real backend traces."""
    prog = program_factory()
    summary = explore_real_system(
        backend, prog, use_dpor=False, record_traces=True, max_schedules=max_schedules
    )
    seen_forks: set[
        tuple[tuple[tuple[str, int, str], ...], tuple[str, int, str], tuple[str, int, str], str]
    ] = set()
    discovered: list[DiscoveredStatelessFork] = []

    # Collect unique prefixes from explored traces.
    prefixes: list[tuple[tuple[str, int, str], ...]] = [()]
    seen_pref: set[tuple[tuple[str, int, str], ...]] = {()}
    for trace in summary.traces:
        cur: list[tuple[str, int, str]] = []
        for st in trace:
            cur.append((st.actor, st.step_index, st.tool_name))
            tup = tuple(cur)
            if tup not in seen_pref:
                seen_pref.add(tup)
                prefixes.append(tup)

    for pref in prefixes:
        gw = MCPGateway(backend, program_factory())
        try:
            ok = True
            for target_key in pref:
                pend = {c.call_key: c for c in gw.list_pending_calls()}
                if target_key not in pend:
                    ok = False
                    break
                gw.dispatch_call(pend[target_key].call_id)
            if not ok:
                continue

            pending_calls = gw.list_pending_calls()
            for i in range(len(pending_calls)):
                for j in range(i + 1, len(pending_calls)):
                    ca, cb = pending_calls[i], pending_calls[j]
                    if ca.actor == cb.actor:
                        continue
                    # Probe both orders from fresh workspaces to verify mutual enablement.
                    actors_ab, actors_ba = _probe_next_actors(
                        backend, program_factory, pref, ca.call_key, cb.call_key
                    )
                    if actors_ab is None or actors_ba is None:
                        continue
                    common = sorted((actors_ab & actors_ba) or (actors_ab | actors_ba))
                    if target_actors is not None:
                        common = [a for a in common if a in target_actors]
                    if not common:
                        continue
                    third = [a for a in common if a not in (ca.actor, cb.actor)]
                    target_actor = third[0] if third else common[0]
                    sig = (pref, ca.call_key, cb.call_key, target_actor)
                    if sig not in seen_forks:
                        seen_forks.add(sig)
                        discovered.append(
                            DiscoveredStatelessFork(
                                prefix_keys=pref,
                                call_a=ca.call_key,
                                call_b=cb.call_key,
                                target_actor=target_actor,
                            )
                        )
        finally:
            gw.close()

    return tuple(discovered)


def _probe_next_actors(
    backend: BackendAdapter,
    program_factory: Callable[[], Any],
    pref: tuple[tuple[str, int, str], ...],
    key_a: tuple[str, int, str],
    key_b: tuple[str, int, str],
) -> tuple[set[str] | None, set[str] | None]:
    results: list[set[str] | None] = []
    for first, second in ((key_a, key_b), (key_b, key_a)):
        gw = MCPGateway(backend, program_factory())
        try:
            for k in (*pref, first, second):
                pmap = {c.call_key: c for c in gw.list_pending_calls()}
                if k not in pmap:
                    results.append(None)
                    break
                gw.dispatch_call(pmap[k].call_id)
            else:
                results.append({c.actor for c in gw.list_pending_calls()})
        finally:
            gw.close()
    return results[0], results[1]


def capture_fork_llm_prompt(
    backend: BackendAdapter,
    actor_specs_factory: Callable[[Any], dict[str, Any]],
    fork: DiscoveredStatelessFork,
    *,
    a_first: bool,
    bank: LazyDecisionBank | None = None,
    call_fn: LiveCallFn | None = None,
) -> tuple[dict[str, Any], str, str, list[ToolSpec]]:
    """Replay `fork` cleanly on `backend` until `fork.target_actor`'s LLM decision point."""
    captured: list[tuple[str, dict[str, Any], str, str, list[ToolSpec]]] = []
    ready_to_capture = [False]

    def _hook(actor: str, req: dict[str, Any], sys_p: str, usr_p: str, tools: list[ToolSpec]) -> bool:
        if ready_to_capture[0] and actor == fork.target_actor:
            captured.append((actor, req, sys_p, usr_p, tools))
            return True
        return False

    specs = actor_specs_factory(bank)
    prog = MultiActorAgentProgram(
        backend, specs, bank=bank, call_fn=call_fn, capture_hook=_hook
    )
    order = (fork.call_a, fork.call_b) if a_first else (fork.call_b, fork.call_a)
    steps_seq = [*fork.prefix_keys, *order]
    gw = MCPGateway(backend, prog)
    try:
        for idx, k in enumerate(steps_seq):
            if idx == len(steps_seq) - 1:
                ready_to_capture[0] = True
            pmap = {c.call_key: c for c in gw.list_pending_calls()}
            if k not in pmap:
                raise RuntimeError(f"Fork replay key {k!r} not enabled")
            gw.dispatch_call(pmap[k].call_id)
        # Advance until target actor makes the tracked LLM request.
        for _ in range(backend.max_depth):
            if captured:
                break
            pending = gw.list_pending_calls()
            if not pending:
                break
            target = next((c for c in pending if c.actor == fork.target_actor), pending[0])
            gw.dispatch_call(target.call_id)
        if not captured:
            raise RuntimeError(f"Target actor {fork.target_actor!r} never invoked LLM after fork")
        _, req, sys_p, usr_p, tools = captured[0]
        return req, sys_p, usr_p, tools
    finally:
        gw.close()


def _disagreement(left: Sequence[Any], right: Sequence[Any] | None = None) -> float | None:
    pairs = combinations(left, 2) if right is None else product(left, right)
    total = diff = 0
    for a, b in pairs:
        total += 1
        diff += a != b
    return (diff / total) if total else None


def _wilson_paired_interval(left: Sequence[Any], right: Sequence[Any]) -> dict[str, Any] | None:
    pairs = list(zip(left, right))
    if not pairs:
        return None
    n = len(pairs)
    changes = sum(a != b for a, b in pairs)
    rate = changes / n
    z = 1.959963984540054
    scale = 1 + z * z / n
    center = (rate + z * z / (2 * n)) / scale
    radius = z * (rate * (1 - rate) / n + z * z / (4 * n * n)) ** 0.5 / scale
    return {
        "pairs": n,
        "discordant": changes,
        "low": max(0.0, center - radius),
        "high": min(1.0, center + radius),
    }


def run_general_live_suite(
    *,
    tasks: Sequence[
        tuple[
            str,  # task_id
            BackendAdapter,  # old_backend
            BackendAdapter,  # new_backend
            Callable[[Any], dict[str, Any]],  # actor_specs_factory
            Callable[[], Any],  # fork_discovery_program_factory
        ]
    ],
    provider: str,
    model: str,
    call_fn: LiveCallFn,
    repeats: int = 5,
    draws: int = 3,
    seed: int = 20261210,
    max_forks_per_task: int = 2,
    run_dir: Any = None,
) -> dict[str, Any]:
    """Run completely flow-agnostic RQ1–RQ3 + RQ2 paired forks + B1-T01 reuse across ANY tasks."""
    rng = random.Random(seed)
    task_reports: list[dict[str, Any]] = []

    for task_id, old_backend, new_backend, specs_factory, disc_prog_factory in tasks:
        llm_actors = {
            name for name, sp in specs_factory(None).items() if isinstance(sp, LLMActorSpec)
        }
        forks = discover_stateless_forks(
            old_backend, disc_prog_factory, target_actors=llm_actors or None
        )[:max_forks_per_task]
        fork_reports: list[dict[str, Any]] = []

        for fk in forks:
            arms: dict[tuple[bool, int], tuple[dict[str, Any], str, str, list[ToolSpec]]] = {}
            try:
                for is_rich, backend in ((False, old_backend), (True, new_backend)):
                    for order_idx, a_first in ((0, True), (1, False)):
                        arms[(is_rich, order_idx)] = capture_fork_llm_prompt(
                            backend, specs_factory, fk, a_first=a_first
                        )
            except RuntimeError:
                continue

            schedule = list(arms.keys()) * repeats
            rng.shuffle(schedule)
            buckets: dict[tuple[bool, int], list[tuple[str, Any]]] = {k: [] for k in arms}
            errors = 0
            for is_rich, order_idx in schedule:
                backend = new_backend if is_rich else old_backend
                _req, sys_p, usr_p, tools = arms[(is_rich, order_idx)]
                dec = call_fn(sys_p, usr_p, tools)
                if dec.error is not None or dec.tool_name in ("api_error", "no_tool_call"):
                    errors += 1
                    continue
                if dec.model != model or dec.provider != provider:
                    raise ValueError(f"Expected {provider}/{model}, got {dec.provider}/{dec.model}")
                raw_metas = [t for t in backend.list_tools() if t["name"] in {sp.name for sp in tools}]
                spec_obj = specs_factory(None)[fk.target_actor]
                non_sem = (
                    spec_obj.non_semantic_fields
                    if isinstance(spec_obj, LLMActorSpec)
                    else ("reason", "rationale", "explanation")
                )
                s_fields = spec_obj.set_fields if isinstance(spec_obj, LLMActorSpec) else ()
                canon = canonicalize_tool_call(
                    raw_metas,
                    dec.tool_name,
                    dec.arguments,
                    non_semantic_fields=non_sem,
                    set_fields=s_fields,
                )
                buckets[(is_rich, order_idx)].append(canon)

            d_min = _disagreement(buckets[(False, 0)], buckets[(False, 1)])
            d_rich = _disagreement(buckets[(True, 0)], buckets[(True, 1)])
            delta = (d_rich - d_min) if (d_min is not None and d_rich is not None) else None
            fork_reports.append(
                {
                    "fork": asdict(fk),
                    "d_minimal": d_min,
                    "d_rich": d_rich,
                    "delta": delta,
                    "noise_min_ab": _disagreement(buckets[(False, 0)]),
                    "noise_min_ba": _disagreement(buckets[(False, 1)]),
                    "noise_rich_ab": _disagreement(buckets[(True, 0)]),
                    "noise_rich_ba": _disagreement(buckets[(True, 1)]),
                    "wilson_min": _wilson_paired_interval(buckets[(False, 0)], buckets[(False, 1)]),
                    "wilson_rich": _wilson_paired_interval(buckets[(True, 0)], buckets[(True, 1)]),
                    "errors_excluded": errors,
                }
            )

        # Frozen policy draws across full workflows (exhaustive + sleep DPOR + source DPOR + B1-T01 reuse)
        draw_rows: list[dict[str, Any]] = []
        for draw in range(draws):
            old_bank_path = (
                (run_dir / f"bank_{provider}_{task_id}_old_{draw}.json") if run_dir is not None else None
            )
            new_bank_path = (
                (run_dir / f"bank_{provider}_{task_id}_new_{draw}.json") if run_dir is not None else None
            )
            old_bank = LazyDecisionBank(old_bank_path, provider=provider, model=model, draw=draw)
            new_bank = LazyDecisionBank(new_bank_path, provider=provider, model=model, draw=draw)

            old_prog = MultiActorAgentProgram(
                old_backend, specs_factory(old_bank), bank=old_bank, call_fn=call_fn
            )
            new_prog = MultiActorAgentProgram(
                new_backend, specs_factory(new_bank), bank=new_bank, call_fn=call_fn
            )

            old_exh = explore_real_system(old_backend, old_prog, use_dpor=False)
            old_dpor = explore_real_system(old_backend, old_prog, use_dpor=True, record_recipes=True)
            if old_dpor.signatures != old_exh.signatures:
                raise AssertionError(f"{task_id} old draw={draw}: DPOR mismatch vs exhaustive")

            new_exh = explore_real_system(new_backend, new_prog, use_dpor=False)
            new_dpor = explore_real_system(new_backend, new_prog, use_dpor=True)
            new_src = explore_real_system(
                new_backend, new_prog, use_dpor=True, experimental_source=True
            )
            if new_dpor.signatures != new_exh.signatures or new_src.signatures != new_exh.signatures:
                raise AssertionError(f"{task_id} new draw={draw}: DPOR/Source mismatch vs exhaustive")

            recovered, inapp = replay_actor_recipes(
                new_backend, new_prog, old_dpor.actor_recipes
            )
            missed = new_exh.signatures - recovered
            draw_rows.append(
                {
                    "draw": draw,
                    "b0_count": len(old_exh.signatures),
                    "b1_count": len(new_exh.signatures),
                    "old_exh_schedules": old_exh.schedules_explored,
                    "old_dpor_schedules": old_dpor.schedules_explored,
                    "new_exh_schedules": new_exh.schedules_explored,
                    "new_dpor_schedules": new_dpor.schedules_explored,
                    "new_source_schedules": new_src.schedules_explored,
                    "reuse_inapplicable": inapp,
                    "reuse_missed": [asdict(s) for s in sorted(missed)],
                    "reuse_recall": (
                        len(new_exh.signatures & recovered) / len(new_exh.signatures)
                        if new_exh.signatures
                        else None
                    ),
                }
            )

        task_deltas = [f["delta"] for f in fork_reports if f["delta"] is not None]
        task_reports.append(
            {
                "task_id": task_id,
                "forks": fork_reports,
                "task_mean_delta": mean(task_deltas) if task_deltas else None,
                "draws": draw_rows,
            }
        )

    valid_task_deltas = [t["task_mean_delta"] for t in task_reports if t["task_mean_delta"] is not None]
    perm = None
    if valid_task_deltas:
        obs_mean = mean(valid_task_deltas)
        null = [
            mean(s * d for s, d in zip(signs, valid_task_deltas))
            for signs in product((-1, 1), repeat=len(valid_task_deltas))
        ]
        perm = {
            "n_tasks": len(valid_task_deltas),
            "mean_delta": obs_mean,
            "p_two_sided": sum(abs(x) >= abs(obs_mean) for x in null) / len(null),
        }

    return {
        "provider": provider,
        "model": model,
        "tasks": task_reports,
        "task_permutation": perm,
    }
