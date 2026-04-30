from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class QueryRequest(BaseModel):
    query: str = Field(min_length=3)
    tenant_id: str = "demo-tenant"
    user_id: str = "demo-user"
    roles: list[str] = Field(default_factory=lambda: ["hr_officer"])
    permissions: list[str] = Field(default_factory=lambda: ["rag:query"])
    project_id: str = "saudi-labor-demo"
    source_scope: str = "saudi_labor_law"


class Citation(BaseModel):
    document_id: str
    chunk_id: str
    section_type: str
    title: str
    source_url: str
    snippet: str
    score: float


class QueryResponse(BaseModel):
    answer: str
    answer_brief: str
    answer_detail: str | None = None
    answer_mode: str
    citations: list[Citation]
    provider: str
    fallback_used: bool
    provider_error: str | None = None
    retrieval_metadata: dict[str, Any]
    audit_event_id: str
    redacted_query: str
    status: str


class AuditEventSummary(BaseModel):
    audit_event_id: str
    query_text: str
    provider: str
    status: str
    latency_ms: int
    actor_user_id: str | None = None
    actor_tenant_id: str | None = None
    actor_project_id: str | None = None
    source_scope: str | None = None
    access_decision: str | None = None
    access_reason: str | None = None


class AuditEventDetail(AuditEventSummary):
    retrieved_chunks: list[dict[str, Any]]
    metadata: dict[str, Any]


class AuditEventListResponse(BaseModel):
    events: list[AuditEventSummary]
    total: int


class AnswerSnapshot(BaseModel):
    status: str
    answer: str | None = None
    answer_brief: str | None = None
    answer_detail: str | None = None
    answer_mode: str | None = None
    citations: list[Citation] = Field(default_factory=list)
    provider: str | None = None
    fallback_used: bool | None = None
    provider_error: str | None = None
    redacted_query: str | None = None


class AuditExportBundleResponse(BaseModel):
    bundle_version: str
    exported_at: str
    audit_event: AuditEventDetail
    answer_snapshot: AnswerSnapshot
    retrieval_snapshot: dict[str, Any]


class MetricCount(BaseModel):
    key: str
    count: int


class ObservabilitySummaryResponse(BaseModel):
    total_events: int
    status_counts: list[MetricCount]
    provider_counts: list[MetricCount]
    access_reason_counts: list[MetricCount]
    source_scope_counts: list[MetricCount]
    tenant_counts: list[MetricCount]
    project_counts: list[MetricCount]
    average_latency_ms: float
    denied_events: int
    blocked_events: int
    policy_change_events: int


class BackgroundJobCatalogItem(BaseModel):
    job_name: str
    description: str
    queue: str = "celery"


class BackgroundJobCatalogResponse(BaseModel):
    jobs: list[BackgroundJobCatalogItem]
    total: int


class BackgroundJobRunRequest(BaseModel):
    job_name: str
    options: dict[str, Any] = Field(default_factory=dict)


class BackgroundJobRunResponse(BaseModel):
    job_id: str
    job_name: str
    status: str
    submitted: bool


class BackgroundJobStatusResponse(BaseModel):
    job_id: str
    job_name: str | None = None
    status: str
    ready: bool
    successful: bool | None = None
    result: dict[str, Any] | list[Any] | str | int | float | bool | None = None
    error: str | None = None


class PolicyProjectSummary(BaseModel):
    project_id: str
    source_scopes: list[str]
    allowed_roles: list[str]


class PolicyTenantSummary(BaseModel):
    tenant_id: str
    projects: list[PolicyProjectSummary]


class AccessPolicySummaryResponse(BaseModel):
    version: str
    default_action: str
    tenant_count: int
    project_count: int
    source_scope_count: int
    tenants: list[PolicyTenantSummary]
    validation_errors: list[str]


class AccessPolicyEvaluateRequest(BaseModel):
    tenant_id: str
    user_id: str = "policy-simulator"
    roles: list[str] = Field(default_factory=list)
    permissions: list[str] = Field(default_factory=lambda: ["rag:query"])
    project_id: str
    source_scope: str
    policy_payload: dict[str, Any] | None = None


class AccessPolicyEvaluateResponse(BaseModel):
    allowed: bool
    reason: str
    rule_id: str | None = None
    validation_errors: list[str]
    tenant_id: str
    project_id: str
    source_scope: str
    roles: list[str]


class AccessPolicyApplyRequest(BaseModel):
    policy_payload: dict[str, Any]
    change_comment: str | None = None


class AccessPolicyVersionSummary(BaseModel):
    version_id: str
    policy_version: str
    previous_policy_version: str | None = None
    actor_user_id: str | None = None
    change_comment: str | None = None
    created_at: str
    snapshot_path: str


class AccessPolicyVersionListResponse(BaseModel):
    versions: list[AccessPolicyVersionSummary]
    total: int


class AccessPolicyRollbackRequest(BaseModel):
    version_id: str
    change_comment: str | None = None


class AccessPolicyDiffResponse(BaseModel):
    from_version_id: str
    to_version_id: str
    from_policy_version: str | None = None
    to_policy_version: str | None = None
    diff_lines: list[str]
    changed: bool


class AccessPolicyApplyResponse(BaseModel):
    applied: bool
    version: AccessPolicyVersionSummary
    summary: AccessPolicySummaryResponse
    validation_errors: list[str]


class AccessPolicyRollbackResponse(BaseModel):
    rolled_back: bool
    restored_from_version_id: str
    version: AccessPolicyVersionSummary
    summary: AccessPolicySummaryResponse


class SourceStatusResponse(BaseModel):
    domain: str
    source_pack_ready: bool
    document_count: int
    chunk_count: int
    indexed: bool
    notes: list[str]


class HealthResponse(BaseModel):
    status: str
    app: str
    version: str
