from fastapi.testclient import TestClient
from dataclasses import replace
import json

from backend.app.api.routes import admin as admin_route_module
from backend.app.core.settings import settings as base_settings
from backend.app.main import app


client = TestClient(app)


def _policy_headers() -> dict[str, str]:
    return {
        "X-Auth-User-Id": "policy-admin",
        "X-Auth-Tenant-Id": "demo-tenant",
        "X-Auth-Project-Id": "saudi-labor-demo",
        "X-Auth-Roles": "compliance_officer",
        "X-Auth-Permissions": "policy:read,policy:write,audit:read,rag:query",
    }


def test_admin_policy_summary_requires_permission() -> None:
    response = client.get("/api/admin/policy/access")
    assert response.status_code == 403
    assert response.json()["detail"] == "missing_required_permission:policy:read"


def test_admin_policy_summary_returns_current_policy_shape() -> None:
    response = client.get("/api/admin/policy/access", headers=_policy_headers())
    assert response.status_code == 200
    payload = response.json()
    assert payload["version"] == "1.0"
    assert payload["tenant_count"] >= 1
    assert payload["project_count"] >= 1
    assert payload["source_scope_count"] >= 1
    assert payload["validation_errors"] == []


def test_admin_policy_evaluate_allows_known_scope() -> None:
    response = client.post(
        "/api/admin/policy/access/evaluate",
        headers=_policy_headers(),
        json={
            "tenant_id": "demo-tenant",
            "project_id": "saudi-labor-demo",
            "roles": ["hr_officer"],
            "permissions": ["rag:query"],
            "source_scope": "saudi_labor_law",
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["allowed"] is True
    assert payload["reason"] == "allowed"
    assert payload["rule_id"] == "demo-tenant:saudi-labor-demo:saudi_labor_law"


def test_admin_policy_evaluate_can_dry_run_draft_policy() -> None:
    response = client.post(
        "/api/admin/policy/access/evaluate",
        headers=_policy_headers(),
        json={
            "tenant_id": "demo-tenant",
            "project_id": "saudi-labor-demo",
            "roles": ["hr_officer"],
            "permissions": ["rag:query"],
            "source_scope": "saudi_labor_law",
            "policy_payload": {
                "version": "draft-1",
                "default_action": "deny",
                "tenants": {
                    "demo-tenant": {
                        "projects": {
                            "saudi-labor-demo": {
                                "source_scopes": ["saudi_labor_law"],
                                "allowed_roles": ["legal_reviewer"]
                            }
                        }
                    }
                }
            },
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["allowed"] is False
    assert payload["reason"] == "role_not_allowed"
    assert payload["validation_errors"] == []


def test_admin_policy_apply_persists_new_version_and_lists_history(monkeypatch, tmp_path) -> None:
    policy_path = tmp_path / "access_policy.json"
    versions_dir = tmp_path / "versions"
    policy_path.write_text(
        json.dumps(
            {
                "version": "1.0",
                "default_action": "deny",
                "tenants": {
                    "demo-tenant": {
                        "projects": {
                            "saudi-labor-demo": {
                                "source_scopes": ["saudi_labor_law"]
                            }
                        }
                    }
                },
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(
        admin_route_module,
        "settings",
        replace(
            base_settings,
            access_policy_path=policy_path,
            access_policy_versions_dir=versions_dir,
        ),
    )

    apply_response = client.post(
        "/api/admin/policy/access/apply",
        headers=_policy_headers(),
        json={
            "change_comment": "Restrict demo project to legal reviewers only",
            "policy_payload": {
                "version": "1.1",
                "default_action": "deny",
                "tenants": {
                    "demo-tenant": {
                        "projects": {
                            "saudi-labor-demo": {
                                "source_scopes": ["saudi_labor_law"],
                                "allowed_roles": ["legal_reviewer"]
                            }
                        }
                    }
                }
            },
        },
    )
    assert apply_response.status_code == 200
    apply_payload = apply_response.json()
    assert apply_payload["applied"] is True
    assert apply_payload["version"]["policy_version"] == "1.1"
    assert apply_payload["version"]["previous_policy_version"] == "1.0"
    assert apply_payload["summary"]["version"] == "1.1"

    current_policy = json.loads(policy_path.read_text(encoding="utf-8"))
    assert current_policy["version"] == "1.1"
    assert current_policy["tenants"]["demo-tenant"]["projects"]["saudi-labor-demo"]["allowed_roles"] == ["legal_reviewer"]

    versions_response = client.get(
        "/api/admin/policy/access/versions",
        headers=_policy_headers(),
    )
    assert versions_response.status_code == 200
    versions_payload = versions_response.json()
    assert versions_payload["total"] == 1
    assert versions_payload["versions"][0]["policy_version"] == "1.1"


def test_admin_policy_apply_rejects_invalid_policy(monkeypatch, tmp_path) -> None:
    policy_path = tmp_path / "access_policy.json"
    versions_dir = tmp_path / "versions"
    policy_path.write_text(
        json.dumps(
            {
                "version": "1.0",
                "default_action": "deny",
                "tenants": {},
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(
        admin_route_module,
        "settings",
        replace(
            base_settings,
            access_policy_path=policy_path,
            access_policy_versions_dir=versions_dir,
        ),
    )

    response = client.post(
        "/api/admin/policy/access/apply",
        headers=_policy_headers(),
        json={
            "policy_payload": {
                "version": "broken",
                "default_action": "deny",
                "tenants": {
                    "demo-tenant": {
                        "projects": {
                            "saudi-labor-demo": {
                                "source_scopes": "not-a-list"
                            }
                        }
                    }
                }
            }
        },
    )
    assert response.status_code == 400
    payload = response.json()["detail"]
    assert payload["message"] == "policy_validation_failed"
    assert "source_scopes_invalid:demo-tenant:saudi-labor-demo" in payload["validation_errors"]


def test_admin_policy_diff_and_rollback_workflow(monkeypatch, tmp_path) -> None:
    policy_path = tmp_path / "access_policy.json"
    versions_dir = tmp_path / "versions"
    policy_path.write_text(
        json.dumps(
            {
                "version": "1.0",
                "default_action": "deny",
                "tenants": {
                    "demo-tenant": {
                        "projects": {
                            "saudi-labor-demo": {
                                "source_scopes": ["saudi_labor_law"]
                            }
                        }
                    }
                },
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(
        admin_route_module,
        "settings",
        replace(
            base_settings,
            access_policy_path=policy_path,
            access_policy_versions_dir=versions_dir,
        ),
    )

    apply_v11 = client.post(
        "/api/admin/policy/access/apply",
        headers=_policy_headers(),
        json={
            "change_comment": "v1.1 legal reviewer only",
            "policy_payload": {
                "version": "1.1",
                "default_action": "deny",
                "tenants": {
                    "demo-tenant": {
                        "projects": {
                            "saudi-labor-demo": {
                                "source_scopes": ["saudi_labor_law"],
                                "allowed_roles": ["legal_reviewer"]
                            }
                        }
                    }
                }
            },
        },
    )
    assert apply_v11.status_code == 200
    v11_version_id = apply_v11.json()["version"]["version_id"]

    apply_v12 = client.post(
        "/api/admin/policy/access/apply",
        headers=_policy_headers(),
        json={
            "change_comment": "v1.2 reviewer set expanded",
            "policy_payload": {
                "version": "1.2",
                "default_action": "deny",
                "tenants": {
                    "demo-tenant": {
                        "projects": {
                            "saudi-labor-demo": {
                                "source_scopes": ["saudi_labor_law"],
                                "allowed_roles": ["legal_reviewer", "compliance_officer"]
                            }
                        }
                    }
                }
            },
        },
    )
    assert apply_v12.status_code == 200
    v12_version_id = apply_v12.json()["version"]["version_id"]

    diff_response = client.get(
        f"/api/admin/policy/access/diff?from_version_id={v11_version_id}&to_version_id={v12_version_id}",
        headers=_policy_headers(),
    )
    assert diff_response.status_code == 200
    diff_payload = diff_response.json()
    assert diff_payload["changed"] is True
    assert diff_payload["from_policy_version"] == "1.1"
    assert diff_payload["to_policy_version"] == "1.2"
    assert any("compliance_officer" in line for line in diff_payload["diff_lines"])

    rollback_response = client.post(
        "/api/admin/policy/access/rollback",
        headers=_policy_headers(),
        json={
            "version_id": v11_version_id,
            "change_comment": "Rollback to stable 1.1",
        },
    )
    assert rollback_response.status_code == 200
    rollback_payload = rollback_response.json()
    assert rollback_payload["rolled_back"] is True
    assert rollback_payload["restored_from_version_id"] == v11_version_id
    assert rollback_payload["summary"]["version"] == "1.1"

    current_policy = json.loads(policy_path.read_text(encoding="utf-8"))
    assert current_policy["version"] == "1.1"
    assert current_policy["tenants"]["demo-tenant"]["projects"]["saudi-labor-demo"]["allowed_roles"] == ["legal_reviewer"]
