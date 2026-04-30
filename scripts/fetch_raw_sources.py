from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import json
import sys
from urllib.parse import urlparse, urlunparse

import httpx


ROOT = Path(__file__).resolve().parents[1]
REGISTRY_PATH = ROOT / "samples" / "saudi_labor_law" / "source_registry.json"
RAW_SOURCES_DIR = ROOT / "samples" / "saudi_labor_law" / "raw_sources"


def fetch_raw_sources(refresh: bool = False) -> list[dict[str, object]]:
    registry = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
    entries = registry["entries"]
    RAW_SOURCES_DIR.mkdir(parents=True, exist_ok=True)

    results: list[dict[str, object]] = []
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (X11; Linux x86_64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/124.0 Safari/537.36"
        )
    }
    timeout = httpx.Timeout(connect=10.0, read=30.0, write=20.0, pool=10.0)

    with httpx.Client(headers=headers, timeout=timeout, follow_redirects=True) as client:
        for entry in entries:
            source_id = str(entry["source_id"])
            source_dir = RAW_SOURCES_DIR / source_id
            html_path = source_dir / "source.html"
            metadata_path = source_dir / "metadata.json"
            source_dir.mkdir(parents=True, exist_ok=True)

            if html_path.exists() and metadata_path.exists() and not refresh:
                results.append(
                    {
                        "source_id": source_id,
                        "status": "skipped_existing",
                        "html_path": str(html_path.relative_to(ROOT)),
                    }
                )
                continue

            try:
                response = _fetch_with_fallback(client, str(entry["source_url"]))
                html_path.write_text(response.text, encoding="utf-8")

                metadata = {
                    "source_id": source_id,
                    "title": entry["title"],
                    "source_url": entry["source_url"],
                    "fetched_at": datetime.now(timezone.utc).isoformat(),
                    "status_code": response.status_code,
                    "final_url": str(response.url),
                    "content_type": response.headers.get("content-type", ""),
                    "html_path": str(html_path.relative_to(ROOT)),
                }
                metadata_path.write_text(
                    json.dumps(metadata, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8",
                )
                results.append(
                    {
                        "source_id": source_id,
                        "status": "fetched",
                        "html_path": str(html_path.relative_to(ROOT)),
                    }
                )
            except Exception as exc:
                metadata = {
                    "source_id": source_id,
                    "title": entry["title"],
                    "source_url": entry["source_url"],
                    "fetched_at": datetime.now(timezone.utc).isoformat(),
                    "error": f"{type(exc).__name__}: {exc}",
                }
                metadata_path.write_text(
                    json.dumps(metadata, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8",
                )
                results.append(
                    {
                        "source_id": source_id,
                        "status": "fetch_failed",
                        "error": metadata["error"],
                    }
                )

    return results


def _fetch_with_fallback(client: httpx.Client, source_url: str) -> httpx.Response:
    attempts = [source_url]
    parsed = urlparse(source_url)
    if parsed.netloc == "prod.hrsd.gov.sa":
        attempts.append(
            urlunparse(parsed._replace(netloc="www.hrsd.gov.sa"))
        )

    last_exc: Exception | None = None
    for url in attempts:
        try:
            response = client.get(url)
            response.raise_for_status()
            return response
        except Exception as exc:
            last_exc = exc

    assert last_exc is not None
    raise last_exc


def main(argv: list[str]) -> int:
    refresh = "--refresh" in argv
    results = fetch_raw_sources(refresh=refresh)
    fetched = sum(1 for item in results if item["status"] == "fetched")
    skipped = sum(1 for item in results if item["status"] == "skipped_existing")
    failed = sum(1 for item in results if item["status"] == "fetch_failed")
    print(f"Fetched: {fetched}, Skipped: {skipped}, Failed: {failed}, Total: {len(results)}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
