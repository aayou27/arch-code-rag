from __future__ import annotations

import re

from src.indexing.sqlite_store import SQLiteArticleStore
from src.schemas.article import Article
from src.utils.text_utils import normalize_article_no

ARTICLE_NO_PATTERN = re.compile(r"第?\s*(\d+(?:\s*[.．]\s*\d+){1,4}\s*[A-Za-zＡ-Ｚa-zａ-ｚ]?)\s*条?")
# 匹配常见国内规范编号：GB / GB/T / JGJ / CJJ / CECS / DB 等
# 支持格式: "GB 55037-2022", "JGJ 16-2008", "GB/T 50314", "CECS 200"
STANDARD_PATTERN = re.compile(
    r"([A-Z]{2,}(?:/[Tt])?\s*\d+(?:-\d+)?)",
    re.IGNORECASE,
)


def extract_exact_query_parts(query: str) -> tuple[str | None, str | None]:
    article_match = ARTICLE_NO_PATTERN.search(query)
    article_no = normalize_article_no(article_match.group(1)) if article_match else None

    standard_match = STANDARD_PATTERN.search(query)
    standard_code = standard_match.group(1).strip() if standard_match else None
    return standard_code, article_no


def is_exact_lookup_query(query: str) -> bool:
    standard_code, article_no = extract_exact_query_parts(query)
    if not article_no:
        return False

    compact = re.sub(r"\s+", "", query)
    normalized_article = normalize_article_no(article_no)
    if compact in {
        normalized_article,
        f"第{normalized_article}条",
    }:
        return True

    if standard_code:
        return True

    exact_intents = ("是什么", "原文", "内容", "查询", "查找", "怎么规定", "如何规定")
    has_exact_intent = any(intent in compact for intent in exact_intents)
    if compact.startswith("第") and has_exact_intent:
        return True
    return "第" in compact and "条" in compact and has_exact_intent


class ExactLookupService:
    def __init__(self, store: SQLiteArticleStore | None = None) -> None:
        self.store = store or SQLiteArticleStore()

    def lookup(self, query: str) -> list[Article]:
        standard_code, article_no = extract_exact_query_parts(query)
        if not article_no:
            return []

        if standard_code:
            article = self.store.find_by_standard_and_article(standard_code, article_no)
            return [article] if article else []

        return self.store.find_by_article_no(article_no)
