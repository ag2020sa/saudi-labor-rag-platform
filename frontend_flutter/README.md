# Flutter Web Client

Flutter web interface for the Saudi Labor Law & HR Compliance RAG Platform.

The client is designed as a focused Arabic-first business workflow rather than a generic chatbot UI. It presents platform readiness, source status, policy-safe query handling, citations, and audit-oriented answer metadata in a clean reviewable layout.

## Local Run

```bash
flutter pub get
flutter run -d chrome --dart-define=API_BASE_URL=http://localhost:8000
```

## Production Build

```bash
flutter build web --dart-define=API_BASE_URL=http://localhost:8000
```

The generated `build/` directory is intentionally ignored from the public repository.
