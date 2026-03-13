"""Load and validate .claude-memory/config.json.

Provides typed access to all configuration sections with sensible defaults.
User-supplied config is deep-merged with defaults so partial configs work.
"""

from __future__ import annotations

import copy
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional


# ---------------------------------------------------------------------------
# Default configuration (mirrors the full schema)
# ---------------------------------------------------------------------------

DEFAULTS: Dict[str, Any] = {
    "project": {
        "name": "",
        "root": ".",
        "description": "",
    },
    "indexer": {
        "extensions": [".go", ".ts", ".js", ".vue", ".jsx", ".tsx", ".html"],
        "ignore": [
            "vendor",
            "node_modules",
            ".git",
            "dist",
            "build",
            ".claude-memory",
            "*.pb.go",
            "*.min.js",
            "*.generated.*",
        ],
        "max_file_size_kb": 500,
        "chunk_overlap_lines": 5,
    },
    "chunker": {
        "go": {
            "enabled": True,
            "include_types": ["function", "method", "struct", "interface"],
        },
        "typescript": {
            "enabled": True,
            "include_types": ["function", "class", "arrow", "export"],
        },
        "javascript": {
            "enabled": True,
            "include_types": ["function", "class", "arrow", "export"],
        },
        "vue": {
            "enabled": True,
            "include_blocks": ["script", "template", "style"],
        },
        "react": {
            "enabled": True,
            "include_types": ["component", "hook", "export"],
        },
        "html": {
            "enabled": True,
            "include_types": ["script", "section"],
        },
        "generic": {
            "enabled": True,
            "block_size_lines": 80,
        },
    },
    "embedding": {
        "provider": "ollama",
        "ollama": {
            "base_url": "http://localhost:11434",
            "model": "nomic-embed-text",
            "batch_size": 32,
            "timeout_seconds": 30,
        },
    },
    "database": {
        "path": ".claude-memory/lance_db",
        "table_name": "codebase",
    },
    "mcp_server": {
        "default_results": 5,
        "max_results": 20,
        "min_score_threshold": 0.0,
    },
    "watcher": {
        "debounce_seconds": 5,
        "ignore_patterns": ["*.swp", "*.tmp", ".DS_Store"],
    },
}


# ---------------------------------------------------------------------------
# Section dataclasses
# ---------------------------------------------------------------------------


@dataclass
class ProjectConfig:
    """Project identity and root path."""

    name: str
    root: Path
    description: str = ""


@dataclass
class IndexerConfig:
    """Which files to index and size limits."""

    extensions: List[str] = field(default_factory=list)
    ignore: List[str] = field(default_factory=list)
    max_file_size_kb: int = 500
    chunk_overlap_lines: int = 5


@dataclass
class ChunkerLanguageConfig:
    """Settings for a single language chunker."""

    enabled: bool = True
    include_types: List[str] = field(default_factory=list)
    include_blocks: List[str] = field(default_factory=list)
    block_size_lines: Optional[int] = None


@dataclass
class ChunkerConfig:
    """Per-language chunker configuration."""

    go: ChunkerLanguageConfig = field(default_factory=ChunkerLanguageConfig)
    typescript: ChunkerLanguageConfig = field(default_factory=ChunkerLanguageConfig)
    javascript: ChunkerLanguageConfig = field(default_factory=ChunkerLanguageConfig)
    vue: ChunkerLanguageConfig = field(default_factory=ChunkerLanguageConfig)
    react: ChunkerLanguageConfig = field(default_factory=ChunkerLanguageConfig)
    html: ChunkerLanguageConfig = field(default_factory=ChunkerLanguageConfig)
    generic: ChunkerLanguageConfig = field(default_factory=ChunkerLanguageConfig)


@dataclass
class OllamaConfig:
    """Ollama embedding provider settings."""

    base_url: str = "http://localhost:11434"
    model: str = "nomic-embed-text"
    batch_size: int = 32
    timeout_seconds: int = 30


@dataclass
class EmbeddingConfig:
    """Embedding provider configuration."""

    provider: str = "ollama"
    ollama: OllamaConfig = field(default_factory=OllamaConfig)


@dataclass
class DatabaseConfig:
    """Vector database location and table name."""

    path: str = ".claude-memory/lance_db"
    table_name: str = "codebase"


@dataclass
class McpServerConfig:
    """MCP server query defaults."""

    default_results: int = 5
    max_results: int = 20
    min_score_threshold: float = 0.0


@dataclass
class WatcherConfig:
    """File-watcher settings."""

    debounce_seconds: int = 5
    ignore_patterns: List[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Top-level Config
# ---------------------------------------------------------------------------


@dataclass
class Config:
    """Top-level configuration object with typed access to every section."""

    project: ProjectConfig
    indexer: IndexerConfig
    chunker: ChunkerConfig
    embedding: EmbeddingConfig
    database: DatabaseConfig
    mcp_server: McpServerConfig
    watcher: WatcherConfig
    config_dir: Path = field(default_factory=lambda: Path("."))


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _deep_merge(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
    """Recursively merge *override* into a copy of *base*.

    Values in *override* take precedence.  Only ``dict`` values are merged
    recursively; all other types are replaced outright.
    """
    merged = copy.deepcopy(base)
    for key, value in override.items():
        if key in merged and isinstance(merged[key], dict) and isinstance(value, dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = copy.deepcopy(value)
    return merged


def _build_chunker_language(data: Dict[str, Any]) -> ChunkerLanguageConfig:
    """Build a ``ChunkerLanguageConfig`` from a raw dict."""
    return ChunkerLanguageConfig(
        enabled=data.get("enabled", True),
        include_types=data.get("include_types", []),
        include_blocks=data.get("include_blocks", []),
        block_size_lines=data.get("block_size_lines"),
    )


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


class ConfigError(Exception):
    """Raised when configuration is invalid or cannot be loaded."""


def load_config(config_path: Optional[Path] = None) -> Config:
    """Load, validate, and return the project ``Config``.

    Parameters
    ----------
    config_path:
        Explicit path to ``config.json``.  When *None* the file is
        discovered at ``<this_file>/../../config.json`` (i.e. the
        ``.claude-memory/`` directory that contains the ``core/`` package).

    Returns
    -------
    Config
        Fully-resolved configuration object.

    Raises
    ------
    ConfigError
        If the file is missing, cannot be parsed, or required fields are
        absent.
    """
    if config_path is None:
        config_path = Path(__file__).parent.parent / "config.json"

    config_path = config_path.resolve()

    if not config_path.is_file():
        raise ConfigError(f"Configuration file not found: {config_path}")

    try:
        raw_text = config_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ConfigError(f"Cannot read configuration file: {exc}") from exc

    try:
        user_data: Dict[str, Any] = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise ConfigError(f"Invalid JSON in {config_path}: {exc}") from exc

    if not isinstance(user_data, dict):
        raise ConfigError("Configuration file must contain a JSON object at the top level.")

    merged = _deep_merge(DEFAULTS, user_data)

    # -- Validate required fields ----------------------------------------
    project_raw = merged.get("project", {})
    if not project_raw.get("name"):
        raise ConfigError("Required config field 'project.name' is missing or empty.")
    if not project_raw.get("root"):
        raise ConfigError("Required config field 'project.root' is missing or empty.")

    # -- Resolve project root --------------------------------------------
    # project.root is relative to where .claude-memory/ lives (its parent),
    # so "." means the directory that *contains* .claude-memory/.
    config_dir = config_path.parent  # .claude-memory/
    resolved_root = (config_dir.parent / project_raw["root"]).resolve()

    # -- Build typed config sections -------------------------------------
    project = ProjectConfig(
        name=project_raw["name"],
        root=resolved_root,
        description=project_raw.get("description", ""),
    )

    idx = merged["indexer"]
    indexer = IndexerConfig(
        extensions=idx["extensions"],
        ignore=idx["ignore"],
        max_file_size_kb=idx["max_file_size_kb"],
        chunk_overlap_lines=idx["chunk_overlap_lines"],
    )

    ch = merged["chunker"]
    chunker = ChunkerConfig(
        go=_build_chunker_language(ch.get("go", {})),
        typescript=_build_chunker_language(ch.get("typescript", {})),
        javascript=_build_chunker_language(ch.get("javascript", {})),
        vue=_build_chunker_language(ch.get("vue", {})),
        react=_build_chunker_language(ch.get("react", {})),
        html=_build_chunker_language(ch.get("html", {})),
        generic=_build_chunker_language(ch.get("generic", {})),
    )

    emb = merged["embedding"]
    ol = emb.get("ollama", {})
    embedding = EmbeddingConfig(
        provider=emb.get("provider", "ollama"),
        ollama=OllamaConfig(
            base_url=ol.get("base_url", "http://localhost:11434"),
            model=ol.get("model", "nomic-embed-text"),
            batch_size=ol.get("batch_size", 32),
            timeout_seconds=ol.get("timeout_seconds", 30),
        ),
    )

    db = merged["database"]
    database = DatabaseConfig(
        path=db["path"],
        table_name=db["table_name"],
    )

    mcp = merged["mcp_server"]
    mcp_server = McpServerConfig(
        default_results=mcp["default_results"],
        max_results=mcp["max_results"],
        min_score_threshold=mcp["min_score_threshold"],
    )

    wt = merged["watcher"]
    watcher = WatcherConfig(
        debounce_seconds=wt["debounce_seconds"],
        ignore_patterns=wt["ignore_patterns"],
    )

    return Config(
        project=project,
        indexer=indexer,
        chunker=chunker,
        embedding=embedding,
        database=database,
        mcp_server=mcp_server,
        watcher=watcher,
        config_dir=config_dir,
    )
