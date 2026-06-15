from __future__ import annotations

import hashlib
import re
from pathlib import Path

import pypdfium2 as pdfium
from rapidocr_onnxruntime import RapidOCR

from config import settings
from src.utils.file_utils import write_text
from src.utils.text_utils import normalize_line


def extract_text_with_ocr(
    pdf_path: Path = settings.PDF_PATH,
    *,
    min_confidence: float = settings.DEFAULT_OCR_CONFIDENCE,
    render_scale: float = settings.DEFAULT_RENDER_SCALE,
) -> str:
    settings.PAGES_DIR.mkdir(parents=True, exist_ok=True)
    ocr = RapidOCR()
    pdf = pdfium.PdfDocument(str(pdf_path))
    page_dir = _page_cache_dir(pdf_path)
    page_dir.mkdir(parents=True, exist_ok=True)

    all_pages: list[str] = []
    for page_index in range(len(pdf)):
        page_no = page_index + 1
        page_path = page_dir / f"page_{page_no:03d}.png"
        text_path = page_dir / f"page_{page_no:03d}.txt"
        if not page_path.exists():
            page = pdf[page_index]
            image = page.render(scale=render_scale).to_pil()
            image.save(page_path)

        if text_path.exists():
            page_text = text_path.read_text(encoding="utf-8")
        else:
            result, _ = ocr(str(page_path))
            lines: list[str] = []
            for item in result or []:
                text = normalize_line(item[1])
                score = float(item[2])
                if text and score >= min_confidence:
                    lines.append(text)
            page_text = "\n".join(lines)
            write_text(text_path, page_text)
        all_pages.append(f"[[PAGE:{page_no}]]\n" + page_text)

    return "\n".join(all_pages)


def _page_cache_dir(pdf_path: Path) -> Path:
    """Use a PDF-specific render cache so OCR pages never bleed across standards."""
    resolved = pdf_path.resolve()
    stat = resolved.stat()
    digest = hashlib.sha1(
        f"{resolved}:{stat.st_size}:{stat.st_mtime_ns}".encode("utf-8")
    ).hexdigest()[:10]
    safe_stem = re.sub(r"[^0-9A-Za-z._-]+", "_", resolved.stem).strip("._-") or "pdf"
    return settings.PAGES_DIR / f"{safe_stem}-{digest}"
