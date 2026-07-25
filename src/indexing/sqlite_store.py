from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from config import settings
from src.schemas.article import Article
from src.utils.file_utils import read_jsonl
from src.utils.text_utils import normalize_standard_code


class SQLiteArticleStore:
    def __init__(self, db_path: str | Path | None = None) -> None:
        self.db_path = Path(db_path) if db_path else settings.SQLITE_PATH

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def initialize(self) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS articles (
                    article_id TEXT PRIMARY KEY,
                    standard_name TEXT NOT NULL,
                    standard_code TEXT NOT NULL,
                    article_no TEXT NOT NULL,
                    content TEXT NOT NULL,
                    source_file TEXT NOT NULL,
                    page_start INTEGER NOT NULL,
                    page_end INTEGER NOT NULL,
                    chapter TEXT,
                    extraction_method TEXT,
                    is_mandatory INTEGER,
                    topic TEXT
                )
                """
            )
            self._ensure_optional_columns(connection)
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_articles_article_no ON articles(article_no)"
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_articles_standard_code ON articles(standard_code)"
            )

    @staticmethod
    def _ensure_optional_columns(connection: sqlite3.Connection) -> None:
        existing = {
            row["name"]
            for row in connection.execute("PRAGMA table_info(articles)").fetchall()
        }
        optional_columns = {
            "chapter": "TEXT",
            "extraction_method": "TEXT",
            "is_mandatory": "INTEGER",
            "topic": "TEXT",
        }
        for column, ddl in optional_columns.items():
            if column not in existing:
                connection.execute(f"ALTER TABLE articles ADD COLUMN {column} {ddl}")

    def clear(self) -> None:
        self.initialize()
        with self._connect() as connection:
            connection.execute("DELETE FROM articles")

    def upsert_articles(self, articles: list[Article]) -> None:
        if not articles:
            return

        self.initialize()
        with self._connect() as connection:
            connection.executemany(
                """
                INSERT OR REPLACE INTO articles (
                    article_id,
                    standard_name,
                    standard_code,
                    article_no,
                    content,
                    source_file,
                    page_start,
                    page_end,
                    chapter,
                    extraction_method,
                    is_mandatory,
                    topic
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        article.article_id,
                        article.standard_name,
                        article.standard_code,
                        article.article_no,
                        article.content,
                        article.source_file,
                        article.page_start,
                        article.page_end,
                        article.chapter,
                        article.extraction_method,
                        None if article.is_mandatory is None else int(article.is_mandatory),
                        article.topic,
                    )
                    for article in articles
                ],
            )

    def count(self) -> int:
        self.initialize()
        with self._connect() as connection:
            row = connection.execute("SELECT COUNT(*) AS total FROM articles").fetchone()
        return int(row["total"]) if row else 0

    def find_by_article_no(self, article_no: str) -> list[Article]:
        self.initialize()
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT * FROM articles
                WHERE article_no = ?
                ORDER BY standard_code, article_no
                """,
                (article_no,),
            ).fetchall()
        return [Article.model_validate(dict(row)) for row in rows]

    def find_by_standard_and_article(self, standard_code: str, article_no: str) -> Article | None:
        normalized_query = normalize_standard_code(standard_code)
        candidates = self.find_by_article_no(article_no)
        for article in candidates:
            if normalize_standard_code(article.standard_code) == normalized_query:
                return article
        return None

    def build_from_articles_file(self, articles_path: str | Path | None = None) -> int:
        path = Path(articles_path) if articles_path else settings.ARTICLES_PATH
        rows = read_jsonl(path)
        articles = [Article.model_validate(row) for row in rows]
        self.upsert_articles(articles)
        return len(articles)

    def rebuild(self, articles: list[Article]) -> int:
        self.clear()
        self.upsert_articles(articles)
        return self.count()

    @classmethod
    def from_articles_file(
        cls,
        db_path: str | Path | None = None,
        articles_path: str | Path | None = None,
    ) -> "SQLiteArticleStore":
        store = cls(db_path=db_path)
        store.build_from_articles_file(articles_path=articles_path)
        return store

    @classmethod
    def from_all_standards(
        cls,
        db_path: str | Path | None = None,
    ) -> "SQLiteArticleStore":
        """从所有 active 规范合并导入 SQLite（多规范场景入口）"""
        from config.standards_loader import get_all_active

        store = cls(db_path=db_path)
        articles: list[Article] = []
        for cfg in get_all_active():
            if cfg.articles_path.exists():
                rows = read_jsonl(cfg.articles_path)
                articles.extend([Article.model_validate(row) for row in rows])
        if articles:
            store.rebuild(articles)
        else:
            # 回退到旧单规范路径
            rows = read_jsonl(settings.ARTICLES_PATH)
            store.rebuild([Article.model_validate(row) for row in rows])
        return store
