from __future__ import annotations

from src.schemas.result import RetrievalResult


def format_citation(result: RetrievalResult) -> str:
    metadata = result.metadata
    standard_code = metadata.get("standard_code") or metadata.get("code_no") or "未知规范"
    article_no = metadata.get("article_no") or metadata.get("clause_no") or "-"
    return f"[{standard_code} {article_no}]"


def format_citations(results: list[RetrievalResult]) -> str:
    seen: set[str] = set()
    lines: list[str] = []
    for result in results:
        citation = format_citation(result)
        if citation not in seen:
            seen.add(citation)
            lines.append(citation)
    return "\n".join(lines)

