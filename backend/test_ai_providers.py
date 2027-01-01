from unittest.mock import Mock, patch

import pytest
import requests

from app.adapters import ai_providers


def _response(body: dict, status_code: int = 200) -> Mock:
    response = Mock()
    response.ok = status_code < 400
    response.status_code = status_code
    response.json.return_value = body
    if status_code >= 400:
        response.raise_for_status.side_effect = requests.HTTPError(
            f"HTTP {status_code}"
        )
    return response


@patch.object(ai_providers, "CLOUDFLARE_ACCOUNT_ID", "account-id")
@patch.object(ai_providers, "CLOUDFLARE_API_TOKEN", "test-secret-token")
def test_cloudflare_generation_reads_chat_completions_response():
    response = _response({
        "success": True,
        "result": {
            "choices": [{"message": {"role": "assistant", "content": "Grounded answer"}}]
        },
    })
    with patch.object(ai_providers.requests, "post", return_value=response) as post:
        answer = ai_providers._generate_text_cloudflare(
            "question and evidence", model="@cf/google/gemma-4-26b-a4b-it"
        )

    assert answer == "Grounded answer"
    assert "/ai/run/@cf/google/gemma-4-26b-a4b-it" in post.call_args.args[0]
    assert post.call_args.kwargs["json"]["messages"][0]["content"] == "question and evidence"


@patch.object(ai_providers, "CLOUDFLARE_ACCOUNT_ID", "account-id")
@patch.object(ai_providers, "CLOUDFLARE_API_TOKEN", "test-secret-token")
def test_cloudflare_generation_keeps_legacy_response_compatibility():
    with patch.object(
        ai_providers.requests,
        "post",
        return_value=_response({"success": True, "result": {"response": "Legacy answer"}}),
    ):
        assert ai_providers._generate_text_cloudflare("prompt") == "Legacy answer"


@patch.object(ai_providers, "CLOUDFLARE_ACCOUNT_ID", "account-id")
@patch.object(ai_providers, "CLOUDFLARE_API_TOKEN", "test-secret-token")
def test_cloudflare_http_failure_is_raised_without_logging_secrets(caplog):
    response = _response(
        {"success": False, "errors": [{"code": 5028, "message": "model retired"}]},
        status_code=410,
    )
    with patch.object(ai_providers.requests, "post", return_value=response):
        with pytest.raises(requests.HTTPError):
            ai_providers._generate_text_cloudflare("private prompt")

    assert "status=410" in caplog.text
    assert "5028" in caplog.text
    assert "test-secret-token" not in caplog.text
    assert "private prompt" not in caplog.text


def test_ollama_generation_keeps_native_request_format():
    response = Mock()
    response.json.return_value = {"response": "Local answer"}
    with patch.object(ai_providers.requests, "post", return_value=response) as post:
        answer = ai_providers._generate_text_ollama(
            "prompt", url="http://localhost:11434/api/generate", model="llama3.2:3b"
        )

    assert answer == "Local answer"
    assert post.call_args.kwargs["json"]["stream"] is False
    assert post.call_args.kwargs["json"]["model"] == "llama3.2:3b"
