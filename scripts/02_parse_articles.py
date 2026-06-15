"""步骤2：将规范全文解析为条文列表（支持多规范）

用法:
    python scripts/02_parse_articles.py --all
    python scripts/02_parse_articles.py --standard gb55037_2022
    python scripts/02_parse_articles.py                     # 默认处理所有 active
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.ingestion.pipeline import parse_articles


def process_one(standard_key: str) -> None:
    from config.standards_loader import get_standard
    cfg = get_standard(standard_key)
    if cfg is None:
        print(f"[!] 未知规范: {standard_key}")
        return

    articles, source = parse_articles(standard_key=standard_key)
    print(f"[{cfg.standard_code}] {cfg.standard_name}")
    print(f"  文本来源: {source}  |  条文数: {len(articles)}")
    print(f"  已写入: {cfg.articles_path}")
    for article in articles[:3]:
        preview = article.content.replace("\n", " ")[:100]
        print(f"  【{article.article_no}】{preview}...")
    if len(articles) > 3:
        print(f"  ... 共 {len(articles)} 条")
    print()


def main() -> None:
    parser = argparse.ArgumentParser(description="解析规范条文")
    parser.add_argument("--standard", type=str, default=None, help="指定规范 key")
    parser.add_argument("--all", action="store_true", help="处理所有 active 规范")
    parser.add_argument("--list", action="store_true", help="列出可用规范")
    args = parser.parse_args()

    from config.standards_loader import get_all_active, list_active_keys

    if args.list:
        print("可用规范:")
        for cfg in get_all_active():
            print(f"  {cfg.key}  [{cfg.standard_code}] {cfg.standard_name}")
        return

    if args.standard:
        process_one(args.standard)
        return

    active_keys = list_active_keys()
    if not active_keys:
        print("[!] 没有 active 规范的条文可解析。")
        return

    for key in active_keys:
        process_one(key)


if __name__ == "__main__":
    main()
