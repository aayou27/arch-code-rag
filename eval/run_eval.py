from __future__ import annotations

import argparse
import hashlib
import json
import platform
import sys
import time
from pathlib import Path
from statistics import mean
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from config import settings
from src.rag.answer_guard import should_skip_llm
from src.rag.citation_formatter import format_citations
from src.rag.rag_chain import ArchCodeRAGChain
from src.retrieval.query_router import route_query
from src.utils.file_utils import read_jsonl, write_text

DATASET_PATH = PROJECT_ROOT / "eval" / "dataset.jsonl"
REPORT_JSON_PATH = settings.REPORTS_DIR / "eval_report.json"
REPORT_MD_PATH = settings.REPORTS_DIR / "eval_report.md"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="运行 ArchCode-RAG 评测")
    parser.add_argument("--dataset", type=Path, default=DATASET_PATH)
    parser.add_argument("--top-k", type=int, default=3)
    parser.add_argument(
        "--with-answer",
        action="store_true",
        help="同时调用大模型生成最终回答，并检查引用块/风险提示是否完整。",
    )
    return parser.parse_args()


def load_dataset(path: Path) -> list[dict[str, Any]]:
    rows = read_jsonl(path)
    if not rows:
        raise RuntimeError(f"评测数据集为空: {path}")
    return rows


def evaluate_case(
    chain: ArchCodeRAGChain,
    case: dict[str, Any],
    *,
    top_k: int,
    with_answer: bool,
) -> dict[str, Any]:
    query = case["query"]
    expected_article_ids = case.get("expected_article_ids", case.get("expected_articles", []))
    expected_set = set(expected_article_ids)
    expected_route = case.get("expected_route")
    expected_source_type = case.get("expected_source_type")
    expected_guard_reason = case.get("expected_guard_reason")
    should_answer = bool(case.get("should_answer", True))
    standard_code = case.get("standard_code")

    started_at = time.perf_counter()
    results = chain.retrieve(query, top_k=top_k, standard_code=standard_code)
    elapsed_ms = round((time.perf_counter() - started_at) * 1000, 2)

    retrieved_article_ids = [result.article_id for result in results]
    retrieved_articles = [
        result.metadata.get("article_no") or result.metadata.get("clause_no") or result.article_id
        for result in results
    ]
    retrieved_sources = [result.source_type for result in results]
    citations = format_citations(results)
    citation_count = len([line for line in citations.splitlines() if line.strip()]) if citations else 0
    route = route_query(query)
    should_skip, guard_reason = should_skip_llm(query, results)

    top1_article_id = retrieved_article_ids[0] if retrieved_article_ids else None
    top1_article = retrieved_articles[0] if retrieved_articles else None
    top1_source_type = retrieved_sources[0] if retrieved_sources else None
    top1_hit = bool(retrieved_article_ids and top1_article_id in expected_set) if expected_set else None
    topk_hit = bool(expected_set.intersection(retrieved_article_ids)) if expected_set else None
    reciprocal_rank = _reciprocal_rank(retrieved_article_ids, expected_set) if expected_set else None
    route_match = route == expected_route if expected_route else None
    source_type_match = top1_source_type == expected_source_type if expected_source_type else None

    guard_match = (not should_skip) == should_answer
    if expected_guard_reason is not None:
        guard_match = guard_match and guard_reason == expected_guard_reason

    citation_metadata_complete = all(
        all(result.metadata.get(field) not in (None, "") for field in (
            "standard_code", "article_no", "page_start", "page_end", "source_file"
        ))
        for result in results
    ) if results else None

    case_result: dict[str, Any] = {
        "id": case["id"],
        "category": case["category"],
        "query": query,
        "notes": case.get("notes", ""),
        "expected_article_ids": expected_article_ids,
        "expected_route": expected_route,
        "expected_source_type": expected_source_type,
        "should_answer": should_answer,
        "expected_guard_reason": expected_guard_reason,
        "retrieved_article_ids": retrieved_article_ids,
        "retrieved_articles": retrieved_articles,
        "retrieved_sources": retrieved_sources,
        "top1_article_id": top1_article_id,
        "top1_article": top1_article,
        "top1_source_type": top1_source_type,
        "top1_hit": top1_hit,
        "topk_hit": topk_hit,
        "reciprocal_rank": reciprocal_rank,
        "route": route,
        "route_match": route_match,
        "source_type_match": source_type_match,
        "guard_triggered": should_skip,
        "guard_reason": guard_reason,
        "guard_match": guard_match,
        "citations": citations,
        "citation_count": citation_count,
        "citation_metadata_complete": citation_metadata_complete,
        "latency_ms": elapsed_ms,
    }

    if with_answer:
        answer = chain.answer(query, top_k=top_k, standard_code=standard_code)
        case_result["answer_preview"] = answer[:300]
        case_result["answer_has_reference_block"] = "【引用依据】" in answer
        case_result["answer_has_risk_block"] = "【风险提示】" in answer

    return case_result


def summarize_results(case_results: list[dict[str, Any]]) -> dict[str, Any]:
    total = len(case_results)
    retrieval_cases = [case for case in case_results if case["expected_article_ids"]]
    exact_cases = [case for case in case_results if case["category"] == "exact_article"]
    semantic_cases = [case for case in case_results if case["category"] == "semantic_query"]
    guard_cases = [case for case in case_results if case["should_answer"] is False]
    answerable_cases = [case for case in case_results if case["should_answer"] is True]
    route_cases = [case for case in case_results if case.get("expected_route")]
    citation_cases = [case for case in case_results if case.get("citation_metadata_complete") is not None]

    summary: dict[str, Any] = {
        "total_cases": total,
        "average_latency_ms": round(mean(case["latency_ms"] for case in case_results), 2),
        "retrieval_top1_hit_rate": rate(
            sum(1 for case in retrieval_cases if case["top1_hit"] is True),
            len(retrieval_cases),
        ),
        "retrieval_topk_hit_rate": rate(
            sum(1 for case in retrieval_cases if case["topk_hit"] is True),
            len(retrieval_cases),
        ),
        "mean_reciprocal_rank": round(
            mean(case["reciprocal_rank"] for case in retrieval_cases), 4
        ) if retrieval_cases else None,
        "route_match_rate": rate(
            sum(1 for case in route_cases if case["route_match"] is True),
            len(route_cases),
        ),
        "guard_accuracy": rate(
            sum(1 for case in case_results if case["guard_match"] is True),
            len(case_results),
        ),
        "guard_block_rate": rate(
            sum(1 for case in guard_cases if case["guard_triggered"] is True),
            len(guard_cases),
        ),
        "answerable_pass_rate": rate(
            sum(1 for case in answerable_cases if case["guard_triggered"] is False),
            len(answerable_cases),
        ),
        "exact_top1_hit_rate": rate(
            sum(1 for case in exact_cases if case["top1_hit"] is True),
            len(exact_cases),
        ),
        "semantic_topk_hit_rate": rate(
            sum(1 for case in semantic_cases if case["topk_hit"] is True),
            len(semantic_cases),
        ),
        "citation_metadata_complete_rate": rate(
            sum(1 for case in citation_cases if case["citation_metadata_complete"] is True),
            len(citation_cases),
        ),
        "category_counts": {
            category: sum(1 for case in case_results if case["category"] == category)
            for category in sorted({case["category"] for case in case_results})
        },
    }

    if case_results and "answer_has_reference_block" in case_results[0]:
        summary["answer_reference_block_rate"] = rate(
            sum(1 for case in case_results if case.get("answer_has_reference_block") is True),
            len(case_results),
        )
        summary["answer_risk_block_rate"] = rate(
            sum(1 for case in case_results if case.get("answer_has_risk_block") is True),
            len(case_results),
        )

    return summary


def build_markdown_report(
    summary: dict[str, Any],
    case_results: list[dict[str, Any]],
    *,
    top_k: int,
) -> str:
    lines = [
        "# ArchCode-RAG 评测报告",
        "",
        "## 指标概览",
        "",
        f"- 总题数: {summary['total_cases']}",
        f"- 平均检索耗时: {summary['average_latency_ms']} ms",
        f"- Top-1 命中率: {summary['retrieval_top1_hit_rate']}",
        f"- Top-{top_k} 命中率: {summary['retrieval_topk_hit_rate']}",
        f"- MRR: {summary['mean_reciprocal_rank']}",
        f"- 路由匹配率: {summary['route_match_rate']}",
        f"- 回答保护准确率: {summary['guard_accuracy']}",
        f"- 拒答题拦截率: {summary['guard_block_rate']}",
        f"- 可回答题放行率: {summary['answerable_pass_rate']}",
        f"- 精确查条 Top-1 命中率: {summary['exact_top1_hit_rate']}",
        f"- 语义问答 Top-{top_k} 命中率: {summary['semantic_topk_hit_rate']}",
        f"- 引用元数据完整率: {summary['citation_metadata_complete_rate']}",
    ]

    if "answer_reference_block_rate" in summary:
        lines.extend(
            [
                f"- 回答引用块完整率: {summary['answer_reference_block_rate']}",
                f"- 回答风险提示完整率: {summary['answer_risk_block_rate']}",
            ]
        )

    lines.extend(
        [
            "",
            "## 逐题结果",
            "",
            "| ID | 类别 | 问题 | 期望条文 | Top-1 | Top-K | 保护结果 | 备注 |",
            "| --- | --- | --- | --- | --- | --- | --- | --- |",
        ]
    )

    for case in case_results:
        expected_articles = ", ".join(case["expected_article_ids"]) if case["expected_article_ids"] else "-"
        top1_text = case["top1_article"] or "-"
        topk_text = ", ".join(case["retrieved_articles"][:3]) if case["retrieved_articles"] else "-"
        guard_text = case["guard_reason"] if case["guard_triggered"] else "allow"
        lines.append(
            "| {id} | {category} | {query} | {expected} | {top1} | {topk} | {guard} | {notes} |".format(
                id=case["id"],
                category=case["category"],
                query=escape_md(case["query"]),
                expected=escape_md(expected_articles),
                top1=escape_md(top1_text),
                topk=escape_md(topk_text),
                guard=escape_md(guard_text or "-"),
                notes=escape_md(case["notes"] or "-"),
            )
        )

    return "\n".join(lines) + "\n"


def rate(value: int, total: int) -> str:
    if total <= 0:
        return "N/A"
    return f"{value / total:.2%}"


def _reciprocal_rank(retrieved_ids: list[str], expected_ids: set[str]) -> float:
    for rank, article_id in enumerate(retrieved_ids, start=1):
        if article_id in expected_ids:
            return 1.0 / rank
    return 0.0


def escape_md(value: str) -> str:
    return value.replace("|", "\\|").replace("\n", "<br>")


def main() -> None:
    args = parse_args()
    settings.ensure_runtime_dirs()

    if args.with_answer and not settings.llm_available():
        raise RuntimeError("启用 --with-answer 前，请先在 .env 中配置 DEEPSEEK_API_KEY。")

    dataset = load_dataset(args.dataset)
    chain = ArchCodeRAGChain()
    case_results = [
        evaluate_case(chain, case, top_k=args.top_k, with_answer=args.with_answer)
        for case in dataset
    ]
    summary = summarize_results(case_results)

    dataset_bytes = args.dataset.read_bytes()
    report_payload = {
        "run": {
            "dataset": str(args.dataset),
            "dataset_sha256": hashlib.sha256(dataset_bytes).hexdigest(),
            "python": platform.python_version(),
            "platform": platform.platform(),
            "top_k": args.top_k,
            "embedding_backend": settings.EMBEDDING_BACKEND,
            "with_answer": args.with_answer,
        },
        "summary": summary,
        "cases": case_results,
    }
    write_text(
        REPORT_JSON_PATH,
        json.dumps(report_payload, ensure_ascii=False, indent=2),
    )
    write_text(REPORT_MD_PATH, build_markdown_report(summary, case_results, top_k=args.top_k))

    print(f"评测完成，共 {summary['total_cases']} 题。")
    print(f"Top-1 命中率: {summary['retrieval_top1_hit_rate']}")
    print(f"Top-{args.top_k} 命中率: {summary['retrieval_topk_hit_rate']}")
    print(f"MRR: {summary['mean_reciprocal_rank']}")
    print(f"回答保护准确率: {summary['guard_accuracy']}")
    print(f"报告已写入: {REPORT_MD_PATH}")


if __name__ == "__main__":
    main()
