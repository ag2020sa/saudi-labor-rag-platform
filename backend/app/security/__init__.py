"""Security helpers."""
from backend.app.security.auth import (
    REQUIRED_QUERY_PERMISSION,
    AuthContext,
    EntraJwksPlaceholderVerifier,
    Hs256JwtVerifier,
    TokenVerificationResult,
    UnverifiedJwtPayloadVerifier,
    VerifiedClaims,
    apply_access_policy_context,
    apply_auth_context,
    resolve_auth_context,
    resolve_token_verifier,
)
from backend.app.security.policy import (
    AccessPolicyDecision,
    AccessPolicyEngine,
    clear_access_policy_cache,
    load_access_policy,
)
from backend.app.security.policy_store import (
    AccessPolicyStore,
    AccessPolicyVersionRecord,
)

__all__ = [
    "AccessPolicyDecision",
    "AccessPolicyEngine",
    "AccessPolicyStore",
    "AccessPolicyVersionRecord",
    "AuthContext",
    "EntraJwksPlaceholderVerifier",
    "Hs256JwtVerifier",
    "REQUIRED_QUERY_PERMISSION",
    "TokenVerificationResult",
    "UnverifiedJwtPayloadVerifier",
    "VerifiedClaims",
    "apply_access_policy_context",
    "apply_auth_context",
    "clear_access_policy_cache",
    "load_access_policy",
    "resolve_auth_context",
    "resolve_token_verifier",
]
