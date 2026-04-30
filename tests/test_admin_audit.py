from fastapi.testclient import TestClient

from backend.app.main import app


client = TestClient(app)


def _admin_headers() -> dict[str, str]:
    return {
        "X-Auth-User-Id": "admin-user",
        "X-Auth-Tenant-Id": "demo-tenant",
        "X-Auth-Project-Id": "saudi-labor-demo",
        "X-Auth-Roles": "compliance_officer",
        "X-Auth-Permissions": "audit:read,rag:query",
    }


def test_admin_audit_requires_permission() -> None:
    response = client.get("/api/admin/audit/events")
    assert response.status_code == 403
    assert response.json()["detail"] == "missing_required_permission:audit:read"


def test_admin_audit_lists_recent_events_and_exposes_access_fields() -> None:
    query_response = client.post(
        "/api/rag/query",
        json={
            "query": "ما هي الإجازة السنوية؟",
            "tenant_id": "demo-tenant",
            "user_id": "demo-user",
            "roles": ["hr_officer"],
            "permissions": ["rag:query"],
            "project_id": "saudi-labor-demo",
            "source_scope": "saudi_labor_law",
        },
    )
    assert query_response.status_code == 200

    response = client.get("/api/admin/audit/events", headers=_admin_headers())
    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] >= 1
    assert payload["events"]
    assert payload["events"][0]["access_decision"] in {"allowed", "blocked", "denied"}


def test_admin_audit_supports_filters_and_search() -> None:
    ok_response = client.post(
        "/api/rag/query",
        json={
            "query": "ما هي الإجازة السنوية؟",
            "tenant_id": "demo-tenant",
            "user_id": "audit-user-1",
            "roles": ["hr_officer"],
            "permissions": ["rag:query"],
            "project_id": "saudi-labor-demo",
            "source_scope": "saudi_labor_law",
        },
    )
    assert ok_response.status_code == 200

    denied_response = client.post(
        "/api/rag/query",
        json={
            "query": "ما هي الإجازة المرضية؟",
            "tenant_id": "demo-tenant",
            "user_id": "audit-user-2",
            "roles": ["hr_officer"],
            "permissions": ["rag:query"],
            "project_id": "saudi-labor-demo",
            "source_scope": "internal_hr_private",
        },
    )
    assert denied_response.status_code == 403

    response = client.get(
        "/api/admin/audit/events?status=ok&access_decision=allowed&actor_user_id=audit-user-1&query_text=الإجازة",
        headers=_admin_headers(),
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["events"]
    assert all(item["status"] == "ok" for item in payload["events"])
    assert all(item["access_decision"] == "allowed" for item in payload["events"])
    assert all(item["actor_user_id"] == "audit-user-1" for item in payload["events"])
    assert all("الإجازة" in item["query_text"] for item in payload["events"])

    denied_only = client.get(
        "/api/admin/audit/events?access_decision=denied&source_scope=internal_hr_private",
        headers=_admin_headers(),
    )
    assert denied_only.status_code == 200
    denied_payload = denied_only.json()
    assert denied_payload["events"]
    assert all(item["access_decision"] == "denied" for item in denied_payload["events"])
    assert all(item["source_scope"] == "internal_hr_private" for item in denied_payload["events"])


def test_admin_audit_event_detail_includes_policy_metadata() -> None:
    query_response = client.post(
        "/api/rag/query",
        json={
            "query": "ما هي مكافأة نهاية الخدمة؟",
            "tenant_id": "demo-tenant",
            "user_id": "demo-user",
            "roles": ["hr_officer"],
            "permissions": ["rag:query"],
            "project_id": "saudi-labor-demo",
            "source_scope": "saudi_labor_law",
        },
    )
    assert query_response.status_code == 200
    audit_event_id = query_response.json()["audit_event_id"]

    response = client.get(
        f"/api/admin/audit/events/{audit_event_id}",
        headers=_admin_headers(),
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["audit_event_id"] == audit_event_id
    assert payload["metadata"]["access_decision"] == "allowed"
    assert payload["metadata"]["access_reason"] == "policy_allowed"
    assert payload["metadata"]["access_policy_rule"] == "demo-tenant:saudi-labor-demo:saudi_labor_law"
    assert payload["retrieved_chunks"]


def test_admin_audit_export_bundle_includes_answer_and_trace_snapshot() -> None:
    query_response = client.post(
        "/api/rag/query",
        json={
            "query": "ما هي مكافأة نهاية الخدمة؟",
            "tenant_id": "demo-tenant",
            "user_id": "demo-user",
            "roles": ["hr_officer"],
            "permissions": ["rag:query"],
            "project_id": "saudi-labor-demo",
            "source_scope": "saudi_labor_law",
        },
    )
    assert query_response.status_code == 200
    audit_event_id = query_response.json()["audit_event_id"]

    response = client.get(
        f"/api/admin/audit/events/{audit_event_id}/export",
        headers=_admin_headers(),
    )
    assert response.status_code == 200
    assert f'audit-export-{audit_event_id}.json' in response.headers["content-disposition"]

    payload = response.json()
    assert payload["bundle_version"] == "1.0"
    assert payload["audit_event"]["audit_event_id"] == audit_event_id
    assert payload["answer_snapshot"]["status"] == "ok"
    assert payload["answer_snapshot"]["answer_brief"]
    assert payload["answer_snapshot"]["citations"]
    assert payload["retrieval_snapshot"]["retrieval_metadata"]["query_trace_timeline"]
    assert (
        payload["retrieval_snapshot"]["retrieval_metadata"]["answer_confidence_level"]
        in {"high", "operational", "review_required"}
    )


def test_admin_audit_captures_denied_policy_attempt() -> None:
    denied_response = client.post(
        "/api/rag/query",
        json={
            "query": "ما هي الإجازة السنوية؟",
            "tenant_id": "demo-tenant",
            "user_id": "demo-user",
            "roles": ["hr_officer"],
            "permissions": ["rag:query"],
            "project_id": "saudi-labor-demo",
            "source_scope": "internal_hr_private",
        },
    )
    assert denied_response.status_code == 403

    response = client.get("/api/admin/audit/events", headers=_admin_headers())
    assert response.status_code == 200
    payload = response.json()
    assert any(
        item["access_decision"] == "denied"
        and item["access_reason"] == "source_scope_not_allowed"
        for item in payload["events"]
    )


def test_admin_audit_export_bundle_supports_denied_events() -> None:
    denied_response = client.post(
        "/api/rag/query",
        json={
            "query": "ما هي الإجازة السنوية؟",
            "tenant_id": "demo-tenant",
            "user_id": "demo-user",
            "roles": ["hr_officer"],
            "permissions": ["rag:query"],
            "project_id": "saudi-labor-demo",
            "source_scope": "internal_hr_private",
        },
    )
    assert denied_response.status_code == 403

    events_response = client.get("/api/admin/audit/events", headers=_admin_headers())
    assert events_response.status_code == 200
    denied_event = next(
        item
        for item in events_response.json()["events"]
        if item["access_decision"] == "denied"
        and item["access_reason"] == "source_scope_not_allowed"
    )

    export_response = client.get(
        f"/api/admin/audit/events/{denied_event['audit_event_id']}/export",
        headers=_admin_headers(),
    )
    assert export_response.status_code == 200
    payload = export_response.json()
    assert payload["answer_snapshot"]["status"] == "denied"
    assert payload["answer_snapshot"]["answer"] is None
    assert payload["answer_snapshot"]["citations"] == []
    assert payload["retrieval_snapshot"]["retrieved_chunks"] == []


def test_admin_observability_summary_exposes_operational_counts() -> None:
    ok_response = client.post(
        "/api/rag/query",
        json={
            "query": "ما هي الإجازة السنوية؟",
            "tenant_id": "demo-tenant",
            "user_id": "demo-user",
            "roles": ["hr_officer"],
            "permissions": ["rag:query"],
            "project_id": "saudi-labor-demo",
            "source_scope": "saudi_labor_law",
        },
    )
    assert ok_response.status_code == 200

    denied_response = client.post(
        "/api/rag/query",
        json={
            "query": "ما هي الإجازة السنوية؟",
            "tenant_id": "demo-tenant",
            "user_id": "demo-user",
            "roles": ["hr_officer"],
            "permissions": ["rag:query"],
            "project_id": "saudi-labor-demo",
            "source_scope": "internal_hr_private",
        },
    )
    assert denied_response.status_code == 403

    response = client.get("/api/admin/observability/summary", headers=_admin_headers())
    assert response.status_code == 200
    payload = response.json()
    assert payload["total_events"] >= 2
    assert payload["average_latency_ms"] >= 0
    assert payload["denied_events"] >= 1
    assert any(item["key"] == "ok" for item in payload["status_counts"])
    assert any(item["key"] == "denied" for item in payload["status_counts"])
    assert any(item["key"] == "saudi_labor_law" for item in payload["source_scope_counts"])
