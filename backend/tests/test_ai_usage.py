from datetime import date
from decimal import Decimal
from types import SimpleNamespace

import pytest
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from test_learning import sample, body, index
from app.core.config import ProviderTokenPrice, Settings
from app.db.models import AIProviderCall, User
from app.services.ai_usage_report import estimated_cost, summarize_calls
from app.services.provider_usage import usage_scope
from edumind_ai_core.providers.telemetry import ProviderCallEvent, emit_provider_call


def call(**updates):
    return SimpleNamespace(**{**dict(operation='generate', model='test-model', task='summary',
        status='succeeded', attempt=1, error_code=None, latency_ms=100,
        input_tokens=100, output_tokens=10, thinking_tokens=5, cached_input_tokens=20,
        ), **updates})


def price():
    return ProviderTokenPrice(effective_date=date(2026, 1, 1), input_per_million='1',
        output_per_million='2', cached_input_per_million='0.25')


def test_cost_accounts_for_cache_and_thinking_and_keeps_unknowns_unmeasured():
    assert estimated_cost(call(), price()) == Decimal('0.000115')
    incomplete = call(); incomplete.output_tokens = None
    assert estimated_cost(incomplete, price()) is None
    assert estimated_cost(call(), None) is None
    cached_rate_missing = price().model_copy(update={'cached_input_per_million': None})
    assert estimated_cost(call(), cached_rate_missing) is None


def test_report_separates_count_tokens_and_preserves_partial_cost_coverage():
    failed = call(); failed.status = 'failed'; failed.error_code = 'provider_timeout'; failed.input_tokens = None
    counter = call(); counter.operation = 'count_tokens'; counter.input_tokens = 99999
    report = summarize_calls([call(), failed, counter], {'test-model': price()})
    totals = report['totals']
    assert totals['generation_calls'] == 2 and totals['count_token_calls'] == 1
    assert totals['input_tokens_known'] == 100
    assert totals['usage_incomplete_calls'] == 1
    assert totals['estimated_total_cost_usd'] is None
    assert Decimal(totals['known_estimated_cost_usd']) == Decimal('0.000115')
    assert report['error_counts'] == {'provider_timeout': 1}
    assert summarize_calls([])['totals']['estimated_total_cost_usd'] is None


def test_price_configuration_is_explicit_dated_and_rejects_invalid_rates():
    assert Settings(_env_file=None, ai_usage_prices_usd_json='').ai_usage_prices_usd == {}
    with pytest.raises(ValidationError):
        Settings(_env_file=None, ai_usage_prices_usd_json='{"x":{"input_per_million":-1}}')


def test_failed_generation_usage_survives_and_admin_endpoint_is_role_scoped(sample):
    client, engine, _settings, alice, bob, doc, _other = sample
    with Session(engine) as db:
        owner = db.scalar(select(User).where(User.email == 'alice@unit.test'))
        owner_id = owner.id
    factory = sessionmaker(engine)
    with usage_scope(factory, owner_id=owner_id, document_id=doc, origin='learning_v1'):
        emit_provider_call(ProviderCallEvent(operation='generate', task='mcq', model='test-model',
            latency_ms=25, status='failed', http_status=401, error_code='provider_authentication'))
    assert client.get('/api/v1/admin/ai-usage', headers=alice).status_code == 403
    assert client.get('/api/v1/admin/ai-usage').status_code == 401
    with Session(engine) as db:
        db.get(User, owner_id).role = 'admin'; db.commit()
        row = db.scalar(select(AIProviderCall))
        assert row.error_code == 'provider_authentication'
    response = client.get('/api/v1/admin/ai-usage?days=7', headers=alice)
    assert response.status_code == 200, response.text
    assert response.json()['usage']['totals']['failed_calls'] == 1
    for private in ('owner_id', 'document_id', 'trace_id', 'password', 'correct_option_id', owner_id):
        assert private not in response.text
    assert client.get('/api/v1/admin/ai-usage?days=91', headers=alice).status_code == 422


def test_learning_route_records_failed_call_with_its_request_id(sample, monkeypatch):
    from app.services import learning
    from edumind_ai_core.contracts.errors import fail
    client, engine, _settings, alice, _bob, doc, _other = sample
    index(client, doc, alice)

    class UnavailableProvider:
        def generate(self, request):
            emit_provider_call(ProviderCallEvent(operation='generate', task=request.task,
                model='test-model', status='failed', error_code='provider_authentication', latency_ms=1))
            raise fail('provider_authentication', 'private upstream text', 'provider')

    monkeypatch.setattr(learning, 'get_llm_provider', lambda _: UnavailableProvider())
    response = client.post(f'/api/v1/learning/documents/{doc}/generate', headers=alice, json=body('mcq'))
    assert response.status_code == 503
    with Session(engine) as db:
        record = db.scalar(select(AIProviderCall))
        assert record is not None and record.trace_id == response.headers['x-request-id']
        assert record.document_id == doc and record.origin == 'learning_v1'
        assert record.status == 'failed'
