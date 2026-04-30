from __future__ import annotations

import hashlib
from math import sqrt
import re


VECTOR_SIZE = 96
TOKEN_RE = re.compile(r"[\w\u0600-\u06FF]+", re.UNICODE)
ARABIC_DIACRITICS_RE = re.compile(r"[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED]")
EDGE_NON_TOKEN_RE = re.compile(r"^[^\w\u0600-\u06FF]+|[^\w\u0600-\u06FF]+$")
EDGE_PUNCTUATION = "_؟،؛.!,:;\"'`()[]{}<>«»"
ARABIC_CHAR_FOLDS = str.maketrans(
    {
        "أ": "ا",
        "إ": "ا",
        "آ": "ا",
        "ٱ": "ا",
        "ى": "ي",
        "ئ": "ي",
        "ؤ": "و",
        "ة": "ه",
    }
)
TOKEN_SYNONYMS: dict[str, tuple[str, ...]] = {
    "اجازه": ("اجازات", "اجازه", "عطله", "عطلات"),
    "اجازات": ("اجازه", "عطله", "عطلات"),
    "سنويه": ("سنوي",),
    "سنوي": ("سنويه",),
    "خدمه": ("خدمه", "الخدمه"),
    "نهايه": ("نهايه", "ختام"),
    "الخدمه": ("خدمه", "عمل"),
    "مكافاه": ("تعويض", "مستحقات"),
    "تعويض": ("مكافاه",),
    "مرضي": ("مرضيه", "مرض"),
    "مرضيه": ("مرضي", "مرض"),
    "اختبار": ("اختبارات", "امتحان", "امتحانات"),
    "اختبارات": ("اختبار", "امتحان", "امتحانات"),
    "امتحان": ("اختبار", "اختبارات"),
    "ساعات": ("وقت",),
    "اضافيه": ("اوفر", "اضافي"),
    "تجربه": ("تجريبي",),
    "زواج": ("زواجه",),
    "وفاه": ("وفاة", "عزاء"),
    "مولود": ("مواليد",),
    "وضع": ("ولاده", "ولادة"),
    "ولاده": ("وضع", "امومه"),
    "ولادة": ("وضع", "امومه"),
    "امومه": ("ولاده", "ولادة"),
    "annual": ("vacation",),
    "vacation": ("annual", "leave"),
    "leave": ("vacation",),
    "termination": ("award",),
    "award": ("termination", "benefit"),
    "overtime": ("extra",),
    "probation": ("trial",),
}


def normalize_text(text: str) -> str:
    lowered = text.lower().replace("ـ", "")
    without_diacritics = ARABIC_DIACRITICS_RE.sub("", lowered)
    return without_diacritics.translate(ARABIC_CHAR_FOLDS)


def normalize_token(token: str) -> str:
    normalized = EDGE_NON_TOKEN_RE.sub("", normalize_text(token)).strip(EDGE_PUNCTUATION)
    if normalized.startswith("ال") and len(normalized) > 4:
        return normalized[2:]
    return normalized


def expand_token(token: str) -> list[str]:
    normalized = normalize_token(token)
    if not normalized:
        return []
    expansions = [normalized]
    expansions.extend(TOKEN_SYNONYMS.get(normalized, ()))
    return expansions


def tokenize(text: str) -> list[str]:
    seen: set[str] = set()
    tokens: list[str] = []
    for raw_token in TOKEN_RE.findall(text):
        for token in expand_token(raw_token):
            if token and token not in seen:
                seen.add(token)
                tokens.append(token)
    return tokens


def embed_text(text: str, size: int = VECTOR_SIZE) -> list[float]:
    vector = [0.0] * size
    for token in tokenize(text):
        digest = hashlib.sha256(token.encode("utf-8")).digest()
        index = int.from_bytes(digest[:8], byteorder="big", signed=False) % size
        vector[index] += 1.0

    norm = sqrt(sum(value * value for value in vector))
    if norm == 0:
        vector[0] = 1.0
        return vector

    return [value / norm for value in vector]
