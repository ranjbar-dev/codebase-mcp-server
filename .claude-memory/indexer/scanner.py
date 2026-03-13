"""File discovery, MD5 hash tracking, and change detection.

Walks the project tree respecting extension filters, ignore patterns,
and file-size limits from the configuration.  Compares on-disk hashes
against the database to categorise files as new, changed, or deleted.
"""

from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass, field
from fnmatch import fnmatch
from pathlib import Path

from core.config import Config
from core.database import Database


# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------


@dataclass
class ScanResult:
    """Results of scanning the project directory."""

    new_files: list[str] = field(default_factory=list)
    changed_files: list[str] = field(default_factory=list)
    deleted_files: list[str] = field(default_factory=list)
    file_hashes: dict[str, str] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def compute_file_hash(file_path: Path) -> str:
    """Compute the MD5 hex-digest of a file's contents."""
    hasher = hashlib.md5()
    with open(file_path, "rb") as fh:
        for chunk in iter(lambda: fh.read(8192), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def _is_ignored(rel_path: str, parts: tuple[str, ...], ignore_patterns: list[str]) -> bool:
    """Return ``True`` if *rel_path* should be skipped.

    Plain names (no glob meta-characters) match any path component.
    Patterns containing ``*``, ``?``, or ``[`` are matched against the
    full relative path with :func:`fnmatch.fnmatch`.
    """
    for pattern in ignore_patterns:
        is_glob = any(ch in pattern for ch in ("*", "?", "["))
        if is_glob:
            if fnmatch(rel_path, pattern):
                return True
        else:
            if pattern in parts:
                return True
    return False


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def scan_project(
    config: Config,
    database: Database,
    diff_only: bool = False,
) -> ScanResult:
    """Scan the project tree and detect new, changed, and deleted files.

    Parameters
    ----------
    config:
        Project configuration.
    database:
        Database instance (used to read existing hashes).
    diff_only:
        If ``True``, only return changed/new/deleted files.
        If ``False``, treat all discovered files as "new" (full re-index).
    """
    root = config.project.root
    extensions = set(config.indexer.extensions)
    ignore_patterns = config.indexer.ignore
    max_bytes = config.indexer.max_file_size_kb * 1024

    db_hashes = database.get_file_hashes()

    discovered: dict[str, str] = {}  # rel_path -> md5

    for dirpath, dirnames, filenames in os.walk(root):
        # Build relative directory path for ignore checks
        rel_dir = os.path.relpath(dirpath, root)
        if rel_dir == ".":
            rel_dir_parts: tuple[str, ...] = ()
        else:
            rel_dir_parts = Path(rel_dir).parts

        # Prune ignored directories in-place so os.walk skips them
        dirnames[:] = [
            d for d in dirnames
            if not _is_ignored(
                str(Path(*rel_dir_parts, d)) if rel_dir_parts else d,
                (*rel_dir_parts, d),
                ignore_patterns,
            )
        ]

        for fname in filenames:
            full_path = Path(dirpath) / fname
            rel_path = str(full_path.relative_to(root)).replace("\\", "/")
            parts = Path(rel_path).parts

            # Extension filter
            ext = full_path.suffix
            if ext not in extensions:
                continue

            # Ignore filter
            if _is_ignored(rel_path, parts, ignore_patterns):
                continue

            # Size filter
            try:
                if full_path.stat().st_size > max_bytes:
                    continue
            except OSError:
                continue

            # Compute hash
            try:
                file_hash = compute_file_hash(full_path)
            except OSError:
                continue

            discovered[rel_path] = file_hash

    # ----- Categorise files ------------------------------------------------

    discovered_set = set(discovered)
    db_set = set(db_hashes)

    if diff_only:
        new_files = sorted(discovered_set - db_set)
        deleted_files = sorted(db_set - discovered_set)
        changed_files = sorted(
            p for p in discovered_set & db_set
            if discovered[p] != db_hashes[p]
        )
    else:
        # Full re-index: everything on disk is "new"; anything only in DB is deleted
        new_files = sorted(discovered_set)
        changed_files = []
        deleted_files = sorted(db_set - discovered_set)

    return ScanResult(
        new_files=new_files,
        changed_files=changed_files,
        deleted_files=deleted_files,
        file_hashes=discovered,
    )
