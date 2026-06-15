from __future__ import annotations

from src.indexing.bm25_indexer import BM25Indexer
from src.schemas.result import RetrievalResult


class KeywordRetriever:
    def __init__(self, indexer: BM25Indexer | None = None) -> None:
        self.indexer = indexer or BM25Indexer.from_all_standards()

    def search(
        self,
        query: str,
        top_k: int = 5,
        standard_code: str | None = None,
    ) -> list[RetrievalResult]:
        # BM25 没有内置元数据过滤，多取候选再手动过滤
        candidate_k = top_k if standard_code is None else max(top_k * 3, 15)
        results: list[RetrievalResult] = []
        for article, score in self.indexer.search(query, top_k=candidate_k):
            # 按规范过滤
            if standard_code is not None and article.standard_code != standard_code:
                continue
            metadata = article.model_dump()
            metadata["_retrieval_scores"] = {"keyword": float(score)}
            results.append(
                RetrievalResult(
                    article_id=article.article_id,
                    score=float(score),
                    content=article.content,
                    metadata=metadata,
                    source_type="keyword",
                )
            )
        return results[:top_k]
