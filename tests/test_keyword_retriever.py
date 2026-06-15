from src.indexing.bm25_indexer import BM25Indexer, tokenize
from src.retrieval.keyword_retriever import KeywordRetriever
from src.schemas.article import Article


def build_sample_articles() -> list[Article]:
    return [
        Article(
            article_id="GB55037-2022__1.0.1",
            standard_name="《建筑防火通用规范》",
            standard_code="GB 55037-2022",
            article_no="1.0.1",
            content="为预防建筑火灾、减少火灾危害,保障人身和财产安全,制定本规范。",
            page_start=1,
            page_end=1,
            source_file="standards/GB 55037-2022 建筑防火通用规范.pdf",
        ),
        Article(
            article_id="GB55036-2022__1.0.2",
            standard_name="《消防设施通用规范》",
            standard_code="GB 55036-2022",
            article_no="1.0.2",
            content="建设工程中消防设施的设计、施工、验收、使用和维护必须执行本规范。",
            page_start=1,
            page_end=1,
            source_file="standards/GB 55036-2022 消防设施通用规范.pdf",
        ),
        Article(
            article_id="GB55038-2025__2.1.2",
            standard_name="《住宅项目规范》",
            standard_code="GB 55038-2025",
            article_no="2.1.2",
            content="住宅项目应包括一栋或多栋住宅建筑。住宅项目较大时,应以城镇道路划分形成若干居住街坊。",
            page_start=1,
            page_end=1,
            source_file="standards/GB55038-2025住宅项目规范(含条文说明).pdf",
        ),
    ]


def test_tokenize_returns_non_empty_terms() -> None:
    tokens = tokenize("建筑火灾 财产安全")
    assert tokens
    assert "火灾" in tokens or "建筑火灾" in tokens


def test_keyword_retriever_prioritizes_matching_article() -> None:
    retriever = KeywordRetriever(indexer=BM25Indexer(build_sample_articles()))

    results = retriever.search("建筑火灾 财产安全", top_k=3)

    assert results
    assert results[0].metadata["article_no"] == "1.0.1"
    assert results[0].source_type == "keyword"
