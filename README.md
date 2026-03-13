# codebase-mcp-server

A per-project semantic code indexer and MCP server that connects your codebase to AI coding assistants like **Claude Code** and **GitHub Copilot CLI**.

Instead of loading entire files into context, your AI assistant queries only the most relevant code chunks — reducing token usage by **70–95%** while improving answer quality.

---

## How It Works

```
Your Codebase
     ↓  (scan + chunk)
LanceDB Index  ←  Ollama nomic-embed-text (local, free)
     ↓  (MCP stdio)
Claude Code / GitHub Copilot CLI
     ↓
Precise answers using only relevant chunks (~2–4k tokens)
```

---

## Features

- **Semantic search** over your entire codebase
- **Local embeddings** via Ollama — no API key, no cost, works offline
- **Smart chunkers** for Go, TypeScript, JavaScript, Vue, React (JSX/TSX), HTML
- **Generic fallback** chunker for any other language
- **Incremental indexing** — only re-indexes changed files
- **File watcher** for automatic re-indexing as you code
- **MCP compatible** — works with Claude Code and GitHub Copilot CLI out of the box
- **Per-project** — self-contained `.claude-memory/` folder, no global install needed

---

## Requirements

| Requirement | Version |
|---|---|
| Python | 3.10+ |
| Ollama | Latest |
| nomic-embed-text model | via Ollama |
| Disk space for index | ~50–200MB per project |

**Minimum hardware for Ollama + nomic-embed-text:**
- RAM: 1GB available
- CPU: Any modern CPU (no GPU required)
- Disk: ~300MB for model weights

---

## Quick Start

### 1. Install Ollama and pull the embedding model

```bash
# Install Ollama: https://ollama.com
ollama pull nomic-embed-text
```

### 2. Copy `.claude-memory/` into your project

```bash
cp -r codebase-mcp-server/.claude-memory /your/project/.claude-memory
```

### 3. Install Python dependencies

```bash
cd /your/project/.claude-memory
pip install -r requirements.txt
```

### 4. Configure

Edit `.claude-memory/config.json` to match your project structure. See [Configuration Guide](docs/configuration.md).

### 5. Run the initial index

```bash
cd /your/project
python .claude-memory/main.py index
```

### 6. Connect to your AI coding assistant

- **Claude Code** → see [Claude Code Setup](docs/claude-code-setup.md)
- **GitHub Copilot CLI** → see [Copilot CLI Setup](docs/copilot-setup.md)

### 7. (Optional) Start the file watcher

```bash
python .claude-memory/main.py watch
```

---

## CLI Reference

```bash
python .claude-memory/main.py index        # Full index of the project
python .claude-memory/main.py index --diff # Only re-index changed files
python .claude-memory/main.py watch        # Watch for changes and auto-reindex
python .claude-memory/main.py serve        # Start MCP server (used by AI tools)
python .claude-memory/main.py stats        # Show index statistics
python .claude-memory/main.py reset        # Wipe and rebuild the index
```

---

## MCP Tools Exposed

| Tool | Description |
|---|---|
| `search_codebase` | Semantic search — finds relevant functions, structs, components |
| `get_file_summary` | Lists all chunks in a file without loading full content |
| `get_chunk` | Retrieves a specific chunk by file path and name |

See [MCP Tools Reference](docs/mcp-tools.md) for full details.

---

## Supported Languages

| Language | Extensions | Chunker Strategy |
|---|---|---|
| Go | `.go` | func, method, struct, interface |
| TypeScript | `.ts` | function, class, arrow fn, export |
| JavaScript | `.js` | function, class, arrow fn, export |
| Vue | `.vue` | script block, template block, style block |
| React | `.jsx`, `.tsx` | component, hooks, exports |
| HTML | `.html` | script tags, landmark sections |
| Any other | `*` | 80-line block fallback |

---

## Add to .gitignore

```gitignore
.claude-memory/lance_db/
.claude-memory/__pycache__/
```

---

## Documentation

- [Architecture](docs/architecture.md)
- [Configuration](docs/configuration.md)
- [Language Chunkers](docs/languages.md)
- [MCP Tools Reference](docs/mcp-tools.md)
- [Claude Code Setup](docs/claude-code-setup.md)
- [GitHub Copilot CLI Setup](docs/copilot-setup.md)
- [Contributing](docs/contributing.md)

---

## License

MIT
