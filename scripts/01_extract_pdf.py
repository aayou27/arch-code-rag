"""步骤1：从 PDF 提取文字（支持多规范）

用法:
    python scripts/01_extract_pdf.py --all                    # 处理所有 active 规范
    python scripts/01_extract_pdf.py --standard gb55037_2022  # 处理指定规范
    python scripts/01_extract_pdf.py                           # 默认处理所有 active 规范
    python scripts/01_extract_pdf.py --list                    # 列出可用规范
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.ingestion.pipeline import extract_raw_text


def process_one(standard_key: str) -> None:
    from config.standards_loader import get_standard
    cfg = get_standard(standard_key)
    if cfg is None:
        print(f"[!] 未知规范: {standard_key}")
        return

    if not cfg.pdf_path.exists():
        print(f"[!] PDF 找不到: {cfg.pdf_path}")
        return

    text, source = extract_raw_text(refresh=True, standard_key=standard_key)
    print(f"[{cfg.standard_code}] {cfg.standard_name}")
    print(f"  提取方式: {source}  |  总字数: {len(text)}")
    print(f"  已写入: {cfg.raw_text_path}")
    print(f"  预览: {text[:200].replace(chr(10), ' ')}...")
    print()


def main() -> None:
    parser = argparse.ArgumentParser(description="从 PDF 提取文字")
    parser.add_argument("--standard", type=str, default=None, help="指定规范 key")
    parser.add_argument("--all", action="store_true", help="处理所有 active 规范")
    parser.add_argument("--list", action="store_true", help="列出可用规范")
    args = parser.parse_args()

    from config.standards_loader import get_all_active, list_active_keys

    if args.list:
        print("可用规范:")
        for cfg in get_all_active():
            ready = "[v]" if cfg.pdf_path.exists() else "[!] PDF缺失"
            print(f"  {cfg.key}  [{cfg.standard_code}] {cfg.standard_name}  {ready}")
        return

    if args.standard:
        process_one(args.standard)
        return

    # 默认：处理所有 active 规范
    active_keys = list_active_keys()
    if not active_keys:
        print("[!] 没有 active 状态的规范。请检查 config/standards.yaml")
        return

    for key in active_keys:
        process_one(key)


if __name__ == "__main__":
    main()
