from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import json
import os


ROOT_DIR = Path(__file__).resolve().parents[3]


@dataclass(frozen=True)
class Settings:
    app_name: str
    app_version: str
    source_pack_path: Path
    audit_db_path: Path
    qdrant_local_path: Path
    qdrant_url: str
    qdrant_collection_name: str
    default_provider: str
    ollama_base_url: str
    ollama_model: str
    auth_verifier_mode: str
    auth_claims_mode: str
    auth_jwt_secret: str | None
    auth_jwt_issuer: str | None
    auth_jwt_audience: str | None
    auth_jwks_url: str | None
    access_policy_path: Path
    access_policy_versions_dir: Path
    provider_matrix_path: Path
    tool_catalog_path: Path
    celery_broker_url: str
    celery_result_backend: str
    celery_task_always_eager: bool


def _load_default_provider(path: Path) -> str:
    payload = json.loads(path.read_text(encoding="utf-8"))
    return payload.get("defaults", {}).get("demo_provider", "mock")


def _resolve_path(raw: str | None, default: Path) -> Path:
    if not raw:
        return default
    path = Path(raw)
    return path if path.is_absolute() else ROOT_DIR / path


def get_settings() -> Settings:
    provider_matrix_path = ROOT_DIR / "config" / "provider_matrix.json"
    default_provider = os.getenv("RAG_DEMO_PROVIDER")
    if not default_provider and provider_matrix_path.exists():
        default_provider = _load_default_provider(provider_matrix_path)

    auth_verifier_mode = os.getenv("AUTH_VERIFIER_MODE") or os.getenv(
        "AUTH_CLAIMS_MODE",
        "jwt_payload_unverified",
    )

    return Settings(
        app_name="Secure Arabic Enterprise RAG Platform",
        app_version="0.1.0",
        source_pack_path=ROOT_DIR / "samples" / "saudi_labor_law" / "source_pack.json",
        audit_db_path=ROOT_DIR / "backend" / "data" / "audit.db",
        qdrant_local_path=Path(
            os.getenv(
                "QDRANT_LOCAL_PATH",
                str(ROOT_DIR / "backend" / "data" / "qdrant"),
            )
        ),
        qdrant_url=os.getenv("QDRANT_URL", "http://127.0.0.1:6333"),
        qdrant_collection_name=os.getenv("QDRANT_COLLECTION", "saudi_labor_demo"),
        default_provider=default_provider or "mock",
        ollama_base_url=os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434"),
        ollama_model=os.getenv("OLLAMA_MODEL", "qwen2.5:7b-instruct"),
        auth_verifier_mode=auth_verifier_mode,
        auth_claims_mode=os.getenv("AUTH_CLAIMS_MODE", auth_verifier_mode),
        auth_jwt_secret=os.getenv("AUTH_JWT_SECRET"),
        auth_jwt_issuer=os.getenv("AUTH_JWT_ISSUER"),
        auth_jwt_audience=os.getenv("AUTH_JWT_AUDIENCE"),
        auth_jwks_url=os.getenv("AUTH_JWKS_URL"),
        access_policy_path=_resolve_path(
            os.getenv("ACCESS_POLICY_PATH"),
            ROOT_DIR / "config" / "access_policy.json",
        ),
        access_policy_versions_dir=_resolve_path(
            os.getenv("ACCESS_POLICY_VERSIONS_DIR"),
            ROOT_DIR / "backend" / "data" / "access_policy_versions",
        ),
        provider_matrix_path=provider_matrix_path,
        tool_catalog_path=ROOT_DIR / "config" / "tool_catalog.json",
        celery_broker_url=os.getenv("CELERY_BROKER_URL", "redis://127.0.0.1:6379/0"),
        celery_result_backend=os.getenv("CELERY_RESULT_BACKEND", "redis://127.0.0.1:6379/1"),
        celery_task_always_eager=os.getenv("CELERY_TASK_ALWAYS_EAGER", "false").lower()
        in {"1", "true", "yes"},
    )


settings = get_settings()
