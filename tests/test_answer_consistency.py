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
    def __init__(self, answer: str, *, answer_context_ids: tuple[str, ...], provider: str = "mock") -> None:
        self.provider = provider
        self._result = LLMResult(
            answer=answer,
            provider_used=provider,
            fallback_used=False,
            answer_context_ids=answer_context_ids,
        )

    def generate_answer(self, query: str, contexts: list[dict[str, object]]) -> LLMResult:
        return self._result


def _context(*, chunk_id: str, title: str, content: str) -> dict[str, object]:
    return {
        "document_id": "annual-leave" if "annual" in chunk_id else "policy-doc",
        "chunk_id": chunk_id,
        "section_type": "content_ar",
        "title": title,
        "source_url": "https://example.test/source",
        "content": content,
        "score": 0.91,
    }


def test_count_question_is_rewritten_when_answer_lacks_numeric_signal(tmp_path: Path) -> None:
    contexts = [
        _context(
            chunk_id="annual-1",
            title="Annual Leave",
            content="الإجازة السنوية ترتفع إلى 30 يومًا بعد خمس سنوات خدمة متصلة.",
        )
    ]
    pipeline = RAGPipeline(
        retriever=_StubRetriever(contexts),
        llm_gateway=_StubLLM("هذه سياسة عامة مرتبطة بالإجازات.", answer_context_ids=("annual-1",)),
        audit_db=AuditDB(tmp_path / "audit.sqlite3"),
    )

    response = pipeline.query(
        type(
            "Req",
            (),
            {
                "query": "كم عدد أيام الإجازة السنوية بعد خمس سنوات؟",
                "tenant_id": "demo",
                "user_id": "user",
                "roles": ["hr_officer"],
                "permissions": ["rag:query"],
                "project_id": "demo",
                "source_scope": "saudi_labor_law",
            },
        )(),
    )

    assert "30 يومًا" in response.answer
    assert response.retrieval_metadata["answer_rewritten_for_consistency"] is True
    assert response.retrieval_metadata["query_style"] == "count"


def test_yes_no_question_is_rewritten_with_explicit_prefix(tmp_path: Path) -> None:
    contexts = [
        _context(
            chunk_id="annual-2",
            title="Annual Leave",
            content="لا يجوز استبدال الإجازة السنوية بمقابل نقدي أثناء استمرار العلاقة العمالية.",
        )
    ]
    pipeline = RAGPipeline(
        retriever=_StubRetriever(contexts),
        llm_gateway=_StubLLM("بحسب السياسة العامة قد توجد ضوابط مختلفة.", answer_context_ids=("annual-2",)),
        audit_db=AuditDB(tmp_path / "audit.sqlite3"),
    )

    response = pipeline.query(
        type(
            "Req",
            (),
            {
                "query": "هل يجوز استبدال الإجازة السنوية بمقابل نقدي؟",
                "tenant_id": "demo",
                "user_id": "user",
                "roles": ["hr_officer"],
                "permissions": ["rag:query"],
                "project_id": "demo",
                "source_scope": "saudi_labor_law",
            },
        )(),
    )

    assert response.answer.startswith("لا،")
    assert response.retrieval_metadata["answer_rewritten_for_consistency"] is True
    assert response.retrieval_metadata["query_style"] == "yes_no"
