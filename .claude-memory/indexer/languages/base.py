"""Base interfaces for language-specific code chunkers."""

from dataclasses import dataclass
from pathlib import Path


@dataclass
class CodeChunk:
    """A semantically meaningful chunk of source code."""

    content: str  # raw source code of this chunk
    file_path: str  # relative path from project root
    chunk_type: str  # "function", "method", "struct", "interface", "component", "block", etc.
    name: str  # identifier name (function name, struct name, etc.)
    start_line: int  # 1-indexed first line
    end_line: int  # 1-indexed last line (inclusive)
    language: str  # language identifier string


class BaseChunker:
    """Abstract base class for language-specific chunkers."""

    language: str = "unknown"

    def chunk(self, path: Path, content: str) -> list[CodeChunk]:
        """Split file content into semantically meaningful chunks.

        Args:
            path: Relative path from project root.
            content: Full file content as string.

        Returns:
            List of CodeChunk objects. Empty list triggers generic chunker fallback.
        """
        raise NotImplementedError
