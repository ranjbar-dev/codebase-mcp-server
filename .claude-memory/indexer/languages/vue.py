"""Vue Single File Component chunker using regex-based block extraction."""

import re
from pathlib import Path

from .base import BaseChunker, CodeChunk

# Matches <script>, <script setup>, <template>, <style>, <style scoped>, etc.
# Captures the full block including opening and closing tags.
_BLOCK_RE = re.compile(
    r"(?P<open><(?P<tag>script|template|style)(?P<attrs>[^>]*)>)"
    r"(?P<inner>.*?)"
    r"(?P<close></(?P=tag)>)",
    re.DOTALL,
)


def _resolve_names(tag: str, attrs: str) -> tuple[str, str]:
    """Return (chunk_type, name) for a Vue SFC block.

    Args:
        tag: The HTML tag name (``script``, ``template``, or ``style``).
        attrs: The raw attribute string from the opening tag.

    Returns:
        A ``(chunk_type, name)`` tuple.  For example ``("script", "script_setup")``
        when the block is ``<script setup>``.
    """
    chunk_type = tag

    if tag == "script":
        name = "script_setup" if re.search(r"\bsetup\b", attrs) else "script"
    elif tag == "style":
        name = "style_scoped" if re.search(r"\bscoped\b", attrs) else "style"
    else:
        name = tag

    return chunk_type, name


def _line_number(content: str, char_index: int) -> int:
    """Return the 1-indexed line number for *char_index* within *content*."""
    return content.count("\n", 0, char_index) + 1


class VueChunker(BaseChunker):
    """Chunker for Vue Single File Components.

    Splits a ``.vue`` file into its top-level ``<script>``, ``<template>``,
    and ``<style>`` blocks.  Each block becomes one :class:`CodeChunk`.
    Empty blocks (whitespace-only inner content) are skipped.
    """

    language: str = "vue"

    def chunk(self, path: Path, content: str) -> list[CodeChunk]:
        """Split a Vue SFC into semantic chunks (one per block).

        Args:
            path: Relative path from the project root.
            content: Full file content as a string.

        Returns:
            List of :class:`CodeChunk` objects — typically 2–3 per file.
            An empty list is returned when no blocks are detected, which
            signals the caller to fall back to the generic chunker.
        """
        if not content.strip():
            return []

        chunks: list[CodeChunk] = []
        file_path = str(path)

        for m in _BLOCK_RE.finditer(content):
            inner = m.group("inner")
            if not inner.strip():
                continue

            tag = m.group("tag")
            attrs = m.group("attrs")
            chunk_type, name = _resolve_names(tag, attrs)

            block_content = m.group(0)  # full match including tags
            start_line = _line_number(content, m.start())
            end_line = _line_number(content, m.end() - 1)

            chunks.append(
                CodeChunk(
                    content=block_content,
                    file_path=file_path,
                    chunk_type=chunk_type,
                    name=name,
                    start_line=start_line,
                    end_line=end_line,
                    language=self.language,
                )
            )

        return chunks
