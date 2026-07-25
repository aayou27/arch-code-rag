from __future__ import annotations

from pydantic import BaseModel, Field, field_validator

from fastapi import APIRouter, Depends, HTTPException

from api.dependencies import get_rag_chain
from config import settings
from src.catalog import get_standard_catalog
from src.rag.answer_guard import should_skip_llm
from src.rag.rag_chain import ArchCodeRAGChain
from src.retrieval.query_router import route_query

router = APIRouter()


class QueryRequest(BaseModel):
    query: str = Field(..., min_length=1)
    top_k: int = Field(default=3, ge=1, le=10)
    standard_code: str | None = Field(
        default=None,
        description="按规范编号过滤，不传则跨所有规范检索",
    )

    @field_validator("query")
    @classmethod
    def query_must_not_be_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("query 不能为空")
        return value


@router.get("/health")
def health() -> dict:
    return {"status": "ok", "service": "arch-code-rag"}


@router.get("/ready")
def ready(chain: ArchCodeRAGChain = Depends(get_rag_chain)) -> dict:
    try:
        article_count = chain.retriever.keyword_retriever.indexer.articles.__len__()
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail={
                "code": "index_unavailable",
                "message": "检索索引尚未就绪，请先摄入规范并构建索引。",
                "reason": str(exc),
            },
        ) from exc
    return {
        "status": "ready",
        "article_count": article_count,
        "llm_available": settings.llm_available(),
        "answer_mode": "llm" if settings.llm_available() else "retrieval_only",
    }


@router.get("/standards")
def list_standards() -> dict:
    """列出已配置或已索引的规范及其可用状态。"""
    catalog = get_standard_catalog()
    return {
        "standards": catalog,
        "configured_count": sum(1 for item in catalog if item["configured"]),
        "indexed_count": sum(1 for item in catalog if item["indexed"]),
        "article_count": sum(item["article_count"] for item in catalog),
    }


@router.post("/query")
def query(payload: QueryRequest, chain: ArchCodeRAGChain = Depends(get_rag_chain)) -> dict:
    normalized_query = payload.query.strip()
    try:
        results = chain.retrieve(
            normalized_query,
            top_k=payload.top_k,
            standard_code=payload.standard_code,
        )
    except Exception as exc:
        raise _service_http_error(
            exc,
            code="retrieval_unavailable",
            message="检索服务暂不可用，请确认索引已构建且数据目录可读。",
        ) from exc
    guard_triggered, guard_reason = should_skip_llm(normalized_query, results)
    return {
        "query": normalized_query,
        "standard_code": payload.standard_code,
        "route": route_query(normalized_query),
        "guard": {"triggered": guard_triggered, "reason": guard_reason},
        "results": [result.model_dump() for result in results],
    }


@router.post("/answer")
def answer(payload: QueryRequest, chain: ArchCodeRAGChain = Depends(get_rag_chain)) -> dict:
    normalized_query = payload.query.strip()
    try:
        answer_text = chain.answer(
            normalized_query,
            top_k=payload.top_k,
            standard_code=payload.standard_code,
        )
    except Exception as exc:
        raise _service_http_error(
            exc,
            code="answer_unavailable",
            message="回答服务暂不可用，请检查检索索引与模型配置。",
        ) from exc
    return {
        "query": normalized_query,
        "standard_code": payload.standard_code,
        "mode": "llm" if settings.llm_available() else "retrieval_only",
        "answer": answer_text,
    }


def _service_http_error(exc: Exception, *, code: str, message: str) -> HTTPException:
    return HTTPException(
        status_code=503,
        detail={
            "code": code,
            "message": message,
            "reason": str(exc),
        },
    )
