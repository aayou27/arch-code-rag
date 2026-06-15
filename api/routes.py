from __future__ import annotations

from pydantic import BaseModel, Field

from fastapi import APIRouter

from src.rag.rag_chain import ArchCodeRAGChain

router = APIRouter()


class QueryRequest(BaseModel):
    query: str = Field(..., min_length=1)
    top_k: int = Field(default=3, ge=1, le=10)
    standard_code: str | None = Field(
        default=None,
        description="按规范编号过滤，不传则跨所有规范检索",
    )


@router.get("/health")
def health() -> dict:
    return {"status": "ok"}


@router.get("/standards")
def list_standards() -> dict:
    """列出所有可用规范"""
    from config.standards_loader import get_all_active
    return {
        "standards": [
            {
                "key": cfg.key,
                "standard_code": cfg.standard_code,
                "standard_name": cfg.standard_name,
                "category": cfg.category,
            }
            for cfg in get_all_active()
        ]
    }


@router.post("/query")
def query(payload: QueryRequest) -> dict:
    chain = ArchCodeRAGChain()
    results = chain.retrieve(
        payload.query,
        top_k=payload.top_k,
        standard_code=payload.standard_code,
    )
    return {
        "query": payload.query,
        "standard_code": payload.standard_code,
        "results": [result.model_dump() for result in results],
    }


@router.post("/answer")
def answer(payload: QueryRequest) -> dict:
    chain = ArchCodeRAGChain()
    return {
        "query": payload.query,
        "standard_code": payload.standard_code,
        "answer": chain.answer(
            payload.query,
            top_k=payload.top_k,
            standard_code=payload.standard_code,
        ),
    }
