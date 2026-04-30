from __future__ import annotations

from fastapi.testclient import TestClient

from backend.app.main import app


def main() -> int:
    with TestClient(app) as client:
        response = client.post(
            "/api/rag/query",
            json={
                "query": "كم عدد ايام الاجازة السنوية بعد خمس سنوات خدمة؟",
                "tenant_id": "demo-tenant",
                "user_id": "qa-user",
                "roles": ["hr_officer"],
                "permissions": ["rag:query"],
                "project_id": "saudi-labor-demo",
                "source_scope": "saudi_labor_law",
            },
        )
        response.raise_for_status()
        payload = response.json()

    citation_ids = {citation["document_id"] for citation in payload["citations"]}
    answer_text = payload["answer"]
    ok = (
        payload["status"] == "ok"
        and "annual-leave" in citation_ids
        and ("ثلاثين" in answer_text or "30" in answer_text)
    )
    print("RESULT=PASS" if ok else "RESULT=FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
