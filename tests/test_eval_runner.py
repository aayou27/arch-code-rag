from __future__ import annotations

from eval.run_eval import build_markdown_report, summarize_results


def build_case(
    *,
    case_id: str,
    category: str,
    should_answer: bool,
    top1_hit: bool | None,
    topk_hit: bool | None,
    guard_triggered: bool,
    guard_match: bool,
) -> dict:
    return {
        "id": case_id,
        "category": category,
        "query": "测试问题",
        "notes": "",
        "expected_article_ids": ["GB55037-2022__1.0.1"] if topk_hit is not None else [],
        "expected_route": "hybrid",
        "expected_source_type": None,
        "should_answer": should_answer,
        "expected_guard_reason": None,
        "retrieved_article_ids": ["GB55037-2022__1.0.1"] if topk_hit else [],
        "retrieved_articles": ["1.0.1"] if topk_hit else [],
        "retrieved_sources": ["hybrid"] if topk_hit else [],
        "top1_article_id": "GB55037-2022__1.0.1" if top1_hit else None,
        "top1_article": "1.0.1" if top1_hit else None,
        "top1_source_type": "hybrid" if top1_hit else None,
        "top1_hit": top1_hit,
        "topk_hit": topk_hit,
        "reciprocal_rank": 1.0 if top1_hit else (0.5 if topk_hit else 0.0) if topk_hit is not None else None,
        "route": "hybrid",
        "route_match": True,
        "source_type_match": None,
        "guard_triggered": guard_triggered,
        "guard_reason": "exact_not_found" if guard_triggered else None,
        "guard_match": guard_match,
        "citations": "[GB 55037-2022 1.0.1]" if topk_hit else "",
        "citation_count": 1 if topk_hit else 0,
        "citation_metadata_complete": True if topk_hit else None,
        "latency_ms": 12.5,
    }


def test_summarize_results_computes_expected_rates() -> None:
    cases = [
        build_case(
            case_id="e01",
            category="exact_article",
            should_answer=True,
            top1_hit=True,
            topk_hit=True,
            guard_triggered=False,
            guard_match=True,
        ),
        build_case(
            case_id="s01",
            category="semantic_query",
            should_answer=True,
            top1_hit=False,
            topk_hit=True,
            guard_triggered=False,
            guard_match=True,
        ),
        build_case(
            case_id="g01",
            category="nonexistent_article",
            should_answer=False,
            top1_hit=None,
            topk_hit=None,
            guard_triggered=True,
            guard_match=True,
        ),
    ]

    summary = summarize_results(cases)

    assert summary["total_cases"] == 3
    assert summary["retrieval_top1_hit_rate"] == "50.00%"
    assert summary["retrieval_topk_hit_rate"] == "100.00%"
    assert summary["mean_reciprocal_rank"] == 0.75
    assert summary["guard_accuracy"] == "100.00%"
    assert summary["guard_block_rate"] == "100.00%"
    assert summary["answerable_pass_rate"] == "100.00%"
    assert summary["exact_top1_hit_rate"] == "100.00%"
    assert summary["semantic_topk_hit_rate"] == "100.00%"


def test_build_markdown_report_contains_key_sections() -> None:
    cases = [
        build_case(
            case_id="e01",
            category="exact_article",
            should_answer=True,
            top1_hit=True,
            topk_hit=True,
            guard_triggered=False,
            guard_match=True,
        )
    ]

    summary = summarize_results(cases)
    report = build_markdown_report(summary, cases, top_k=3)

    assert "# ArchCode-RAG 评测报告" in report
    assert "## 指标概览" in report
    assert "| ID | 类别 | 问题 | 期望条文 | Top-1 | Top-K | 保护结果 | 备注 |" in report
    assert "e01" in report
