from __future__ import annotations

import hashlib
import re

import numpy as np

from config import settings


class HashingEmbedder:
    name = "hash-char-ngram-blake2b-v1"

    def __init__(self, n_features: int = settings.HASH_EMBEDDING_DIM) -> None:
        if n_features <= 0:
            raise ValueError("n_features 必须大于 0")
        self.n_features = n_features

    def encode(self, texts, normalize_embeddings: bool = True, **_: object):
        single = isinstance(texts, str)
        values = [texts] if single else list(texts)
        embeddings = np.zeros((len(values), self.n_features), dtype=np.float32)
        for row_index, value in enumerate(values):
            normalized = re.sub(r"\s+", " ", str(value).lower()).strip()
            for size in range(2, 5):
                for offset in range(max(0, len(normalized) - size + 1)):
                    ngram = normalized[offset : offset + size]
                    digest = hashlib.blake2b(ngram.encode("utf-8"), digest_size=8).digest()
                    feature = int.from_bytes(digest, "little") % self.n_features
                    embeddings[row_index, feature] += 1.0

        if normalize_embeddings and len(values):
            norms = np.linalg.norm(embeddings, axis=1, keepdims=True)
            np.divide(embeddings, norms, out=embeddings, where=norms != 0)
        return embeddings[0] if single else embeddings


class SentenceTransformerEmbedder:
    def __init__(self, model_name: str = settings.EMBEDDING_MODEL) -> None:
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError as exc:
            raise RuntimeError(
                "sentence-transformers 未安装。请运行 "
                "`pip install -r requirements-embedding.txt`，或设置 EMBEDDING_BACKEND=hash。"
            ) from exc

        self.name = model_name
        self.model = SentenceTransformer(model_name)

    def encode(self, texts, normalize_embeddings: bool = True, **kwargs: object):
        return self.model.encode(texts, normalize_embeddings=normalize_embeddings, **kwargs)


def make_embedder(backend: str = settings.EMBEDDING_BACKEND):
    backend = backend.lower().strip()
    if backend in {"sentence-transformers", "sentence_transformers", "st"}:
        return SentenceTransformerEmbedder()
    if backend in {"hash", "hashing", "local"}:
        return HashingEmbedder()
    raise ValueError(f"未知 EMBEDDING_BACKEND:{backend}")
