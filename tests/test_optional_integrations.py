from backend.app.integrations.optional_adapters import supported_optional_integrations


def test_optional_integrations_report_without_crashing() -> None:
    payload = supported_optional_integrations()
    modules = {item["module"] for item in payload}
    assert {"langchain", "langgraph", "llama_index"} <= modules

