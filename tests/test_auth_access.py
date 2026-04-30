from fastapi.testclient import TestClient
import base64
from dataclasses import replace
import json

import jwt

from backend.app.api.routes import rag as rag_route_module
from backend.app.core.settings import settings as base_settings
from backend.app.main import app
from backend.app.security.auth import (
    EntraJwksPlaceholderVerifier,
    Hs256JwtVerifier,
    UnverifiedJwtPayloadVerifier,
    resolve_token_verifier,
)


client = TestClient(app)


def _unsigned_jwt(payload: dict[str, object]) -> str:
    header = {"alg": "none", "typ": "JWT"}

    def _encode(part: dict[str, object]) -> str:
        raw = json.dumps(part, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        return base64.urlsafe_b64encode(raw).decode("utf-8").rstrip("=")

    return f"{_encode(header)}.{_encode(payload)}."


def _signed_hs256_jwt(
    payload: dict[str, object],
    *,
    secret: str,
    issuer: str,
    audience: str,
) -> str:
    claims = {
        **payload,
        "iss": issuer,
        "aud": audience,
    }
    return jwt.encode(claims, secret, algorithm="HS256")


def test_header_auth_overrides_body_identity_and_surfaces_metadata() -> None:
    response = client.post(
        "/api/rag/query",
        headers={
            "X-Auth-User-Id": "header-user",
            "X-Auth-Tenant-Id": "header-tenant",
            "X-Auth-Project-Id": "header-project",
            "X-Auth-Roles": "compliance_officer,reviewer",
            "X-Auth-Permissions": "rag:query,audit:read",
        },
        json={
            "query": "ما هي مكافأة نهاية الخدمة؟",
            "tenant_id": "body-tenant",
            "user_id": "body-user",
            "roles": ["hr_officer"],
            "permissions": ["rag:query"],
            "project_id": "body-project",
            "source_scope": "saudi_labor_law",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["retrieval_metadata"]["auth_source"] == "headers"
    assert payload["retrieval_metadata"]["auth_token_present"] is False
    assert payload["retrieval_metadata"]["actor_user_id"] == "header-user"
    assert payload["retrieval_metadata"]["actor_tenant_id"] == "header-tenant"
    assert payload["retrieval_metadata"]["actor_project_id"] == "header-project"
    assert payload["retrieval_metadata"]["actor_roles"] == [
        "compliance_officer",
        "reviewer",
    ]


def test_query_is_rejected_when_required_permission_is_missing() -> None:
    response = client.post(
        "/api/rag/query",
        headers={
            "X-Auth-User-Id": "header-user",
            "X-Auth-Tenant-Id": "header-tenant",
            "X-Auth-Permissions": "audit:read",
        },
        json={
            "query": "ما هي مكافأة نهاية الخدمة؟",
            "tenant_id": "body-tenant",
            "user_id": "body-user",
            "roles": ["hr_officer"],
            "permissions": ["rag:query"],
            "project_id": "body-project",
            "source_scope": "saudi_labor_law",
        },
    )

    assert response.status_code == 403
    assert response.json()["detail"] == "missing_required_permission:rag:query"


def test_bearer_claims_are_mapped_into_auth_context() -> None:
    token = _unsigned_jwt(
        {
            "sub": "entra-subject-1",
            "preferred_username": "claims-user",
            "tid": "claims-tenant",
            "azp": "claims-project",
            "roles": ["legal_reviewer"],
            "permissions": ["rag:query", "audit:read"],
        }
    )
    response = client.post(
        "/api/rag/query",
        headers={
            "Authorization": f"Bearer {token}",
        },
        json={
            "query": "ما هي مكافأة نهاية الخدمة؟",
            "tenant_id": "body-tenant",
            "user_id": "body-user",
            "roles": ["hr_officer"],
            "permissions": ["rag:query"],
            "project_id": "body-project",
            "source_scope": "saudi_labor_law",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["retrieval_metadata"]["auth_source"] == "jwt_payload_unverified"
    assert payload["retrieval_metadata"]["auth_claims_subject"] == "entra-subject-1"
    assert payload["retrieval_metadata"]["actor_user_id"] == "claims-user"
    assert payload["retrieval_metadata"]["actor_tenant_id"] == "claims-tenant"
    assert payload["retrieval_metadata"]["actor_project_id"] == "claims-project"
    assert payload["retrieval_metadata"]["actor_roles"] == ["legal_reviewer"]


def test_bearer_claims_without_required_permission_are_rejected() -> None:
    token = _unsigned_jwt(
        {
            "sub": "entra-subject-2",
            "preferred_username": "claims-user",
            "tid": "claims-tenant",
            "roles": ["legal_reviewer"],
            "permissions": ["audit:read"],
        }
    )
    response = client.post(
        "/api/rag/query",
        headers={
            "Authorization": f"Bearer {token}",
        },
        json={
            "query": "ما هي مكافأة نهاية الخدمة؟",
            "tenant_id": "body-tenant",
            "user_id": "body-user",
            "roles": ["hr_officer"],
            "permissions": ["rag:query"],
            "project_id": "body-project",
            "source_scope": "saudi_labor_law",
        },
    )

    assert response.status_code == 403
    assert response.json()["detail"] == "missing_required_permission:rag:query"


def test_resolve_token_verifier_returns_expected_implementations() -> None:
    verifier = resolve_token_verifier(mode="jwt_payload_unverified")
    assert isinstance(verifier, UnverifiedJwtPayloadVerifier)

    hs256_verifier = resolve_token_verifier(
        mode="jwt_hs256",
        secret="dev-secret",
        issuer="https://issuer.example",
        audience="api://demo",
    )
    assert isinstance(hs256_verifier, Hs256JwtVerifier)

    entra_verifier = resolve_token_verifier(
        mode="entra_jwks_placeholder",
        issuer="https://login.microsoftonline.com/demo/v2.0",
        audience="api://demo-app",
        jwks_url="https://login.microsoftonline.com/demo/discovery/v2.0/keys",
    )
    assert isinstance(entra_verifier, EntraJwksPlaceholderVerifier)


def test_entra_placeholder_mode_rejects_token_until_real_verifier_exists(monkeypatch) -> None:
    monkeypatch.setattr(
        rag_route_module,
        "settings",
        replace(
            base_settings,
            auth_verifier_mode="entra_jwks_placeholder",
            auth_jwt_issuer="https://login.microsoftonline.com/demo/v2.0",
            auth_jwt_audience="api://demo-app",
            auth_jwks_url="https://login.microsoftonline.com/demo/discovery/v2.0/keys",
        ),
    )

    token = _unsigned_jwt(
        {
            "sub": "entra-subject-3",
            "preferred_username": "claims-user",
            "tid": "claims-tenant",
            "roles": ["legal_reviewer"],
            "permissions": ["rag:query"],
        }
    )
    response = client.post(
        "/api/rag/query",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "query": "ما هي مكافأة نهاية الخدمة؟",
            "tenant_id": "body-tenant",
            "user_id": "body-user",
            "roles": ["hr_officer"],
            "permissions": ["rag:query"],
            "project_id": "body-project",
            "source_scope": "saudi_labor_law",
        },
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "invalid_bearer_token:entra_verifier_placeholder_not_implemented"


def test_hs256_bearer_token_is_verified_and_mapped(monkeypatch) -> None:
    secret = "dev-shared-secret-with-32-byte-minimum!"
    issuer = "https://issuer.example"
    audience = "api://secure-rag"
    monkeypatch.setattr(
        rag_route_module,
        "settings",
        replace(
            base_settings,
            auth_verifier_mode="jwt_hs256",
            auth_jwt_secret=secret,
            auth_jwt_issuer=issuer,
            auth_jwt_audience=audience,
        ),
    )

    token = _signed_hs256_jwt(
        {
            "sub": "verified-subject-1",
            "preferred_username": "verified-user",
            "tid": "verified-tenant",
            "azp": "verified-project",
            "roles": ["legal_reviewer"],
            "permissions": ["rag:query", "audit:read"],
        },
        secret=secret,
        issuer=issuer,
        audience=audience,
    )
    response = client.post(
        "/api/rag/query",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "query": "ما هي مكافأة نهاية الخدمة؟",
            "tenant_id": "body-tenant",
            "user_id": "body-user",
            "roles": ["hr_officer"],
            "permissions": ["rag:query"],
            "project_id": "body-project",
            "source_scope": "saudi_labor_law",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["retrieval_metadata"]["auth_source"] == "jwt_hs256"
    assert payload["retrieval_metadata"]["auth_claims_subject"] == "verified-subject-1"
    assert payload["retrieval_metadata"]["actor_user_id"] == "verified-user"
    assert payload["retrieval_metadata"]["actor_tenant_id"] == "verified-tenant"
    assert payload["retrieval_metadata"]["actor_project_id"] == "verified-project"
    assert payload["retrieval_metadata"]["actor_roles"] == ["legal_reviewer"]


def test_hs256_invalid_signature_is_rejected_without_body_fallback(monkeypatch) -> None:
    monkeypatch.setattr(
        rag_route_module,
        "settings",
        replace(
            base_settings,
            auth_verifier_mode="jwt_hs256",
            auth_jwt_secret="expected-secret-with-32-byte-minimum!",
            auth_jwt_issuer="https://issuer.example",
            auth_jwt_audience="api://secure-rag",
        ),
    )

    token = _signed_hs256_jwt(
        {
            "sub": "verified-subject-2",
            "preferred_username": "verified-user",
            "tid": "verified-tenant",
            "roles": ["legal_reviewer"],
            "permissions": ["rag:query"],
        },
        secret="wrong-secret-with-32-byte-minimum!!!",
        issuer="https://issuer.example",
        audience="api://secure-rag",
    )
    response = client.post(
        "/api/rag/query",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "query": "ما هي مكافأة نهاية الخدمة؟",
            "tenant_id": "body-tenant",
            "user_id": "body-user",
            "roles": ["hr_officer"],
            "permissions": ["rag:query"],
            "project_id": "body-project",
            "source_scope": "saudi_labor_law",
        },
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "invalid_bearer_token:token_signature_invalid"
