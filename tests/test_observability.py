from backend.app.observability.tracing import elapsed_ms, new_audit_event_id, new_trace_id


def test_trace_ids_have_expected_prefixes() -> None:
    assert new_trace_id().startswith("trace_")
    assert new_audit_event_id().startswith("audit_")


def test_elapsed_ms_returns_non_negative_number() -> None:
    assert elapsed_ms(0.0) >= 0

