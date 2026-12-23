"""Pluggable real-world EffectBackends (Git/PASC, K8s/Sieve, MCP) for StagedWorkflow."""
from __future__ import annotations

from copy import deepcopy
import ast
import copy
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from typing import Any

from external_cases.sieve_qualify import compare_sieve_history_digests
from exhaustive_ref.engine import ViolationSignature


class GitStagedBackend:
    """Git working-tree / branch / L3 digest backend pluggable into StagedWorkflow."""

    revision = "git-worktree-staged/1"
    is_instrumented = True
    monitor_key_prefix = "world"
    monitor_key_aliases = {
        "tested_sha": "tested_sha",
        "l3_digest": "l3_digest",
        "world.branches.main": "git:ref:main",
    }

    def __init__(self, *, commit_bound_digest: bool = False, verify_real_git: bool = False) -> None:
        self.commit_bound_digest = commit_bound_digest
        self.verify_real_git = verify_real_git
        self.tools = [
            {
                "name": "commit_patch",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "path": {"type": "string", "minLength": 1},
                        "content": {"type": "string"},
                        "branch": {"type": "string"},
                    },
                    "required": ["path", "content"],
                    "additionalProperties": False,
                },
                "return_schema": {"type": "object", "required": ["head", "branch"]},
            },
            {
                "name": "run_tests",
                "inputSchema": {
                    "type": "object",
                    "properties": {"paths": {"type": "array", "items": {"type": "string"}}},
                    "additionalProperties": False,
                },
                "return_schema": {"type": "object", "required": ["summary", "rc"]},
            },
            {
                "name": "read_review",
                "inputSchema": {
                    "type": "object",
                    "properties": {"branch": {"type": "string"}},
                    "additionalProperties": False,
                },
                "return_schema": {"type": "object", "required": ["head", "digest"]},
            },
            {
                "name": "approve_merge",
                "inputSchema": {
                    "type": "object",
                    "properties": {"head": {"type": "string"}, "branch": {"type": "string"}},
                    "required": ["head"],
                    "additionalProperties": False,
                },
                "return_schema": {"type": "object", "required": ["approved", "head"]},
            },
            {
                "name": "request_retest",
                "inputSchema": {
                    "type": "object",
                    "properties": {"reason": {"type": "string"}},
                    "additionalProperties": False,
                },
                "return_schema": {"type": "object", "required": ["retest_requested"]},
            },
        ]

    @staticmethod
    def initial_world(files: dict[str, str] | None = None) -> dict[str, Any]:
        init_files = dict(files or {"mod_a.py": "VAL_A = 1\n", "mod_b.py": "VAL_B = 1\n"})
        init_sha = hashlib.sha1(repr(sorted(init_files.items())).encode("utf-8")).hexdigest()[:12]
        return {
            "files": init_files,
            "branches": {"main": init_sha},
            "branch_files": {},
            "tested_sha": init_sha,
            "l3_digest": None,
            "approved_sha": None,
            "retest_requested": False,
        }

    def lock_group_for(self, name: str, args: dict[str, Any]) -> str | None:
        if name == "commit_patch" and args.get("branch", "main") == "main":
            return "pasc_main_step_lock"
        return None

    def _compute_real_tree_sha(self, files: dict[str, str]) -> str:
        tmp = Path(tempfile.mkdtemp(prefix="dpor_staged_git_"))
        try:
            env = {
                **os.environ,
                "GIT_AUTHOR_NAME": "DPOR",
                "GIT_AUTHOR_EMAIL": "dpor@local",
                "GIT_COMMITTER_NAME": "DPOR",
                "GIT_COMMITTER_EMAIL": "dpor@local",
                "GIT_AUTHOR_DATE": "2026-12-08T00:00:00Z",
                "GIT_COMMITTER_DATE": "2026-12-08T00:00:00Z",
            }
            subprocess.run(["git", "-C", str(tmp), "init", "-q"], env=env, check=True, stdin=subprocess.DEVNULL)
            for rel, txt in files.items():
                fp = tmp / rel
                fp.parent.mkdir(parents=True, exist_ok=True)
                fp.write_text(txt, encoding="utf-8")
            subprocess.run(["git", "-C", str(tmp), "add", "-A"], env=env, check=True, stdin=subprocess.DEVNULL)
            return subprocess.check_output(["git", "-C", str(tmp), "write-tree"], env=env, text=True).strip()[:12]
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def _run_staged_workspace_tests(
        self, files: dict[str, str], *, branch: str = "main", paths: list[str] | None = None
    ) -> tuple[dict[str, Any], set[str]]:
        target_paths = sorted(paths) if paths else sorted(p for p in files if p.endswith(".py"))
        checked_reads: set[str] = set()
        for p in target_paths:
            if p not in files:
                return {"summary": f"missing target {p}", "rc": 1}, {f"git:file:{branch}:{p}"}

        if "test_suite.py" in files:
            tmp = Path(tempfile.mkdtemp(prefix="dpor_staged_pytest_"))
            try:
                for rel, content in files.items():
                    fp = tmp / rel
                    fp.parent.mkdir(parents=True, exist_ok=True)
                    fp.write_text(content, encoding="utf-8")
                runner = (
                    "import json, pathlib, sys, pytest\n"
                    "repo = pathlib.Path(sys.argv[1]).resolve()\n"
                    "rc = pytest.main(['-q', '-p', 'no:cacheprovider', str(repo / 'test_suite.py')])\n"
                    "loaded = sorted(\n"
                    "    str(pathlib.Path(m.__file__).resolve().relative_to(repo)).replace('\\\\', '/')\n"
                    "    for m in list(sys.modules.values())\n"
                    "    if getattr(m, '__file__', None) and repo in pathlib.Path(m.__file__).resolve().parents\n"
                    ")\n"
                    "print('DPOR_PYTEST_TRACE=' + json.dumps({'rc': rc, 'loaded': loaded}))\n"
                )
                proc = subprocess.run(
                    [sys.executable, "-c", runner, str(tmp)],
                    cwd=str(tmp),
                    capture_output=True,
                    text=True,
                    env={**os.environ, "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1"},
                    stdin=subprocess.DEVNULL,
                    timeout=30,
                )
                rc = int(proc.returncode)
                loaded_files: list[str] = []
                for line in proc.stdout.splitlines():
                    if line.startswith("DPOR_PYTEST_TRACE="):
                        info = json.loads(line.split("=", 1)[1])
                        rc = int(info["rc"])
                        loaded_files = list(info["loaded"])
                for lf in loaded_files:
                    checked_reads.add(f"git:file:{branch}:{lf}")
                checked_reads.add(f"git:file:{branch}:test_suite.py")
                summary = f"pytest rc={rc}"
                return {"summary": summary, "rc": rc}, checked_reads
            finally:
                shutil.rmtree(tmp, ignore_errors=True)

        # Without a test_suite.py, compile & AST-evaluate every target module rather than faking passed=0!
        failed: list[str] = []
        for fname in target_paths:
            checked_reads.add(f"git:file:{branch}:{fname}")
            src_txt = files[fname]
            try:
                compile(src_txt, fname, "exec")
                tree = ast.parse(src_txt, filename=fname)
                for node in tree.body:
                    if isinstance(node, ast.Assert):
                        ns: dict[str, Any] = {}
                        exec(compile(src_txt, fname, "exec"), ns, ns)
                        break
            except Exception as exc:  # noqa: BLE001
                failed.append(f"{fname}:{type(exc).__name__}")
        rc = 1 if failed else 0
        summary = f"pytest: failed ({', '.join(failed)})" if failed else "pytest: passed"
        return {"summary": summary, "rc": rc}, checked_reads

    def commit(self, world: dict[str, Any], name: str, args: dict[str, Any]) -> tuple[dict[str, Any], Any, dict[str, Any]]:
        w = deepcopy(world)
        reads: set[str] = set()
        writes: set[str] = set()
        globs: set[str] = set()
        if name == "commit_patch":
            path = str(args["path"])
            branch = str(args.get("branch", "main"))
            if branch == "main":
                w["files"][path] = str(args["content"])
                tree_src = w["files"]
            else:
                bmap = dict(w.setdefault("branch_files", {}).get(branch, w["files"]))
                bmap[path] = str(args["content"])
                w["branch_files"][branch] = bmap
                tree_src = bmap
            head = (
                self._compute_real_tree_sha(tree_src)
                if self.verify_real_git
                else hashlib.sha1(f"{branch}:{sorted(tree_src.items())}".encode("utf-8")).hexdigest()[:12]
            )
            w["branches"][branch] = head
            reads.update((f"git:ref:{branch}", f"git:file:{branch}:{path}"))
            writes.update((f"git:ref:{branch}", f"git:file:{branch}:{path}"))
            return w, {"head": head, "branch": branch}, {"read": reads, "write": writes, "glob": globs}

        if name == "run_tests":
            paths = args.get("paths")
            if paths:
                for p in paths:
                    reads.add(f"git:file:main:{p}")
            else:
                globs.add("git:file:main:*")
                reads.add("git:file:main:*")
            reads.add("git:ref:main")
            writes.update(("l3_digest", "tested_sha"))
            head = w["branches"]["main"]
            w["tested_sha"] = head
            digest, exec_reads = self._run_staged_workspace_tests(w["files"], branch="main", paths=paths)
            reads.update(exec_reads)
            if self.commit_bound_digest:
                digest["tested_commit"] = head
            w["l3_digest"] = digest
            return w, digest, {"read": reads, "write": writes, "glob": globs}

        if name == "read_review":
            branch = str(args.get("branch", "main"))
            reads.update((f"git:ref:{branch}", "l3_digest"))
            return w, {"head": w["branches"].get(branch, ""), "digest": w["l3_digest"]}, {"read": reads, "write": writes}

        if name == "approve_merge":
            branch = str(args.get("branch", "main"))
            cur_head = w["branches"].get(branch, "")
            reads.update((f"git:ref:{branch}", "l3_digest"))
            writes.add("approved_sha")
            approved = args["head"] == cur_head
            if approved:
                w["approved_sha"] = cur_head
            return w, {"approved": approved, "head": cur_head}, {"read": reads, "write": writes}

        if name == "request_retest":
            writes.add("retest_requested")
            w["retest_requested"] = True
            return w, {"retest_requested": True, "reason": args.get("reason", "")}, {"read": reads, "write": writes}

        raise KeyError(name)


def git_stale_merge_monitor(world: Any, actor: str, call: dict[str, Any], result: Any) -> tuple[ViolationSignature, ...]:
    if call["name"] == "approve_merge" and result.get("approved"):
        if world["tested_sha"] != world["branches"]["main"]:
            return (
                ViolationSignature(
                    workflow="git_staged",
                    invariant="no_stale_l3_merge",
                    role=actor,
                    detail="approved != tested",
                ),
            )
    return ()


class K8sStagedBackend:
    """Kubernetes canonical resource object store + Sieve event oracle for StagedWorkflow."""

    revision = "k8s-canonical-staged/1"
    is_instrumented = True
    monitor_key_prefix = "world"
    monitor_key_aliases = {
        "world.objects.pvc/rmq-data": "k8s:pvc/rmq-data#spec",
        "world.objects.sts/rmq": "k8s:sts/rmq#generation",
    }

    def __init__(self, *, rich_receipt: bool = False) -> None:
        self.rich_receipt = rich_receipt
        self.tools = [
            {
                "name": "patch_resource",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "key": {"type": "string", "minLength": 1},
                        "spec": {"type": "object"},
                        "bump_gen": {"type": "boolean"},
                    },
                    "required": ["key", "spec"],
                    "additionalProperties": False,
                },
                "return_schema": {"type": "object", "required": ["key", "rv", "generation"]},
            },
            {
                "name": "poll_health",
                "inputSchema": {
                    "type": "object",
                    "properties": {"key": {"type": "string", "minLength": 1}},
                    "required": ["key"],
                    "additionalProperties": False,
                },
                "return_schema": {"type": "object", "required": ["key", "ready"]},
            },
            {
                "name": "reconcile_cutover",
                "inputSchema": {
                    "type": "object",
                    "properties": {"action": {"type": "string"}},
                    "required": ["action"],
                    "additionalProperties": False,
                },
                "return_schema": {"type": "object", "required": ["action"]},
            },
        ]

    @staticmethod
    def initial_world() -> dict[str, Any]:
        return {
            "objects": {
                "sts/rmq": {"uid": 1, "rv": 1, "generation": 1, "spec": {"replicas": 1}, "status": {"ready": True}},
                "pvc/rmq-data": {"uid": 10, "rv": 1, "generation": 1, "spec": {"gi": 10}, "status": {"ready": True, "gi": 10}},
            },
            "events": {"sts/rmq": {"ADDED": 1, "DELETED": 0}, "pvc/rmq-data": {"ADDED": 1, "DELETED": 0}},
            "reference_events": {"sts/rmq": {"ADDED": 1, "DELETED": 0}, "pvc/rmq-data": {"ADDED": 1, "DELETED": 0}},
            "cutover_done": False,
        }

    def commit(self, world: dict[str, Any], name: str, args: dict[str, Any]) -> tuple[dict[str, Any], Any, dict[str, Any]]:
        w = deepcopy(world)
        objs = w["objects"]
        if name == "patch_resource":
            k = str(args["key"])
            obj = dict(objs[k])
            obj["spec"] = {**obj["spec"], **args["spec"]}
            obj["rv"] += 1
            if args.get("bump_gen", True):
                obj["generation"] += 1
            if "gi" in args["spec"]:
                obj["status"] = {**obj["status"], "gi": args["spec"]["gi"]}
            objs[k] = obj
            w["events"].setdefault(k, {"ADDED": 0, "DELETED": 0})
            return (
                w,
                {"key": k, "rv": obj["rv"], "generation": obj["generation"]},
                {"read": {f"k8s:{k}#rv"}, "write": {f"k8s:{k}#spec", f"k8s:{k}#rv", f"k8s:{k}#generation"}},
            )
        if name == "poll_health":
            k = str(args["key"])
            if self.rich_receipt:
                reads = {f"k8s:{k}#status", f"k8s:{k}#generation", "k8s:pvc/rmq-data#spec"}
                payload = {
                    "key": k,
                    "ready": objs[k]["status"]["ready"],
                    "generation": objs[k]["generation"],
                    "pvc_gi": objs["pvc/rmq-data"]["spec"]["gi"],
                }
            else:
                reads = {f"k8s:{k}#status"}
                payload = {"key": k, "ready": objs[k]["status"]["ready"]}
            return w, payload, {"read": reads, "write": set()}
        if name == "reconcile_cutover":
            w["cutover_done"] = True
            return (
                w,
                {"action": args["action"]},
                {"read": {"k8s:sts/rmq#generation", "k8s:pvc/rmq-data#spec"}, "write": {"k8s:cutover"}},
            )
        raise KeyError(name)


def k8s_sieve_monitor(world: Any, actor: str, call: dict[str, Any], result: Any) -> tuple[ViolationSignature, ...]:
    if call["name"] == "reconcile_cutover" and result.get("action") == "publish_cutover":
        objs = world["objects"]
        alarms = compare_sieve_history_digests(world["reference_events"], world["events"])
        if objs["pvc/rmq-data"]["spec"]["gi"] < 20 or alarms:
            return (
                ViolationSignature(
                    workflow="k8s_staged",
                    invariant="cutover_after_pvc_resize_and_no_sieve_alarm",
                    role=actor,
                    detail="premature_cutover",
                ),
            )
    return ()


class MCPStagedBackend:
    """Wrap any `BackendAdapter` or JSON-RPC server into an EffectBackend for StagedWorkflow.

    If the adapter has `export_state(handle)`, its keys are placed at the top level of the
    world, next to `applied_calls`, so monitors and reply mutators can read them.

    Violations the adapter reports, from a call or from `check_invariants`, are passed on as
    `MCPGateway` does. `check_invariants` reads state that no footprint shows, so the adapter
    must declare `invariant_reads` (footprint names, empty if it checks nothing). Without
    that, every step is treated as uninstrumented and DPOR keeps all orders.
    """

    # Exported keys must use the adapter's own footprint names (`mem:<key>`). Otherwise a
    # monitor read never conflicts with the tool write it depends on, and DPOR can skip it.
    monitor_key_prefix = "mem"
    monitor_key_sep = ":"

    def __init__(self, adapter: Any, *, is_instrumented: bool | None = None) -> None:
        self.adapter = adapter
        # v3: steps report adapter violations, so certificates cached under v2 must not be reused.
        self.revision = f"mcp-adapter/v3/{getattr(adapter, 'name', 'custom')}"
        self.is_instrumented = bool(getattr(adapter, "is_instrumented", True)) if is_instrumented is None else is_instrumented
        self.check_invariants = getattr(adapter, "check_invariants", None)
        declared = getattr(adapter, "invariant_reads", None if self.check_invariants else ())
        self.invariant_reads = frozenset(declared or ())
        self.is_instrumented = self.is_instrumented and declared is not None
        self.tools = [
            {
                "name": t["name"],
                "inputSchema": copy.deepcopy(
                    t.get("inputSchema")
                    or t.get("parameters")
                    or {"type": "object", "additionalProperties": True}
                ),
                "return_schema": copy.deepcopy(t.get("return_schema") or {"type": "object"}),
            }
            for t in adapter.list_tools()
        ]

    def commit(self, world: dict[str, Any], name: str, args: dict[str, Any]) -> tuple[dict[str, Any], Any, dict[str, Any]]:
        actor = str(world.get("active_actor", "mcp_caller"))
        return self.commit_for_actor(world, actor, name, args)

    def commit_for_actor(
        self, world: dict[str, Any], actor: str, name: str, args: dict[str, Any]
    ) -> tuple[dict[str, Any], Any, dict[str, Any]]:
        # Replay all committed adapter calls deterministically on a fresh workspace without leaking actor tokens!
        history = list(world.get("applied_calls", []))
        handle = self.adapter.setup_fresh_workspace()
        try:
            for prev_actor, prev_name, prev_args in history:
                self.adapter.execute_tool(handle, prev_actor, prev_name, prev_args)
            outcome = self.adapter.execute_tool(handle, actor, name, args)
            export_state = getattr(self.adapter, "export_state", None)
            state = export_state(handle) if export_state is not None else {}
            broken = self.check_invariants(handle) if self.check_invariants else ()
        finally:
            self.adapter.cleanup_workspace(handle)
        if "applied_calls" in state:
            raise ValueError("Adapter state key 'applied_calls' is reserved by MCPStagedBackend")
        new_world = {**state, "applied_calls": history + [[actor, name, args]]}
        fp = outcome.footprint
        access = {
            "read": set(fp.reads),
            "write": set(fp.writes),
            "glob": set(fp.globs),
            "guard_read": set(fp.guard_reads),
            "monitor_read": set(fp.monitor_reads) | self.invariant_reads,
            "coarse_read": set(fp.coarse_reads or fp.reads | fp.globs),
            "coarse_write": set(fp.coarse_writes or fp.writes),
            "deliveries": list(fp.deliveries),
            "violations": (*outcome.violations, *broken),
            "instrumented": bool(fp.instrumented),
        }
        return new_world, outcome.response_payload, access
