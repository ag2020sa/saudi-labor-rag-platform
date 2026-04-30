from pathlib import Path

from backend.app.services.llm_gateway import LLMResult
from backend.app.services.pipeline import RAGPipeline
from backend.app.storage.audit_db import AuditDB


class _StubRetriever:
    def __init__(self, contexts: list[dict[str, object]]) -> None:
        self._contexts = contexts

    def retrieve(self, query: str, limit: int = 3) -> list[dict[str, object]]:
        return self._contexts[:limit]


class _StubLLM:
    def __init__(self, answer: str, *, answer_context_ids: tuple[str, ...]) -> None:
        self.provider = "mock"
        self._result = LLMResult(
            answer=answer,
            provider_used="mock",
            fallback_used=False,
            answer_context_ids=answer_context_ids,
        )

    def generate_answer(self, query: str, contexts: list[dict[str, object]]) -> LLMResult:
        return self._result


def _context(chunk_id: str, content: str) -> dict[str, object]:
    return {
        "document_id": "annual-leave",
        "chunk_id": chunk_id,
        "section_type": "content_ar",
        "title": "Annual Leave",
        "source_url": "https://example.test/source",
        "content": content,
        "score": 0.9,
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


def test_answer_formatting_exposes_brief_and_detail_for_count_answer(tmp_path: Path) -> None:
    contexts = [
        _context(
            "annual-1",
            "الإجازة السنوية للعامل لا تقل عن 21 يومًا بأجر، وترتفع إلى 30 يومًا إذا أكمل العامل خمس سنوات متصلة لدى صاحب العمل.",
        )
    ]
    pipeline = RAGPipeline(
        retriever=_StubRetriever(contexts),
        llm_gateway=_StubLLM(
            "بحسب المصدر 'Annual Leave'، الإجازة السنوية للعامل لا تقل عن 21 يومًا بأجر، وترتفع إلى 30 يومًا إذا أكمل العامل خمس سنوات متصلة لدى صاحب العمل. وتفصيل إضافي عن الاستحقاق.",
            answer_context_ids=("annual-1",),
        ),
        audit_db=AuditDB(tmp_path / "audit.sqlite3"),
    )

    response = pipeline.query(_request("كم عدد أيام الإجازة السنوية بعد خمس سنوات؟"))
    assert "30 يومًا" in response.answer_brief
    assert response.answer_detail
    assert response.answer_mode == "brief_with_detail"


def test_answer_formatting_exposes_concise_yes_no_brief(tmp_path: Path) -> None:
    contexts = [
        _context(
            "annual-2",
            "لا يجوز استبدال الإجازة السنوية بمقابل نقدي أثناء استمرار العلاقة العمالية.",
        )
    ]
    pipeline = RAGPipeline(
        retriever=_StubRetriever(contexts),
        llm_gateway=_StubLLM(
            "لا، بحسب المصدر 'Annual Leave'، لا يجوز استبدال الإجازة السنوية بمقابل نقدي أثناء استمرار العلاقة العمالية. مع شرح داعم إضافي.",
            answer_context_ids=("annual-2",),
        ),
        audit_db=AuditDB(tmp_path / "audit.sqlite3"),
    )

    response = pipeline.query(_request("هل يجوز استبدال الإجازة السنوية بمقابل نقدي؟"))
    assert response.answer_brief.startswith("لا،")
    assert "لا يجوز استبدال الإجازة السنوية" in response.answer_brief
    assert response.answer_mode == "brief_with_detail"
