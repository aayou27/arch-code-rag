"""Run a deterministic, sanitized retrieval smoke evaluation for CI.

The fixture contains synthetic statements rather than published standard text.
It verifies routing, ranking, refusal, and citation plumbing only; it is not a
domain-quality benchmark.
"""

from __future__ import annotations

import json
import sys
import tempfile
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.indexing.bm25_indexer import BM25Indexer
from src.indexing.sqlite_store import SQLiteArticleStore
from src.rag.answer_guard import should_skip_llm
from src.rag.citation_formatter import format_citations
from src.retrieval.exact_lookup import ExactLookupService
from src.retrieval.hybrid_retriever import HybridRetriever
from src.retrieval.keyword_retriever import KeywordRetriever
from src.retrieval.query_router import route_query
from src.schemas.article import Article
from src.schemas.result import RetrievalResult


def synthetic_articles() -> list[Article]:
    return [
        Article(
            article_id="GB99991-2026__1.0.1",
            standard_name="《脱敏测试规范甲》",
            standard_code="GB 99991-2026",
            article_no="1.0.1",
            content="脱敏测试建筑应设置安全出口。",
            page_start=1,
            page_end=1,
            source_file="synthetic-a.pdf",
        ),
        Article(
            article_id="GB99992-2026__1.0.1",
            standard_name="《脱敏测试规范乙》",
            standard_code="GB 99992-2026",
            article_no="1.0.1",
            content="脱敏测试设备应保留检修空间。",
            page_start=2,
            page_end=2,
            source_file="synthetic-b.pdf",
        ),
    ]


class MirrorVectorRetriever:
    def __init__(self, keyword: KeywordRetriever) -> None:
        self.keyword = keyword

    def search(self, query: str, top_k: int = 5, standard_code: str | None = None):
        keyword_hits = self.keyword.search(query, top_k=top_k, standard_code=standard_code)
        if keyword_hits:
            return [
                hit.model_copy(
                    update={
                        "score": 0.8,
                        "source_type": "vector",
                        "metadata": {
                            **hit.metadata,
                            "_retrieval_scores": {"vector": 0.8},
                        },
                    }
                )
                for hit in keyword_hits
            ]

        article = synthetic_articles()[0]
        score = 0.8 if "脱敏测试建筑" in query else 0.05
        return [
            RetrievalResult(
                article_id=article.article_id,
                score=score,
                content=article.content,
                metadata={**article.model_dump(), "_retrieval_scores": {"vector": score}},
                source_type="vector",
            )
        ]


def main() -> None:
    articles = synthetic_articles()
    keyword = KeywordRetriever(BM25Indexer(articles))
    with tempfile.TemporaryDirectory() as temp_dir:
        store = SQLiteArticleStore(Path(temp_dir) / "articles.db")
        store.rebuild(articles)
        retriever = HybridRetriever(
            vector_retriever=MirrorVectorRetriever(keyword),
            keyword_retriever=keyword,
            exact_lookup=ExactLookupService(store),
        )
        cases = [
            ("exact", "GB 99991-2026 第1.0.1条是什么", "GB99991-2026__1.0.1", False),
            ("semantic", "脱敏测试建筑需要设置什么出口", "GB99991-2026__1.0.1", False),
            ("not_found", "GB 99991-2026 第9.9.9条是什么", None, True),
            ("ambiguous", "第1.0.1条是什么", None, True),
            ("low_confidence", "量子传送门保持常开", None, True),
        ]

        rows: list[dict] = []
        for category, query, expected_id, expect_guard in cases:
            started = time.perf_counter()
            results = retriever.retrieve(query, top_k=3)
            latency_ms = round((time.perf_counter() - started) * 1000, 2)
            guard, reason = should_skip_llm(query, results)
            ids = [result.article_id for result in results]
            rank = next((index for index, item in enumerate(ids, 1) if item == expected_id), None)
            rows.append(
                {
                    "category": category,
                    "route": route_query(query),
                    "retrieved_ids": ids,
                    "top1_hit": ids[0] == expected_id if expected_id and ids else False,
                    "top3_hit": expected_id in ids if expected_id else None,
                    "reciprocal_rank": 1 / rank if rank else 0.0,
                    "guard": guard,
                    "guard_reason": reason,
                    "guard_match": guard == expect_guard,
                    "citation_present": bool(format_citations(results)) if results else None,
                    "latency_ms": latency_ms,
                }
            )

    retrieval_rows = [row for row in rows if row["category"] in {"exact", "semantic"}]
    summary = {
        "dataset_type": "synthetic_sanitized_smoke",
        "total_cases": len(rows),
        "top1_hit_rate": sum(row["top1_hit"] for row in retrieval_rows) / len(retrieval_rows),
        "top3_hit_rate": sum(bool(row["top3_hit"]) for row in retrieval_rows) / len(retrieval_rows),
        "mrr": sum(row["reciprocal_rank"] for row in retrieval_rows) / len(retrieval_rows),
        "guard_accuracy": sum(row["guard_match"] for row in rows) / len(rows),
        "average_latency_ms": round(sum(row["latency_ms"] for row in rows) / len(rows), 2),
        "limitation": "Synthetic CI smoke results do not measure building-code retrieval quality.",
    }
    output = PROJECT_ROOT / "reports" / "ci_eval.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps({"summary": summary, "cases": rows}, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))

    if summary["top3_hit_rate"] < 1 or summary["guard_accuracy"] < 1:
        raise SystemExit("CI smoke evaluation failed")


if __name__ == "__main__":
    main()
