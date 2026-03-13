# Codebase Index

This project has a semantic code index. Use the MCP tools below **before** reading any files.

## Workflow (always follow this order)

1. `search_codebase("what you're looking for")` — find relevant chunks first
2. `get_file_summary("path/to/file")` — understand file structure before reading it
3. `get_chunk("path/to/file", "FunctionName")` — read only the specific chunk you need
4. Only read full files when the chunk content is clearly insufficient

## Why this matters

- Searching first keeps token usage low (2–5k tokens vs 50–200k+)
- You get the most relevant code immediately, not buried in a large file
- Chunk results include exact file paths and line numbers for navigation

## Available tools

| Tool | When to use |
|---|---|
| `search_codebase` | Find any function, struct, component, or logic by description |
| `get_file_summary` | See all chunks in a file without reading it fully |
| `get_chunk` | Read one specific function or block |

## Project context

<!-- The project owner should fill in relevant context here, for example: -->
<!-- - Tech stack summary -->
<!-- - Key directories and what they contain -->
<!-- - Architectural patterns used -->
<!-- - Important conventions -->
