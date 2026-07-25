from __future__ import annotations

import os
import logging
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[1]
logger = logging.getLogger(__name__)
load_dotenv(PROJECT_ROOT / ".env")


def project_path(value: str | Path) -> Path:
    path = Path(value)
    return path if path.is_absolute() else PROJECT_ROOT / path


# ---- 路径 ----
# 注意：PDF_PATH / RAW_TEXT_PATH / ARTICLES_PATH / STANDARD_CODE / STANDARD_NAME
# 现在优先从 config/standards.yaml 读取（通过 standards_loader）。
# 此处保留作为 fallback，仅在未配置任何 active 规范时生效。
_data_dir = os.getenv("DATA_DIR", "data")
DATA_DIR = project_path(_data_dir)
INTERIM_DIR = DATA_DIR / "interim"
PROCESSED_DIR = DATA_DIR / "processed"
REPORTS_DIR = project_path(os.getenv("REPORTS_DIR", "reports"))
STORAGE_DIR = project_path(os.getenv("STORAGE_DIR", "storage"))
PAGES_DIR = STORAGE_DIR / "pages"
CHROMA_PATH = STORAGE_DIR / "chroma"
SQLITE_DIR = STORAGE_DIR / "sqlite"
SQLITE_PATH = project_path(os.getenv("SQLITE_PATH", str(SQLITE_DIR / "articles.db")))

COLLECTION_NAME = os.getenv("COLLECTION_NAME", "arch_codes")

# ---- 单规范 fallback（仅在没有配置任何 active 标准时使用） ----
_fallback_pdf = os.getenv("PDF_PATH", "standards/GB 55037-2022 建筑防火通用规范.pdf")
_fallback_raw = os.getenv("RAW_TEXT_PATH", "raw.txt")
_fallback_code = os.getenv("STANDARD_CODE", "GB 55037-2022")
_fallback_name = os.getenv("STANDARD_NAME", "《建筑防火通用规范》")

PDF_PATH = project_path(_fallback_pdf)
RAW_TEXT_PATH = project_path(_fallback_raw)
ARTICLES_PATH = PROCESSED_DIR / "articles.jsonl"
STANDARD_CODE = _fallback_code
STANDARD_NAME = _fallback_name

EMBEDDING_BACKEND = os.getenv("EMBEDDING_BACKEND", "hash")
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "BAAI/bge-small-zh-v1.5")
HASH_EMBEDDING_DIM = int(os.getenv("HASH_EMBEDDING_DIM", "2048"))

DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "")
DEEPSEEK_BASE_URL = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
DEEPSEEK_MODEL = os.getenv("DEEPSEEK_MODEL", "deepseek-chat")
LLM_ENABLED = os.getenv("LLM_ENABLED", "auto").strip().lower()

MIN_DIRECT_TEXT_CHARS = int(os.getenv("MIN_DIRECT_TEXT_CHARS", "100"))
DEFAULT_OCR_CONFIDENCE = float(os.getenv("DEFAULT_OCR_CONFIDENCE", "0.45"))
DEFAULT_RENDER_SCALE = float(os.getenv("DEFAULT_RENDER_SCALE", "2.0"))
DEFAULT_TOP_K = int(os.getenv("TOP_K", "3"))


def llm_available() -> bool:
    if LLM_ENABLED in {"0", "false", "no", "off"}:
        return False
    return bool(DEEPSEEK_API_KEY)


def ensure_runtime_dirs() -> None:
    for path in [INTERIM_DIR, PROCESSED_DIR, REPORTS_DIR, PAGES_DIR, CHROMA_PATH, SQLITE_DIR]:
        path.mkdir(parents=True, exist_ok=True)
    # 为所有活跃规范创建中间文件目录
    try:
        from config.standards_loader import ensure_all_standard_dirs
        ensure_all_standard_dirs()
    except (FileNotFoundError, ValueError, TypeError) as exc:
        logger.warning("无法创建规范运行目录: %s", exc)
