from __future__ import annotations

import sqlite3
from typing import Any

from config import settings
from config.standards_loader import get_all_active


def get_standard_catalog() -> list[dict[str, Any]]:
    """Return the union of configured standards and locally indexed standards."""
    configured = {cfg.standard_code: cfg for cfg in get_all_active()}
    indexed = _indexed_standard_counts()
    codes = sorted(set(configured) | set(indexed))

    catalog: list[dict[str, Any]] = []
    for code in codes:
        cfg = configured.get(code)
        catalog.append(
            {
                "key": cfg.key if cfg else None,
                "standard_code": code,
                "standard_name": cfg.standard_name if cfg else "未在当前配置中登记",
                "category": cfg.category if cfg else "历史索引",
                "configured": cfg is not None,
                "indexed": code in indexed,
                "article_count": indexed.get(code, 0),
            }
        )
    return catalog


def _indexed_standard_counts() -> dict[str, int]:
    if not settings.SQLITE_PATH.exists():
        return {}

    try:
        with sqlite3.connect(settings.SQLITE_PATH) as connection:
            rows = connection.execute(
                "SELECT standard_code, COUNT(*) FROM articles GROUP BY standard_code"
            ).fetchall()
    except sqlite3.Error:
        return {}
    return {str(code): int(count) for code, count in rows}
