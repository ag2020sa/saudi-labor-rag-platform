from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import JSONResponse

from backend.app.api.dependencies import get_audit_db
from backend.app.core.settings import settings
from backend.app.models.schemas import (
    AccessPolicyApplyRequest,
    AccessPolicyApplyResponse,
    AccessPolicyDiffResponse,
    AccessPolicyEvaluateRequest,
    AccessPolicyEvaluateResponse,
    AccessPolicyRollbackRequest,
    AccessPolicyRollbackResponse,
    AccessPolicySummaryResponse,
    AccessPolicyVersionListResponse,
    AccessPolicyVersionSummary,
    AnswerSnapshot,
    AuditEventDetail,
    AuditExportBundleResponse,
    AuditEventListResponse,
    AuditEventSummary,
    BackgroundJobCatalogItem,
    BackgroundJobCatalogResponse,
    BackgroundJobRunRequest,
    BackgroundJobRunResponse,
    BackgroundJobStatusResponse,
    ObservabilitySummaryResponse,
    QueryRequest,
)
from backend.app.security.auth import AuthContext, resolve_auth_context, resolve_token_verifier
from backend.app.security.policy import AccessPolicyEngine, clear_access_policy_cache, load_access_policy
from backend.app.security.policy_store import AccessPolicyStore
from backend.app.observability.tracing import new_audit_event_id
from backend.app.storage.audit_db import AuditDB
from backend.app.tasks.celery_app import celery_app
from backend.app.tasks.jobs import JOB_TASKS


router = APIRouter(prefix="/api/admin", tags=["admin"])

AUDIT_READ_PERMISSION = "audit:read"
POLICY_READ_PERMISSION = "policy:read"
POLICY_WRITE_PERMISSION = "policy:write"

JOB_CATALOG = {
    "fetch_raw_sources": "Fetch official raw Arabic source snapshots.",
    "extract_raw_sources": "Extract topic-focused Arabic text from raw snapshots.",
    "build_source_pack": "Rebuild the chunked source pack from registry and extracted text.",
    "eval_rag_demo": "Run the lightweight RAG evaluation smoke test.",
    "refresh_source_pack": "Fetch, extract, and rebuild the source pack in one workflow.",
}


def _resolve_admin_auth(
    request: Request,
    *,
    required_permission: str,
) -> tuple[str | None, tuple[str, ...]]:
    auth_context = resolve_auth_context(
        headers={key.lower(): value for key, value in request.headers.items()},
        fallback_request=QueryRequest(
            query="audit",
            tenant_id="",
            user_id="",
            roles=[],
            permissions=[],
            project_id="",
            source_scope="admin",
        ),
        token_verifier=resolve_token_verifier(
            mode=settings.auth_verifier_mode,
            secret=settings.auth_jwt_secret,
            issuer=settings.auth_jwt_issuer,
            audience=settings.auth_jwt_audience,
            jwks_url=settings.auth_jwks_url,
        ),
    )

    if auth_context.auth_error and auth_context.token_present:
        raise HTTPException(
            status_code=401,
            detail=f"invalid_bearer_token:{auth_context.auth_error}",
        )
    if required_permission not in auth_context.permissions:
        raise HTTPException(
            status_code=403,
            detail=f"missing_required_permission:{required_permission}",
        )
    return auth_context.user_id or None, auth_context.roles


def _to_summary(item: dict[str, object]) -> AuditEventSummary:
    metadata = item.get("metadata", {})
    metadata_dict = metadata if isinstance(metadata, dict) else {}
    return AuditEventSummary(
        audit_event_id=str(item["audit_event_id"]),
        query_text=str(item["query_text"]),
        provider=str(item["provider"]),
        status=str(item["status"]),
        latency_ms=int(item["latency_ms"]),
        actor_user_id=str(metadata_dict.get("actor_user_id")) if metadata_dict.get("actor_user_id") else None,
        actor_tenant_id=str(metadata_dict.get("actor_tenant_id")) if metadata_dict.get("actor_tenant_id") else None,
        actor_project_id=str(metadata_dict.get("actor_project_id")) if metadata_dict.get("actor_project_id") else None,
        source_scope=str(metadata_dict.get("source_scope")) if metadata_dict.get("source_scope") else None,
        access_decision=str(metadata_dict.get("access_decision")) if metadata_dict.get("access_decision") else None,
        access_reason=str(metadata_dict.get("access_reason")) if metadata_dict.get("access_reason") else None,
    )


def _build_answer_snapshot(item: dict[str, object]) -> AnswerSnapshot:
    metadata = item.get("metadata", {})
    metadata_dict = metadata if isinstance(metadata, dict) else {}
    snapshot = metadata_dict.get("response_snapshot", {})
    snapshot_dict = snapshot if isinstance(snapshot, dict) else {}
    return AnswerSnapshot(
        status=str(snapshot_dict.get("status") or item["status"]),
        answer=str(snapshot_dict["answer"]) if snapshot_dict.get("answer") is not None else None,
        answer_brief=(
            str(snapshot_dict["answer_brief"])
            if snapshot_dict.get("answer_brief") is not None
            else None
        ),
        answer_detail=(
            str(snapshot_dict["answer_detail"])
            if snapshot_dict.get("answer_detail") is not None
            else None
        ),
        answer_mode=(
            str(snapshot_dict["answer_mode"])
            if snapshot_dict.get("answer_mode") is not None
            else None
        ),
        citations=[
            item if isinstance(item, dict) else {}
            for item in snapshot_dict.get("citations", [])
        ],
        provider=str(snapshot_dict["provider"]) if snapshot_dict.get("provider") is not None else str(item["provider"]),
        fallback_used=(
            bool(snapshot_dict["fallback_used"])
            if snapshot_dict.get("fallback_used") is not None
            else None
        ),
        provider_error=(
            str(snapshot_dict["provider_error"])
            if snapshot_dict.get("provider_error") is not None
            else None
        ),
        redacted_query=(
            str(snapshot_dict["redacted_query"])
            if snapshot_dict.get("redacted_query") is not None
            else str(item["query_text"])
        ),
    )


@router.get("/audit/events", response_model=AuditEventListResponse)
def list_audit_events(
    request: Request,
    limit: int = Query(default=20, ge=1, le=100),
    status: str | None = Query(default=None),
    access_decision: str | None = Query(default=None),
    source_scope: str | None = Query(default=None),
    actor_user_id: str | None = Query(default=None),
    query_text: str | None = Query(default=None),
    audit_db: AuditDB = Depends(get_audit_db),
) -> AuditEventListResponse:
    _resolve_admin_auth(request, required_permission=AUDIT_READ_PERMISSION)
    events = audit_db.fetch_recent_events(
        limit=limit,
        status=status,
        access_decision=access_decision,
        source_scope=source_scope,
        actor_user_id=actor_user_id,
        query_text=query_text,
    )
    return AuditEventListResponse(
        events=[_to_summary(item) for item in events],
        total=len(events),
    )


@router.get("/audit/events/{audit_event_id}", response_model=AuditEventDetail)
def get_audit_event(
    audit_event_id: str,
    request: Request,
    audit_db: AuditDB = Depends(get_audit_db),
) -> AuditEventDetail:
    _resolve_admin_auth(request, required_permission=AUDIT_READ_PERMISSION)
    item = audit_db.fetch_event(audit_event_id)
    if item is None:
        raise HTTPException(status_code=404, detail="audit_event_not_found")

    summary = _to_summary(item)
    return AuditEventDetail(
        **summary.model_dump(),
        retrieved_chunks=list(item.get("retrieved_chunks", [])),
        metadata=dict(item.get("metadata", {})),
    )


@router.get("/audit/events/{audit_event_id}/export", response_model=AuditExportBundleResponse)
def export_audit_event_bundle(
    audit_event_id: str,
    request: Request,
    audit_db: AuditDB = Depends(get_audit_db),
) -> JSONResponse:
    _resolve_admin_auth(request, required_permission=AUDIT_READ_PERMISSION)
    item = audit_db.fetch_event(audit_event_id)
    if item is None:
        raise HTTPException(status_code=404, detail="audit_event_not_found")

    summary = _to_summary(item)
    detail = AuditEventDetail(
        **summary.model_dump(),
        retrieved_chunks=list(item.get("retrieved_chunks", [])),
        metadata=dict(item.get("metadata", {})),
    )
    bundle = AuditExportBundleResponse(
        bundle_version="1.0",
        exported_at=datetime.now(timezone.utc).isoformat(),
        audit_event=detail,
        answer_snapshot=_build_answer_snapshot(item),
        retrieval_snapshot={
            "retrieved_chunks": list(item.get("retrieved_chunks", [])),
            "retrieval_metadata": dict(item.get("metadata", {})),
        },
    )
    return JSONResponse(
        content=bundle.model_dump(mode="json"),
        headers={
            "Content-Disposition": (
                f'attachment; filename="audit-export-{audit_event_id}.json"'
            )
        },
    )


@router.get("/observability/summary", response_model=ObservabilitySummaryResponse)
def get_observability_summary(
    request: Request,
    audit_db: AuditDB = Depends(get_audit_db),
) -> ObservabilitySummaryResponse:
    _resolve_admin_auth(request, required_permission=AUDIT_READ_PERMISSION)
    return ObservabilitySummaryResponse(**audit_db.fetch_observability_summary())


@router.get("/jobs/catalog", response_model=BackgroundJobCatalogResponse)
def get_background_job_catalog(request: Request) -> BackgroundJobCatalogResponse:
    _resolve_admin_auth(request, required_permission=POLICY_READ_PERMISSION)
    jobs = [
        BackgroundJobCatalogItem(job_name=job_name, description=description)
        for job_name, description in JOB_CATALOG.items()
    ]
    return BackgroundJobCatalogResponse(jobs=jobs, total=len(jobs))


@router.post("/jobs/run", response_model=BackgroundJobRunResponse)
def run_background_job(
    payload: BackgroundJobRunRequest,
    request: Request,
    audit_db: AuditDB = Depends(get_audit_db),
) -> BackgroundJobRunResponse:
    actor_user_id, roles = _resolve_admin_auth(
        request,
        required_permission=POLICY_WRITE_PERMISSION,
    )
    task = JOB_TASKS.get(payload.job_name)
    if task is None:
        raise HTTPException(status_code=404, detail="background_job_not_found")

    options = dict(payload.options)
    result = task.apply_async(kwargs=options)
    audit_db.log_event(
        audit_event_id=new_audit_event_id(),
        query_text=f"job_run:{payload.job_name}",
        provider="celery",
        status="job_submitted",
        latency_ms=0,
        retrieved_chunks=[],
        metadata={
            "actor_user_id": actor_user_id,
            "actor_roles": list(roles),
            "access_decision": "allowed",
            "access_reason": "background_job_submitted",
            "job_id": result.id,
            "job_name": payload.job_name,
            "job_options": options,
        },
    )
    return BackgroundJobRunResponse(
        job_id=str(result.id),
        job_name=payload.job_name,
        status=str(result.status),
        submitted=True,
    )


@router.get("/jobs/{job_id}", response_model=BackgroundJobStatusResponse)
def get_background_job_status(
    job_id: str,
    request: Request,
    job_name: str | None = Query(default=None),
) -> BackgroundJobStatusResponse:
    _resolve_admin_auth(request, required_permission=POLICY_READ_PERMISSION)
    result = celery_app.AsyncResult(job_id)
    error = None
    payload: object | None = None
    if result.failed():
        error = str(result.result)
    elif result.ready():
        payload = result.result

    return BackgroundJobStatusResponse(
        job_id=job_id,
        job_name=job_name,
        status=str(result.status),
        ready=bool(result.ready()),
        successful=bool(result.successful()) if result.ready() else None,
        result=payload,
        error=error,
    )


def _policy_engine_from_request_payload(
    policy_payload: dict[str, object] | None,
) -> AccessPolicyEngine:
    if policy_payload is None:
        clear_access_policy_cache()
        return load_access_policy(str(settings.access_policy_path))
    return AccessPolicyEngine.from_payload(policy_payload)


def _policy_store() -> AccessPolicyStore:
    return AccessPolicyStore(
        policy_path=settings.access_policy_path,
        versions_dir=settings.access_policy_versions_dir,
    )


def _version_summary(record: object) -> AccessPolicyVersionSummary:
    return AccessPolicyVersionSummary(
        version_id=str(getattr(record, "version_id")),
        policy_version=str(getattr(record, "policy_version")),
        previous_policy_version=getattr(record, "previous_policy_version"),
        actor_user_id=getattr(record, "actor_user_id"),
        change_comment=getattr(record, "change_comment"),
        created_at=str(getattr(record, "created_at")),
        snapshot_path=str(getattr(record, "snapshot_path")),
    )


@router.get("/policy/access", response_model=AccessPolicySummaryResponse)
def get_access_policy_summary(request: Request) -> AccessPolicySummaryResponse:
    _resolve_admin_auth(request, required_permission=POLICY_READ_PERMISSION)
    policy_engine = _policy_engine_from_request_payload(None)
    return AccessPolicySummaryResponse(**policy_engine.summarize())


@router.get("/policy/access/versions", response_model=AccessPolicyVersionListResponse)
def list_access_policy_versions(request: Request) -> AccessPolicyVersionListResponse:
    _resolve_admin_auth(request, required_permission=POLICY_READ_PERMISSION)
    versions = _policy_store().list_versions()
    return AccessPolicyVersionListResponse(
        versions=[_version_summary(item) for item in versions],
        total=len(versions),
    )


@router.get("/policy/access/diff", response_model=AccessPolicyDiffResponse)
def diff_access_policy_versions(
    request: Request,
    from_version_id: str = Query(..., min_length=1),
    to_version_id: str = Query(..., min_length=1),
) -> AccessPolicyDiffResponse:
    _resolve_admin_auth(request, required_permission=POLICY_READ_PERMISSION)
    diff_payload = _policy_store().diff_versions(
        from_version_id=from_version_id,
        to_version_id=to_version_id,
    )
    if diff_payload is None:
        raise HTTPException(status_code=404, detail="policy_version_not_found")
    return AccessPolicyDiffResponse(**diff_payload)


@router.post("/policy/access/evaluate", response_model=AccessPolicyEvaluateResponse)
def evaluate_access_policy(
    payload: AccessPolicyEvaluateRequest,
    request: Request,
) -> AccessPolicyEvaluateResponse:
    _resolve_admin_auth(request, required_permission=POLICY_READ_PERMISSION)
    policy_engine = _policy_engine_from_request_payload(payload.policy_payload)
    validation_errors = policy_engine.validate()
    auth_context = AuthContext(
        tenant_id=payload.tenant_id,
        user_id=payload.user_id,
        roles=tuple(payload.roles),
        permissions=tuple(payload.permissions),
        project_id=payload.project_id,
        auth_source="policy_simulation",
        token_present=False,
    )
    decision = policy_engine.evaluate(
        auth_context=auth_context,
        source_scope=payload.source_scope,
    )
    return AccessPolicyEvaluateResponse(
        allowed=decision.allowed,
        reason=decision.reason,
        rule_id=decision.rule_id,
        validation_errors=validation_errors,
        tenant_id=payload.tenant_id,
        project_id=payload.project_id,
        source_scope=payload.source_scope,
        roles=payload.roles,
    )


@router.post("/policy/access/apply", response_model=AccessPolicyApplyResponse)
def apply_access_policy(
    payload: AccessPolicyApplyRequest,
    request: Request,
    audit_db: AuditDB = Depends(get_audit_db),
) -> AccessPolicyApplyResponse:
    actor_user_id, roles = _resolve_admin_auth(
        request,
        required_permission=POLICY_WRITE_PERMISSION,
    )
    policy_engine = _policy_engine_from_request_payload(payload.policy_payload)
    validation_errors = policy_engine.validate()
    if validation_errors:
        raise HTTPException(
            status_code=400,
            detail={
                "message": "policy_validation_failed",
                "validation_errors": validation_errors,
            },
        )

    record = _policy_store().apply_policy(
        new_payload=payload.policy_payload,
        actor_user_id=actor_user_id,
        change_comment=payload.change_comment,
    )
    clear_access_policy_cache()
    summary = AccessPolicySummaryResponse(**_policy_engine_from_request_payload(None).summarize())
    audit_db.log_event(
        audit_event_id=new_audit_event_id(),
        query_text="policy_apply",
        provider="admin",
        status="policy_change",
        latency_ms=0,
        retrieved_chunks=[],
        metadata={
            "actor_user_id": actor_user_id,
            "actor_roles": list(roles),
            "access_decision": "allowed",
            "access_reason": "policy_applied",
            "applied_policy_version": record.policy_version,
            "previous_policy_version": record.previous_policy_version,
            "policy_version_id": record.version_id,
            "change_comment": payload.change_comment,
        },
    )
    return AccessPolicyApplyResponse(
        applied=True,
        version=_version_summary(record),
        summary=summary,
        validation_errors=[],
    )


@router.post("/policy/access/rollback", response_model=AccessPolicyRollbackResponse)
def rollback_access_policy(
    payload: AccessPolicyRollbackRequest,
    request: Request,
    audit_db: AuditDB = Depends(get_audit_db),
) -> AccessPolicyRollbackResponse:
    actor_user_id, roles = _resolve_admin_auth(
        request,
        required_permission=POLICY_WRITE_PERMISSION,
    )
    rollback_result = _policy_store().rollback_to_version(
        version_id=payload.version_id,
        actor_user_id=actor_user_id,
        change_comment=payload.change_comment,
    )
    if rollback_result is None:
        raise HTTPException(status_code=404, detail="policy_version_not_found")

    record, restored_from_version_id = rollback_result
    clear_access_policy_cache()
    summary = AccessPolicySummaryResponse(**_policy_engine_from_request_payload(None).summarize())
    audit_db.log_event(
        audit_event_id=new_audit_event_id(),
        query_text="policy_rollback",
        provider="admin",
        status="policy_change",
        latency_ms=0,
        retrieved_chunks=[],
        metadata={
            "actor_user_id": actor_user_id,
            "actor_roles": list(roles),
            "access_decision": "allowed",
            "access_reason": "policy_rolled_back",
            "applied_policy_version": record.policy_version,
            "previous_policy_version": record.previous_policy_version,
            "policy_version_id": record.version_id,
            "restored_from_version_id": restored_from_version_id,
            "change_comment": payload.change_comment,
        },
    )
    return AccessPolicyRollbackResponse(
        rolled_back=True,
        restored_from_version_id=restored_from_version_id,
        version=_version_summary(record),
        summary=summary,
    )
