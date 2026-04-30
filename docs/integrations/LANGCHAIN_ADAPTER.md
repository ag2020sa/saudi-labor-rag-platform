# LangChain Adapter

## Current Status

Adapter stub / recommended next path. LangChain is not a runtime dependency in the current demo.

## Recommended Use

Use LangChain only where it improves maintainability:

- Prompt templates for provider-specific generation.
- Composable retrieval and answer chains.
- Optional tracing hooks if LangSmith is introduced.

## Boundary

The current FastAPI pipeline should remain usable without LangChain.
