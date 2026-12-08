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


class LiveRealAgentProgram:
    """A bounded decision maker beside fixed peers, using only its own tool results."""
    def __init__(self, peers, backend, fork, decide):
        self.peers = peers
        self.actors = peers.actors
        self.fork = fork
        self.decide = decide
        descriptions = {tool["name"]: tool["description"] for tool in backend.list_tools()}
        self.tools = [ToolSpec(name, descriptions[name], {"type": "object", "properties": {}}) for name in fork.choices]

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
        choice = self.decide(request, self.fork.goal, json.dumps(request, sort_keys=True), self.tools)
        if choice not in self.fork.choices:
            raise ValueError(f"Invalid {actor} decision {choice!r}")
        args = {"head": observations[-1]["result"]["head"]} if choice == "approve" else {}
        return choice, args

    def has_unfinished_work(self, history):
        return self.peers.has_unfinished_work(history)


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


def paired_request(backend, peers, fork, order):
    # Capture the decision request at actual reply delivery; finish the prefix
    # with a fixed pending choice so collecting the input needs no provider calls.
    captured = []
    def capture(*args):
        captured.append(args)
        return fork.choices[0]

    gw = MCPGateway(backend, LiveRealAgentProgram(peers, backend, fork, capture))
    try:
        for actor in order:
            pending = next(c for c in gw.list_pending_calls() if c.actor == actor)
            gw.dispatch_call(pending.call_id)
        (request,) = captured
        return request
    finally:
        gw.close()


def disagreement(left, right=None):
    pairs = combinations(left, 2) if right is None else product(left, right)
    total = different = 0
    for a, b in pairs:
        total += 1
        different += a != b
    return different / total if total else None


def measure_draw(backend, peers, fork, provider, model, call, runs_dir, rich, draw, old_suites):
    bank = LazyDecisionBank(runs_dir / f"bank_{provider}_{fork.family}_{draw}.json",
                            provider=provider, model=model, draw=draw)
    def decide(payload, system, user, tools):
        decision, _ = bank.decide(payload, call_fn=call, system_prompt=system,
                                  user_prompt=user, tools=tools)
        if decision.arguments:
            raise ValueError("Decision tools take no arguments")
        return decision.tool_name
    program = LiveRealAgentProgram(peers, backend, fork, decide)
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


def run_real_trials(provider, model, call, runs_dir, repeats, draws, seed):
    if repeats < 2 or draws < 2:
        raise ValueError("Real trials require at least two repeats and two frozen policy draws")
    rng = random.Random(seed)
    report = {"provider": provider, "model": model, "seed": seed, "families": []}
    for fork in FORKS:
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
                    arms[rich, order] = paired_request(backend, peers, fork, actors)
                for draw in range(draws):
                    policies.append(measure_draw(
                        backend, peers, fork, provider, model, call, runs_dir, rich, draw, old_suites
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
            valid = not dec.error and dec.tool_name in fork.choices and not dec.arguments
            direct.append({"rich": rich, "order": order, "request": payload, "system": system,
                           "tools": [asdict(tool) for tool in tools], "decision": asdict(dec), "valid": valid})
            if valid:
                buckets[key].append(dec.tool_name)
        effects = []
        for rich in (False, True):
            a, b = buckets[rich, 0], buckets[rich, 1]
            effects.append({"between": disagreement(a, b), "noise_ab": disagreement(a),
                            "noise_ba": disagreement(b), "valid_calls": [len(a), len(b)]})
        rates = [row["between"] for row in effects]
        # Monte Carlo precision conditional on this fixture, resampling original
        # calls within arms. Derived cross-order comparisons share observations.
        precision = None
        if all(len(values) >= 2 for values in buckets.values()):
            estimates = []
            for _ in range(2000):
                sample = {k: rng.choices(v, k=len(v)) for k, v in buckets.items()}
                estimates.append(disagreement(sample[True, 0], sample[True, 1])
                                 - disagreement(sample[False, 0], sample[False, 1]))
            estimates.sort()
            precision = [estimates[49], estimates[1949]]
        report["families"].append({"family": fork.family, "contracts": contracts, "independent_tasks": 1,
            "orders": fork.orders, "arms": effects, "direct_calls": direct, "draws": policies,
            "draws_with_violation": [sum(bool(p["violations"]) for p in policies if p["rich"] == r) for r in (False, True)],
            "delta": rates[1] - rates[0] if None not in rates else None,
            "conditional_call_bootstrap_95": precision, "family_interval": None, "interval_reason": "one independent fixture in this family"})
    deltas = [f["delta"] for f in report["families"]]
    if None not in deltas:
        observed = mean(deltas)
        # Exact two-sided sign-flip test under exchangeable paired contract labels.
        null = [mean(s * d for s, d in zip(signs, deltas))
                for signs in product((-1, 1), repeat=len(deltas))]
        report["family_permutation"] = {"n": len(deltas), "mean_delta": observed,
            "p_two_sided": sum(abs(x) >= abs(observed) for x in null) / len(null)}
    # With one independent task per family, each two-sided family sign test
    # has p=1. Keep all four in the multiplicity adjustment, including nulls.
    valid_rows = [row for row in report["families"] if row["delta"] is not None]
    for row in valid_rows:
        delta = row["delta"]
        p = sum(abs(s * delta) >= abs(delta) for s in (-1, 1)) / 2
        row["p_family"] = p
        row["p_bonferroni"] = min(1.0, len(FORKS) * p)
    return report
