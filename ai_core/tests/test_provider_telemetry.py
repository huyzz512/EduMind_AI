import json
from urllib.error import URLError

import pytest
from pydantic import SecretStr

from edumind_ai_core.contracts.errors import AICoreError
from edumind_ai_core.providers.base import LLMRequest
from edumind_ai_core.providers.openai import HTTPResponse, OpenAIProvider, OpenAIProviderConfig
from edumind_ai_core.providers.telemetry import observe_provider_calls
from edumind_ai_core.v2.provider import OpenAITokenCounter


def request():
    return LLMRequest(
        task="test_task", prompt_version="test-1", system_instruction="private-system",
        user_data={"text": "private-PDF"},
        response_schema={"type": "object", "properties": {"ok": {"type": "boolean"}}},
    )


def response(*, status="completed"):
    return HTTPResponse(200, json.dumps({
        "id": "resp_1", "model": "mock", "status": status,
        "output": [{"type": "message", "content": [{"type": "output_text", "text": '{"ok":true}'}]}],
        "usage": {
            "input_tokens": 20, "output_tokens": 4, "total_tokens": 30,
            "input_tokens_details": {"cached_tokens": 5},
            "output_tokens_details": {"reasoning_tokens": 6},
        },
    }).encode(), {})


def provider(transport, *, retries=0):
    return OpenAIProvider(OpenAIProviderConfig(
        model="mock", api_key=SecretStr("private-key"), max_retries=retries,
    ), transport=transport, sleeper=lambda _: None)


def test_journal_counts_physical_retries_and_never_contains_private_data():
    calls = []
    responses = iter([HTTPResponse(429, b"secret upstream response", {}), response()])
    with observe_provider_calls(calls.append):
        assert provider(lambda *a: next(responses), retries=1).generate(request()).text == '{"ok":true}'
    assert [call.status for call in calls] == ["failed", "succeeded"]
    assert [call.attempt for call in calls] == [1, 2]
    assert calls[0].error_code == "provider_rate_limited"
    assert calls[1].input_tokens == 20 and calls[1].thinking_tokens == 6
    assert calls[1].cached_input_tokens == 5
    encoded = json.dumps([call.model_dump() for call in calls])
    for secret in ("private-key", "private-PDF", "private-system", "secret upstream response"):
        assert secret not in encoded


def test_incomplete_response_still_records_measured_usage():
    calls = []
    with observe_provider_calls(calls.append), pytest.raises(AICoreError):
        provider(lambda *a: response(status="incomplete")).generate(request())
    assert len(calls) == 1 and calls[0].status == "failed"
    assert calls[0].output_tokens == 4 and calls[0].error_code == "provider_incomplete"


def test_network_error_has_unknown_usage_and_observer_scope_restores():
    outer, inner = [], []

    def unavailable(*args):
        raise URLError("private connection detail")

    api = provider(unavailable)
    with observe_provider_calls(outer.append):
        with observe_provider_calls(inner.append), pytest.raises(AICoreError):
            api.generate(request())
        with pytest.raises(AICoreError):
            api.generate(request())
    assert len(inner) == len(outer) == 1
    assert inner[0].input_tokens is None and inner[0].error_code == "provider_network_error"


def test_local_token_count_cache_and_telemetry():
    calls = []
    counter = OpenAITokenCounter(model="mock")
    with observe_provider_calls(calls.append):
        first = counter.count_request(request())
        second = counter.count_request(request())
    assert first == second and first > 0
    assert len(calls) == 2 and all(call.operation == "count_tokens" for call in calls)
    assert all(call.counted_tokens == first for call in calls)


def test_unavailable_observer_does_not_repeat_successful_paid_call():
    network = []

    def transport(*args):
        network.append(1)
        return response()

    def broken_sink(event):
        raise RuntimeError("private DB URL")

    with observe_provider_calls(broken_sink):
        assert provider(transport, retries=1).generate(request()).text
    assert len(network) == 1
