"""MCP tool definitions and handlers.

Defines the three MCP tools (``search_codebase``, ``get_file_summary``,
``get_chunk``) and dispatches incoming ``tools/call`` requests to the
correct handler.  Each handler is stateless — it creates fresh
:class:`Database` and :class:`Embedder` instances per invocation.
"""

from __future__ import annotations

import json
from typing import Any, Dict, List

from core.config import Config
from core.database import Database
from core.embedder import Embedder

# ---------------------------------------------------------------------------
# Tool definitions (returned by tools/list)
# ---------------------------------------------------------------------------

TOOL_DEFINITIONS: List[Dict[str, Any]] = [
    {
        "name": "search_codebase",
        "description": (
            "Semantically search the indexed codebase. Returns the most "
            "relevant code chunks for a natural-language or code query."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": (
                        "Natural language or code description of what to find"
                    ),
                },
                "n_results": {
                    "type": "integer",
                    "description": (
                        "Number of results to return (default from config)"
                    ),
                },
                "language": {
                    "type": "string",
                    "description": "Filter results to a specific language",
                },
            },
            "required": ["query"],
        },
    },
    {
        "name": "get_file_summary",
        "description": (
            "Return a structural summary of a file — all its chunks with "
            "names and line numbers — without loading the full content."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "file_path": {
                    "type": "string",
                    "description": "Relative file path from project root",
                },
            },
            "required": ["file_path"],
        },
    },
    {
        "name": "get_chunk",
        "description": (
            "Retrieve the full content of a specific named chunk from a file."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "file_path": {
                    "type": "string",
                    "description": "Relative file path from project root",
                },
                "name": {
                    "type": "string",
                    "description": (
                        "Chunk name from search or file summary"
                    ),
                },
            },
            "required": ["file_path", "name"],
        },
    },
]


# ---------------------------------------------------------------------------
# Public helpers
# ---------------------------------------------------------------------------


def get_tool_definitions() -> List[Dict[str, Any]]:
    """Return MCP tool definitions with input schemas."""
    return TOOL_DEFINITIONS


def handle_tool_call(name: str, arguments: dict, config: Config) -> str:
    """Execute a tool and return the result as a string.

    Creates fresh :class:`Database` and :class:`Embedder` instances per call
    so the server remains stateless.

    Parameters
    ----------
    name:
        Tool name (``search_codebase``, ``get_file_summary``, or
        ``get_chunk``).
    arguments:
        Validated arguments dict from the ``tools/call`` request.
    config:
        Fully-loaded application :class:`Config`.

    Returns
    -------
    str
        The text content to wrap in a ``tools/call`` JSON-RPC response.

    Raises
    ------
    ValueError
        If *name* does not match any known tool.
    """
    handlers = {
        "search_codebase": handle_search_codebase,
        "get_file_summary": handle_get_file_summary,
        "get_chunk": handle_get_chunk,
    }

    handler = handlers.get(name)
    if handler is None:
        raise ValueError(f"Unknown tool: {name}")

    return handler(arguments, config)


# ---------------------------------------------------------------------------
# Individual tool handlers
# ---------------------------------------------------------------------------


def _make_db(config: Config) -> Database:
    """Create a :class:`Database` from *config*."""
    db_path = str(config.project.root / config.database.path)
    return Database(db_path, config.database.table_name)


def _format_search_result(row: dict) -> Dict[str, Any]:
    """Convert a raw database row to the search-result output schema."""
    return {
        "file": row["file_path"],
        "name": row["name"],
        "type": row["chunk_type"],
        "lines": f"{row['start_line']}-{row['end_line']}",
        "language": row["language"],
        "content": row["content"],
        "score": round(row["score"], 4),
    }


def _format_chunk(row: dict) -> Dict[str, Any]:
    """Convert a raw database row to the get_chunk output schema."""
    return {
        "file": row["file_path"],
        "name": row["name"],
        "type": row["chunk_type"],
        "lines": f"{row['start_line']}-{row['end_line']}",
        "language": row["language"],
        "content": row["content"],
    }


def handle_search_codebase(args: dict, config: Config) -> str:
    """Handle ``search_codebase`` tool call.

    Embeds the query text, performs a vector similarity search, and returns
    the results as a JSON array.
    """
    query: str = args["query"]
    language: str | None = args.get("language")

    n_results = min(
        args.get("n_results", config.mcp_server.default_results),
        config.mcp_server.max_results,
    )

    embedder = Embedder(config.embedding)
    vector = embedder.embed_text(query)

    db = _make_db(config)
    rows = db.search(
        vector=vector,
        n=n_results,
        language=language,
        min_score=config.mcp_server.min_score_threshold,
    )

    results = [_format_search_result(row) for row in rows]
    return json.dumps(results, indent=2)


def handle_get_file_summary(args: dict, config: Config) -> str:
    """Handle ``get_file_summary`` tool call.

    Queries all chunks for the given file and returns a plain-text summary
    listing each chunk's type, name, and starting line.
    """
    file_path: str = args["file_path"]

    db = _make_db(config)
    chunks = db.get_file_chunks(file_path)

    if not chunks:
        return f"No indexed chunks found for file: {file_path}"

    language = chunks[0].get("language", "unknown")
    lines: List[str] = [
        f"File: {file_path}",
        f"Language: {language}",
        f"Chunks ({len(chunks)}):",
        "",
    ]

    for chunk in chunks:
        chunk_type = str(chunk.get("chunk_type", "")).ljust(10)
        name = str(chunk.get("name", "")).ljust(22)
        start = chunk.get("start_line", "?")
        lines.append(f"  {chunk_type}{name}line {start}")

    return "\n".join(lines)


def handle_get_chunk(args: dict, config: Config) -> str:
    """Handle ``get_chunk`` tool call.

    Retrieves a single chunk by file path and name.  Returns the chunk as
    a JSON object, or an error message string if not found.
    """
    file_path: str = args["file_path"]
    name: str = args["name"]

    db = _make_db(config)
    row = db.get_chunk(file_path, name)

    if row is None:
        return f"Chunk not found: {name} in {file_path}"

    return json.dumps(_format_chunk(row), indent=2)
