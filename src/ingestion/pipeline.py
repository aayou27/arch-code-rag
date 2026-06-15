from __future__ import annotations

from config import settings
from src.ingestion.article_parser import parse_articles_from_text, write_articles
from src.ingestion.pdf_extractor import read_or_extract_raw_text
from src.schemas.article import Article
from src.utils.file_utils import write_text


# ---------------------------------------------------------------------------
# 单规范处理（保留向后兼容）
# ---------------------------------------------------------------------------

def extract_raw_text(
    refresh: bool = False,
    standard_key: str | None = None,
) -> tuple[str, str]:
    """从 PDF 提取文字。

    Args:
        refresh: 强制重新提取
        standard_key: 规范键名。为 None 时使用旧全局路径（向后兼容）。
    """
    settings.ensure_runtime_dirs()
    text, source = read_or_extract_raw_text(refresh=refresh, standard_key=standard_key)

    # 写入对应的 raw.txt
    if standard_key is not None:
        from config.standards_loader import get_standard
        cfg = get_standard(standard_key)
        if cfg:
            write_text(cfg.raw_text_path, text)
    else:
        write_text(settings.RAW_TEXT_PATH, text)

    return text, source


def parse_articles(
    refresh_text: bool = False,
    standard_key: str | None = None,
) -> tuple[list[Article], str]:
    """解析条文。

    Args:
        refresh_text: 强制重新提取文字
        standard_key: 规范键名
    """
    text, source = extract_raw_text(refresh=refresh_text, standard_key=standard_key)

    if standard_key is not None:
        from config.standards_loader import get_standard
        cfg = get_standard(standard_key)
        if cfg is None:
            raise ValueError(f"未知规范: {standard_key}")
        articles = parse_articles_from_text(
            text,
            extraction_method=source,
            standard_name=cfg.standard_name,
            standard_code=cfg.standard_code,
            source_file=cfg.file_name,
            report_path=cfg.parse_report_path,
        )
        write_articles(articles, articles_path=cfg.articles_path)
    else:
        articles = parse_articles_from_text(
            text,
            extraction_method=source,
            report_path=settings.REPORTS_DIR / "ingestion" / "default_parse_report.json",
        )
        write_articles(articles)

    return articles, source


def run_ingestion_pipeline(
    refresh_text: bool = False,
    standard_key: str | None = None,
) -> dict:
    """运行单规范的完整摄入管线。

    Returns:
        {"text_source": ..., "articles": N, "raw_text_path": ..., "articles_path": ...}
    """
    articles, source = parse_articles(refresh_text=refresh_text, standard_key=standard_key)

    if standard_key is not None:
        from config.standards_loader import get_standard
        cfg = get_standard(standard_key)
        return {
            "standard_key": standard_key,
            "standard_code": cfg.standard_code if cfg else "",
            "text_source": source,
            "articles": len(articles),
            "raw_text_path": str(cfg.raw_text_path) if cfg else "",
            "articles_path": str(cfg.articles_path) if cfg else "",
            "parse_report_path": str(cfg.parse_report_path) if cfg else "",
        }

    return {
        "text_source": source,
        "articles": len(articles),
        "raw_text_path": str(settings.RAW_TEXT_PATH),
        "articles_path": str(settings.ARTICLES_PATH),
        "parse_report_path": str(settings.REPORTS_DIR / "ingestion" / "default_parse_report.json"),
    }


# ---------------------------------------------------------------------------
# 多规范批量处理
# ---------------------------------------------------------------------------

def ingest_all_standards(refresh_text: bool = False) -> list[dict]:
    """遍历所有 active 规范并执行完整摄入管线。

    Returns:
        每个规范的摄入结果列表
    """
    from config.standards_loader import get_all_active

    active = get_all_active()
    if not active:
        print("[!] 没有 active 状态的规范，请检查 config/standards.yaml")
        return []

    results: list[dict] = []
    for i, cfg in enumerate(active, 1):
        print(f"[{i}/{len(active)}] 正在处理: {cfg.standard_code} — {cfg.standard_name}")
        try:
            result = run_ingestion_pipeline(
                refresh_text=refresh_text,
                standard_key=cfg.key,
            )
            print(f"    [v] 解析条文: {result['articles']} 条")
            results.append(result)
        except FileNotFoundError as e:
            print(f"    [!] PDF 文件不存在: {e}")
            results.append({"standard_key": cfg.key, "error": str(e)})
        except Exception as e:
            print(f"    [!] 处理失败: {e}")
            results.append({"standard_key": cfg.key, "error": str(e)})

    total = sum(r.get("articles", 0) for r in results)
    print(f"\n总计: {total} 条条文，{len(results)} 本规范")
    return results
