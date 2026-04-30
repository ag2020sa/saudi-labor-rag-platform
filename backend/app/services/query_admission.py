from __future__ import annotations

from dataclasses import dataclass
import re


ARABIC_DIACRITICS_RE = re.compile(r"[\u0617-\u061A\u064B-\u0652]")
WORD_RE = re.compile(r"[\w\u0600-\u06FF]+")


def _normalize_arabic(text: str) -> str:
    normalized = ARABIC_DIACRITICS_RE.sub("", text.strip().lower())
    replacements = {
        "أ": "ا",
        "إ": "ا",
        "آ": "ا",
        "ى": "ي",
        "ة": "ه",
        "ؤ": "و",
        "ئ": "ي",
    }
    for source, target in replacements.items():
        normalized = normalized.replace(source, target)
    return re.sub(r"\s+", " ", normalized)


LABOR_DOMAIN_TERMS = {
    "العمل",
    "عامل",
    "العامل",
    "موظف",
    "الموظف",
    "صاحب العمل",
    "منشاه",
    "شركة",
    "عقد",
    "العقد",
    "راتب",
    "اجر",
    "اجور",
    "مكافاه",
    "نهايه الخدمه",
    "خدمه",
    "استقاله",
    "فصل",
    "انهاء",
    "اجازه",
    "سنويه",
    "مرضيه",
    "وضع",
    "عده",
    "دوام",
    "ساعات",
    "اضافي",
    "تجربه",
    "فتره التجربه",
    "اصابه عمل",
    "نظام العمل",
    "مكتب العمل",
    "الموارد البشريه",
    "حقوقي",
    "استحق",
    "اشتغلت",
    "خمس سنوات",
}

SPECIFIC_LABOR_TOPICS = {
    "اجازه",
    "سنويه",
    "مرضيه",
    "نهايه الخدمه",
    "مكافاه",
    "عقد",
    "راتب",
    "اجر",
    "استقاله",
    "فصل",
    "انهاء",
    "دوام",
    "ساعات",
    "اضافي",
    "فتره التجربه",
    "اصابه عمل",
    "نظام العمل",
}

QUESTION_SIGNALS = {
    "ما",
    "ماذا",
    "متى",
    "كيف",
    "كم",
    "هل",
    "ليش",
    "لماذا",
    "وش",
    "ايش",
    "ابي",
    "ابغى",
    "اريد",
    "احتاج",
}

GREETING_RE = re.compile(
    r"\b(السلام|سلام|صباح|مساء|مرحبا|هلا|اهلا|اهلين|حياك|يعطيك العافيه|كيف الحال|وش الاخبار)\b"
)

OUT_OF_SCOPE_RE = re.compile(
    r"\b(طقس|الطقس|امطار|حراره|اخبار|مباراه|سفر|مطعم|طبخ|برمجه|اسهم|بورصه|سياسه|رئيس|ترجمه|قصيده)\b"
)

VAGUE_HELP_RE = re.compile(r"\b(عندي سوال|ابي اسال|ابغى اسال|وش وضعي|ايش وضعي|مشكلتي|عندي مشكله)\b")


@dataclass(frozen=True)
class QueryAdmissionDecision:
    route: str
    allowed_for_retrieval: bool
    reason: str
    response: str | None = None
    normalized_query: str | None = None
    confidence: float = 1.0
    domain_signal_count: int = 0
    classifier: str = "semantic_admission_router"
    llm_classifier_used: bool = False


@dataclass(frozen=True)
class RetrievalConfidenceDecision:
    allowed: bool
    reason: str
    top_score: float
    min_score: float
    retrieved_count: int


def _contains_any(text: str, terms: set[str]) -> bool:
    return any(term in text for term in terms)


def _domain_signal_count(text: str) -> int:
    return sum(1 for term in LABOR_DOMAIN_TERMS if term in text)


def _has_question_signal(text: str) -> bool:
    tokens = set(WORD_RE.findall(text))
    return "؟" in text or "?" in text or bool(tokens & QUESTION_SIGNALS)


def _strip_leading_greeting(original_query: str) -> str:
    stripped = original_query.strip()
    stripped = re.sub(
        r"^(السلام عليكم|سلام عليكم|مساء الخير|صباح الخير|مرحبا|هلا|اهلا|أهلا|اهلين)[،,\s]+",
        "",
        stripped,
        flags=re.IGNORECASE,
    )
    return stripped.strip() or original_query.strip()


def classify_query_for_admission(query: str) -> QueryAdmissionDecision:
    normalized = _normalize_arabic(query)
    word_count = len(WORD_RE.findall(normalized))
    domain_count = _domain_signal_count(normalized)
    has_domain_signal = domain_count > 0
    has_specific_topic = _contains_any(normalized, SPECIFIC_LABOR_TOPICS)
    has_greeting = bool(GREETING_RE.search(normalized))
    has_question = _has_question_signal(normalized)
    has_out_of_scope_signal = bool(OUT_OF_SCOPE_RE.search(normalized))
    has_vague_help_signal = bool(VAGUE_HELP_RE.search(normalized))

    if has_domain_signal and has_greeting:
        return QueryAdmissionDecision(
            route="mixed_labor_query",
            allowed_for_retrieval=True,
            reason="greeting_with_labor_domain_signal",
            normalized_query=_strip_leading_greeting(query),
            confidence=0.9,
            domain_signal_count=domain_count,
        )

    if has_greeting and word_count <= 8 and not has_domain_signal:
        return QueryAdmissionDecision(
            route="greeting_only",
            allowed_for_retrieval=False,
            reason="greeting_without_labor_question",
            response=(
                "أهلًا بك. أستطيع مساعدتك في استفسارات نظام العمل السعودي مثل الإجازات، نهاية الخدمة، العقود، "
                "ساعات العمل، وفترة التجربة."
            ),
            normalized_query=normalized,
            confidence=0.9,
            domain_signal_count=domain_count,
        )

    if has_out_of_scope_signal and not has_domain_signal:
        return QueryAdmissionDecision(
            route="out_of_scope",
            allowed_for_retrieval=False,
            reason="out_of_scope_signal_without_labor_context",
            response=(
                "لا أستطيع تقديم معلومات خارج نطاق نظام العمل السعودي. "
                "يمكنني مساعدتك في أسئلة الإجازات، العقود، نهاية الخدمة، ساعات العمل، أو حقوق العامل وصاحب العمل."
            ),
            normalized_query=normalized,
            confidence=0.95,
            domain_signal_count=domain_count,
        )

    if has_specific_topic:
        return QueryAdmissionDecision(
            route="labor_law_query",
            allowed_for_retrieval=True,
            reason="specific_labor_domain_signal",
            normalized_query=query.strip(),
            confidence=0.9,
            domain_signal_count=domain_count,
        )

    if has_vague_help_signal:
        return QueryAdmissionDecision(
            route="ambiguous_labor_question",
            allowed_for_retrieval=False,
            reason="needs_labor_question_clarification",
            response=(
                "حتى أجيبك بدقة، حدّد موضوع الاستفسار: هل يتعلق بالإجازات، نهاية الخدمة، العقد، الراتب، ساعات العمل، "
                "أو فترة التجربة؟"
            ),
            normalized_query=normalized,
            confidence=0.78,
            domain_signal_count=domain_count,
        )

    if has_domain_signal and has_question:
        return QueryAdmissionDecision(
            route="labor_law_query",
            allowed_for_retrieval=True,
            reason="labor_domain_signal_with_question_intent",
            normalized_query=query.strip(),
            confidence=0.82,
            domain_signal_count=domain_count,
        )

    if has_domain_signal and not has_question:
        return QueryAdmissionDecision(
            route="ambiguous_labor_question",
            allowed_for_retrieval=False,
            reason="needs_labor_question_clarification",
            response=(
                "حتى أجيبك بدقة، حدّد موضوع الاستفسار: هل يتعلق بالإجازات، نهاية الخدمة، العقد، الراتب، ساعات العمل، "
                "أو فترة التجربة؟"
            ),
            normalized_query=normalized,
            confidence=0.78,
            domain_signal_count=domain_count,
        )

    if not has_domain_signal:
        return QueryAdmissionDecision(
            route="out_of_scope",
            allowed_for_retrieval=False,
            reason="no_labor_domain_signal",
            response=(
                "هذا الاستفسار لا يظهر أنه متعلق بنظام العمل السعودي. "
                "أعد صياغته بسياق وظيفي مثل الإجازة، العقد، نهاية الخدمة، الراتب، أو ساعات العمل."
            ),
            normalized_query=normalized,
            confidence=0.84,
            domain_signal_count=domain_count,
        )

    return QueryAdmissionDecision(
        route="ambiguous_labor_question",
        allowed_for_retrieval=False,
        reason="low_intent_clarity",
        response=(
            "أحتاج تفاصيل أكثر قبل البحث في المصادر. اذكر هل السؤال عن الإجازات، العقد، نهاية الخدمة، الراتب، أو ساعات العمل."
        ),
        normalized_query=normalized,
        confidence=0.7,
        domain_signal_count=domain_count,
    )


def evaluate_retrieval_confidence(
    *,
    admission: QueryAdmissionDecision,
    contexts: list[dict[str, object]],
    min_top_score: float = 0.18,
) -> RetrievalConfidenceDecision:
    if not contexts:
        return RetrievalConfidenceDecision(
            allowed=False,
            reason="no_contexts_retrieved",
            top_score=0.0,
            min_score=min_top_score,
            retrieved_count=0,
        )

    top_score = max(float(item.get("score", 0.0)) for item in contexts)
    if top_score < min_top_score:
        return RetrievalConfidenceDecision(
            allowed=False,
            reason="top_score_below_domain_threshold",
            top_score=top_score,
            min_score=min_top_score,
            retrieved_count=len(contexts),
        )

    if not admission.allowed_for_retrieval:
        return RetrievalConfidenceDecision(
            allowed=False,
            reason="admission_not_allowed_for_retrieval",
            top_score=top_score,
            min_score=min_top_score,
            retrieved_count=len(contexts),
        )

    return RetrievalConfidenceDecision(
        allowed=True,
        reason="retrieval_confidence_sufficient",
        top_score=top_score,
        min_score=min_top_score,
        retrieved_count=len(contexts),
    )
