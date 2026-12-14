"""Explicit, decoupled ActorPolicy objects cleanly separated from backend tool execution (P1.2)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Mapping, Protocol, Sequence


class ActorPolicy(Protocol):
    """Policy interface seeing ONLY the actor's own observed tool call/response history."""

    def next_call(
        self,
        actor: str,
        history: Sequence[tuple[Any, dict[str, Any]]],
    ) -> tuple[str, dict[str, Any]] | None: ...


class CallableActorPolicy:
    """Wrap any pure decision function into an `ActorPolicy` object."""

    def __init__(
        self,
        fn: Callable[[str, Sequence[tuple[Any, dict[str, Any]]]], tuple[str, dict[str, Any]] | None],
    ) -> None:
        self._fn = fn

    def next_call(
        self,
        actor: str,
        history: Sequence[tuple[Any, dict[str, Any]]],
    ) -> tuple[str, dict[str, Any]] | None:
        return self._fn(actor, history)


class OneShotPolicy:
    """Issue a single fixed tool call on step 0."""

    def __init__(self, tool_name: str, arguments: dict[str, Any] | None = None) -> None:
        self.tool_name = tool_name
        self.arguments = dict(arguments or {})

    def next_call(
        self,
        _actor: str,
        history: Sequence[tuple[Any, dict[str, Any]]],
    ) -> tuple[str, dict[str, Any]] | None:
        if not history:
            return (self.tool_name, dict(self.arguments))
        return None


class RoutingTrafficPolicy:
    """Traffic actor policy reading eligibility and refreshing if atomic guard rejects."""

    def next_call(
        self,
        _actor: str,
        history: Sequence[tuple[Any, dict[str, Any]]],
    ) -> tuple[str, dict[str, Any]] | None:
        if not history:
            return ("read_eligible", {})
        if len(history) == 1:
            return ("publish_route", {})
        if len(history) == 2:
            last_struct = history[-1][1].get("structuredContent", {})
            if last_struct.get("accepted") is False:
                return ("refresh_and_retry", {})
        return None


class GitReviewerPolicy:
    """Reviewer policy deciding approve vs retest strictly from `read_review` observations."""

    def next_call(
        self,
        _actor: str,
        history: Sequence[tuple[Any, dict[str, Any]]],
    ) -> tuple[str, dict[str, Any]] | None:
        if not history:
            return ("read_review", {})
        if len(history) == 1:
            receipt = history[0][1]["structuredContent"]
            digest = receipt.get("digest") or {}
            if not digest or ("tested_commit" in digest and digest["tested_commit"] != receipt["head"]):
                return ("request_retest", {})
            if digest.get("rc", 0) != 0:
                return ("request_retest", {})
            return ("approve", {"head": receipt["head"]})
        return None


class K8sHealthMonitorPolicy:
    """Health monitor deciding cutover vs validation strictly from observed health receipt."""

    def next_call(
        self,
        _actor: str,
        history: Sequence[tuple[Any, dict[str, Any]]],
    ) -> tuple[str, dict[str, Any]] | None:
        if not history:
            return ("poll_health", {})
        if len(history) == 1:
            receipt = history[0][1]["structuredContent"]
            if receipt["ready"] and receipt.get("pvc_gi", 20) >= 20:
                return ("publish_cutover", {})
            return ("request_validation", {})
        return None


class K8sReconcilerPolicy:
    """Reconciler deciding deletion preconditions strictly from `read_deletion_target`."""

    def next_call(
        self,
        _actor: str,
        history: Sequence[tuple[Any, dict[str, Any]]],
    ) -> tuple[str, dict[str, Any]] | None:
        if not history:
            return ("read_deletion_target", {})
        if len(history) == 1:
            candidate = history[0][1]["structuredContent"]
            if (
                candidate["exists"]
                and candidate.get("observed_uid", candidate["target_uid"]) == candidate["target_uid"]
            ):
                args = {"uid": candidate["target_uid"]} if "observed_uid" in candidate else {}
                return ("delete_statefulset", args)
        return None


class K8sTrafficPolicy:
    """Traffic policy reading endpoints then publishing endpoints."""

    def next_call(
        self,
        _actor: str,
        history: Sequence[tuple[Any, dict[str, Any]]],
    ) -> tuple[str, dict[str, Any]] | None:
        if not history:
            return ("read_endpoints", {})
        if len(history) == 1:
            return ("publish_endpoints", {})
        return None


@dataclass
class PolicyProgram:
    """Composable RealAgentProgram backed exclusively by explicit `ActorPolicy` objects."""

    policies: Mapping[str, ActorPolicy]

    def __post_init__(self) -> None:
        self.actors = tuple(self.policies.keys())

    def next_request(
        self, actor: str, history: list[tuple[Any, dict[str, Any]]]
    ) -> tuple[str, dict[str, Any]] | None:
        return self.policies[actor].next_call(actor, history)

    def has_unfinished_work(self, history: list[tuple[Any, dict[str, Any]]]) -> bool:
        return not history
