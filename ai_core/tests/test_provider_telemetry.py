import json
from urllib.error import URLError

import pytest
from pydantic import SecretStr

from edumind_ai_core.contracts.errors import AICoreError
from edumind_ai_core.providers.base import LLMRequest
from edumind_ai_core.providers.gemini import GeminiProvider, GeminiProviderConfig, HTTPResponse
from edumind_ai_core.providers.telemetry import observe_provider_calls
from edumind_ai_core.v2.provider import GeminiTokenCounter


def request():
    return LLMRequest(task='test_task', prompt_version='test-1', system_instruction='private-system',
        user_data={'text': 'private-PDF'}, response_schema={'type': 'object'})


def response(*, finish='STOP'):
    return HTTPResponse(200, json.dumps({'candidates': [{'finishReason': finish,
        'content': {'parts': [{'text': '{"ok":true}'}]}}],
        'usageMetadata': {'promptTokenCount': 20, 'candidatesTokenCount': 4,
            'thoughtsTokenCount': 6, 'cachedContentTokenCount': 5, 'totalTokenCount': 30}}).encode(), {})


def test_journal_counts_physical_retries_and_never_contains_private_data():
    calls = []
    responses = iter([HTTPResponse(429, b'secret upstream response', {}), response()])
    provider = GeminiProvider(GeminiProviderConfig(model='mock', api_key=SecretStr('private-key'), max_retries=1),
        transport=lambda *a: next(responses), sleeper=lambda _: None)
    with observe_provider_calls(calls.append):
        assert provider.generate(request()).text == '{"ok":true}'
    assert [c.status for c in calls] == ['failed', 'succeeded']
    assert [c.attempt for c in calls] == [1, 2]
    assert calls[0].error_code == 'provider_rate_limited'
    assert calls[1].input_tokens == 20 and calls[1].thinking_tokens == 6
    assert calls[1].cached_input_tokens == 5
    encoded = json.dumps([c.model_dump() for c in calls])
    for secret in ('private-key', 'private-PDF', 'private-system', 'secret upstream response'):
        assert secret not in encoded


def test_incomplete_response_still_records_measured_usage():
    calls = []
    provider = GeminiProvider(GeminiProviderConfig(model='mock', api_key=SecretStr('test'), max_retries=0),
        transport=lambda *a: response(finish='MAX_TOKENS'))
    with observe_provider_calls(calls.append), pytest.raises(AICoreError):
        provider.generate(request())
    assert len(calls) == 1
    assert calls[0].status == 'failed' and calls[0].http_status == 200
    assert calls[0].output_tokens == 4 and calls[0].error_code == 'provider_incomplete'


def test_network_error_has_unknown_usage_and_observer_scope_restores():
    outer, inner = [], []
    def unavailable(*a):
        raise URLError('private connection detail')
    provider = GeminiProvider(GeminiProviderConfig(model='mock', api_key=SecretStr('test'), max_retries=0),
        transport=unavailable)
    with observe_provider_calls(outer.append):
        with observe_provider_calls(inner.append), pytest.raises(AICoreError):
            provider.generate(request())
        with pytest.raises(AICoreError):
            provider.generate(request())
    assert len(inner) == len(outer) == 1
    assert inner[0].input_tokens is None and inner[0].http_status is None
    assert inner[0].error_code == 'provider_network_error'


def test_count_tokens_cache_does_not_inflate_generation_usage():
    calls, network = [], []
    def transport(*a):
        network.append(1)
        return HTTPResponse(200, b'{"totalTokens":42}', {})
    counter = GeminiTokenCounter(model='mock', api_key=SecretStr('test'), transport=transport)
    with observe_provider_calls(calls.append):
        assert counter.count('private text') == counter.count('private text') == 42
    assert len(network) == len(calls) == 1
    assert calls[0].operation == 'count_tokens' and calls[0].counted_tokens == 42
    assert calls[0].input_tokens is None


def test_unavailable_observer_does_not_repeat_a_successful_paid_call():
    calls = []
    def transport(*a):
        calls.append(1)
        return response()
    def broken_sink(event):
        raise RuntimeError('private DB URL')
    provider = GeminiProvider(GeminiProviderConfig(model='mock', api_key=SecretStr('test'), max_retries=1),
        transport=transport)
    with observe_provider_calls(broken_sink):
        assert provider.generate(request()).text
    assert len(calls) == 1
