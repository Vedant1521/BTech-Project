"""Stateless DPOR over real external systems via an interposed MCP/HTTP gateway."""

from .gateway import (
    BackendAdapter,
    GatewayCallOutcome,
    MCPGateway,
    PendingToolCall,
    RealAgentProgram,
    TraceDerivedFootprint,
    create_mcp_http_app,
)
from .generic_backend import (
    ComposableAgentProgram,
    FreshEvidenceMonitor,
    GenericMCPBackend,
    GenericWorkspace,
    InvariantMonitor,
    StatePredicateMonitor,
    ToolDefinition,
    TracePredicateMonitor,
)
from .stateless_dpor import (
    StatelessActionStep,
    StatelessExplorationSummary,
    explore_real_system,
    replay_actor_recipes,
    verify_real_prefix_determinism,
)
from .tracing import (
    AccessRecorder,
    GeneralHttpTracer,
    GeneralSqliteTracer,
    TrackedDict,
    TrackedList,
    WorkspaceTracer,
    run_traced_sqlite,
)

__all__ = [
    "AccessRecorder",
    "BackendAdapter",
    "ComposableAgentProgram",
    "FreshEvidenceMonitor",
    "GatewayCallOutcome",
    "GeneralHttpTracer",
    "GeneralSqliteTracer",
    "GenericMCPBackend",
    "GenericWorkspace",
    "InvariantMonitor",
    "MCPGateway",
    "PendingToolCall",
    "RealAgentProgram",
    "StatePredicateMonitor",
    "StatelessActionStep",
    "StatelessExplorationSummary",
    "ToolDefinition",
    "TraceDerivedFootprint",
    "TracePredicateMonitor",
    "TrackedDict",
    "TrackedList",
    "WorkspaceTracer",
    "create_mcp_http_app",
    "explore_real_system",
    "replay_actor_recipes",
    "run_traced_sqlite",
    "verify_real_prefix_determinism",
]
