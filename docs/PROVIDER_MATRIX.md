# Provider Matrix

The machine-readable provider matrix lives in `config/provider_matrix.json`.

## Implemented Now

- `mock`: deterministic local provider and current default.
- `ollama`: optional local LLM path for Qwen2.5-style local generation.

## Recommended Next

- `openai`
- `groq`
- `gemini`

These are documented provider paths only. They are not active runtime providers in this release.

## Future Enterprise Extension

- `azure-openai`
- `bedrock`
- `vertex-ai`

These are future deployment paths and should not be described as implemented.
