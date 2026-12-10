"""Real FastAPI/HTTP Kubernetes resource API + verb/resource-key trace proxy."""
from __future__ import annotations

import copy
from dataclasses import dataclass, field
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from exhaustive_ref.engine import ViolationSignature
from external_cases.sieve_qualify import compare_sieve_history_digests

from .gateway import GatewayCallOutcome, PendingToolCall, TraceDerivedFootprint


@dataclass
class _K8sClusterState:
    namespaces: dict[str, dict[str, dict[str, dict[str, Any]]]]
    event_counts: dict[str, dict[str, int]] = field(default_factory=dict)
    resource_version: int = 1

    def record_event(self, kind_singular: str, ns: str, name: str, etype: str) -> None:
        key = f"{kind_singular}/{ns}/{name}"
        bucket = self.event_counts.setdefault(key, {"ADDED": 0, "DELETED": 0})
        bucket[etype] = bucket.get(etype, 0) + 1


def _build_k8s_app(cluster: _K8sClusterState) -> FastAPI:
    app = FastAPI(title="K8s-Sieve-Resource-API")

    @app.get("/api/v1/namespaces/{ns}/{kind}/{name}")
    def get_resource(ns: str, kind: str, name: str) -> dict[str, Any]:
        obj = cluster.namespaces.get(ns, {}).get(kind, {}).get(name)
        if obj is None:
            raise HTTPException(status_code=404, detail=f"{kind}/{ns}/{name} not found")
        return copy.deepcopy(obj)

    @app.get("/api/v1/namespaces/{ns}/{kind}")
    def list_resources(ns: str, kind: str) -> dict[str, Any]:
        items = list(cluster.namespaces.get(ns, {}).get(kind, {}).values())
        return {"items": copy.deepcopy(items)}

    @app.patch("/api/v1/namespaces/{ns}/{kind}/{name}")
    def patch_resource(ns: str, kind: str, name: str, body: dict[str, Any]) -> dict[str, Any]:
        bucket = cluster.namespaces.setdefault(ns, {}).setdefault(kind, {})
        obj = bucket.get(name)
        if obj is None:
            raise HTTPException(status_code=404, detail=f"{kind}/{ns}/{name} not found")
        cluster.resource_version += 1
        obj["metadata"]["resourceVersion"] = str(cluster.resource_version)
        for key, val in body.items():
            if isinstance(val, dict) and isinstance(obj.get(key), dict):
                obj[key].update(val)
            else:
                obj[key] = copy.deepcopy(val)
        return copy.deepcopy(obj)

    @app.post("/api/v1/namespaces/{ns}/{kind}")
    def create_resource(ns: str, kind: str, body: dict[str, Any]) -> dict[str, Any]:
        bucket = cluster.namespaces.setdefault(ns, {}).setdefault(kind, {})
        name = body["metadata"]["name"]
        cluster.resource_version += 1
        obj = copy.deepcopy(body)
        obj.setdefault("metadata", {})["resourceVersion"] = str(cluster.resource_version)
        bucket[name] = obj
        singular = kind[:-1] if kind.endswith("s") else kind
        cluster.record_event(singular, ns, name, "ADDED")
        return copy.deepcopy(obj)

    @app.delete("/api/v1/namespaces/{ns}/{kind}/{name}")
    def delete_resource(ns: str, kind: str, name: str) -> dict[str, Any]:
        bucket = cluster.namespaces.setdefault(ns, {}).setdefault(kind, {})
        obj = bucket.pop(name, None)
        if obj is None:
            raise HTTPException(status_code=404, detail=f"{kind}/{ns}/{name} not found")
        singular = kind[:-1] if kind.endswith("s") else kind
        cluster.record_event(singular, ns, name, "DELETED")
        return {"deleted": name, "uid": obj.get("metadata", {}).get("uid")}

    return app


class _TracedK8sClient:
    """HTTP client proxy deriving K8s footprints strictly from HTTP verb & resource path."""

    def __init__(self, app: FastAPI) -> None:
        self.client = TestClient(app)
        self.reads: set[str] = set()
        self.writes: set[str] = set()
        self.details: list[str] = []

    def reset_trace(self) -> None:
        self.reads.clear()
        self.writes.clear()
        self.details.clear()

    def request(self, verb: str, path: str, json_body: dict[str, Any] | None = None) -> Any:
        parts = [p for p in path.split("/") if p]
        # /api/v1/namespaces/{ns}/{kind}[/{name}]
        if len(parts) >= 5 and parts[2] == "namespaces":
            ns, kind = parts[3], parts[4]
            name = parts[5] if len(parts) >= 6 else None
            rkey = f"k8s:{kind}/{ns}/{name}" if name else f"k8s:list:{kind}/{ns}"
            if verb.upper() == "GET":
                self.reads.add(rkey)
            else:
                target_name = name or (json_body or {}).get("metadata", {}).get("name", "*")
                self.writes.add(f"k8s:{kind}/{ns}/{target_name}")
                self.writes.add(f"k8s:list:{kind}/{ns}")
                if verb.upper() in ("PATCH", "PUT"):
                    self.reads.add(f"k8s:{kind}/{ns}/{target_name}")
        self.details.append(f"{verb.upper()} {path}")
        return self.client.request(verb.upper(), path, json=json_body)

    def close(self) -> None:
        self.client.close()


@dataclass
class K8sWorkspaceHandle:
    cluster: _K8sClusterState
    proxy: _TracedK8sClient
    mem: dict[str, Any]


class K8sSieveHttpBackend:
    """Real FastAPI/HTTP Kubernetes resource store behind MCPGateway (`resize_pvc` / `recreate`)."""

    def __init__(
        self,
        *,
        scenario: str = "resize_pvc",
        rich_receipt: bool = False,
        max_depth: int = 8,
    ) -> None:
        if scenario not in ("resize_pvc", "recreate"):
            raise ValueError(f"Unsupported K8s HTTP scenario: {scenario!r}")
        self.scenario = scenario
        self.rich_receipt = rich_receipt
        self.max_depth = max_depth
        tag = (
            ("gen_cap_bound" if rich_receipt else "status_only")
            if scenario == "resize_pvc"
            else ("owner_uid" if rich_receipt else "timestamp_only")
        )
        self.name = f"real_k8s_http:{scenario}:{tag}"

    def _seed_cluster(self) -> _K8sClusterState:
        return _K8sClusterState(
            namespaces={
                "default": {
                    "rabbitmqclusters": {
                        "rmq": {
                            "metadata": {"name": "rmq", "uid": 1, "generation": 1, "resourceVersion": "1"},
                            "spec": {"replicas": 3},
                            "status": {"ready": True},
                        }
                    },
                    "statefulsets": {
                        "rmq-server": {
                            "metadata": {"name": "rmq-server", "uid": 1, "owner_uid": 1, "resourceVersion": "1"},
                            "status": {"ready": True},
                        }
                    },
                    "persistentvolumeclaims": {
                        "rmq-data": {
                            "metadata": {"name": "rmq-data", "resourceVersion": "1"},
                            "spec": {"storage_gi": 10},
                        }
                    },
                    "endpoints": {
                        "rmq": {
                            "metadata": {"name": "rmq", "resourceVersion": "1"},
                            "subsets": [{"ready": True}],
                        }
                    },
                }
            },
            event_counts={
                "statefulset/default/rmq-server": {"ADDED": 1, "DELETED": 0},
            },
        )

    def list_tools(self) -> list[dict[str, Any]]:
        if self.scenario == "resize_pvc":
            return [
                {"name": "patch_sts_spec", "description": "PATCH rabbitmqclusters/rmq generation."},
                {"name": "patch_pvc_size", "description": "PATCH persistentvolumeclaims/rmq-data to 20Gi."},
                {"name": "poll_health", "description": "GET endpoint/cluster readiness."},
                {"name": "publish_cutover", "description": "Publish the route cutover."},
                {"name": "request_validation", "description": "Request a capacity check."},
            ]
        return [
            {"name": "recreate_cluster", "description": "Recreate cluster & replacement StatefulSet uid=2."},
            {"name": "read_deletion_target", "description": "Read the StatefulSet targeted by the queued deletion."},
            {"name": "delete_statefulset", "description": "Delete the StatefulSet with optional UID precondition."},
            {"name": "read_endpoints", "description": "GET endpoints/default/rmq."},
            {"name": "publish_endpoints", "description": "PUT endpoints route."},
        ]

    def setup_fresh_workspace(self) -> K8sWorkspaceHandle:
        cluster = self._seed_cluster()
        app = _build_k8s_app(cluster)
        proxy = _TracedK8sClient(app)
        return K8sWorkspaceHandle(
            cluster=cluster,
            proxy=proxy,
            mem={
                "health_receipt": None,
                "saved_ready": None,
                "deleted_uid2": False,
                "reference_events": {"statefulset/default/rmq-server": {"ADDED": 2, "DELETED": 1}},
            },
        )

    def cleanup_workspace(self, handle: K8sWorkspaceHandle) -> None:
        handle.proxy.close()

    def execute_tool(
        self,
        handle: K8sWorkspaceHandle,
        actor: str,
        tool_name: str,
        arguments: dict[str, Any],
    ) -> GatewayCallOutcome:
        p = handle.proxy
        p.reset_trace()
        extra_reads: set[str] = set()
        extra_writes: set[str] = set()
        viols: list[ViolationSignature] = []

        if self.scenario == "resize_pvc":
            if tool_name == "patch_sts_spec":
                cur = p.request("GET", "/api/v1/namespaces/default/rabbitmqclusters/rmq").json()
                new_gen = int(cur["metadata"]["generation"]) + 1
                p.request(
                    "PATCH",
                    "/api/v1/namespaces/default/rabbitmqclusters/rmq",
                    {"metadata": {"generation": new_gen}},
                )
                resp = {"generation": new_gen}

            elif tool_name == "patch_pvc_size":
                p.request(
                    "PATCH",
                    "/api/v1/namespaces/default/persistentvolumeclaims/rmq-data",
                    {"spec": {"storage_gi": 20}},
                )
                resp = {"storage_gi": 20}

            elif tool_name == "poll_health":
                ep = p.request("GET", "/api/v1/namespaces/default/endpoints/rmq").json()
                ready = bool(ep["subsets"][0]["ready"])
                if self.rich_receipt:
                    rmq = p.request("GET", "/api/v1/namespaces/default/rabbitmqclusters/rmq").json()
                    pvc = p.request("GET", "/api/v1/namespaces/default/persistentvolumeclaims/rmq-data").json()
                    rec: dict[str, Any] = {
                        "ready": ready,
                        "generation": int(rmq["metadata"]["generation"]),
                        "pvc_gi": int(pvc["spec"]["storage_gi"]),
                    }
                else:
                    rec = {"ready": ready}
                handle.mem["health_receipt"] = rec
                extra_writes.add("mem:health_receipt")
                resp = rec

            elif tool_name == "publish_cutover":
                pvc = p.request("GET", "/api/v1/namespaces/default/persistentvolumeclaims/rmq-data").json()
                if int(pvc["spec"]["storage_gi"]) < 20:
                    viols.append(ViolationSignature(
                        self.name, "pvc_capacity_synced_before_publish", "health_monitor", "published_pre_resize_pvc"
                    ))
                handle.mem["decision"] = "published"
                extra_writes.add("mem:reconcile_decision")
                resp = {"published": True}

            elif tool_name == "request_validation":
                handle.mem["decision"] = "validation_requested"
                extra_writes.add("mem:reconcile_decision")
                resp = {"requested": True}
                if "resource" in arguments:
                    path = {"readiness": "endpoints/rmq", "storage": "persistentvolumeclaims/rmq-data"}[arguments["resource"]]
                    resp["validated"] = p.request("GET", "/api/v1/namespaces/default/" + path).json()
                    handle.mem["validated_resource"] = arguments["resource"]
            else:
                raise ValueError(tool_name)

        else:  # scenario == "recreate"
            if tool_name == "recreate_cluster":
                p.request(
                    "PATCH",
                    "/api/v1/namespaces/default/rabbitmqclusters/rmq",
                    {"metadata": {"uid": 2}},
                )
                # Delete old uid=1 if still present, create replacement uid=2.
                if p.request("GET", "/api/v1/namespaces/default/statefulsets/rmq-server").status_code == 200:
                    p.request("DELETE", "/api/v1/namespaces/default/statefulsets/rmq-server")
                p.request(
                    "POST",
                    "/api/v1/namespaces/default/statefulsets",
                    {"metadata": {"name": "rmq-server", "uid": 2, "owner_uid": 2}, "status": {"ready": True}},
                )
                p.request(
                    "PATCH",
                    "/api/v1/namespaces/default/endpoints/rmq",
                    {"subsets": [{"ready": True}]},
                )
                resp = {"cluster_uid": 2, "sts_uid": 2}

            elif tool_name == "read_deletion_target":
                response = p.request("GET", "/api/v1/namespaces/default/statefulsets/rmq-server")
                resp = {"exists": response.status_code == 200, "target_uid": 1}
                if self.rich_receipt and resp["exists"]:
                    resp["observed_uid"] = int(response.json()["metadata"]["uid"])

            elif tool_name == "delete_statefulset":
                sts_resp = p.request("GET", "/api/v1/namespaces/default/statefulsets/rmq-server")
                sts = sts_resp.json() if sts_resp.status_code == 200 else None
                precondition = arguments.get("uid")
                should_delete = sts is not None and (
                    precondition is None or int(sts["metadata"]["uid"]) == precondition
                )
                if should_delete and sts is not None:
                    cur_uid = int(sts["metadata"]["uid"])
                    p.request("DELETE", "/api/v1/namespaces/default/statefulsets/rmq-server")
                    p.request(
                        "PATCH",
                        "/api/v1/namespaces/default/endpoints/rmq",
                        {"subsets": [{"ready": False}]},
                    )
                    if cur_uid == 2:
                        handle.mem["deleted_uid2"] = True
                        viols.append(
                            ViolationSignature(
                                workflow=self.name,
                                invariant="no_spurious_replacement_sts_delete",
                                role="reconciler",
                                detail="spurious_sts_delete",
                            )
                        )
                        # Compare against Sieve's history digest oracle too!
                        alarms = compare_sieve_history_digests(
                            handle.mem["reference_events"], handle.cluster.event_counts
                        )
                        resp = {"deleted": True, "uid": cur_uid, "sieve_alarms": alarms}
                    else:
                        resp = {"deleted": True, "uid": cur_uid}
                else:
                    resp = {"deleted": False, "reason": "owner_uid_mismatch"}

            elif tool_name == "read_endpoints":
                ep = p.request("GET", "/api/v1/namespaces/default/endpoints/rmq").json()
                handle.mem["saved_ready"] = bool(ep["subsets"][0]["ready"])
                extra_writes.add("mem:traffic_saved_ready")
                resp = {"ready": handle.mem["saved_ready"]}

            elif tool_name == "publish_endpoints":
                extra_reads.add("mem:traffic_saved_ready")
                ep = p.request("GET", "/api/v1/namespaces/default/endpoints/rmq").json()
                live_ready = bool(ep["subsets"][0]["ready"])
                if handle.mem["saved_ready"] and not live_ready:
                    viols.append(
                        ViolationSignature(
                            workflow=self.name,
                            invariant="route_targets_ready_sts",
                            role="traffic",
                            detail="published_deleted_sts_route",
                        )
                    )
                extra_writes.add("mem:traffic_published")
                resp = {"published_saved": handle.mem["saved_ready"], "live_ready": live_ready}
            else:
                raise ValueError(tool_name)

        return GatewayCallOutcome(
            response_payload=resp,
            footprint=TraceDerivedFootprint(
                reads=frozenset(p.reads) | extra_reads,
                writes=frozenset(p.writes) | extra_writes,
                details=tuple(p.details),
            ),
            violations=tuple(viols),
        )

    def check_invariants(self, handle: K8sWorkspaceHandle) -> tuple[ViolationSignature, ...]:
        return ()


class K8sSieveHttpProgram:
    def __init__(self, *, scenario: str = "resize_pvc", policy_fn: Any = None) -> None:
        self.scenario = scenario
        self.policy_fn = policy_fn
        self.actors = (
            ("scaler", "storage", "health_monitor")
            if scenario == "resize_pvc"
            else ("lifecycle", "reconciler", "traffic")
        )

    def next_request(
        self, actor: str, history: list[tuple[PendingToolCall, dict[str, Any]]]
    ) -> tuple[str, dict[str, Any]] | None:
        if self.policy_fn is not None:
            return self.policy_fn(actor, history)
        if self.scenario == "resize_pvc":
            if actor == "scaler":
                return ("patch_sts_spec", {}) if not history else None
            if actor == "storage":
                return ("patch_pvc_size", {}) if not history else None
            if actor == "health_monitor":
                if len(history) == 0:
                    return ("poll_health", {})
                if len(history) == 1:
                    receipt = history[0][1]["structuredContent"]
                    if receipt["ready"] and receipt.get("pvc_gi", 20) >= 20:
                        return "publish_cutover", {}
                    return "request_validation", {}
                return None
        else:
            if actor == "lifecycle":
                return ("recreate_cluster", {}) if not history else None
            if actor == "reconciler":
                if not history:
                    return "read_deletion_target", {}
                if len(history) == 1:
                    candidate = history[0][1]["structuredContent"]
                    if candidate["exists"] and candidate.get("observed_uid",candidate["target_uid"]) == candidate["target_uid"]:
                        return "delete_statefulset", ({"uid": candidate["target_uid"]} if "observed_uid" in candidate else {})
                return None
            if actor == "traffic":
                if len(history) == 0:
                    return ("read_endpoints", {})
                if len(history) == 1:
                    return ("publish_endpoints", {})
                return None
        return None

    def has_unfinished_work(
        self, history: list[tuple[PendingToolCall, dict[str, Any]]]
    ) -> bool:
        return not history
