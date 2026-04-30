# Observability

## Implemented Now

- Audit event IDs and trace IDs.
- Audit summaries for status, provider, access reason, source scope, tenant, and project.
- Frontend trace timeline for answer composition and guidance decisions.
- Background job status inspection.

## Recommended Next

- OpenTelemetry spans around admission, retrieval, reranking, generation, and audit write.
- LangSmith tracing for chain-level debugging if LangChain is introduced.
- Dashboards for latency, retrieval quality, blocked requests, and provider errors.

## Future Enterprise Extension

- Alerting on failed ingestion, degraded retrieval, or policy errors.
- Long-term metrics storage.
- SLO dashboards for frontend and backend runtime.
