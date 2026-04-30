from backend.app.services.llm_gateway import LLMGateway


def _context(
    *,
    chunk_id: str,
    document_id: str,
    title: str,
    content: str,
    score: float,
    language: str = "ar",
    section_type: str = "content_ar",
) -> dict[str, object]:
    return {
        "chunk_id": chunk_id,
        "document_id": document_id,
        "title": title,
        "content": content,
        "score": score,
        "source_url": "https://example.test/source",
        "section_type": section_type,
        "language": language,
    }


def test_select_contexts_for_answer_limits_low_relevance_drift() -> None:
    gateway = LLMGateway("mock", ollama_base_url="http://127.0.0.1:11434", ollama_model="demo")
    contexts = [
        _context(
            chunk_id="sick-1",
            document_id="sick-leave",
            title="Sick Leave",
            content="Top sick leave chunk.",
            score=0.82,
        ),
        _context(
            chunk_id="sick-2",
            document_id="sick-leave",
            title="Sick Leave",
            content="Second sick leave chunk.",
            score=0.75,
        ),
        _context(
            chunk_id="annual-1",
            document_id="annual-leave",
            title="Annual Leave",
            content="Lower relevance annual leave chunk.",
            score=0.49,
        ),
    ]

    selected = gateway.select_contexts_for_answer("ما هي الإجازة المرضية؟", contexts)
    assert [item["chunk_id"] for item in selected] == ["sick-1", "sick-2"]


def test_mock_answer_uses_primary_and_secondary_selected_contexts() -> None:
    gateway = LLMGateway("mock", ollama_base_url="http://127.0.0.1:11434", ollama_model="demo")
    contexts = [
        _context(
            chunk_id="annual-1",
            document_id="annual-leave",
            title="Annual Leave",
            content="الإجازة السنوية ترتفع إلى 30 يومًا بعد خمس سنوات خدمة.",
            score=0.88,
        ),
        _context(
            chunk_id="annual-2",
            document_id="annual-leave",
            title="Annual Leave",
            content="ولا يجوز استبدالها بمقابل نقدي أثناء استمرار العلاقة العمالية.",
            score=0.8,
        ),
        _context(
            chunk_id="other-1",
            document_id="overtime-hours",
            title="Overtime",
            content="ساعات العمل الإضافية تستحق زيادة في الأجر.",
            score=0.42,
        ),
    ]

    result = gateway.generate_answer("كم عدد أيام الإجازة السنوية؟", contexts)
    assert "30 يومًا" in result.answer
    assert "ولا يجوز استبدالها" in result.answer
    assert "ساعات العمل الإضافية" not in result.answer
    assert result.answer_context_ids == ("annual-1", "annual-2")


def test_arabic_query_prefers_arabic_answer_contexts_over_english_excerpt() -> None:
    gateway = LLMGateway("mock", ollama_base_url="http://127.0.0.1:11434", ollama_model="demo")
    contexts = [
        _context(
            chunk_id="annual-en-1",
            document_id="annual-leave",
            title="Annual Leave",
            content=(
                "An employee shall be entitled to a wage for the accrued days of the leave "
                "if he leaves the work without using such leave. The employee is also entitled "
                "to a leave pay for the parts of the year in proportion to the part he spent at work."
            ),
            score=0.9,
            language="en",
            section_type="official_excerpt",
        ),
        _context(
            chunk_id="annual-ar-1",
            document_id="annual-leave",
            title="Annual Leave",
            content="الإجازة السنوية للعامل لا تقل عن 21 يومًا بأجر.",
            score=0.86,
            language="ar",
            section_type="content_ar",
        ),
        _context(
            chunk_id="annual-ar-2",
            document_id="other-annual",
            title="Annual Leave Related",
            content="معلومة عربية أقل صلة من وثيقة أخرى.",
            score=0.81,
            language="ar",
            section_type="content_ar",
        ),
    ]

    result = gateway.generate_answer("ما هي الإجازة السنوية؟", contexts)
    assert "الإجازة السنوية للعامل" in result.answer
    assert "وتؤكد الفقرة الرسمية" in result.answer
    assert "An employee shall be entitled" not in result.answer
    assert result.answer_context_ids == ("annual-ar-1", "annual-en-1")


def test_arabic_query_keeps_arabic_secondary_when_it_is_better_than_english_excerpt() -> None:
    gateway = LLMGateway("mock", ollama_base_url="http://127.0.0.1:11434", ollama_model="demo")
    contexts = [
        _context(
            chunk_id="annual-en-1",
            document_id="annual-leave",
            title="Annual Leave",
            content=(
                "An employee shall be entitled to a wage for the accrued days of the leave "
                "if he leaves the work without using such leave."
            ),
            score=0.9,
            language="en",
            section_type="official_excerpt",
        ),
        _context(
            chunk_id="annual-ar-1",
            document_id="annual-leave",
            title="Annual Leave",
            content="الإجازة السنوية للعامل لا تقل عن 21 يومًا بأجر.",
            score=0.86,
            language="ar",
            section_type="content_ar",
        ),
        _context(
            chunk_id="annual-ar-2",
            document_id="annual-leave",
            title="Annual Leave",
            content="وترتفع إلى 30 يومًا بعد خمس سنوات خدمة متصلة.",
            score=0.89,
            language="ar",
            section_type="content_ar",
        ),
    ]

    result = gateway.generate_answer("ما هي الإجازة السنوية؟", contexts)
    assert "الإجازة السنوية للعامل" in result.answer
    assert "30 يومًا" in result.answer
    assert "وتؤكد الفقرة الرسمية" not in result.answer
    assert set(result.answer_context_ids) == {"annual-ar-1", "annual-ar-2"}


def test_trusted_official_arabic_excerpt_is_promoted_for_answer_context() -> None:
    gateway = LLMGateway("mock", ollama_base_url="http://127.0.0.1:11434", ollama_model="demo")
    contexts = [
        _context(
            chunk_id="probation-ar-1",
            document_id="probation-period",
            title="Probation",
            content="فترة التجربة يجب أن تُذكر صراحة في عقد العمل.",
            score=0.91,
            language="ar",
            section_type="content_ar",
        ),
        _context(
            chunk_id="probation-official-1",
            document_id="probation-period",
            title="Probation",
            content=(
                "لا يجوز وضع العامل تحت التجربة أكثر من مرة واحدة لدى صاحب عمل واحد. "
                "واستثناء من ذلك يجوز باتفاق طرفي العقد - كتابة - إخضاع العامل لفترة تجربة أخرى."
            ),
            score=0.86,
            language="ar",
            section_type="official_excerpt",
        ),
    ]

    result = gateway.generate_answer("ما هي فترة التجربة؟", contexts)
    assert result.answer_context_ids == ("probation-official-1", "probation-ar-1")
    assert result.answer.startswith("بحسب المصدر 'Probation'، لا يجوز وضع العامل تحت التجربة")


def test_untrusted_document_keeps_curated_arabic_as_primary_answer_context() -> None:
    gateway = LLMGateway("mock", ollama_base_url="http://127.0.0.1:11434", ollama_model="demo")
    contexts = [
        _context(
            chunk_id="annual-ar-1",
            document_id="annual-leave",
            title="Annual Leave",
            content="الإجازة السنوية للعامل لا تقل عن 21 يومًا بأجر.",
            score=0.9,
            language="ar",
            section_type="content_ar",
        ),
        _context(
            chunk_id="annual-official-1",
            document_id="annual-leave",
            title="Annual Leave",
            content="يستحق العامل عن كل عام إجازة سنوية لا تقل مدتها عن واحد وعشرين يوماً.",
            score=0.86,
            language="ar",
            section_type="official_excerpt",
        ),
    ]

    result = gateway.generate_answer("ما هي الإجازة السنوية؟", contexts)
    assert result.answer_context_ids == ("annual-ar-1", "annual-official-1")
