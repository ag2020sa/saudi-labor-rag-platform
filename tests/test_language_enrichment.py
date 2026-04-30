from backend.app.services.embeddings import embed_text, normalize_text, tokenize
from scripts.build_source_pack import build_source_pack


def test_tokenize_normalizes_arabic_variants() -> None:
    tokens = set(tokenize("إجازة الاجازة مرضية ونهاية الخدمة"))
    assert "اجازه" in tokens
    assert "اجازات" in tokens
    assert "مرضيه" in tokens
    assert "مكافاه" in set(tokenize("مكافأة نهاية الخدمة"))
    assert "خدمه" in tokens


def test_tokenize_strips_arabic_definite_article_when_helpful() -> None:
    tokens = set(tokenize("الاجازة المرضية"))
    assert "اجازه" in tokens
    assert "مرضيه" in tokens


def test_tokenize_strips_arabic_question_punctuation() -> None:
    tokens = set(tokenize("ما هي الإجازة المرضية؟"))
    assert "مرضيه" in tokens
    assert "مرضيه؟" not in tokens


def test_semantic_arabic_variants_share_same_vector() -> None:
    left = embed_text("إجازة سنوية ومكافأة نهاية الخدمة")
    right = embed_text("اجازه سنويه ومكافاه نهايه الخدمه")
    assert left == right


def test_build_source_pack_enriches_keywords_bilingually() -> None:
    payload = build_source_pack()
    annual_leave = next(
        document for document in payload["documents"] if document["document_id"] == "annual-leave"
    )
    keywords = set(annual_leave["keywords"])
    assert "annual leave" in keywords
    assert "الإجازة السنوية" in keywords
    assert "30 يوم" in keywords
