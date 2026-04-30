from __future__ import annotations

import json
import importlib.util
from pathlib import Path
from types import ModuleType
from typing import Any

from backend.app.tasks.celery_app import celery_app

PROJECT_ROOT = Path(__file__).resolve().parents[3]


def _load_script_module(module_name: str) -> ModuleType:
    module_path = PROJECT_ROOT / "scripts" / f"{module_name}.py"
    spec = importlib.util.spec_from_file_location(module_name, module_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Unable to load operational script: {module_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _count_statuses(results: list[dict[str, object]]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for item in results:
        status = str(item.get("status", "unknown"))
        counts[status] = counts.get(status, 0) + 1
    return counts


@celery_app.task(name="rag.fetch_raw_sources")
def fetch_raw_sources_task(refresh: bool = False) -> dict[str, Any]:
    module = _load_script_module("fetch_raw_sources")
    fetch_raw_sources = module.fetch_raw_sources

    results = fetch_raw_sources(refresh=refresh)
    return {
        "job_name": "fetch_raw_sources",
        "total": len(results),
        "status_counts": _count_statuses(results),
        "results": results,
    }


@celery_app.task(name="rag.extract_raw_sources")
def extract_raw_sources_task() -> dict[str, Any]:
    module = _load_script_module("extract_raw_sources")
    extract_raw_sources = module.extract_raw_sources

    results = extract_raw_sources()
    return {
        "job_name": "extract_raw_sources",
        "total": len(results),
        "status_counts": _count_statuses(results),
        "results": results,
    }


@celery_app.task(name="rag.build_source_pack")
def build_source_pack_task() -> dict[str, Any]:
    module = _load_script_module("build_source_pack")
    build_source_pack = module.build_source_pack
    source_pack_path = module.SOURCE_PACK_PATH

    payload = build_source_pack()
    source_pack_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return {
        "job_name": "build_source_pack",
        "document_count": payload["document_count"],
        "chunk_count": payload["chunk_count"],
        "source_pack_path": str(source_pack_path),
    }


@celery_app.task(name="rag.eval_rag_demo")
def eval_rag_demo_task() -> dict[str, Any]:
    module = _load_script_module("eval_rag_demo")
    eval_rag_demo_main = module.main

    exit_code = eval_rag_demo_main()
    return {
        "job_name": "eval_rag_demo",
        "passed": exit_code == 0,
        "exit_code": exit_code,
    }


@celery_app.task(name="rag.refresh_source_pack")
def refresh_source_pack_task(refresh: bool = False) -> dict[str, Any]:
    fetch_module = _load_script_module("fetch_raw_sources")
    extract_module = _load_script_module("extract_raw_sources")
    build_module = _load_script_module("build_source_pack")
    fetch_raw_sources = fetch_module.fetch_raw_sources
    extract_raw_sources = extract_module.extract_raw_sources
    build_source_pack = build_module.build_source_pack
    source_pack_path = build_module.SOURCE_PACK_PATH

    fetch_results = fetch_raw_sources(refresh=refresh)
    extract_results = extract_raw_sources()
    payload = build_source_pack()
    source_pack_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return {
        "job_name": "refresh_source_pack",
        "fetch": {
            "total": len(fetch_results),
            "status_counts": _count_statuses(fetch_results),
        },
        "extract": {
            "total": len(extract_results),
            "status_counts": _count_statuses(extract_results),
        },
        "build": {
            "document_count": payload["document_count"],
            "chunk_count": payload["chunk_count"],
            "source_pack_path": str(source_pack_path),
        },
    }


JOB_TASKS = {
    "fetch_raw_sources": fetch_raw_sources_task,
    "extract_raw_sources": extract_raw_sources_task,
    "build_source_pack": build_source_pack_task,
    "eval_rag_demo": eval_rag_demo_task,
    "refresh_source_pack": refresh_source_pack_task,
}
