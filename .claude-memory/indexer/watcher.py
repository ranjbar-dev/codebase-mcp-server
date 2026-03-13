"""Watchdog-based file watcher for incremental re-indexing.

Monitors the project directory for file changes and triggers re-indexing
of individual files using debounced timers so rapid edits don't cause
redundant work.
"""

from __future__ import annotations

import sys
import threading
from fnmatch import fnmatch
from pathlib import Path
from typing import Dict

from watchdog.events import (
    FileCreatedEvent,
    FileDeletedEvent,
    FileModifiedEvent,
    FileMovedEvent,
    FileSystemEvent,
    FileSystemEventHandler,
)
from watchdog.observers import Observer

from core.config import Config
from core.database import Database
from core.embedder import Embedder
from indexer.pipeline import index_file


def _log(message: str) -> None:
    """Write a diagnostic message to *stderr*."""
    print(message, file=sys.stderr, flush=True)


def _matches_any(path: str, patterns: list[str]) -> bool:
    """Return ``True`` if *path* matches any of the given glob *patterns*.

    Each path component is tested independently so that a pattern like
    ``node_modules`` matches ``node_modules/foo.js`` while ``*.tmp``
    matches ``src/scratch.tmp``.
    """
    parts = Path(path).parts
    for pattern in patterns:
        # Match against the full relative path.
        if fnmatch(path, pattern):
            return True
        # Match against each individual component (directory or filename).
        if any(fnmatch(part, pattern) for part in parts):
            return True
    return False


class _DebouncedHandler(FileSystemEventHandler):
    """Watchdog event handler with per-file debouncing.

    Each incoming file-system event resets a :class:`threading.Timer` for the
    affected path.  The re-index callback only fires once the file has been
    quiet for *debounce_seconds*.
    """

    def __init__(
        self,
        config: Config,
        database: Database,
        embedder: Embedder,
    ) -> None:
        super().__init__()
        self._config = config
        self._database = database
        self._embedder = embedder
        self._root = Path(config.project.root).resolve()
        self._ignore_patterns: list[str] = (
            list(config.indexer.ignore) + list(config.watcher.ignore_patterns)
        )
        self._extensions: set[str] = set(config.indexer.extensions)
        self._debounce: float = config.watcher.debounce_seconds

        self._lock = threading.Lock()
        self._timers: Dict[str, threading.Timer] = {}

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _relative(self, absolute_path: str) -> str | None:
        """Return a POSIX-style path relative to the project root.

        Returns ``None`` if the path is outside the project root.
        """
        try:
            return Path(absolute_path).resolve().relative_to(self._root).as_posix()
        except ValueError:
            return None

    def _should_ignore(self, rel_path: str) -> bool:
        """Return ``True`` if *rel_path* should be skipped."""
        return _matches_any(rel_path, self._ignore_patterns)

    def _has_valid_extension(self, rel_path: str) -> bool:
        """Return ``True`` if the file's suffix is in the configured set."""
        return Path(rel_path).suffix in self._extensions

    # ------------------------------------------------------------------
    # Re-index / delete actions
    # ------------------------------------------------------------------

    def _reindex(self, rel_path: str) -> None:
        """Re-index a single file and log the result."""
        _log(f"File changed: {rel_path} (re-indexing...)")
        try:
            chunk_count = index_file(
                self._config, rel_path, self._database, self._embedder
            )
            _log(f"Re-indexed: {chunk_count} chunks")
        except Exception as exc:  # noqa: BLE001
            _log(f"Error re-indexing {rel_path}: {exc}")

    def _delete(self, rel_path: str) -> None:
        """Remove all stored chunks for a deleted file."""
        _log(f"File deleted: {rel_path} (removing from index...)")
        try:
            self._database.delete_by_file(rel_path)
        except Exception as exc:  # noqa: BLE001
            _log(f"Error removing {rel_path}: {exc}")

    # ------------------------------------------------------------------
    # Debounce machinery
    # ------------------------------------------------------------------

    def _schedule(self, rel_path: str, callback: ...) -> None:  # type: ignore[override]
        """Cancel any pending timer for *rel_path* and start a new one."""
        with self._lock:
            existing = self._timers.pop(rel_path, None)
            if existing is not None:
                existing.cancel()
            timer = threading.Timer(self._debounce, callback, args=(rel_path,))
            timer.daemon = True
            self._timers[rel_path] = timer
            timer.start()

    # ------------------------------------------------------------------
    # Watchdog event callbacks
    # ------------------------------------------------------------------

    def on_created(self, event: FileSystemEvent) -> None:  # noqa: D401
        """Handle file-created events."""
        if event.is_directory:
            return
        self._handle_change(event.src_path)

    def on_modified(self, event: FileSystemEvent) -> None:  # noqa: D401
        """Handle file-modified events."""
        if event.is_directory:
            return
        self._handle_change(event.src_path)

    def on_moved(self, event: FileSystemEvent) -> None:  # noqa: D401
        """Handle file-moved/renamed events.

        The old path is treated as a deletion and the new path as a
        creation.
        """
        if event.is_directory:
            return
        assert isinstance(event, FileMovedEvent)

        old_rel = self._relative(event.src_path)
        if old_rel and not self._should_ignore(old_rel):
            self._schedule(old_rel, self._delete)

        new_rel = self._relative(event.dest_path)
        if new_rel and self._has_valid_extension(new_rel) and not self._should_ignore(new_rel):
            self._schedule(new_rel, self._reindex)

    def on_deleted(self, event: FileSystemEvent) -> None:  # noqa: D401
        """Handle file-deleted events."""
        if event.is_directory:
            return
        rel_path = self._relative(event.src_path)
        if rel_path is None or self._should_ignore(rel_path):
            return
        self._schedule(rel_path, self._delete)

    def _handle_change(self, absolute_path: str) -> None:
        """Common logic for created / modified events."""
        rel_path = self._relative(absolute_path)
        if rel_path is None:
            return
        if not self._has_valid_extension(rel_path):
            return
        if self._should_ignore(rel_path):
            return
        self._schedule(rel_path, self._reindex)


# ------------------------------------------------------------------
# Public API
# ------------------------------------------------------------------


def watch(config: Config) -> None:
    """Start watching the project directory for file changes.

    Blocks indefinitely.  Re-indexes individual files as they change.
    Uses debouncing to avoid re-indexing on every keystroke.
    All output goes to *stderr*.

    Parameters
    ----------
    config:
        Fully-loaded application configuration.

    Raises
    ------
    KeyboardInterrupt
        Caught internally to stop the observer gracefully.
    """
    database = Database(config.database.path, config.database.table_name)
    embedder = Embedder(config.embedding)

    handler = _DebouncedHandler(config, database, embedder)
    observer = Observer()
    observer.schedule(handler, str(config.project.root), recursive=True)

    observer.start()
    _log(f"Watching project at {config.project.root}...")

    try:
        observer.join()
    except KeyboardInterrupt:
        _log("\nStopping watcher...")
        observer.stop()

    observer.join()
    _log("Watcher stopped.")
