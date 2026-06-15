from __future__ import annotations

from rank_bm25 import BM25Okapi

from config import settings
from src.schemas.article import Article
from src.utils.file_utils import read_jsonl


def tokenize(text: str) -> list[str]:
    import jieba

    return [token.strip() for token in jieba.lcut(text) if token.strip()]


class BM25Indexer:
    def __init__(self, articles: list[Article]) -> None:
        self.articles = articles
        self.corpus_tokens = [tokenize(self._build_document(article)) for article in articles]
        self.bm25 = BM25Okapi(self.corpus_tokens) if self.corpus_tokens else None

    @staticmethod
    def _build_document(article: Article) -> str:
        return f"{article.standard_name} {article.standard_code} {article.article_no} {article.content}"

    def search(self, query: str, top_k: int = 5) -> list[tuple[Article, float]]:
        if not self.bm25 or not self.articles:
            return []

        query_tokens = tokenize(query)
        if not query_tokens:
            return []

        scores = self.bm25.get_scores(query_tokens)
        ranked = sorted(
            enumerate(scores),
            key=lambda item: item[1],
            reverse=True,
        )

        results: list[tuple[Article, float]] = []
        for index, score in ranked[:top_k]:
            if score <= 0:
                continue
            results.append((self.articles[index], float(score)))
        return results

    @classmethod
    def from_articles_file(cls, articles_path=None) -> "BM25Indexer":
        path = articles_path or settings.ARTICLES_PATH
        rows = read_jsonl(path)
        articles = [Article.model_validate(row) for row in rows]
        return cls(articles)

    @classmethod
    def from_all_standards(cls) -> "BM25Indexer":
        """从所有 active 规范合并构建 BM25 索引（多规范场景入口）"""
        from config.standards_loader import get_all_active

        all_articles: list[Article] = []
        for cfg in get_all_active():
            if cfg.articles_path.exists():
                rows = read_jsonl(cfg.articles_path)
                all_articles.extend([Article.model_validate(row) for row in rows])

        if not all_articles:
            # 回退到旧单规范路径
            return cls.from_articles_file()

        return cls(all_articles)

