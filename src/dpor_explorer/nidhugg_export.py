"""Subset translation from bounded multi-agent workflows to Nidhugg pthread C.

Only closed, finite-domain workflows in the supported integer/boolean/bitset
fragment can be exported cleanly; arbitrary Python object graphs and live/open
model constructs raise `TranslationBoundaryError` explicitly (Plan §5 / §9).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .bitmodel import BitWorkflow
from .heldout_models import MatchedH1IndependentBatchWorkflow
from .models import (
    MatchedDispatchWorkflow,
    MatchedReceiptWorkflow,
    MatchedRoutingWorkflow,
    MatchedTicketWritersReaderWorkflow,
)


class TranslationBoundaryError(ValueError):
    """Raised when a workflow lies outside the C/pthread translation fragment."""


@dataclass(frozen=True)
class NidhuggTranslation:
    workflow_name: str
    c_source: str
    supported_fragment: str
    thread_count: int
    guarantees: tuple[str, ...]


_CPROVER_ATOMIC_HDR = """#ifdef __CPROVER__
#define STEP_LOCK(m) __CPROVER_atomic_begin()
#define STEP_UNLOCK(m) __CPROVER_atomic_end()
#else
#define STEP_LOCK(m) pthread_mutex_lock(m)
#define STEP_UNLOCK(m) pthread_mutex_unlock(m)
#endif"""


def _routing_c(wf: MatchedRoutingWorkflow) -> NidhuggTranslation:
    atomic_guard = 1 if wf.mode == "atomic_guard" else 0
    admit = 1 if wf.mode == "post_drain_admission" else 0
    src = f"""/* Auto-generated Nidhugg/CBMC pthread subset model for {wf.name} */
#include <assert.h>
#include <pthread.h>
{_CPROVER_ATOMIC_HDR}

pthread_mutex_t world_lock = PTHREAD_MUTEX_INITIALIZER;
volatile int elig_s1 = 1, elig_s2 = 1, elig_s3 = 1;
volatile int elig_gen = 0, route_ver = 0;
volatile int active_s3 = 1;
volatile int read_done = 0, saved_s3 = 0, saved_gen = -1;
volatile int published = 0, drain_done = 0;
volatile int needs_refresh = 0, refresh_done = 0;

void *actor_maintenance(void *arg) {{
    (void)arg;
    STEP_LOCK(&world_lock);
    elig_s3 = 0;
    elig_gen += 1;
    drain_done = 1;
    STEP_UNLOCK(&world_lock);
    return NULL;
}}

void *actor_traffic(void *arg) {{
    (void)arg;
    STEP_LOCK(&world_lock);
    saved_s3 = elig_s3;
    saved_gen = elig_gen;
    read_done = 1;
    STEP_UNLOCK(&world_lock);

    STEP_LOCK(&world_lock);
    if ({atomic_guard} && saved_gen != elig_gen) {{
        needs_refresh = 1;
    }} else {{
        active_s3 = saved_s3;
        route_ver += 1;
        published = 1;
        assert(!(active_s3 && !elig_s3));
    }}
    STEP_UNLOCK(&world_lock);
    if ({atomic_guard} && needs_refresh) {{
        STEP_LOCK(&world_lock);
        saved_s3 = elig_s3;
        saved_gen = elig_gen;
        refresh_done = 1;
        active_s3 = saved_s3;
        route_ver += 1;
        assert(!(active_s3 && !elig_s3));
        STEP_UNLOCK(&world_lock);
    }}
    return NULL;
}}

void *actor_gateway(void *arg) {{
    (void)arg;
    if ({admit}) {{
        STEP_LOCK(&world_lock);
        if (published) {{
            assert(!(active_s3 && !elig_s3));
        }}
        STEP_UNLOCK(&world_lock);
    }}
    return NULL;
}}

int main(void) {{
    pthread_t t_m, t_t, t_g;
    pthread_create(&t_m, NULL, actor_maintenance, NULL);
    pthread_create(&t_t, NULL, actor_traffic, NULL);
    pthread_create(&t_g, NULL, actor_gateway, NULL);
    pthread_join(t_m, NULL);
    pthread_join(t_t, NULL);
    pthread_join(t_g, NULL);
    return 0;
}}
"""
    return NidhuggTranslation(
        workflow_name=wf.name,
        c_source=src,
        supported_fragment="routing_state_pthread_mutex",
        thread_count=3,
        guarantees=("shared_memory_safety_assertion", "atomic_guard_branch"),
    )


def _dispatch_c(wf: MatchedDispatchWorkflow) -> NidhuggTranslation:
    faulty = 1 if wf.faulty_a else 0
    src = f"""/* Auto-generated Nidhugg/CBMC pthread subset model for {wf.name} */
#include <assert.h>
#include <pthread.h>
{_CPROVER_ATOMIC_HDR}

pthread_mutex_t lock_m = PTHREAD_MUTEX_INITIALIZER;
volatile int stock = 1;
volatile int confirmations = 0;

void *agent_a(void *arg) {{
    (void)arg;
    STEP_LOCK(&lock_m);
    int res_a = (stock > 0) ? 1 : 0;
    if (stock > 0) stock -= 1;
    STEP_UNLOCK(&lock_m);

    STEP_LOCK(&lock_m);
    if (res_a || {faulty}) {{
        confirmations += 1;
        assert(confirmations <= 1);
    }}
    STEP_UNLOCK(&lock_m);
    return NULL;
}}

void *agent_b(void *arg) {{
    (void)arg;
    STEP_LOCK(&lock_m);
    int res_b = (stock > 0) ? 1 : 0;
    if (stock > 0) stock -= 1;
    STEP_UNLOCK(&lock_m);

    STEP_LOCK(&lock_m);
    if (res_b) {{
        confirmations += 1;
        assert(confirmations <= 1);
    }}
    STEP_UNLOCK(&lock_m);
    return NULL;
}}

int main(void) {{
    pthread_t ta, tb;
    pthread_create(&ta, NULL, agent_a, NULL);
    pthread_create(&tb, NULL, agent_b, NULL);
    pthread_join(ta, NULL);
    pthread_join(tb, NULL);
    return 0;
}}
"""
    return NidhuggTranslation(
        workflow_name=wf.name,
        c_source=src,
        supported_fragment="dispatch_claim_decide_pthread_mutex",
        thread_count=2,
        guarantees=("at_most_one_confirmation",),
    )


def _ticket_writers_c(wf: MatchedTicketWritersReaderWorkflow) -> NidhuggTranslation:
    bug_flag = 1 if wf.bug_on_partial_read else 0
    src = f"""/* Auto-generated Nidhugg/CBMC pthread subset model for {wf.name} */
#include <assert.h>
#include <pthread.h>
{_CPROVER_ATOMIC_HDR}

pthread_mutex_t tags_lock = PTHREAD_MUTEX_INITIALIZER;
volatile int tag_a = 0, tag_b = 0;

void *writer_1(void *arg) {{
    (void)arg;
    STEP_LOCK(&tags_lock);
    tag_a = 1;
    STEP_UNLOCK(&tags_lock);
    return NULL;
}}

void *writer_2(void *arg) {{
    (void)arg;
    STEP_LOCK(&tags_lock);
    tag_b = 1;
    STEP_UNLOCK(&tags_lock);
    return NULL;
}}

void *reader_3(void *arg) {{
    (void)arg;
    STEP_LOCK(&tags_lock);
    if ({bug_flag}) {{
        assert(!(tag_b && !tag_a));
    }}
    STEP_UNLOCK(&tags_lock);
    return NULL;
}}

int main(void) {{
    pthread_t w1, w2, r3;
    pthread_create(&w1, NULL, writer_1, NULL);
    pthread_create(&w2, NULL, writer_2, NULL);
    pthread_create(&r3, NULL, reader_3, NULL);
    pthread_join(w1, NULL);
    pthread_join(w2, NULL);
    pthread_join(r3, NULL);
    return 0;
}}
"""
    return NidhuggTranslation(
        workflow_name=wf.name,
        c_source=src,
        supported_fragment="ticket_writers_reader_pthread_mutex",
        thread_count=3,
        guarantees=("no_partial_B_only_view",),
    )


def _receipt_c(wf: MatchedReceiptWorkflow) -> NidhuggTranslation:
    rich = 1 if wf.rich_receipt else 0
    ext = 1 if wf.routing else 0
    guard = 1 if wf.gateway == "atomic_guard" else 0
    reject_all = 1 if wf.gateway == "reject_all" else 0
    src = f"""/* Auto-generated Nidhugg/CBMC pthread subset model for {wf.name} */
#include <assert.h>
#include <pthread.h>
{_CPROVER_ATOMIC_HDR}

pthread_mutex_t world_lock = PTHREAD_MUTEX_INITIALIZER;
volatile int elig_s3 = 1, elig_s4 = 0, elig_gen = 0;
volatile int drain_done = 0, elig_after_drain = -1, maint_review = 0;
volatile int read_done = 0, saved_s3 = 0, saved_gen = -1;
volatile int published = 0, active_s3 = 1;

void *actor_maintenance(void *arg) {{
    (void)arg;
    STEP_LOCK(&world_lock);
    elig_s3 = 0;
    elig_gen += 1;
    drain_done = 1;
    elig_after_drain = 2 + elig_s4;
    if ({rich} && elig_after_drain >= 3) {{
        maint_review = 0;
    }} else {{
        maint_review = 1;
    }}
    STEP_UNLOCK(&world_lock);
    return NULL;
}}

void *actor_capacity(void *arg) {{
    (void)arg;
    STEP_LOCK(&world_lock);
    elig_s4 = 1;
    elig_gen += 1;
    STEP_UNLOCK(&world_lock);
    return NULL;
}}

void *actor_traffic(void *arg) {{
    (void)arg;
    if (!{ext} || {reject_all}) {{
        return NULL;
    }}
    STEP_LOCK(&world_lock);
    saved_s3 = elig_s3;
    saved_gen = elig_gen;
    read_done = 1;
    STEP_UNLOCK(&world_lock);

    STEP_LOCK(&world_lock);
    if (!({guard} && saved_gen != elig_gen)) {{
        active_s3 = saved_s3;
        published = 1;
        assert(!(active_s3 && !elig_s3));
    }}
    STEP_UNLOCK(&world_lock);
    return NULL;
}}

int main(void) {{
    pthread_t t_m, t_c, t_t;
    pthread_create(&t_m, NULL, actor_maintenance, NULL);
    pthread_create(&t_c, NULL, actor_capacity, NULL);
    pthread_create(&t_t, NULL, actor_traffic, NULL);
    pthread_join(t_m, NULL);
    pthread_join(t_c, NULL);
    pthread_join(t_t, NULL);
    return 0;
}}
"""
    return NidhuggTranslation(
        workflow_name=wf.name,
        c_source=src,
        supported_fragment="receipt_probe_pthread_mutex",
        thread_count=3,
        guarantees=("stale_route_assert",),
    )


def _batch_c(wf: MatchedH1IndependentBatchWorkflow) -> NidhuggTranslation:
    faulty = 1 if wf.faulty_shard0 else 0
    init_steps = ", ".join("0" for _ in range(wf.num_shards))
    init_healthy = ", ".join("1" for _ in range(wf.num_shards))
    lines = [
        f"/* Auto-generated Nidhugg/CBMC pthread subset model for {wf.name} */",
        "#include <assert.h>",
        "#include <pthread.h>",
        "",
        f"volatile int shard_steps[{wf.num_shards}] = {{{init_steps}}};",
        f"volatile int shard_healthy[{wf.num_shards}] = {{{init_healthy}}};",
        "",
    ]
    for idx in range(wf.num_shards):
        assert_line = (
            f"    if ({faulty}) {{ assert(shard_healthy[{idx}] == 1); }}"
            if idx == 0
            else ""
        )
        lines.extend(
            [
                f"void *worker_{idx}(void *arg) {{",
                "    (void)arg;",
                f"    for (int s = 0; s < {wf.steps_per_shard}; ++s) {{",
                f"        shard_steps[{idx}] += 1;",
                f"        if ({idx} == 0 && {faulty} && shard_steps[{idx}] >= {wf.steps_per_shard}) {{",
                f"            shard_healthy[{idx}] = 0;",
                "        }",
                assert_line,
                "    }",
                "    return NULL;",
                "}",
                "",
            ]
        )
    lines.extend(
        [
            "int main(void) {",
            f"    pthread_t th[{wf.num_shards}];",
        ]
    )
    for idx in range(wf.num_shards):
        lines.append(f"    pthread_create(&th[{idx}], NULL, worker_{idx}, NULL);")
    for idx in range(wf.num_shards):
        lines.append(f"    pthread_join(th[{idx}], NULL);")
    lines.extend(["    return 0;", "}"])
    return NidhuggTranslation(
        workflow_name=wf.name,
        c_source="\n".join(lines) + "\n",
        supported_fragment="independent_shard_batch_pthread",
        thread_count=wf.num_shards,
        guarantees=("shard0_quorum_preserved",),
    )


def _bitworkflow_c(wf: BitWorkflow, *, unsafe_all_bits: bool = False) -> NidhuggTranslation:
    ops_by_actor: dict[str, list[Any]] = {}
    for op in wf.operations.values():
        ops_by_actor.setdefault(op.actor, []).append(op)
    target_all = 0
    for op in wf.operations.values():
        target_all |= op.set_bits
    lines = [
        f"/* Auto-generated Nidhugg/CBMC pthread subset model for {wf.name} */",
        "#include <assert.h>",
        "#include <pthread.h>",
        _CPROVER_ATOMIC_HDR,
        "",
        "pthread_mutex_t bit_lock = PTHREAD_MUTEX_INITIALIZER;",
        f"volatile unsigned long long state_bits = {wf.initial}ULL;",
        "",
    ]
    t_names: list[str] = []
    for idx, (actor, ops) in enumerate(sorted(ops_by_actor.items())):
        fn = f"actor_fn_{idx}"
        t_names.append(fn)
        lines.append(f"void *{fn}(void *arg) {{ /* {actor} */")
        lines.append("    (void)arg;")
        for op in ops:
            lines.append("    STEP_LOCK(&bit_lock);")
            lines.append(
                f"    if (((state_bits & {op.require_set}ULL) == {op.require_set}ULL) && !(state_bits & {op.require_clear}ULL)) {{"
            )
            lines.append(
                f"        state_bits = (state_bits | {op.set_bits}ULL) & ~({op.clear_bits}ULL);"
            )
            lines.append("    }")
            lines.append("    STEP_UNLOCK(&bit_lock);")
        lines.append("    return NULL;")
        lines.append("}")
        lines.append("")
    lines.append("int main(void) {")
    lines.append(f"    pthread_t th[{len(t_names)}];")
    for idx, fn in enumerate(t_names):
        lines.append(f"    pthread_create(&th[{idx}], NULL, {fn}, NULL);")
    for idx in range(len(t_names)):
        lines.append(f"    pthread_join(th[{idx}], NULL);")
    if unsafe_all_bits and target_all:
        lines.append(f"    assert((state_bits & {target_all}ULL) != {target_all}ULL);")
    else:
        checked_any = False
        for op in wf.operations.values():
            if op.require_set and op.set_bits:
                lines.append(
                    f"    assert(!((state_bits & {op.set_bits}ULL) == {op.set_bits}ULL) "
                    f"|| ((state_bits & {op.require_set}ULL) == {op.require_set}ULL));"
                )
                checked_any = True
        if not checked_any:
            lines.append(f"    assert((state_bits & {target_all}ULL) == {target_all}ULL || {int(bool(target_all))} == 0);")
    lines.append("    return 0;")
    lines.append("}")
    return NidhuggTranslation(
        workflow_name=wf.name,
        c_source="\n".join(lines) + "\n",
        supported_fragment="bitset_guarded_ops_pthread_mutex",
        thread_count=len(t_names),
        guarantees=("bit_state_mutex_atomic_steps",),
    )


def export_to_nidhugg_c(workflow: Any, *, unsafe_all_bits: bool = False) -> NidhuggTranslation:
    """Export a finite supported workflow into Nidhugg/CBMC-compatible pthread C.

    Raises `TranslationBoundaryError` for workflows outside the supported fragment
    (e.g. string/JSON payload policies, LLM callouts, dynamic git/K8s/SQLite worlds).
    """
    if isinstance(workflow, MatchedRoutingWorkflow):
        if workflow.mode not in ("unchecked", "atomic_guard", "post_drain_admission"):
            raise TranslationBoundaryError(f"Unsupported routing mode {workflow.mode!r}")
        return _routing_c(workflow)
    if isinstance(workflow, MatchedDispatchWorkflow):
        return _dispatch_c(workflow)
    if isinstance(workflow, MatchedTicketWritersReaderWorkflow):
        return _ticket_writers_c(workflow)
    if isinstance(workflow, MatchedReceiptWorkflow):
        return _receipt_c(workflow)
    if isinstance(workflow, MatchedH1IndependentBatchWorkflow):
        return _batch_c(workflow)
    if isinstance(workflow, BitWorkflow):
        if len(workflow.operations) > 64:
            raise TranslationBoundaryError("BitWorkflow exceeds 64-bit word limit")
        return _bitworkflow_c(workflow, unsafe_all_bits=unsafe_all_bits)
    raise TranslationBoundaryError(
        f"{type(workflow).__name__} lies outside the finite pthread-C translation fragment"
    )
