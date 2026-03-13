"""HTML language chunker using regex-based pattern matching."""

import re
from pathlib import Path

from .base import BaseChunker, CodeChunk

# Inline <script> blocks (no src attribute). DOTALL so '.' matches newlines.
_SCRIPT_RE = re.compile(
    r"<script(?![^>]*\bsrc\s*=)[^>]*>(.*?)</script>",
    re.DOTALL | re.IGNORECASE,
)

# Landmark / semantic HTML tags we care about.
_LANDMARK_TAGS = {"main", "nav", "article", "section", "header", "footer", "aside"}

# Opening landmark tag (captures tag name and attributes).
_OPEN_TAG_RE = re.compile(
    r"<(?P<tag>" + "|".join(_LANDMARK_TAGS) + r")(?P<attrs>[^>]*)>",
    re.IGNORECASE,
)

# Extract id="..." from an opening tag's attribute string.
_ID_ATTR_RE = re.compile(r"""\bid\s*=\s*["'](?P<id>[^"']+)["']""", re.IGNORECASE)


def _line_number(content: str, char_offset: int) -> int:
    """Return the 1-indexed line number for *char_offset* in *content*."""
    return content.count("\n", 0, char_offset) + 1


def _find_matching_close(content: str, tag: str, open_end: int) -> int | None:
    """Find the end position of the matching closing tag, handling nesting.

    Args:
        content: Full HTML content.
        tag: The tag name (e.g. "main").
        open_end: Character offset right after the opening tag's ``>``.

    Returns:
        Character offset right after the closing ``</tag>``, or ``None``
        if no matching close is found.
    """
    open_re = re.compile(rf"<{tag}[\s>]", re.IGNORECASE)
    close_re = re.compile(rf"</{tag}\s*>", re.IGNORECASE)
    depth = 1
    pos = open_end
    while depth > 0:
        open_m = open_re.search(content, pos)
        close_m = close_re.search(content, pos)
        if close_m is None:
            return None
        if open_m is not None and open_m.start() < close_m.start():
            depth += 1
            pos = open_m.end()
        else:
            depth -= 1
            if depth == 0:
                return close_m.end()
            pos = close_m.end()
    return None  # pragma: no cover


class HtmlChunker(BaseChunker):
    """Chunker for HTML files.

    Extracts semantically meaningful sections from HTML:
    - Inline ``<script>`` blocks (ignoring external scripts with ``src``)
    - Landmark / semantic tags: ``<main>``, ``<nav>``, ``<article>``,
      ``<section>``, ``<header>``, ``<footer>``, ``<aside>``

    Handles nested landmark tags correctly (e.g. ``<section>`` inside
    ``<main>``).  Returns an empty list when neither inline scripts nor
    landmark tags are found, signalling the caller to fall back to the
    generic chunker.
    """

    language: str = "html"

    def chunk(self, path: Path, content: str) -> list[CodeChunk]:
        """Split HTML source into semantic chunks.

        Args:
            path: Relative path from the project root.
            content: Full file content as a string.

        Returns:
            List of ``CodeChunk`` objects.  An empty list is returned when
            no inline scripts or landmark sections are found.
        """
        if not content.strip():
            return []

        file_path = str(path)
        chunks: list[CodeChunk] = []

        # --- Inline <script> blocks ---
        script_matches = list(_SCRIPT_RE.finditer(content))
        for idx, m in enumerate(script_matches):
            body = m.group(1)
            # Skip scripts that are empty or whitespace-only
            if not body.strip():
                continue
            full_match = m.group(0)
            start = _line_number(content, m.start())
            end = _line_number(content, m.end() - 1)
            name = "script" if len(script_matches) == 1 else f"script_{idx + 1}"
            chunks.append(
                CodeChunk(
                    content=full_match,
                    file_path=file_path,
                    chunk_type="script",
                    name=name,
                    start_line=start,
                    end_line=end,
                    language=self.language,
                )
            )

        # --- Landmark / semantic sections ---
        for m in _OPEN_TAG_RE.finditer(content):
            tag = m.group("tag").lower()
            attrs = m.group("attrs")
            open_end = m.end()  # position right after '>'

            close_end = _find_matching_close(content, tag, open_end)
            if close_end is None:
                continue

            full_match = content[m.start():close_end]
            start = _line_number(content, m.start())
            end = _line_number(content, close_end - 1)

            # For <section id="xyz">, use the id as the chunk name.
            name = tag
            if tag == "section":
                id_m = _ID_ATTR_RE.search(attrs)
                if id_m:
                    name = id_m.group("id")

            chunks.append(
                CodeChunk(
                    content=full_match,
                    file_path=file_path,
                    chunk_type="section",
                    name=name,
                    start_line=start,
                    end_line=end,
                    language=self.language,
                )
            )

        return chunks
