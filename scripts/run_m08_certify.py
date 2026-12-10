"""Generate the M08 swap certification table and minimal counterexamples."""
from __future__ import annotations

import sys
from dataclasses import asdict, is_dataclass
import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

from dpor_explorer import run_m08_certification_suite


def stable(value):
    if is_dataclass(value):
        return stable(asdict(value))
    if isinstance(value, (set, frozenset)):
        return sorted((stable(v) for v in value), key=repr)
    if isinstance(value, (tuple, list)):
        return [stable(v) for v in value]
    if isinstance(value, dict):
        return {str(k): stable(v) for k,v in value.items()}
    if isinstance(value, bytes):
        return {"bytes": value.hex()}
    return value


def main() -> None:
    certs = run_m08_certification_suite()
    print("| Domain | Pair | Status | States (Co-enabled) | Reason / Counterexample |")
    print("| --- | --- | --- | ---: | --- |")
    for c in certs:
        status = "CERTIFIED" if c.certified else "REJECTED"
        reason = c.counterexample.reason if c.counterexample else "all_obligations_preserved"
        if c.counterexample:
            witness = c.counterexample
            reason += " " + json.dumps(stable(witness), sort_keys=True, ensure_ascii=True)
        print(
            f"| `{c.domain_name}` | `{c.pair[0]} <-> {c.pair[1]}` | {status} "
            f"| {c.states_checked} ({c.co_enabled_states}) | `{reason}` |"
        )


if __name__ == "__main__":
    main()
