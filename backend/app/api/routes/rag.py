from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request

from backend.app.api.dependencies import get_audit_db, get_pipeline
from backend.app.core.settings import settings
from backend.app.models.schemas import QueryRequest, QueryResponse
from backend.app.observability.tracing import new_audit_event_id
from backend.app.security.auth import (
    REQUIRED_QUERY_PERMISSION,
    apply_access_policy_context,
    apply_auth_context,
    resolve_auth_context,
    resolve_token_verifier,
)
from backend.app.security.pii_redaction import redact_pii
from backend.app.security.policy import load_access_policy
from backend.app.services.pipeline import RAGPipeline
from backend.app.storage.audit_db import AuditDB


router = APIRouter(prefix="/api/rag", tags=["rag"])


@router.post("/query", response_model=QueryResponse)
def query_rag(
    http_request: Request,
    request: QueryRequest,
    pipeline: RAGPipeline = Depends(get_pipeline),
    audit_db: AuditDB = Depends(get_audit_db),
) -> QueryResponse:
    redacted_query = redact_pii(request.query)
    auth_context = resolve_auth_context(
        headers={key.lower(): value for key, value in http_request.headers.items()},
        fallback_request=request,
        token_verifier=resolve_token_verifier(
            mode=settings.auth_verifier_mode,
            secret=settings.auth_jwt_secret,
            issuer=settings.auth_jwt_issuer,
            audience=settings.auth_jwt_audience,
            jwks_url=settings.auth_jwks_url,
        ),
    )
    if auth_context.auth_error and auth_context.token_present:
        audit_db.log_event(
            audit_event_id=new_audit_event_id(),
            query_text=redacted_query,
            provider=pipeline.llm_gateway.provider,
            status="denied",
            latency_ms=0,
            retrieved_chunks=[],
            metadata={
                "auth_source": auth_context.auth_source,
                "auth_token_present": auth_context.token_present,
                "auth_claims_subject": auth_context.claims_subject,
                "actor_user_id": auth_context.user_id,
                "actor_tenant_id": auth_context.tenant_id,
                "actor_project_id": auth_context.project_id,
                "actor_roles": list(auth_context.roles),
                "source_scope": request.source_scope,
                "access_decision": "denied",
                "access_reason": auth_context.auth_error,
                "response_snapshot": {
                    "status": "denied",
                    "answer": None,
                    "answer_brief": None,
                    "answer_detail": None,
                    "answer_mode": None,
                    "citations": [],
                    "provider": pipeline.llm_gateway.provider,
                    "fallback_used": None,
                    "provider_error": auth_context.auth_error,
                    "redacted_query": redacted_query,
                },
            },
        )
        raise HTTPException(
            status_code=401,
            detail=f"invalid_bearer_token:{auth_context.auth_error}",
        )
    if not auth_context.is_authorized:
        audit_db.log_event(
            audit_event_id=new_audit_event_id(),
            query_text=redacted_query,
            provider=pipeline.llm_gateway.provider,
            status="denied",
            latency_ms=0,
            retrieved_chunks=[],
            metadata={
                "auth_source": auth_context.auth_source,
                "auth_token_present": auth_context.token_present,
                "auth_claims_subject": auth_context.claims_subject,
                "actor_user_id": auth_context.user_id,
                "actor_tenant_id": auth_context.tenant_id,
                "actor_project_id": auth_context.project_id,
                "actor_roles": list(auth_context.roles),
                "source_scope": request.source_scope,
                "access_decision": "denied",
                "access_reason": f"missing_required_permission:{REQUIRED_QUERY_PERMISSION}",
                "response_snapshot": {
                    "status": "denied",
                    "answer": None,
                    "answer_brief": None,
                    "answer_detail": None,
                    "answer_mode": None,
                    "citations": [],
                    "provider": pipeline.llm_gateway.provider,
                    "fallback_used": None,
                    "provider_error": f"missing_required_permission:{REQUIRED_QUERY_PERMISSION}",
                    "redacted_query": redacted_query,
                },
            },
        )
        raise HTTPException(
            status_code=403,
            detail=f"missing_required_permission:{REQUIRED_QUERY_PERMISSION}",
        )

    policy_engine = load_access_policy(str(settings.access_policy_path))
    policy_decision = policy_engine.evaluate(
        auth_context=auth_context,
        source_scope=request.source_scope,
    )
    if not policy_decision.allowed:
        audit_db.log_event(
            audit_event_id=new_audit_event_id(),
            query_text=redacted_query,
            provider=pipeline.llm_gateway.provider,
            status="denied",
            latency_ms=0,
            retrieved_chunks=[],
            metadata={
                "auth_source": auth_context.auth_source,
                "auth_token_present": auth_context.token_present,
                "auth_claims_subject": auth_context.claims_subject,
                "actor_user_id": auth_context.user_id,
                "actor_tenant_id": auth_context.tenant_id,
                "actor_project_id": auth_context.project_id,
                "actor_roles": list(auth_context.roles),
                "source_scope": request.source_scope,
                "access_decision": "denied",
                "access_reason": policy_decision.reason,
                "response_snapshot": {
                    "status": "denied",
                    "answer": None,
                    "answer_brief": None,
                    "answer_detail": None,
                    "answer_mode": None,
                    "citations": [],
                    "provider": pipeline.llm_gateway.provider,
                    "fallback_used": None,
                    "provider_error": policy_decision.reason,
                    "redacted_query": redacted_query,
                },
            },
        )
        raise HTTPException(
            status_code=403,
            detail=f"source_scope_access_denied:{policy_decision.reason}",
        )

    effective_request = apply_auth_context(request, auth_context)
    effective_auth = apply_access_policy_context(
        auth_context,
        source_scope=request.source_scope,
        rule_id=policy_decision.rule_id,
    )
    return pipeline.query(effective_request, auth_context=effective_auth)
