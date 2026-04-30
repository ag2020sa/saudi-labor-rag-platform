# Saudi Labor Law & HR Compliance RAG Platform

Arabic-first RAG platform for Saudi labor-law and HR compliance workflows with Flutter, FastAPI, Qdrant, citations, audit logging, governance, and local/managed LLM support.

![Flutter](https://img.shields.io/badge/Flutter-Web-02569B)
![FastAPI](https://img.shields.io/badge/FastAPI-Backend-009688)
![Qdrant](https://img.shields.io/badge/Qdrant-Retrieval-DC244C)
![Ollama](https://img.shields.io/badge/Ollama%20%2F%20Qwen2.5-Local%20LLM-222222)
![RAG](https://img.shields.io/badge/RAG-Source%20Grounded-0E6B52)
![Citations](https://img.shields.io/badge/Citations-Enabled-C79B45)
![Audit](https://img.shields.io/badge/Audit-Logged-36454F)
![Evaluation](https://img.shields.io/badge/Evaluation-Demo%20Gate-6A5ACD)
![CI](https://img.shields.io/badge/CI-GitHub%20Actions-2088FF)

## What This Project Is

This repository is a portfolio-ready implementation slice of an Arabic-first RAG product for Saudi labor-law and HR compliance use cases. It is designed to show how a domain-specific assistant should behave before, during, and after retrieval:

- It handles greetings and out-of-scope questions without forcing unrelated citations.
- It asks for clarification when the workplace question is too vague.
- It runs retrieval only for valid Saudi labor-law questions.
- It returns concise Arabic answers with citations, provenance, confidence, and audit metadata.

The code is intentionally demo-friendly, but the architecture separates what is implemented now from recommended production extensions and future enterprise capabilities.

## Current Runnable Demo

The current demo includes:

- FastAPI backend with health, source status, RAG query, audit, observability, policy, and background-job endpoints.
- Flutter Web frontend with an Arabic-first guided workflow.
- Qdrant-backed retrieval with local fallback behavior.
- Deterministic `mock` provider for repeatable demos and tests.
- Optional local Ollama/Qwen2.5 generation path.
- Query Admission Router before retrieval.
- Retrieval Confidence Gate before answer generation.
- Citation, confidence, provenance, and trace metadata.
- Audit logging and source-scope governance.
- Docker Compose runtime for frontend, backend, worker, Redis, and Qdrant.

## Architecture

![Architecture](docs/screenshots/final_target_architecture_4k.png)

This diagram shows the current working demo plus recommended production extensions. Green = implemented now, Orange = recommended next, Blue = future enterprise extension.

## Implemented Now

- Arabic-first source pack for selected Saudi labor-law topics.
- FastAPI API layer and Pydantic response models.
- Qdrant retrieval path with ranking and source-pack loading.
- Query admission for `greeting_only`, `out_of_scope`, `ambiguous_labor_question`, `mixed_labor_query`, and `labor_law_query`.
- Retrieval confidence gate to avoid weak-source answers.
- Prompt-injection marker guardrail and simple PII redaction.
- Audit event logging with answer snapshots and retrieval metadata.
- Source-scope access policy checks.
- Compliance-admin views for audit, observability, policy, and background jobs.
- Flutter Web product UI with Arabic typography, guided responses, citations, and progressive technical details.
- Docker Compose runtime and CI workflow.

## Recommended Next

- Replace or augment the current admission router with a small LLM classifier for gray-area intent routing.
- Add managed LLM providers behind the existing provider boundary.
- Add managed embeddings instead of the current hash/local demo embedding path.
- Add LangChain adapter usage for chain composition where it improves maintainability.
- Add LangGraph workflow for multi-step review, escalation, or policy-agent scenarios.
- Add LlamaIndex adapter for alternative indexing/query workflows.
- Add LangSmith or OpenTelemetry-backed tracing dashboards.
- Add a larger human-reviewed evaluation set and automated regression thresholds.

## Future Enterprise Extension

- Entra ID / enterprise identity integration through JWKS validation.
- Production secret management and environment isolation.
- Managed vector database and object storage.
- Approval workflows for legal/compliance review.
- Multi-tenant policy administration.
- Data retention and audit export policies.
- Monitoring, alerting, and SLO dashboards.
- CI/CD deployment to a managed cloud runtime.

## Local Run

Create and install the Python environment:

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -e '.[dev]'
```

Run the backend:

```bash
LLM_PROVIDER=mock EMBEDDING_PROVIDER=hash EMBEDDING_MODEL=hash-384 \
uvicorn backend.app.main:app --reload
```

Run the frontend:

```bash
cd frontend_flutter
"$HOME/.local/flutter/bin/flutter" pub get
"$HOME/.local/flutter/bin/flutter" run -d chrome --web-port 3000
```

The frontend calls `http://127.0.0.1:8000` by default.

## Docker Compose Run

```bash
cp .env.example .env
cd frontend_flutter
"$HOME/.local/flutter/bin/flutter" build web
cd ..
docker compose up --build
```

Useful local URLs:

- Frontend: `http://localhost:3000`
- Backend health: `http://localhost:8000/health`
- Source status: `http://localhost:8000/api/sources/saudi-labor/status`
- Qdrant: `http://localhost:6333`

Optional Ollama path:

```bash
cp .env.ollama.example .env
docker compose --profile ollama up --build
docker compose --profile ollama exec ollama ollama pull qwen2.5:7b-instruct
```

## Evaluation Gate

Run the core validation flow:

```bash
pytest -q
python3 scripts/eval_rag_demo.py
cd frontend_flutter
"$HOME/.local/flutter/bin/flutter" test
"$HOME/.local/flutter/bin/flutter" build web
```

The demo evaluation verifies that the RAG pipeline can answer representative Saudi labor-law questions with citations and expected metadata.

## Security And Governance

Implemented demo controls:

- Permission check for `rag:query`.
- Source-scope policy enforcement.
- Query admission before retrieval.
- Prompt-injection marker blocking.
- Basic PII redaction before audit storage.
- Audit logging for successful, blocked, and denied requests.

Safe limitation: this is not a production legal system. It is a portfolio-grade implementation slice that demonstrates architecture, governance, and product behavior.

## Project Structure

```text
backend/                  FastAPI backend, pipeline, security, storage, jobs
frontend_flutter/         Flutter Web UI
samples/saudi_labor_law/  Public-safe sample source registry and source pack
scripts/                  Source-pack and evaluation scripts
tests/                    Backend tests
config/                   Provider matrix, tool catalog, access policy
docs/                     Architecture, governance, integrations, portfolio docs
docs/screenshots/         Architecture and demo screenshots
.github/workflows/        CI validation workflow
```

## Screenshots

Guided RAG workflow:

![Guided RAG workflow](docs/screenshots/flutter_guided_rag_workflow.png)

Demo scenarios are documented in [docs/DEMO_SCENARIOS.md](docs/DEMO_SCENARIOS.md).

## Safe Claims And Limitations

- The default provider is deterministic `mock` for reliable local validation.
- Ollama/Qwen2.5 is implemented as an optional local provider path.
- OpenAI, Groq, Gemini, Azure OpenAI, Bedrock, and Vertex AI are documented as recommended or future provider paths unless implemented in code.
- LangChain, LangGraph, and LlamaIndex are documented as adapter stubs or recommended next integrations, not runtime dependencies.
- The source pack is a curated demo corpus, not an exhaustive legal database.
- Answers are research aids and must be reviewed for real legal or HR decisions.

## Legal Disclaimer

This project is a research and portfolio demo for information retrieval over Saudi labor-law materials. It is not legal advice and should not be used as a substitute for qualified legal review.
