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
    StatelessExplorationSummary,
    explore_real_system,
    verify_real_prefix_determinism,
)
from .tracing import (
    AccessRecorder,
    GeneralHttpTracer,
    GeneralSqliteTracer,
    TrackedDict,
    TrackedList,
    TracedSqliteConnection,
    WorkspaceTracer,
    attach_sqlite_tracer,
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
    "StatelessExplorationSummary",
    "ToolDefinition",
    "TraceDerivedFootprint",
    "TracePredicateMonitor",
    "TrackedDict",
    "TrackedList",
    "TracedSqliteConnection",
    "WorkspaceTracer",
    "attach_sqlite_tracer",
    "create_mcp_http_app",
    "explore_real_system",
    "run_traced_sqlite",
    "verify_real_prefix_determinism",
]
