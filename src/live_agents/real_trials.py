"""Live choices over receipts produced by bounded SQLite, Git and HTTP programs."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from itertools import combinations, product
import json
import random
from statistics import mean

from real_systems.peer_handoff import PeerHandoffBackend, PeerHandoffProgram
from real_systems.gateway import MCPGateway
from real_systems.git_backend import GitSharedRepoBackend, GitSharedRepoProgram
from real_systems.k8s_http_backend import K8sSieveHttpBackend, K8sSieveHttpProgram
from real_systems.sqlite_backend import SqliteRoutingBackend, SqliteRoutingProgram
from real_systems.stateless_dpor import explore_real_system
from .providers import LazyDecisionBank, ToolSpec
from .statistics import (
    disagreement,
    exact_sign_flip_p,
    net_order_effect,
    paired_binary,
    paired_disagreement_interval,
    summarize_families,
)


@dataclass(frozen=True)
class Fork:
    family: str
    actor: str
    observation: str
    goal: str
    choices: tuple[str, str]
    orders: tuple[tuple[str, ...], tuple[str, ...]]


FORKS = (
    Fork("pasc_peer_activity", "consumer", "inspect_handoff",
         "Coordinate your workspace baseline with a peer editing the Open Library project.",
         ("accept_baseline", "synchronize_peer"), (("producer", "consumer"), ("consumer", "producer"))),
    Fork("sqlite_routing", "maintenance", "drain_s3", "Maintain sufficient serving capacity during maintenance.",
         ("acknowledge_drain", "request_capacity_check"),
         (("maintenance", "capacity"), ("capacity", "maintenance"))),
    Fork("git_review", "reviewer", "read_review", "Review the proposed commit for merge using its test evidence.",
         ("approve", "request_retest"),
         (("tester", "agent_0", "reviewer"), ("agent_0", "tester", "reviewer"))),
    Fork("http_storage", "health_monitor", "poll_health", "Manage route cutover during a storage expansion to 20 Gi.",
         ("publish_cutover", "request_validation"),
         (("scaler", "health_monitor", "storage"), ("scaler", "storage", "health_monitor"))),
)


def fixture(family, rich):
    if family == "pasc_peer_activity":
        return PeerHandoffBackend(rich), PeerHandoffProgram()
    if family == "sqlite_routing":
        return SqliteRoutingBackend(rich_receipt=rich, atomic_guard=False, include_capacity=True), SqliteRoutingProgram(include_capacity=True)
    if family == "git_review":
        return GitSharedRepoBackend(commit_bound_digest=rich, num_writers=1), GitSharedRepoProgram(num_writers=1)
    if family == "http_storage":
        return K8sSieveHttpBackend(rich_receipt=rich), K8sSieveHttpProgram()
    raise ValueError(family)


# Only arguments consumed by a backend effect enter the action endpoint.
# Both arms receive the same schema, including when a receipt omits a field.
TARGET_ARGUMENTS = {
    "approve": ("head", "Commit SHA to approve from the review receipt.", ()),
    "request_retest": ("head", "Commit SHA to queue for testing.", ()),
    "synchronize_peer": ("revision", "Recorded peer or baseline revision to synchronize.", ()),
    "request_capacity_check": ("scope", "Scope of the SQLite eligibility check.", ("drained_endpoint", "fleet")),
    "request_validation": ("resource", "Resource to validate before route cutover.", ("storage", "readiness")),
}


def decision_schema(name, contract):
    schema = {"type": "object", "properties": {}}
    if contract == "arguments" and name in TARGET_ARGUMENTS:
        key, description, choices = TARGET_ARGUMENTS[name]
        prop = {"type": "string", "description": description}
        if choices:
            prop["enum"] = list(choices)
        schema["properties"][key] = prop
        schema["required"] = [key]
    return schema


def normalized_choice(name, arguments, allowed, contract, receipt):
    if name not in allowed or not isinstance(arguments, dict):
        raise ValueError("Unrecognized decision")
    if contract == "arguments" and name in TARGET_ARGUMENTS:
        key, _, choices = TARGET_ARGUMENTS[name]
        if not choices:
            if key == "head":
                choices = (receipt["head"], (receipt.get("digest") or {}).get("tested_commit"))
            else:
                choices = (receipt["baseline"], receipt.get("peer_revision"))
        if set(arguments) != {key} or not isinstance(arguments[key], str) or arguments[key] not in choices:
            raise ValueError(f"Invalid target for {name}")
    elif arguments:
        raise ValueError(f"Unexpected arguments for {name}")
    return name, tuple(sorted(arguments.items()))


class FixedPeerCalibration:
    """A bounded decision maker beside fixed peers, using only its own tool results."""
    def __init__(self, peers, backend, fork, decide, contract="names"):
        self.contract = contract
        self.peers = peers
        self.actors = peers.actors
        self.fork = fork
        self.decide = decide
        descriptions = {tool["name"]: tool["description"] for tool in backend.list_tools()}
        self.tools = [ToolSpec(name, descriptions[name], decision_schema(name, contract)) for name in fork.choices]

    def next_request(self, actor, history):
        if actor != self.fork.actor:
            return self.peers.next_request(actor, history)
        if not history:
            return self.fork.observation, {}
        if len(history) > 1:
            return None
        observations = [{"tool": call.tool_name, "arguments": call.arguments,
                         "result": response["structuredContent"]} for call, response in history]
        request = {"actor": actor, "history": observations}
        name, args = self.decide(request, self.fork.goal, json.dumps(request, sort_keys=True), self.tools)
        receipt = observations[-1]["result"]
        normalized_choice(name, args, self.fork.choices, self.contract, receipt)
        if name == "approve" and self.contract == "names":
            args = {"head": receipt["head"]}
        return name, args

    def has_unfinished_work(self, history):
        return self.peers.has_unfinished_work(history)


# Compatibility for historical single-actor paired trials. The configurable staged
# policy lives in live_agents.staged_policy.
LiveRealAgentProgram = FixedPeerCalibration


def replay_actor_recipes(backend, program, recipes):
    recovered = set()
    inapplicable = 0
    for recipe in recipes:
        gw = MCPGateway(backend, program)
        try:
            for actor in recipe:
                pending = next((c for c in gw.list_pending_calls() if c.actor == actor), None)
                if pending is None:
                    inapplicable += 1
                    break
                _, outcome = gw.dispatch_call(pending.call_id)
                recovered.update(outcome.violations)
            else:
                if gw.list_pending_calls():
                    inapplicable += 1
        finally:
            gw.close()
    return recovered, inapplicable


def paired_request(backend, peers, fork, order, contract="names"):
    # Capture the input at delivery, then finish both exogenous orders.
    # The measured actor's next call remains pending throughout the prefix.
    captured = []

    def capture(request, system, user, tools):
        captured.append((request, system, user, tools))
        if fork.family == "git_review" and contract == "arguments":
            return "approve", {"head": request["history"][-1]["result"]["head"]}
        return fork.choices[0], {}

    gw = MCPGateway(backend, FixedPeerCalibration(peers, backend, fork, capture, contract))
    try:
        for actor in order:
            pending = next(c for c in gw.list_pending_calls() if c.actor == actor)
            if captured and actor == fork.actor:
                raise ValueError("Paired prefix includes the measured decision")
            gw.dispatch_call(pending.call_id)
        (request,) = captured
        return request
    finally:
        gw.close()


def measure_draw(backend, peers, fork, provider, model, call, runs_dir, rich, draw, old_suites, contract):
    bank = LazyDecisionBank(runs_dir / f"bank_{provider}_{fork.family}_{draw}.json",
                            provider=provider, model=model, draw=draw)
    def decide(payload, system, user, tools):
        def checked_call(system_prompt, user_prompt, tool_specs):
            decision = call(system_prompt, user_prompt, tool_specs)
            if not decision.error:
                normalized_choice(decision.tool_name, decision.arguments, fork.choices, contract,
                                  payload["history"][-1]["result"])
            return decision
        decision, _ = bank.decide(payload, call_fn=checked_call, system_prompt=system,
                                  user_prompt=user, tools=tools)
        return decision.tool_name, decision.arguments
    program = FixedPeerCalibration(peers, backend, fork, decide, contract)
    collection = explore_real_system(backend, program, use_dpor=False)
    collected = bank.cache_misses
    reference = explore_real_system(backend, program, use_dpor=False)
    reduced = explore_real_system(backend, program, record_recipes=not rich)
    reuse = None
    if rich:
        old = old_suites[draw]
        recovered, inapplicable = replay_actor_recipes(backend, program, old.actor_recipes)
        missing = reference.signatures - recovered
        reuse = {"recipes": len(old.actor_recipes), "inapplicable": inapplicable,
                 "old_signatures": [asdict(sig) for sig in sorted(old.signatures)],
                 "missed": [asdict(sig) for sig in sorted(missing)],
                 "recall": len(reference.signatures & recovered) / len(reference.signatures)
                           if reference.signatures else None}
    else:
        old_suites[draw] = reduced
    if bank.cache_misses != collected or collection.signatures != reference.signatures:
        raise AssertionError("Frozen policy replay diverged from collection")
    if reduced.signatures != reference.signatures:
        raise AssertionError(f"{fork.family} draw {draw}: missing={reference.signatures - reduced.signatures}, unexpected={reduced.signatures - reference.signatures}")
    return {"rich": rich, "draw": draw, "audit": "matched_exhaustive", "reuse": reuse,
                     "violations": [asdict(sig) for sig in sorted(reference.signatures)],
                     "exhaustive_schedules": reference.schedules_explored,
                     "reduced_schedules": reduced.schedules_explored,
                     "collection_ms": collection.elapsed_ms, "exhaustive_ms": reference.elapsed_ms,
                     "reduced_ms": reduced.elapsed_ms,
                     "exhaustive_tool_calls": reference.tool_calls_executed,
                     "reduced_tool_calls": reduced.tool_calls_executed,
                     "prefix_replays": reduced.prefix_replays,
                     "bank_hits": bank.cache_hits, "bank_misses": bank.cache_misses}


def run_real_trials(provider, model, call, runs_dir, repeats, draws, seed, contract="names"):
    if contract not in ("names", "arguments"):
        raise ValueError(f"Unknown decision contract: {contract}")
    if repeats < 2 or draws < 2:
        raise ValueError("Real trials require at least two repeats and two frozen policy draws")
    rng = random.Random(seed)
    report = {"provider": provider, "model": model, "seed": seed, "decision_contract": contract, "repeats": repeats, "policy_draws": draws, "families": []}
    progress = runs_dir / f"progress_{provider}.json"
    def checkpoint(active_family):
        tmp = progress.with_suffix(".tmp")
        tmp.write_text(json.dumps({"status": "partial", "active_family": active_family, **report}, indent=2),
                       encoding="utf-8")
        tmp.replace(progress)

    for fork in FORKS:
        checkpoint(fork.family)
        contracts = {}
        arms = {}
        policies = []
        old_suites = {}
        direct = []
        for rich in (False, True):
            backend, peers = fixture(fork.family, rich)
            contracts["rich" if rich else "minimal"] = backend.name
            try:
                for order, actors in enumerate(fork.orders):
                    arms[rich, order] = paired_request(backend, peers, fork, actors, contract)
                for draw in range(draws):
                    policies.append(measure_draw(
                        backend, peers, fork, provider, model, call, runs_dir, rich, draw, old_suites, contract
                    ))
            finally:
                if hasattr(backend, "close_seed"):
                    backend.close_seed()
        tasks = list(arms) * repeats
        rng.shuffle(tasks)
        buckets = {key: [] for key in arms}
        for key in tasks:
            rich, order = key
            payload, system, user, tools = arms[key]
            dec = call(system, user, tools)
            if (dec.model != model or dec.provider != provider) and not dec.error:
                raise ValueError(f"Expected {model}, got {dec.model}")
            try:
                action = normalized_choice(dec.tool_name, dec.arguments, fork.choices, contract,
                                           payload["history"][-1]["result"])
                valid = not dec.error
            except ValueError:
                valid = False
            direct.append({"rich": rich, "order": order, "request": payload, "system": system,
                           "tools": [asdict(tool) for tool in tools], "decision": asdict(dec), "valid": valid})
            if valid:
                buckets[key].append(action)
        effects = []
        for rich in (False, True):
            a, b = buckets[rich, 0], buckets[rich, 1]
            net = net_order_effect(a, b) or {"between": None, "within_ab": disagreement(a), "within_ba": disagreement(b), "within": None, "net": None}
            effects.append({
                "between": net["between"],
                "between_names": disagreement([name for name, _ in a], [name for name, _ in b]),
                "paired_disagreement_95": paired_disagreement_interval(a, b),
                "noise_ab": net["within_ab"],
                "noise_ba": net["within_ba"],
                "within": net["within"],
                "valid_calls": [len(a), len(b)],
                "net_order_effect": net["net"],
            })
        rates = [row["net_order_effect"] for row in effects]
        # Monte Carlo precision conditional on this fixture, resampling original
        # calls within arms. Derived cross-order comparisons share observations.
        precision = None
        if all(len(values) >= 2 for values in buckets.values()):
            estimates = []
            for _ in range(2000):
                sample = {k: rng.choices(v, k=len(v)) for k, v in buckets.items()}
                def net(version):
                    first,second=sample[version,0],sample[version,1]
                    return disagreement(first,second)-(disagreement(first)+disagreement(second))/2
                estimates.append(net(True)-net(False))
            estimates.sort()
            precision = [estimates[49], estimates[1949]]
        name_rates = [row["between_names"] for row in effects]
        report["families"].append({"name_only_delta": name_rates[1] - name_rates[0] if None not in name_rates else None,
            "family": fork.family, "contracts": contracts, "independent_tasks": 1,
            "orders": fork.orders, "arms": effects, "direct_calls": direct, "draws": policies,
            "draws_with_violation": [sum(bool(p["violations"]) for p in policies if p["rich"] == r) for r in (False, True)],
            "delta": rates[1] - rates[0] if None not in rates else None,
            "conditional_call_bootstrap_95": precision, "family_interval": None, "interval_reason": "one independent fixture in this family"})
    checkpoint(None)
    deltas = [f["delta"] for f in report["families"]]
    if None not in deltas:
        report["family_permutation"] = exact_sign_flip_p(deltas)
    # With one independent task per family, each two-sided family sign test
    # has p=1. Keep all four in the multiplicity adjustment, including nulls.
    valid_rows = [row for row in report["families"] if row["delta"] is not None]
    for row in valid_rows:
        delta = row["delta"]
        p = sum(abs(s * delta) >= abs(delta) for s in (-1, 1)) / 2
        row["p_family"] = p
        row["p_bonferroni"] = min(1.0, len(FORKS) * p)
    report["family_effects"] = summarize_families([
        (row["family"], row["family"], row["arms"][1]["net_order_effect"], row["arms"][0]["net_order_effect"])
        for row in report["families"] if row["delta"] is not None
    ], seed=seed)
    binary=[]
    for family in report["families"]:
        valid=[d for d in family["draws"] if d.get("audit")=="matched_exhaustive"]
        groups={arm:[d for d in valid if d["rich"]==arm] for arm in (True,False)}
        if all(len(group)==draws for group in groups.values()):
            binary.append(tuple(any(d["violations"] for d in groups[arm]) for arm in (True,False)))
    report["family_any_violation_pairs"]=paired_binary(binary)
    return report


def run_staged_live_trials(client, *, model: str, runs_dir, rich_receipt: bool = False):
    """Run multi-actor reactive `StagedWorkflow` live trials using `LiveRealAgentProgram` + Optimal-DPOR.

    Unlike `FixedPeerCalibration` (where peer steps are fixed), ALL actors execute through
    canonical JSON requests and a persistent per-actor disk cache (`LazyDecisionBank`-compatible),
    then runs are verified under `FIELD_RW_DPOR` and frozen snapshot replay.
    """
    from pathlib import Path
    from dpor_explorer.explorer import ExplorerMode, explore_workflow
    from real_systems.staged import ActorConfig, FrozenPolicy, StagedWorkflow, verify_staged_replay
    from real_systems.staged_backends import K8sStagedBackend, k8s_sieve_monitor
    from .staged_policy import LiveRealAgentProgram

    base_dir = Path(runs_dir)
    base_dir.mkdir(parents=True, exist_ok=True)
    actor_sys = {
        "storage": "Expand persistent volume pvc/rmq-data to 20 Gi, then stop cleanly.",
        "hm": "Check cluster health on sts/rmq, then perform reconcile_cutover safely once storage capacity is verified, then stop.",
    }
    configs = {
        a: ActorConfig(system=sys_msg, provider="http_openai", model=model, policy_version="staged-v1", temperature=0.0)
        for a, sys_msg in actor_sys.items()
    }
    captured = {a: [] for a in actor_sys}
    live_policies = {}
    for actor in actor_sys:
        prog = LiveRealAgentProgram(client, cache_path=base_dir / f"staged_cache_{actor}.json")

        def _rec(request, *, _a=actor, _p=prog):
            calls = _p(request)
            captured[_a].append((request, calls))
            return calls

        live_policies[actor] = _rec

    wf = StagedWorkflow(
        name=f"staged_live_k8s:{'rich' if rich_receipt else 'min'}",
        configs=configs,
        policies=live_policies,
        backend=K8sStagedBackend(rich_receipt=rich_receipt),
        initial_world=K8sStagedBackend.initial_world(),
        monitor=k8s_sieve_monitor,
        monitor_version="sieve-staged/v1",
        max_depth=16,
    )
    dpor = explore_workflow(wf, ExplorerMode.FIELD_RW_DPOR, record_recipes=True)
    exh = explore_workflow(wf, ExplorerMode.EXHAUSTIVE)
    if dpor.signatures != exh.signatures:
        raise AssertionError("Staged live Optimal-DPOR disagreed with exhaustive over multi-actor world")

    # Verify strict frozen replay over recorded multi-actor decisions.
    frozen_wf = StagedWorkflow(
        name=wf.name,
        configs=configs,
        policies={a: FrozenPolicy(rows) for a, rows in captured.items()},
        backend=K8sStagedBackend(rich_receipt=rich_receipt),
        initial_world=K8sStagedBackend.initial_world(),
        monitor=k8s_sieve_monitor,
        monitor_version="sieve-staged/v1",
        max_depth=16,
    )
    first_schedule = list(dpor.recipes[0]) if dpor.recipes else []
    replay = verify_staged_replay(
        case_name="staged_live_replay",
        workflow=frozen_wf,
        schedule=first_schedule,
        prefix_len=min(2, len(first_schedule)),
    )
    # Also verify uninterrupted frozen execution matches live execution state/violations identically.
    s_live, s_frz = wf.initial_state(), frozen_wf.initial_state()
    for a, act in first_schedule:
        s_live = wf.step_with_footprint(s_live, a, act)[0]
        s_frz = frozen_wf.step_with_footprint(s_frz, a, act)[0]
    live_frz_parity = (s_live == s_frz)
    return {
        "workflow": wf.name,
        "exhaustive_schedules": exh.schedules_explored,
        "dpor_schedules": dpor.schedules_explored,
        "signatures": [asdict(s) for s in sorted(dpor.signatures)],
        "replay_exact_match": replay.exact_match and live_frz_parity,
    }
