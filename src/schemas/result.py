from __future__ import annotations

from pydantic import BaseModel, Field


class RetrievalResult(BaseModel):
    article_id: str
    score: float = Field(..., description="检索相似度或融合分数")
    content: str
    metadata: dict
    source_type: str = "vector"

