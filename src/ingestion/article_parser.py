from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from config import settings
from src.schemas.article import Article
from src.utils.file_utils import ensure_parent, write_jsonl
from src.utils.text_utils import PAGE_NUMBER_RE, normalize_article_no, normalize_line, normalize_standard_code

PAGE_MARKER_RE = re.compile(r"^\[\[PAGE:(\d+)]]$")
ARTICLE_START_RE = re.compile(
    r"^\s*(?P<article>\d+\s*[.．。]\s*\d+\s*[.．。]\s*\d+\s*[A-ZＡ-Ｚ]?)"
    r"\s*(?P<rest>.*)$"
)
CHAPTER_RE = re.compile(r"^(?P<num>\d{1,2})(?:\s+|$)(?P<title>[\u4e00-\u9fffA-Za-z].*)$")
SECTION_RE = re.compile(r"^(?P<num>\d{1,2}\s*[.．]\s*\d{1,2})(?:\s+|$)(?P<title>[\u4e00-\u9fffA-Za-z].*)$")
SPACED_ARTICLE_RE = re.compile(r"^(\d+)\s*[.．。]\s*(\d+)\s*[.．。]\s*(\d+)([A-ZＡ-Ｚ]?)$")
SPACED_ARTICLE_PREFIX_RE = re.compile(
    r"^(\d+)\s*[.．。]\s*(\d+)\s*[.．。]\s*(\d+)([A-ZＡ-Ｚ]?)\s+"
)

BODY_START_RE = re.compile(r"^1\s+总|^1\s*[.．]\s*0\s*[.．]\s*1\b|^1\s*[.．]\s*0\s*[.．]\s*1[\u4e00-\u9fff]")
EXPLANATION_START_RE = re.compile(
    r"^(?:四[、.．]?)?条文说明$|^起草说明$|^附[:：]?起草说明|^中华人民共和国国家标准$"
)
CONTENTS_RE = re.compile(r"^目\s*次$|^目录$")

NOISE_PATTERNS = (
    "文档来源于网络",
    "欢迎加入",
    "住房城乡建设部门户网站",
    "中华人民共和国住房和城乡建设部",
    "国家市场监督管理总局",
)
CHAPTER_TITLE_KEYWORDS = (
    "总则",
    "基本规定",
    "建筑",
    "结构",
    "消防",
    "安全",
    "疏散",
    "避难",
    "设备",
    "电气",
    "施工",
    "维护",
    "环境",
    "空间",
    "场地",
    "保护",
    "利用",
    "设施",
    "给水",
    "排水",
    "供暖",
    "通风",
    "空调",
    "燃气",
    "智能化",
)
BAD_CONTENT_PATTERNS = (
    "条(款)",
    "条（款）",
    "本条文说明不具备",
    "本条规定了",
    "下列工程建设标准中的强制性条文",
    "现行工程建设标准中有关规定与本规范",
)


@dataclass(frozen=True)
class TextLine:
    text: str
    page: int


@dataclass
class ParseReport:
    standard_code: str
    source_file: str
    extraction_method: str | None
    total_lines: int = 0
    body_lines: int = 0
    article_candidates: int = 0
    accepted_articles: int = 0
    rejected_candidates: int = 0
    duplicate_articles: int = 0
    start_page: int | None = None
    end_page: int | None = None
    warnings: list[str] = field(default_factory=list)
    rejected_samples: list[dict[str, object]] = field(default_factory=list)

    def reject(self, article_no: str, reason: str, page: int, preview: str) -> None:
        self.rejected_candidates += 1
        if len(self.rejected_samples) < 30:
            self.rejected_samples.append(
                {
                    "article_no": article_no,
                    "reason": reason,
                    "page": page,
                    "preview": preview[:180],
                }
            )


def build_article_id(article_no: str, standard_code: str = settings.STANDARD_CODE) -> str:
    return f"{normalize_standard_code(standard_code)}__{article_no}"


def parse_articles_from_text(
    text: str,
    extraction_method: str | None = None,
    *,
    standard_name: str | None = None,
    standard_code: str | None = None,
    source_file: str | None = None,
    report_path: Path | None = None,
) -> list[Article]:
    """Parse code articles from extracted PDF text.

    The parser intentionally treats front matter, contents pages, abolished-clause
    lists and article explanations as non-authoritative material.
    """
    _name = standard_name or settings.STANDARD_NAME
    _code = standard_code or settings.STANDARD_CODE
    _source = source_file or settings.PDF_PATH.name
    report = ParseReport(
        standard_code=_code,
        source_file=_source,
        extraction_method=extraction_method,
    )

    lines = _lines_with_pages(text)
    report.total_lines = len(lines)
    body_lines = _select_body_lines(lines, report)
    report.body_lines = len(body_lines)

    articles: list[Article] = []
    active: dict[str, object] | None = None
    current_chapter: str | None = None

    def flush() -> None:
        nonlocal active
        if active is None:
            return

        article_no = str(active["article_no"])
        content_lines = list(active["lines"])  # type: ignore[arg-type]
        page_start = int(active["page_start"])
        page_end = int(active["page_end"])
        chapter = active.get("chapter")
        content = _clean_article_content(content_lines)
        reason = _reject_reason(article_no, content)
        if reason:
            report.reject(article_no, reason, page_start, content)
        else:
            articles.append(
                Article(
                    article_id=build_article_id(article_no, standard_code=_code),
                    standard_name=_name,
                    standard_code=_code,
                    article_no=article_no,
                    content=content,
                    page_start=page_start,
                    page_end=page_end,
                    source_file=_source,
                    chapter=str(chapter) if chapter else None,
                    extraction_method=extraction_method,
                    is_mandatory=True,
                )
            )
        active = None

    for line in body_lines:
        text_line = _normalize_pdf_line(line.text)
        if not text_line:
            continue

        chapter = _chapter_title(text_line)
        if chapter:
            current_chapter = chapter
            continue

        section = _section_title(text_line)
        if section:
            current_chapter = f"{current_chapter} / {section}" if current_chapter else section
            continue

        match = ARTICLE_START_RE.match(text_line)
        if match:
            report.article_candidates += 1
            flush()
            article_no = normalize_article_no(match.group("article"))
            rest = _normalize_pdf_line(match.group("rest"))
            active = {
                "article_no": article_no,
                "lines": [rest] if rest else [],
                "page_start": line.page,
                "page_end": line.page,
                "chapter": current_chapter,
            }
            continue

        if active is not None:
            active["page_end"] = line.page
            if _should_keep_content_line(text_line):
                active["lines"].append(text_line)  # type: ignore[index, union-attr]

    flush()
    articles = _dedupe_articles(articles, report)
    report.accepted_articles = len(articles)
    _write_report(report_path, report)
    return articles


def write_articles(
    articles: list[Article],
    articles_path: Path | None = None,
) -> None:
    """Write articles.jsonl, supporting per-standard destinations."""
    target = articles_path or settings.ARTICLES_PATH
    write_jsonl(target, [article.model_dump() for article in articles])


def _lines_with_pages(text: str) -> list[TextLine]:
    lines: list[TextLine] = []
    current_page = 1
    saw_marker = False
    for raw_line in text.splitlines():
        marker = PAGE_MARKER_RE.match(raw_line.strip())
        if marker:
            current_page = int(marker.group(1))
            saw_marker = True
            continue
        line = normalize_line(raw_line)
        if not line:
            continue
        lines.append(TextLine(text=line, page=current_page))

    if not saw_marker:
        lines = [TextLine(text=normalize_line(line), page=1) for line in text.splitlines() if normalize_line(line)]
    return _repair_split_zero_article_numbers(lines)


def _repair_split_zero_article_numbers(lines: list[TextLine]) -> list[TextLine]:
    repaired: list[TextLine] = []
    index = 0
    while index < len(lines):
        current = _normalize_pdf_line(lines[index].text)
        if current in {"o.", "O.", "0."} and index + 1 < len(lines):
            next_line = _normalize_pdf_line(lines[index + 1].text)
            match = re.match(r"^(?P<prefix>\d+)\s*[.．]\s*(?P<tail>\d+[A-ZＡ-Ｚ]?)\s*(?P<rest>.*)$", next_line)
            if match:
                repaired.append(
                    TextLine(
                        text=f"{match.group('prefix')}.0.{match.group('tail')} {match.group('rest')}".strip(),
                        page=lines[index].page,
                    )
                )
                index += 2
                continue
        repaired.append(lines[index])
        index += 1
    return repaired


def _select_body_lines(lines: list[TextLine], report: ParseReport) -> list[TextLine]:
    if not lines:
        report.warnings.append("raw text is empty")
        return []

    start_index = _find_body_start(lines)
    if start_index is None:
        start_index = 0
        report.warnings.append("body start was not detected; parser used full text")

    end_index = _find_body_end(lines, start_index)
    selected = lines[start_index:end_index]
    if selected:
        report.start_page = selected[0].page
        report.end_page = selected[-1].page
    return selected


def _find_body_start(lines: list[TextLine]) -> int | None:
    for index, line in enumerate(lines):
        text = _normalize_pdf_line(line.text)
        if re.match(r"^1\s*[.．]\s*0\s*[.．]\s*1\b|^1\s*[.．]\s*0\s*[.．]\s*1[\u4e00-\u9fff]", text):
            return index

    for index, line in enumerate(lines):
        text = _normalize_pdf_line(line.text)
        if BODY_START_RE.search(text):
            if _looks_like_toc_line(text):
                continue
            if re.match(r"^1\s+总", text):
                return index + 1
            return index
    return None


def _find_body_end(lines: list[TextLine], start_index: int) -> int:
    for index in range(start_index + 1, len(lines)):
        text = _normalize_pdf_line(lines[index].text)
        if EXPLANATION_START_RE.match(text):
            return index
    return len(lines)


def _normalize_pdf_line(line: str) -> str:
    normalized = normalize_line(line)
    normalized = normalized.replace("（", "(").replace("）", ")")
    normalized = re.sub(r"\s+", " ", normalized)
    normalized = SPACED_ARTICLE_PREFIX_RE.sub(
        lambda match: f"{match.group(1)}.{match.group(2)}.{match.group(3)}{match.group(4)} ",
        normalized,
    )
    only_article = SPACED_ARTICLE_RE.match(normalized)
    if only_article:
        return (
            f"{only_article.group(1)}.{only_article.group(2)}."
            f"{only_article.group(3)}{only_article.group(4)}"
        )
    return normalized.strip()


def _chapter_title(line: str) -> str | None:
    if CONTENTS_RE.match(line):
        return None
    match = CHAPTER_RE.match(line)
    if not match:
        return None
    title = _clean_title(match.group("title"))
    if _looks_like_toc_line(title) or len(title) > 24:
        return None
    if re.search(r"[,，;；。:：]", title):
        return None
    if not any(keyword in title for keyword in CHAPTER_TITLE_KEYWORDS):
        return None
    return f"{match.group('num')} {title}"


def _section_title(line: str) -> str | None:
    match = SECTION_RE.match(line)
    if not match:
        return None
    title = _clean_title(match.group("title"))
    if _looks_like_toc_line(title) or len(title) > 28:
        return None
    if re.search(r"[,，;；。:：]", title):
        return None
    if not any(keyword in title for keyword in CHAPTER_TITLE_KEYWORDS):
        return None
    return f"{normalize_article_no(match.group('num'))} {title}"


def _clean_title(title: str) -> str:
    title = re.sub(r"[.·•…\s]+", "", title)
    title = re.sub(r"\(?\d+\)?$", "", title)
    return title.strip()


def _looks_like_toc_line(line: str) -> bool:
    return bool(re.search(r"[.·•…]{3,}", line) or re.search(r"\(\s*\d+\s*\)$", line))


def _should_keep_content_line(line: str) -> bool:
    if PAGE_NUMBER_RE.fullmatch(line):
        return False
    if CONTENTS_RE.match(line) or EXPLANATION_START_RE.match(line):
        return False
    return not any(pattern in line for pattern in NOISE_PATTERNS)


def _clean_article_content(lines: list[str]) -> str:
    cleaned: list[str] = []
    for line in lines:
        line = _normalize_pdf_line(line)
        if _should_keep_content_line(line):
            cleaned.append(line)
    content = "\n".join(cleaned).strip()
    content = re.sub(
        r"\n?\d{1,2}[\u4e00-\u9fff]{2,12}(?:\d{1,2}\.\d{1,2}[\u4e00-\u9fff]{2,12})?$",
        "",
        content,
    )
    return content.strip()


def _reject_reason(article_no: str, content: str) -> str | None:
    compact = content.replace("\n", "")
    if len(compact) < 6:
        return "too_short"
    if any(pattern in compact for pattern in BAD_CONTENT_PATTERNS):
        return "non_normative_material"
    if "第 " in compact[:80] and ("GB " in compact[:120] or "JGJ " in compact[:120]):
        return "abolished_clause_list"
    if "目次" in compact[:120] or "总则" in compact[:40] and "前言" in compact[:160]:
        return "front_matter"
    if not re.match(r"^\d+\.\d+\.\d+[A-Z]?$", article_no):
        return "invalid_article_no"
    return None


def _dedupe_articles(articles: list[Article], report: ParseReport) -> list[Article]:
    seen: dict[str, Article] = {}
    for article in articles:
        existing = seen.get(article.article_id)
        if existing is None:
            seen[article.article_id] = article
            continue

        report.duplicate_articles += 1
        seen[article.article_id] = _prefer_article(existing, article)

    return sorted(
        seen.values(),
        key=lambda article: (_article_sort_key(article.article_no), article.page_start),
    )


def _prefer_article(left: Article, right: Article) -> Article:
    left_score = _article_quality_score(left)
    right_score = _article_quality_score(right)
    if right_score > left_score:
        return right
    return left


def _article_quality_score(article: Article) -> float:
    content = article.content
    score = 0.0
    if not any(pattern in content for pattern in BAD_CONTENT_PATTERNS):
        score += 20.0
    if not content.lstrip().startswith("本条"):
        score += 12.0
    if "应" in content or "不应" in content or "宜" in content:
        score += 8.0
    length = len(content)
    if 12 <= length <= 1200:
        score += 6.0
    if length > 2000:
        score -= 12.0
    return score


def _article_sort_key(article_no: str) -> tuple[int, int, int, str]:
    match = re.match(r"^(\d+)\.(\d+)\.(\d+)([A-Z]?)$", article_no)
    if not match:
        return (999, 999, 999, article_no)
    return (int(match.group(1)), int(match.group(2)), int(match.group(3)), match.group(4))


def _write_report(report_path: Path | None, report: ParseReport) -> None:
    if report_path is None:
        return
    ensure_parent(report_path)
    report_path.write_text(
        json.dumps(report.__dict__, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
