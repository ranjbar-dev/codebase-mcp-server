"""LanceDB vector database for code chunks.

Handles all database operations: table creation, upserts, deletions,
vector similarity search, and statistics.  Each public method opens a
fresh connection to avoid file-lock issues in the stateless MCP server.
"""

from __future__ import annotations

from pathlib import Path

import lancedb
import pyarrow as pa

# ---------------------------------------------------------------------------
# Schema
# ---------------------------------------------------------------------------

SCHEMA = pa.schema([
    pa.field("id", pa.string()),
    pa.field("content", pa.string()),
    pa.field("file_path", pa.string()),
    pa.field("chunk_type", pa.string()),
    pa.field("name", pa.string()),
    pa.field("start_line", pa.int32()),
    pa.field("end_line", pa.int32()),
    pa.field("language", pa.string()),
    pa.field("file_hash", pa.string()),
    pa.field("indexed_at", pa.float64()),
    pa.field("vector", pa.list_(pa.float32(), 768)),
])


class Database:
    """LanceDB vector database for code chunks."""

    def __init__(self, db_path: str, table_name: str = "codebase") -> None:
        """Initialize database connection parameters.

        Parameters
        ----------
        db_path:
            Path to the LanceDB directory (created on first connect).
        table_name:
            Name of the table inside the database.
        """
        self._db_path = db_path
        self._table_name = table_name

    # ------------------------------------------------------------------
    # Connection helpers
    # ------------------------------------------------------------------

    def connect(self) -> lancedb.DBConnection:
        """Open a fresh LanceDB connection.

        Creates the database directory if it does not already exist.
        """
        Path(self._db_path).mkdir(parents=True, exist_ok=True)
        return lancedb.connect(self._db_path)

    def _get_or_create_table(self, db: lancedb.DBConnection) -> lancedb.table.Table:
        """Get the existing table or create it with the correct schema."""
        if self._table_name in db.table_names():
            return db.open_table(self._table_name)
        return db.create_table(self._table_name, schema=SCHEMA)

    def _open_table(self, db: lancedb.DBConnection) -> lancedb.table.Table | None:
        """Open the table if it exists, otherwise return ``None``."""
        if self._table_name in db.table_names():
            return db.open_table(self._table_name)
        return None

    # ------------------------------------------------------------------
    # Write operations
    # ------------------------------------------------------------------

    def upsert_chunks(self, chunks: list[dict]) -> None:
        """Write chunk records to the database.

        Each dict must contain all schema fields including ``vector``.
        Existing rows whose ``id`` matches an incoming chunk are deleted
        first so the new version replaces them.
        """
        if not chunks:
            return

        db = self.connect()
        table = self._get_or_create_table(db)

        # Delete rows with matching IDs (upsert semantics).
        ids = [c["id"] for c in chunks]
        for chunk_id in ids:
            try:
                table.delete(f"id = '{chunk_id}'")
            except Exception:  # noqa: BLE001 – row may not exist
                pass

        table.add(pa.RecordBatch.from_pylist(chunks, schema=SCHEMA))

    def delete_by_file(self, file_path: str) -> None:
        """Delete all chunks belonging to a specific file."""
        db = self.connect()
        table = self._open_table(db)
        if table is None:
            return
        table.delete(f"file_path = '{file_path}'")

    def drop_table(self) -> None:
        """Drop the codebase table entirely.  Used by the ``reset`` command."""
        db = self.connect()
        if self._table_name in db.table_names():
            db.drop_table(self._table_name)

    # ------------------------------------------------------------------
    # Read / search operations
    # ------------------------------------------------------------------

    def search(
        self,
        vector: list[float],
        n: int = 5,
        language: str | None = None,
        min_score: float = 0.0,
    ) -> list[dict]:
        """Vector similarity search.

        Returns the top-*n* chunks sorted by descending relevance score.

        Each result dict contains every schema field plus ``score``
        (a float in 0.0–1.0 where higher is better).  An optional
        *language* filter and *min_score* threshold can be applied.
        """
        db = self.connect()
        table = self._open_table(db)
        if table is None:
            return []

        query = table.search(vector).limit(n)
        if language is not None:
            query = query.where(f"language = '{language}'")

        try:
            results = query.to_pandas()
        except Exception:  # noqa: BLE001 – empty table / no index
            return []

        if results.empty:
            return []

        rows: list[dict] = []
        for _, row in results.iterrows():
            distance = float(row.get("_distance", 0.0))
            score = 1.0 / (1.0 + distance)
            if score < min_score:
                continue
            record = {col: row[col] for col in SCHEMA.names}
            # Convert numpy/pyarrow types to plain Python types
            record["start_line"] = int(record["start_line"])
            record["end_line"] = int(record["end_line"])
            record["indexed_at"] = float(record["indexed_at"])
            vector_val = record["vector"]
            if hasattr(vector_val, "tolist"):
                record["vector"] = vector_val.tolist()
            else:
                record["vector"] = list(vector_val)
            record["score"] = score
            rows.append(record)

        return rows

    def get_file_chunks(self, file_path: str) -> list[dict]:
        """Get all chunks for a specific file, ordered by ``start_line``."""
        db = self.connect()
        table = self._open_table(db)
        if table is None:
            return []

        try:
            df = table.to_pandas()
        except Exception:  # noqa: BLE001
            return []

        df = df[df["file_path"] == file_path].sort_values("start_line")
        return [
            {col: row[col] for col in SCHEMA.names}
            for _, row in df.iterrows()
        ]

    def get_chunk(self, file_path: str, name: str) -> dict | None:
        """Get a single chunk by *file_path* and *name*.

        Returns ``None`` if the chunk is not found.
        """
        db = self.connect()
        table = self._open_table(db)
        if table is None:
            return None

        try:
            df = table.to_pandas()
        except Exception:  # noqa: BLE001
            return None

        matches = df[(df["file_path"] == file_path) & (df["name"] == name)]
        if matches.empty:
            return None

        row = matches.iloc[0]
        return {col: row[col] for col in SCHEMA.names}

    # ------------------------------------------------------------------
    # Statistics / metadata
    # ------------------------------------------------------------------

    def get_stats(self) -> dict:
        """Return index statistics.

        Keys: ``total_chunks``, ``unique_files``, ``languages``
        (dict mapping language → count), and ``last_indexed_at``
        (latest ``indexed_at`` timestamp, or ``None``).
        """
        db = self.connect()
        table = self._open_table(db)
        if table is None:
            return {
                "total_chunks": 0,
                "unique_files": 0,
                "languages": {},
                "last_indexed_at": None,
            }

        try:
            df = table.to_pandas()
        except Exception:  # noqa: BLE001
            return {
                "total_chunks": 0,
                "unique_files": 0,
                "languages": {},
                "last_indexed_at": None,
            }

        language_counts: dict[str, int] = (
            df["language"].value_counts().to_dict() if not df.empty else {}
        )
        last_ts = float(df["indexed_at"].max()) if not df.empty else None

        return {
            "total_chunks": len(df),
            "unique_files": int(df["file_path"].nunique()),
            "languages": language_counts,
            "last_indexed_at": last_ts,
        }

    def get_file_hashes(self) -> dict[str, str]:
        """Return ``{file_path: file_hash}`` for all indexed files.

        Used by the scanner for change detection.
        """
        db = self.connect()
        table = self._open_table(db)
        if table is None:
            return {}

        try:
            df = table.to_pandas()
        except Exception:  # noqa: BLE001
            return {}

        if df.empty:
            return {}

        # Keep the latest hash per file (in case of duplicates).
        latest = df.sort_values("indexed_at").drop_duplicates(
            subset="file_path", keep="last"
        )
        return dict(zip(latest["file_path"], latest["file_hash"]))
