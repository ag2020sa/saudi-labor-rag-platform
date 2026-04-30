from __future__ import annotations

from celery import Celery

from backend.app.core.settings import settings


celery_app = Celery(
    "secure_arabic_enterprise_rag",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
    include=["backend.app.tasks.jobs"],
)

celery_app.conf.update(
    task_track_started=True,
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="Asia/Riyadh",
    enable_utc=True,
    task_always_eager=settings.celery_task_always_eager,
    task_store_eager_result=True,
)
