from __future__ import annotations

import re
from time import perf_counter

from backend.app.models.schemas import Citation, QueryRequest, QueryResponse
from backend.app.observability.tracing import elapsed_ms, new_audit_event_id, new_trace_id
from backend.app.security.auth import AuthContext
from backend.app.security.guardrails import evaluate_query
from backend.app.security.pii_redaction import redact_pii
from backend.app.services.keyword_retriever import KeywordRetriever
from backend.app.services.llm_gateway import LLMGateway
from backend.app.services.query_admission import (
    QueryAdmissionDecision,
    RetrievalConfidenceDecision,
    classify_query_for_admission,
    evaluate_retrieval_confidence,
)
from backend.app.storage.audit_db import AuditDB


class RAGPipeline:
    ARABIC_RE = re.compile(r"[\u0600-\u06FF]")
    COUNT_RE = re.compile(r"\b\d+\b")
    COUNT_WORDS = {
        "واحد",
        "واحدة",
        "اثنان",
        "اثنتان",
        "اثنين",
        "ثلاث",
        "ثلاثة",
        "عشر",
        "عشرة",
        "عشرين",
        "ثلاثين",
        "اربعين",
        "أربعين",
        "خمسين",
        "ستين",
        "سبعين",
        "ثمانين",
        "تسعين",
        "مئة",
        "مائه",
    }
    NEGATIVE_CUES = ("لا يجوز", "لا يحق", "لا يستحق", "غير مسموح", "لا يمكن", "لا تُحسب", "لا تحتسب")
    POSITIVE_CUES = ("يجوز", "يحق", "يستحق", "يمكن", "مسموح", "مستحق")
    SOURCE_PREFIX_RE = re.compile(r"^(نعم|لا)،\s*بحسب المصدر '([^']+)'،\s*|^بحسب المصدر '([^']+)'،\s*")

    def __init__(
        self,
        *,
        retriever: KeywordRetriever,
        llm_gateway: LLMGateway,
        audit_db: AuditDB,
    ) -> None:
        self.retriever = retriever
        self.llm_gateway = llm_gateway
        self.audit_db = audit_db

    @staticmethod
    def _detect_query_style(query: str) -> str:
        normalized = query.strip()
        if normalized.startswith("كم") or "عدد" in normalized:
            return "count"
        if normalized.startswith("ما هي") or normalized.startswith("ما هو") or normalized.startswith("ما المقصود"):
            return "definition"
        if normalized.startswith("هل"):
            return "yes_no"
        return "generic"

    @classmethod
    def _answer_has_count_signal(cls, answer: str) -> bool:
        if cls.COUNT_RE.search(answer):
            return True
        return any(word in answer for word in cls.COUNT_WORDS)

    @staticmethod
    def _answer_has_definition_signal(answer: str) -> bool:
        stripped = answer.strip()
        return len(stripped) >= 40 and ("،" in stripped or "." in stripped or "بحسب المصدر" in stripped)

    @staticmethod
    def _answer_has_yes_no_signal(answer: str) -> bool:
        stripped = answer.strip()
        return stripped.startswith("نعم") or stripped.startswith("لا")

    @classmethod
    def _query_has_arabic(cls, query: str) -> bool:
        return bool(cls.ARABIC_RE.search(query))

    @staticmethod
    def _is_arabic_context(item: dict[str, object]) -> bool:
        return str(item.get("language", "")) == "ar" or str(item.get("section_type", "")) == "content_ar"

    @classmethod
    def _select_citation_contexts(
        cls,
        *,
        query: str,
        contexts: list[dict[str, object]],
    ) -> tuple[list[dict[str, object]], str]:
        if not contexts:
            return [], "none"

        if not cls._query_has_arabic(query):
            return contexts, "original"

        arabic_contexts = [item for item in contexts if cls._is_arabic_context(item)]
        if arabic_contexts:
            return arabic_contexts, "arabic_only"

        return contexts, "fallback_original"

    @staticmethod
    def _select_primary_context(
        contexts: list[dict[str, object]],
        answer_context_ids: tuple[str, ...],
    ) -> dict[str, object] | None:
        if not contexts:
            return None
        if answer_context_ids:
            for item in contexts:
                if str(item.get("chunk_id", "")) == answer_context_ids[0]:
                    return item
        return contexts[0]

    @staticmethod
    def _select_answer_contexts(
        contexts: list[dict[str, object]],
        answer_context_ids: tuple[str, ...],
    ) -> list[dict[str, object]]:
        if not contexts or not answer_context_ids:
            return []

        selected: list[dict[str, object]] = []
        for chunk_id in answer_context_ids:
            for item in contexts:
                if str(item.get("chunk_id", "")) == chunk_id:
                    selected.append(item)
                    break
        return selected

    @classmethod
    def _build_answer_provenance(
        cls,
        *,
        contexts: list[dict[str, object]],
        answer_context_ids: tuple[str, ...],
    ) -> dict[str, object]:
        answer_contexts = cls._select_answer_contexts(contexts, answer_context_ids)
        if not answer_contexts:
            return {
                "answer_primary_source_type": "none",
                "answer_primary_source_trust": "unknown",
                "answer_used_official_excerpt": False,
            }

        primary_context = answer_contexts[0]
        primary_section_type = str(primary_context.get("section_type", "unknown"))
        primary_source_type = primary_section_type or "unknown"
        used_official_excerpt = any(
            str(item.get("section_type", "")) == "official_excerpt" for item in answer_contexts
        )

        if (
            primary_section_type == "official_excerpt"
            and LLMGateway._is_trusted_official_document(primary_context)
        ):
            primary_source_trust = "trusted_official_excerpt"
        elif primary_section_type == "official_excerpt":
            primary_source_trust = "official_excerpt"
        elif primary_section_type == "content_ar":
            primary_source_trust = "curated_arabic_summary"
        else:
            primary_source_trust = "derived_context"

        return {
            "answer_primary_source_type": primary_source_type,
            "answer_primary_source_trust": primary_source_trust,
            "answer_used_official_excerpt": used_official_excerpt,
        }

    @staticmethod
    def _source_trust_for_context(item: dict[str, object]) -> str:
        section_type = str(item.get("section_type", "unknown"))
        if (
            section_type == "official_excerpt"
            and LLMGateway._is_trusted_official_document(item)
        ):
            return "trusted_official_excerpt"
        if section_type == "official_excerpt":
            return "official_excerpt"
        if section_type == "content_ar":
            return "curated_arabic_summary"
        return "derived_context"

    @classmethod
    def _build_retrieval_diagnostics(
        cls,
        *,
        contexts: list[dict[str, object]],
        answer_context_ids: tuple[str, ...],
        citation_contexts: list[dict[str, object]],
    ) -> list[dict[str, object]]:
        answer_context_set = set(answer_context_ids)
        citation_context_set = {
            str(item.get("chunk_id", "")) for item in citation_contexts if item.get("chunk_id")
        }
        diagnostics: list[dict[str, object]] = []

        for index, item in enumerate(contexts, start=1):
            chunk_id = str(item.get("chunk_id", ""))
            diagnostics.append(
                {
                    "rank": index,
                    "chunk_id": chunk_id,
                    "document_id": str(item.get("document_id", "")),
                    "title": str(item.get("title", "")),
                    "section_type": str(item.get("section_type", "")),
                    "source_url": str(item.get("source_url", "")),
                    "score": float(item.get("score", 0.0)),
                    "vector_score": float(item.get("vector_score", 0.0)),
                    "score_breakdown": dict(item.get("score_breakdown", {})),
                    "selected_for_answer": chunk_id in answer_context_set,
                    "selected_for_citation": chunk_id in citation_context_set,
                    "is_primary_answer_context": bool(answer_context_ids) and chunk_id == answer_context_ids[0],
                    "source_trust": cls._source_trust_for_context(item),
                }
            )

        return diagnostics

    @staticmethod
    def _build_query_trace_timeline(
        *,
        query_style: str | None,
        guardrails_allowed: bool,
        retrieved_count: int,
        answer_provenance: dict[str, object],
        answer_confidence: dict[str, str],
        answer_context_ids: tuple[str, ...],
        answer_rewritten: bool,
        answer_mode: str | None,
    ) -> list[dict[str, object]]:
        timeline = [
            {
                "step": "request_received",
                "title": "استلام السؤال",
                "status": "ok",
                "detail": "تم استلام السؤال وتجهيزه للمعالجة.",
            },
            {
                "step": "guardrails",
                "title": "فحص الحماية",
                "status": "ok" if guardrails_allowed else "blocked",
                "detail": (
                    "تم اجتياز فحص الحماية الأولي."
                    if guardrails_allowed
                    else "تم إيقاف الطلب أثناء فحص الحماية."
                ),
            },
        ]

        if not guardrails_allowed:
            return timeline

        timeline.extend(
            [
                {
                    "step": "retrieval",
                    "title": "الاسترجاع",
                    "status": "ok" if retrieved_count > 0 else "warning",
                    "detail": f"تم استرجاع {retrieved_count} chunks من الحزمة الحالية.",
                },
                {
                    "step": "source_selection",
                    "title": "اختيار المصدر الأساسي",
                    "status": "ok" if answer_context_ids else "warning",
                    "detail": (
                        f"تم اختيار {answer_provenance.get('answer_primary_source_type', 'unknown')} "
                        f"بدرجة {answer_provenance.get('answer_primary_source_trust', 'unknown')}."
                    ),
                },
                {
                    "step": "answer_composition",
                    "title": "تشكيل الجواب",
                    "status": "ok",
                    "detail": (
                        f"تم تشكيل الجواب بصيغة {answer_mode or 'unknown'} "
                        f"وبنمط سؤال {query_style or 'generic'}"
                        f"{' مع إعادة ضبط للاتساق.' if answer_rewritten else '.'}"
                    ),
                },
                {
                    "step": "confidence_assessment",
                    "title": "تقدير الثقة",
                    "status": "ok" if answer_confidence.get("answer_confidence_level") != "review_required" else "warning",
                    "detail": (
                        f"مستوى الثقة: {answer_confidence.get('answer_confidence_level', 'unknown')} "
                        f"بسبب {answer_confidence.get('answer_confidence_reason', 'unknown')}."
                    ),
                },
            ]
        )
        return timeline

    @staticmethod
    def _build_admission_metadata(admission: QueryAdmissionDecision) -> dict[str, object]:
        return {
            "admission_route": admission.route,
            "admission_allowed_for_retrieval": admission.allowed_for_retrieval,
            "admission_reason": admission.reason,
            "admission_confidence": admission.confidence,
            "admission_domain_signal_count": admission.domain_signal_count,
            "admission_classifier": admission.classifier,
            "admission_llm_classifier_used": admission.llm_classifier_used,
            "admission_normalized_query": admission.normalized_query,
        }

    @staticmethod
    def _build_retrieval_gate_metadata(
        retrieval_gate: RetrievalConfidenceDecision | None,
    ) -> dict[str, object]:
        if retrieval_gate is None:
            return {
                "retrieval_gate_allowed": None,
                "retrieval_gate_reason": None,
                "retrieval_gate_top_score": None,
                "retrieval_gate_min_score": None,
            }
        return {
            "retrieval_gate_allowed": retrieval_gate.allowed,
            "retrieval_gate_reason": retrieval_gate.reason,
            "retrieval_gate_top_score": retrieval_gate.top_score,
            "retrieval_gate_min_score": retrieval_gate.min_score,
        }

    @staticmethod
    def _build_admission_trace_timeline(
        *,
        admission: QueryAdmissionDecision,
        retrieval_gate: RetrievalConfidenceDecision | None = None,
    ) -> list[dict[str, object]]:
        timeline = [
            {
                "step": "request_received",
                "title": "استلام السؤال",
                "status": "ok",
                "detail": "تم استلام السؤال وتجهيزه للفحص قبل البحث في المصادر.",
            },
            {
                "step": "guardrails",
                "title": "فحص الحماية",
                "status": "ok",
                "detail": "تم اجتياز فحص الحماية الأولي.",
            },
            {
                "step": "query_admission",
                "title": "تحديد نطاق السؤال",
                "status": "ok" if admission.allowed_for_retrieval else "redirected",
                "detail": (
                    "تم اعتبار السؤال مناسبًا للبحث في مصادر نظام العمل."
                    if admission.allowed_for_retrieval
                    else "لم يتم تشغيل الاسترجاع لأن الرسالة لا تحتاج بحثًا في مصادر نظام العمل."
                ),
            },
        ]
        if retrieval_gate is not None:
            timeline.append(
                {
                    "step": "retrieval_confidence_gate",
                    "title": "فحص ارتباط المصادر",
                    "status": "ok" if retrieval_gate.allowed else "redirected",
                    "detail": (
                        "درجة ارتباط المصادر كافية لبناء إجابة موثقة."
                        if retrieval_gate.allowed
                        else "تم إيقاف توليد الإجابة لأن المصادر المسترجعة غير كافية أو ضعيفة الارتباط."
                    ),
                }
            )
        return timeline

    def _build_controlled_response(
        self,
        *,
        started_at: float,
        request: QueryRequest,
        resolved_auth: AuthContext,
        redacted_query: str,
        trace_id: str,
        audit_event_id: str,
        answer: str,
        access_reason: str,
        admission: QueryAdmissionDecision,
        retrieval_gate: RetrievalConfidenceDecision | None = None,
        contexts: list[dict[str, object]] | None = None,
        fallback_used: bool = False,
    ) -> QueryResponse:
        contexts = contexts or []
        retrieval_diagnostics = self._build_retrieval_diagnostics(
            contexts=contexts,
            answer_context_ids=(),
            citation_contexts=[],
        )
        latency_ms = elapsed_ms(started_at)
        response_metadata = {
            "trace_id": trace_id,
            "guardrail_reasons": [],
            "auth_source": resolved_auth.auth_source,
            "auth_token_present": resolved_auth.token_present,
            "auth_claims_subject": resolved_auth.claims_subject,
            "actor_user_id": resolved_auth.user_id,
            "actor_tenant_id": resolved_auth.tenant_id,
            "actor_project_id": resolved_auth.project_id,
            "actor_roles": list(resolved_auth.roles),
            "source_scope": request.source_scope,
            "authorized_source_scope": resolved_auth.authorized_source_scope,
            "access_policy_rule": resolved_auth.access_policy_rule,
            "access_decision": "allowed",
            "access_reason": access_reason,
            "citation_language_mode": "not_applicable",
            "retrieved_count": len(contexts),
            "query_style": "not_applicable",
            "answer_rewritten_for_consistency": False,
            "answer_brief_generated": True,
            "answer_context_count": 0,
            "answer_context_ids": [],
            "retrieval_diagnostics_count": len(retrieval_diagnostics),
            "retrieval_diagnostics": retrieval_diagnostics,
            "query_trace_timeline": self._build_admission_trace_timeline(
                admission=admission,
                retrieval_gate=retrieval_gate,
            ),
            "primary_citation_chunk_id": None,
            "answer_primary_source_type": "none",
            "answer_primary_source_trust": "not_applicable",
            "answer_used_official_excerpt": False,
            "answer_confidence_level": "review_required",
            "answer_confidence_reason": access_reason,
            **self._build_admission_metadata(admission),
            **self._build_retrieval_gate_metadata(retrieval_gate),
            "provider": self.llm_gateway.provider,
            "fallback_used": fallback_used,
            "provider_error": None,
            "response_snapshot": {
                "status": "ok",
                "answer": answer,
                "answer_brief": answer,
                "answer_detail": None,
                "answer_mode": "brief_only",
                "citations": [],
                "provider": self.llm_gateway.provider,
                "fallback_used": fallback_used,
                "provider_error": None,
                "redacted_query": redacted_query,
            },
        }
        self.audit_db.log_event(
            audit_event_id=audit_event_id,
            query_text=redacted_query,
            provider=self.llm_gateway.provider,
            status="ok",
            latency_ms=latency_ms,
            retrieved_chunks=[],
            metadata=response_metadata,
        )
        return QueryResponse(
            answer=answer,
            answer_brief=answer,
            answer_detail=None,
            answer_mode="brief_only",
            citations=[],
            provider=self.llm_gateway.provider,
            fallback_used=fallback_used,
            provider_error=None,
            retrieval_metadata=response_metadata,
            audit_event_id=audit_event_id,
            redacted_query=redacted_query,
            status="ok",
        )

    @staticmethod
    def _build_answer_confidence(
        *,
        answer_provenance: dict[str, object],
        answer_context_ids: tuple[str, ...],
        fallback_used: bool,
    ) -> dict[str, str]:
        if fallback_used or not answer_context_ids:
            return {
                "answer_confidence_level": "review_required",
                "answer_confidence_reason": "limited_context_or_fallback",
            }

        primary_trust = str(answer_provenance.get("answer_primary_source_trust", "unknown"))
        used_official_excerpt = bool(answer_provenance.get("answer_used_official_excerpt", False))

        if primary_trust == "trusted_official_excerpt" and used_official_excerpt:
            return {
                "answer_confidence_level": "high",
                "answer_confidence_reason": "trusted_official_excerpt",
            }

        if primary_trust in {"official_excerpt", "curated_arabic_summary"}:
            return {
                "answer_confidence_level": "operational",
                "answer_confidence_reason": primary_trust,
            }

        return {
            "answer_confidence_level": "review_required",
            "answer_confidence_reason": primary_trust or "unknown",
        }

    @staticmethod
    def _build_source_grounded_answer(
        *,
        prefix: str | None,
        context: dict[str, object],
    ) -> str:
        title = str(context.get("title", "المصدر"))
        content = str(context.get("content", "")).strip()
        if prefix:
            return f"{prefix}، بحسب المصدر '{title}'، {content}"
        return f"بحسب المصدر '{title}'، {content}"

    @classmethod
    def _infer_yes_no_prefix(cls, content: str) -> str | None:
        for cue in cls.NEGATIVE_CUES:
            if cue in content:
                return "لا"
        for cue in cls.POSITIVE_CUES:
            if cue in content:
                return "نعم"
        return None

    def _enforce_answer_consistency(
        self,
        *,
        query: str,
        answer: str,
        contexts: list[dict[str, object]],
        answer_context_ids: tuple[str, ...],
    ) -> tuple[str, bool, str]:
        query_style = self._detect_query_style(query)
        primary_context = self._select_primary_context(contexts, answer_context_ids)
        if primary_context is None:
            return answer, False, query_style

        if query_style == "count" and not self._answer_has_count_signal(answer):
            return self._build_source_grounded_answer(prefix=None, context=primary_context), True, query_style

        if query_style == "definition" and not self._answer_has_definition_signal(answer):
            return self._build_source_grounded_answer(prefix=None, context=primary_context), True, query_style

        if query_style == "yes_no" and not self._answer_has_yes_no_signal(answer):
            inferred_prefix = self._infer_yes_no_prefix(str(primary_context.get("content", "")))
            if inferred_prefix:
                return (
                    self._build_source_grounded_answer(
                        prefix=inferred_prefix,
                        context=primary_context,
                    ),
                    True,
                    query_style,
                )

        return answer, False, query_style

    @staticmethod
    def _first_sentence(text: str) -> str:
        for marker in (". ", "؟ ", "! ", "؛ ", "\n"):
            if marker in text:
                return text.split(marker, 1)[0].strip() + marker.strip()
        return text.strip()

    @classmethod
    def _strip_source_prefix(cls, answer: str) -> str:
        return cls.SOURCE_PREFIX_RE.sub("", answer, count=1).strip()

    @classmethod
    def _build_brief_from_primary(
        cls,
        *,
        query_style: str,
        answer: str,
        primary_context: dict[str, object] | None,
    ) -> str:
        cleaned_answer = cls._strip_source_prefix(answer)
        primary_content = str(primary_context.get("content", "")).strip() if primary_context else ""

        if query_style == "yes_no":
            prefix = "نعم" if answer.strip().startswith("نعم") else "لا" if answer.strip().startswith("لا") else None
            base = cls._first_sentence(primary_content or cleaned_answer)
            if prefix and not base.startswith(f"{prefix}،"):
                return f"{prefix}، {base}".strip()
            return base

        if query_style == "count":
            base = cls._first_sentence(primary_content or cleaned_answer)
            return base

        if query_style == "definition":
            base = cls._first_sentence(primary_content or cleaned_answer)
            return base

        return cls._first_sentence(cleaned_answer)

    @classmethod
    def _build_answer_format(
        cls,
        *,
        answer: str,
        query_style: str,
        primary_context: dict[str, object] | None,
    ) -> tuple[str, str | None, str]:
        brief = cls._build_brief_from_primary(
            query_style=query_style,
            answer=answer,
            primary_context=primary_context,
        ).strip()
        full_without_prefix = cls._strip_source_prefix(answer)

        if not brief:
            return answer.strip(), None, "brief_only"

        detail = None
        if full_without_prefix and full_without_prefix != brief:
            detail = full_without_prefix
        elif answer.strip() and answer.strip() != brief:
            detail = answer.strip()

        mode = "brief_with_detail" if detail else "brief_only"
        return brief, detail, mode

    def query(
        self,
        request: QueryRequest,
        auth_context: AuthContext | None = None,
    ) -> QueryResponse:
        started_at = perf_counter()
        guardrails = evaluate_query(request.query)
        redacted_query = redact_pii(request.query)
        audit_event_id = new_audit_event_id()
        trace_id = new_trace_id()
        resolved_auth = auth_context or AuthContext(
            tenant_id=request.tenant_id,
            user_id=request.user_id,
            roles=tuple(request.roles),
            permissions=tuple(request.permissions),
            project_id=request.project_id,
            auth_source="request_body_fallback",
            token_present=False,
        )

        if not guardrails.allowed:
            latency_ms = elapsed_ms(started_at)
            blocked_metadata = {
                "trace_id": trace_id,
                "guardrail_reasons": guardrails.reasons,
                "auth_source": resolved_auth.auth_source,
                "auth_token_present": resolved_auth.token_present,
                "auth_claims_subject": resolved_auth.claims_subject,
                "actor_user_id": resolved_auth.user_id,
                "actor_tenant_id": resolved_auth.tenant_id,
                "actor_project_id": resolved_auth.project_id,
                "source_scope": request.source_scope,
                "authorized_source_scope": resolved_auth.authorized_source_scope,
                "access_policy_rule": resolved_auth.access_policy_rule,
                "access_decision": "blocked",
                "access_reason": "guardrail_blocked",
                "retrieved_count": 0,
                "answer_primary_source_type": "none",
                "answer_primary_source_trust": "unknown",
                "answer_used_official_excerpt": False,
                "answer_confidence_level": "review_required",
                "answer_confidence_reason": "guardrail_blocked",
                "query_trace_timeline": self._build_query_trace_timeline(
                    query_style=None,
                    guardrails_allowed=False,
                    retrieved_count=0,
                    answer_provenance={
                        "answer_primary_source_type": "none",
                        "answer_primary_source_trust": "unknown",
                    },
                    answer_confidence={
                        "answer_confidence_level": "review_required",
                        "answer_confidence_reason": "guardrail_blocked",
                    },
                    answer_context_ids=(),
                    answer_rewritten=False,
                    answer_mode="brief_only",
                ),
                "provider": self.llm_gateway.provider,
                "fallback_used": False,
                "provider_error": None,
                "response_snapshot": {
                    "status": "blocked",
                    "answer": "تم إيقاف الطلب بسبب نمط يُحتمل أنه محاولة تجاوز للتعليمات.",
                    "answer_brief": "تم إيقاف الطلب بسبب نمط يُحتمل أنه محاولة تجاوز للتعليمات.",
                    "answer_detail": None,
                    "answer_mode": "brief_only",
                    "citations": [],
                    "provider": self.llm_gateway.provider,
                    "fallback_used": False,
                    "provider_error": None,
                    "redacted_query": redacted_query,
                },
            }
            self.audit_db.log_event(
                audit_event_id=audit_event_id,
                query_text=redacted_query,
                provider=self.llm_gateway.provider,
                status="blocked",
                latency_ms=latency_ms,
                retrieved_chunks=[],
                metadata=blocked_metadata,
            )
            return QueryResponse(
                answer="تم إيقاف الطلب بسبب نمط يُحتمل أنه محاولة تجاوز للتعليمات.",
                answer_brief="تم إيقاف الطلب بسبب نمط يُحتمل أنه محاولة تجاوز للتعليمات.",
                answer_detail=None,
                answer_mode="brief_only",
                citations=[],
                provider=self.llm_gateway.provider,
                fallback_used=False,
                provider_error=None,
                retrieval_metadata=blocked_metadata,
                audit_event_id=audit_event_id,
                redacted_query=redacted_query,
                status="blocked",
            )

        admission = classify_query_for_admission(redacted_query)
        if not admission.allowed_for_retrieval:
            return self._build_controlled_response(
                started_at=started_at,
                request=request,
                resolved_auth=resolved_auth,
                redacted_query=redacted_query,
                trace_id=trace_id,
                audit_event_id=audit_event_id,
                answer=admission.response or "أحتاج إلى سؤال أوضح ضمن نطاق نظام العمل السعودي.",
                access_reason=f"admission_{admission.route}",
                admission=admission,
            )

        retrieval_query = admission.normalized_query or redacted_query
        contexts = self.retriever.retrieve(retrieval_query, limit=3)
        retrieval_gate = evaluate_retrieval_confidence(
            admission=admission,
            contexts=contexts,
        )
        if not retrieval_gate.allowed:
            return self._build_controlled_response(
                started_at=started_at,
                request=request,
                resolved_auth=resolved_auth,
                redacted_query=redacted_query,
                trace_id=trace_id,
                audit_event_id=audit_event_id,
                answer=(
                    "لم أجد في مصادر نظام العمل المتاحة ما يكفي لبناء إجابة موثقة على هذا السؤال. "
                    "أعد صياغة الاستفسار بذكر الموضوع النظامي مثل الإجازة، العقد، الراتب، ساعات العمل، أو نهاية الخدمة."
                ),
                access_reason="retrieval_confidence_gate",
                admission=admission,
                retrieval_gate=retrieval_gate,
                contexts=contexts,
                fallback_used=True,
            )

        llm_result = self.llm_gateway.generate_answer(retrieval_query, contexts)
        final_answer, answer_rewritten, query_style = self._enforce_answer_consistency(
            query=retrieval_query,
            answer=llm_result.answer,
            contexts=contexts,
            answer_context_ids=llm_result.answer_context_ids,
        )
        primary_context = self._select_primary_context(contexts, llm_result.answer_context_ids)
        answer_brief, answer_detail, answer_mode = self._build_answer_format(
            answer=final_answer,
            query_style=query_style,
            primary_context=primary_context,
        )
        citation_contexts, citation_language_mode = self._select_citation_contexts(
            query=retrieval_query,
            contexts=contexts,
        )
        citations = [
            Citation(
                document_id=str(item["document_id"]),
                chunk_id=str(item["chunk_id"]),
                section_type=str(item["section_type"]),
                title=str(item["title"]),
                source_url=str(item["source_url"]),
                snippet=str(item["content"])[:180].strip(),
                score=float(item["score"]),
            )
            for item in citation_contexts
        ]
        answer_provenance = self._build_answer_provenance(
            contexts=contexts,
            answer_context_ids=llm_result.answer_context_ids,
        )
        retrieval_diagnostics = self._build_retrieval_diagnostics(
            contexts=contexts,
            answer_context_ids=llm_result.answer_context_ids,
            citation_contexts=citation_contexts,
        )
        answer_confidence = self._build_answer_confidence(
            answer_provenance=answer_provenance,
            answer_context_ids=llm_result.answer_context_ids,
            fallback_used=llm_result.fallback_used or not bool(citations),
        )
        query_trace_timeline = self._build_query_trace_timeline(
            query_style=query_style,
            guardrails_allowed=True,
            retrieved_count=len(citations),
            answer_provenance=answer_provenance,
            answer_confidence=answer_confidence,
            answer_context_ids=llm_result.answer_context_ids,
            answer_rewritten=answer_rewritten,
            answer_mode=answer_mode,
        )
        latency_ms = elapsed_ms(started_at)
        response_metadata = {
            "trace_id": trace_id,
            "guardrail_reasons": [],
            "auth_source": resolved_auth.auth_source,
            "auth_token_present": resolved_auth.token_present,
            "auth_claims_subject": resolved_auth.claims_subject,
            "actor_user_id": resolved_auth.user_id,
            "actor_tenant_id": resolved_auth.tenant_id,
            "actor_project_id": resolved_auth.project_id,
            "actor_roles": list(resolved_auth.roles),
            "source_scope": request.source_scope,
            "authorized_source_scope": resolved_auth.authorized_source_scope,
            "access_policy_rule": resolved_auth.access_policy_rule,
            "access_decision": "allowed",
            "access_reason": "policy_allowed",
            "citation_language_mode": citation_language_mode,
            "retrieved_count": len(citations),
            "query_style": query_style,
            "answer_rewritten_for_consistency": answer_rewritten,
            "answer_brief_generated": bool(answer_brief),
            "answer_context_count": len(llm_result.answer_context_ids),
            "answer_context_ids": list(llm_result.answer_context_ids),
            "retrieval_diagnostics_count": len(retrieval_diagnostics),
            "retrieval_diagnostics": retrieval_diagnostics,
            "query_trace_timeline": query_trace_timeline,
            "primary_citation_chunk_id": llm_result.answer_context_ids[0]
            if llm_result.answer_context_ids
            else None,
            **self._build_admission_metadata(admission),
            **self._build_retrieval_gate_metadata(retrieval_gate),
            **answer_provenance,
            **answer_confidence,
            "provider": llm_result.provider_used,
            "fallback_used": llm_result.fallback_used or not bool(citations),
            "provider_error": llm_result.provider_error,
            "response_snapshot": {
                "status": "ok",
                "answer": final_answer,
                "answer_brief": answer_brief,
                "answer_detail": answer_detail,
                "answer_mode": answer_mode,
                "citations": [
                    citation.model_dump()
                    for citation in citations
                ],
                "provider": llm_result.provider_used,
                "fallback_used": llm_result.fallback_used or not bool(citations),
                "provider_error": llm_result.provider_error,
                "redacted_query": redacted_query,
            },
        }
        self.audit_db.log_event(
            audit_event_id=audit_event_id,
            query_text=redacted_query,
            provider=llm_result.provider_used,
            status="ok",
            latency_ms=latency_ms,
            retrieved_chunks=[
                {
                    "document_id": citation.document_id,
                    "chunk_id": citation.chunk_id,
                    "section_type": citation.section_type,
                    "title": citation.title,
                    "score": citation.score,
                }
                for citation in citations
            ],
            metadata=response_metadata,
        )
        return QueryResponse(
            answer=final_answer,
            answer_brief=answer_brief,
            answer_detail=answer_detail,
            answer_mode=answer_mode,
            citations=citations,
            provider=llm_result.provider_used,
            fallback_used=llm_result.fallback_used or not bool(citations),
            provider_error=llm_result.provider_error,
            retrieval_metadata=response_metadata,
            audit_event_id=audit_event_id,
            redacted_query=redacted_query,
            status="ok",
        )
