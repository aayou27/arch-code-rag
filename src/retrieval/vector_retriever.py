from __future__ import annotations

import chromadb
from chromadb.config import Settings as ChromaSettings

from config import settings
from src.indexing.embeddings import make_embedder
from src.schemas.result import RetrievalResult


class VectorRetriever:
    def __init__(self) -> None:
        self.embedding_model = make_embedder(settings.EMBEDDING_BACKEND)
        self.client = chromadb.PersistentClient(
            path=str(settings.CHROMA_PATH),
            settings=ChromaSettings(anonymized_telemetry=False),
        )
        self.collection = self.client.get_collection(settings.COLLECTION_NAME)
        indexed_model = (self.collection.metadata or {}).get("embedding_model")
        current_model = getattr(self.embedding_model, "name", settings.EMBEDDING_MODEL)
        if indexed_model and indexed_model != current_model:
            raise RuntimeError(
                "Chroma 索引的嵌入版本与当前配置不一致: "
                f"index={indexed_model}, runtime={current_model}。请重新运行索引构建。"
            )

    def search(
        self,
        query: str,
        top_k: int = settings.DEFAULT_TOP_K,
        standard_code: str | None = None,
    ) -> list[RetrievalResult]:
        qvec = self.embedding_model.encode(query, normalize_embeddings=True).tolist()

        # 按规范过滤（跨规范检索时不过滤）
        where_filter: dict | None = None
        if standard_code is not None:
            where_filter = {"standard_code": standard_code}

        result = self.collection.query(
            query_embeddings=[qvec],
            n_results=top_k,
            include=["documents", "metadatas", "distances"],
            where=where_filter,
        )

        hits: list[RetrievalResult] = []
        for index, doc in enumerate(result["documents"][0]):
            metadata = dict(result["metadatas"][0][index] or {})
            distance = float(result["distances"][0][index])
            score = 1.0 - distance
            metadata["_retrieval_scores"] = {"vector": score}
            hits.append(
                RetrievalResult(
                    article_id=metadata.get("article_id", result["ids"][0][index]),
                    score=score,
                    content=doc,
                    metadata=metadata,
                    source_type="vector",
                )
            )
        return hits
