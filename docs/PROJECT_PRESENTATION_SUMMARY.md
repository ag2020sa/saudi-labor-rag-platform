# Project Presentation Summary

## Short LinkedIn / GitHub Description

Built an Arabic-first Saudi Labor Law RAG platform for HR and compliance teams. The system answers labor-law questions with grounded Arabic sources, citations, confidence signals, audit trails, access governance, and a polished Flutter Web experience.

## What The Project Demonstrates

- Arabic-first retrieval over Saudi labor-law source material.
- Domain-specific RAG instead of a generic chatbot.
- Query Admission Router that decides when to run retrieval and when to guide the user.
- Retrieval Confidence Gate that prevents weak or unrelated matches from becoming cited answers.
- Source-grounded answers with citations, provenance, confidence, and trace timeline.
- Role-aware UX for employee-facing use and compliance-admin operations.
- Audit, observability, access policy, background jobs, and Dockerized runtime.

## Best Interview Explanation

I designed the system as a governed RAG product, not just a text-generation demo. Before retrieval, the query goes through an admission layer that classifies greetings, out-of-scope questions, ambiguous workplace questions, and valid labor-law questions. Only valid domain questions enter retrieval. After retrieval, a confidence gate checks whether the returned sources are strong enough to support an answer. This reduces hallucination and prevents unrelated citations.

For valid labor-law questions, the pipeline returns a concise answer, supporting citations, answer provenance, confidence level, and a traceable audit event. For non-RAG cases, the UI shows a guided response instead of pretending there is a cited answer.

## Demo Flow

1. Open the app at `http://localhost:3000`.
2. Ask `كيف الحال`.
3. Show that the system handles greetings briefly without retrieval or citations.
4. Ask `كيف الطقس اليوم`.
5. Show that the system redirects out-of-scope requests.
6. Ask `وش وضعي؟`.
7. Show that the system asks for clarification instead of hallucinating.
8. Ask `مساء الخير، كم عدد أيام الإجازة السنوية؟`.
9. Show that the system enters RAG and returns a cited labor-law answer.

Screenshots and direct demo links are documented in `docs/DEMO_SCENARIOS.md`.

## Technical Stack

- Backend: FastAPI, Pydantic, Qdrant, Redis, Celery.
- Frontend: Flutter Web with Arabic-first UX.
- Retrieval: source-pack ingestion, chunking, indexing, and keyword/vector-style ranking.
- Governance: auth context, source-scope policy, audit log, observability summary.
- Runtime: Docker Compose with frontend, backend, worker, Redis, and Qdrant services.

## Validation Evidence

- Backend tests: `74 passed`.
- Frontend tests: `12 passed`.
- Docker Compose config: valid.
- Frontend container: healthy.
- API health: healthy.

## One-Line Architecture Pitch

An enterprise-style Arabic RAG platform that uses query admission, governed retrieval, confidence gating, citations, and auditability to answer Saudi labor-law questions safely and professionally.
