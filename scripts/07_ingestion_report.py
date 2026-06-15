"""Generate a human-readable ingestion quality report."""

from __future__ import annotations

import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from config import settings
from config.standards_loader import get_all_active
from src.utils.file_utils import read_jsonl, write_text

REPORT_PATH = settings.REPORTS_DIR / "ingestion_report.md"


def main() -> None:
    settings.ensure_runtime_dirs()
    lines = [
        "# 规范摄入质量报告",
        "",
        "| 规范 | 条文数 | 正文页范围 | 候选条文 | 拒绝候选 | 重复条文 | 提取方式 | 警告 |",
        "| --- | ---: | --- | ---: | ---: | ---: | --- | --- |",
    ]

    total_articles = 0
    total_rejected = 0
    suspicious_rows: list[str] = []

    for cfg in get_all_active():
        report = _load_report(cfg.parse_report_path)
        articles = read_jsonl(cfg.articles_path)
        total_articles += len(articles)
        total_rejected += int(report.get("rejected_candidates", 0) or 0)

        page_range = "-"
        if report.get("start_page") and report.get("end_page"):
            page_range = f"{report['start_page']}-{report['end_page']}"

        warnings = ", ".join(report.get("warnings", [])) or "-"
        lines.append(
            "| {code} | {count} | {pages} | {candidates} | {rejected} | {dupes} | {method} | {warnings} |".format(
                code=_escape(cfg.standard_code),
                count=len(articles),
                pages=page_range,
                candidates=report.get("article_candidates", 0),
                rejected=report.get("rejected_candidates", 0),
                dupes=report.get("duplicate_articles", 0),
                method=_escape(str(report.get("extraction_method") or "-")),
                warnings=_escape(warnings),
            )
        )

        for sample in report.get("rejected_samples", [])[:5]:
            suspicious_rows.append(
                "| {code} | {article} | {reason} | {page} | {preview} |".format(
                    code=_escape(cfg.standard_code),
                    article=_escape(str(sample.get("article_no", "-"))),
                    reason=_escape(str(sample.get("reason", "-"))),
                    page=sample.get("page", "-"),
                    preview=_escape(str(sample.get("preview", "-")).replace("\n", " ")),
                )
            )

    lines.extend(
        [
            "",
            "## 汇总",
            "",
            f"- 活跃规范数: {len(get_all_active())}",
            f"- 入库条文数: {total_articles}",
            f"- 被拒绝候选条文数: {total_rejected}",
            "",
            "## 拒绝样本",
            "",
        ]
    )

    if suspicious_rows:
        lines.extend(
            [
                "| 规范 | 候选条文号 | 原因 | 页码 | 摘要 |",
                "| --- | --- | --- | ---: | --- |",
                *suspicious_rows,
            ]
        )
    else:
        lines.append("无。")

    write_text(REPORT_PATH, "\n".join(lines) + "\n")
    print(f"摄入质量报告已写入: {REPORT_PATH}")


def _load_report(path: Path) -> dict:
    if not path.exists():
        return {"warnings": [f"missing report: {path.name}"]}
    return json.loads(path.read_text(encoding="utf-8"))


def _escape(value: str) -> str:
    return value.replace("|", "\\|").replace("\n", "<br>")


if __name__ == "__main__":
    main()
