from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.app.api.dependencies import close_runtime_resources
from backend.app.api.routes.admin import router as admin_router
from backend.app.api.routes.health import router as health_router
from backend.app.api.routes.rag import router as rag_router
from backend.app.api.routes.sources import router as sources_router
from backend.app.core.settings import settings


@asynccontextmanager
async def lifespan(_: FastAPI):
    try:
        yield
    finally:
        close_runtime_resources()


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(health_router)
app.include_router(admin_router)
app.include_router(sources_router)
app.include_router(rag_router)
