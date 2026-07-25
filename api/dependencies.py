from __future__ import annotations

from functools import lru_cache

from src.rag.rag_chain import ArchCodeRAGChain


@lru_cache(maxsize=1)
def get_rag_chain() -> ArchCodeRAGChain:
    """Cache a lazy chain; retrieval resources load on the first valid query."""
    return ArchCodeRAGChain()
