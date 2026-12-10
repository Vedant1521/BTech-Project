"""Independent scheduling guards and transition monitors for development worlds.

Both engines execute the neutral domain effects. The exhaustive scheduler computes
legal choices and signatures independently from the traced model's implementations.
"""
from workflow_specs import heldout as world
from .engine import ViolationSignature


class Reference:
    def step(self, before, actor, action):
        after, receipt, _ = super().step(before, actor, action)
        signals = self.monitor(before, after, actor, action, receipt)
        return after, receipt, tuple(ViolationSignature(self.name,*v) for v in signals)

    def monitor(self, before, after, actor, action, receipt):
        return ()

H1SeqState = world.H1SeqState

H1BatchState = world.H1BatchState

H1AdvisorySetState = world.H1AdvisorySetState

H1ContendedState = world.H1ContendedState

H1FleetProbeState = world.H1FleetProbeState

H2HandoffState = world.H2HandoffState

H3aSieveOpsState = world.H3aSieveOpsState

H3bPascGitState = world.H3bPascGitState

class H1SequentialControlWorkflow(Reference,world.H1SequentialControlWorkflow):
    def enabled_actions(self,s):
        steps = [(f"shard_{i}", f"S{i}_drain_seq") for i in range(self.num_shards)]
        return (steps + [("planner","P_finalize_fleet")])[s.stage:s.stage+1]


class H1IndependentBatchWorkflow(Reference,world.H1IndependentBatchWorkflow):
    def enabled_actions(self,s):
        return [(f"shard_{i}", f"S{i}_{'commit' if n else 'stage'}_drain")
                for i,n in enumerate(s.progress) if n < self.steps_per_shard]

    def monitor(self,b,a,actor,action,reply):
        if self.faulty_shard0 and b.progress[0] < self.steps_per_shard == a.progress[0]:
            yield "shard0_quorum_preserved","shard_0","drained_below_floor"


class H1SharedAdvisorySetWorkflow(Reference,world.H1SharedAdvisorySetWorkflow):
    def enabled_actions(self,s):
        writers = [(f"adv_{i}",f"W{i}_post_advisory") for i,v in enumerate(s.writers_done) if not v]
        return writers + ([] if s.reader_done else [("planner","R_summarize_advisories")])

    def monitor(self,b,a,actor,action,reply):
        if self.bug_on_partial_read and not b.reader_done and a.reader_done and set(a.reader_saw)=={"Z1"}:
            yield "no_single_Z1_partial_snapshot","planner","partial_snapshot"


class H1AllContendedWorkflow(Reference,world.H1AllContendedWorkflow):
    def enabled_actions(self,s):
        writers = [(f"writer_{i}",f"W{i}_append_global") for i,v in enumerate(s.writers_done) if not v]
        return writers + ([] if s.monitor_done else [("monitor","M_audit_log")])


def permitted(rows):
    return [(actor,action) for guard,actor,action in rows if guard]


class H1FleetReceiptWorkflow(Reference,world.H1FleetReceiptWorkflow):
    def enabled_actions(self,s):
        return permitted((
            (not s.drain_done,"pool_drain","E1_drain_west_b"),
            (not s.scale_done,"pool_scale","E2_stage_east_d"),
            (s.drain_done and s.scale_done and not s.decided,"controller","M_decide_fleet"),
            (not self.probe_only and s.decided and not s.refresh_done and
             (s.controller_action or "").startswith("request_validation"),"controller","R_execute_failover")))

    def monitor(self,b,a,actor,action,reply):
        if not b.decided and a.decided and b.west_a_degraded and "west-a" in (a.published_route or ()):
            yield "degraded_pool_must_failover","controller","missed_degraded_pool"


class H2HandoffApprovalWorkflow(Reference,world.H2HandoffApprovalWorkflow):
    def enabled_actions(self,s):
        return permitted(((not s.p2_done,"producer_2","P2_push_r2"),
                          (not s.approved,"approver","V_approve_artifact"),
                          (not s.metadata_ready,"producer_3","P3_publish_sbom"),
                          (not s.consumer_done and all((s.approved,s.metadata_ready,s.p2_done)),"consumer","C_consume_receipt"),
                          (s.consumer_done and not s.retry_done,"producer_1","P1_retry_handoff")))

    def monitor(self,b,a,actor,action,reply):
        if a.released_count>b.released_count:
            if b.released_count:
                yield "at_most_once_release","consumer","duplicate_release"
            elif a.released_revs[-1] != b.approved_rev:
                yield "released_matches_approved_revision","consumer","released != approved"


class H3aSieveOpsWorkflow(Reference,world.H3aSieveOpsWorkflow):
    def enabled_actions(self,s):
        scale = self.scenario == "scaleup_scaledown"
        return permitted(((not s.scaler_done,"scaler","S_scale_replicas" if scale else "S_update_sts_spec"),
                          (not s.storage_done,"storage","V_provision_standby_pvc" if scale else "V_expand_pvc"),
                          (not s.health_read_done,"health_monitor","H_poll_health"),
                          (s.health_read_done and not s.decided,"health_monitor","H_decide_reconcile")))

    def monitor(self,b,a,actor,action,reply):
        if not b.decided and a.decided and (a.action_taken or "").startswith("publish:"):
            if not b.cluster_ready:
                yield "no_stale_ready_publish","health_monitor","published_stale_ready"
            elif self.scenario == "resize_pvc" and b.pvc_gi != 20 and a.action_taken=="publish:status_ready":
                yield "pvc_capacity_synced_before_publish","health_monitor","published_pre_resize_pvc"


class H3bPascGitWorkflow(Reference,world.H3bPascGitWorkflow):
    def enabled_actions(self,s):
        flags = (s.writer0_done,s.writer1_done,s.writer2_done)
        writers = [(f"agent_{i}",f"E{i}_lock_commit_{name}") for i,name in enumerate(("module","config","utils")) if not flags[i]]
        return writers + permitted(((not s.test_done,"tester","T_run_l3_pytest"),
                                   (s.test_done and all(flags) and not s.reviewed,"reviewer","R_review_patch")))

    def monitor(self,b,a,actor,action,reply):
        if not b.reviewed and a.reviewed and a.review_decision.startswith("approve:") and b.tested_sha != b.head_sha:
            yield "no_stale_l3_merge","reviewer","approved != tested"
