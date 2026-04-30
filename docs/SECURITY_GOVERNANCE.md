# Security And Governance

## Implemented Now

- Permission enforcement for `rag:query`.
- Source-scope access policy checks.
- Prompt-injection marker guardrail.
- Basic PII redaction for email, phone, and simple ID patterns.
- Query admission before retrieval.
- Retrieval confidence gate before answer generation.
- Audit logging for successful, blocked, denied, and policy-related events.

## Recommended Next

- Stronger semantic prompt-injection detection.
- Signed JWT verification for production environments.
- Managed secret storage.
- More granular role-based views and actions.

## Future Enterprise Extension

- Entra ID / JWKS validation.
- Data retention policies.
- Compliance export workflow.
- Human approval queues for high-risk answers.
