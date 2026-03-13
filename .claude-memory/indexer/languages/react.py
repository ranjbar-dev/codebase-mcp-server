"""React JSX/TSX code chunker.

Handles .jsx and .tsx files by detecting top-level declarations
(components, hooks, functions, classes, exports) and splitting the
file at declaration boundaries.  TSX files are handled identically
to JSX — TypeScript type annotations are preserved in chunk content.
"""

import re
from pathlib import Path

from .base import BaseChunker, CodeChunk

# ---------------------------------------------------------------------------
# Declaration patterns — order matters; more specific patterns first.
# ---------------------------------------------------------------------------

_CLASS_COMPONENT_RE = re.compile(
    r"^(?:export\s+)?(?:export\s+default\s+)?"
    r"class\s+(?P<name>\w+)\s+extends\s+(?:React\.)?Component\b"
)

_CLASS_RE = re.compile(
    r"^(?:export\s+)?(?:export\s+default\s+)?"
    r"(?:abstract\s+)?class\s+(?P<name>\w+)"
)

_FUNCTION_RE = re.compile(
    r"^(?:export\s+)?(?:async\s+)?function\s+(?P<name>\w+)\s*[\(<]"
)

_EXPORT_DEFAULT_FUNC_RE = re.compile(
    r"^export\s+default\s+(?:async\s+)?function\s+(?P<name>\w+)\s*[\(<]"
)

_EXPORT_DEFAULT_CLASS_RE = re.compile(
    r"^export\s+default\s+class\s+(?P<name>\w+)"
)

_EXPORT_DEFAULT_BARE_RE = re.compile(
    r"^export\s+default\s+(?P<name>\w+)\s*;?\s*$"
)

_ARROW_RE = re.compile(
    r"^(?:export\s+)?const\s+(?P<name>\w+)\s*"
    r"(?::\s*[\w<>[\]|&(),\s.]+\s*)?=\s*(?:async\s+)?(?:\([^)]*\)|[^=])\s*=>"
)

_ARROW_GENERIC_RE = re.compile(
    r"^(?:export\s+)?const\s+(?P<name>\w+)\s*=\s*(?:async\s+)?\("
)

_EXPORT_CONST_RE = re.compile(
    r"^export\s+const\s+(?P<name>\w+)"
)

_INTERFACE_RE = re.compile(r"^(?:export\s+)?interface\s+(?P<name>\w+)")
_TYPE_RE = re.compile(r"^(?:export\s+)?type\s+(?P<name>\w+)\s*=")

# Ordered list of (raw_type, pattern) — raw_type is refined later.
_DECLARATION_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("class_component", _CLASS_COMPONENT_RE),
    ("interface", _INTERFACE_RE),
    ("type", _TYPE_RE),
    ("export_default_func", _EXPORT_DEFAULT_FUNC_RE),
    ("export_default_class", _EXPORT_DEFAULT_CLASS_RE),
    ("class", _CLASS_RE),
    ("function", _FUNCTION_RE),
    ("arrow", _ARROW_RE),
    ("arrow", _ARROW_GENERIC_RE),
    ("export_const", _EXPORT_CONST_RE),
    ("export_default_bare", _EXPORT_DEFAULT_BARE_RE),
]

_COMMENT_RE = re.compile(r"^\s*(?://|/\*|\*)")
_DECORATOR_RE = re.compile(r"^\s*@\w+")


def _is_context_line(line: str) -> bool:
    """Return True if *line* is a comment or decorator that should attach to
    the following declaration."""
    return bool(_COMMENT_RE.match(line) or _DECORATOR_RE.match(line))


def _classify(raw_type: str, name: str) -> str:
    """Map a raw detection type and identifier *name* to a semantic chunk type.

    Classification rules (applied in order):
      1. Class components (extends Component) → ``"component"``
      2. Names starting with an uppercase letter (function/arrow) → ``"component"``
      3. Names starting with ``use`` → ``"hook"``
      4. ``export default`` statements → ``"export"``
      5. Everything else → ``"function"``
    """
    if raw_type == "class_component":
        return "component"

    if raw_type in ("export_default_func", "export_default_class", "export_default_bare"):
        # An export default of a capitalized name is still a component.
        if name and name[0].isupper():
            return "component"
        if name and name.startswith("use"):
            return "hook"
        return "export"

    if raw_type == "export_const":
        if name and name[0].isupper():
            return "component"
        if name and name.startswith("use"):
            return "hook"
        return "export"

    # Regular function / arrow / class declarations
    if name and name[0].isupper():
        return "component"
    if name and name.startswith("use"):
        return "hook"

    return "function"


class ReactChunker(BaseChunker):
    """Chunker for React JSX (.jsx) and TSX (.tsx) files.

    Parses files similarly to TypeScript but applies additional heuristics
    to classify declarations as components, hooks, exports, or plain
    functions.  Class components (``extends Component`` /
    ``extends React.Component``) are also recognised.
    """

    language: str = "react"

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

        lines = content.splitlines(keepends=True)
        file_path = str(path)

        # --- Locate declaration boundaries --------------------------------
        declarations: list[tuple[int, str, str]] = []  # (line_idx, raw_type, name)

        for idx, line in enumerate(lines):
            stripped = line.lstrip()
            for raw_type, pattern in _DECLARATION_PATTERNS:
                m = pattern.match(stripped)
                if m:
                    name = m.group("name") or ""
                    declarations.append((idx, raw_type, name))
                    break

        if not declarations:
            return []

        # --- Build chunks --------------------------------------------------
        chunks: list[CodeChunk] = []

        for i, (decl_idx, raw_type, name) in enumerate(declarations):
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
                boundary = next_decl_idx
                while boundary > 0 and _is_context_line(lines[boundary - 1]):
                    if boundary - 1 <= decl_idx:
                        break
                    boundary -= 1
                end_idx = boundary - 1
            else:
                end_idx = len(lines) - 1

            # Strip empty trailing blank lines within the chunk.
            while end_idx > start_idx and not lines[end_idx].strip():
                end_idx -= 1

            chunk_content = "".join(lines[start_idx : end_idx + 1])
            chunk_type = _classify(raw_type, name)

            # Anonymous / unnamed exports → use file stem as name.
            if not name:
                name = path.stem
                chunk_type = "export"

            chunks.append(
                CodeChunk(
                    content=chunk_content,
                    file_path=file_path,
                    chunk_type=chunk_type,
                    name=name,
                    start_line=start_idx + 1,  # 1-indexed
                    end_line=end_idx + 1,  # 1-indexed, inclusive
                    language=self.language,
                )
            )

        return chunks
