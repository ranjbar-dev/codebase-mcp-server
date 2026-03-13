"""MCP stdio JSON-RPC event loop.

Reads JSON-RPC 2.0 messages line-by-line from stdin, dispatches them to the
appropriate handler, and writes responses as line-delimited JSON to stdout.
Diagnostic output is sent to stderr.
"""

from __future__ import annotations

import json
import sys

from core.config import Config
from mcp_server.protocol import (
    INTERNAL_ERROR,
    METHOD_NOT_FOUND,
    PARSE_ERROR,
    make_error,
    make_initialize_response,
    make_tool_error,
    make_tool_result,
    make_tools_list_response,
)
from mcp_server.tools import get_tool_definitions, handle_tool_call


def _write_response(response: dict) -> None:
    """Serialize *response* as a single JSON line to stdout and flush."""
    sys.stdout.write(json.dumps(response) + "\n")
    sys.stdout.flush()


def _handle_message(message: dict, config: Config) -> None:
    """Route a parsed JSON-RPC message and write any response to stdout."""
    request_id: object | None = message.get("id")
    method: str = message.get("method", "")
    params: dict = message.get("params", {})

    # Notifications (no id) that we recognise silently.
    if method == "notifications/initialized":
        return

    if method == "initialize":
        _write_response(make_initialize_response(request_id))
        return

    if method == "ping":
        # Respond with an empty result.
        _write_response({"jsonrpc": "2.0", "id": request_id, "result": {}})
        return

    if method == "tools/list":
        _write_response(make_tools_list_response(request_id, get_tool_definitions()))
        return

    if method == "tools/call":
        name: str = params.get("name", "")
        arguments: dict = params.get("arguments", {})
        try:
            result = handle_tool_call(name, arguments, config)
            _write_response(make_tool_result(request_id, result))
        except Exception as exc:  # noqa: BLE001
            print(f"Error handling tool call '{name}': {exc}", file=sys.stderr)
            _write_response(make_tool_error(request_id, str(exc)))
        return

    # Unknown method — only reply when the caller expects a response (has id).
    if request_id is not None:
        _write_response(
            make_error(request_id, METHOD_NOT_FOUND, f"Unknown method: {method}")
        )


def serve(config: Config) -> None:
    """Start the MCP server, reading JSON-RPC from stdin and writing to stdout.

    Blocks until stdin is closed (EOF).  Each line of stdin is expected to be a
    JSON-RPC 2.0 message.  Responses are written as line-delimited JSON to
    stdout.  Diagnostic/error messages go to stderr.
    """
    print("MCP server started, reading from stdin…", file=sys.stderr)

    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue

        # 1. Parse JSON -------------------------------------------------------
        try:
            message = json.loads(line)
        except json.JSONDecodeError as exc:
            print(f"JSON parse error: {exc}", file=sys.stderr)
            _write_response(make_error(None, PARSE_ERROR, f"Parse error: {exc}"))
            continue

        # 2. Dispatch ----------------------------------------------------------
        try:
            _handle_message(message, config)
        except Exception as exc:  # noqa: BLE001
            print(f"Internal error: {exc}", file=sys.stderr)
            request_id = message.get("id") if isinstance(message, dict) else None
            _write_response(
                make_error(request_id, INTERNAL_ERROR, f"Internal error: {exc}")
            )

    print("MCP server shutting down (stdin closed).", file=sys.stderr)
