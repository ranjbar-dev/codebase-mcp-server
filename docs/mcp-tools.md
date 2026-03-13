# MCP Tools Reference

`codebase-mcp-server` exposes three tools over the MCP protocol. These tools are available to any MCP-compatible AI coding assistant (Claude Code, GitHub Copilot CLI, etc.).

---

## Tool: `search_codebase`

Semantically searches the indexed codebase and returns the most relevant code chunks.

**Use this tool when:**
- You need to find where a function, struct, component, or logic is defined
- You want to understand how a feature is implemented before editing
- You need to find all usages of a pattern across the codebase
- You want relevant context before making a change

### Input Schema

```json
{
  "query": "string (required)",
  "n_results": "integer (optional, default: 5)",
  "language": "string (optional)"
}
```

| Parameter | Type | Required | Description |
|---|---|---|---|
| `query` | string | yes | Natural language or code description of what to find. Examples: "JWT validation middleware", "order P&L calculation", "WebSocket connection handler" |
| `n_results` | integer | no | Number of chunks to return. Default is `mcp_server.default_results` from config (5). Max is `mcp_server.max_results` (20) |
| `language` | string | no | Filter results to a specific language: `go`, `typescript`, `javascript`, `vue`, `react`, `html`. When omitted, searches all languages |

### Output

Returns a JSON array of chunk objects:

```json
[
  {
    "file": "internal/broker/order.go",
    "name": "CalculatePnL",
    "type": "function",
    "lines": "142-198",
    "language": "go",
    "content": "func CalculatePnL(position *Position, currentPrice float64) PnL {\n    ...\n}",
    "score": 0.87
  }
]
```

| Field | Description |
|---|---|
| `file` | Relative path from project root |
| `name` | Identifier name of the chunk |
| `type` | Chunk type: `function`, `method`, `struct`, `interface`, `component`, `hook`, `script`, `template`, `block`, etc. |
| `lines` | Line range in the source file (`start-end`) |
| `language` | Language of the chunk |
| `content` | Full source code of the chunk |
| `score` | Similarity score (0.0–1.0). Higher is more relevant |

### Examples

```
search_codebase("JWT token validation")
search_codebase("WebSocket price broadcast", language="go")
search_codebase("order form component", language="vue", n_results=3)
search_codebase("database connection pool setup")
search_codebase("useOrderBook hook")
```

---

## Tool: `get_file_summary`

Returns a structural summary of a file — all its chunks with names and line numbers — without loading the full content.

**Use this tool when:**
- You want to understand what's in a file before reading it
- You need to navigate to a specific function in a large file
- You want to check if a file contains what you're looking for before doing a full search

### Input Schema

```json
{
  "file_path": "string (required)"
}
```

| Parameter | Type | Required | Description |
|---|---|---|---|
| `file_path` | string | yes | Relative file path from project root. Must match exactly how it was indexed |

### Output

Returns a plain-text summary:

```
File: internal/broker/engine.go
Language: go
Chunks (8):

  function  NewEngine             line 12
  method    Start                 line 34
  method    Stop                  line 67
  method    ProcessOrder          line 89
  method    CalculatePnL          line 142
  method    BroadcastPrice        line 201
  struct    EngineConfig          line 247
  struct    Engine                line 261
```

### Examples

```
get_file_summary("internal/broker/engine.go")
get_file_summary("src/components/OrderForm.vue")
get_file_summary("services/auth/middleware.ts")
```

---

## Tool: `get_chunk`

Retrieves the full content of a specific named chunk from a specific file.

**Use this tool when:**
- You already know the file and function name from a previous search
- You want to read one specific function without loading the whole file
- You got a file summary and want to drill into one item

### Input Schema

```json
{
  "file_path": "string (required)",
  "name": "string (required)"
}
```

| Parameter | Type | Required | Description |
|---|---|---|---|
| `file_path` | string | yes | Relative file path from project root |
| `name` | string | yes | The chunk name as returned by `search_codebase` or `get_file_summary` |

### Output

Returns a JSON object:

```json
{
  "file": "internal/broker/engine.go",
  "name": "ProcessOrder",
  "type": "method",
  "lines": "89-140",
  "language": "go",
  "content": "func (e *Engine) ProcessOrder(ctx context.Context, order *Order) error {\n    ...\n}"
}
```

Returns an error message string if the chunk is not found.

### Examples

```
get_chunk("internal/broker/engine.go", "ProcessOrder")
get_chunk("src/components/OrderForm.vue", "script")
get_chunk("services/auth/middleware.ts", "validateJWT")
```

---

## Recommended Usage Pattern

For best results, instruct Claude Code or Copilot CLI to follow this pattern (already included in `CLAUDE.md` and `COPILOT.md`):

```
1. search_codebase("what I'm looking for")         ← find relevant chunks
2. get_file_summary("path/to/relevant/file.go")    ← understand file structure
3. get_chunk("path/to/file.go", "SpecificFn")      ← read exactly what's needed
4. Only then read full files if absolutely necessary
```

This pattern keeps token usage consistently low — typically 2,000–5,000 tokens per interaction versus 50,000–200,000+ tokens when loading entire files.

---

## MCP Protocol Details

The server communicates via **stdio** using **JSON-RPC 2.0** with line-delimited messages.

**Initialize handshake:**
```json
→ {"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2024-11-05"}}
← {"jsonrpc":"2.0","id":1,"result":{"protocolVersion":"2024-11-05","capabilities":{"tools":{}},"serverInfo":{"name":"codebase-mcp-server","version":"1.0.0"}}}
```

**Tool call example:**
```json
→ {"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"search_codebase","arguments":{"query":"order processing","n_results":3}}}
← {"jsonrpc":"2.0","id":2,"result":{"content":[{"type":"text","text":"[{\"file\":\"...\"}]"}]}}
```
