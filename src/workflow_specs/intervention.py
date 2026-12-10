"""Schema-driven causal interventions (RFC-6901 mutators, confounder diffing, canonicalization & reuse)."""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
import json
import re
from typing import Any, Callable


def _canonical_bytes(payload: Any) -> bytes:
    return json.dumps(payload, allow_nan=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


# ---------------------------------------------------------------------------
# Legacy M10 tree-visitor preserved intact
# ---------------------------------------------------------------------------


def remove_treatment(request, schema, original, fields):
    clean = deepcopy(request)
    count = 0

    def visit(value, spec):
        nonlocal count
        if spec.get("x-intervention-receipt"):
            if value != original:
                raise ValueError("Receipt at declared delivery differs from the recorded tool result")
            for key in fields:
                if key not in value:
                    raise ValueError(f"Missing treatment field {key}")
                del value[key]
            count += 1
        elif isinstance(value, dict):
            for key, child in spec.get("properties", {}).items():
                if key in value:
                    visit(value[key], child)
        elif isinstance(value, list):
            positional = spec.get("prefixItems", ())
            for index, item in enumerate(value):
                visit(item, positional[index] if index < len(positional) else spec.get("items", {}))

    visit(clean, schema)
    if not count:
        raise ValueError("No receipt at a declared delivery")
    return clean, count


PILOT_REQUEST_SCHEMA = {
    "properties": {
        "memory": {"properties": {"last_receipt": {"x-intervention-receipt": True}}},
        "delivered": {"prefixItems": [{"x-intervention-receipt": True}]},
    }
}


# ---------------------------------------------------------------------------
# Generalized RFC-6901 JSON Pointer Causal Intervention & Confounder Diff
# ---------------------------------------------------------------------------


def _parse_pointer(pointer: str) -> list[str]:
    if pointer in ("", "/"):
        return []
    if not pointer.startswith("/"):
        raise ValueError(f"RFC-6901 pointer must start with '/': {pointer!r}")
    return [part.replace("~1", "/").replace("~0", "~") for part in pointer[1:].split("/")]


def resolve_pointer(doc: Any, pointer: str) -> Any:
    cur = doc
    for tok in _parse_pointer(pointer):
        if isinstance(cur, list):
            cur = cur[int(tok)]
        else:
            cur = cur[tok]
    return cur


def set_pointer(doc: Any, pointer: str, value: Any) -> Any:
    out = deepcopy(doc)
    parts = _parse_pointer(pointer)
    if not parts:
        return deepcopy(value)
    cur = out
    for idx, tok in enumerate(parts[:-1]):
        if isinstance(cur, list):
            cur = cur[int(tok)]
        elif tok not in cur or cur[tok] is None:
            nxt_tok = parts[idx + 1]
            cur[tok] = [] if nxt_tok.isdigit() else {}
            cur = cur[tok]
        else:
            cur = cur[tok]
    last = parts[-1]
    if isinstance(cur, list):
        cur[int(last)] = deepcopy(value)
    else:
        cur[last] = deepcopy(value)
    return out


def delete_pointer(doc: Any, pointer: str) -> Any:
    out = deepcopy(doc)
    parts = _parse_pointer(pointer)
    if not parts:
        raise ValueError("Cannot delete root document")
    cur = out
    for tok in parts[:-1]:
        cur = cur[int(tok)] if isinstance(cur, list) else cur[tok]
    last = parts[-1]
    if isinstance(cur, list):
        del cur[int(last)]
    elif last in cur:
        del cur[last]
    return out


@dataclass(frozen=True)
class FieldMutationSpec:
    """Declarative specification of a single counterfactual reply-field intervention."""

    target_actor: str
    target_action: str
    json_pointer: str
    field_name: str
    value_extractor: Callable[[Any], Any] | None = None
    delivery_sinks: tuple[str, ...] = ()


class ReplyContractMutator:
    """Construct minimal, rich, byte-identical, length-matched padding, or schema-only arms."""

    ARMS = ("minimal", "rich", "byte_identical", "length_matched_padding", "schema_only")

    def __init__(self, spec: FieldMutationSpec) -> None:
        self.spec = spec

    @staticmethod
    def _find_padding_for_delta(minimal_doc: dict[str, Any], rich_doc: dict[str, Any]) -> dict[str, Any]:
        target_len = len(_canonical_bytes(rich_doc))
        min_len = len(_canonical_bytes(minimal_doc))
        delta = target_len - min_len
        if delta <= 0:
            raise ValueError(f"Rich payload ({target_len} B) must be strictly larger than minimal ({min_len} B)")
        # Try `"__pad": "0" * k` when delta allows >= 11 bytes (,"__pad":"")
        for key in ("__pad", "__m", "__p"):
            if key in minimal_doc or key in rich_doc:
                continue
            base_probe = {**minimal_doc, key: ""}
            overhead = len(_canonical_bytes(base_probe)) - min_len
            fill = delta - overhead
            if fill >= 0:
                candidate = {**minimal_doc, key: "0" * fill}
                if len(_canonical_bytes(candidate)) == target_len:
                    return candidate
        # Exact fallback for tiny deltas (e.g. 5..10 bytes): single empty/int member of exact key width
        for val in (0, ""):
            empty_probe = {**minimal_doc, "": val}
            empty_over = len(_canonical_bytes(empty_probe)) - min_len
            key_len = delta - empty_over
            if key_len >= 1:
                pad_key = ("_" * key_len)
                if pad_key not in minimal_doc and pad_key not in rich_doc:
                    candidate = {**minimal_doc, pad_key: val}
                    if len(_canonical_bytes(candidate)) == target_len:
                        return candidate
        raise ValueError(f"Unable to construct exact {target_len}-byte length-matched padding from {min_len} B")

    def apply_reply(self, base_reply: dict[str, Any], *, arm: str, world_context: Any = None) -> dict[str, Any]:
        if arm not in self.ARMS:
            raise ValueError(f"Unsupported arm {arm!r}")
        if arm in ("minimal", "byte_identical", "schema_only"):
            return delete_pointer(base_reply, self.spec.json_pointer)
        val = (
            self.spec.value_extractor(world_context)
            if self.spec.value_extractor is not None
            else resolve_pointer(base_reply, self.spec.json_pointer)
        )
        rich_doc = set_pointer(delete_pointer(base_reply, self.spec.json_pointer), self.spec.json_pointer, val)
        if arm == "rich":
            return rich_doc
        # length_matched_padding: find parent container of json_pointer so byte length matches identically
        min_doc = delete_pointer(base_reply, self.spec.json_pointer)
        parts = _parse_pointer(self.spec.json_pointer)
        if len(parts) <= 1:
            return self._find_padding_for_delta(min_doc, rich_doc)
        parent_ptr = "/" + "/".join(parts[:-1])
        padded_parent = self._find_padding_for_delta(
            resolve_pointer(min_doc, parent_ptr),
            resolve_pointer(rich_doc, parent_ptr),
        )
        return set_pointer(min_doc, parent_ptr, padded_parent)

    def apply_schema(self, request_payload: dict[str, Any], *, arm: str) -> dict[str, Any]:
        req = deepcopy(request_payload)
        if arm == "schema_only":
            for tool in req.get("tool_schemas", ()):
                if tool.get("name") == self.spec.target_action:
                    ret = dict(tool.get("return_schema", {}))
                    ret["x-schema-only-hint"] = f"field:{self.spec.field_name}"
                    tool["return_schema"] = ret
        return req


def verify_structural_equivalence(
    baseline: Any,
    treatment: Any,
    *,
    allowed_pointers: tuple[str, ...] = (),
) -> tuple[bool, tuple[str, ...]]:
    """Verify baseline and treatment JSON structures match everywhere outside `allowed_pointers`."""
    diffs: list[str] = []

    def _is_allowed(ptr: str) -> bool:
        for ap in allowed_pointers:
            norm = ap.rstrip("/")
            if ptr == norm or ptr.startswith(norm + "/"):
                return True
        return False

    def _walk(a: Any, b: Any, ptr: str) -> None:
        if type(a) is not type(b):
            diffs.append(ptr or "/")
            return
        if isinstance(a, dict):
            all_keys = sorted(set(a) | set(b))
            for k in all_keys:
                esc = str(k).replace("~", "~0").replace("/", "~1")
                child_ptr = f"{ptr}/{esc}"
                if k not in a or k not in b:
                    diffs.append(child_ptr)
                else:
                    _walk(a[k], b[k], child_ptr)
        elif isinstance(a, list):
            if len(a) != len(b):
                diffs.append(ptr or "/")
                return
            for i, (va, vb) in enumerate(zip(a, b, strict=True)):
                _walk(va, vb, f"{ptr}/{i}")
        elif a != b:
            diffs.append(ptr or "/")

    _walk(baseline, treatment, "")
    unexpected = tuple(p for p in diffs if not _is_allowed(p))
    return (not unexpected), unexpected


# ---------------------------------------------------------------------------
# Schema-Driven Tool-Call Canonicalization (`D_action` vs `D_prose`)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class CanonicalToolDecision:
    kind: str  # "tool_call" | "stop" | "failure" | "no_op"
    semantic_id: tuple[str, Any]
    prose: tuple[tuple[str, str], ...]


_DEFAULT_ALIASES = {
    "request_review": "request_validation",
    "stop": "stop",
    "finish": "no_op",
    "dedup_no_op": "no_op",
}
_FAILURE_SET = {"timeout", "infeasible_continuation", "open_frontier", "deadlock", "malformed_model_output"}
_EPHEMERAL_KEYS = {"call_id", "timestamp", "ts", "nonce", "request_id"}
_PROSE_KEYS = {"rationale", "reason", "explanation", "notes"}


def canonicalize_tool_call(
    decision: str | dict[str, Any] | None,
    *,
    aliases: dict[str, str] | None = None,
    unordered_set_fields: tuple[str, ...] = ("targets", "observed_zones", "paths"),
    ephemeral_fields: tuple[str, ...] = tuple(_EPHEMERAL_KEYS),
    prose_fields: tuple[str, ...] = tuple(_PROSE_KEYS),
) -> CanonicalToolDecision:
    """Normalize tool calls/decisions separating semantic actions from non-semantic prose."""
    alias_map = {**_DEFAULT_ALIASES, **(aliases or {})}
    if decision is None:
        return CanonicalToolDecision("none", ("none", ""), ())

    if isinstance(decision, dict):
        if decision.get("stop"):
            return CanonicalToolDecision("stop", ("stop", ""), ())
        raw_name = str(decision.get("name") or decision.get("action") or "unknown")
        if raw_name in _FAILURE_SET:
            return CanonicalToolDecision("failure", ("failure", raw_name), ())
        name = alias_map.get(raw_name, raw_name)
        if name == "stop":
            return CanonicalToolDecision("stop", ("stop", ""), ())
        if name == "no_op":
            return CanonicalToolDecision("no_op", ("no_op", ""), ())
        args = dict(decision.get("arguments", {}))
        prose_items: list[tuple[str, str]] = []
        canon_args: list[tuple[str, Any]] = []
        for k in sorted(args):
            if k in ephemeral_fields:
                continue
            v = args[k]
            if k in prose_fields:
                prose_items.append((k, str(v)))
                continue
            if k in unordered_set_fields and isinstance(v, (list, tuple, set, frozenset)):
                v = tuple(sorted(set(str(x) for x in v)))
            elif isinstance(v, list):
                v = tuple(v)
            canon_args.append((k, v))
        return CanonicalToolDecision("tool_call", (name, tuple(canon_args)), tuple(prose_items))

    # Backward-compatible normalized string labels (M12/M14 format)
    raw = str(decision)
    if raw in _FAILURE_SET:
        return CanonicalToolDecision("failure", ("failure", raw), ())
    if raw in ("finish", "no_op", "dedup_no_op"):
        return CanonicalToolDecision("no_op", ("no_op", ""), ())
    if raw == "stop":
        return CanonicalToolDecision("stop", ("stop", ""), ())
    if raw.startswith("publish:"):
        payload = raw.split(":", 1)[1].strip()
        if payload.startswith("(") and payload.endswith(")"):
            items = [p.strip().strip("'\"") for p in payload[1:-1].split(",") if p.strip().strip("'\"")]
            return CanonicalToolDecision("tool_call", ("publish", tuple(sorted(set(items)))), ())
        if payload == "default_west_a_east_c":
            return CanonicalToolDecision("tool_call", ("publish", ("east-c", "west-a")), ())
        return CanonicalToolDecision("tool_call", ("publish", (payload,)), ())
    if raw.startswith(("request_validation:", "request_review:")):
        target = raw.split(":", 1)[1].strip()
        return CanonicalToolDecision("tool_call", ("request_validation", target), ())
    for prefix in ("approve:", "release_once:", "duplicate_release:"):
        if raw.startswith(prefix):
            return CanonicalToolDecision("tool_call", (prefix[:-1], raw.split(":", 1)[1].strip()), ())
    cleaned = re.sub(r"@nonce_\d+|@ts_\d+", "", raw)
    return CanonicalToolDecision("tool_call", (alias_map.get(cleaned, cleaned), ""), ())


# ---------------------------------------------------------------------------
# Generalized Non-Peeking ScheduleRecipe for StagedWorkflow & MatchedWorkflow
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class TurnChoice:
    actor: str
    old_action_hint: str


@dataclass(frozen=True)
class ScheduleRecipe:
    """Actor turn schedule extracted from v0 DPOR without leaking v1 failure labels."""

    turns: tuple[TurnChoice, ...]


def replay_schedule_recipe(
    workflow: Any,
    recipe: ScheduleRecipe,
    *,
    strict_unique_suffix: bool = False,
) -> tuple[frozenset[Any], bool, str, bool]:
    """Replay `recipe` against any reactive `MatchedWorkflow` or 4-stage `StagedWorkflow`."""
    state = workflow.initial_state()
    viols: set[Any] = set()
    shifted = False
    is_staged = hasattr(workflow, "request") and hasattr(workflow, "policies")
    trace: list[tuple[str, str]] = []
    step_fn = workflow.step_with_footprint if hasattr(workflow, "step_with_footprint") else None

    for turn in recipe.turns:
        enabled = workflow.enabled_actions(state)
        if not enabled:
            return frozenset(viols), False, "inapplicable_recipe", shifted
        matching = [act for a, act in enabled if a == turn.actor]
        if not matching:
            return frozenset(viols), False, "inapplicable_recipe", shifted
        if turn.old_action_hint in matching:
            chosen = turn.old_action_hint
        elif len(matching) == 1:
            chosen = matching[0]
            shifted = True
        else:
            return frozenset(viols), False, "inapplicable_recipe", shifted
        if step_fn is not None:
            state, _obs, new_v, _fp = step_fn(state, turn.actor, chosen)
        else:
            state, _obs, new_v = workflow.step(state, turn.actor, chosen)
        viols.update(new_v)
        trace.append((turn.actor, chosen))

    # For StagedWorkflow where an agent may now choose additional/shifted follow-up tool batches,
    # complete uniquely determined continuations cleanly if requested.
    if strict_unique_suffix and hasattr(workflow, "max_depth"):
        for _ in range(max(0, workflow.max_depth - len(trace))):
            enabled = workflow.enabled_actions(state)
            if not enabled:
                break
            if len(enabled) != 1:
                return frozenset(viols), False, "ambiguous_post_recipe_suffix", shifted
            a, act = enabled[0]
            if step_fn is not None:
                state, _obs, new_v, _fp = step_fn(state, a, act)
            else:
                state, _obs, new_v = workflow.step(state, a, act)
            viols.update(new_v)
            trace.append((a, act))
            shifted = True

    done = not workflow.enabled_actions(state) or len(trace) >= getattr(workflow, "max_depth", len(trace))
    if not done:
        return frozenset(viols), False, "unfinished_recipe", shifted
    if shifted:
        cat = "new_branch_exposure" if viols else "harmless_decision_shift"
    else:
        cat = "same_action_violation" if viols else "unchanged_safe"
    return frozenset(viols), True, cat, shifted


def evaluate_staged_reuse(old_wf: Any, new_wf: Any, *, actor_priorities: tuple[tuple[str, ...], ...] | None = None) -> dict[str, Any]:
    """Compare single-policy DPOR `B1 - T01` reuse across static tie-break permutations on StagedWorkflow."""
    from itertools import permutations
    from dpor_explorer.explorer import ExplorerMode, explore_workflow
    from dpor_explorer.derived import reachable_signatures

    b0_sigs, _, _, _ = reachable_signatures(old_wf)
    b1_sigs, _, _, _ = reachable_signatures(new_wf)
    actors = sorted(old_wf.configs) if hasattr(old_wf, "configs") else sorted({a for a, _ in old_wf.enabled_actions(old_wf.initial_state())})
    perms = actor_priorities or tuple(permutations(actors))[:24]
    sweeps = []
    for prio in perms:
        old_sum = explore_workflow(old_wf, ExplorerMode.FIELD_RW_DPOR, actor_priority=prio, record_recipes=True)
        recovered: set[Any] = set()
        cats: dict[str, int] = {}
        all_applicable = True
        for raw_seq in old_sum.recipes:
            rec = ScheduleRecipe(turns=tuple(TurnChoice(a, act) for a, act in raw_seq))
            viols, ok, cat, _shifted = replay_schedule_recipe(new_wf, rec, strict_unique_suffix=True)
            all_applicable = all_applicable and ok
            cats[cat] = cats.get(cat, 0) + 1
            recovered.update(viols)
        sweeps.append({
            "priority": prio,
            "old_schedules": old_sum.schedules_explored,
            "applicable": all_applicable,
            "recovered": len(recovered & b1_sigs),
            "missed": len(b1_sigs - recovered),
            "categories": cats,
        })
    fresh_new = explore_workflow(new_wf, ExplorerMode.FIELD_RW_DPOR)
    return {
        "b0_count": len(b0_sigs),
        "b1_count": len(b1_sigs),
        "b1_minus_b0": len(b1_sigs - b0_sigs),
        "fresh_new_schedules": fresh_new.schedules_explored,
        "fresh_new_missed": len(b1_sigs - fresh_new.signatures),
        "sweeps": sweeps,
    }
