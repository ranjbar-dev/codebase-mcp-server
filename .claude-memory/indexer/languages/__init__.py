"""Language chunker registry.

Maps file extensions to their language-specific chunker classes.
Use ``get_chunker()`` to obtain the correct chunker for a given file.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from .generic import GenericChunker
from .go import GoChunker
from .html import HtmlChunker
from .react import ReactChunker
from .typescript import TypeScriptChunker
from .vue import VueChunker

if TYPE_CHECKING:
    from .base import BaseChunker

CHUNKERS: dict[str, type[BaseChunker]] = {
    ".go": GoChunker,
    ".ts": TypeScriptChunker,
    ".js": TypeScriptChunker,
    ".vue": VueChunker,
    ".jsx": ReactChunker,
    ".tsx": ReactChunker,
    ".html": HtmlChunker,
}


def get_chunker(
    extension: str,
    block_size_lines: int = 80,
    chunk_overlap_lines: int = 5,
) -> BaseChunker:
    """Return the appropriate chunker for a file extension.

    If no language-specific chunker is registered for *extension*, the
    generic block chunker is returned as a fallback.

    Args:
        extension: File extension including the dot (e.g. ``".go"``).
        block_size_lines: Block size for the generic chunker.
        chunk_overlap_lines: Overlap lines for the generic chunker.

    Returns:
        An instance of the matching chunker.
    """
    chunker_cls = CHUNKERS.get(extension)
    if chunker_cls is not None:
        return chunker_cls()
    return GenericChunker(
        block_size_lines=block_size_lines,
        chunk_overlap_lines=chunk_overlap_lines,
    )
