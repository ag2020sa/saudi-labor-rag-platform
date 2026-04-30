from __future__ import annotations

from functools import lru_cache

from backend.app.core.settings import settings
from backend.app.services.keyword_retriever import KeywordRetriever
from backend.app.services.llm_gateway import LLMGateway
from backend.app.services.pipeline import RAGPipeline
from backend.app.storage.audit_db import AuditDB
from backend.app.storage.qdrant_store import QdrantStore


@lru_cache
def get_store() -> QdrantStore:
    return QdrantStore(
        settings.source_pack_path,
        qdrant_url=settings.qdrant_url,
        local_path=settings.qdrant_local_path,
        collection_name=settings.qdrant_collection_name,
    )


@lru_cache
def get_audit_db() -> AuditDB:
    return AuditDB(settings.audit_db_path)


@lru_cache
def get_pipeline() -> RAGPipeline:
    return RAGPipeline(
        retriever=KeywordRetriever(get_store()),
        llm_gateway=LLMGateway(
            settings.default_provider,
            ollama_base_url=settings.ollama_base_url,
            ollama_model=settings.ollama_model,
        ),
        audit_db=get_audit_db(),
    )


def close_runtime_resources() -> None:
    if get_store.cache_info().currsize:
        store = get_store()
        store.client.close()
        get_store.cache_clear()
    get_pipeline.cache_clear()
