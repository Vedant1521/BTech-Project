"""Development check for certification overhead on independent set-union writers."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from dpor_explorer.explorer import ExplorerMode, explore_workflow
from dpor_explorer.models import EventFootprint


from dpor_explorer.product import Instruction, LocalProduct
from dpor_explorer.bitmodel import BitWorkflow, BitOp


class SetWriters:
    fully_instrumented = True
    complete_rw_contract = True

    def __init__(self, size):
        self.name = f"set_union_{size}"
        self.max_depth = size

    def initial_state(self):
        return 0

    def enabled_actions(self, state):
        return [(str(i), "add") for i in range(self.max_depth) if not state & (1 << i)]

    def step_with_footprint(self, state, actor, action):
        keys = frozenset({actor})
        return state | (1 << int(actor)), "ack", (), EventFootprint(keys, keys, keys, keys, keys, action)

    def has_unfinished_work(self, state):
        return state.bit_count() != self.max_depth


def bit_writers(size):
    return BitWorkflow(f"set_union_{size}", [
        BitOp(str(i), "add", require_clear=1<<i, set_bits=1<<i) for i in range(size)
    ], 0, size)


def product_writers(size):
    # Membership of i is the one-shot instruction pointer of writer i.
    return LocalProduct(f"set_union_{size}", {str(i): (Instruction("add"),) for i in range(size)})


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--opaque", action="store_true", help="run the original unannotated bitset backend")
    parser.add_argument("--timeout", type=float, default=30.0)
    args = parser.parse_args()
    for size in (4, 8, 12):
        workflow = SetWriters(size) if args.opaque else bit_writers(size)
        for mode in (ExplorerMode.FIELD_RW_DPOR, ExplorerMode.CERTIFIED_OBSERVER_DPOR):
            result = explore_workflow(workflow, mode, timeout_s=args.timeout)
            if (not args.opaque and result.schedules_explored != 1) or result.signatures:
                raise AssertionError(result)
            print(workflow.name, mode.value, f"{result.elapsed_ms:.3f} ms total",
                  f"{result.certification_ms:.3f} ms probes", result.swap_probes, "probes", result.unique_states_visited, "states", result.schedules_explored, "schedules", "cutoff", result.timed_out)
