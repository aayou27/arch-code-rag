from __future__ import annotations

from fastapi.testclient import TestClient

from api.dependencies import get_rag_chain
from api.main import app
from src.schemas.result import RetrievalResult


class FakeChain:
    def retrieve(self, query: str, top_k: int = 3, standard_code: str | None = None):
        return [
            RetrievalResult(
                article_id="GB99999-2026__1.0.1",
                score=1.0,
                content="脱敏测试条文",
                metadata={
                    "standard_code": "GB 99999-2026",
                    "article_no": "1.0.1",
                    "page_start": 1,
                    "page_end": 1,
                    "source_file": "test.pdf",
                    "_retrieval_scores": {"exact": 1.0},
                },
                source_type="exact",
            )
        ]

    def answer(self, query: str, top_k: int = 3, standard_code: str | None = None):
        return "【引用依据】\n[GB 99999-2026 1.0.1]"


class FakeReadyChain:
    class Retriever:
        class KeywordRetriever:
            class Indexer:
                articles = [object(), object()]

            indexer = Indexer()

        keyword_retriever = KeywordRetriever()

    retriever = Retriever()


def test_health_is_liveness_only() -> None:
    client = TestClient(app)

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_ready_reports_index_and_answer_mode(monkeypatch) -> None:
    monkeypatch.setattr("api.routes.settings.LLM_ENABLED", "false")
    app.dependency_overrides[get_rag_chain] = lambda: FakeReadyChain()
    client = TestClient(app)
    try:
        response = client.get("/ready")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json() == {
        "status": "ready",
        "article_count": 2,
        "llm_available": False,
        "answer_mode": "retrieval_only",
    }


def test_query_returns_route_guard_and_results() -> None:
    app.dependency_overrides[get_rag_chain] = lambda: FakeChain()
    client = TestClient(app)
    try:
        response = client.post(
            "/query",
            json={"query": "GB 99999-2026 第1.0.1条是什么", "top_k": 3},
        )
    finally:
        app.dependency_overrides.clear()

    payload = response.json()
    assert response.status_code == 200
    assert payload["route"] == "exact"
    assert payload["guard"]["triggered"] is False
    assert payload["results"][0]["article_id"] == "GB99999-2026__1.0.1"


def test_query_rejects_whitespace_only_input() -> None:
    client = TestClient(app)

    response = client.post("/query", json={"query": "   "})

    assert response.status_code == 422
