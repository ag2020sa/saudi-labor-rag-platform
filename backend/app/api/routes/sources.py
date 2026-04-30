from __future__ import annotations

from fastapi import APIRouter, Depends

from backend.app.api.dependencies import get_store
from backend.app.models.schemas import SourceStatusResponse
from backend.app.storage.qdrant_store import QdrantStore


router = APIRouter(prefix="/api/sources", tags=["sources"])


@router.get("/saudi-labor/status", response_model=SourceStatusResponse)
def saudi_labor_status(store: QdrantStore = Depends(get_store)) -> SourceStatusResponse:
    status = store.source_status()
    return SourceStatusResponse(
        domain="saudi_labor_law",
        source_pack_ready=True,
        document_count=int(status["document_count"]),
        chunk_count=int(status["chunk_count"]),
        indexed=bool(status["indexed"]),
        notes=[
            "Sample source pack loaded successfully.",
            f"Qdrant runtime mode: {status['runtime_mode']}.",
            f"Collection: {status['collection_name']}.",
        ],
    )
