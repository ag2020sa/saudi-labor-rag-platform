from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
import json
from pathlib import Path

from backend.app.security.auth import AuthContext


@dataclass(frozen=True)
class AccessPolicyDecision:
    allowed: bool
    reason: str
    rule_id: str | None = None


@dataclass(frozen=True)
class AccessPolicyEngine:
    payload: dict[str, object]

    @classmethod
    def from_file(cls, path: Path) -> "AccessPolicyEngine":
        return cls(payload=json.loads(path.read_text(encoding="utf-8")))

    @classmethod
    def from_payload(cls, payload: dict[str, object]) -> "AccessPolicyEngine":
        return cls(payload=payload)

    def validate(self) -> list[str]:
        errors: list[str] = []
        tenants = self.payload.get("tenants", {})
        if not isinstance(tenants, dict):
            return ["tenants_must_be_object"]

        for tenant_id, tenant_policy in tenants.items():
            if not isinstance(tenant_policy, dict):
                errors.append(f"tenant_policy_invalid:{tenant_id}")
                continue
            projects = tenant_policy.get("projects", {})
            if not isinstance(projects, dict):
                errors.append(f"projects_invalid:{tenant_id}")
                continue

            for project_id, project_policy in projects.items():
                if not isinstance(project_policy, dict):
                    errors.append(f"project_policy_invalid:{tenant_id}:{project_id}")
                    continue
                source_scopes = project_policy.get("source_scopes", [])
                if not isinstance(source_scopes, list) or not all(
                    isinstance(item, str) and item.strip() for item in source_scopes
                ):
                    errors.append(f"source_scopes_invalid:{tenant_id}:{project_id}")
                allowed_roles = project_policy.get("allowed_roles", [])
                if allowed_roles and (
                    not isinstance(allowed_roles, list)
                    or not all(isinstance(item, str) and item.strip() for item in allowed_roles)
                ):
                    errors.append(f"allowed_roles_invalid:{tenant_id}:{project_id}")
        return errors

    def summarize(self) -> dict[str, object]:
        tenants = self.payload.get("tenants", {})
        tenant_summaries: list[dict[str, object]] = []
        project_count = 0
        scope_count = 0

        if isinstance(tenants, dict):
            for tenant_id, tenant_policy in tenants.items():
                projects_payload = (
                    tenant_policy.get("projects", {})
                    if isinstance(tenant_policy, dict)
                    else {}
                )
                project_summaries: list[dict[str, object]] = []
                if isinstance(projects_payload, dict):
                    for project_id, project_policy in projects_payload.items():
                        if not isinstance(project_policy, dict):
                            continue
                        scopes = [
                            str(item)
                            for item in project_policy.get("source_scopes", [])
                            if isinstance(item, str) and item.strip()
                        ]
                        roles = [
                            str(item)
                            for item in project_policy.get("allowed_roles", [])
                            if isinstance(item, str) and item.strip()
                        ]
                        project_summaries.append(
                            {
                                "project_id": str(project_id),
                                "source_scopes": scopes,
                                "allowed_roles": roles,
                            }
                        )
                        project_count += 1
                        scope_count += len(scopes)
                tenant_summaries.append(
                    {
                        "tenant_id": str(tenant_id),
                        "projects": project_summaries,
                    }
                )

        return {
            "version": str(self.payload.get("version", "unknown")),
            "default_action": str(self.payload.get("default_action", "deny")),
            "tenant_count": len(tenant_summaries),
            "project_count": project_count,
            "source_scope_count": scope_count,
            "tenants": tenant_summaries,
            "validation_errors": self.validate(),
        }

    def evaluate(self, *, auth_context: AuthContext, source_scope: str) -> AccessPolicyDecision:
        tenants = self.payload.get("tenants", {})
        if not isinstance(tenants, dict):
            return AccessPolicyDecision(
                allowed=False,
                reason="policy_structure_invalid",
            )

        tenant_policy = tenants.get(auth_context.tenant_id)
        if not isinstance(tenant_policy, dict):
            return AccessPolicyDecision(
                allowed=False,
                reason="tenant_not_allowed",
            )

        projects = tenant_policy.get("projects", {})
        if not isinstance(projects, dict):
            return AccessPolicyDecision(
                allowed=False,
                reason="policy_structure_invalid",
            )

        project_policy = projects.get(auth_context.project_id)
        if not isinstance(project_policy, dict):
            return AccessPolicyDecision(
                allowed=False,
                reason="project_not_allowed",
            )

        source_scopes = project_policy.get("source_scopes", [])
        if not isinstance(source_scopes, list) or source_scope not in source_scopes:
            return AccessPolicyDecision(
                allowed=False,
                reason="source_scope_not_allowed",
            )

        allowed_roles = project_policy.get("allowed_roles", [])
        if allowed_roles:
            if not isinstance(allowed_roles, list):
                return AccessPolicyDecision(
                    allowed=False,
                    reason="policy_structure_invalid",
                )
            if not set(auth_context.roles).intersection(str(role) for role in allowed_roles):
                return AccessPolicyDecision(
                    allowed=False,
                    reason="role_not_allowed",
                )

        return AccessPolicyDecision(
            allowed=True,
            reason="allowed",
            rule_id=f"{auth_context.tenant_id}:{auth_context.project_id}:{source_scope}",
        )


@lru_cache(maxsize=8)
def load_access_policy(path: str) -> AccessPolicyEngine:
    return AccessPolicyEngine.from_file(Path(path))


def clear_access_policy_cache() -> None:
    load_access_policy.cache_clear()
