"""Qualify one Figure 2 PASC observation offline from an immutable checkout.

Only the three pinned standard-library feed modules run. Trajectory text is
input data. The alternative order is a projection of the transport boundary.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
from types import ModuleType


REVISION = "ae1ee633e91cdf3716bb6bfc809a54df0977486e"
CASE = "FINAL_results/figure_2/figure_2_example_traj_pasc"
# Git blob IDs from the tree at REVISION. Refuse substituted code or trace data.
BLOBS = {
    CASE + "/agent_0/result.json": "b6c5e618a9afa3c23f2b16aacbb62e1ac202e4a1",
    CASE + "/agent_0/trajectory.json": "953a7b605d983b1878f5142b10806e280d07938f",
    CASE + "/agent_1/result.json": "2576c0d8c7d7b39d99cbe7e1335a28769b555341",
    CASE + "/agent_1/trajectory.json": "161076c52d7ce282b48096849d5e3000cf2cd7bc",
    CASE + "/merge_report.json": "f77658defe33ac69396279c235c6f0d909fcfe35",
    CASE + "/orchestrator.log": "d69c223fac6694646e3372105f63ea95c19d78a9",
    CASE + "/run_state.json": "c0fe2e3d4b31d8ec24d914cabc1aa78aa9eeb8db",
    "LICENSE": "18808367739aa154b8c1ed352e74bf5d383cde06",
    "README.md": "58474141e40e7d6a99c6a249ac38e3218135fca5",
    "pasc/gitops/agent.py": "f734d272e217685bfc8f3516013d69ade29adf56",
    "pasc/gitops/orchestrator.py": "a0f68add96f15147700fbab2d3899eafa0276626",
    "pasc/gitops/output_digest.py": "1d1d05b7659f0b1f638fe76246fbb74afcf4d6a8",
    "pasc/gitops/peer_activity.py": "d88fa41abfc8c3bd2ab8c21e06deb000c5350d23",
    "pasc/gitops/run_state.py": "3152fbcff8f4e97b2c6dec395a3217cc399d5f13",
    "pasc/gitops/workspace.py": "18142dba3d2d9019ab97bea0b249f123438142e7",
}


def verified_blobs(root):
    data = {}
    for name, expected in BLOBS.items():
        raw = (root / name).read_bytes()
        identity = hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()
        if identity != expected:
            raise ValueError(f"Git blob mismatch for {name}: {identity} (expected {expected})")
        data[name] = raw
    return data


def feed_module(data, name):
    key = f"pasc/gitops/{name}.py"
    module = ModuleType(f"_pasc_pinned_{name}")
    sys.modules[module.__name__] = module  # dataclasses resolves postponed annotations here
    exec(compile(data[key], key, "exec"), module.__dict__)
    return module


def require(condition, message):
    if not condition:
        raise ValueError(message)


class NoNewCommits:
    """The observed digest-only feed has no new peer commit at this boundary."""
    def consume_peer_commits(self, viewer, peer):
        return []


def check_delivery_orders(builder_type, board_type, workers, producer, viewer, digest):
    def replay(publish_first):
        board = board_type()
        builder = builder_type(NoNewCommits(), digest_getter=board.get, digest_clearer=board.clear,
                               all_agent_ids=tuple(workers))
        if publish_first:
            board.set(producer, digest)
        first = builder.build_for(viewer)
        if not publish_first:
            board.set(producer, digest)
        return [first, builder.build_for(viewer), builder.build_for(viewer)]

    return replay(True), replay(False)


def qualify(root: Path):
    data = verified_blobs(root)

    def record(name):
        return json.loads(data[f"{CASE}/{name}"])

    log = data[f"{CASE}/orchestrator.log"].decode().splitlines()
    report = record("merge_report.json")
    workers = sorted(report["agent_results"])
    require(len(workers) == 2 and report["workspace_mode"] == "shared", "Expected a shared two-worker run")
    sessions = {worker: record(f"{worker}/trajectory.json") for worker in workers}
    for worker, session in sessions.items():
        require(session["instance_id"] == report["instance_id"], "Instance mismatch")
        require(record(f"{worker}/result.json")["exit_status"] == "Submitted", "Incomplete worker")
    commit = report["commit_history"][0]
    editor = commit["agent_id"]
    producer = next(w for w in workers if w != editor)
    producer_msgs = sessions[producer]["messages"]
    viewer_msgs = sessions[editor]["messages"]
    commit_line = next(i for i, line in enumerate(log) if "event=commit" in line and commit["sha"][:8] in line)
    commit_feed = next(i for i, m in enumerate(producer_msgs) if m["role"] in {"tool", "user"}
                       and f'[{commit["sha"][:8]}]' in m["content"])
    publish = next(i for i, line in enumerate(log) if f"agent_id={producer} event=digest_published" in line)
    inject = next(i for i, line in enumerate(log[publish + 1:], publish + 1)
                  if f"agent_id={editor} event=peer_activity_injected" in line)
    require(commit_line < publish < inject, "Unexpected commit / publish / injection order")
    rc = int(re.search(r"\brc=(-?\d+)", log[publish])[1])
    index, observation = next((i, m) for i, m in enumerate(producer_msgs)
                              if m["role"] == "tool" and m.get("extra", {}).get("returncode") == rc)
    tool = re.search(r"<output>(.*?)</output>", observation["content"], re.S)
    require(tool and rc != 0, "Missing observed failing tool result")
    # DigestPublisher parses textual bash blocks. Native function-call messages
    # in this prefix have empty textual content, as recorded by the producer.
    request = next(m for m in reversed(producer_msgs[:index]) if m["role"] == "assistant")
    require(request["content"] == "", "Expected the recorded function-call form")
    extractor = feed_module(data, "output_digest").OutputDigestExtractor()
    digest = extractor.extract("", tool[1], rc)
    require(digest and len(digest.encode()) == int(re.search(r"bytes=(\d+)", log[publish])[1]),
            "Producer digest disagrees with log")
    marker = f"[Peer recent activity: {producer}]"
    index_view, message = next((i, m) for i, m in enumerate(viewer_msgs)
                               if m["role"] in {"tool", "user"} and marker in m["content"])
    native_block = next(block for block in re.findall(r"<peer_activity>.*?</peer_activity>\n?", message["content"], re.S)
                        if marker in block)
    board_type = feed_module(data, "run_state").DigestBoard
    builder_type = feed_module(data, "peer_activity").PeerActivityBuilder

    recorded, alternative = check_delivery_orders(builder_type, board_type, workers, producer, editor, digest)
    require(recorded == [native_block, "", ""], "Native one-shot bytes differ from recipient trace")
    require(alternative == ["", native_block, ""], "Delivery-order projection failed")
    require(len(native_block.encode()) == int(re.search(r"bytes=(\d+)", log[inject])[1]),
            "Recipient block length disagrees with native log")
    require(message["role"] == log[inject].split("role=")[-1], "Recipient role differs")
    later_pass = next(i for i, m in enumerate(viewer_msgs[index_view + 1:], index_view + 1)
                      if m["role"] == "tool" and any(marker in block and "2 passed" in block
                          for block in re.findall(r"<peer_activity>.*?</peer_activity>", m["content"], re.S)))
    state_keys = sorted(record("run_state.json"))
    return {"revision": REVISION, "verified_blobs": len(data), "instance": report["instance_id"],
            "base_commit": report["base_commit"], "workers": workers,
            "commits_in_archive": len(report["commit_history"]), "recorded_heads": report["head_commits"],
            "first_commit": commit["sha"], "first_commit_log_line": commit_line + 1,
            "first_commit_seen_by": producer, "commit_feed_message_index": commit_feed,
            "digest_producer": producer, "source_message_index": index, "tool_returncode": rc,
            "recipient": editor, "recipient_message_index": index_view, "recipient_role": message["role"],
            "peer_selected_two_pass_feed_index": later_pass, "digest_log_line": publish + 1, "feed_log_line": inject + 1, "digest_bytes": len(digest.encode()),
            "feed_sha256": hashlib.sha256(native_block.encode()).hexdigest(), "feed_bytes": len(native_block.encode()),
            "publish_then_sample_bytes": [len(x.encode()) for x in recorded],
            "sample_then_publish_bytes": [len(x.encode()) for x in alternative],
            "persisted_run_state_keys": state_keys,
            "evidence": "native recorded observation; alternate transport order adapted; full native fork unqualified"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pasc_checkout", type=Path, help=f"PASC checkout or byte-exact subset at {REVISION}")
    args = parser.parse_args()
    print(json.dumps(qualify(args.pasc_checkout), indent=2))


if __name__ == "__main__":
    main()
