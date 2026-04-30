from pathlib import Path

from backend.app.services.llm_gateway import LLMResult
from backend.app.services.pipeline import RAGPipeline
from backend.app.services.query_admission import classify_query_for_admission
from backend.app.storage.audit_db import AuditDB


class _CountingRetriever:
    def __init__(self, contexts: list[dict[str, object]]) -> None:
        self.contexts = contexts
        self.calls = 0
        self.queries: list[str] = []

    def retrieve(self, query: str, limit: int = 3) -> list[dict[str, object]]:
        self.calls += 1
        self.queries.append(query)
        return self.contexts[:limit]


class _CountingLLM:
    provider = "mock"

    def __init__(self, answer_context_ids: tuple[str, ...] = ("annual-1",)) -> None:
        self.calls = 0
        self.answer_context_ids = answer_context_ids

    def generate_answer(self, query: str, contexts: list[dict[str, object]]) -> LLMResult:
        self.calls += 1
        return LLMResult(
            answer="بحسب المصدر 'الإجازة السنوية'، ترتفع الإجازة السنوية إلى 30 يومًا بعد خمس سنوات خدمة.",
            provider_used="mock",
            fallback_used=False,
            answer_context_ids=self.answer_context_ids,
        )


def _context(*, score: float = 0.91) -> dict[str, object]:
    return {
        "document_id": "annual-leave",
        "chunk_id": "annual-1",
        "section_type": "content_ar",
        "title": "الإجازة السنوية",
        "source_url": "https://example.test/source",
        "content": "الإجازة السنوية ترتفع إلى 30 يومًا بعد خمس سنوات خدمة متصلة.",
        "score": score,
    }


def _request(query: str):
    return type(
        "Req",
        (),
        {
            "query": query,
            "tenant_id": "demo",
            "user_id": "user",
            "roles": ["hr_officer"],
            "permissions": ["rag:query"],
            "project_id": "demo",
            "source_scope": "saudi_labor_law",
        },
    )()


def test_admission_router_handles_greeting_without_keyword_explosion() -> None:
    decision = classify_query_for_admission("كيف الحال")

    assert decision.route == "greeting_only"
    assert decision.allowed_for_retrieval is False
    assert "نظام العمل السعودي" in (decision.response or "")


def test_admission_router_allows_mixed_greeting_with_labor_question() -> None:
    decision = classify_query_for_admission("مساء الخير، كم عدد أيام الإجازة السنوية؟")

    assert decision.route == "mixed_labor_query"
    assert decision.allowed_for_retrieval is True
    assert decision.normalized_query == "كم عدد أيام الإجازة السنوية؟"


def test_greeting_response_does_not_call_retriever_or_llm(tmp_path: Path) -> None:
    retriever = _CountingRetriever([_context()])
    llm = _CountingLLM()
    pipeline = RAGPipeline(
        retriever=retriever,
        llm_gateway=llm,
        audit_db=AuditDB(tmp_path / "audit.sqlite3"),
    )

    response = pipeline.query(_request("السلام عليكم"))

    assert retriever.calls == 0
    assert llm.calls == 0
    assert response.citations == []
    assert response.retrieval_metadata["admission_route"] == "greeting_only"
    assert "استفسارات نظام العمل السعودي" in response.answer


def test_out_of_scope_weather_response_does_not_enter_rag(tmp_path: Path) -> None:
    retriever = _CountingRetriever([_context()])
    llm = _CountingLLM()
    pipeline = RAGPipeline(
        retriever=retriever,
        llm_gateway=llm,
        audit_db=AuditDB(tmp_path / "audit.sqlite3"),
    )

    response = pipeline.query(_request("كيف الطقس اليوم؟"))

    assert retriever.calls == 0
    assert llm.calls == 0
    assert response.citations == []
    assert response.retrieval_metadata["admission_route"] == "out_of_scope"
    assert "خارج نطاق نظام العمل السعودي" in response.answer


def test_ambiguous_workplace_question_asks_for_clarification_without_rag(tmp_path: Path) -> None:
    retriever = _CountingRetriever([_context()])
    llm = _CountingLLM()
    pipeline = RAGPipeline(
        retriever=retriever,
        llm_gateway=llm,
        audit_db=AuditDB(tmp_path / "audit.sqlite3"),
    )

    response = pipeline.query(_request("وش وضعي؟"))

    assert retriever.calls == 0
    assert llm.calls == 0
    assert response.retrieval_metadata["admission_route"] == "ambiguous_labor_question"
    assert "حدّد موضوع الاستفسار" in response.answer


def test_mixed_labor_question_enters_rag_with_cleaned_query(tmp_path: Path) -> None:
    retriever = _CountingRetriever([_context()])
    llm = _CountingLLM()
    pipeline = RAGPipeline(
        retriever=retriever,
        llm_gateway=llm,
        audit_db=AuditDB(tmp_path / "audit.sqlite3"),
    )

    response = pipeline.query(_request("مساء الخير، كم عدد أيام الإجازة السنوية؟"))

    assert retriever.calls == 1
    assert llm.calls == 1
    assert retriever.queries == ["كم عدد أيام الإجازة السنوية؟"]
    assert response.citations
    assert response.retrieval_metadata["admission_route"] == "mixed_labor_query"
    assert response.retrieval_metadata["retrieval_gate_allowed"] is True


def test_retrieval_confidence_gate_stops_weak_matches_before_llm(tmp_path: Path) -> None:
    retriever = _CountingRetriever([_context(score=0.05)])
    llm = _CountingLLM()
    pipeline = RAGPipeline(
        retriever=retriever,
        llm_gateway=llm,
        audit_db=AuditDB(tmp_path / "audit.sqlite3"),
    )

    response = pipeline.query(_request("ما هي الإجازة السنوية؟"))

    assert retriever.calls == 1
    assert llm.calls == 0
    assert response.citations == []
    assert response.fallback_used is True
    assert response.retrieval_metadata["retrieval_gate_allowed"] is False
    assert "لم أجد في مصادر نظام العمل" in response.answer
