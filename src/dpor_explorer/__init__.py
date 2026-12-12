"""Soundness-certified DPOR explorer, baseline comparators, and M08 swap certification."""

from .certification import (
    SwapCertificate,
    SwapCounterexample,
    SwapDomain,
    WorkflowReachableDomain,
    certify_swap,
    certify_workflow_all_pairs,
    certify_workflow_swap,
    run_m08_certification_suite,
)
from .derived import InferredFootprintWorkflow, reachable_signatures
from .explorer import ExplorationSummary, ExplorerMode, explore_workflow
from .general_pipeline import (
    DiscoveredFiniteFork,
    GeneralFiniteContractReport,
    GeneralFiniteExplorationRow,
    GeneralFiniteForkDivergence,
    GeneralFiniteReuseReport,
    canonicalize_step_decision,
    canonicalize_value,
    compare_finite_contracts,
    discover_finite_forks,
    run_general_finite_suite,
)

__all__ = [
    "DiscoveredFiniteFork",
    "ExplorationSummary",
    "ExplorerMode",
    "GeneralFiniteContractReport",
    "GeneralFiniteExplorationRow",
    "GeneralFiniteForkDivergence",
    "GeneralFiniteReuseReport",
    "InferredFootprintWorkflow",
    "SwapCertificate",
    "SwapCounterexample",
    "SwapDomain",
    "WorkflowReachableDomain",
    "canonicalize_step_decision",
    "canonicalize_value",
    "certify_swap",
    "certify_workflow_all_pairs",
    "certify_workflow_swap",
    "compare_finite_contracts",
    "discover_finite_forks",
    "explore_workflow",
    "reachable_signatures",
    "run_general_finite_suite",
    "run_m08_certification_suite",
]
