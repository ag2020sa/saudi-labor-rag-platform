from dataclasses import replace
import json

from fastapi.testclient import TestClient

from backend.app.api.routes import rag as rag_route_module
from backend.app.core.settings import settings as base_settings
from backend.app.main import app


client = TestClient(app)


def test_source_scope_access_metadata_is_exposed_for_allowed_request() -> None:
    response = client.post(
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

    assert response.status_code == 200
    payload = response.json()
    assert payload["retrieval_metadata"]["source_scope"] == "saudi_labor_law"
    assert payload["retrieval_metadata"]["authorized_source_scope"] == "saudi_labor_law"
    assert payload["retrieval_metadata"]["access_policy_rule"] == "demo-tenant:saudi-labor-demo:saudi_labor_law"


def test_unknown_source_scope_is_rejected() -> None:
    response = client.post(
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

    assert response.status_code == 403
    assert response.json()["detail"] == "source_scope_access_denied:source_scope_not_allowed"


def test_wrong_project_for_known_tenant_is_rejected() -> None:
    response = client.post(
        "/api/rag/query",
        json={
            "query": "ما هي الإجازة السنوية؟",
            "tenant_id": "demo-tenant",
            "user_id": "demo-user",
            "roles": ["hr_officer"],
            "permissions": ["rag:query"],
            "project_id": "wrong-project",
            "source_scope": "saudi_labor_law",
        },
    )

    assert response.status_code == 403
    assert response.json()["detail"] == "source_scope_access_denied:project_not_allowed"


def test_policy_can_restrict_roles_for_scope(monkeypatch, tmp_path) -> None:
    policy_path = tmp_path / "access_policy.json"
    policy_path.write_text(
        json.dumps(
            {
                "version": "1.0",
                "default_action": "deny",
                "tenants": {
                    "demo-tenant": {
                        "projects": {
                            "saudi-labor-demo": {
                                "source_scopes": ["saudi_labor_law"],
                                "allowed_roles": ["legal_reviewer"],
                            }
                        }
                    }
                },
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(
        rag_route_module,
        "settings",
        replace(base_settings, access_policy_path=policy_path),
    )

    response = client.post(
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

    assert response.status_code == 403
    assert response.json()["detail"] == "source_scope_access_denied:role_not_allowed"
