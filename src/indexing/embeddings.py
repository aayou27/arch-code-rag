from __future__ import annotations

from config import settings


class HashingEmbedder:
    name = "hash-char-ngram"

    def __init__(self, n_features: int = settings.HASH_EMBEDDING_DIM) -> None:
        from sklearn.feature_extraction.text import HashingVectorizer

        self.vectorizer = HashingVectorizer(
            analyzer="char",
            ngram_range=(2, 4),
            n_features=n_features,
            alternate_sign=False,
            norm=None,
        )

    def encode(self, texts, normalize_embeddings: bool = True, **_: object):
        from sklearn.preprocessing import normalize

        single = isinstance(texts, str)
        values = [texts] if single else list(texts)
        matrix = self.vectorizer.transform(values)
        if normalize_embeddings:
            matrix = normalize(matrix, norm="l2", copy=False)
        embeddings = matrix.toarray().astype("float32")
        return embeddings[0] if single else embeddings


class SentenceTransformerEmbedder:
    def __init__(self, model_name: str = settings.EMBEDDING_MODEL) -> None:
        from sentence_transformers import SentenceTransformer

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

