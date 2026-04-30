from __future__ import annotations

from dataclasses import dataclass
import re

import httpx


@dataclass(frozen=True)
class LLMResult:
    answer: str
    provider_used: str
    fallback_used: bool
    answer_context_ids: tuple[str, ...] = ()
    provider_error: str | None = None


class LLMGateway:
    ARABIC_RE = re.compile(r"[\u0600-\u06FF]")
    NUMBER_RE = re.compile(r"\b\d+\b")
    TRUSTED_OFFICIAL_DOCUMENT_IDS = {
        "probation-period",
        "overtime-hours",
        "women-leaves",
        "end-of-service-award",
    }

    def __init__(self, provider: str, *, ollama_base_url: str, ollama_model: str) -> None:
        self.provider = provider
        self.ollama_base_url = ollama_base_url.rstrip("/")
        self.ollama_model = ollama_model

    @staticmethod
    def _context_score(item: dict[str, object]) -> float:
        return float(item.get("score", 0.0))

    @classmethod
    def _query_has_arabic(cls, query: str) -> bool:
        return bool(cls.ARABIC_RE.search(query))

    @staticmethod
    def _is_arabic_context(item: dict[str, object]) -> bool:
        return str(item.get("language", "")) == "ar" or str(item.get("section_type", "")) == "content_ar"

    @staticmethod
    def _is_official_context(item: dict[str, object]) -> bool:
        return str(item.get("section_type", "")) == "official_excerpt"

    @classmethod
    def _is_trusted_official_document(cls, item: dict[str, object]) -> bool:
        return str(item.get("document_id", "")) in cls.TRUSTED_OFFICIAL_DOCUMENT_IDS

    @classmethod
    def _maybe_promote_trusted_official_context(
        cls,
        *,
        query_has_arabic: bool,
        ranked: list[dict[str, object]],
        top: dict[str, object],
    ) -> dict[str, object]:
        if not query_has_arabic:
            return top
        if cls._is_official_context(top):
            return top
        if not cls._is_trusted_official_document(top):
            return top

        top_document_id = str(top.get("document_id", ""))
        top_score = cls._context_score(top)
        official_candidates = [
            item
            for item in ranked
            if str(item.get("document_id", "")) == top_document_id
            and cls._is_official_context(item)
            and cls._is_arabic_context(item)
        ]
        if not official_candidates:
            return top

        best_official = max(official_candidates, key=cls._context_score)
        if cls._context_score(best_official) >= top_score - 0.08:
            return best_official
        return top

    def select_contexts_for_answer(
        self, query: str, contexts: list[dict[str, object]], *, max_contexts: int = 2
    ) -> list[dict[str, object]]:
        if not contexts:
            return []

        prefer_arabic = self._query_has_arabic(query)
        ranked = sorted(contexts, key=self._context_score, reverse=True)
        if prefer_arabic:
            arabic_ranked = [item for item in ranked if self._is_arabic_context(item)]
            top = arabic_ranked[0] if arabic_ranked else ranked[0]
        else:
            top = ranked[0]
        top = self._maybe_promote_trusted_official_context(
            query_has_arabic=prefer_arabic,
            ranked=ranked,
            top=top,
        )
        top_score = self._context_score(top)
        selected: list[dict[str, object]] = [top]
        seen_chunk_ids = {str(top.get("chunk_id", ""))}
        has_secondary_arabic = False
        best_same_document_arabic: dict[str, object] | None = None

        if prefer_arabic:
            same_document_arabic = [
                item
                for item in ranked
                if str(item.get("document_id")) == str(top.get("document_id"))
                and self._is_arabic_context(item)
                and str(item.get("chunk_id", "")) not in seen_chunk_ids
            ]
            if same_document_arabic:
                best_same_document_arabic = max(
                    same_document_arabic,
                    key=self._context_score,
                )

        for item in ranked:
            if len(selected) >= max_contexts:
                break

            chunk_id = str(item.get("chunk_id", ""))
            if chunk_id in seen_chunk_ids:
                continue

            score = self._context_score(item)
            score_gap = top_score - score
            same_document = str(item.get("document_id")) == str(top.get("document_id"))
            is_arabic_context = self._is_arabic_context(item)

            if same_document and score_gap <= 0.16:
                if (
                    prefer_arabic
                    and not is_arabic_context
                    and best_same_document_arabic is not None
                    and str(best_same_document_arabic.get("chunk_id", "")) not in seen_chunk_ids
                    and self._context_score(best_same_document_arabic) >= score - 0.06
                ):
                    continue
                if prefer_arabic and not is_arabic_context and has_secondary_arabic:
                    continue
                selected.append(item)
                seen_chunk_ids.add(chunk_id)
                has_secondary_arabic = has_secondary_arabic or is_arabic_context
                continue

            if prefer_arabic and not is_arabic_context:
                continue

            if (not same_document) and score >= max(top_score * 0.9, top_score - 0.07):
                selected.append(item)
                seen_chunk_ids.add(chunk_id)
                has_secondary_arabic = has_secondary_arabic or is_arabic_context

        return selected

    def _official_support_note_arabic(
        self,
        *,
        primary_context: dict[str, object],
        official_context: dict[str, object],
    ) -> str | None:
        content = str(official_context.get("content", "")).strip()
        lowered = content.lower()

        if not content:
            return None

        if "accrued days" in lowered or "leave pay" in lowered or "parts of the year" in lowered:
            return (
                "وتؤكد الفقرة الرسمية في المصدر نفسه استحقاق بدل رصيد الإجازة المتراكمة، "
                "مع احتساب الجزء النسبي من السنة عند انتهاء العلاقة العمالية."
            )

        if "paid in advance" in lowered:
            return "وتؤكد الفقرة الرسمية في المصدر نفسه أن أجر الإجازة يُدفع مقدمًا."

        if "unlikely to recover" in lowered or "recovery period reaches a year" in lowered:
            return (
                "كما تضيف الفقرة الرسمية أنه إذا امتدت مدة العلاج إلى سنة أو ثبت طبيًا "
                "تعذر العودة للعمل، فقد تُعامل الحالة كعجز كامل مع إنهاء العقد والتعويض المستحق."
            )

        if "compensated for the injury" in lowered and "terminated" in lowered:
            return (
                "وتشير الفقرة الرسمية كذلك إلى إمكان إنهاء العلاقة العمالية مع التعويض "
                "المستحق عن الإصابة وفق الحالة الطبية."
            )

        numbers = self.NUMBER_RE.findall(content)
        if numbers:
            joined = "، ".join(numbers[:3])
            return (
                "وتؤكد الفقرة الرسمية في المصدر نفسه تفاصيل إضافية مرتبطة بهذه القاعدة، "
                f"ومنها أرقام الاستحقاق التالية: {joined}."
            )

        return "وتؤكد الفقرة الرسمية في المصدر نفسه تفاصيل إضافية داعمة لما ورد في الجواب."

    def _mock_answer(self, query: str, contexts: list[dict[str, object]]) -> str:
        if not contexts:
            return (
                "لم يتم العثور على سياق كافٍ داخل الحزمة الحالية للإجابة بثقة. "
                "يرجى إعادة صياغة السؤال أو توسيع نطاق المصادر."
            )

        top = contexts[0]
        title = str(top["title"])
        primary = str(top["content"]).strip()
        answer = f"بحسب المصدر '{title}'، {primary}"

        if len(contexts) > 1:
            secondary = contexts[1]
            secondary_text = str(secondary["content"]).strip()
            same_document = str(secondary.get("document_id")) == str(top.get("document_id"))
            query_has_arabic = self._query_has_arabic(query)
            secondary_is_arabic = self._is_arabic_context(secondary)

            if same_document and query_has_arabic and not secondary_is_arabic:
                support_note = self._official_support_note_arabic(
                    primary_context=top,
                    official_context=secondary,
                )
                if support_note:
                    answer += f" {support_note}"
            elif same_document:
                answer += f" كما يوضح المصدر نفسه أيضًا: {secondary_text}"
            else:
                answer += (
                    f" كما تشير مادة ذات صلة بعنوان "
                    f"'{secondary['title']}' إلى ما يلي: {secondary_text}"
                )

        return answer

    def _build_prompt(self, query: str, contexts: list[dict[str, object]]) -> str:
        context_lines = []
        for index, item in enumerate(contexts, start=1):
            context_lines.append(
                f"[{index}] {item['title']}\n"
                f"Source: {item['source_url']}\n"
                f"Content: {item['content']}"
            )
        context_block = "\n\n".join(context_lines)
        return (
            "أنت مساعد امتثال عربي. أجب بالعربية الفصحى بشكل واضح ومباشر، "
            "واعتمد فقط على السياق المرفق. إذا كان السياق غير كافٍ فقل ذلك بوضوح.\n\n"
            f"السؤال:\n{query}\n\n"
            f"السياق:\n{context_block}\n\n"
            "اكتب إجابة قصيرة ومهنية وتجنب الادعاءات غير الموجودة في السياق."
        )

    def _ollama_answer(self, query: str, contexts: list[dict[str, object]]) -> str:
        payload = {
            "model": self.ollama_model,
            "prompt": self._build_prompt(query, contexts),
            "stream": False,
            "options": {
                "temperature": 0.1,
            },
        }
        response = httpx.post(
            f"{self.ollama_base_url}/api/generate",
            json=payload,
            timeout=httpx.Timeout(connect=10.0, read=120.0, write=30.0, pool=10.0),
        )
        response.raise_for_status()
        data = response.json()
        answer = str(data.get("response", "")).strip()
        if not answer:
            raise ValueError("empty_ollama_response")
        return answer

    def generate_answer(self, query: str, contexts: list[dict[str, object]]) -> LLMResult:
        answer_contexts = self.select_contexts_for_answer(query, contexts)
        answer_context_ids = tuple(
            str(item.get("chunk_id", "")) for item in answer_contexts if item.get("chunk_id")
        )

        if self.provider != "ollama":
            return LLMResult(
                answer=self._mock_answer(query, answer_contexts),
                provider_used=self.provider,
                fallback_used=not bool(answer_contexts),
                answer_context_ids=answer_context_ids,
            )

        try:
            return LLMResult(
                answer=self._ollama_answer(query, answer_contexts),
                provider_used="ollama",
                fallback_used=False,
                answer_context_ids=answer_context_ids,
            )
        except Exception as exc:
            return LLMResult(
                answer=self._mock_answer(query, answer_contexts),
                provider_used="mock_fallback",
                fallback_used=True,
                answer_context_ids=answer_context_ids,
                provider_error=f"{type(exc).__name__}: {exc}",
            )
