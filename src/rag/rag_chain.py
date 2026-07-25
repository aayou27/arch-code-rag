from __future__ import annotations

from typing import TYPE_CHECKING

from config import settings
from config.prompts import SYSTEM_PROMPT, build_user_prompt
from src.rag.answer_guard import (
    build_insufficient_answer,
    build_retrieval_only_answer,
    ensure_citation_block,
    should_skip_llm,
)
from src.rag.citation_formatter import format_citations
from src.rag.context_builder import build_context
from src.schemas.result import RetrievalResult

if TYPE_CHECKING:
    from src.retrieval.hybrid_retriever import HybridRetriever


class ArchCodeRAGChain:
    def __init__(
        self,
        retriever: HybridRetriever | None = None,
    ) -> None:
        self._retriever = retriever

    @property
    def retriever(self) -> HybridRetriever:
        if self._retriever is None:
            from src.retrieval.hybrid_retriever import HybridRetriever

            self._retriever = HybridRetriever()
        return self._retriever

    def retrieve(
        self,
        query: str,
        top_k: int = settings.DEFAULT_TOP_K,
        standard_code: str | None = None,
    ) -> list[RetrievalResult]:
        """检索条文。standard_code 为 None 时跨所有规范搜索。"""
        return self.retriever.retrieve(query, top_k=top_k, standard_code=standard_code)

    def answer(
        self,
        query: str,
        top_k: int = settings.DEFAULT_TOP_K,
        standard_code: str | None = None,
    ) -> str:
        """RAG 问答。standard_code 为 None 时跨所有规范搜索。"""
        results = self.retrieve(query, top_k=top_k, standard_code=standard_code)
        should_skip, reason = should_skip_llm(query, results)
        if should_skip:
            return build_insufficient_answer(results, reason=reason or "low_confidence")

        if not settings.llm_available():
            return build_retrieval_only_answer(results)

        context = build_context(results)
        from openai import OpenAI

        llm = OpenAI(
            api_key=settings.DEEPSEEK_API_KEY,
            base_url=settings.DEEPSEEK_BASE_URL,
        )
        response = llm.chat.completions.create(
            model=settings.DEEPSEEK_MODEL,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": build_user_prompt(query, context)},
            ],
            temperature=0,
        )
        return ensure_citation_block(response.choices[0].message.content or "", results)

    def retrieve_as_dicts(
        self,
        query: str,
        top_k: int = settings.DEFAULT_TOP_K,
        standard_code: str | None = None,
    ) -> list[dict[str, object]]:
        return [
            {
                "document": result.content,
                "metadata": result.metadata,
                "distance": 1.0 - result.score,
                "source_type": result.source_type,
            }
            for result in self.retrieve(query, top_k=top_k, standard_code=standard_code)
        ]

    def citations(
        self,
        query: str,
        top_k: int = settings.DEFAULT_TOP_K,
        standard_code: str | None = None,
    ) -> str:
        return format_citations(self.retrieve(query, top_k=top_k, standard_code=standard_code))
