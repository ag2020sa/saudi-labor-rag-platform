# RAG Tools Implementation Playbook

## Implemented Now

- Query admission runs before retrieval to separate greetings, out-of-scope requests, ambiguous workplace questions, and valid Saudi labor-law questions.
- Retrieval uses the Saudi labor source pack and Qdrant-backed search.
- The answer pipeline returns citations, provenance, confidence, trace metadata, and audit snapshots.
- Evaluation is available through `scripts/eval_rag_demo.py`.

## Recommended Next

- Add a small LLM intent classifier for gray-area admission decisions.
- Add RAGAS-style retrieval/answer metrics.
- Add managed embedding and provider adapters behind the existing boundaries.
- Add richer regression sets for annual leave, end-of-service award, probation, overtime, and sick leave.

## Future Enterprise Extension

- Human-in-the-loop review for high-risk answers.
- Multi-tenant policy controls.
- Managed observability and trace dashboards.
- Enterprise deployment with identity, secrets, and retention policies.
