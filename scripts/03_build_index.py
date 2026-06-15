"""步骤3：构建向量索引和 SQLite 数据库（支持多规范）

用法:
    python scripts/03_build_index.py                          # 从所有 active 规范构建
    python scripts/03_build_index.py --standard gb55037_2022  # 只构建指定规范
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from config import settings
from src.indexing.chroma_indexer import build_chroma_index, load_articles
from src.indexing.sqlite_store import SQLiteArticleStore


def main() -> None:
    parser = argparse.ArgumentParser(description="构建向量索引和 SQLite")
    parser.add_argument("--standard", type=str, default=None, help="只索引指定规范 key")
    args = parser.parse_args()

    settings.ensure_runtime_dirs()

    if args.standard:
        # 只加载指定规范的文章
        from config.standards_loader import get_standard
        from src.utils.file_utils import read_jsonl
        from src.schemas.article import Article

        cfg = get_standard(args.standard)
        if cfg is None:
            print(f"[!] 未知规范: {args.standard}")
            return
        if not cfg.articles_path.exists():
            print(f"[!] 条文文件不存在: {cfg.articles_path}，请先运行 scripts/02_parse_articles.py")
            return

        rows = read_jsonl(cfg.articles_path)
        articles = [Article.model_validate(row) for row in rows]
        mode_str = f"单规范 [{cfg.standard_code}]"
    else:
        articles = load_articles()
        mode_str = "全部活跃规范"

    if not articles:
        print("[!] 没有可用的条文，请先运行 scripts/02_parse_articles.py")
        return

    # SQLite 入库
    sqlite_store = SQLiteArticleStore()
    sqlite_store.rebuild(articles)
    print(f"SQLite 入库: {sqlite_store.count()} 条 → {settings.SQLITE_PATH}")

    # Chroma 向量入库
    print(f"向量后端: {settings.EMBEDDING_BACKEND}")
    if settings.EMBEDDING_BACKEND.lower() in {"sentence-transformers", "sentence_transformers", "st"}:
        print(f"向量模型: {settings.EMBEDDING_MODEL}")
    print(f"正在为 {mode_str} 构建索引 ({len(articles)} 条)...")

    count = build_chroma_index(articles)
    print(f"[OK] 入库完成，共 {count} 条")


if __name__ == "__main__":
    main()
