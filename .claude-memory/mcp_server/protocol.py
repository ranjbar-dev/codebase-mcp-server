"""JSON-RPC 2.0 message builders for the MCP protocol.

The server communicates over stdio using JSON-RPC 2.0 with line-delimited
messages. This module provides helpers for constructing well-formed responses
for every supported MCP method:

- ``initialize``  — handshake, returns server capabilities
- ``tools/list``  — returns available tool definitions
- ``tools/call``  — executes a tool and returns results
- ``ping``        — liveness check
- ``notifications/initialized`` — client notification (no response needed)
"""

from typing import Any

# ---------------------------------------------------------------------------
# Standard JSON-RPC 2.0 error codes
# ---------------------------------------------------------------------------

PARSE_ERROR: int = -32700
INVALID_REQUEST: int = -32600
METHOD_NOT_FOUND: int = -32601
INVALID_PARAMS: int = -32602
INTERNAL_ERROR: int = -32603

# ---------------------------------------------------------------------------
# MCP server metadata
# ---------------------------------------------------------------------------

PROTOCOL_VERSION: str = "2024-11-05"
SERVER_NAME: str = "codebase-mcp-server"
SERVER_VERSION: str = "1.0.0"

# ---------------------------------------------------------------------------
# Methods that are notifications (no response required)
# ---------------------------------------------------------------------------

NOTIFICATION_METHODS: frozenset[str] = frozenset({
    "notifications/initialized",
})

# ---------------------------------------------------------------------------
# Generic JSON-RPC 2.0 builders
# ---------------------------------------------------------------------------


def make_response(request_id: Any, result: Any) -> dict:
    """Build a JSON-RPC 2.0 success response."""
    return {"jsonrpc": "2.0", "id": request_id, "result": result}


def make_error(request_id: Any, code: int, message: str) -> dict:
    """Build a JSON-RPC 2.0 error response."""
    return {
        "jsonrpc": "2.0",
        "id": request_id,
        "error": {"code": code, "message": message},
    }


# ---------------------------------------------------------------------------
# MCP-specific response builders
# ---------------------------------------------------------------------------


def make_initialize_response(request_id: Any) -> dict:
    """Build the MCP initialize handshake response."""
    return make_response(request_id, {
        "protocolVersion": PROTOCOL_VERSION,
        "capabilities": {"tools": {}},
        "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
    })


def make_tools_list_response(request_id: Any, tools: list[dict]) -> dict:
    """Build the MCP tools/list response."""
    return make_response(request_id, {"tools": tools})


def make_tool_result(request_id: Any, text: str) -> dict:
    """Build an MCP tools/call success response wrapping text content."""
    return make_response(request_id, {
        "content": [{"type": "text", "text": text}],
    })


def make_tool_error(request_id: Any, text: str) -> dict:
    """Build an MCP tools/call error response."""
    return make_response(request_id, {
        "content": [{"type": "text", "text": text}],
        "isError": True,
    })


def make_ping_response(request_id: Any) -> dict:
    """Build a response to a ``ping`` request."""
    return make_response(request_id, {})


def is_notification(method: str) -> bool:
    """Return *True* if *method* is a notification that requires no response."""
    return method in NOTIFICATION_METHODS
