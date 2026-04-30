# Runbook

## Local Backend

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -e '.[dev]'
LLM_PROVIDER=mock EMBEDDING_PROVIDER=hash EMBEDDING_MODEL=hash-384 uvicorn backend.app.main:app --reload
```

## Local Frontend

```bash
cd frontend_flutter
"$HOME/.local/flutter/bin/flutter" pub get
"$HOME/.local/flutter/bin/flutter" run -d chrome --web-port 3000
```

## Docker Compose

```bash
cp .env.example .env
cd frontend_flutter && "$HOME/.local/flutter/bin/flutter" build web && cd ..
docker compose up --build
```

## Validation

```bash
pytest -q
cd frontend_flutter && "$HOME/.local/flutter/bin/flutter" test && "$HOME/.local/flutter/bin/flutter" build web
```
