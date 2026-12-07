"""Generate the M08 swap certification table and minimal counterexamples."""
from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

from dpor_explorer import run_m08_certification_suite


def main() -> None:
    certs = run_m08_certification_suite()
    print("| Domain | Pair | Status | States (Co-enabled) | Reason / Counterexample |")
    print("| --- | --- | --- | ---: | --- |")
    for c in certs:
        status = "CERTIFIED" if c.certified else "REJECTED"
        reason = c.counterexample.reason if c.counterexample else "all_obligations_preserved"
        if c.counterexample:
            witness = c.counterexample
            reason += f" at {witness.state!r}: {witness.order_ab!r} vs {witness.order_ba!r}"
        print(
            f"| `{c.domain_name}` | `{c.pair[0]} <-> {c.pair[1]}` | {status} "
            f"| {c.states_checked} ({c.co_enabled_states}) | `{reason}` |"
        )


if __name__ == "__main__":
    main()
