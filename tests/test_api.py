from fastapi.testclient import TestClient

from backend.app.main import app


client = TestClient(app)


def test_health_endpoint() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_source_status_endpoint() -> None:
    response = client.get("/api/sources/saudi-labor/status")
    assert response.status_code == 200
    payload = response.json()
    assert payload["source_pack_ready"] is True
    assert payload["document_count"] >= 3


def test_rag_query_returns_citation() -> None:
    response = client.post(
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
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["citations"]
    assert payload["answer_brief"]
    assert payload["answer_mode"] in {"brief_only", "brief_with_detail"}
    assert payload["provider"]
    assert "fallback_used" in payload
    assert payload["retrieval_metadata"]["provider"] == payload["provider"]
    assert payload["retrieval_metadata"]["answer_context_count"] >= 1
    assert payload["retrieval_metadata"]["primary_citation_chunk_id"]
    assert payload["retrieval_metadata"]["retrieval_diagnostics_count"] >= 1
    assert payload["retrieval_metadata"]["retrieval_diagnostics"]
    assert payload["retrieval_metadata"]["query_trace_timeline"]
    assert payload["retrieval_metadata"]["citation_language_mode"] == "arabic_only"
    assert payload["retrieval_metadata"]["answer_primary_source_type"] in {"content_ar", "official_excerpt"}
    assert payload["retrieval_metadata"]["answer_primary_source_trust"] in {
        "trusted_official_excerpt",
        "official_excerpt",
        "curated_arabic_summary",
    }
    assert payload["retrieval_metadata"]["answer_confidence_level"] in {
        "high",
        "operational",
        "review_required",
    }
    assert isinstance(payload["retrieval_metadata"]["answer_confidence_reason"], str)
    assert isinstance(payload["retrieval_metadata"]["answer_used_official_excerpt"], bool)
    assert all(citation["section_type"] in {"content_ar", "official_excerpt"} for citation in payload["citations"])
    assert all("/en/" not in citation["source_url"] for citation in payload["citations"])
    first_diagnostic = payload["retrieval_metadata"]["retrieval_diagnostics"][0]
    assert "chunk_id" in first_diagnostic
    assert "score_breakdown" in first_diagnostic
    assert "selected_for_answer" in first_diagnostic
    assert "source_trust" in first_diagnostic
    first_trace_step = payload["retrieval_metadata"]["query_trace_timeline"][0]
    assert first_trace_step["step"] == "request_received"
    assert "detail" in first_trace_step


def test_rag_query_exposes_official_answer_provenance_for_trusted_document() -> None:
    response = client.post(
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
    assert response.status_code == 200
    payload = response.json()
    assert payload["retrieval_metadata"]["answer_primary_source_type"] == "official_excerpt"
    assert payload["retrieval_metadata"]["answer_primary_source_trust"] == "trusted_official_excerpt"
    assert payload["retrieval_metadata"]["answer_used_official_excerpt"] is True
    assert payload["retrieval_metadata"]["answer_confidence_level"] == "high"
    assert payload["retrieval_metadata"]["answer_confidence_reason"] == "trusted_official_excerpt"
    assert any(
        item["is_primary_answer_context"] and item["source_trust"] == "trusted_official_excerpt"
        for item in payload["retrieval_metadata"]["retrieval_diagnostics"]
    )
    assert any(
        item["step"] == "confidence_assessment"
        and item["status"] == "ok"
        for item in payload["retrieval_metadata"]["query_trace_timeline"]
    )
