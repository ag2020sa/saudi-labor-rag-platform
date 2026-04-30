from backend.app.services.embeddings import tokenize
from backend.app.storage.qdrant_store import QdrantStore


def _payload(
    *,
    section_type: str,
    language: str,
    content: str,
    keywords: list[str] | None = None,
    intent_tags: list[str] | None = None,
) -> dict[str, object]:
    return {
        "section_type": section_type,
        "language": language,
        "title": "Saudi Labor Law - Annual Leave",
        "keywords": keywords or [],
        "intent_tags": intent_tags or [],
        "content": content,
        "search_text": content,
    }


def test_arabic_query_prefers_curated_arabic_section() -> None:
    query = "كم عدد أيام الإجازة السنوية بعد خمس سنوات"
    query_tokens = set(tokenize(query))
    shared_content = "الإجازة السنوية ترتفع إلى 30 يوما بعد خمس سنوات خدمة متصلة."

    content_score, _ = QdrantStore._score_chunk(
        query=query,
        query_tokens=query_tokens,
        point_score=0.42,
        payload=_payload(
            section_type="content_ar",
            language="ar",
            content=shared_content,
        ),
    )
    official_score, _ = QdrantStore._score_chunk(
        query=query,
        query_tokens=query_tokens,
        point_score=0.42,
        payload=_payload(
            section_type="official_excerpt",
            language="en",
            content=shared_content,
        ),
    )

    assert content_score > official_score


def test_official_query_prefers_official_excerpt() -> None:
    query = "show me the official article text for annual leave"
    query_tokens = set(tokenize(query))
    shared_content = "Official annual leave text with the core labor law explanation."

    content_score, _ = QdrantStore._score_chunk(
        query=query,
        query_tokens=query_tokens,
        point_score=0.42,
        payload=_payload(
            section_type="content_ar",
            language="ar",
            content=shared_content,
            keywords=["annual leave", "labor law"],
        ),
    )
    official_score, _ = QdrantStore._score_chunk(
        query=query,
        query_tokens=query_tokens,
        point_score=0.42,
        payload=_payload(
            section_type="official_excerpt",
            language="en",
            content=shared_content,
            keywords=["annual leave", "official article", "labor law"],
        ),
    )

    assert official_score > content_score


def test_keyword_overlap_improves_chunk_score() -> None:
    query = "annual leave vacation policy"
    query_tokens = set(tokenize(query))
    shared_content = "General leave guidance for employees."

    plain_score, _ = QdrantStore._score_chunk(
        query=query,
        query_tokens=query_tokens,
        point_score=0.35,
        payload=_payload(
            section_type="content_ar",
            language="en",
            content=shared_content,
            keywords=[],
        ),
    )
    keyword_score, breakdown = QdrantStore._score_chunk(
        query=query,
        query_tokens=query_tokens,
        point_score=0.35,
        payload=_payload(
            section_type="content_ar",
            language="en",
            content=shared_content,
            keywords=["annual leave", "vacation policy"],
        ),
    )

    assert keyword_score > plain_score
    assert breakdown["keyword_overlap"] > 0


def test_intent_boost_improves_matching_domain() -> None:
    query = "ما هي مكافاه نهايه الخدمه؟"
    query_tokens = set(tokenize(query))
    shared_content = "شرح عام لحقوق العامل."

    unrelated_score, unrelated_breakdown = QdrantStore._score_chunk(
        query=query,
        query_tokens=query_tokens,
        point_score=0.35,
        payload=_payload(
            section_type="content_ar",
            language="ar",
            content=shared_content,
            keywords=["حقوق العامل"],
            intent_tags=["probation"],
        ),
    )
    matched_score, matched_breakdown = QdrantStore._score_chunk(
        query=query,
        query_tokens=query_tokens,
        point_score=0.35,
        payload=_payload(
            section_type="content_ar",
            language="ar",
            content=shared_content,
            keywords=["مكافأة نهاية الخدمة"],
            intent_tags=["end_of_service"],
        ),
    )

    assert matched_score > unrelated_score
    assert matched_breakdown["intent_boost"] > unrelated_breakdown["intent_boost"]


def test_specific_intent_outweighs_generic_leave_match() -> None:
    query = "ما هي الإجازة المرضية؟"
    query_tokens = set(tokenize(query))
    shared_content = "شرح موجز لحقوق العامل."

    annual_score, annual_breakdown = QdrantStore._score_chunk(
        query=query,
        query_tokens=query_tokens,
        point_score=0.35,
        payload=_payload(
            section_type="content_ar",
            language="ar",
            content=shared_content,
            keywords=["إجازة", "سنوية"],
            intent_tags=["annual_leave"],
        ),
    )
    sick_score, sick_breakdown = QdrantStore._score_chunk(
        query=query,
        query_tokens=query_tokens,
        point_score=0.35,
        payload=_payload(
            section_type="content_ar",
            language="ar",
            content=shared_content,
            keywords=["إجازة", "مرضية"],
            intent_tags=["sick_leave"],
        ),
    )

    assert sick_score > annual_score
    assert sick_breakdown["intent_signal"] > annual_breakdown["intent_signal"]
