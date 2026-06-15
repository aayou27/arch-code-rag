from __future__ import annotations

from src.rag.citation_formatter import format_citation
from src.schemas.result import RetrievalResult


def build_context(results: list[RetrievalResult]) -> str:
    blocks: list[str] = []
    for result in results:
        blocks.append(f"{format_citation(result)}\n{result.content}")
    return "\n\n".join(blocks)

