"""Ollama embedding client.

Wraps the Ollama HTTP ``/api/embed`` endpoint to produce dense float-vector
embeddings for arbitrary text.  All network interaction goes through the
``requests`` library.
"""

from __future__ import annotations

from typing import List

import requests

from .config import EmbeddingConfig


class EmbeddingError(Exception):
    """Raised when an embedding request fails."""


class Embedder:
    """Ollama embedding client."""

    def __init__(self, config: EmbeddingConfig) -> None:
        """Initialize with embedding configuration."""
        self._config = config
        self._url = f"{config.ollama.base_url.rstrip('/')}/api/embed"
        self._model = config.ollama.model
        self._batch_size = config.ollama.batch_size
        self._timeout = config.ollama.timeout_seconds

    def embed_text(self, text: str) -> list[float]:
        """Embed a single text string into a 768-dim vector."""
        return self.embed_batch([text])[0]

    def embed_batch(self, texts: list[str]) -> list[list[float]]:
        """Embed multiple texts, batching per config.ollama.batch_size.

        Splits *texts* into batches of ``batch_size`` and makes one API call
        per batch.  Returns vectors in the same order as input texts.
        """
        if not texts:
            return []

        all_embeddings: List[List[float]] = []

        for start in range(0, len(texts), self._batch_size):
            batch = texts[start : start + self._batch_size]
            all_embeddings.extend(self._request(batch))

        return all_embeddings

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _request(self, texts: list[str]) -> list[list[float]]:
        """Send a single embedding request to Ollama and return vectors."""
        payload = {"model": self._model, "input": texts}

        try:
            response = requests.post(self._url, json=payload, timeout=self._timeout)
            response.raise_for_status()
        except requests.ConnectionError as exc:
            raise EmbeddingError(
                f"Cannot connect to Ollama at {self._url}: {exc}"
            ) from exc
        except requests.Timeout as exc:
            raise EmbeddingError(
                f"Ollama request timed out after {self._timeout}s: {exc}"
            ) from exc
        except requests.HTTPError as exc:
            raise EmbeddingError(
                f"Ollama returned HTTP {response.status_code}: {response.text}"
            ) from exc
        except requests.RequestException as exc:
            raise EmbeddingError(f"Ollama request failed: {exc}") from exc

        try:
            data = response.json()
            embeddings = data["embeddings"]
        except (ValueError, KeyError) as exc:
            raise EmbeddingError(
                f"Unexpected response from Ollama: {response.text[:200]}"
            ) from exc

        if len(embeddings) != len(texts):
            raise EmbeddingError(
                f"Expected {len(texts)} embeddings, got {len(embeddings)}"
            )

        return embeddings
