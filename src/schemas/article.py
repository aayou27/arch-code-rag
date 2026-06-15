from __future__ import annotations

from pydantic import BaseModel, Field


class Article(BaseModel):
    article_id: str = Field(..., description="全局唯一条文 ID")
    standard_name: str = Field(..., description="规范名称")
    standard_code: str = Field(..., description="规范编号")
    article_no: str = Field(..., description="条文号")
    content: str = Field(..., description="条文正文")
    page_start: int = Field(default=1, ge=1, description="起始页")
    page_end: int = Field(default=1, ge=1, description="结束页")
    source_file: str = Field(..., description="来源文件")
    chapter: str | None = Field(default=None, description="章节标题")
    extraction_method: str | None = Field(default=None, description="文本抽取方式")
    is_mandatory: bool | None = Field(default=None, description="是否强制性条文")
    topic: str | None = Field(default=None, description="主题类别")

