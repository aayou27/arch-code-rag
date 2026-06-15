from __future__ import annotations

from pathlib import Path

import pdfplumber

from config import settings
from src.ingestion.ocr_engine import extract_text_with_ocr
from src.utils.file_utils import write_text


def extract_text_with_pdfplumber(pdf_path: Path = settings.PDF_PATH) -> str:
    with pdfplumber.open(str(pdf_path)) as pdf:
        pages: list[str] = []
        for page_index, page in enumerate(pdf.pages, start=1):
            pages.append(f"[[PAGE:{page_index}]]\n{page.extract_text() or ''}")
        return "\n".join(pages)


def extract_text_from_pdf(
    pdf_path: Path = settings.PDF_PATH,
    *,
    force_ocr: bool = False,
    min_direct_text_chars: int = settings.MIN_DIRECT_TEXT_CHARS,
    min_confidence: float = settings.DEFAULT_OCR_CONFIDENCE,
    render_scale: float = settings.DEFAULT_RENDER_SCALE,
) -> tuple[str, str]:
    direct_text = "" if force_ocr else extract_text_with_pdfplumber(pdf_path)
    if _meaningful_text_length(direct_text) >= min_direct_text_chars:
        return direct_text, "pdfplumber"

    ocr_text = extract_text_with_ocr(
        pdf_path,
        min_confidence=min_confidence,
        render_scale=render_scale,
    )
    return ocr_text, "ocr"


def _meaningful_text_length(text: str) -> int:
    total = 0
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("[[PAGE:"):
            continue
        total += len(stripped)
    return total


def read_or_extract_raw_text(
    refresh: bool = False,
    standard_key: str | None = None,
) -> tuple[str, str]:
    """从 PDF 提取文字，支持多规范。

    Args:
        refresh: 为 True 时强制重新提取，忽略缓存
        standard_key: 规范键名（如 "gb55037_2022"）。
                      为 None 时回退到旧的单规范全局路径。

    Returns:
        (提取的文字, 来源标识)
    """
    # 多规范路径
    if standard_key is not None:
        from config.standards_loader import get_standard, ensure_standard_dirs

        cfg = get_standard(standard_key)
        if cfg is None:
            raise ValueError(f"未知规范: {standard_key}")
        ensure_standard_dirs(cfg)

        raw_path = cfg.raw_text_path
        pdf_path = cfg.pdf_path

        if raw_path.exists() and not refresh:
            text = raw_path.read_text(encoding="utf-8")
            if _meaningful_text_length(text) >= settings.MIN_DIRECT_TEXT_CHARS:
                return text, "raw.txt"

        text, source = extract_text_from_pdf(pdf_path)
        write_text(raw_path, text)
        return text, source

    # 向后兼容：旧的单规范全局路径
    if settings.RAW_TEXT_PATH.exists() and not refresh:
        text = settings.RAW_TEXT_PATH.read_text(encoding="utf-8")
        if _meaningful_text_length(text) >= settings.MIN_DIRECT_TEXT_CHARS:
            return text, "raw.txt"

    text, source = extract_text_from_pdf(settings.PDF_PATH)
    write_text(settings.RAW_TEXT_PATH, text)
    return text, source
