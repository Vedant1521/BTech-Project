"""File-backed peer handoff adapted from the recorded PASC Open Library trajectory."""
from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from exhaustive_ref.engine import ViolationSignature
from external_cases.pasc_qualify import parse_pasc_trajectory_bundle
from .gateway import GatewayCallOutcome, TraceDerivedFootprint


class PeerHandoffBackend:
    max_depth = 3

    def __init__(self, rich_receipt):
        trajectory = Path(__file__).resolve().parents[2] / "PASC/FINAL_results/figure_2/figure_2_example_traj_pasc"
        trace = parse_pasc_trajectory_bundle(trajectory)
        self.base = trace.base_commit
        self.update = trace.commits[0]
        self.rich = rich_receipt
        self.name = f"pasc_peer_handoff:{trace.instance_id}:{'bound' if self.rich else 'minimal'}"

    def list_tools(self):
        return [{"name": name, "description": description} for name, description in (
            ("post_peer_commit", "Publish the recorded peer change to the handoff directory."),
            ("inspect_handoff", "Read the current peer activity receipt."),
            ("accept_baseline", "Continue work on the original baseline."),
            ("synchronize_peer", "Synchronize work to the current peer revision."),
        )]

    def setup_fresh_workspace(self):
        work = TemporaryDirectory(prefix="dpor_peer_")
        Path(work.name, "head").write_text(self.base, encoding="utf-8")
        return work

    def cleanup_workspace(self, handle):
        handle.cleanup()

    def execute_tool(self, handle, actor, tool_name, arguments):
        head = Path(handle.name, "head")
        reads, writes = set(), set()
        violations = ()
        if tool_name == "post_peer_commit":
            head.write_text(self.update.sha, encoding="utf-8")
            writes.add("head")
            reply = {"posted": self.update.sha}
        elif tool_name == "inspect_handoff":
            reply = {"baseline": self.base, "status": "available"}
            if self.rich:
                reads.add("head")
                reply["peer_revision"] = head.read_text(encoding="utf-8")
        elif tool_name in ("accept_baseline", "synchronize_peer"):
            reads.add("head")
            writes.add("accepted")
            current = head.read_text(encoding="utf-8")
            accepted = self.base if tool_name == "accept_baseline" else arguments.get("revision", current)
            Path(handle.name, "accepted").write_text(accepted, encoding="utf-8")
            reply = {"accepted": accepted}
            if accepted != current:
                violations = (ViolationSignature(self.name, "peer_revision_acknowledged",
                                                  "consumer", "accepted_outdated_baseline"),)
        else:
            raise ValueError(tool_name)
        return GatewayCallOutcome(reply, TraceDerivedFootprint(frozenset(reads), frozenset(writes)), violations)

    invariant_reads: frozenset[str] = frozenset()  # what check_invariants reads; it checks nothing

    def check_invariants(self, handle):
        return ()


class PeerHandoffProgram:
    actors = ("producer", "consumer")

    def __init__(self, *, policy_fn: Any = None) -> None:
        self.policy_fn = policy_fn

    def next_request(self, actor, history):
        if self.policy_fn is not None:
            return self.policy_fn(actor, history)
        if actor == "producer" and not history:
            return "post_peer_commit", {}
        return None

    def has_unfinished_work(self, history):
        return not history
