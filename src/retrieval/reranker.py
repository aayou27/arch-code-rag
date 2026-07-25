from __future__ import annotations

import math
import unicodedata

from src.indexing.bm25_indexer import tokenize
from src.schemas.result import RetrievalResult

COMMON_QUERY_TERMS = {
    "设施",
    "建筑",
    "规范",
    "什么",
    "是否",
    "需要",
    "设置",
    "要求",
    "规定",
    "怎么",
    "如何",
}

INTENT_RULES: list[dict[str, object]] = [
    {
        "triggers": ("制定", "目的", "为了什么", "火灾危害", "人身", "财产安全"),
        "evidence": (
            ("预防建筑火灾", 3.5),
            ("减少火灾危害", 3.0),
            ("保障人身和财产安全", 3.0),
            ("制定本规范", 2.0),
        ),
        "cap": 5.0,
    },
    {
        "triggers": ("执行", "适用", "必须执行", "设计施工验收", "使用维护"),
        "evidence": (
            ("必须执行本规范", 3.5),
            ("设计、施工、验收、使用和维护", 3.2),
            ("规划、设计、施工、使用和维护", 3.0),
            ("新建、改建和扩建", 2.0),
        ),
        "cap": 5.0,
    },
    {
        "triggers": ("消防设施", "控火", "灭火", "防护冷却", "防火分隔"),
        "evidence": (
            ("消防设施", 2.2),
            ("控火", 2.0),
            ("灭火", 2.0),
            ("防护冷却", 2.0),
            ("防火分隔", 2.0),
            ("阻止火灾蔓延", 2.6),
        ),
        "cap": 5.0,
    },
    {
        "triggers": ("消防给水", "灭火设施", "联动控制", "持续运行"),
        "evidence": (
            ("消防给水", 2.5),
            ("灭火设施", 2.5),
            ("可靠动作", 2.0),
            ("持续运行", 2.0),
            ("联动控制系统", 2.2),
            ("及时启动", 1.8),
        ),
        "cap": 5.0,
    },
    {
        "triggers": ("住宅项目", "居住街坊", "较大", "城镇道路"),
        "evidence": (
            ("住宅项目", 2.0),
            ("一栋或多栋住宅建筑", 3.0),
            ("项目较大", 2.0),
            ("城镇道路划分", 3.2),
            ("居住街坊", 3.0),
        ),
        "cap": 5.0,
    },
    {
        "triggers": ("安全", "舒适", "绿色", "智慧", "原则"),
        "evidence": (
            ("安全、舒适、绿色、智慧", 3.5),
            ("经济合理", 2.0),
            ("安全耐久", 2.0),
            ("以人为本", 2.0),
            ("绿色低碳", 2.0),
            ("智慧便利", 2.0),
        ),
        "cap": 5.0,
    },
    {
        "triggers": ("消防车道", "消防救援", "救援场地", "救援口"),
        "evidence": (
            ("消防车道", 3.0),
            ("消防救援", 2.5),
            ("救援场地", 3.0),
            ("救援口", 2.5),
            ("通行", 1.5),
            ("停靠操作", 2.0),
        ),
        "cap": 5.0,
    },
    {
        "triggers": ("防火分区", "防烟分区", "火灾危险性", "使用功能"),
        "evidence": (
            ("防火分区", 3.0),
            ("防烟分区", 3.0),
            ("使用功能", 2.0),
            ("火灾危险性", 2.2),
            ("建筑高度", 1.5),
        ),
        "cap": 5.0,
    },
]


class DomainReranker:
    def rerank(
        self,
        query: str,
        results: list[RetrievalResult],
        *,
        top_k: int,
    ) -> list[RetrievalResult]:
        if not results:
            return []

        max_keyword_score = max((_score(result, "keyword") for result in results), default=0.0)
        reranked: list[RetrievalResult] = []
        for result in results:
            rerank_score = self._score_result(query, result, max_keyword_score=max_keyword_score)
            reranked.append(
                result.model_copy(
                    update={
                        "score": rerank_score,
                        "metadata": _with_rerank_score(result.metadata, rerank_score),
                    }
                )
            )

        reranked.sort(key=lambda item: item.score, reverse=True)
        return reranked[:top_k]

    def _score_result(
        self,
        query: str,
        result: RetrievalResult,
        *,
        max_keyword_score: float,
    ) -> float:
        fusion_score = _score(result, "fusion")
        vector_score = max(_score(result, "vector"), 0.0)
        keyword_score = _score(result, "keyword")
        keyword_norm = math.log1p(keyword_score) / math.log1p(max_keyword_score) if max_keyword_score > 0 else 0.0
        source_bonus = 0.18 if result.source_type == "hybrid" else 0.08 if result.source_type == "keyword" else 0.0

        return (
            0.35 * fusion_score
            + 0.55 * vector_score
            + 1.25 * keyword_norm
            + 1.35 * _token_overlap_score(query, result.content)
            + _intent_score(query, result.content)
            + source_bonus
        )


def _token_overlap_score(query: str, content: str) -> float:
    query_tokens = [
        normalized
        for token in tokenize(query)
        if len(normalized := _normalize(token)) >= 2 and normalized not in COMMON_QUERY_TERMS
    ]
    if not query_tokens:
        return 0.0

    content_text = _normalize(content)
    total_weight = sum(_token_weight(token) for token in query_tokens)
    hit_weight = sum(_token_weight(token) for token in query_tokens if token in content_text)
    return hit_weight / total_weight if total_weight else 0.0


def query_evidence_overlap(query: str, content: str) -> float:
    """Expose the domain token-overlap signal for answer guarding."""
    return _token_overlap_score(query, content)


def _intent_score(query: str, content: str) -> float:
    query_text = _normalize(query)
    content_text = _normalize(content)
    score = 0.0

    for rule in INTENT_RULES:
        triggers = tuple(str(item) for item in rule["triggers"])
        if not any(_normalize(trigger) in query_text for trigger in triggers):
            continue

        evidence_score = 0.0
        for phrase, weight in rule["evidence"]:  # type: ignore[index]
            if _normalize(str(phrase)) in content_text:
                evidence_score += float(weight)
        score += min(evidence_score, float(rule["cap"]))

    return score


def _score(result: RetrievalResult, key: str) -> float:
    retrieval_scores = result.metadata.get("_retrieval_scores")
    if not isinstance(retrieval_scores, dict):
        return 0.0

    value = retrieval_scores.get(key, 0.0)
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _with_rerank_score(metadata: dict, rerank_score: float) -> dict:
    merged_metadata = dict(metadata)
    raw_scores = merged_metadata.get("_retrieval_scores")
    retrieval_scores = dict(raw_scores) if isinstance(raw_scores, dict) else {}
    retrieval_scores["rerank"] = float(rerank_score)
    merged_metadata["_retrieval_scores"] = retrieval_scores
    return merged_metadata


def _token_weight(token: str) -> float:
    return 1.5 if len(token) >= 4 else 1.0


def _normalize(value: str) -> str:
    return unicodedata.normalize("NFKC", value).lower().replace(" ", "").replace("\n", "")
