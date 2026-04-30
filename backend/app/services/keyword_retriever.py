from __future__ import annotations

from backend.app.storage.qdrant_store import QdrantStore


class KeywordRetriever:
    def __init__(self, store: QdrantStore) -> None:
        self.store = store

    def retrieve(self, query: str, limit: int = 3) -> list[dict[str, object]]:
        return self.store.search(query=query, limit=limit)

