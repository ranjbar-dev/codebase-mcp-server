"""Orchestrate the full indexing pipeline: scan → chunk → embed → store."""

from __future__ import annotations

import hashlib
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from core.config import Config
from core.database import Database
from core.embedder import Embedder
from indexer.languages import get_chunker
from indexer.languages.base import CodeChunk
from indexer.languages.generic import GenericChunker
from indexer.scanner import scan_project

# Map file extensions to the corresponding attribute name on ChunkerConfig
# so we can check whether a language-specific chunker is enabled.
_EXT_TO_CONFIG_LANG: dict[str, str] = {
    ".go": "go",
    ".ts": "typescript",
    ".js": "javascript",
    ".vue": "vue",
    ".jsx": "react",
    ".tsx": "react",
    ".html": "html",
}


@dataclass
class IndexResult:
    """Statistics from an indexing run."""

    files_processed: int
    chunks_created: int
    files_deleted: int
    elapsed_seconds: float


# ------------------------------------------------------------------
# Helpers
# ------------------------------------------------------------------


def _chunk_id(file_path: str, name: str, start_line: int) -> str:
    """Compute a deterministic chunk ID."""
    return hashlib.md5(f"{file_path}:{name}:{start_line}".encode()).hexdigest()


def _is_language_enabled(config: Config, extension: str) -> bool:
    """Return True if the language mapped to *extension* is enabled in config."""
    lang = _EXT_TO_CONFIG_LANG.get(extension)
    if lang is None:
        return True  # no specific config → treat as enabled (generic)
    lang_cfg = getattr(config.chunker, lang, None)
    if lang_cfg is None:
        return True
    return lang_cfg.enabled


def _chunk_file(
    config: Config,
    relative_path: str,
    content: str,
) -> list[CodeChunk]:
    """Chunk a single file, respecting language enablement and fallback rules."""
    ext = Path(relative_path).suffix
    block_size = config.chunker.generic.block_size_lines or 80
    overlap = config.indexer.chunk_overlap_lines

    chunker = get_chunker(ext, block_size, overlap)

    # If the language-specific chunker is disabled, use generic instead.
    if not isinstance(chunker, GenericChunker) and not _is_language_enabled(config, ext):
        chunker = GenericChunker(
            block_size_lines=block_size,
            chunk_overlap_lines=overlap,
        )

    chunks = chunker.chunk(Path(relative_path), content)

    # Fall back to generic chunker when a language chunker returns nothing.
    if not chunks and not isinstance(chunker, GenericChunker):
        generic = GenericChunker(
            block_size_lines=block_size,
            chunk_overlap_lines=overlap,
        )
        chunks = generic.chunk(Path(relative_path), content)

    return chunks


def _build_records(
    chunks: list[CodeChunk],
    vectors: list[list[float]],
    file_hashes: dict[str, str],
) -> list[dict]:
    """Convert chunks + embedding vectors into database-ready dicts."""
    now = time.time()
    records: list[dict] = []
    for chunk, vector in zip(chunks, vectors):
        records.append(
            {
                "id": _chunk_id(chunk.file_path, chunk.name, chunk.start_line),
                "content": chunk.content,
                "file_path": chunk.file_path,
                "chunk_type": chunk.chunk_type,
                "name": chunk.name,
                "start_line": chunk.start_line,
                "end_line": chunk.end_line,
                "language": chunk.language,
                "file_hash": file_hashes.get(chunk.file_path, ""),
                "indexed_at": now,
                "vector": vector,
            }
        )
    return records


# ------------------------------------------------------------------
# Public API
# ------------------------------------------------------------------


def run_index(config: Config, diff_only: bool = False) -> IndexResult:
    """Run the full indexing pipeline.

    Args:
        config: Project configuration.
        diff_only: If True, only process changed/new files.

    Returns:
        An :class:`IndexResult` with statistics about the run.
    """
    start = time.time()

    database = Database(
        db_path=str(config.project.root / config.database.path),
        table_name=config.database.table_name,
    )
    embedder = Embedder(config.embedding)

    # 1. Scan -----------------------------------------------------------
    scan = scan_project(config, database, diff_only)

    files_to_delete = scan.changed_files + scan.deleted_files
    files_to_process = scan.new_files + scan.changed_files

    # 2. Delete stale chunks --------------------------------------------
    for fpath in files_to_delete:
        database.delete_by_file(fpath)

    print(f"Indexing {len(files_to_process)} files...", file=sys.stderr)

    # 3. Chunk all files ------------------------------------------------
    all_chunks: list[CodeChunk] = []
    files_processed = 0

    for relative_path in files_to_process:
        abs_path = config.project.root / relative_path
        try:
            content = abs_path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue

        chunks = _chunk_file(config, relative_path, content)
        all_chunks.extend(chunks)
        files_processed += 1

    # 4. Embed ----------------------------------------------------------
    if all_chunks:
        contents = [c.content for c in all_chunks]
        vectors = embedder.embed_batch(contents)

        # 5. Build records & upsert -------------------------------------
        records = _build_records(all_chunks, vectors, scan.file_hashes)
        database.upsert_chunks(records)

    elapsed = time.time() - start
    result = IndexResult(
        files_processed=files_processed,
        chunks_created=len(all_chunks),
        files_deleted=len(scan.deleted_files),
        elapsed_seconds=round(elapsed, 2),
    )

    print(
        f"Created {result.chunks_created} chunks in {result.elapsed_seconds}s",
        file=sys.stderr,
    )
    return result


def index_file(
    config: Config,
    file_path: str,
    database: Database,
    embedder: Embedder,
) -> int:
    """Index a single file. Returns number of chunks created.

    Used by the watcher for incremental single-file re-indexing.

    Args:
        config: Project configuration.
        file_path: Relative path from project root.
        database: An open :class:`Database` instance.
        embedder: An initialised :class:`Embedder` instance.

    Returns:
        The number of chunks written to the database.
    """
    database.delete_by_file(file_path)

    abs_path = config.project.root / file_path
    try:
        content = abs_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return 0

    chunks = _chunk_file(config, file_path, content)
    if not chunks:
        return 0

    contents = [c.content for c in chunks]
    vectors = embedder.embed_batch(contents)

    file_hash = hashlib.md5(content.encode()).hexdigest()
    file_hashes = {file_path: file_hash}

    records = _build_records(chunks, vectors, file_hashes)
    database.upsert_chunks(records)

    return len(records)
