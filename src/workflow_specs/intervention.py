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
        if isinstance(cur, list):
            if not tok.isdigit() or not (0 <= int(tok) < len(cur)):
                return out
            cur = cur[int(tok)]
        elif isinstance(cur, dict) and tok in cur:
            cur = cur[tok]
        else:
            return out
        if not isinstance(cur, (dict, list)):
            return out
    last = parts[-1]
    if isinstance(cur, list):
        if last.isdigit() and 0 <= int(last) < len(cur):
            del cur[int(last)]
    elif isinstance(cur, dict) and last in cur:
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
    # Reads the true value from the committed world, separately from `value_extractor`.
    # It must raise when the state is missing, never fall back to a default.
    authority: Callable[[dict[str, Any]], Any] | None = None


class ReplyContractMutator:
    """Construct minimal, rich, byte_identical, length-matched padding, schema-only, or name-only arms."""

    ARMS = ("minimal", "rich", "byte_identical", "length_matched_padding", "schema_only", "name_only")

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
        parts = _parse_pointer(self.spec.json_pointer)
        if len(parts) > 1:
            parent_ptr = "/" + "/".join(parts[:-1])
            try:
                parent_val = resolve_pointer(base_reply, parent_ptr)
            except (KeyError, IndexError, TypeError):
                parent_val = None
            if not isinstance(parent_val, (dict, list)):
                return deepcopy(base_reply)
        if arm in ("minimal", "byte_identical", "schema_only"):
            return delete_pointer(base_reply, self.spec.json_pointer)
        if arm == "name_only":
            min_doc = delete_pointer(base_reply, self.spec.json_pointer)
            return set_pointer(min_doc, self.spec.json_pointer, None)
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
                    props = dict(ret.get("properties", {}))
                    props.setdefault(
                        self.spec.field_name,
                        {"type": ["integer", "string", "array", "object", "boolean", "null"]},
                    )
                    ret["properties"] = props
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


def evaluate_staged_reuse(
    old_wf: Any,
    new_wf: Any,
    *,
    actor_priorities: tuple[tuple[str, ...], ...] | None = None,
    mode_name: str = "field_rw_dpor",
    changed_actors: tuple[str, ...] = (),
    changed_actions: tuple[str, ...] = (),
    random_seeds: int = 64,
) -> dict[str, Any]:
    """Compare `B1 - T01` reuse across tie-breaks with impacted-schedule replay and random walks."""
    from itertools import permutations
    from statistics import median
    import random
    import time
    from dpor_explorer.explorer import ExplorerMode, explore_workflow
    from dpor_explorer.derived import reachable_signatures

    mode = ExplorerMode(mode_name)
    b0_sigs, _, _, _ = reachable_signatures(old_wf)
    b1_sigs, _, _, _ = reachable_signatures(new_wf)
    b0_labels = sorted(f"{s.workflow}:{s.invariant}:{s.role}:{s.detail}" for s in b0_sigs)
    b1_labels = sorted(f"{s.workflow}:{s.invariant}:{s.role}:{s.detail}" for s in b1_sigs)
    b1_minus_b0_labels = sorted(set(b1_labels) - set(b0_labels))

    actors = sorted(old_wf.configs) if hasattr(old_wf, "configs") else sorted({a for a, _ in old_wf.enabled_actions(old_wf.initial_state())})
    perms = actor_priorities or tuple(permutations(actors))[:24]
    sweeps: list[dict[str, Any]] = []
    for prio in perms:
        old_sum = explore_workflow(old_wf, mode, actor_priority=prio, record_recipes=True)
        if old_sum.signatures != b0_sigs:
            raise AssertionError(f"Old DPOR lost signature on {old_wf.name} under priority {prio}")
        recovered: set[Any] = set()
        cats: dict[str, int] = {}
        all_applicable = True
        replay_calls = 0
        t_rep0 = time.perf_counter()
        for raw_seq in old_sum.recipes:
            rec = ScheduleRecipe(turns=tuple(TurnChoice(a, act) for a, act in raw_seq))
            viols, ok, cat, _shifted = replay_schedule_recipe(new_wf, rec, strict_unique_suffix=True)
            replay_calls += len(raw_seq)
            all_applicable = all_applicable and ok
            cats[cat] = cats.get(cat, 0) + 1
            recovered.update(viols)
        replay_ms = (time.perf_counter() - t_rep0) * 1000.0
        missed_set = b1_sigs - recovered
        sweeps.append({
            "priority": prio,
            "old_schedules": old_sum.schedules_explored,
            "old_tool_calls": old_sum.tool_calls,
            "replay_calls": replay_calls,
            "replay_ms": round(replay_ms, 4),
            "applicable": all_applicable,
            "recovered": len(recovered & b1_sigs),
            "missed": len(missed_set),
            "recall_ratio": "N/A" if not b1_sigs else f"{len(recovered & b1_sigs)}/{len(b1_sigs)}",
            "b1_minus_t01": sorted(f"{s.workflow}:{s.invariant}:{s.role}:{s.detail}" for s in missed_set),
            "categories": cats,
        })

    # Impacted-schedule replay: rerun the stored schedules that touch a changed actor or action,
    # under the first tie-break only. This is NOT the published RECONTEST algorithm, which
    # searches the new version for interleavings that contain an impacted access. It can never
    # find more than plain reuse does under the same tie-break (`sweeps[0]`).
    default_old = explore_workflow(old_wf, mode, actor_priority=perms[0], record_recipes=True)
    c_actors = set(changed_actors)
    c_actions = set(changed_actions)
    selected_recipes = [
        raw_seq
        for raw_seq in default_old.recipes
        if (not c_actors and not c_actions)
        or any((a in c_actors) or (act in c_actions) for a, act in raw_seq)
    ]
    impacted_recovered: set[Any] = set()
    impacted_calls = 0
    impacted_applicable = True
    t_rec0 = time.perf_counter()
    for raw_seq in selected_recipes:
        rec = ScheduleRecipe(turns=tuple(TurnChoice(a, act) for a, act in raw_seq))
        viols, ok, _cat, _shifted = replay_schedule_recipe(new_wf, rec, strict_unique_suffix=True)
        impacted_calls += len(raw_seq)
        impacted_applicable = impacted_applicable and ok
        impacted_recovered.update(viols)
    impacted_ms = (time.perf_counter() - t_rec0) * 1000.0

    # Online random-walk baseline (uniform over enabled actions, not over schedules) matched to `max(old_schedules)` across `random_seeds` seeds.
    matched_budget = max((int(s["old_schedules"]) for s in sweeps), default=1)
    step_fn = new_wf.step_with_footprint if hasattr(new_wf, "step_with_footprint") else None
    max_steps = getattr(new_wf, "max_depth", 16)
    rng_misses = 0
    for seed in range(random_seeds):
        rng = random.Random(seed)
        cov: set[Any] = set()
        for _ in range(matched_budget):
            st = new_wf.initial_state()
            for _ in range(max_steps):
                en = sorted(new_wf.enabled_actions(st))
                if not en:
                    break
                act_pair = rng.choice(en)
                if step_fn is not None:
                    st, _o, nv, _fp = step_fn(st, *act_pair)
                else:
                    st, _o, nv = new_wf.step(st, *act_pair)
                cov.update(nv)
        if b1_sigs - cov:
            rng_misses += 1

    fresh_new = explore_workflow(new_wf, mode)
    missed_counts = [int(s["missed"]) for s in sweeps]
    return {
        "b0_count": len(b0_sigs),
        "b1_count": len(b1_sigs),
        "b1_minus_b0": len(b1_sigs - b0_sigs),
        "b0_signatures": b0_labels,
        "b1_signatures": b1_labels,
        "b1_minus_b0_signatures": b1_minus_b0_labels,
        "fresh_new_schedules": fresh_new.schedules_explored,
        "fresh_new_tool_calls": fresh_new.tool_calls,
        "fresh_new_elapsed_ms": round(fresh_new.elapsed_ms, 4),
        "fresh_new_missed": len(b1_sigs - fresh_new.signatures),
        "best_missed": min(missed_counts) if missed_counts else 0,
        "worst_missed": max(missed_counts) if missed_counts else 0,
        "median_missed": float(median(missed_counts)) if missed_counts else 0.0,
        "inapplicable_sweeps": sum(1 for s in sweeps if not s["applicable"]),
        "impacted_replay_schedules": len(selected_recipes),
        "impacted_replay_applicable": impacted_applicable,
        "impacted_replay_recovered": len(impacted_recovered & b1_sigs),
        "impacted_replay_missed": len(b1_sigs - impacted_recovered),
        "impacted_replay_calls": impacted_calls,
        "impacted_replay_ms": round(impacted_ms, 4),
        "random_budget_schedules": matched_budget,
        "random_seeds": random_seeds,
        "random_misses": rng_misses,
        "random_miss_rate": rng_misses / float(max(1, random_seeds)),
        "sweeps": sweeps,
    }


@dataclass(frozen=True)
class TruthfulnessCheck:
    """Verified intervention provenance linking RFC-6901 pointer, backend value, and structural parity."""

    arm: str
    changed_pointer: str
    expected_value: Any
    observed_value: Any
    truthful: bool
    structural_ok: bool
    unexpected_diffs: tuple[str, ...]
    byte_len_baseline: int
    byte_len_arm: int


def verify_truthful_intervention(
    mutator: ReplyContractMutator,
    *,
    arm: str,
    base_reply: dict[str, Any],
    world_context: Any,
    request_baseline: dict[str, Any] | None = None,
    request_arm: dict[str, Any] | None = None,
) -> TruthfulnessCheck:
    """Validate reply truthfulness against `world_context` and structural confounder freedom."""
    min_reply = mutator.apply_reply(base_reply, arm="minimal", world_context=world_context)
    arm_reply = mutator.apply_reply(base_reply, arm=arm, world_context=world_context)
    rich_reply = mutator.apply_reply(base_reply, arm="rich", world_context=world_context)

    expected = (
        mutator.spec.value_extractor(world_context)
        if mutator.spec.value_extractor is not None
        else resolve_pointer(base_reply, mutator.spec.json_pointer)
    )
    if arm in ("minimal", "byte_identical", "schema_only", "length_matched_padding"):
        try:
            obs_val = resolve_pointer(arm_reply, mutator.spec.json_pointer)
            has_target = True
        except (KeyError, IndexError, TypeError):
            obs_val = None
            has_target = False
        if arm == "length_matched_padding":
            truthful = (not has_target) and (
                len(_canonical_bytes(arm_reply)) == len(_canonical_bytes(rich_reply))
            ) and (arm_reply != rich_reply)
        else:
            truthful = (not has_target) and (_canonical_bytes(arm_reply) == _canonical_bytes(min_reply))
    elif arm == "name_only":
        obs_val = resolve_pointer(arm_reply, mutator.spec.json_pointer)
        truthful = obs_val is None
    else:
        obs_val = resolve_pointer(arm_reply, mutator.spec.json_pointer)
        truthful = obs_val == expected

    structural_ok = True
    unexpected: tuple[str, ...] = ()
    if request_baseline is not None and request_arm is not None:
        allowed = tuple(mutator.spec.delivery_sinks)
        if arm == "schema_only":
            allowed = allowed + ("/tool_schemas",)
        structural_ok, unexpected = verify_structural_equivalence(
            request_baseline,
            request_arm,
            allowed_pointers=allowed,
        )

    return TruthfulnessCheck(
        arm=arm,
        changed_pointer=mutator.spec.json_pointer,
        expected_value=expected,
        observed_value=obs_val,
        truthful=truthful,
        structural_ok=structural_ok,
        unexpected_diffs=unexpected,
        byte_len_baseline=len(_canonical_bytes(min_reply)),
        byte_len_arm=len(_canonical_bytes(arm_reply)),
    )


@dataclass(frozen=True)
class ObservationFunnelSummary:
    """Five-stage observation-effect funnel + 2x2 action/outcome cross-tabulation (`docs/plan.md` §7)."""

    family: str
    arm: str
    changed_pointer: str
    prefixes_scanned: int
    excluded_single_order: int
    excluded_not_mutual_or_barrier: int
    legal_forks: int
    equal_post_effect_state_forks: int
    changed_recipient_input_forks: int
    changed_next_action_forks: int
    prose_only_diverged_forks: int
    changed_violation_set_forks: int
    cross_tab_2x2: dict[str, int]
    harmless_decision_shifts: int
    action_invariant_bugs: int
    bystander_structural_checks_passed: bool
    truthful_checks_passed: bool
    length_matched_byte_equal: bool | None = None


@dataclass(frozen=True)
class OperationalUtilitySummary:
    """Task utility & review-cost accounting across complete executions (`docs/plan.md` §4 & §7)."""

    family: str
    arm: str
    total_schedules: int
    task_completions: int
    stale_publications_accepted: int
    fresh_completions: int
    required_reviews: int
    unnecessary_reviews: int  # measured only for healthy worlds; 0 elsewhere by construction
    mean_tool_calls: float
    utility_mode: str = "exact_exhaustive"


def cross_tabulate_fork(d_action: int, d_outcome: int) -> str:
    if d_action and d_outcome:
        return "diff_action_diff_outcome"
    if d_action and not d_outcome:
        return "diff_action_same_outcome"
    if (not d_action) and d_outcome:
        return "same_action_diff_outcome"
    return "same_action_same_outcome"


def _step_state(wf: Any, state: Any, actor: str, action: str) -> tuple[Any, Any, tuple[Any, ...]]:
    if hasattr(wf, "step_with_footprint"):
        nxt, obs, viols, _fp = wf.step_with_footprint(state, actor, action)
        return nxt, obs, viols
    return wf.step(state, actor, action)


def _complete_actor_turn_and_capture_request(
    wf: Any,
    start_state: Any,
    target_actor: str,
    *,
    max_steps: int = 32,
) -> tuple[Any, dict[str, Any] | None, dict[str, dict[str, Any]], list[dict[str, Any]], set[Any]]:
    """Advance deterministically until `target_actor` runs `AgentDecide`, capturing target & bystander requests."""
    state = start_state
    target_req: dict[str, Any] | None = None
    bystander_reqs: dict[str, dict[str, Any]] = {}
    chosen_calls: list[dict[str, Any]] = []
    viols: set[Any] = set()
    is_staged = hasattr(wf, "request") and hasattr(wf, "policies")

    for _ in range(max_steps):
        en = wf.enabled_actions(state)
        if not en:
            break
        pending_non_decide = [
            (a, act) for a, act in en if act != "AgentDecide" and not (a == target_actor and target_req is not None)
        ]
        if pending_non_decide:
            a, act = sorted(pending_non_decide)[0]
        else:
            target_decide = [(a, act) for a, act in en if a == target_actor and act == "AgentDecide"]
            if target_decide and target_req is None:
                a, act = target_decide[0]
            else:
                other_decide = sorted((a, act) for a, act in en if act == "AgentDecide" and a != target_actor)
                a, act = other_decide[0] if other_decide else sorted(en)[0]

        if is_staged and act == "AgentDecide":
            lane = json.loads(state)["actors"][a]
            req = wf.request(a, lane)
            if a == target_actor and target_req is None:
                target_req = req
                nxt, obs, nv = _step_state(wf, state, a, act)
                viols.update(nv)
                if isinstance(obs, list):
                    chosen_calls = list(obs)
                state = nxt
                break
            elif a != target_actor and a not in bystander_reqs:
                bystander_reqs[a] = req

        nxt, _obs, nv = _step_state(wf, state, a, act)
        viols.update(nv)
        state = nxt

    return state, target_req, bystander_reqs, chosen_calls, viols


def _finish_branch(wf: Any, state: Any, initial_viols: set[Any], *, max_steps: int = 32) -> tuple[frozenset[Any], dict[str, Any]]:
    viols = set(initial_viols)
    for _ in range(max_steps):
        en = wf.enabled_actions(state)
        if not en:
            break
        a, act = sorted(en)[0]
        state, _obs, nv = _step_state(wf, state, a, act)
        viols.update(nv)
    world = json.loads(state)["world"] if isinstance(state, bytes) else {}
    return frozenset(viols), world


def _bounded_schedule_collect(wf: Any, *, max_schedules: int = 1024) -> tuple[bool, list[tuple[list[tuple[str, str, Any]], tuple[Any, ...], bool]]]:
    """Collect complete exhaustive schedules up to `max_schedules`; returns `(exact_complete, records)`."""
    from exhaustive_ref.engine import TerminalReason
    depth_bound = getattr(wf, "max_depth", 24)
    records: list[tuple[list[tuple[str, str, Any]], tuple[Any, ...], bool]] = []
    truncated = False

    def _dfs(st: Any, trace: list[tuple[str, str, Any]], viols: list[Any]) -> None:
        nonlocal truncated
        if len(records) >= max_schedules:
            truncated = True
            return
        en = wf.enabled_actions(st)
        if not en or len(trace) >= depth_bound:
            completed = (not en) and (not getattr(wf, "has_unfinished_work", lambda _s: False)(st))
            records.append((list(trace), tuple(viols), completed))
            return
        for a, act in sorted(en):
            if len(records) >= max_schedules:
                truncated = True
                return
            nxt, obs, nv = _step_state(wf, st, a, act)
            _dfs(nxt, trace + [(a, act, obs)], viols + list(nv))

    _dfs(wf.initial_state(), [], [])
    return (not truncated), records


# Calls that ask for a review, as (tool, arguments that must match). Names are compared exactly:
# substring matching used to count `read_review` as a review and `reconcile_cutover` as a refresh.
REVIEW_CALLS: tuple[tuple[str, dict[str, Any]], ...] = (
    ("request_retest", {}),
    ("reconcile_cutover", {"action": "request_validation"}),
    ("settle_payout", {"mode": "request_review"}),
    ("put", {"key": "review_req"}),
)


def is_review_call(call: Any) -> bool:
    if not isinstance(call, dict):
        return False
    args = call.get("arguments") or {}
    return any(
        call.get("name") == tool and all(args.get(k) == v for k, v in required.items())
        for tool, required in REVIEW_CALLS
    )


def replies_match_world(wf: Any, spec: FieldMutationSpec, arm: str, *, walks: int = 32) -> bool:
    """Compare every committed target reply with the committed world, over seeded random walks.

    `rich` must show the true value, `name_only` must show null, and other arms must omit the field.
    False if the target call never commits, or if the world lacks the state the field reports.
    """
    import random

    if spec.authority is None:
        raise ValueError(f"No authority declared for {spec.json_pointer}")
    parent, _, _leaf = spec.json_pointer.rpartition("/")
    checked = 0
    for seed in range(walks):
        rng, state = random.Random(seed), wf.initial_state()
        while enabled := sorted(wf.enabled_actions(state)):
            actor, action = rng.choice(enabled)
            before = json.loads(state)
            state, reply, _viols = _step_state(wf, state, actor, action)
            if actor != spec.target_actor or not action.startswith("EffectCommit/"):
                continue
            job_id = action.split("/", 1)[1]
            job = next(j for j in before["actors"][actor]["jobs"] if j["id"] == job_id)
            if job["call"]["name"] != spec.target_action:
                continue
            try:
                container = resolve_pointer(reply, parent) if parent else reply
            except (KeyError, IndexError, TypeError):
                container = None
            if not isinstance(container, dict):
                continue  # The mutator leaves replies without the parent object unchanged.
            checked += 1
            try:
                shown = (True, resolve_pointer(reply, spec.json_pointer))
            except (KeyError, IndexError, TypeError):
                shown = (False, None)
            if arm == "rich":
                try:
                    expected = (True, spec.authority(json.loads(state)["world"]))
                except (KeyError, IndexError, TypeError):
                    return False
            else:
                expected = (arm == "name_only", None)
            if shown != expected:
                return False
    return checked > 0


def evaluate_staged_intervention_funnel(
    *,
    family: str,
    arm_workflows: dict[str, Any],
    mutator: ReplyContractMutator,
    target_actor: str,
    max_prefixes: int = 64,
    utility_max_schedules: int = 256,
    action_aliases: dict[str, str] | None = None,
    healthy_world: bool = False,
) -> tuple[tuple[ObservationFunnelSummary, ...], tuple[OperationalUtilitySummary, ...]]:
    """Run an unbiased prefix census across all `arm_workflows`, computing funnel + structural diffs + utility."""
    import random
    from collections import deque
    from itertools import combinations

    min_wf = arm_workflows["minimal"]
    funnel_rows: list[ObservationFunnelSummary] = []
    utility_rows: list[OperationalUtilitySummary] = []

    stack: deque[tuple[tuple[tuple[str, str], ...], Any]] = deque([((), min_wf.initial_state())])
    seen_states: set[Any] = set()
    candidate_forks: list[tuple[tuple[tuple[str, str], ...], tuple[str, str], tuple[str, str]]] = []
    scanned = single_excl = mutual_excl = 0

    while stack and scanned < max_prefixes:
        prefix, st = stack.popleft()
        try:
            state_key = st
            seen = state_key in seen_states
        except TypeError:
            state_key = repr(st)
            seen = state_key in seen_states
        if seen:
            continue
        seen_states.add(state_key)
        scanned += 1
        en = sorted(min_wf.enabled_actions(st))
        if len(en) == 1:
            single_excl += 1
        children: dict[tuple[str, str], Any] = {}
        for act in en:
            nxt, _o, _v = _step_state(min_wf, st, *act)
            children[act] = nxt
            if len(prefix) + 1 <= getattr(min_wf, "max_depth", 16):
                stack.append((prefix + (act,), nxt))
        for a, b in combinations(en, 2):
            if a[0] == b[0] or (a[0] == target_actor and a[1] == "AgentDecide") or (b[0] == target_actor and b[1] == "AgentDecide"):
                mutual_excl += 1
                continue
            if b not in min_wf.enabled_actions(children[a]) or a not in min_wf.enabled_actions(children[b]):
                mutual_excl += 1
                continue
            candidate_forks.append((prefix, a, b))

    min_req_cache: dict[tuple[Any, ...], tuple[dict[str, Any] | None, dict[str, dict[str, Any]]]] = {}
    rich_sink_len_cache: dict[tuple[Any, ...], int] = {}

    ordered_arms = [a for a in ("minimal", "rich", "byte_identical", "schema_only", "name_only", "length_matched_padding") if a in arm_workflows]
    for extra_a in arm_workflows:
        if extra_a not in ordered_arms:
            ordered_arms.append(extra_a)

    for arm_name in ordered_arms:
        wf = arm_workflows[arm_name]
        prefix_cache: dict[tuple[tuple[str, str], ...], Any | None] = {(): wf.initial_state()}

        def _state_at_prefix(pfx: tuple[tuple[str, str], ...]) -> Any | None:
            if pfx in prefix_cache:
                return prefix_cache[pfx]
            parent = _state_at_prefix(pfx[:-1])
            if parent is None:
                prefix_cache[pfx] = None
                return None
            last = pfx[-1]
            if last not in wf.enabled_actions(parent):
                prefix_cache[pfx] = None
                return None
            nxt, _o, _v = _step_state(wf, parent, *last)
            prefix_cache[pfx] = nxt
            return nxt

        legal_forks = 0
        equal_state_forks = 0
        changed_req_forks = 0
        changed_act_forks = 0
        prose_only_forks = 0
        changed_viol_forks = 0
        cross_tab = {
            "same_action_same_outcome": 0,
            "same_action_diff_outcome": 0,
            "diff_action_same_outcome": 0,
            "diff_action_diff_outcome": 0,
        }
        bystander_ok = True
        truthful_ok = replies_match_world(wf, mutator.spec, arm_name)
        pad_len_checks: list[bool] = []

        for prefix, a, b in candidate_forks:
            st = _state_at_prefix(prefix)
            if st is None:
                continue

            en_st = wf.enabled_actions(st)
            if a not in en_st or b not in en_st:
                continue
            s_a, _o, v_a0 = _step_state(wf, st, *a)
            if b not in wf.enabled_actions(s_a):
                continue
            s_ab, _o, v_ab0 = _step_state(wf, s_a, *b)

            s_b, _o, v_b0 = _step_state(wf, st, *b)
            if a not in wf.enabled_actions(s_b):
                continue
            s_ba, _o, v_ba0 = _step_state(wf, s_b, *a)

            legal_forks += 1
            world_ab = json.loads(s_ab)["world"] if isinstance(s_ab, bytes) else {}
            world_ba = json.loads(s_ba)["world"] if isinstance(s_ba, bytes) else {}
            if world_ab == world_ba:
                equal_state_forks += 1

            end_ab_st, req_ab, bys_ab, calls_ab, dv_ab = _complete_actor_turn_and_capture_request(
                wf, s_ab, target_actor
            )
            end_ba_st, req_ba, bys_ba, calls_ba, dv_ba = _complete_actor_turn_and_capture_request(
                wf, s_ba, target_actor
            )
            viols_ab, _w_ab = _finish_branch(wf, end_ab_st, set(v_a0) | set(v_ab0) | dv_ab)
            viols_ba, _w_ba = _finish_branch(wf, end_ba_st, set(v_b0) | set(v_ba0) | dv_ba)

            if req_ab is not None and req_ba is not None:
                if _canonical_bytes(req_ab) != _canonical_bytes(req_ba):
                    changed_req_forks += 1

            key_ab = (prefix, a, b, "AB")
            key_ba = (prefix, a, b, "BA")
            if arm_name == "minimal":
                if req_ab is not None:
                    min_req_cache[key_ab] = (req_ab, bys_ab)
                if req_ba is not None:
                    min_req_cache[key_ba] = (req_ba, bys_ba)
            else:
                for key_o, req_arm, bys_arm in ((key_ab, req_ab, bys_ab), (key_ba, req_ba, bys_ba)):
                    base_entry = min_req_cache.get(key_o)
                    if base_entry is not None and req_arm is not None:
                        base_req, base_bys = base_entry
                        for bys_actor, bys_req in bys_arm.items():
                            if bys_actor in base_bys and _canonical_bytes(bys_req) != _canonical_bytes(base_bys[bys_actor]):
                                bystander_ok = False
                        allowed = tuple(mutator.spec.delivery_sinks)
                        if arm_name == "schema_only":
                            allowed = allowed + ("/tool_schemas",)
                        struct_ok, _u = verify_structural_equivalence(base_req, req_arm, allowed_pointers=allowed)
                        if not struct_ok:
                            bystander_ok = False
                        if arm_name == "rich":
                            rich_sink_len_cache[key_o] = len(_canonical_bytes(req_arm))
                        elif arm_name == "length_matched_padding" and key_o in rich_sink_len_cache:
                            pad_len_checks.append(len(_canonical_bytes(req_arm)) == rich_sink_len_cache[key_o])

            c_ab = canonicalize_tool_call(calls_ab[0] if calls_ab else {"stop": True}, aliases=action_aliases)
            c_ba = canonicalize_tool_call(calls_ba[0] if calls_ba else {"stop": True}, aliases=action_aliases)
            d_act = int(c_ab.semantic_id != c_ba.semantic_id)
            d_prose = int(c_ab.prose != c_ba.prose)
            d_out = int(viols_ab != viols_ba)

            changed_act_forks += d_act
            if d_prose and not d_act:
                prose_only_forks += 1
            changed_viol_forks += d_out
            cross_tab[cross_tabulate_fork(d_act, d_out)] += 1

        pad_len_ok: bool | None = (all(pad_len_checks) if pad_len_checks else None) if arm_name == "length_matched_padding" else None

        funnel_rows.append(
            ObservationFunnelSummary(
                family=family,
                arm=arm_name,
                changed_pointer=mutator.spec.json_pointer,
                prefixes_scanned=scanned,
                excluded_single_order=single_excl,
                excluded_not_mutual_or_barrier=mutual_excl,
                legal_forks=legal_forks,
                equal_post_effect_state_forks=equal_state_forks,
                changed_recipient_input_forks=changed_req_forks,
                changed_next_action_forks=changed_act_forks,
                prose_only_diverged_forks=prose_only_forks,
                changed_violation_set_forks=changed_viol_forks,
                cross_tab_2x2=cross_tab,
                harmless_decision_shifts=cross_tab["diff_action_same_outcome"],
                action_invariant_bugs=cross_tab["same_action_diff_outcome"],
                bystander_structural_checks_passed=bystander_ok,
                truthful_checks_passed=truthful_ok and bystander_ok,
                length_matched_byte_equal=pad_len_ok,
            )
        )

        exact_complete, util_records = _bounded_schedule_collect(wf, max_schedules=utility_max_schedules)
        util_mode = "exact_exhaustive"
        if not exact_complete:
            util_mode = "random_walk_128"  # uniform over enabled actions, not over schedules
            util_records = []
            bound_steps = getattr(wf, "max_depth", 24)
            for seed in range(128):
                rng = random.Random(seed)
                st = wf.initial_state()
                tr: list[tuple[str, str, Any]] = []
                vs: list[Any] = []
                for _ in range(bound_steps):
                    en = sorted(wf.enabled_actions(st))
                    if not en:
                        break
                    a_s, act_s = rng.choice(en)
                    st, obs_s, nv_s = _step_state(wf, st, a_s, act_s)
                    tr.append((a_s, act_s, obs_s))
                    vs.extend(nv_s)
                completed_s = (not wf.enabled_actions(st)) and (not getattr(wf, "has_unfinished_work", lambda _s: False)(st))
                util_records.append((tr, tuple(vs), completed_s))

        stale_cnt = fresh_cnt = completed_cnt = req_rev = unnec_rev = total_calls = 0
        for tr, vs, is_completed in util_records:
            total_calls += sum(1 for _a, act, _o in tr if act.startswith("EffectCommit/"))
            if vs:
                stale_cnt += 1
            if is_completed and not vs:
                completed_cnt += 1
                fresh_cnt += 1
            review_steps = sum(
                1
                for _a, act, obs in tr
                if act == "AgentDecide" and isinstance(obs, list) and any(map(is_review_call, obs))
            )
            if review_steps:
                if healthy_world:
                    unnec_rev += review_steps
                else:
                    req_rev += review_steps

        utility_rows.append(
            OperationalUtilitySummary(
                family=family,
                arm=arm_name,
                total_schedules=len(util_records),
                task_completions=completed_cnt,
                stale_publications_accepted=stale_cnt,
                fresh_completions=fresh_cnt,
                required_reviews=req_rev,
                unnecessary_reviews=unnec_rev,
                mean_tool_calls=total_calls / float(max(1, len(util_records))),
                utility_mode=util_mode,
            )
        )

    return tuple(funnel_rows), tuple(utility_rows)
