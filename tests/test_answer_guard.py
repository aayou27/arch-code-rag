from __future__ import annotations

from types import SimpleNamespace

from config import settings
from src.rag.answer_guard import (
    build_insufficient_answer,
    ensure_citation_block,
    should_skip_llm,
)
from src.rag.rag_chain import ArchCodeRAGChain
from src.schemas.result import RetrievalResult


class StaticRetriever:
    def __init__(self, results: list[RetrievalResult]) -> None:
        self.results = results

    def retrieve(self, query: str, top_k: int = 3, **kwargs) -> list[RetrievalResult]:
        return self.results[:top_k]


def build_result(
    article_no: str = "1.0.1",
    *,
    source_type: str = "hybrid",
    vector_score: float | None = None,
    keyword_score: float | None = None,
) -> RetrievalResult:
    retrieval_scores: dict[str, float] = {}
    if vector_score is not None:
        retrieval_scores["vector"] = vector_score
    if keyword_score is not None:
        retrieval_scores["keyword"] = keyword_score

    metadata = {
        "article_id": f"GB55037-2022__{article_no}",
        "standard_code": "GB 55037-2022",
        "article_no": article_no,
        "_retrieval_scores": retrieval_scores,
    }
    return RetrievalResult(
        article_id=metadata["article_id"],
        score=1.0,
        content=f"{article_no} 条文内容",
        metadata=metadata,
        source_type=source_type,
    )


def test_should_skip_llm_when_no_results() -> None:
    should_skip, reason = should_skip_llm("建筑防火目的是什么", [])

    assert should_skip is True
    assert reason == "no_results"


def test_should_skip_llm_for_exact_query_without_exact_hit() -> None:
    results = [build_result(source_type="vector", vector_score=0.92)]

    should_skip, reason = should_skip_llm("GB 55037-2022 第1.0.1条是什么", results)

    assert should_skip is True
    assert reason == "exact_not_found"


def test_should_skip_llm_for_low_vector_confidence() -> None:
    results = [build_result(source_type="vector", vector_score=0.18)]

    should_skip, reason = should_skip_llm("建筑防火目的是什么", results)

    assert should_skip is True
    assert reason == "low_confidence"


def test_should_not_skip_llm_for_hybrid_hit() -> None:
    results = [build_result(source_type="hybrid", vector_score=0.22, keyword_score=3.1)]

    should_skip, reason = should_skip_llm("建筑防火目的是什么", results)

    assert should_skip is False
    assert reason is None


def test_should_not_skip_llm_for_strong_keyword_hit() -> None:
    results = [build_result(source_type="keyword", keyword_score=9.2)]

    should_skip, reason = should_skip_llm("消防设施是否需要维护", results)

    assert should_skip is False
    assert reason is None


def test_build_insufficient_answer_contains_sections() -> None:
    answer = build_insufficient_answer([], reason="no_results")

    assert "【简明结论】" in answer
    assert "【引用依据】" in answer
    assert "【风险提示】" in answer


def test_ensure_citation_block_appends_sections() -> None:
    results = [build_result()]

    answer = ensure_citation_block("这是基于条文整理的回答。", results)

    assert "【引用依据】" in answer
    assert "[GB 55037-2022 1.0.1]" in answer
    assert "【风险提示】" in answer


def test_rag_chain_returns_fallback_without_api_key_when_guard_triggers(monkeypatch) -> None:
    monkeypatch.setattr(settings, "DEEPSEEK_API_KEY", "")
    chain = ArchCodeRAGChain(retriever=StaticRetriever([]))

    answer = chain.answer("完全没有结果的问题")

    assert "【简明结论】" in answer
    assert "回答保护机制" in answer


def test_rag_chain_postprocesses_llm_answer(monkeypatch) -> None:
    monkeypatch.setattr(settings, "DEEPSEEK_API_KEY", "test-key")

    class FakeOpenAI:
        def __init__(self, api_key: str, base_url: str) -> None:
            self.api_key = api_key
            self.base_url = base_url
            self.chat = SimpleNamespace(
                completions=SimpleNamespace(
                    create=lambda **kwargs: SimpleNamespace(
                        choices=[SimpleNamespace(message=SimpleNamespace(content="这是模型回答。"))]
                    )
                )
            )

    monkeypatch.setattr("src.rag.rag_chain.OpenAI", FakeOpenAI)
    chain = ArchCodeRAGChain(
        retriever=StaticRetriever(
            [build_result(source_type="hybrid", vector_score=0.71, keyword_score=4.2)]
        )
    )

    answer = chain.answer("建筑防火目的是什么")

    assert "这是模型回答。" in answer
    assert "【引用依据】" in answer
    assert "[GB 55037-2022 1.0.1]" in answer
    assert "【风险提示】" in answer
