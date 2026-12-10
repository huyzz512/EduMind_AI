"""Aggregate measured AI activity. Missing usage/prices stay unmeasured."""
from collections import Counter, defaultdict
from datetime import timedelta
from decimal import Decimal
import math

from sqlalchemy import select

from app.core.config import ProviderTokenPrice
from app.db.models import AIJobV2, AIGenerationRunV2, AIProviderCall
from app.services.v2_jobs import now
from app.services.v2_quality_report import summarize


def percentile(values, fraction):
    if not values:
        return None
    ordered = sorted(values)
    return ordered[max(0, math.ceil(len(ordered) * fraction) - 1)]


def estimated_cost(call, price: ProviderTokenPrice | None):
    if call.operation != "generate" or price is None:
        return None
    created = getattr(call, "created_at", None)
    if created is not None and created.date() < price.effective_date:
        return None
    values = (call.input_tokens, call.output_tokens, call.cached_input_tokens, call.thinking_tokens)
    if any(type(value) is not int or value < 0 for value in values):
        return None
    input_count, output, cached, thinking = values
    if cached > input_count or (cached and price.cached_input_per_million is None):
        return None
    return ((input_count - cached) * price.input_per_million
        + cached * (price.cached_input_per_million or Decimal(0))
        + (output + thinking) * price.output_per_million) / Decimal(1_000_000)


def summarize_calls(calls, prices: dict[str, ProviderTokenPrice] | None = None):
    prices = prices or {}
    groups = defaultdict(list)
    errors = Counter()
    tasks = Counter()
    task_types, cache_tasks = Counter(), Counter()
    for call in calls:
        if getattr(call, "cache_hit", False):
            cache_tasks[getattr(call, "task_type", call.task)] += 1
            continue
        groups[call.model].append(call)
        tasks[call.task] += 1
        task_types[getattr(call, "task_type", call.task)] += 1
        if call.error_code:
            errors[call.error_code] += 1
    rows = []
    all_calls = [call for group in groups.values() for call in group]

    def totals(group):
        generated = [call for call in group if call.operation == "generate"]
        costs = [estimated_cost(call, prices.get(call.model)) for call in generated]
        known = [cost for cost in costs if cost is not None]
        complete = [call for call in generated if all(getattr(call, name) is not None for name in
            ("input_tokens", "output_tokens", "cached_input_tokens", "thinking_tokens"))]
        latency = [call.latency_ms for call in group]
        return {"calls": len(group), "generation_calls": len(generated),
            "count_token_calls": len(group) - len(generated),
            "failed_calls": sum(call.status == "failed" for call in group),
            "provider_retry_calls": sum(call.attempt > 1 for call in group),
            "input_tokens_known": sum(call.input_tokens or 0 for call in generated),
            "output_tokens_known": sum(call.output_tokens or 0 for call in generated),
            "thinking_tokens_known": sum(call.thinking_tokens or 0 for call in generated),
            "cached_input_tokens_known": sum(call.cached_input_tokens or 0 for call in generated),
            "usage_complete_calls": len(complete), "usage_incomplete_calls": len(generated) - len(complete),
            "latency_p50_ms": percentile(latency, .50), "latency_p95_ms": percentile(latency, .95),
            "priced_calls": len(known), "cost_unmeasured_calls": len(costs) - len(known),
            "known_estimated_cost_usd": str(sum(known, Decimal(0))) if known else None,
            "estimated_total_cost_usd": str(sum(known, Decimal(0))) if costs and len(known) == len(costs) else None}

    for model, group in sorted(groups.items()):
        price = prices.get(model)
        rows.append({"model": model, **totals(group),
            "price_effective_date": price.effective_date.isoformat() if price else None})
    return {"totals": {**totals(all_calls), "cache_hits": sum(cache_tasks.values())}, "by_model": rows,
            "error_counts": dict(errors), "task_counts": dict(tasks),
            "task_type_counts": dict(task_types), "cache_hit_counts": dict(cache_tasks),
            "cost_basis": "operator_configured_rates_not_invoice",
            "usage_basis": "observed_physical_calls_since_instrumentation",
            "limitations": ["Historical calls are not backfilled.",
                "Token counting is reported separately from generation usage.",
                "Missing usage or model prices never become a zero cost.",
                "Usage recording is best effort during database outages."]}


def build_report(db, *, days: int, prices=None):
    cutoff = now() - timedelta(days=days)
    columns = [AIProviderCall.model, AIProviderCall.task, AIProviderCall.operation,
        AIProviderCall.status, AIProviderCall.attempt, AIProviderCall.error_code,
        AIProviderCall.latency_ms, AIProviderCall.input_tokens, AIProviderCall.output_tokens,
        AIProviderCall.total_tokens, AIProviderCall.cached_input_tokens, AIProviderCall.thinking_tokens,
        AIProviderCall.created_at, AIProviderCall.task_type, AIProviderCall.cache_hit]
    calls = db.execute(select(*columns).where(AIProviderCall.created_at >= cutoff)).yield_per(1000)
    usage = summarize_calls(calls, prices)
    jobs = db.execute(select(AIJobV2.id, AIJobV2.status, AIJobV2.job_type)
        .where(AIJobV2.created_at >= cutoff)).all()
    runs = db.execute(select(AIGenerationRunV2.job_id, AIGenerationRunV2.validation_json)
        .join(AIJobV2, AIJobV2.id == AIGenerationRunV2.job_id).where(AIJobV2.created_at >= cutoff)).all()
    quality = summarize(jobs, runs)
    return {"window_days": days, "generated_at": now().isoformat(), "usage": usage, "quality": quality}
