from __future__ import annotations

from datetime import date
from pathlib import Path
import json
import re


ROOT = Path(__file__).resolve().parents[1]
REGISTRY_PATH = ROOT / "samples" / "saudi_labor_law" / "source_registry.json"
SOURCE_PACK_PATH = ROOT / "samples" / "saudi_labor_law" / "source_pack.json"
RAW_SOURCES_DIR = ROOT / "samples" / "saudi_labor_law" / "raw_sources"
ARABIC_RE = re.compile(r"[\u0600-\u06FF]")
SOURCE_KEYWORD_ALIASES: dict[str, list[str]] = {
    "annual-leave": [
        "annual leave",
        "annual leave entitlement",
        "paid annual leave",
        "الإجازة السنوية",
        "اجازة سنوية",
        "رصيد الإجازة",
        "ثلاثين يوم",
        "30 يوم",
    ],
    "holidays-and-leaves": [
        "official holidays",
        "eid holidays",
        "إجازة عيد",
        "اجازة عيد",
        "اليوم الوطني",
        "الأعياد الرسمية",
    ],
    "personal-leaves": [
        "personal leave",
        "marriage leave",
        "bereavement leave",
        "إجازة زواج",
        "اجازة زواج",
        "إجازة وفاة",
        "مولود جديد",
    ],
    "exam-leave": [
        "exam leave",
        "study leave",
        "إجازة اختبارات",
        "اجازة اختبارات",
        "إجازة امتحان",
        "ايام الاختبار",
    ],
    "sick-leave": [
        "sick leave policy",
        "medical leave",
        "إجازة مرضية",
        "اجازة مرضية",
        "تقرير طبي",
        "ثلاثة أرباع الأجر",
    ],
    "probation-period": [
        "probation period",
        "trial period",
        "فترة التجربة",
        "تمديد التجربة",
        "180 يوم",
        "90 يوم",
    ],
    "overtime-hours": [
        "overtime pay",
        "additional wage",
        "ساعات إضافية",
        "ساعات اضافية",
        "بدل إضافي",
        "50% زيادة",
    ],
    "women-leaves": [
        "maternity leave",
        "women workers rights",
        "إجازة وضع",
        "اجازة وضع",
        "إجازة أمومة",
        "ولادة",
        "إجازة عدة",
    ],
    "end-of-service-award": [
        "end of service award",
        "termination benefit",
        "مكافأة نهاية الخدمة",
        "نهاية الخدمة",
        "مستحقات نهاية الخدمة",
        "آخر أجر",
    ],
}
SOURCE_INTENT_TAGS: dict[str, list[str]] = {
    "annual-leave": ["annual_leave", "paid_leave"],
    "holidays-and-leaves": ["official_holidays", "eid_leave"],
    "personal-leaves": ["personal_leave", "marriage_leave", "bereavement_leave", "new_child"],
    "exam-leave": ["exam_leave", "study_leave"],
    "sick-leave": ["sick_leave", "medical_leave"],
    "probation-period": ["probation", "contract_trial"],
    "overtime-hours": ["overtime", "working_hours"],
    "women-leaves": ["maternity_leave", "women_workers_rights", "iddah_leave"],
    "end-of-service-award": ["end_of_service", "termination_benefits"],
}


def _read_extracted_excerpt(raw_dir: Path) -> str | None:
    extracted_path = raw_dir / "extracted.txt"
    if not extracted_path.exists():
        return None

    text = extracted_path.read_text(encoding="utf-8").strip()
    if len(text) < 80:
        return None
    arabic_chars = len(ARABIC_RE.findall(text))
    if arabic_chars < 40:
        return None
    return text[:1800]


def _normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _merge_keywords(source_id: str, keywords: list[str]) -> list[str]:
    merged = list(keywords) + SOURCE_KEYWORD_ALIASES.get(source_id, [])
    deduped: list[str] = []
    seen: set[str] = set()
    for keyword in merged:
        normalized = _normalize_text(str(keyword)).lower()
        if normalized and normalized not in seen:
            seen.add(normalized)
            deduped.append(_normalize_text(str(keyword)))
    return deduped


def _intent_tags_for_source(source_id: str) -> list[str]:
    return SOURCE_INTENT_TAGS.get(source_id, [])


def _build_hybrid_content(content_ar: str, official_excerpt: str | None) -> str:
    if not official_excerpt:
        return content_ar
    return (
        f"الملخص التشغيلي العربي:\n{content_ar}\n\n"
        f"المقتطف الرسمي العربي:\n{official_excerpt}"
    )


def _split_into_chunks(text: str, *, max_chars: int = 420) -> list[str]:
    cleaned = _normalize_text(text)
    if not cleaned:
        return []

    prepared = cleaned.replace("• ", "\n• ").replace("Article (", "\nArticle (")
    units = [
        _normalize_text(unit)
        for unit in re.split(r"\n+|(?<=[.!?؟])\s+", prepared)
        if _normalize_text(unit)
    ]

    chunks: list[str] = []
    current = ""
    for unit in units:
        candidate = f"{current} {unit}".strip() if current else unit
        if len(candidate) <= max_chars:
            current = candidate
            continue
        if current:
            chunks.append(current)
        current = unit

    if current:
        chunks.append(current)
    return chunks


def build_source_pack() -> dict[str, object]:
    registry = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
    entries = registry["entries"]

    documents: list[dict[str, object]] = []
    chunks: list[dict[str, object]] = []
    point_id = 1
    for entry in entries:
        source_id = str(entry["source_id"])
        raw_dir = RAW_SOURCES_DIR / source_id
        raw_html_path = raw_dir / "source.html"
        extracted_path = raw_dir / "extracted.txt"
        official_excerpt = _read_extracted_excerpt(raw_dir)
        content_ar = str(entry["content"]).strip()
        hybrid_content = _build_hybrid_content(content_ar, official_excerpt)
        document_chunks: list[dict[str, object]] = []
        enriched_keywords = _merge_keywords(source_id, list(entry["keywords"]))
        intent_tags = _intent_tags_for_source(source_id)

        sections = [
            ("content_ar", content_ar, "ar"),
        ]
        if official_excerpt:
            sections.append(("official_excerpt", official_excerpt, "ar"))

        for section_type, section_text, language in sections:
            for section_index, chunk_text in enumerate(_split_into_chunks(section_text)):
                chunk = {
                    "point_id": point_id,
                    "chunk_id": f"{source_id}:{section_type}:{section_index + 1}",
                    "chunk_index": section_index + 1,
                    "document_id": source_id,
                    "title": str(entry["title"]),
                    "source_url": str(entry["source_url"]),
                    "source_type": str(entry["source_type"]),
                    "official_source_name": str(entry["official_source_name"]),
                    "document_classification": str(entry["document_classification"]),
                    "jurisdiction": str(entry["jurisdiction"]),
                    "language": language,
                    "section_type": section_type,
                    "keywords": enriched_keywords,
                    "intent_tags": intent_tags,
                    "content_origin": (
                        "registry_curated_arabic"
                        if section_type == "content_ar"
                        else "official_extracted_snapshot"
                    ),
                    "content": chunk_text,
                    "search_text": (
                        f"{entry['title']} {' '.join(enriched_keywords)} {chunk_text}"
                    ).strip(),
                }
                chunks.append(chunk)
                document_chunks.append(chunk)
                point_id += 1

        documents.append(
            {
                "document_id": source_id,
                "title": str(entry["title"]),
                "source_type": str(entry["source_type"]),
                "source_url": str(entry["source_url"]),
                "official_source_name": str(entry["official_source_name"]),
                "document_classification": str(entry["document_classification"]),
                "jurisdiction": str(entry["jurisdiction"]),
                "language": str(entry["language"]),
                "retrieved_at": str(entry["retrieved_at"]),
                "version": str(entry["version"]),
                "keywords": enriched_keywords,
                "intent_tags": intent_tags,
                "raw_snapshot_available": raw_html_path.exists(),
                "normalized_snapshot_available": extracted_path.exists(),
                "official_excerpt_available": official_excerpt is not None,
                "official_excerpt": official_excerpt,
                "content_ar": content_ar,
                "hybrid_content": hybrid_content,
                "content_origin": "registry_curated_arabic",
                "content": content_ar,
                "chunk_count": len(document_chunks),
                "chunks": document_chunks,
            }
        )

    return {
        "domain": registry["domain"],
        "registry_version": registry["registry_version"],
        "built_at": date.today().isoformat(),
        "document_count": len(documents),
        "chunk_count": len(chunks),
        "documents": documents,
        "chunks": chunks,
    }


def main() -> int:
    payload = build_source_pack()
    SOURCE_PACK_PATH.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(
        f"Built {SOURCE_PACK_PATH.relative_to(ROOT)} "
        f"with {payload['document_count']} documents."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
