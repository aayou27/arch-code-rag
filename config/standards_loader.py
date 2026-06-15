"""
规范配置加载器 —— 多规范支持的单一数据源。

从 config/standards.yaml 读取所有规范配置，封装为 StandardConfig 对象。
其他模块通过此模块获取规范信息，不再依赖 settings.py 中的单一全局变量。

使用方式:
    from config.standards_loader import get_all_active, get_standard

    for cfg in get_all_active():
        print(cfg.standard_code, cfg.pdf_path)
"""

from __future__ import annotations

import functools
from dataclasses import dataclass, field
from pathlib import Path

import yaml

# 自行计算项目根目录，避免与 settings.py 循环引用
_PROJECT_ROOT = Path(__file__).resolve().parents[1]


# ---------------------------------------------------------------------------
# 数据模型
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class StandardConfig:
    """单本规范的完整配置信息"""

    key: str                     # YAML 中的键名，如 "gb55037_2022"
    standard_code: str           # 规范编号，如 "GB 55037-2022"
    standard_name: str           # 规范全称，如 "《建筑防火通用规范》"
    file_name: str               # PDF 文件名，如 "standards/GB 55037-2022 建筑防火通用规范.pdf"
    status: str = "active"       # active / inactive
    category: str = ""           # 分类，如 "消防"、"结构"
    notes: str = ""              # 备注

    # ---- 自动计算的路径（基于 PROJECT_ROOT） ----
    pdf_path: Path = field(init=False)
    raw_text_path: Path = field(init=False)
    articles_path: Path = field(init=False)
    parse_report_path: Path = field(init=False)

    def __post_init__(self) -> None:
        # 允许 __post_init__ 修改 frozen dataclass 的属性
        object.__setattr__(self, "pdf_path", _PROJECT_ROOT / self.file_name)
        object.__setattr__(
            self,
            "raw_text_path",
            _PROJECT_ROOT / "data" / "interim" / self.key / "raw.txt",
        )
        object.__setattr__(
            self,
            "articles_path",
            _PROJECT_ROOT / "data" / "processed" / self.key / "articles.jsonl",
        )
        object.__setattr__(
            self,
            "parse_report_path",
            _PROJECT_ROOT / "reports" / "ingestion" / f"{self.key}_parse_report.json",
        )

    @property
    def is_active(self) -> bool:
        return self.status == "active"


# ---------------------------------------------------------------------------
# 内部：YAML 加载与缓存
# ---------------------------------------------------------------------------

_STANDARDS_CONFIG: dict[str, StandardConfig] | None = None


def _load_config() -> dict[str, StandardConfig]:
    """从 YAML 文件加载并缓存所有规范配置（内部函数）"""
    global _STANDARDS_CONFIG
    if _STANDARDS_CONFIG is not None:
        return _STANDARDS_CONFIG

    yaml_path = _PROJECT_ROOT / "config" / "standards.yaml"
    if not yaml_path.exists():
        raise FileNotFoundError(f"规范配置文件不存在: {yaml_path}")

    with open(yaml_path, "r", encoding="utf-8") as f:
        raw = yaml.safe_load(f)

    standards_dict: dict[str, StandardConfig] = {}
    raw_standards = raw.get("standards", {}) if isinstance(raw, dict) else {}

    for key, entry in raw_standards.items():
        if not isinstance(entry, dict):
            continue
        standards_dict[key] = StandardConfig(
            key=key,
            standard_code=entry.get("standard_code", key),
            standard_name=entry.get("standard_name", ""),
            file_name=entry.get("file_name", ""),
            status=entry.get("status", "active"),
            category=entry.get("category", ""),
            notes=entry.get("notes", ""),
        )

    _STANDARDS_CONFIG = standards_dict
    return standards_dict


def _reload() -> None:
    """强制重新加载配置（调试用）"""
    global _STANDARDS_CONFIG
    _STANDARDS_CONFIG = None


# ---------------------------------------------------------------------------
# 公开 API
# ---------------------------------------------------------------------------

def get_all_standards() -> dict[str, StandardConfig]:
    """返回所有规范的配置字典 {key: StandardConfig}（含 inactive）"""
    return dict(_load_config())


def get_all_active() -> list[StandardConfig]:
    """返回所有 status=active 的规范配置列表"""
    return [cfg for cfg in _load_config().values() if cfg.is_active]


def get_standard(key: str) -> StandardConfig | None:
    """根据 key 获取单个规范的配置，不存在时返回 None"""
    return _load_config().get(key)


def get_standard_by_code(code: str) -> StandardConfig | None:
    """根据规范编号（standard_code）查找配置"""
    for cfg in _load_config().values():
        if cfg.standard_code == code:
            return cfg
    return None


def list_standard_keys() -> list[str]:
    """返回所有配置 key 的列表"""
    return list(_load_config().keys())


def list_active_keys() -> list[str]:
    """返回所有 active 规范的 key 列表"""
    return [cfg.key for cfg in get_all_active()]


def list_active_codes() -> list[str]:
    """返回所有 active 规范的规范编号列表（供 WebUI 下拉框使用）"""
    return [cfg.standard_code for cfg in get_all_active()]


def list_categories() -> list[str]:
    """返回所有不重复的规范分类"""
    return sorted({cfg.category for cfg in _load_config().values() if cfg.category})


def get_active_count() -> int:
    """活跃规范数量"""
    return len(get_all_active())


def get_total_count() -> int:
    """总规范数量（含 inactive）"""
    return len(_load_config())


# ---------------------------------------------------------------------------
# 便捷函数：保证路径目录存在
# ---------------------------------------------------------------------------

def ensure_standard_dirs(cfg: StandardConfig) -> None:
    """为某本规范创建所需的运行时目录"""
    cfg.raw_text_path.parent.mkdir(parents=True, exist_ok=True)
    cfg.articles_path.parent.mkdir(parents=True, exist_ok=True)
    cfg.parse_report_path.parent.mkdir(parents=True, exist_ok=True)


def ensure_all_standard_dirs() -> None:
    """为所有 active 规范创建运行时目录"""
    for cfg in get_all_active():
        ensure_standard_dirs(cfg)
