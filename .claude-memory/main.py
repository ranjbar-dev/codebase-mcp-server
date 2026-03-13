#!/usr/bin/env python3
"""CLI entrypoint for codebase-mcp-server.

Usage:
    python main.py index          Full index of the project
    python main.py index --diff   Only re-index changed files
    python main.py watch          Watch for changes and auto-reindex
    python main.py serve          Start MCP server (used by AI tools)
    python main.py stats          Show index statistics
    python main.py reset          Wipe and rebuild the index
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

# Ensure the .claude-memory directory is on sys.path so that
# ``import core``, ``import indexer``, etc. resolve correctly.
_SELF_DIR = Path(__file__).resolve().parent
if str(_SELF_DIR) not in sys.path:
    sys.path.insert(0, str(_SELF_DIR))

from core.config import ConfigError, load_config  # noqa: E402
from core.database import Database  # noqa: E402


def _make_db(config):
    """Create a Database instance from config."""
    return Database(
        db_path=str(config.project.root / config.database.path),
        table_name=config.database.table_name,
    )


def cmd_index(args: argparse.Namespace) -> None:
    """Run the indexing pipeline."""
    from indexer.pipeline import run_index

    config = load_config()
    mode = "diff" if args.diff else "full"
    print(f"Starting {mode} index for '{config.project.name}'...", file=sys.stderr)

    result = run_index(config, diff_only=args.diff)

    print(
        f"\nDone — {result.files_processed} files, "
        f"{result.chunks_created} chunks, "
        f"{result.files_deleted} deleted, "
        f"{result.elapsed_seconds}s",
        file=sys.stderr,
    )


def cmd_watch(args: argparse.Namespace) -> None:
    """Start the file watcher."""
    from indexer.watcher import watch

    config = load_config()
    print(f"Watching '{config.project.name}' for changes...", file=sys.stderr)
    watch(config)


def cmd_serve(args: argparse.Namespace) -> None:
    """Start the MCP server."""
    from mcp_server.server import serve

    config = load_config()
    serve(config)


def cmd_stats(args: argparse.Namespace) -> None:
    """Show index statistics."""
    config = load_config()
    database = _make_db(config)
    stats = database.get_stats()

    lang_parts = ", ".join(
        f"{lang} ({count})"
        for lang, count in sorted(stats["languages"].items(), key=lambda x: -x[1])
    )

    last_ts = stats["last_indexed_at"]
    if last_ts is not None:
        last_str = datetime.fromtimestamp(last_ts, tz=timezone.utc).strftime(
            "%Y-%m-%d %H:%M:%S"
        )
    else:
        last_str = "never"

    print(f"codebase-mcp-server stats")
    print(f"{'─' * 25}")
    print(f"Project:       {config.project.name}")
    print(f"Chunks:        {stats['total_chunks']:,}")
    print(f"Files:         {stats['unique_files']:,}")
    print(f"Languages:     {lang_parts or 'none'}")
    print(f"DB path:       {config.database.path}")
    print(f"Last indexed:  {last_str}")


def cmd_reset(args: argparse.Namespace) -> None:
    """Wipe the index and rebuild from scratch."""
    config = load_config()
    database = _make_db(config)

    print("Dropping existing index...", file=sys.stderr)
    database.drop_table()

    from indexer.pipeline import run_index

    print("Rebuilding full index...", file=sys.stderr)
    result = run_index(config, diff_only=False)

    print(
        f"\nReset complete — {result.files_processed} files, "
        f"{result.chunks_created} chunks, "
        f"{result.elapsed_seconds}s",
        file=sys.stderr,
    )


def main() -> None:
    """Parse CLI arguments and dispatch to the appropriate command."""
    parser = argparse.ArgumentParser(
        prog="codebase-mcp-server",
        description="Per-project semantic code indexer and MCP server.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    # index
    index_parser = subparsers.add_parser("index", help="Index the project")
    index_parser.add_argument(
        "--diff",
        action="store_true",
        help="Only re-index changed files",
    )
    index_parser.set_defaults(func=cmd_index)

    # watch
    watch_parser = subparsers.add_parser("watch", help="Watch for file changes")
    watch_parser.set_defaults(func=cmd_watch)

    # serve
    serve_parser = subparsers.add_parser("serve", help="Start MCP server")
    serve_parser.set_defaults(func=cmd_serve)

    # stats
    stats_parser = subparsers.add_parser("stats", help="Show index statistics")
    stats_parser.set_defaults(func=cmd_stats)

    # reset
    reset_parser = subparsers.add_parser("reset", help="Wipe and rebuild index")
    reset_parser.set_defaults(func=cmd_reset)

    args = parser.parse_args()

    try:
        args.func(args)
    except ConfigError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        sys.exit(1)
    except KeyboardInterrupt:
        print("\nInterrupted.", file=sys.stderr)
        sys.exit(130)


if __name__ == "__main__":
    main()
