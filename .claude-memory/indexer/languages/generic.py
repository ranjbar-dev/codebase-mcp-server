"""Generic fallback chunker that splits files by fixed line count."""

from pathlib import Path

from .base import BaseChunker, CodeChunk


class GenericChunker(BaseChunker):
    """Fallback chunker that splits any file into fixed-size line blocks.

    Splits at blank lines when possible to avoid breaking mid-statement.
    Applies configurable overlap between adjacent blocks.
    """

    language: str = "generic"

    def __init__(
        self,
        block_size_lines: int = 80,
        chunk_overlap_lines: int = 5,
    ) -> None:
        self.block_size_lines = block_size_lines
        self.chunk_overlap_lines = chunk_overlap_lines

    def chunk(self, path: Path, content: str) -> list[CodeChunk]:
        """Split file content into fixed-size line blocks.

        Args:
            path: Relative path from project root.
            content: Full file content as string.

        Returns:
            List of CodeChunk objects. Always non-empty for non-empty files.
        """
        if not content or content.isspace():
            return []

        lines = content.splitlines(keepends=True)
        total_lines = len(lines)

        if total_lines <= self.block_size_lines:
            return [
                CodeChunk(
                    content=content,
                    file_path=str(path),
                    chunk_type="block",
                    name="block_1",
                    start_line=1,
                    end_line=total_lines,
                    language="generic",
                )
            ]

        boundaries = self._compute_boundaries(lines, total_lines)
        return self._build_chunks(lines, boundaries, path)

    def _find_blank_line_near(self, lines: list[str], target: int) -> int:
        """Find the nearest blank line within ±5 lines of target.

        Args:
            lines: All lines of the file.
            target: The ideal split point (0-indexed line after which to split).

        Returns:
            The best split point, preferring blank lines closer to target.
        """
        total = len(lines)
        best = target

        for offset in range(0, 6):
            for candidate in (target + offset, target - offset):
                if 0 <= candidate < total and lines[candidate].strip() == "":
                    return candidate
            # If only one direction is valid, check it alone
            if target + offset < total and lines[target + offset].strip() == "":
                return target + offset
            if target - offset >= 0 and lines[target - offset].strip() == "":
                return target - offset

        return best

    def _compute_boundaries(
        self, lines: list[str], total_lines: int
    ) -> list[tuple[int, int]]:
        """Compute (start, end) pairs as 0-indexed line indices.

        Returns:
            List of (start_idx, end_idx) tuples where both are inclusive
            and 0-indexed.
        """
        boundaries: list[tuple[int, int]] = []
        start = 0

        while start < total_lines:
            raw_end = start + self.block_size_lines - 1

            if raw_end >= total_lines - 1:
                # Last block — take everything remaining.
                boundaries.append((start, total_lines - 1))
                break

            # Try to snap the split point to a nearby blank line.
            split_at = self._find_blank_line_near(lines, raw_end)
            boundaries.append((start, split_at))

            # Next block starts after split, minus overlap.
            next_start = split_at + 1 - self.chunk_overlap_lines
            if next_start <= start:
                # Guarantee forward progress.
                next_start = split_at + 1
            start = next_start

        return boundaries

    def _build_chunks(
        self,
        lines: list[str],
        boundaries: list[tuple[int, int]],
        path: Path,
    ) -> list[CodeChunk]:
        """Build CodeChunk objects from computed boundaries."""
        chunks: list[CodeChunk] = []

        for idx, (start, end) in enumerate(boundaries, start=1):
            chunk_lines = lines[start : end + 1]
            chunks.append(
                CodeChunk(
                    content="".join(chunk_lines),
                    file_path=str(path),
                    chunk_type="block",
                    name=f"block_{idx}",
                    start_line=start + 1,
                    end_line=end + 1,
                    language="generic",
                )
            )

        return chunks
