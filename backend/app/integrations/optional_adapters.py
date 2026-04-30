from __future__ import annotations


def adapter_status(module_name: str) -> dict[str, str | bool]:
    try:
        __import__(module_name)
    except ImportError:
        return {"module": module_name, "available": False, "status": "optional_not_installed"}
    return {"module": module_name, "available": True, "status": "available"}


def supported_optional_integrations() -> list[dict[str, str | bool]]:
    return [
        adapter_status("langchain"),
        adapter_status("langgraph"),
        adapter_status("llama_index"),
    ]

