from src.retrieval.hybrid_retriever import HybridRetriever
from src.schemas.article import Article
from src.schemas.result import RetrievalResult


class StubExactLookup:
    def __init__(self, articles=None) -> None:
        self.articles = articles or []

    def lookup(self, query: str):
        return self.articles


class StubVectorRetriever:
    def __init__(self, results) -> None:
        self.results = results

    def search(self, query: str, top_k: int = 5, **kwargs):
        return self.results[:top_k]


class StubKeywordRetriever:
    def __init__(self, results) -> None:
        self.results = results

    def search(self, query: str, top_k: int = 5, **kwargs):
        return self.results[:top_k]


def build_article(article_no: str, content: str) -> Article:
    return Article(
        article_id=f"GB55037-2022__{article_no}",
        standard_name="《建筑防火通用规范》",
        standard_code="GB 55037-2022",
        article_no=article_no,
        content=content,
        page_start=1,
        page_end=1,
        source_file="standards/GB 55037-2022 建筑防火通用规范.pdf",
    )


def build_result(article_no: str, score: float, source_type: str, content: str | None = None) -> RetrievalResult:
    article = build_article(article_no, content or f"{article_no} 的内容")
    return RetrievalResult(
        article_id=article.article_id,
        score=score,
        content=article.content,
        metadata={
            **article.model_dump(),
            "_retrieval_scores": {source_type: score},
        },
        source_type=source_type,
    )


def test_hybrid_retriever_returns_exact_result_first() -> None:
    exact_article = build_article("1.0.1", "建筑防火目的条文")
    retriever = HybridRetriever(
        vector_retriever=StubVectorRetriever([]),
        keyword_retriever=StubKeywordRetriever([]),
        exact_lookup=StubExactLookup([exact_article]),
    )

    results = retriever.retrieve("第1.0.1条", top_k=3)

    assert len(results) == 1
    assert results[0].metadata["article_no"] == "1.0.1"
    assert results[0].source_type == "exact"


def test_hybrid_retriever_does_not_fallback_for_missing_exact_clause() -> None:
    vector_results = [build_result("1.0.1", 0.9, "vector")]
    retriever = HybridRetriever(
        vector_retriever=StubVectorRetriever(vector_results),
        keyword_retriever=StubKeywordRetriever(vector_results),
        exact_lookup=StubExactLookup([]),
    )

    results = retriever.retrieve("GB 55037-2022 第9.9.9条是什么", top_k=3)

    assert results == []


def test_hybrid_retriever_fuses_keyword_and_vector_results() -> None:
    vector_results = [
        build_result("1.0.1", 0.9, "vector"),
        build_result("1.0.2", 0.8, "vector"),
    ]
    keyword_results = [
        build_result("1.0.2", 5.0, "keyword"),
        build_result("1.0.3", 4.0, "keyword"),
    ]
    retriever = HybridRetriever(
        vector_retriever=StubVectorRetriever(vector_results),
        keyword_retriever=StubKeywordRetriever(keyword_results),
        exact_lookup=StubExactLookup([]),
    )

    results = retriever.retrieve("建筑防火", top_k=3)

    assert results
    assert results[0].metadata["article_no"] == "1.0.2"
    assert results[0].source_type == "hybrid"
    assert len(results) == 3


def test_hybrid_retriever_reranks_domain_specific_evidence() -> None:
    vector_results = [
        build_result(
            "3.1.1",
            0.55,
            "vector",
            "建筑布局应符合防火间距、消防救援和安全疏散等防火要求。",
        ),
        build_result(
            "3.1.2",
            0.33,
            "vector",
            "建筑防火分区和防烟分区应根据建筑使用功能、火灾危险性和建筑高度确定。",
        ),
    ]
    keyword_results = [
        build_result(
            "3.1.1",
            5.0,
            "keyword",
            "建筑布局应符合防火间距、消防救援和安全疏散等防火要求。",
        ),
        build_result(
            "3.1.2",
            4.0,
            "keyword",
            "建筑防火分区和防烟分区应根据建筑使用功能、火灾危险性和建筑高度确定。",
        ),
    ]
    retriever = HybridRetriever(
        vector_retriever=StubVectorRetriever(vector_results),
        keyword_retriever=StubKeywordRetriever(keyword_results),
        exact_lookup=StubExactLookup([]),
    )

    results = retriever.retrieve("建筑防火分区和防烟分区如何确定", top_k=2)

    assert results[0].metadata["article_no"] == "3.1.2"
    assert "rerank" in results[0].metadata["_retrieval_scores"]


def test_hybrid_retriever_reranks_combination_layout_evidence() -> None:
    vector_results = [
        build_result(
            "4.1.1",
            0.56,
            "vector",
            "消防车道应满足消防车通行、转弯和停靠操作的要求。",
        ),
        build_result(
            "4.1.2",
            0.44,
            "vector",
            "消防救援场地应与建筑消防救援口和消防车道相衔接。",
        ),
    ]
    keyword_results = [
        build_result(
            "4.1.1",
            6.0,
            "keyword",
            "消防车道应满足消防车通行、转弯和停靠操作的要求。",
        ),
        build_result(
            "4.1.2",
            5.1,
            "keyword",
            "消防救援场地应与建筑消防救援口和消防车道相衔接。",
        ),
    ]
    retriever = HybridRetriever(
        vector_retriever=StubVectorRetriever(vector_results),
        keyword_retriever=StubKeywordRetriever(keyword_results),
        exact_lookup=StubExactLookup([]),
    )

    results = retriever.retrieve("消防救援场地和消防车道如何衔接", top_k=2)

    assert results[0].metadata["article_no"] == "4.1.2"
