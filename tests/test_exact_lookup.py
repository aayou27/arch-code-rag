import shutil
from pathlib import Path
from uuid import uuid4

from src.indexing.sqlite_store import SQLiteArticleStore
from src.retrieval.exact_lookup import ExactLookupService, extract_exact_query_parts, is_exact_lookup_query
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
            article_id="GB55037-2022__1.0.2",
            standard_name="《建筑防火通用规范》",
            standard_code="GB 55037-2022",
            article_no="1.0.2",
            content="新建、改建和扩建建筑在规划、设计、施工、使用和维护中的防火必须执行本规范。",
            page_start=1,
            page_end=1,
            source_file="standards/GB 55037-2022 建筑防火通用规范.pdf",
        ),
    ]


def make_test_db_path() -> Path:
    base_dir = Path("tests/.tmp") / uuid4().hex
    base_dir.mkdir(parents=True, exist_ok=True)
    return base_dir / "articles.db"


def test_extract_exact_query_parts_supports_multiple_forms() -> None:
    standard_code, article_no = extract_exact_query_parts("GB 55037-2022 第1.0.1条是什么")
    assert standard_code == "GB 55037-2022"
    assert article_no == "1.0.1"

    standard_code2, article_no2 = extract_exact_query_parts("第1.0.2条")
    assert standard_code2 is None
    assert article_no2 == "1.0.2"

    standard_code3, article_no3 = extract_exact_query_parts("1.0.1")
    assert standard_code3 is None
    assert article_no3 == "1.0.1"


def test_exact_lookup_intent_is_not_triggered_by_contextual_clause_reference() -> None:
    assert is_exact_lookup_query("GB 55037-2022 第1.0.1条是什么") is True
    assert is_exact_lookup_query("依据本规范相关条文，建筑防火目的是什么") is False
    assert is_exact_lookup_query("GB 55037-2022 第9.5.4条是什么") is True


def test_exact_lookup_with_standard_code() -> None:
    db_path = make_test_db_path()
    try:
        store = SQLiteArticleStore(db_path=db_path)
        store.initialize()
        store.upsert_articles(build_sample_articles())
        service = ExactLookupService(store=store)

        rows = service.lookup("GB55037-2022 第1.0.1条是什么")

        assert len(rows) == 1
        assert rows[0].article_no == "1.0.1"
    finally:
        shutil.rmtree(db_path.parent, ignore_errors=True)


def test_exact_lookup_without_standard_code() -> None:
    db_path = make_test_db_path()
    try:
        store = SQLiteArticleStore(db_path=db_path)
        store.initialize()
        store.upsert_articles(build_sample_articles())
        service = ExactLookupService(store=store)

        rows = service.lookup("第1.0.2条")

        assert len(rows) == 1
        assert rows[0].article_no == "1.0.2"
    finally:
        shutil.rmtree(db_path.parent, ignore_errors=True)
