from __future__ import annotations

import re
import unicodedata

PAGE_NUMBER_RE = re.compile(r"^[·•.:\-\s—]*\d+[·•.:\-\s—]*$")
ARTICLE_NO_RE = re.compile(
    r"(?m)^\s*(\d+\s*[.．]\s*\d+\s*[.．]\s*\d+\s*[A-ZＡ-Ｚ]?)\s*(?=$|[\u4e00-\u9fff])"
)


def normalize_line(line: str) -> str:
    return unicodedata.normalize("NFKC", line).strip()


def normalize_article_no(value: str) -> str:
    return re.sub(r"\s+", "", normalize_line(value).replace("．", ".").replace("。", "."))


def normalize_standard_code(value: str) -> str:
    return re.sub(r"\s+", "", normalize_line(value)).upper()


def clean_text_for_split(text: str) -> str:
    lines: list[str] = []
    for raw_line in text.splitlines():
        line = normalize_line(raw_line)
        if not line or PAGE_NUMBER_RE.fullmatch(line):
            continue
        lines.append(line)
    return "\n".join(lines)
