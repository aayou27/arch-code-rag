from __future__ import annotations

from fastapi import FastAPI

from api.routes import router

app = FastAPI(title="ArchCode-RAG API", version="0.1.0")
app.include_router(router)

