from __future__ import annotations

from scripts.build_source_pack import build_source_pack


def test_build_source_pack_contains_official_entries() -> None:
    payload = build_source_pack()
    assert payload["domain"] == "saudi_labor_law"
    assert payload["document_count"] >= 8
    assert payload["chunk_count"] > payload["document_count"]

    documents = payload["documents"]
    chunks = payload["chunks"]
    assert all(document["source_url"].startswith("https://") for document in documents)
    assert all("raw_snapshot_available" in document for document in documents)
    assert all("normalized_snapshot_available" in document for document in documents)
    assert all("official_excerpt_available" in document for document in documents)
    assert all("hybrid_content" in document for document in documents)
    assert all(document["chunk_count"] >= 1 for document in documents)
    assert all("content_origin" in document for document in documents)
    assert all("intent_tags" in document for document in documents)
    assert all("chunk_id" in chunk for chunk in chunks)
    assert all("section_type" in chunk for chunk in chunks)
    assert all("intent_tags" in chunk for chunk in chunks)
    assert all("/en/" not in document["source_url"] for document in documents)
    assert all(
        "صفحة المستفيد" not in (document.get("official_excerpt") or "")
        for document in documents
    )
    assert all(
        "جميع الحقوق محفوظة" not in (document.get("official_excerpt") or "")
        for document in documents
    )
    assert any(document["document_id"] == "annual-leave" for document in documents)
    assert any(document["document_id"] == "end-of-service-award" for document in documents)
