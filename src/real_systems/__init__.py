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
from .stateless_dpor import (
    StatelessExplorationSummary,
    explore_real_system,
    verify_real_prefix_determinism,
)

__all__ = [
    "BackendAdapter",
    "GatewayCallOutcome",
    "MCPGateway",
    "PendingToolCall",
    "RealAgentProgram",
    "StatelessExplorationSummary",
    "TraceDerivedFootprint",
    "create_mcp_http_app",
    "explore_real_system",
    "verify_real_prefix_determinism",
]
