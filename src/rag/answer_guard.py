from __future__ import annotations

from src.rag.citation_formatter import format_citations
from src.retrieval.query_router import route_query
from src.retrieval.reranker import query_evidence_overlap
from src.schemas.result import RetrievalResult

VECTOR_CONFIDENCE_THRESHOLD = 0.45
KEYWORD_CONFIDENCE_THRESHOLD = 5.0
MIN_QUERY_EVIDENCE_OVERLAP = 0.34
RISK_NOTE = "当前回答仅依据已命中的条文生成，使用前请结合完整规范上下文、项目条件和最新版本条文复核。"


def build_insufficient_answer(
    results: list[RetrievalResult] | None = None,
    *,
    reason: str = "no_results",
) -> str:
    citations = format_citations(results or [])
    reference_block = citations or "无"

    conclusion_map = {
        "no_results": "当前没有检索到可直接支撑结论的条文，暂不输出确定性回答。",
        "exact_not_found": "问题中包含明确条文号，但当前未检索到对应条文，暂不使用相似条文替代回答。",
        "ambiguous_exact": "该条文号在多部规范中存在，缺少规范编号，暂不选择其中任一条作答。",
        "low_confidence": "当前检索命中较弱，无法可靠回答该问题。",
        "empty_answer": "模型未生成有效答案，已按保护策略返回人工复核提示。",
    }
    missing_info_map = {
        "no_results": "请补充规范编号、条文号，或补充建筑类别、耐火等级、层数、使用功能等限制条件后重试。",
        "exact_not_found": "请核对规范编号、版本号和条文号是否准确，必要时提供条文上下文后再查询。",
        "ambiguous_exact": "请补充规范编号和版本号，例如“GB 55037-2022 第1.0.1条”。",
        "low_confidence": "请把问题改得更具体一些，例如补充建筑类型、场景条件、指标阈值或目标条文。",
        "empty_answer": "请稍后重试；若持续出现，请检查模型配置、API Key 和网络连通性。",
    }

    conclusion = conclusion_map.get(reason, conclusion_map["low_confidence"])
    missing_info = missing_info_map.get(reason, missing_info_map["low_confidence"])

    return "\n\n".join(
        [
            "【简明结论】\n" + conclusion,
            "【适用条件】\n需要先确认规范版本、适用场景和约束条件后，才能给出确定性判断。",
            "【引用依据】\n" + reference_block,
            "【需要补充的信息】\n" + missing_info,
            "【风险提示】\n当前回复触发了回答保护机制，在条文未充分命中前，请不要直接用于设计、审图、施工或合规结论。",
        ]
    )


def should_skip_llm(
    query: str,
    results: list[RetrievalResult],
    *,
    vector_score_threshold: float = VECTOR_CONFIDENCE_THRESHOLD,
) -> tuple[bool, str | None]:
    mode = route_query(query)
    if not results:
        if mode == "exact":
            return True, "exact_not_found"
        return True, "no_results"

    top_result = results[0]
    if mode == "exact":
        standards = {
            str(result.metadata.get("standard_code", ""))
            for result in results
            if result.metadata.get("standard_code")
        }
        if len(standards) > 1:
            return True, "ambiguous_exact"
    if mode == "exact" and top_result.source_type != "exact":
        return True, "exact_not_found"

    if top_result.source_type == "exact":
        return False, None

    if query_evidence_overlap(query, top_result.content) < MIN_QUERY_EVIDENCE_OVERLAP:
        return True, "low_confidence"

    keyword_scores = [
        keyword_score
        for keyword_score in (_get_keyword_score(result) for result in results)
        if keyword_score is not None
    ]
    if keyword_scores and max(keyword_scores) >= KEYWORD_CONFIDENCE_THRESHOLD:
        return False, None

    vector_scores = [
        vector_score
        for vector_score in (_get_vector_score(result) for result in results)
        if vector_score is not None
    ]
    if vector_scores:
        if max(vector_scores) < vector_score_threshold:
            return True, "low_confidence"
        return False, None

    return True, "low_confidence"


def build_retrieval_only_answer(results: list[RetrievalResult]) -> str:
    """Return a grounded extractive summary when no LLM is configured."""
    evidence: list[str] = []
    for result in results:
        citation = format_citations([result])
        evidence.append(f"{citation}\n{result.content}")

    return "\n\n".join(
        [
            "【简明结论】\n当前为无模型检索演示模式，不生成归纳性结论。以下内容为检索命中的条文原文，请结合项目条件核对。",
            "【命中条文】\n" + "\n\n".join(evidence),
            "【引用依据】\n" + format_citations(results),
            "【风险提示】\n" + RISK_NOTE,
        ]
    )


def ensure_citation_block(answer: str, results: list[RetrievalResult]) -> str:
    normalized_answer = (answer or "").strip()
    if not normalized_answer:
        return build_insufficient_answer(results, reason="empty_answer")

    citations = format_citations(results) or "无"
    sections = [normalized_answer]

    if "【引用依据】" not in normalized_answer:
        sections.append("【引用依据】\n" + citations)

    if "【风险提示】" not in normalized_answer:
        sections.append("【风险提示】\n" + RISK_NOTE)

    return "\n\n".join(section.strip() for section in sections if section.strip())


def _get_vector_score(result: RetrievalResult) -> float | None:
    retrieval_scores = result.metadata.get("_retrieval_scores")
    if not isinstance(retrieval_scores, dict):
        return None

    vector_score = retrieval_scores.get("vector")
    if vector_score is None:
        return None

    try:
        return float(vector_score)
    except (TypeError, ValueError):
        return None


def _get_keyword_score(result: RetrievalResult) -> float | None:
    retrieval_scores = result.metadata.get("_retrieval_scores")
    if not isinstance(retrieval_scores, dict):
        return None

    keyword_score = retrieval_scores.get("keyword")
    if keyword_score is None:
        return None

    try:
        return float(keyword_score)
    except (TypeError, ValueError):
        return None
