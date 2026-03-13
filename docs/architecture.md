# Architecture

## Overview

`codebase-mcp-server` is a per-project tool composed of three independent subsystems:

1. **Indexer** — scans, chunks, embeds, and stores your codebase into LanceDB
2. **Watcher** — monitors file changes and triggers incremental re-indexing
3. **MCP Server** — serves an MCP-compatible interface over stdio for AI tools to query

These three subsystems share a common `core/` layer for configuration, embedding, and database access.

---

## Repository Structure

```
.claude-memory/
│
├── main.py                        # Single CLI entrypoint
├── config.json                    # Project configuration
├── requirements.txt               # Python dependencies
├── CLAUDE.md                      # Instructions injected into Claude Code context
├── COPILOT.md                     # Instructions injected into Copilot CLI context
│
├── core/
│   ├── __init__.py
│   ├── config.py                  # config.json loader and validator
│   ├── embedder.py                # Ollama nomic-embed-text HTTP wrapper
│   └── database.py                # LanceDB schema, connect, upsert, search, delete
│
├── indexer/
│   ├── __init__.py
│   ├── scanner.py                 # File discovery, hash tracking, change detection
│   ├── pipeline.py                # Orchestrates: scan → chunk → embed → store
│   ├── watcher.py                 # watchdog-based incremental re-indexer
│   └── languages/
│       ├── __init__.py
│       ├── base.py                # BaseChunker abstract interface
│       ├── go.py                  # Go: func, method, struct, interface
│       ├── typescript.py          # TS/JS: function, class, arrow fn, export
│       ├── vue.py                 # Vue SFC: script, template, style blocks
│       ├── react.py               # JSX/TSX: component, hooks, exports
│       ├── html.py                # HTML: script tags, landmark sections
│       └── generic.py             # Fallback: 80-line block chunker
│
├── mcp_server/
│   ├── __init__.py
│   ├── server.py                  # MCP stdio JSON-RPC event loop
│   ├── protocol.py                # MCP message builders and response helpers
│   └── tools.py                   # Tool definitions, handlers, search logic
│
└── lance_db/                      # Created at runtime, gitignored
    └── codebase.lance/
```

---

## Data Flow

### Indexing Flow

```
python main.py index
        │
        ▼
  scanner.py
  ├── Walk project tree
  ├── Filter by config.extensions and config.ignore
  ├── Compute MD5 hash per file
  └── Compare against hashes stored in LanceDB
        │
        │  only new/changed files
        ▼
  languages/ (chunker router)
  ├── .go   → go.py
  ├── .ts   → typescript.py
  ├── .js   → typescript.py
  ├── .vue  → vue.py
  ├── .jsx  → react.py
  ├── .tsx  → react.py
  ├── .html → html.py
  └── *     → generic.py
        │
        │  list of CodeChunk objects
        ▼
  embedder.py
  ├── Batch chunks (32 per request)
  ├── POST to Ollama HTTP API
  ├── model: nomic-embed-text
  └── Returns 768-dim float32 vectors
        │
        │  chunks + vectors
        ▼
  database.py (LanceDB)
  ├── Delete old chunks for changed files
  ├── Upsert new chunks with vectors + metadata
  └── Persist to lance_db/codebase.lance/
```

### Query Flow (MCP)

```
Claude Code / Copilot CLI
        │
        │  JSON-RPC over stdio
        ▼
  server.py
  ├── Reads line-delimited JSON from stdin
  ├── Parses JSON-RPC method and params
  └── Routes to tools.py handler
        │
        ▼
  tools.py → search_codebase(query, n=5, language?)
  ├── embedder.py: embed query string → 768-dim vector
  ├── database.py: vector search in LanceDB top-K
  └── Return: [{file, name, type, lines, language, content, score}]
        │
        │  JSON result (~2–4k tokens)
        ▼
  AI tool injects only relevant chunks into context
```

---

## LanceDB Schema

Each row in the `codebase` table represents one chunk:

| Field | Type | Description |
|---|---|---|
| `id` | string | MD5 hash of `file_path:name:start_line` |
| `content` | string | Raw source code of the chunk |
| `file_path` | string | Relative path from project root |
| `chunk_type` | string | `function`, `method`, `struct`, `interface`, `component`, `block`, etc. |
| `name` | string | Identifier name (function name, struct name, etc.) |
| `start_line` | int32 | First line of the chunk |
| `end_line` | int32 | Last line of the chunk |
| `language` | string | `go`, `typescript`, `javascript`, `vue`, `react`, `html`, `generic` |
| `file_hash` | string | MD5 of the file at index time (used for change detection) |
| `indexed_at` | float64 | Unix timestamp of indexing |
| `vector` | list[float32, 768] | nomic-embed-text embedding vector |

---

## Embedding Model

**Model:** `nomic-embed-text` via Ollama local HTTP API  
**Endpoint:** `http://localhost:11434/api/embeddings` (configurable)  
**Vector dimensions:** 768  
**Batch size:** 32 chunks per request  
**Hardware requirements:** ~1GB RAM, any CPU, no GPU needed  

nomic-embed-text is optimized for retrieval tasks and performs well on code. It produces 768-dimensional dense vectors, which LanceDB indexes using its built-in ANN (Approximate Nearest Neighbor) search.

---

## MCP Protocol

The MCP server communicates over **stdio** using **JSON-RPC 2.0** with line-delimited messages.

Supported MCP methods:
- `initialize` — handshake, returns server capabilities
- `tools/list` — returns available tool definitions
- `tools/call` — executes a tool and returns results

The server is **stateless** — LanceDB is opened fresh on each query. This is intentional: it avoids holding file locks and makes the server resilient to index updates happening concurrently (e.g. from the watcher).

---

## Design Decisions

| Decision | Choice | Reason |
|---|---|---|
| Embedding backend | Ollama local | Free, offline, no API key, low hardware requirements |
| Vector dimensions | 768 | nomic-embed-text native, good quality/speed balance |
| Storage | LanceDB embedded | No server process, fast, persists to disk as a folder |
| Chunking strategy | Language-aware | Better semantic boundaries than character/line splits |
| MCP transport | stdio JSON-RPC | Universal compatibility with Claude Code and Copilot CLI |
| Re-index strategy | MD5 delta | Only changed files are re-embedded — fast incremental updates |
| Server statefulness | Stateless | Resilient to concurrent writes from watcher |
| Installation | Copy folder | Zero friction, no global toolchain dependency |
