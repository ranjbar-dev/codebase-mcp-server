# Language Chunkers

Chunkers are responsible for splitting source files into semantically meaningful units before embedding. A good chunk boundary produces better search results because each embedded vector represents one coherent concept.

---

## BaseChunker Interface

All language chunkers implement the same interface defined in `indexer/languages/base.py`:

```python
@dataclass
class CodeChunk:
    content: str        # raw source code of this chunk
    file_path: str      # relative path from project root
    chunk_type: str     # "function", "method", "struct", etc.
    name: str           # identifier name (used as chunk ID component)
    start_line: int     # 1-indexed first line
    end_line: int       # 1-indexed last line (inclusive)
    language: str       # language identifier string

class BaseChunker:
    def chunk(self, path: Path, content: str) -> list[CodeChunk]:
        raise NotImplementedError
```

Every chunker receives the full file content as a string and returns a list of `CodeChunk` objects. If a chunker returns an empty list (e.g. the file has no recognizable symbols), the pipeline falls back to the generic chunker automatically.

---

## Go Chunker (`go.py`)

**Extensions:** `.go`

The Go chunker uses regex-based pattern matching against the raw source. It identifies Go declaration boundaries by scanning for top-level declaration lines and treating everything between two declaration starts as one chunk.

**Detected chunk types:**

| Type | Pattern matched | Example |
|---|---|---|
| `function` | `func Name(` | `func ProcessOrder(ctx context.Context, ...)` |
| `method` | `func (r *Recv) Name(` | `func (s *Server) HandleConnect(...)` |
| `struct` | `type Name struct` | `type OrderBook struct {` |
| `interface` | `type Name interface` | `type Broker interface {` |

**Notes:**
- Package declarations and import blocks are excluded — they add noise without semantic value
- Init functions (`func init()`) are indexed as `function` type with name `init`
- Test functions are indexed normally — useful for Claude Code to understand test patterns
- If a file has no top-level declarations (e.g. a constants-only file), falls back to generic chunker

---

## TypeScript / JavaScript Chunker (`typescript.py`)

**Extensions:** `.ts`, `.js`

Handles both TypeScript and JavaScript since their surface syntax is nearly identical for the purposes of chunking.

**Detected chunk types:**

| Type | Pattern matched | Example |
|---|---|---|
| `function` | `function name(` | `function validateToken(token: string)` |
| `class` | `class Name` | `class OrderService {` |
| `arrow` | `const name = (` or `const name = async (` | `const fetchPrices = async () => {` |
| `export` | `export default` / `export const` | `export default function handler(req, res)` |

**Notes:**
- Type aliases (`type Foo = ...`) and interfaces (`interface Foo {`) are also chunked as they carry important semantic information
- Decorators (`@Injectable()`, `@Component()`) are included in the chunk content that follows them
- Anonymous exports without an identifier fall back to a file-level block

---

## Vue Chunker (`vue.py`)

**Extensions:** `.vue`

Vue Single File Components (SFCs) have a well-defined structure. The Vue chunker splits the file at block boundaries rather than by code symbols.

**Detected chunk types:**

| Type | Block matched | Notes |
|---|---|---|
| `script` | `<script>` or `<script setup>` | Includes the full script contents |
| `template` | `<template>` | Includes the full template HTML |
| `style` | `<style>` or `<style scoped>` | Includes CSS/SCSS content |

**Notes:**
- A single `.vue` file produces 2–3 chunks (one per block present)
- If `<script setup>` is used, the chunk type is still `script` but `name` is set to `script_setup`
- Empty blocks (e.g. `<style></style>`) are skipped
- The template chunk is particularly useful — Claude Code can understand component structure without loading the whole file

---

## React Chunker (`react.py`)

**Extensions:** `.jsx`, `.tsx`

React files are parsed similarly to TypeScript but with additional heuristics for component detection.

**Detected chunk types:**

| Type | Detection heuristic | Example |
|---|---|---|
| `component` | Capitalized function name returning JSX | `function OrderCard({ order }: Props)` |
| `hook` | Function name starts with `use` | `function useOrderBook(symbol: string)` |
| `export` | `export default` or named exports | `export default function App()` |
| `function` | Any other function declaration | `function formatPrice(value: number)` |

**Notes:**
- TSX files are handled identically to JSX — TypeScript types are included in chunk content and provide useful context to the embedding model
- Class components are detected via `class Name extends React.Component` or `class Name extends Component`

---

## HTML Chunker (`html.py`)

**Extensions:** `.html`

HTML files are chunked by meaningful sections rather than arbitrary line blocks.

**Detected chunk types:**

| Type | What is matched | Example |
|---|---|---|
| `script` | Inline `<script>` tag contents | JavaScript inside HTML |
| `section` | Landmark semantic tags | `<main>`, `<nav>`, `<article>`, `<section id="...">`, `<header>`, `<footer>`, `<aside>` |

**Notes:**
- External scripts (`<script src="...">`) are not chunked — they are indexed as separate `.js` files
- `<section>` tags with an `id` attribute use the id as the chunk name for better searchability
- If a HTML file has no landmarks and no inline scripts, falls back to generic chunker

---

## Generic Chunker (`generic.py`)

**Extensions:** Any file not matched by a language-specific chunker

The generic chunker splits by fixed line count with a configurable overlap. It tries to split at blank lines to avoid breaking mid-statement.

**Behavior:**
1. Split the file into blocks of `block_size_lines` lines (default: 80)
2. For each split point, scan ±5 lines for the nearest blank line
3. Use that blank line as the actual boundary (cleaner splits)
4. Apply `chunk_overlap_lines` lines of overlap between adjacent blocks

**Use cases:** SQL migration files, YAML configs, Dockerfile, shell scripts, `.env` examples, Markdown documentation files.

---

## Adding a New Language Chunker

1. Create `indexer/languages/yourlang.py`
2. Implement the `BaseChunker` interface:

```python
from pathlib import Path
from .base import BaseChunker, CodeChunk

class YourLangChunker(BaseChunker):
    def chunk(self, path: Path, content: str) -> list[CodeChunk]:
        chunks = []
        # ... your parsing logic ...
        return chunks
```

3. Register it in `indexer/languages/__init__.py`:

```python
from .yourlang import YourLangChunker

CHUNKERS = {
    # existing entries ...
    ".yourlang": YourLangChunker,
}
```

4. Add the extension to `config.json` under `indexer.extensions`
5. Add a test in `tests/test_chunker_yourlang.py`

That's it — the pipeline automatically routes files with `.yourlang` extension to your chunker.

---

## Chunker Quality Tips

- **Prefer semantic boundaries over syntactic ones.** A chunk should represent one idea, not just N lines.
- **Include context lines above declarations.** Comments directly above a function are part of its documentation — include them in the chunk.
- **Keep chunks between 10 and 150 lines.** Too small = no context; too large = diluted embedding.
- **Name chunks with their identifier.** The `name` field is used to build the chunk ID and appears in search results shown to the AI.
