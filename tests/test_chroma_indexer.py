from src.indexing.chroma_indexer import _deduplicate_articles
from src.schemas.article import Article


def build_article(content: str) -> Article:
    return Article(
        article_id="GB55038-2025__7.2.7",
        standard_name="《住宅项目规范》",
        standard_code="GB 55038-2025",
        article_no="7.2.7",
        content=content,
        page_start=1,
        page_end=1,
        source_file="test.pdf",
    )


def test_deduplicate_prefers_normative_text_over_long_explanation() -> None:
    normative = build_article("厨房设置排烟道时，应采取防止支管回流和竖井泄漏的措施。")
    explanation = build_article(
        "本条规定了厨房竖向通风道的基本要求。目前，厨房中排油烟机的排气方式主要有两种。"
    )

    articles = _deduplicate_articles([explanation, normative])

    assert len(articles) == 1
    assert articles[0].content == normative.content
