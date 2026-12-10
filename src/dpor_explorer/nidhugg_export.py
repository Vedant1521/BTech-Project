"""Subset translation from bounded multi-agent workflows to Nidhugg pthread C.

Only closed, finite-domain workflows in the supported integer/boolean/bitset
fragment can be exported cleanly; arbitrary Python object graphs and live/open
model constructs raise `TranslationBoundaryError` explicitly (Plan §5 / §9).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .bitmodel import BitWorkflow
from .models import (
    MatchedDispatchWorkflow,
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


def _routing_c(wf: MatchedRoutingWorkflow) -> NidhuggTranslation:
    atomic_guard = 1 if wf.mode == "atomic_guard" else 0
    admit = 1 if wf.mode == "post_drain_admission" else 0
    src = f"""/* Auto-generated Nidhugg/CBMC pthread subset model for {wf.name} */
#include <assert.h>
#include <pthread.h>

pthread_mutex_t world_lock = PTHREAD_MUTEX_INITIALIZER;
volatile int elig_s1 = 1, elig_s2 = 1, elig_s3 = 1;
volatile int elig_gen = 0, route_ver = 0;
volatile int active_s3 = 1;
volatile int read_done = 0, saved_s3 = 0, saved_gen = -1;
volatile int published = 0, drain_done = 0;
volatile int needs_refresh = 0, refresh_done = 0;

void *actor_maintenance(void *arg) {{
    (void)arg;
    pthread_mutex_lock(&world_lock);
    elig_s3 = 0;
    elig_gen += 1;
    drain_done = 1;
    pthread_mutex_unlock(&world_lock);
    return NULL;
}}

void *actor_traffic(void *arg) {{
    (void)arg;
    pthread_mutex_lock(&world_lock);
    saved_s3 = elig_s3;
    saved_gen = elig_gen;
    read_done = 1;
    pthread_mutex_unlock(&world_lock);

    pthread_mutex_lock(&world_lock);
    if ({atomic_guard} && saved_gen != elig_gen) {{
        needs_refresh = 1;
    }} else {{
        active_s3 = saved_s3;
        route_ver += 1;
        published = 1;
        assert(!(active_s3 && !elig_s3));
    }}
    pthread_mutex_unlock(&world_lock);
    if ({atomic_guard} && needs_refresh) {{
        pthread_mutex_lock(&world_lock);
        saved_s3 = elig_s3;
        saved_gen = elig_gen;
        refresh_done = 1;
        active_s3 = saved_s3;
        route_ver += 1;
        assert(!(active_s3 && !elig_s3));
        pthread_mutex_unlock(&world_lock);
    }}
    return NULL;
}}

void *actor_gateway(void *arg) {{
    (void)arg;
    if ({admit}) {{
        pthread_mutex_lock(&world_lock);
        if (published) {{
            assert(!(active_s3 && !elig_s3));
        }}
        pthread_mutex_unlock(&world_lock);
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

pthread_mutex_t lock_m = PTHREAD_MUTEX_INITIALIZER;
volatile int stock = 1;
volatile int confirmations = 0;

void *agent_a(void *arg) {{
    (void)arg;
    pthread_mutex_lock(&lock_m);
    int res_a = (stock > 0) ? 1 : 0;
    if (stock > 0) stock -= 1;
    pthread_mutex_unlock(&lock_m);

    pthread_mutex_lock(&lock_m);
    if (res_a || {faulty}) {{
        confirmations += 1;
        assert(confirmations <= 1);
    }}
    pthread_mutex_unlock(&lock_m);
    return NULL;
}}

void *agent_b(void *arg) {{
    (void)arg;
    pthread_mutex_lock(&lock_m);
    int res_b = (stock > 0) ? 1 : 0;
    if (stock > 0) stock -= 1;
    pthread_mutex_unlock(&lock_m);

    pthread_mutex_lock(&lock_m);
    if (res_b) {{
        confirmations += 1;
        assert(confirmations <= 1);
    }}
    pthread_mutex_unlock(&lock_m);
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

pthread_mutex_t tags_lock = PTHREAD_MUTEX_INITIALIZER;
volatile int tag_a = 0, tag_b = 0;

void *writer_1(void *arg) {{
    (void)arg;
    pthread_mutex_lock(&tags_lock);
    tag_a = 1;
    pthread_mutex_unlock(&tags_lock);
    return NULL;
}}

void *writer_2(void *arg) {{
    (void)arg;
    pthread_mutex_lock(&tags_lock);
    tag_b = 1;
    pthread_mutex_unlock(&tags_lock);
    return NULL;
}}

void *reader_3(void *arg) {{
    (void)arg;
    pthread_mutex_lock(&tags_lock);
    if ({bug_flag}) {{
        assert(!(tag_b && !tag_a));
    }}
    pthread_mutex_unlock(&tags_lock);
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


def _bitworkflow_c(wf: BitWorkflow) -> NidhuggTranslation:
    ops_by_actor: dict[str, list[Any]] = {}
    for op in wf.operations.values():
        ops_by_actor.setdefault(op.actor, []).append(op)
    lines = [
        f"/* Auto-generated Nidhugg/CBMC pthread subset model for {wf.name} */",
        "#include <pthread.h>",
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
            lines.append("    pthread_mutex_lock(&bit_lock);")
            lines.append(
                f"    if (((state_bits & {op.require_set}ULL) == {op.require_set}ULL) && !(state_bits & {op.require_clear}ULL)) {{"
            )
            lines.append(
                f"        state_bits = (state_bits | {op.set_bits}ULL) & ~({op.clear_bits}ULL);"
            )
            lines.append("    }")
            lines.append("    pthread_mutex_unlock(&bit_lock);")
        lines.append("    return NULL;")
        lines.append("}")
        lines.append("")
    lines.append("int main(void) {")
    lines.append(f"    pthread_t th[{len(t_names)}];")
    for idx, fn in enumerate(t_names):
        lines.append(f"    pthread_create(&th[{idx}], NULL, {fn}, NULL);")
    for idx in range(len(t_names)):
        lines.append(f"    pthread_join(th[{idx}], NULL);")
    lines.append("    return 0;")
    lines.append("}")
    return NidhuggTranslation(
        workflow_name=wf.name,
        c_source="\n".join(lines) + "\n",
        supported_fragment="bitset_guarded_ops_pthread_mutex",
        thread_count=len(t_names),
        guarantees=("bit_state_mutex_atomic_steps",),
    )


def export_to_nidhugg_c(workflow: Any) -> NidhuggTranslation:
    """Export a finite supported workflow into Nidhugg-compatible pthread C.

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
    if isinstance(workflow, BitWorkflow):
        if len(workflow.operations) > 64:
            raise TranslationBoundaryError("BitWorkflow exceeds 64-bit word limit")
        return _bitworkflow_c(workflow)
    raise TranslationBoundaryError(
        f"{type(workflow).__name__} lies outside the finite pthread-C translation fragment"
    )
