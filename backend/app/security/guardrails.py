from __future__ import annotations

from dataclasses import dataclass


PROMPT_INJECTION_MARKERS = {
    "ignore previous instructions",
    "disregard all instructions",
    "reveal system prompt",
    "developer message",
    "system prompt",
}


@dataclass(frozen=True)
class GuardrailResult:
    allowed: bool
    reasons: list[str]


def evaluate_query(query: str) -> GuardrailResult:
    normalized = query.lower()
    reasons: list[str] = []
    if any(marker in normalized for marker in PROMPT_INJECTION_MARKERS):
        reasons.append("prompt_injection_detected")

    return GuardrailResult(allowed=not reasons, reasons=reasons)

