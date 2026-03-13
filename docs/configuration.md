# Configuration

All behavior is driven by `.claude-memory/config.json`. This file is created in your project when you copy the `.claude-memory/` folder.

---

## Full Reference

```json
{
  "project": {
    "name": "my-project",
    "root": ".",
    "description": "Optional description shown in MCP tool responses"
  },

  "indexer": {
    "extensions": [".go", ".ts", ".js", ".vue", ".jsx", ".tsx", ".html"],
    "ignore": [
      "vendor",
      "node_modules",
      ".git",
      "dist",
      "build",
      ".claude-memory",
      "*.pb.go",
      "*.min.js",
      "*.generated.*"
    ],
    "max_file_size_kb": 500,
    "chunk_overlap_lines": 5
  },

  "chunker": {
    "go": {
      "enabled": true,
      "include_types": ["function", "method", "struct", "interface"]
    },
    "typescript": {
      "enabled": true,
      "include_types": ["function", "class", "arrow", "export"]
    },
    "javascript": {
      "enabled": true,
      "include_types": ["function", "class", "arrow", "export"]
    },
    "vue": {
      "enabled": true,
      "include_blocks": ["script", "template", "style"]
    },
    "react": {
      "enabled": true,
      "include_types": ["component", "hook", "export"]
    },
    "html": {
      "enabled": true,
      "include_types": ["script", "section"]
    },
    "generic": {
      "enabled": true,
      "block_size_lines": 80
    }
  },

  "embedding": {
    "provider": "ollama",
    "ollama": {
      "base_url": "http://localhost:11434",
      "model": "nomic-embed-text",
      "batch_size": 32,
      "timeout_seconds": 30
    }
  },

  "database": {
    "path": ".claude-memory/lance_db",
    "table_name": "codebase"
  },

  "mcp_server": {
    "default_results": 5,
    "max_results": 20,
    "min_score_threshold": 0.0
  },

  "watcher": {
    "debounce_seconds": 5,
    "ignore_patterns": ["*.swp", "*.tmp", ".DS_Store"]
  }
}
```

---

## Field Reference

### `project`

| Field | Type | Required | Description |
|---|---|---|---|
| `name` | string | yes | Project identifier shown in tool responses |
| `root` | string | yes | Project root relative to `.claude-memory/`. Always `.` for per-project installs |
| `description` | string | no | Optional context given to the AI about the project |

---

### `indexer`

| Field | Type | Default | Description |
|---|---|---|---|
| `extensions` | array | see above | File extensions to index. Files with other extensions are skipped entirely |
| `ignore` | array | see above | Directory names, file names, or glob patterns to skip |
| `max_file_size_kb` | int | `500` | Files larger than this are skipped (prevents indexing binaries or huge generated files) |
| `chunk_overlap_lines` | int | `5` | Number of lines of overlap between adjacent generic chunks |

**Ignore pattern rules:**
- Plain names match anywhere in the path: `vendor` skips `vendor/`, `pkg/vendor/`, etc.
- Glob patterns are matched against the full relative path: `*.pb.go` skips all protobuf generated files
- Case sensitive on Linux/macOS

---

### `chunker`

Each language chunker can be independently enabled or disabled. When disabled, files with that extension fall through to the `generic` chunker.

**Go chunker `include_types`:**
| Value | What it indexes |
|---|---|
| `function` | Top-level `func Name(...)` declarations |
| `method` | Receiver methods `func (r *Recv) Name(...)` |
| `struct` | `type Name struct { ... }` |
| `interface` | `type Name interface { ... }` |

**TypeScript / JavaScript chunker `include_types`:**
| Value | What it indexes |
|---|---|
| `function` | Named `function` declarations |
| `class` | `class` declarations |
| `arrow` | Named arrow function assignments: `const fn = () => {}` |
| `export` | `export default` and `export const` |

**Vue chunker `include_blocks`:**
| Value | What it indexes |
|---|---|
| `script` | The entire `<script>` or `<script setup>` block |
| `template` | The entire `<template>` block |
| `style` | The entire `<style>` block |

**React chunker `include_types`:**
| Value | What it indexes |
|---|---|
| `component` | Named function components (capitalized name, returns JSX) |
| `hook` | Functions starting with `use` |
| `export` | Default and named exports |

**HTML chunker `include_types`:**
| Value | What it indexes |
|---|---|
| `script` | Inline `<script>` tag contents |
| `section` | Landmark tags: `<main>`, `<section>`, `<article>`, `<nav>`, `<aside>`, `<header>`, `<footer>` |

**Generic chunker:**
| Field | Description |
|---|---|
| `block_size_lines` | Number of lines per block. Blocks do not split mid-function — they use the nearest blank line boundary |

---

### `embedding`

| Field | Type | Description |
|---|---|---|
| `provider` | string | Currently only `"ollama"` is supported |
| `ollama.base_url` | string | Ollama HTTP API base URL. Change this if Ollama runs on a different host or port |
| `ollama.model` | string | Embedding model name. `nomic-embed-text` recommended |
| `ollama.batch_size` | int | Number of chunks sent per Ollama API request. Reduce if you hit memory pressure |
| `ollama.timeout_seconds` | int | HTTP timeout per request |

---

### `database`

| Field | Type | Description |
|---|---|---|
| `path` | string | Where LanceDB persists the index. Relative to project root |
| `table_name` | string | LanceDB table name. Only change if you need multiple indexes in the same path |

---

### `mcp_server`

| Field | Type | Description |
|---|---|---|
| `default_results` | int | How many chunks to return when `n_results` is not specified by the AI tool |
| `max_results` | int | Hard cap on results regardless of what the AI requests |
| `min_score_threshold` | float | Minimum similarity score (0.0 = no filter, 1.0 = exact match only). Leave at 0.0 for code search |

---

### `watcher`

| Field | Type | Description |
|---|---|---|
| `debounce_seconds` | int | Seconds to wait after the last file change before triggering re-index. Prevents re-indexing on every keystroke |
| `ignore_patterns` | array | Additional patterns to ignore in the watcher (on top of `indexer.ignore`) |

---

## Example Configs

Pre-built example configs are in the `examples/` folder:

- `examples/config.go-project.json` — Go microservice project
- `examples/config.ts-project.json` — TypeScript/Node project
- `examples/config.mixed-project.json` — Mixed Go + Vue/Nuxt + TypeScript stack

Copy the closest one to `.claude-memory/config.json` and adjust as needed.
