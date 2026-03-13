"""Go language chunker using regex-based pattern matching."""

import re
from pathlib import Path

from .base import BaseChunker, CodeChunk

# Patterns for top-level Go declarations
_FUNC_RE = re.compile(r"^func\s+(?P<name>\w+)\s*\(")
_METHOD_RE = re.compile(r"^func\s+\([^)]+\)\s*(?P<name>\w+)\s*\(")
_STRUCT_RE = re.compile(r"^type\s+(?P<name>\w+)\s+struct\b")
_INTERFACE_RE = re.compile(r"^type\s+(?P<name>\w+)\s+interface\b")

_DECLARATION_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (_METHOD_RE, "method"),
    (_FUNC_RE, "function"),
    (_STRUCT_RE, "struct"),
    (_INTERFACE_RE, "interface"),
]


def _match_declaration(line: str) -> tuple[str, str] | None:
    """Return (chunk_type, name) if *line* starts a Go declaration, else None."""
    for pattern, chunk_type in _DECLARATION_PATTERNS:
        m = pattern.match(line)
        if m:
            return chunk_type, m.group("name")
    return None


def _leading_comment_start(lines: list[str], decl_idx: int) -> int:
    """Walk backwards from *decl_idx* to find the first contiguous comment line."""
    idx = decl_idx - 1
    while idx >= 0 and lines[idx].lstrip().startswith("//"):
        idx -= 1
    return idx + 1


class GoChunker(BaseChunker):
    """Chunker for Go source files.

    Identifies top-level function, method, struct, and interface declarations
    by scanning for declaration-start lines and treating everything between
    two consecutive declaration starts as one chunk.  Comments immediately
    above a declaration are included in its chunk.
    """

    language: str = "go"

    def chunk(self, path: Path, content: str) -> list[CodeChunk]:
        """Split Go source into semantic chunks.

        Args:
            path: Relative path from the project root.
            content: Full file content as a string.

        Returns:
            List of ``CodeChunk`` objects.  An empty list is returned when
            no top-level declarations are found (e.g. constants-only files),
            which signals the caller to fall back to the generic chunker.
        """
        lines = content.splitlines()
        if not lines:
            return []

        # Collect (line_index, chunk_type, name) for every declaration
        declarations: list[tuple[int, str, str]] = []
        for idx, line in enumerate(lines):
            stripped = line.strip()
            match = _match_declaration(stripped)
            if match:
                declarations.append((idx, match[0], match[1]))

        if not declarations:
            return []

        chunks: list[CodeChunk] = []
        file_path = str(path)

        for i, (decl_idx, chunk_type, name) in enumerate(declarations):
            # Content extends from this declaration to the line before the
            # next declaration (or EOF for the last one).
            if i + 1 < len(declarations):
                end_idx = declarations[i + 1][0] - 1
                # Exclude blank lines that sit between two declarations
                while end_idx > decl_idx and not lines[end_idx].strip():
                    end_idx -= 1
            else:
                end_idx = len(lines) - 1

            # Include leading comment block
            comment_start = _leading_comment_start(lines, decl_idx)

            chunk_lines = lines[comment_start : end_idx + 1]
            chunk_content = "\n".join(chunk_lines)

            chunks.append(
                CodeChunk(
                    content=chunk_content,
                    file_path=file_path,
                    chunk_type=chunk_type,
                    name=name,
                    start_line=comment_start + 1,  # 1-indexed
                    end_line=end_idx + 1,  # 1-indexed, inclusive
                    language=self.language,
                )
            )

        return chunks
