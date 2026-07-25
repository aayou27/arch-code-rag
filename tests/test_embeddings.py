from __future__ import annotations

import numpy as np

from src.indexing.embeddings import HashingEmbedder


def test_hashing_embedder_is_deterministic_and_normalized() -> None:
    embedder = HashingEmbedder(n_features=128)

    first = embedder.encode("建筑防火")
    second = embedder.encode("建筑防火")

    assert first.shape == (128,)
    assert np.array_equal(first, second)
    assert np.isclose(np.linalg.norm(first), 1.0)


def test_hashing_embedder_handles_empty_input() -> None:
    embedding = HashingEmbedder(n_features=32).encode("")

    assert np.count_nonzero(embedding) == 0
