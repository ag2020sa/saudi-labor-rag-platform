from __future__ import annotations

from pathlib import Path
import json
import os
import re
from urllib.parse import urlparse
import socket
from uuid import uuid4

from qdrant_client import QdrantClient, models

from backend.app.services.embeddings import VECTOR_SIZE, embed_text, tokenize


class QdrantStore:
    """Qdrant-backed store with remote-or-local runtime selection."""

    ARABIC_RE = re.compile(r"[\u0600-\u06FF]")
    OFFICIAL_PREFERENCE_TOKENS = {
        "official",
        "source",
        "article",
        "law",
        "ministry",
        "text",
        "policy",
        "regulation",
        "clause",
        "section",
        "officially",
        "رسمي",
        "الرسمية",
        "الرسمي",
        "المصدر",
        "المادة",
        "النص",
        "النظام",
        "اللائحة",
        "الوزارة",
        "رسما",
    }
    INTENT_TRIGGER_WEIGHTS: dict[str, dict[str, float]] = {
        "annual_leave": {
            "annual": 0.09,
            "vacation": 0.08,
            "paid": 0.04,
            "leave": 0.02,
            "اجازه": 0.03,
            "اجازات": 0.03,
            "سنويه": 0.14,
            "رصيد": 0.08,
            "ثلاثين": 0.08,
            "30": 0.08,
        },
        "paid_leave": {"paid": 0.08, "leave": 0.02, "اجازه": 0.03, "مدفوعه": 0.12},
        "official_holidays": {
            "holiday": 0.07,
            "holidays": 0.07,
            "official": 0.05,
            "عيد": 0.11,
            "اعياد": 0.12,
            "وطني": 0.1,
            "الوطني": 0.1,
        },
        "eid_leave": {"eid": 0.1, "عيد": 0.08, "الفطر": 0.12, "الاضحي": 0.12, "الاضحى": 0.12},
        "personal_leave": {"personal": 0.08, "leave": 0.02, "شخصيه": 0.12, "شخصية": 0.12},
        "marriage_leave": {"marriage": 0.16, "زواج": 0.16},
        "bereavement_leave": {"bereavement": 0.16, "وفاه": 0.13, "وفاة": 0.13, "عزاء": 0.14},
        "new_child": {"child": 0.1, "newborn": 0.14, "مولود": 0.16},
        "exam_leave": {
            "exam": 0.12,
            "study": 0.05,
            "اختبار": 0.14,
            "اختبارات": 0.14,
            "امتحان": 0.14,
            "امتحانات": 0.14,
        },
        "study_leave": {"study": 0.1, "education": 0.12, "دراسه": 0.14, "دراسة": 0.14},
        "sick_leave": {
            "sick": 0.12,
            "medical": 0.09,
            "مرض": 0.1,
            "مرضي": 0.14,
            "مرضيه": 0.14,
            "اجازه": 0.03,
            "تقرير": 0.08,
            "طبي": 0.08,
        },
        "medical_leave": {"medical": 0.12, "clinic": 0.08, "مرض": 0.08, "طبي": 0.1, "مرضيه": 0.12},
        "probation": {"probation": 0.16, "trial": 0.1, "تجربه": 0.16, "تجريبي": 0.12, "90": 0.06, "180": 0.06},
        "contract_trial": {"contract": 0.08, "trial": 0.08, "عقد": 0.1, "تجربه": 0.14},
        "overtime": {
            "overtime": 0.16,
            "extra": 0.08,
            "اضافيه": 0.14,
            "اضافي": 0.12,
            "ساعات": 0.04,
            "اجر": 0.04,
            "أجر": 0.04,
        },
        "working_hours": {"hours": 0.08, "working": 0.08, "ساعات": 0.08, "عمل": 0.06},
        "maternity_leave": {
            "maternity": 0.14,
            "pregnancy": 0.12,
            "ولاده": 0.16,
            "ولادة": 0.16,
            "امومه": 0.16,
            "وضع": 0.14,
        },
        "women_workers_rights": {"women": 0.08, "widow": 0.1, "عده": 0.12, "عدة": 0.12, "المراه": 0.08, "المرأة": 0.08},
        "iddah_leave": {"widow": 0.12, "عده": 0.14, "عدة": 0.14, "وفاه": 0.08, "وفاة": 0.08, "زوج": 0.08},
        "end_of_service": {
            "end": 0.05,
            "service": 0.05,
            "termination": 0.07,
            "award": 0.08,
            "benefit": 0.05,
            "مكافاه": 0.12,
            "نهايه": 0.08,
            "خدمه": 0.08,
            "مستحقات": 0.1,
        },
        "termination_benefits": {"termination": 0.1, "resignation": 0.08, "استقاله": 0.1, "فصل": 0.1, "مكافاه": 0.08, "مستحقات": 0.1},
    }

    def __init__(
        self,
        source_pack_path: Path,
        *,
        qdrant_url: str,
        local_path: Path,
        collection_name: str,
    ) -> None:
        payload = json.loads(source_pack_path.read_text(encoding="utf-8"))
        self.documents: list[dict[str, object]] = payload["documents"]
        self.chunks: list[dict[str, object]] = payload.get("chunks", [])
        self.collection_name = collection_name
        self.client, self.runtime_mode = self._create_client(qdrant_url, local_path)
        self._ensure_collection()
        self._index_chunks()

    def _create_client(self, qdrant_url: str, local_path: Path) -> tuple[QdrantClient, str]:
        if self._remote_available(qdrant_url):
            return QdrantClient(url=qdrant_url), "remote"

        local_path.mkdir(parents=True, exist_ok=True)
        try:
            return QdrantClient(path=str(local_path)), "local_embedded"
        except RuntimeError:
            isolated_path = local_path.parent / "qdrant_sessions" / (
                f"{os.getpid()}_{uuid4().hex[:8]}"
            )
            isolated_path.mkdir(parents=True, exist_ok=True)
            return QdrantClient(path=str(isolated_path)), "local_isolated"

    def _remote_available(self, qdrant_url: str) -> bool:
        parsed = urlparse(qdrant_url)
        host = parsed.hostname or "127.0.0.1"
        port = parsed.port or 6333
        probe = socket.socket()
        probe.settimeout(0.35)
        try:
            probe.connect((host, port))
        except OSError:
            return False
        finally:
            probe.close()
        return True

    def _ensure_collection(self) -> None:
        exists = False
        if hasattr(self.client, "collection_exists"):
            exists = self.client.collection_exists(self.collection_name)
        else:
            try:
                self.client.get_collection(self.collection_name)
                exists = True
            except Exception:
                exists = False

        if not exists:
            self.client.create_collection(
                collection_name=self.collection_name,
                vectors_config=models.VectorParams(
                    size=VECTOR_SIZE,
                    distance=models.Distance.COSINE,
                ),
            )

    def _index_chunks(self) -> None:
        current_count = self.client.count(
            collection_name=self.collection_name,
            exact=True,
        ).count

        if current_count != len(self.chunks):
            self.client.delete_collection(self.collection_name)
            self._ensure_collection()

        self.client.upsert(
            collection_name=self.collection_name,
            points=[
                models.PointStruct(
                    id=int(chunk["point_id"]),
                    vector=embed_text(str(chunk["search_text"])),
                    payload=chunk,
                )
                for chunk in self.chunks
            ],
        )

    def source_status(self) -> dict[str, int | bool | str]:
        return {
            "document_count": len(self.documents),
            "chunk_count": len(self.chunks),
            "indexed": bool(self.chunks),
            "collection_name": self.collection_name,
            "runtime_mode": self.runtime_mode,
        }

    @classmethod
    def _query_has_arabic(cls, query: str) -> bool:
        return bool(cls.ARABIC_RE.search(query))

    @classmethod
    def _prefers_official_text(cls, query_tokens: set[str]) -> bool:
        return bool(query_tokens & cls.OFFICIAL_PREFERENCE_TOKENS)

    @staticmethod
    def _section_weight(
        *,
        section_type: str,
        language: str,
        query_has_arabic: bool,
        prefers_official_text: bool,
    ) -> float:
        if section_type == "official_excerpt":
            if prefers_official_text:
                return 0.14
            if query_has_arabic:
                return 0.01
            return 0.08

        if section_type == "content_ar":
            if query_has_arabic and not prefers_official_text:
                return 0.12
            if language == "ar":
                return 0.06
            return 0.03

        return 0.02

    @classmethod
    def _score_chunk(
        cls,
        *,
        query: str,
        query_tokens: set[str],
        point_score: float,
        payload: dict[str, object],
    ) -> tuple[float, dict[str, float]]:
        content = str(payload.get("search_text", payload.get("content", "")))
        content_tokens = set(tokenize(content))
        keyword_tokens = set(tokenize(" ".join(payload.get("keywords", []))))
        token_overlap = len(query_tokens & content_tokens)
        keyword_overlap = len(query_tokens & keyword_tokens)
        intent_signals = cls._matched_intent_signals(query_tokens)
        chunk_intents = set(payload.get("intent_tags", []))
        intent_signal = max((intent_signals.get(intent_name, 0.0) for intent_name in chunk_intents), default=0.0)
        query_size = max(len(query_tokens), 1)

        vector_component = max(point_score, 0.0) * 0.68
        token_component = min(token_overlap / query_size, 1.0) * 0.18
        keyword_component = min(keyword_overlap / query_size, 1.0) * 0.09
        intent_component = min(intent_signal, 0.18)
        section_component = cls._section_weight(
            section_type=str(payload.get("section_type", "")),
            language=str(payload.get("language", "")),
            query_has_arabic=cls._query_has_arabic(query),
            prefers_official_text=cls._prefers_official_text(query_tokens),
        )
        exact_title_bonus = 0.04 if any(
            token in tokenize(str(payload.get("title", ""))) for token in query_tokens
        ) else 0.0

        total = (
            vector_component
            + token_component
            + keyword_component
            + intent_component
            + section_component
            + exact_title_bonus
        )
        return round(total, 3), {
            "vector": round(vector_component, 3),
            "token_overlap": round(token_component, 3),
            "keyword_overlap": round(keyword_component, 3),
            "intent_boost": round(intent_component, 3),
            "intent_signal": round(intent_signal, 3),
            "section_weight": round(section_component, 3),
            "title_bonus": round(exact_title_bonus, 3),
        }

    @classmethod
    def _matched_intent_signals(cls, query_tokens: set[str]) -> dict[str, float]:
        matched: dict[str, float] = {}
        for intent_name, trigger_weights in cls.INTENT_TRIGGER_WEIGHTS.items():
            signal = 0.0
            for token, weight in trigger_weights.items():
                if token in query_tokens:
                    signal += weight
            if signal > 0:
                matched[intent_name] = round(min(signal, 0.18), 3)
        return matched

    def search(self, query: str, limit: int = 3) -> list[dict[str, object]]:
        query_tokens = set(tokenize(query))
        response = self.client.query_points(
            collection_name=self.collection_name,
            query=embed_text(query),
            limit=max(limit * 8, len(self.chunks)),
            with_payload=True,
        )
        points = response.points
        results: list[dict[str, object]] = []
        for point in points:
            payload = dict(point.payload or {})
            hybrid_score, score_breakdown = self._score_chunk(
                query=query,
                query_tokens=query_tokens,
                point_score=float(point.score),
                payload=payload,
            )
            raw_vector_score = float(point.score)
            if score_breakdown["token_overlap"] == 0 and raw_vector_score < 0.2:
                continue
            results.append(
                {
                    **payload,
                    "score": hybrid_score,
                    "vector_score": round(raw_vector_score, 3),
                    "score_breakdown": score_breakdown,
                }
            )
        results.sort(key=lambda item: float(item["score"]), reverse=True)
        return results[:limit]
