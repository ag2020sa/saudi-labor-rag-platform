from __future__ import annotations

from time import perf_counter
from uuid import uuid4


def new_trace_id() -> str:
    return f"trace_{uuid4().hex[:12]}"


def new_audit_event_id() -> str:
    return f"audit_{uuid4().hex[:12]}"


def elapsed_ms(start: float) -> int:
    return int((perf_counter() - start) * 1000)

