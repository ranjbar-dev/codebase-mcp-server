# Claude Code Setup

This guide walks through connecting `codebase-mcp-server` to Claude Code so it can query your indexed codebase during coding sessions.

---

## Prerequisites

- Claude Code installed (`npm install -g @anthropic-ai/claude-code` or via the official installer)
- Ollama running with `nomic-embed-text` pulled
- `.claude-memory/` folder copied into your project and indexed (`python .claude-memory/main.py index`)

---

## Step 1 — Verify the index exists

```bash
python .claude-memory/main.py stats
```

You should see output like:
```
codebase-mcp-server stats
─────────────────────────
Project:   my-project
Chunks:    1,847
Files:     134
Languages: go (1203), typescript (412), vue (232)
DB path:   .claude-memory/lance_db
Last indexed: 2026-03-13 14:22:01
```

If the index is empty, run `python .claude-memory/main.py index` first.

---

## Step 2 — Add MCP server config to Claude Code

Claude Code reads MCP server configuration from `.claude/config.json` in your project root (project-level) or `~/.claude/config.json` (global, applies to all projects).

**Recommended: project-level config** so each project uses its own index.

Create or edit `.claude/config.json` in your project root:

```json
{
  "mcpServers": {
    "codebase": {
      "command": "python",
      "args": [".claude-memory/main.py", "serve"],
      "cwd": "/absolute/path/to/your/project"
    }
  }
}
```

**Important:** Use the absolute path in `cwd`. Claude Code spawns the MCP server as a subprocess and needs to know where to run it from.

**Example for a project at `/home/joe/projects/broker-engine`:**

```json
{
  "mcpServers": {
    "codebase": {
      "command": "python",
      "args": [".claude-memory/main.py", "serve"],
      "cwd": "/home/joe/projects/broker-engine"
    }
  }
}
```

---

## Step 3 — Verify Claude Code detects the MCP server

Start Claude Code in your project:

```bash
claude
```

You can verify the MCP server is connected by asking Claude Code:
```
What MCP tools do you have available?
```

It should list `search_codebase`, `get_file_summary`, and `get_chunk`.

---

## Step 4 — Add CLAUDE.md to guide behavior

The `.claude-memory/CLAUDE.md` file is automatically read by Claude Code at session start. It instructs Claude to use the MCP tools before reading files directly.

Make sure this file is in your project:

```bash
ls .claude-memory/CLAUDE.md
```

If it's missing, create it with this content:

```markdown
# Codebase Index Available

This project has a semantic code index. Before reading files or exploring the codebase:

## Always do this first:
1. Use `search_codebase` tool to find relevant functions, components, or logic
2. Use `get_file_summary` to understand a file's structure before reading it
3. Use `get_chunk` to read a specific function without loading the whole file
4. Only read full files when absolutely necessary

## Why this matters:
- The index covers all Go, TypeScript, Vue, React, and HTML files
- Searching first reduces token usage and improves answer quality
- Each chunk includes file path and line numbers for precise navigation

## Project context:
<!-- Add your project-specific context here -->
```

---

## Step 5 — (Optional) Start the file watcher

Keep the index fresh as you code:

```bash
python .claude-memory/main.py watch &
```

This runs in the background and automatically re-indexes any file you save within the debounce window (default: 5 seconds).

---

## Verifying It Works

Start a Claude Code session and ask:

```
Search the codebase for JWT token validation logic
```

Claude Code should call the `search_codebase` tool and return relevant chunks rather than asking you which files to read.

---

## Troubleshooting

**MCP server not detected:**
- Check that `cwd` in the config uses an absolute path
- Run `python .claude-memory/main.py serve` manually and confirm it starts without errors
- Check Python is in your `$PATH`: `which python`

**"Index is empty" errors:**
- Run `python .claude-memory/main.py index` to build the initial index
- Check `config.json` has the correct extensions and ignore patterns

**Ollama connection errors:**
- Verify Ollama is running: `ollama list`
- Verify the model is available: `ollama run nomic-embed-text "test"`
- Check `embedding.ollama.base_url` in `config.json` matches your Ollama address

**Slow first query:**
- The first query after starting Claude Code requires spawning the MCP server and opening LanceDB (~1–2 seconds). Subsequent queries are fast (<100ms).

**Wrong results / irrelevant chunks:**
- Try more specific queries: instead of "auth", try "JWT middleware validation handler"
- Check that the relevant files are actually being indexed: `python .claude-memory/main.py stats`
- If a file was recently added, run `python .claude-memory/main.py index --diff`
