from __future__ import annotations

import re

import chromadb
from chromadb.config import Settings as ChromaSettings

from config import settings
from src.indexing.embeddings import make_embedder
from src.schemas.article import Article
from src.utils.file_utils import read_jsonl


def chroma_metadata(article: Article) -> dict:
    metadata = article.model_dump()
    return {key: value for key, value in metadata.items() if value is not None}


def _deduplicate_articles(articles: list[Article]) -> list[Article]:
    """按 article_id 去重，优先保留规范正文而不是条文说明或目录残片。"""
    seen: dict[str, Article] = {}
    for article in articles:
        aid = article.article_id
        if aid not in seen:
            seen[aid] = article
            continue

        if _article_quality_score(article) > _article_quality_score(seen[aid]):
            seen[aid] = article
    return list(seen.values())


def _article_quality_score(article: Article) -> float:
    content = article.content
    compact = content.replace("\n", "")
    score = 0.0
    if not compact.startswith("本条"):
        score += 12.0
    if not any(pattern in compact for pattern in ("本条规定了", "条文说明", "目次", "条(款)", "条（款）")):
        score += 18.0
    if "应" in compact or "不应" in compact or "宜" in compact:
        score += 8.0
    if 12 <= len(compact) <= 1200:
        score += 6.0
    if len(compact) > 2000:
        score -= 12.0
    if re.match(r"^\d+\.\d+\.\d+[A-Z]?$", article.article_no):
        score += 4.0
    return score


def load_articles() -> list[Article]:
    """从所有 active 规范的 articles.jsonl 加载、去重并合并条文。

    优先从多规范路径加载；如果没有任何 active 标准产出的文件，
    回退到旧的单规范 settings.ARTICLES_PATH（向后兼容）。
    """
    from config.standards_loader import get_all_active

    all_articles: list[Article] = []
    for cfg in get_all_active():
        if cfg.articles_path.exists():
            rows = read_jsonl(cfg.articles_path)
            all_articles.extend([Article.model_validate(row) for row in rows])

    if all_articles:
        deduped = _deduplicate_articles(all_articles)
        skipped = len(all_articles) - len(deduped)
        if skipped:
            print(f"[去重] {len(all_articles)} -> {len(deduped)} 条 (跳过 {skipped} 条重复ID)")
        return deduped

    # 向后兼容：没有 active 标准的文件时，回退到旧单规范路径
    rows = read_jsonl(settings.ARTICLES_PATH)
    if not rows:
        from src.ingestion.pipeline import parse_articles

        articles, _ = parse_articles()
        return articles
    return [Article.model_validate(row) for row in rows]


def build_chroma_index(articles: list[Article] | None = None) -> int:
    settings.ensure_runtime_dirs()
    articles = articles or load_articles()
    # 二次去重（调用方直接传 articles 时也需要保证 ID 唯一）
    articles = _deduplicate_articles(articles)
    if not articles:
        raise RuntimeError("没有解析出条文，请先运行 scripts/02_parse_articles.py。")

    model = make_embedder()
    client = chromadb.PersistentClient(
        path=str(settings.CHROMA_PATH),
        settings=ChromaSettings(anonymized_telemetry=False),
    )
    try:
        client.delete_collection(settings.COLLECTION_NAME)
    except ValueError:
        # Chroma raises ValueError when the collection does not exist yet.
        pass
    collection = client.create_collection(
        settings.COLLECTION_NAME,
        metadata={
            "hnsw:space": "cosine",
            "embedding_backend": settings.EMBEDDING_BACKEND,
            "embedding_model": getattr(model, "name", settings.EMBEDDING_MODEL),
        },
    )

    documents = [article.content for article in articles]
    embeddings = model.encode(documents, normalize_embeddings=True).tolist()
    collection.upsert(
        ids=[article.article_id for article in articles],
        embeddings=embeddings,
        documents=documents,
        metadatas=[chroma_metadata(article) for article in articles],
    )
    return collection.count()
