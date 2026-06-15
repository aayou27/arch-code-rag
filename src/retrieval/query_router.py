from __future__ import annotations

from src.retrieval.exact_lookup import is_exact_lookup_query


def route_query(query: str) -> str:
    if is_exact_lookup_query(query):
        return "exact"
    return "hybrid"
