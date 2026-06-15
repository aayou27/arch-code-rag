from __future__ import annotations

from src.retrieval.exact_lookup import ExactLookupService
from src.retrieval.keyword_retriever import KeywordRetriever
from src.retrieval.query_router import route_query
from src.retrieval.reranker import DomainReranker
from src.retrieval.vector_retriever import VectorRetriever
from src.schemas.result import RetrievalResult


class HybridRetriever:
    def __init__(
        self,
        vector_retriever: VectorRetriever | None = None,
        keyword_retriever: KeywordRetriever | None = None,
        exact_lookup: ExactLookupService | None = None,
        reranker: DomainReranker | None = None,
    ) -> None:
        self.vector_retriever = vector_retriever or VectorRetriever()
        self.keyword_retriever = keyword_retriever or KeywordRetriever()
        self.exact_lookup = exact_lookup or ExactLookupService()
        self.reranker = reranker or DomainReranker()

    def retrieve(
        self,
        query: str,
        top_k: int = 5,
        standard_code: str | None = None,
    ) -> list[RetrievalResult]:
        mode = route_query(query)
        if mode == "exact":
            exact_articles = self.exact_lookup.lookup(query)
            if exact_articles:
                # 如果指定了规范过滤，筛选精确匹配结果
                filtered = exact_articles
                if standard_code is not None:
                    filtered = [
                        a for a in exact_articles
                        if a.standard_code == standard_code
                    ]
                if filtered:
                    return [
                        RetrievalResult(
                            article_id=article.article_id,
                            score=1.0,
                            content=article.content,
                            metadata={
                                **article.model_dump(),
                                "_retrieval_scores": {"exact": 1.0},
                            },
                            source_type="exact",
                        )
                        for article in filtered[:top_k]
                    ]
            return []

        candidate_k = max(top_k * 4, 10)
        vector_results = self.vector_retriever.search(
            query, top_k=candidate_k, standard_code=standard_code,
        )
        keyword_results = self.keyword_retriever.search(
            query, top_k=candidate_k, standard_code=standard_code,
        )
        fused_results = self._fuse_results(vector_results, keyword_results, top_k=candidate_k)
        return self.reranker.rerank(query, fused_results, top_k=top_k)

    @staticmethod
    def _fuse_results(
        vector_results: list[RetrievalResult],
        keyword_results: list[RetrievalResult],
        top_k: int,
    ) -> list[RetrievalResult]:
        fusion_scores: dict[str, float] = {}
        merged_results: dict[str, RetrievalResult] = {}
        source_flags: dict[str, set[str]] = {}

        def add_results(results: list[RetrievalResult], label: str) -> None:
            for rank, result in enumerate(results, start=1):
                article_id = result.article_id
                fusion_scores[article_id] = fusion_scores.get(article_id, 0.0) + (1.0 / rank)
                source_flags.setdefault(article_id, set()).add(label)

                if article_id not in merged_results:
                    merged_results[article_id] = result.model_copy(
                        update={
                            "source_type": label,
                            "metadata": _with_retrieval_scores(result.metadata),
                        }
                    )
                    continue

                existing = merged_results[article_id]
                merged_results[article_id] = existing.model_copy(
                    update={
                        "metadata": _with_retrieval_scores(
                            existing.metadata,
                            result.metadata.get("_retrieval_scores"),
                        ),
                    }
                )

        add_results(vector_results, "vector")
        add_results(keyword_results, "keyword")

        fused: list[RetrievalResult] = []
        for article_id, result in merged_results.items():
            labels = source_flags.get(article_id, set())
            if labels == {"vector", "keyword"}:
                source_type = "hybrid"
            elif labels == {"keyword"}:
                source_type = "keyword"
            else:
                source_type = "vector"

            fused.append(
                result.model_copy(
                    update={
                        "score": fusion_scores[article_id],
                        "source_type": source_type,
                        "metadata": _with_retrieval_scores(
                            result.metadata,
                            {"fusion": fusion_scores[article_id]},
                        ),
                    }
                )
            )

        fused.sort(key=lambda item: item.score, reverse=True)
        return fused[:top_k]


def _with_retrieval_scores(
    metadata: dict,
    extra_scores: dict[str, float] | None = None,
) -> dict:
    merged_metadata = dict(metadata)
    merged_scores: dict[str, float] = {}

    raw_scores = merged_metadata.get("_retrieval_scores")
    if isinstance(raw_scores, dict):
        for key, value in raw_scores.items():
            try:
                merged_scores[key] = float(value)
            except (TypeError, ValueError):
                continue

    if extra_scores:
        for key, value in extra_scores.items():
            try:
                merged_scores[key] = float(value)
            except (TypeError, ValueError):
                continue

    merged_metadata["_retrieval_scores"] = merged_scores
    return merged_metadata
