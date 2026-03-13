# Contributing

Thank you for your interest in contributing to `codebase-mcp-server`. This document explains how to contribute effectively.

---

## What We Welcome

- New language chunkers (PHP, Python, Rust, C#, Ruby, etc.)
- Improvements to existing chunkers (better pattern matching, edge cases)
- New MCP tools
- Bug fixes
- Documentation improvements
- Example configs for common project types

---

## Getting Started

### 1. Clone the repository

```bash
git clone https://github.com/your-username/codebase-mcp-server.git
cd codebase-mcp-server
```

### 2. Set up your development environment

```bash
cd .claude-memory
pip install -r requirements.txt
pip install pytest pytest-cov
```

### 3. Install Ollama and the embedding model

```bash
# Install Ollama: https://ollama.com
ollama pull nomic-embed-text
```

### 4. Run the tests

```bash
cd .claude-memory
pytest tests/ -v
```

All tests must pass before submitting a pull request.

---

## Adding a New Language Chunker

This is the most common contribution. Here is the exact process:

### Step 1 — Create the chunker file

Create `indexer/languages/yourlang.py`:

```python
from pathlib import Path
from typing import List
from .base import BaseChunker, CodeChunk

class YourLangChunker(BaseChunker):
    """
    Chunker for YourLang (.yourlang) files.
    
    Splits by: function declarations, class declarations, ...
    Falls back to generic chunker if no declarations are found.
    """
    
    language = "yourlang"
    
    def chunk(self, path: Path, content: str) -> List[CodeChunk]:
        chunks = []
        lines = content.split('\n')
        
        # Your parsing logic here
        # ...
        
        return chunks
```

### Step 2 — Register the chunker

Edit `indexer/languages/__init__.py` and add your chunker:

```python
from .yourlang import YourLangChunker

CHUNKERS = {
    # existing entries ...
    ".yourlang": YourLangChunker,
}
```

### Step 3 — Write tests

Create `tests/test_chunker_yourlang.py`:

```python
from pathlib import Path
from indexer.languages.yourlang import YourLangChunker

chunker = YourLangChunker()

SAMPLE_CODE = """
# paste a realistic sample of yourlang code here
"""

def test_detects_functions():
    chunks = chunker.chunk(Path("test.yourlang"), SAMPLE_CODE)
    function_chunks = [c for c in chunks if c.chunk_type == "function"]
    assert len(function_chunks) > 0

def test_chunk_has_required_fields():
    chunks = chunker.chunk(Path("test.yourlang"), SAMPLE_CODE)
    for chunk in chunks:
        assert chunk.content
        assert chunk.name
        assert chunk.start_line > 0
        assert chunk.end_line >= chunk.start_line
        assert chunk.language == "yourlang"

def test_empty_file_returns_list():
    chunks = chunker.chunk(Path("test.yourlang"), "")
    assert isinstance(chunks, list)

def test_falls_back_on_no_declarations():
    # A file with only comments and no declarations
    code = "# just a comment\n# another comment\n"
    chunks = chunker.chunk(Path("test.yourlang"), code)
    # Should return empty list so pipeline falls back to generic chunker
    assert chunks == []
```

### Step 4 — Add the extension to example configs

Add `.yourlang` to the relevant files in `examples/`:

```json
{
  "indexer": {
    "extensions": [".go", ".ts", ".js", ".vue", ".jsx", ".tsx", ".html", ".yourlang"]
  }
}
```

### Step 5 — Document the chunker

Add a section to `docs/languages.md` describing:
- What patterns are detected
- What chunk types are produced
- Any edge cases or known limitations

---

## Chunker Quality Standards

Before submitting a chunker, verify it meets these standards:

**Boundary quality:**
- [ ] Chunks do not split a declaration in the middle
- [ ] Related comments/docstrings immediately above a declaration are included in the chunk
- [ ] Empty files return `[]` (not an error, not a single empty chunk)
- [ ] Files with only non-declaration content (e.g. constants) return `[]` to trigger generic fallback

**Metadata quality:**
- [ ] `name` is always a non-empty string (use filename stem as fallback)
- [ ] `chunk_type` uses one of the standard values or a clearly named custom value
- [ ] `start_line` and `end_line` are correct and 1-indexed
- [ ] `language` matches the chunker's `language` class attribute

**Test coverage:**
- [ ] Tests for at least 3 different declaration types
- [ ] Test for empty file
- [ ] Test for file with no detectable declarations (should return `[]`)
- [ ] Tests use realistic sample code, not trivial one-liners

---

## Pull Request Process

1. Fork the repository
2. Create a branch: `git checkout -b add-php-chunker`
3. Make your changes
4. Run tests: `pytest tests/ -v`
5. Update `docs/languages.md` if adding a chunker
6. Open a pull request with a clear description of what the PR adds or fixes

**PR title format:**
- `feat: add PHP chunker`
- `fix: go chunker misses interface methods`
- `docs: improve configuration reference`
- `chore: update requirements`

---

## Code Style

- Follow PEP 8
- Use type hints on all function signatures
- Docstrings on all public classes and methods
- Keep functions focused — one responsibility per function
- No external dependencies beyond what is already in `requirements.txt` (open an issue first if you need a new dependency)

---

## Reporting Issues

When reporting a bug, please include:
- Your OS and Python version
- The output of `python .claude-memory/main.py stats`
- The exact command you ran
- The full error output

When reporting a chunker issue, please include a minimal sample of the source file that was not chunked correctly.
