from shopping_ai.observability import bind_request_id, redact_secrets


def test_request_id_is_created_and_preserved() -> None:
    generated = bind_request_id()
    assert generated.startswith("req_")
    assert bind_request_id("req_external") == "req_external"


def test_secret_fields_are_redacted() -> None:
    event = redact_secrets(None, "event", {"api_key": "secret", "store_id": "store_a"})
    assert event == {"api_key": "[REDACTED]", "store_id": "store_a"}
