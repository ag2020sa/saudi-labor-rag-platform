# RAG Demo Evaluation

## Implemented Now

- `scripts/eval_rag_demo.py` runs a local demo evaluation.
- Backend tests validate guardrails, admission routing, provenance, answer formatting, and observability helpers.
- Flutter tests validate UI-facing parsing and core rendering.

## Recommended Next

- Add a curated evaluation set with expected citation IDs.
- Track retrieval precision and answer faithfulness.
- Add RAGAS-style scoring as a separate optional evaluation dependency.

## Future Enterprise Extension

- Continuous evaluation before deployment.
- Human-reviewed gold datasets.
- Drift monitoring for source-pack updates.
