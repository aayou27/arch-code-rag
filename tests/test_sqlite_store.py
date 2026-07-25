import shutil
from pathlib import Path
from uuid import uuid4

from src.indexing.sqlite_store import SQLiteArticleStore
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


def test_find_by_article_no() -> None:
    db_path = make_test_db_path()
    try:
        store = SQLiteArticleStore(db_path=db_path)
        store.initialize()
        store.upsert_articles(build_sample_articles())

        rows = store.find_by_article_no("1.0.1")

        assert len(rows) == 1
        assert rows[0].article_no == "1.0.1"
        assert "建筑火灾" in rows[0].content
    finally:
        shutil.rmtree(db_path.parent, ignore_errors=True)


def test_find_by_standard_and_article_normalizes_standard_code() -> None:
    db_path = make_test_db_path()
    try:
        store = SQLiteArticleStore(db_path=db_path)
        store.initialize()
        store.upsert_articles(build_sample_articles())

        article = store.find_by_standard_and_article("GB55037-2022", "1.0.2")

        assert article is not None
        assert article.standard_code == "GB 55037-2022"
        assert article.article_no == "1.0.2"
    finally:
        shutil.rmtree(db_path.parent, ignore_errors=True)


def test_rebuild_removes_stale_articles() -> None:
    db_path = make_test_db_path()
    try:
        store = SQLiteArticleStore(db_path=db_path)
        store.rebuild(build_sample_articles())
        assert store.count() == 2

        store.rebuild(build_sample_articles()[:1])

        assert store.count() == 1
        assert store.find_by_standard_and_article("GB55037-2022", "1.0.2") is None
    finally:
        shutil.rmtree(db_path.parent, ignore_errors=True)


def test_operations_release_database_file() -> None:
    db_path = make_test_db_path()
    store = SQLiteArticleStore(db_path=db_path)
    store.rebuild(build_sample_articles())
    store.find_by_article_no("1.0.1")

    db_path.unlink()

    assert not db_path.exists()
    shutil.rmtree(db_path.parent)
