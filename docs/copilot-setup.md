# GitHub Copilot CLI Setup

This guide walks through connecting `codebase-mcp-server` to GitHub Copilot CLI so it can query your indexed codebase during coding sessions.

---

## Prerequisites

- GitHub Copilot CLI installed and authenticated
- Copilot CLI version that supports MCP servers (check `gh copilot --version`)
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

## Step 2 — Add MCP server config for Copilot CLI

GitHub Copilot CLI reads MCP configuration from `.copilot/mcp.json` in your project root (project-level) or `~/.config/github-copilot/mcp.json` (global).

**Recommended: project-level config** so each project uses its own index.

Create `.copilot/mcp.json` in your project root:

```json
{
  "servers": {
    "codebase": {
      "type": "stdio",
      "command": "python",
      "args": [".claude-memory/main.py", "serve"],
      "cwd": "/absolute/path/to/your/project"
    }
  }
}
```

**Important:** Use the absolute path in `cwd`.

**Example for a project at `/home/joe/projects/broker-engine`:**

```json
{
  "servers": {
    "codebase": {
      "type": "stdio",
      "command": "python",
      "args": [".claude-memory/main.py", "serve"],
      "cwd": "/home/joe/projects/broker-engine"
    }
  }
}
```

---

## Step 3 — Verify Copilot CLI detects the MCP server

Start a Copilot CLI session in your project:

```bash
gh copilot suggest
# or
gh copilot explain
```

You can verify tools are available by asking:
```
What tools do you have available?
```

It should list `search_codebase`, `get_file_summary`, and `get_chunk`.

---

## Step 4 — Add COPILOT.md to guide behavior

The `.claude-memory/COPILOT.md` file can be referenced in your Copilot CLI system prompt or workspace instructions. It tells Copilot to use the MCP tools before reading files.

Add it to your `.copilot/instructions.md` or equivalent workspace instructions file:

```markdown
# Codebase Index Available

This project has a semantic code index accessible via MCP tools.

## Always do this first:
1. Use `search_codebase` tool to find relevant functions, components, or logic
2. Use `get_file_summary` to understand a file's structure before reading it  
3. Use `get_chunk` to read a specific function without loading the whole file
4. Only read full files when the chunk content is insufficient

## Project context:
<!-- Add your project-specific context here -->
```

---

## Step 5 — (Optional) Start the file watcher

Keep the index fresh as you code:

```bash
python .claude-memory/main.py watch &
```

---

## Verifying It Works

In a Copilot CLI session, ask:

```
Search the codebase for the WebSocket connection handler
```

Copilot should call the `search_codebase` tool and return relevant chunks from your indexed codebase.

---

## Using Both Claude Code and Copilot CLI

Since the MCP server is the same process regardless of which client connects to it, you can have both configured simultaneously. Both read from the same LanceDB index.

The only difference is where the config lives:

| Client | Config file | 
|---|---|
| Claude Code | `.claude/config.json` |
| GitHub Copilot CLI | `.copilot/mcp.json` |

Both point to the same command: `python .claude-memory/main.py serve`

---

## Troubleshooting

**MCP server not detected:**
- Verify your Copilot CLI version supports MCP: `gh copilot --version`
- Run `python .claude-memory/main.py serve` manually and confirm it starts without errors
- Ensure Python is in your `$PATH`: `which python`
- Check the `cwd` uses an absolute path

**"Index is empty" errors:**
- Run `python .claude-memory/main.py index` to build the initial index
- Verify `config.json` extensions and ignore patterns are correct

**Ollama connection errors:**
- Verify Ollama is running: `ollama list`
- Verify model is available: `ollama run nomic-embed-text "test"`
- Check `embedding.ollama.base_url` in `config.json`

**Tools not appearing:**
- Some Copilot CLI versions require explicit tool approval on first use
- Try listing tools explicitly: `What MCP tools are available?`
- Check Copilot CLI logs for MCP connection errors
