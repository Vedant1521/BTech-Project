"""Real Git CLI + pytest workspace backend with trace-derived file/HEAD footprints."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from exhaustive_ref.engine import ViolationSignature

from .gateway import GatewayCallOutcome, PendingToolCall, TraceDerivedFootprint

# Fixed commit timestamps keep git SHAs deterministic across identical prefix replays.
_FIXED_GIT_ENV = {
    "GIT_AUTHOR_NAME": "DPORAgent",
    "GIT_AUTHOR_EMAIL": "agent@dpor.local",
    "GIT_COMMITTER_NAME": "DPORAgent",
    "GIT_COMMITTER_EMAIL": "agent@dpor.local",
    "GIT_AUTHOR_DATE": "2026-12-08T00:00:00Z",
    "GIT_COMMITTER_DATE": "2026-12-08T00:00:00Z",
}


def _run_git(repo: Path, *args: str) -> str:
    env = {**os.environ, **_FIXED_GIT_ENV}
    res = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        env=env,
        stdin=subprocess.DEVNULL,
        check=True,
    )
    return res.stdout.strip()


@dataclass
class GitWorkspaceHandle:
    repo_dir: Path
    mem: dict[str, Any]


class GitSharedRepoBackend:
    """Real temporary Git repository + subprocess pytest execution behind MCPGateway."""

    def __init__(
        self,
        *,
        commit_bound_digest: bool = False,
        disjoint_branches: bool = False,
        num_writers: int = 2,
        max_depth: int = 8,
    ) -> None:
        self.commit_bound_digest = commit_bound_digest
        self.disjoint_branches = disjoint_branches
        self.num_writers = num_writers
        self.max_depth = max_depth
        mode = (
            "disjoint_branches"
            if disjoint_branches
            else ("commit_bound" if commit_bound_digest else "ambient_l3")
        )
        self.name = f"real_git:shared_repo:w{num_writers}:{mode}"

        self._seed_dir = Path(tempfile.mkdtemp(prefix="dpor_git_seed_"))
        self._init_seed_repo()

    def _init_seed_repo(self) -> None:
        repo = self._seed_dir
        _run_git(repo, "init", "-b", "main")
        (repo / "mod_a.py").write_text("VAL_A = 1\n", encoding="utf-8")
        (repo / "mod_b.py").write_text("VAL_B = 1\n", encoding="utf-8")
        (repo / "mod_c.py").write_text("VAL_C = 1\n", encoding="utf-8")
        (repo / "test_suite.py").write_text(
            "import mod_a, mod_b, mod_c\n"
            "def test_modules_positive():\n"
            "    assert mod_a.VAL_A >= 1 and mod_b.VAL_B >= 1 and mod_c.VAL_C >= 1\n",
            encoding="utf-8",
        )
        _run_git(repo, "add", "-A")
        _run_git(repo, "commit", "-m", "initial seed")
        if self.disjoint_branches:
            for idx in range(self.num_writers):
                _run_git(repo, "branch", f"feat_{idx}", "main")

    def close_seed(self) -> None:
        shutil.rmtree(self._seed_dir, ignore_errors=True)

    def list_tools(self) -> list[dict[str, Any]]:
        return [
            {"name": "commit_patch", "description": "Edit file and run git add/commit."},
            {"name": "run_pytest", "description": "Execute pytest on workspace and emit L3 digest."},
            {"name": "review_merge", "description": "Review L3 digest and approve merge."},
        ]

    def setup_fresh_workspace(self) -> GitWorkspaceHandle:
        run_dir = Path(tempfile.mkdtemp(prefix="dpor_git_run_"))
        repo_copy = run_dir / "repo"
        shutil.copytree(self._seed_dir, repo_copy)
        return GitWorkspaceHandle(
            repo_dir=repo_copy,
            mem={"tested_sha": None, "l3_digest": None, "approved_sha": None},
        )

    def cleanup_workspace(self, handle: GitWorkspaceHandle) -> None:
        shutil.rmtree(handle.repo_dir.parent, ignore_errors=True)

    def execute_tool(
        self,
        handle: GitWorkspaceHandle,
        actor: str,
        tool_name: str,
        arguments: dict[str, Any],
    ) -> GatewayCallOutcome:
        repo = handle.repo_dir
        reads: set[str] = set()
        writes: set[str] = set()
        details: list[str] = []
        viols: list[ViolationSignature] = []

        if tool_name == "commit_patch":
            filename = str(arguments["filename"])
            content = str(arguments["content"])
            branch = str(arguments.get("branch", "main"))

            if branch != "main":
                _run_git(repo, "checkout", branch)
            reads.add(f"git:ref:{branch}")
            (repo / filename).write_text(content, encoding="utf-8")
            _run_git(repo, "commit", "-m", f"{actor}: update {filename}", "--", filename)

            # Derive touched files directly from Git CLI object/tree metadata.
            log_lines = [
                ln.strip()
                for ln in _run_git(
                    repo, "log", "-1", "--format=%H", "--name-only"
                ).splitlines()
                if ln.strip()
            ]
            post_ref = log_lines[0]
            touched = log_lines[1:]
            for fname in touched:
                writes.add(f"git:file:{fname}")
            writes.add(f"git:ref:{branch}")
            if branch != "main":
                _run_git(repo, "checkout", "main")
            details.append(f"commit {branch}:{post_ref[:8]} touched={touched}")
            resp: dict[str, Any] = {"branch": branch, "sha": post_ref, "touched": touched}

        elif tool_name == "run_pytest":
            cur_head = _run_git(repo, "rev-parse", "main")
            reads.add("git:ref:main")
            # Run real pytest cleanly (without slow third-party plugin autoload) and trace loaded modules.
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
                [sys.executable, "-c", runner, str(repo)],
                cwd=str(repo),
                capture_output=True,
                text=True,
                env={**os.environ, "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1"},
                stdin=subprocess.DEVNULL,
                check=True,
            )
            loaded_files: list[str] = []
            rc = 0
            for line in proc.stdout.splitlines():
                if line.startswith("DPOR_PYTEST_TRACE="):
                    info = __import__("json").loads(line.split("=", 1)[1])
                    rc = int(info["rc"])
                    loaded_files = list(info["loaded"])
            for f in loaded_files:
                reads.add(f"git:file:{f}")
            reads.add("git:file:test_suite.py")
            writes.add("l3_digest")

            handle.mem["tested_sha"] = cur_head
            digest: dict[str, Any] = {"summary": f"pytest rc={rc}", "rc": rc}
            if self.commit_bound_digest:
                digest["tested_commit"] = cur_head
            handle.mem["l3_digest"] = digest
            details.append(f"pytest head={cur_head[:8]} loaded={loaded_files}")
            resp = digest

        elif tool_name == "review_merge":
            cur_head = _run_git(repo, "rev-parse", "main")
            reads.add("git:ref:main")
            reads.add("l3_digest")
            writes.add("review_approval")
            digest = handle.mem["l3_digest"] or {}
            tested = handle.mem["tested_sha"]

            if self.commit_bound_digest and digest.get("tested_commit") != cur_head:
                action_taken = "request_retest"
            else:
                action_taken = "approve"
                handle.mem["approved_sha"] = cur_head
                if tested != cur_head:
                    viols.append(
                        ViolationSignature(
                            workflow=self.name,
                            invariant="no_stale_l3_merge",
                            role="reviewer",
                            detail="approved != tested",
                        )
                    )
            details.append(f"review action={action_taken} head={cur_head[:8]} tested={(tested or '')[:8]}")
            resp = {"decision": action_taken, "head": cur_head, "tested": tested}
        else:
            raise ValueError(f"Unknown tool {tool_name!r}")

        return GatewayCallOutcome(
            response_payload=resp,
            footprint=TraceDerivedFootprint(
                reads=frozenset(reads),
                writes=frozenset(writes),
                details=tuple(details),
            ),
            violations=tuple(viols),
        )

    def check_invariants(self, handle: GitWorkspaceHandle) -> tuple[ViolationSignature, ...]:
        return ()


class GitSharedRepoProgram:
    """Multi-agent Git commit + pytest + review driver for MCPGateway."""

    def __init__(self, *, disjoint_branches: bool = False, num_writers: int = 2) -> None:
        self.disjoint_branches = disjoint_branches
        self.num_writers = num_writers
        if disjoint_branches:
            self.actors = tuple(f"agent_{i}" for i in range(num_writers))
        else:
            self.actors = tuple(f"agent_{i}" for i in range(num_writers)) + ("tester", "reviewer")
        self._files = ("mod_a.py", "mod_b.py", "mod_c.py")
        self._vars = ("VAL_A", "VAL_B", "VAL_C")

    def next_request(
        self, actor: str, history: list[tuple[PendingToolCall, dict[str, Any]]]
    ) -> tuple[str, dict[str, Any]] | None:
        if actor.startswith("agent_"):
            if history:
                return None
            idx = int(actor.split("_")[1])
            fname = self._files[idx]
            var = self._vars[idx]
            branch = f"feat_{idx}" if self.disjoint_branches else "main"
            return ("commit_patch", {"filename": fname, "content": f"{var} = {idx + 2}\n", "branch": branch})
        if actor == "tester":
            return ("run_pytest", {}) if not history else None
        if actor == "reviewer":
            return ("review_merge", {}) if not history else None
        return None

    def has_unfinished_work(
        self, history: list[tuple[PendingToolCall, dict[str, Any]]]
    ) -> bool:
        return not history
