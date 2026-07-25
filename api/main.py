from __future__ import annotations

from fastapi import FastAPI

from api.routes import router

app = FastAPI(
    title="ArchCode RAG API",
    version="0.2.0",
    description="建筑规范条文检索与带引用回答接口",
)
app.include_router(router)
