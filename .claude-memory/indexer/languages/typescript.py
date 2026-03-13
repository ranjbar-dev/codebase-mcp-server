"""TypeScript and JavaScript code chunker.

Handles .ts and .js files by detecting top-level declarations
(functions, classes, arrow functions, exports, types, interfaces)
and splitting the file at declaration boundaries.
"""

import re
from pathlib import Path

from .base import BaseChunker, CodeChunk

# Patterns that identify the start of a new declaration.
# Order matters — more specific patterns are checked first.
_DECLARATION_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("interface", re.compile(r"^(?:export\s+)?interface\s+(\w+)")),
    ("type", re.compile(r"^(?:export\s+)?type\s+(\w+)\s*=")),
    ("class", re.compile(r"^(?:export\s+)?(?:abstract\s+)?class\s+(\w+)")),
    ("function", re.compile(r"^(?:export\s+)?(?:async\s+)?function\s+(\w+)\s*\(")),
    (
        "arrow",
        re.compile(
            r"^(?:export\s+)?const\s+(\w+)\s*=\s*(?:async\s+)?\("
        ),
    ),
    (
        "export",
        re.compile(
            r"^export\s+default\s+(?:(?:async\s+)?function\s+(\w+)|class\s+(\w+)|(\w+))"
        ),
    ),
    ("export", re.compile(r"^export\s+const\s+(\w+)")),
]

_COMMENT_RE = re.compile(r"^\s*(?://|/\*|\*)")
_DECORATOR_RE = re.compile(r"^\s*@\w+")


def _is_context_line(line: str) -> bool:
    """Return True if *line* is a comment or decorator that should attach to
    the following declaration."""
    return bool(_COMMENT_RE.match(line) or _DECORATOR_RE.match(line))


def _extract_name(match: re.Match[str]) -> str:
    """Return the first non-None capture group from *match*."""
    for group in match.groups():
        if group is not None:
            return group
    return ""


class TypeScriptChunker(BaseChunker):
    """Chunker for TypeScript (.ts) and JavaScript (.js) files."""

    language: str = "typescript"

    def chunk(self, path: Path, content: str) -> list[CodeChunk]:
        """Split *content* into semantic code chunks.

        Args:
            path: Relative path from the project root.
            content: Full file content as a string.

        Returns:
            A list of :class:`CodeChunk` objects.  Returns an empty list when
            no declarations are found so the pipeline can fall back to the
            generic chunker.
        """
        if not content.strip():
            return []

        lang = "javascript" if path.suffix == ".js" else "typescript"
        lines = content.splitlines(keepends=True)
        file_path = str(path)

        # --- Locate declaration boundaries --------------------------------
        declarations: list[tuple[int, str, str]] = []  # (line_idx, chunk_type, name)

        for idx, line in enumerate(lines):
            stripped = line.lstrip()
            for chunk_type, pattern in _DECLARATION_PATTERNS:
                m = pattern.match(stripped)
                if m:
                    name = _extract_name(m)
                    declarations.append((idx, chunk_type, name))
                    break

        if not declarations:
            return []

        # --- Build chunks --------------------------------------------------
        chunks: list[CodeChunk] = []

        for i, (decl_idx, chunk_type, name) in enumerate(declarations):
            # Walk backwards to include leading comments / decorators.
            start_idx = decl_idx
            while start_idx > 0 and _is_context_line(lines[start_idx - 1]):
                # Don't cross into a previous declaration's range.
                if i > 0 and start_idx - 1 < declarations[i - 1][0]:
                    break
                start_idx -= 1

            # Chunk extends to the line before the next declaration's context,
            # or to the end of the file.
            if i + 1 < len(declarations):
                next_decl_idx = declarations[i + 1][0]
                # Walk next declaration's context lines backwards to find the
                # true boundary so those lines belong to the *next* chunk.
                boundary = next_decl_idx
                while boundary > 0 and _is_context_line(lines[boundary - 1]):
                    if boundary - 1 <= decl_idx:
                        break
                    boundary -= 1
                end_idx = boundary - 1
            else:
                end_idx = len(lines) - 1

            # Skip empty trailing blank lines within the chunk.
            while end_idx > start_idx and not lines[end_idx].strip():
                end_idx -= 1

            chunk_content = "".join(lines[start_idx : end_idx + 1])

            # Anonymous exports without an identifier → file-level block.
            if not name:
                name = path.stem
                chunk_type = "block"

            chunks.append(
                CodeChunk(
                    content=chunk_content,
                    file_path=file_path,
                    chunk_type=chunk_type,
                    name=name,
                    start_line=start_idx + 1,
                    end_line=end_idx + 1,
                    language=lang,
                )
            )

        return chunks
