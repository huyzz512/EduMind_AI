"""Embedding adapters do not download weights or replace BGE with a mock silently."""

from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
from typing import Protocol, Sequence, runtime_checkable
import importlib
import json
import os
import re
import unicodedata

import numpy as np

from edumind_ai_core.contracts.retrieval import EmbeddingMetadata


@runtime_checkable
class EmbeddingServiceProtocol(Protocol):
    def embed_text(self, text: str) -> np.ndarray: ...
    def embed_batch(self, texts: Sequence[str]) -> np.ndarray: ...
    def embed_query(self, text: str) -> np.ndarray: ...
    def get_embedding_dimension(self) -> int: ...
    def get_model_metadata(self) -> EmbeddingMetadata: ...


def _validate_text(text: str, max_characters: int) -> str:
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Embedding text must be a nonempty string")
    if len(text) > max_characters:
        raise ValueError("Embedding text exceeds configured character limit")
    return text


def validate_vectors(vectors: object, rows: int, metadata: EmbeddingMetadata) -> np.ndarray:
    """Validate then copy numeric arrays; reject objects, NaN, zero and wrong norms."""
    array = np.asarray(vectors)
    if array.dtype.kind not in "fiu" or array.shape != (rows, metadata.dimension):
        raise ValueError("Embedding dimension, count or numeric dtype mismatch")
    array = array.astype(np.float64, copy=True)
    if not np.isfinite(array).all():
        raise ValueError("Embedding vectors must be finite")
    if rows:
        norms = np.linalg.norm(array, axis=1)
        if not np.isfinite(norms).all() or np.any(norms <= 0):
            raise ValueError("Zero or overflowing embeddings are unusable")
        if metadata.normalized and not np.allclose(norms, 1, rtol=1e-5, atol=1e-5):
            raise ValueError("Embedding norms contradict normalized metadata")
    return array


@contextmanager
def _offline_loading():
    # FlagEmbedding does not consistently forward local_files_only to every loader.
    # HF offline flags also cover its internal tokenizer and projection loaders.
    keys = ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE")
    previous = {key: os.environ.get(key) for key in keys}
    for key in keys:
        os.environ[key] = "1"
    try:
        yield
    finally:
        for key, value in previous.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


class BGEEmbeddingService:
    """Lazy dense BAAI/bge-m3 adapter requiring existing local pinned weights.

    The revision is a pinned Hub commit supplied with the local snapshot, not a
    branch name. A matching snapshot directory or config _commit_hash is required
    to verify it. All local asset bytes are fingerprinted for reproducibility.
    No paid API, Hub identifier, or automatic model download is accepted.
    """

    def __init__(
        self,
        local_path: str | Path,
        revision: str,
        *,
        device: str = "cpu",
        batch_size: int = 8,
        max_length: int = 8192,
        normalize: bool = True,
        max_characters: int = 100_000,
    ):
        if not isinstance(revision, str) or not re.fullmatch(r"[0-9a-f]{40}", revision):
            raise ValueError("BGE revision must be a pinned 40-character lowercase Hub commit")
        for name, value in (("batch_size", batch_size), ("max_characters", max_characters)):
            if type(value) is not int or value <= 0:
                raise ValueError(f"{name} must be a positive integer")
        if type(max_length) is not int or not 2 <= max_length <= 8192:
            raise ValueError("BGE max_length must be between 2 and 8192")
        if type(normalize) is not bool:
            raise ValueError("normalize must be a boolean")
        if not isinstance(device, str) or not re.fullmatch(r"cpu|cuda(?::[0-9]+)?", device):
            raise ValueError("Embedding device must be cpu or cuda[:index]")
        self.local_path = Path(local_path).resolve()
        self.revision = revision
        self.device = device
        self.batch_size = batch_size
        self.max_length = max_length
        self.normalize = normalize
        self.max_characters = max_characters
        self._model = None
        self._metadata = None

    def load_model(self):
        if self._model is not None:
            return self._model
        if not self.local_path.is_dir():
            raise FileNotFoundError("BGE requires an existing local model directory; download is disabled")
        config_path = self.local_path / "config.json"
        config = json.loads(config_path.read_text(encoding="utf-8"))
        if config.get("hidden_size") != 1024:
            raise ValueError("Local model config is not the expected 1024-dimension BGE-M3")
        if self.local_path.name != self.revision and config.get("_commit_hash") != self.revision:
            raise ValueError("Pinned revision does not match local snapshot or config _commit_hash")
        assets = sorted(path for path in self.local_path.rglob("*") if path.is_file())
        if not any(path.suffix in (".safetensors", ".bin") for path in assets):
            raise FileNotFoundError("Local model weights are missing")
        digest = sha256()
        for path in assets:
            digest.update(path.relative_to(self.local_path).as_posix().encode("utf-8"))
            with path.open("rb") as stream:
                for part in iter(lambda: stream.read(1024 * 1024), b""):
                    digest.update(part)
        with _offline_loading():
            try:
                module = importlib.import_module("FlagEmbedding")
            except ImportError as exc:
                raise RuntimeError("Install the optional FlagEmbedding extra to run real BGE inference") from exc
            # A resolved existing directory and offline flags block Hub downloads.
            model = module.BGEM3FlagModel(
                str(self.local_path), devices=self.device,
                use_fp16=self.device != "cpu", normalize_embeddings=self.normalize,
                trust_remote_code=False, batch_size=self.batch_size,
                query_max_length=self.max_length, passage_max_length=self.max_length,
                return_dense=True, return_sparse=False, return_colbert_vecs=False,
            )
        self._metadata = EmbeddingMetadata(
            model_id="BAAI/bge-m3", model_revision=self.revision, dimension=1024,
            normalized=self.normalize, metric="cosine", mode="real_model",
            model_fingerprint=digest.hexdigest(),
        )
        self._model = model
        return model

    def get_embedding_dimension(self) -> int:
        return 1024

    def get_model_metadata(self) -> EmbeddingMetadata:
        self.load_model()
        return self._metadata

    def embed_batch(self, texts: Sequence[str]) -> np.ndarray:
        if isinstance(texts, (str, bytes)):
            raise ValueError("embed_batch requires a sequence of strings")
        validated = [_validate_text(text, self.max_characters) for text in texts]
        if not validated:
            return np.empty((0, 1024), dtype=np.float64)
        model = self.load_model()
        # Reject truncation rather than claiming the whole text was embedded.
        for text in validated:
            token_ids = model.tokenizer(text, truncation=False, add_special_tokens=True)["input_ids"]
            if len(token_ids) > self.max_length:
                raise ValueError("Embedding input exceeds BGE tokenizer max_length; rechunk it")
        result = model.encode(
            validated, batch_size=self.batch_size, max_length=self.max_length,
            return_dense=True, return_sparse=False, return_colbert_vecs=False,
        )
        vectors = np.asarray(result["dense_vecs"])
        if self.normalize and vectors.shape == (len(validated), 1024):
            norms = np.linalg.norm(vectors, axis=1, keepdims=True)
            if np.any(norms <= 0):
                raise ValueError("Model returned a zero embedding")
            vectors = vectors / norms
        return validate_vectors(vectors, len(validated), self.get_model_metadata())

    def embed_text(self, text: str) -> np.ndarray:
        return self.embed_batch([text])[0]

    def embed_query(self, text: str) -> np.ndarray:
        # BGE-M3 does not require prepending retrieval instructions to queries.
        return self.embed_text(text)


class FixtureEmbeddingService:
    """Stable lexical bag-of-token hashing for tests, never semantic BGE inference."""

    def __init__(self, dimension: int = 128, *, max_characters: int = 100_000):
        if type(dimension) is not int or dimension < 8:
            raise ValueError("Fixture embedding dimension must be an integer >= 8")
        if type(max_characters) is not int or max_characters < 1:
            raise ValueError("max_characters must be positive")
        self.dimension = dimension
        self.max_characters = max_characters
        self._metadata = EmbeddingMetadata(
            model_id="fixture-only/token-hash", model_revision="token-hash-v1",
            dimension=dimension, normalized=True, metric="cosine", mode="fixture_test",
        )

    def load_model(self):
        return self

    def embed_batch(self, texts: Sequence[str]) -> np.ndarray:
        if isinstance(texts, (str, bytes)):
            raise ValueError("embed_batch requires a sequence of strings")
        rows = []
        for text in texts:
            text = _validate_text(text, self.max_characters)
            tokens = re.findall(r"\w+|[^\w\s]", unicodedata.normalize("NFC", text).casefold())
            vector = np.zeros(self.dimension, dtype=np.float64)
            for token in tokens:
                index = int.from_bytes(sha256(token.encode("utf-8")).digest()[:8], "big") % self.dimension
                vector[index] += 1
            vector /= np.linalg.norm(vector)
            rows.append(vector)
        array = np.array(rows) if rows else np.empty((0, self.dimension))
        return validate_vectors(array, len(rows), self._metadata)

    def embed_text(self, text: str) -> np.ndarray:
        return self.embed_batch([text])[0]

    def embed_query(self, text: str) -> np.ndarray:
        return self.embed_text(text)

    def get_embedding_dimension(self) -> int:
        return self.dimension

    def get_model_metadata(self) -> EmbeddingMetadata:
        return self._metadata
