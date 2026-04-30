from __future__ import annotations

import re


EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
PHONE_RE = re.compile(r"(?:\+?966|0)?5\d{8}")
ID_RE = re.compile(r"\b\d{10}\b")


def redact_pii(text: str) -> str:
    text = EMAIL_RE.sub("[REDACTED_EMAIL]", text)
    text = PHONE_RE.sub("[REDACTED_PHONE]", text)
    return ID_RE.sub("[REDACTED_ID]", text)

