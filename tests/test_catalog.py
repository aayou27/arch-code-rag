from __future__ import annotations

import sqlite3

from config import settings
from src import catalog


def test_catalog_marks_indexed_standard_not_in_config(monkeypatch, tmp_path) -> None:
    db_path = tmp_path / "articles.db"
    with sqlite3.connect(db_path) as connection:
        connection.execute("CREATE TABLE articles (standard_code TEXT NOT NULL)")
        connection.executemany(
            "INSERT INTO articles (standard_code) VALUES (?)",
            [("GB TEST-1",), ("GB TEST-1",)],
        )

    monkeypatch.setattr(settings, "SQLITE_PATH", db_path)
    monkeypatch.setattr(catalog, "get_all_active", lambda: [])

    result = catalog.get_standard_catalog()

    assert result == [
        {
            "key": None,
            "standard_code": "GB TEST-1",
            "standard_name": "未在当前配置中登记",
            "category": "历史索引",
            "configured": False,
            "indexed": True,
            "article_count": 2,
        }
    ]
