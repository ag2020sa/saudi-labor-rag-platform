from __future__ import annotations

from pathlib import Path
import json
import re

from bs4 import BeautifulSoup


ROOT = Path(__file__).resolve().parents[1]
REGISTRY_PATH = ROOT / "samples" / "saudi_labor_law" / "source_registry.json"
RAW_SOURCES_DIR = ROOT / "samples" / "saudi_labor_law" / "raw_sources"
ARABIC_RE = re.compile(r"[\u0600-\u06FF]")
NOISE_MARKERS = (
    "skip to main content",
    "toggle navigation menu",
    "جميع الحقوق محفوظة",
    "كيف تتحقق",
    "خصص تجربتك",
    "آخر المقالات",
    "صفحة المستفيد",
    "موقع حكومي رسمي",
    "الاستراتيجيات والسياسات والأنظمة",
)
GENERIC_SIGNAL_TOKENS = {
    "العامل",
    "العمل",
    "عمل",
    "إجازة",
    "اجازة",
    "الإجازة",
    "الوزارة",
    "نظام",
    "الخدمة",
    "صاحب",
    "شروط",
    "ظروفه",
    "استحقاق",
    "الأجر",
    "اجر",
    "مدفوعة",
    "للعمال",
}
LOW_VALUE_SEGMENT_MARKERS = (
    "وزارة الموارد البشرية والتنمية الاجتماعية",
    "شروط العمل وظروفه",
    "نهاية الخدمة |",
    "ماهو النظام المعتمد",
    "الصحة والسلامة في بيئة العمل",
    "حاسبة مكافأة نهاية الخدمة",
)
SOURCE_SPECIFIC_RULES: dict[str, dict[str, object]] = {
    "probation-period": {
        "phrases": ["تحت التجربة", "فترة تجربة"],
        "max_segments": 1,
    },
    "overtime-hours": {
        "phrases": ["أجراً إضافيًّا عن ساعات العمل الإضافية", "سبعمائة وعشرين ساعة"],
        "max_segments": 2,
    },
    "women-leaves": {
        "phrases": ["إجازة وضع", "إجازة عدة"],
        "max_segments": 2,
    },
    "end-of-service-award": {
        "phrases": ["مكافأة نهاية الخدمة", "موعد استحقاقها", "العلاقة التعاقدية"],
        "max_segments": 1,
    },
}


def _normalize_whitespace(text: str) -> str:
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def _strip_date_prefix(text: str) -> str:
    text = re.sub(
        r"^\d{4}/\d{2}/\d{2}(?:\s*-\s*\d{2}:\d{2}\s*(?:AM|PM))?(?:\s*Saudi Arabia Time)?\s*",
        "",
        text,
        flags=re.IGNORECASE,
    )
    return text.strip()


def _extract_relevant_body(text: str) -> str:
    marker = "Last Modified Date:"
    if marker in text:
        tail = text[text.rfind(marker) + len(marker):].strip()
        tail = _strip_date_prefix(tail)
        if tail:
            return tail

    title_markers = [
        "Loading...",
        "Article (151):",
        "• ",
    ]
    for title_marker in title_markers:
        if title_marker in text:
            candidate = text[text.find(title_marker):].strip()
            if title_marker == "Loading...":
                candidate = candidate[len(title_marker):].strip()
            if candidate:
                return candidate

    return text


def _arabic_char_count(text: str) -> int:
    return len(ARABIC_RE.findall(text))


def _signal_variants(token: str) -> list[str]:
    variants = [token]
    if token.startswith("ال") and len(token) > 4:
        variants.append(token[2:])
    return variants


def _keyword_signals(entry: dict[str, object]) -> tuple[list[str], list[str]]:
    raw_signals = [str(entry.get("title", ""))]
    raw_signals.extend(str(keyword) for keyword in entry.get("keywords", []))

    phrase_signals: list[str] = []
    token_signals: list[str] = []
    seen: set[str] = set()
    seen_tokens: set[str] = set()
    for item in raw_signals:
        phrase = _normalize_whitespace(item).lower()
        if len(phrase) >= 4 and phrase not in seen:
            seen.add(phrase)
            phrase_signals.append(phrase)
        for token in re.split(r"[^\w\u0600-\u06FF]+", item):
            cleaned = token.strip().lower()
            if len(cleaned) < 3:
                continue
            for variant in _signal_variants(cleaned):
                if variant in GENERIC_SIGNAL_TOKENS:
                    continue
                if variant not in seen_tokens:
                    seen_tokens.add(variant)
                    token_signals.append(variant)
    return phrase_signals, token_signals


def _extract_candidate_segments(html: str) -> list[str]:
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript", "svg"]):
        tag.decompose()

    text = soup.get_text(separator="\n", strip=True)
    segments = [
        _normalize_whitespace(segment)
        for segment in re.split(r"\n+|•", text)
        if _normalize_whitespace(segment)
    ]
    return segments


def _extract_source_specific_segments(html: str, entry: dict[str, object]) -> str:
    rule = SOURCE_SPECIFIC_RULES.get(str(entry.get("source_id", "")))
    if not rule:
        return ""

    soup = BeautifulSoup(html, "html.parser")
    paragraphs = [
        _normalize_whitespace(p.get_text(" ", strip=True))
        for p in soup.find_all("p")
        if _normalize_whitespace(p.get_text(" ", strip=True))
    ]
    phrases = [str(item) for item in rule.get("phrases", [])]
    max_segments = int(rule.get("max_segments", 1))

    chosen: list[str] = []
    seen: set[str] = set()
    for paragraph in paragraphs:
        if _is_low_value_segment(paragraph):
            continue
        if _arabic_char_count(paragraph) < 20:
            continue
        if not any(phrase in paragraph for phrase in phrases):
            continue
        normalized = paragraph.lower()
        if normalized in seen:
            continue
        seen.add(normalized)
        chosen.append(paragraph)
        if len(chosen) >= max_segments:
            break

    return " • ".join(chosen)


def _score_segment(
    segment: str,
    phrase_signals: list[str],
    token_signals: list[str],
) -> tuple[int, int, int, int]:
    normalized = segment.lower()
    if any(marker in normalized for marker in NOISE_MARKERS):
        return (-1, -1, -1, -1)
    phrase_hits = sum(1 for signal in phrase_signals if signal and signal in normalized)
    token_hits = sum(1 for signal in token_signals if signal and signal in normalized)
    arabic_chars = _arabic_char_count(segment)
    return (phrase_hits, token_hits, -len(segment), arabic_chars)


def _is_low_value_segment(segment: str) -> bool:
    normalized = _normalize_whitespace(segment)
    if not normalized:
        return True
    lowered = normalized.lower()
    if any(marker in lowered for marker in NOISE_MARKERS):
        return True
    if any(marker in normalized for marker in LOW_VALUE_SEGMENT_MARKERS) and len(normalized) < 180:
        return True
    if normalized.endswith("وزارة الموارد البشرية والتنمية الاجتماعية") and len(normalized) < 180:
        return True
    return False


def _extract_targeted_segments(html: str, entry: dict[str, object]) -> str:
    phrase_signals, token_signals = _keyword_signals(entry)
    segments = _extract_candidate_segments(html)

    ranked = sorted(
        segments,
        key=lambda segment: _score_segment(segment, phrase_signals, token_signals),
        reverse=True,
    )

    chosen: list[str] = []
    seen: set[str] = set()
    for segment in ranked:
        normalized = segment.lower()
        phrase_hits, token_hits, _, arabic_chars = _score_segment(
            segment,
            phrase_signals,
            token_signals,
        )
        if _is_low_value_segment(segment):
            continue
        if arabic_chars < 20:
            continue
        if phrase_hits <= 0 and token_hits <= 0:
            continue
        if phrase_hits == 0 and token_hits < 2 and len(chosen) >= 1:
            continue
        if normalized in seen:
            continue
        seen.add(normalized)
        chosen.append(segment)
        if len(chosen) >= 2:
            break

    if chosen:
        return " • ".join(chosen)

    return ""


def _extract_text_from_html(html: str, entry: dict[str, object] | None = None) -> str:
    if entry is not None:
        source_specific = _extract_source_specific_segments(html, entry)
        if source_specific:
            return source_specific
        targeted = _extract_targeted_segments(html, entry)
        return targeted

    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript", "svg"]):
        tag.decompose()
    text = _normalize_whitespace(soup.get_text(separator=" ", strip=True))
    return _extract_relevant_body(text)


def extract_raw_sources() -> list[dict[str, object]]:
    registry = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
    entries = registry["entries"]
    results: list[dict[str, object]] = []

    for entry in entries:
        source_id = str(entry["source_id"])
        source_dir = RAW_SOURCES_DIR / source_id
        html_path = source_dir / "source.html"
        extracted_path = source_dir / "extracted.txt"
        metadata_path = source_dir / "extracted.json"

        if not html_path.exists():
            results.append({"source_id": source_id, "status": "missing_html"})
            continue

        html = html_path.read_text(encoding="utf-8")
        extracted_text = _extract_text_from_html(html, entry)
        extracted_path.write_text(extracted_text + "\n", encoding="utf-8")

        metadata = {
            "source_id": source_id,
            "source_url": entry["source_url"],
            "extracted_char_count": len(extracted_text),
            "excerpt_preview": extracted_text[:280],
            "extracted_path": str(extracted_path.relative_to(ROOT)),
        }
        metadata_path.write_text(
            json.dumps(metadata, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        results.append(
            {
                "source_id": source_id,
                "status": "extracted",
                "extracted_char_count": len(extracted_text),
            }
        )

    return results


def main() -> int:
    results = extract_raw_sources()
    extracted = sum(1 for item in results if item["status"] == "extracted")
    missing = sum(1 for item in results if item["status"] == "missing_html")
    print(f"Extracted: {extracted}, Missing HTML: {missing}, Total: {len(results)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
