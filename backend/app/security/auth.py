from __future__ import annotations

import base64
from dataclasses import dataclass, replace
import json
from typing import Protocol

import jwt
from jwt import exceptions as jwt_exceptions

from backend.app.models.schemas import QueryRequest


REQUIRED_QUERY_PERMISSION = "rag:query"


@dataclass(frozen=True)
class AuthContext:
    tenant_id: str
    user_id: str
    roles: tuple[str, ...]
    permissions: tuple[str, ...]
    project_id: str
    auth_source: str
    token_present: bool
    claims_subject: str | None = None
    auth_error: str | None = None
    authorized_source_scope: str | None = None
    access_policy_rule: str | None = None

    @property
    def is_authorized(self) -> bool:
        return self.auth_error is None and REQUIRED_QUERY_PERMISSION in self.permissions


@dataclass(frozen=True)
class VerifiedClaims:
    subject: str | None
    tenant_id: str | None
    user_id: str | None
    project_id: str | None
    roles: tuple[str, ...]
    permissions: tuple[str, ...]
    verification_mode: str


@dataclass(frozen=True)
class TokenVerificationResult:
    valid: bool
    claims: VerifiedClaims | None
    error: str | None = None


class TokenVerifier(Protocol):
    mode: str

    def verify(self, token: str) -> TokenVerificationResult: ...


def _split_csv(value: str | None) -> tuple[str, ...]:
    if not value:
        return ()
    return tuple(part.strip() for part in value.split(",") if part.strip())


def _header_value(headers: dict[str, str], *names: str) -> str | None:
    for name in names:
        value = headers.get(name)
        if value:
            return value
    return None


def _decode_unverified_jwt_payload(token: str) -> dict[str, object] | None:
    parts = token.split(".")
    if len(parts) != 3:
        return None

    payload = parts[1]
    padding = "=" * (-len(payload) % 4)
    try:
        decoded = base64.urlsafe_b64decode(payload + padding)
        parsed = json.loads(decoded.decode("utf-8"))
    except Exception:
        return None
    return parsed if isinstance(parsed, dict) else None


def _claims_value(payload: dict[str, object], *names: str) -> str | None:
    for name in names:
        value = payload.get(name)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def _claims_list(payload: dict[str, object], *names: str) -> tuple[str, ...]:
    for name in names:
        value = payload.get(name)
        if isinstance(value, list):
            return tuple(str(item).strip() for item in value if str(item).strip())
        if isinstance(value, str) and value.strip():
            if " " in value:
                return tuple(part.strip() for part in value.split(" ") if part.strip())
            if "," in value:
                return tuple(part.strip() for part in value.split(",") if part.strip())
            return (value.strip(),)
    return ()


def _claims_from_payload(
    payload: dict[str, object],
    *,
    verification_mode: str,
) -> VerifiedClaims:
    return VerifiedClaims(
        subject=_claims_value(payload, "sub", "oid", "preferred_username"),
        tenant_id=_claims_value(payload, "tenant_id", "tid"),
        user_id=_claims_value(payload, "user_id", "preferred_username", "oid", "sub"),
        project_id=_claims_value(payload, "project_id", "azp", "appid"),
        roles=_claims_list(payload, "roles", "role"),
        permissions=_claims_list(payload, "permissions", "scp", "scope"),
        verification_mode=verification_mode,
    )


@dataclass(frozen=True)
class UnverifiedJwtPayloadVerifier:
    mode: str = "jwt_payload_unverified"

    def verify(self, token: str) -> TokenVerificationResult:
        payload = _decode_unverified_jwt_payload(token)
        if payload is None:
            return TokenVerificationResult(
                valid=False,
                claims=None,
                error="token_payload_decode_failed",
            )
        return TokenVerificationResult(
            valid=True,
            claims=_claims_from_payload(payload, verification_mode=self.mode),
        )


@dataclass(frozen=True)
class EntraJwksPlaceholderVerifier:
    issuer: str | None
    audience: str | None
    jwks_url: str | None
    mode: str = "entra_jwks_placeholder"

    def verify(self, token: str) -> TokenVerificationResult:
        if not (self.issuer and self.audience and self.jwks_url):
            return TokenVerificationResult(
                valid=False,
                claims=None,
                error="entra_verifier_not_configured",
            )
        return TokenVerificationResult(
            valid=False,
            claims=None,
            error="entra_verifier_placeholder_not_implemented",
        )


@dataclass(frozen=True)
class Hs256JwtVerifier:
    secret: str | None
    issuer: str | None
    audience: str | None
    mode: str = "jwt_hs256"

    def verify(self, token: str) -> TokenVerificationResult:
        if not (self.secret and self.issuer and self.audience):
            return TokenVerificationResult(
                valid=False,
                claims=None,
                error="jwt_hs256_not_configured",
            )

        try:
            payload = jwt.decode(
                token,
                self.secret,
                algorithms=["HS256"],
                audience=self.audience,
                issuer=self.issuer,
            )
        except jwt_exceptions.ExpiredSignatureError:
            return TokenVerificationResult(
                valid=False,
                claims=None,
                error="token_expired",
            )
        except jwt_exceptions.InvalidAudienceError:
            return TokenVerificationResult(
                valid=False,
                claims=None,
                error="token_audience_invalid",
            )
        except jwt_exceptions.InvalidIssuerError:
            return TokenVerificationResult(
                valid=False,
                claims=None,
                error="token_issuer_invalid",
            )
        except jwt_exceptions.InvalidSignatureError:
            return TokenVerificationResult(
                valid=False,
                claims=None,
                error="token_signature_invalid",
            )
        except jwt_exceptions.DecodeError:
            return TokenVerificationResult(
                valid=False,
                claims=None,
                error="token_decode_failed",
            )
        except jwt_exceptions.InvalidTokenError:
            return TokenVerificationResult(
                valid=False,
                claims=None,
                error="token_invalid",
            )

        if not isinstance(payload, dict):
            return TokenVerificationResult(
                valid=False,
                claims=None,
                error="token_payload_invalid",
            )

        return TokenVerificationResult(
            valid=True,
            claims=_claims_from_payload(payload, verification_mode=self.mode),
        )


def resolve_token_verifier(
    *,
    mode: str,
    secret: str | None = None,
    issuer: str | None = None,
    audience: str | None = None,
    jwks_url: str | None = None,
) -> TokenVerifier:
    if mode == "jwt_hs256":
        return Hs256JwtVerifier(
            secret=secret,
            issuer=issuer,
            audience=audience,
        )
    if mode == "entra_jwks_placeholder":
        return EntraJwksPlaceholderVerifier(
            issuer=issuer,
            audience=audience,
            jwks_url=jwks_url,
        )
    return UnverifiedJwtPayloadVerifier()


def resolve_auth_context(
    *,
    headers: dict[str, str],
    fallback_request: QueryRequest,
    token_verifier: TokenVerifier | None = None,
) -> AuthContext:
    authorization = headers.get("authorization", "")
    token_present = authorization.lower().startswith("bearer ")
    bearer_token = authorization.split(" ", 1)[1].strip() if token_present and " " in authorization else ""
    auth_error = "bearer_token_missing" if token_present and not bearer_token else None
    verification = None
    if bearer_token:
        verification = (token_verifier or UnverifiedJwtPayloadVerifier()).verify(bearer_token)
        if not verification.valid:
            auth_error = verification.error or "token_verification_failed"
    claims = verification.claims if verification and verification.valid else None

    tenant_id = _header_value(headers, "x-auth-tenant-id", "x-tenant-id")
    user_id = _header_value(headers, "x-auth-user-id", "x-user-id")
    project_id = _header_value(headers, "x-auth-project-id", "x-project-id")
    roles = _split_csv(_header_value(headers, "x-auth-roles", "x-user-roles"))
    permissions = _split_csv(
        _header_value(headers, "x-auth-permissions", "x-user-permissions")
    )

    if claims:
        tenant_id = claims.tenant_id or tenant_id
        user_id = claims.user_id or user_id
        project_id = claims.project_id or project_id
        roles = claims.roles or roles
        permissions = claims.permissions or permissions

    using_headers = any((tenant_id, user_id, project_id, roles, permissions, token_present))

    if not using_headers:
        return AuthContext(
            tenant_id=fallback_request.tenant_id,
            user_id=fallback_request.user_id,
            roles=tuple(fallback_request.roles),
            permissions=tuple(fallback_request.permissions),
            project_id=fallback_request.project_id,
            auth_source="request_body_fallback",
            token_present=False,
            claims_subject=None,
            auth_error=None,
        )

    if token_present and auth_error:
        return AuthContext(
            tenant_id=tenant_id or fallback_request.tenant_id,
            user_id=user_id or fallback_request.user_id,
            roles=(),
            permissions=(),
            project_id=project_id or fallback_request.project_id,
            auth_source=f"bearer_error:{auth_error}",
            token_present=True,
            claims_subject=None,
            auth_error=auth_error,
        )

    auth_source = "headers"
    if claims:
        auth_source = claims.verification_mode

    return AuthContext(
        tenant_id=tenant_id or fallback_request.tenant_id,
        user_id=user_id or fallback_request.user_id,
        roles=roles or tuple(fallback_request.roles),
        permissions=permissions or tuple(fallback_request.permissions),
        project_id=project_id or fallback_request.project_id,
        auth_source=auth_source,
        token_present=token_present,
        claims_subject=claims.subject if claims else None,
        auth_error=None,
    )


def apply_auth_context(
    request: QueryRequest,
    auth_context: AuthContext,
) -> QueryRequest:
    return request.model_copy(
        update={
            "tenant_id": auth_context.tenant_id,
            "user_id": auth_context.user_id,
            "roles": list(auth_context.roles),
            "permissions": list(auth_context.permissions),
            "project_id": auth_context.project_id,
        }
    )


def apply_access_policy_context(
    auth_context: AuthContext,
    *,
    source_scope: str,
    rule_id: str | None,
) -> AuthContext:
    return replace(
        auth_context,
        authorized_source_scope=source_scope,
        access_policy_rule=rule_id,
    )
