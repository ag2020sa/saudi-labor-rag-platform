from __future__ import annotations

from fastapi.testclient import TestClient

from backend.app.api.routes import admin
from backend.app.main import app
from backend.app.tasks.jobs import JOB_TASKS


client = TestClient(app)


def _admin_headers() -> dict[str, str]:
    return {
        "X-Auth-User-Id": "admin-user",
        "X-Auth-Tenant-Id": "demo-tenant",
        "X-Auth-Project-Id": "saudi-labor-demo",
        "X-Auth-Roles": "compliance_officer",
        "X-Auth-Permissions": "audit:read,policy:read,policy:write,rag:query",
    }


def test_background_job_registry_contains_operational_jobs() -> None:
    assert {
        "fetch_raw_sources",
        "extract_raw_sources",
        "build_source_pack",
        "eval_rag_demo",
        "refresh_source_pack",
    }.issubset(JOB_TASKS)


def test_admin_background_job_catalog_requires_policy_read() -> None:
    response = client.get("/api/admin/jobs/catalog")
    assert response.status_code == 403
    assert response.json()["detail"] == "missing_required_permission:policy:read"


def test_admin_background_job_catalog_lists_available_jobs() -> None:
    response = client.get("/api/admin/jobs/catalog", headers=_admin_headers())
    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] >= 5
    assert any(item["job_name"] == "refresh_source_pack" for item in payload["jobs"])


def test_admin_background_job_run_submits_known_job(monkeypatch) -> None:
    class FakeResult:
        id = "job-123"
        status = "PENDING"

    class FakeTask:
        def apply_async(self, kwargs: dict[str, object]) -> FakeResult:
            assert kwargs == {"refresh": False}
            return FakeResult()

    monkeypatch.setitem(admin.JOB_TASKS, "fake_job", FakeTask())

    response = client.post(
        "/api/admin/jobs/run",
        headers=_admin_headers(),
        json={"job_name": "fake_job", "options": {"refresh": False}},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload == {
        "job_id": "job-123",
        "job_name": "fake_job",
        "status": "PENDING",
        "submitted": True,
    }


def test_admin_background_job_status_reports_result(monkeypatch) -> None:
    class FakeAsyncResult:
        id = "job-123"
        status = "SUCCESS"
        result = {"job_name": "fake_job", "passed": True}

        def ready(self) -> bool:
            return True

        def successful(self) -> bool:
            return True

        def failed(self) -> bool:
            return False

    monkeypatch.setattr(admin.celery_app, "AsyncResult", lambda _: FakeAsyncResult())

    response = client.get(
        "/api/admin/jobs/job-123?job_name=fake_job",
        headers=_admin_headers(),
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["job_id"] == "job-123"
    assert payload["job_name"] == "fake_job"
    assert payload["status"] == "SUCCESS"
    assert payload["ready"] is True
    assert payload["successful"] is True
    assert payload["result"]["passed"] is True
