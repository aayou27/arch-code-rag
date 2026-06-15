"""一键运行完整管线：提取文字 → 解析条文 → 构建索引（支持多规范）

用法:
    python scripts/05_run_pipeline.py --all                   # 处理+索引所有 active 规范
    python scripts/05_run_pipeline.py --standard gb55037_2022  # 只处理指定规范
    python scripts/05_run_pipeline.py                          # 默认处理所有 active
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.indexing.chroma_indexer import build_chroma_index
from src.indexing.sqlite_store import SQLiteArticleStore
from src.ingestion.pipeline import run_ingestion_pipeline


def run_one(standard_key: str) -> int:
    """处理 + 索引单本规范，返回条文数"""
    result = run_ingestion_pipeline(refresh_text=True, standard_key=standard_key)
    n = result["articles"]
    print(f"  条文解析: {n} 条")
    return n


def main() -> None:
    parser = argparse.ArgumentParser(description="一键运行完整 RAG 管线")
    parser.add_argument("--standard", type=str, default=None, help="指定规范 key")
    parser.add_argument("--all", action="store_true", help="处理所有 active 规范")
    parser.add_argument("--list", action="store_true", help="列出可用规范")
    args = parser.parse_args()

    from config.standards_loader import get_all_active, list_active_keys

    if args.list:
        print("可用规范:")
        for cfg in get_all_active():
            has_pdf = "[v]" if cfg.pdf_path.exists() else "[!]"
            has_articles = "[v]" if cfg.articles_path.exists() else "[!]"
            print(f"  {cfg.key}  [{cfg.standard_code}] PDF:{has_pdf} 条文:{has_articles}")
        return

    active_keys = list_active_keys()
    if not active_keys:
        print("[!] 没有 active 规范的配置。")
        return

    # 确定处理范围
    if args.standard:
        keys = [args.standard]
    else:
        keys = active_keys

    # ---- 阶段 1: 提取 + 解析 ----
    print("=" * 60)
    print("阶段1: PDF提取 + 条文解析")
    print("=" * 60)
    all_article_count = 0
    for key in keys:
        from config.standards_loader import get_standard
        cfg = get_standard(key)
        if cfg is None:
            print(f"[!] 未知规范: {key}")
            continue
        print(f"\n处理: [{cfg.standard_code}] {cfg.standard_name}")
        try:
            n = run_one(key)
            all_article_count += n
        except FileNotFoundError as e:
            print(f"  [!] PDF 不存在: {e}")
        except Exception as e:
            print(f"  [!] 失败: {e}")

    if all_article_count == 0:
        print("\n[!] 没有解析出任何条文，流程终止。")
        return

    # ---- 阶段 2: 构建索引 ----
    print("\n" + "=" * 60)
    print("阶段2: 构建索引")
    print("=" * 60)

    from src.indexing.chroma_indexer import load_articles
    articles = load_articles()
    print(f"合并加载: {len(articles)} 条条文")

    # SQLite
    sqlite_store = SQLiteArticleStore.from_all_standards()
    print(f"SQLite: {sqlite_store.count()} 条")

    # Chroma
    count = build_chroma_index(articles)
    print(f"Chroma: {count} 条")
    print("\n[v] 全流程完成！")


if __name__ == "__main__":
    main()
