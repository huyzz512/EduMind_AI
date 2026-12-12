"""OpenAI Responses API adapter with strict structured output and bounded retries."""

import json
import os
import random
import re
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Annotated, Any, Literal, Protocol
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from pydantic import Field, SecretStr, field_validator

from edumind_ai_core.config import DEFAULT_OPENAI_MODEL
from edumind_ai_core.contracts.base import ContractModel, NonEmptyStr
from edumind_ai_core.contracts.errors import AICoreError, fail
from edumind_ai_core.providers.base import LLMRequest, LLMResponse, ProviderMetadata
from edumind_ai_core.providers.telemetry import ProviderCallEvent, emit_provider_call, usage_fields


ReasoningEffort = Literal["none", "low", "medium", "high", "xhigh", "max"]


class OpenAIProviderConfig(ContractModel):
    model: NonEmptyStr = DEFAULT_OPENAI_MODEL
    api_key: SecretStr = Field(exclude=True, repr=False)
    base_url: str = "https://api.openai.com/v1"
    timeout_seconds: Annotated[float, Field(gt=0, le=300, allow_inf_nan=False)] = 30.0
    max_retries: Annotated[int, Field(strict=True, ge=0, le=5)] = 2
    max_output_tokens: Annotated[int, Field(strict=True, ge=1, le=128000)] = 4096
    max_request_bytes: Annotated[int, Field(strict=True, ge=1)] = 2 * 1024 * 1024
    backoff_seconds: Annotated[float, Field(ge=0, le=10, allow_inf_nan=False)] = 1.0
    max_backoff_seconds: Annotated[float, Field(gt=0, le=60, allow_inf_nan=False)] = 8.0
    reasoning_effort: ReasoningEffort = "medium"
    store: bool = False

    @field_validator("api_key")
    @classmethod
    def nonblank_key(cls, value: SecretStr) -> SecretStr:
        if not value.get_secret_value().strip():
            raise ValueError("OpenAI API key is required")
        return value

    @field_validator("model")
    @classmethod
    def safe_model_name(cls, value: str) -> str:
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", value):
            raise ValueError("Use a bare OpenAI model identifier")
        return value

    @field_validator("base_url")
    @classmethod
    def safe_base_url(cls, value: str) -> str:
        normalized = value.rstrip("/")
        if not normalized.startswith("https://"):
            raise ValueError("OpenAI base URL must use HTTPS")
        return normalized

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> "OpenAIProviderConfig":
        env = os.environ if environ is None else environ
        key = env.get("OPENAI_API_KEY")
        if not key:
            raise fail("missing_api_key", "Set OPENAI_API_KEY explicitly", "provider_config")
        try:
            return cls(
                api_key=SecretStr(key),
                model=env.get("EDUMIND_AI_LLM_MODEL", DEFAULT_OPENAI_MODEL),
                base_url=env.get("OPENAI_BASE_URL", "https://api.openai.com/v1"),
                timeout_seconds=float(env.get("EDUMIND_AI_LLM_TIMEOUT_SECONDS", "30")),
                max_retries=int(env.get("EDUMIND_AI_LLM_MAX_RETRIES", "2")),
            )
        except (ValueError, TypeError):
            raise fail("invalid_provider_config", "Invalid OpenAI provider configuration", "provider_config") from None


@dataclass(frozen=True)
class HTTPResponse:
    status: int
    body: bytes
    headers: Mapping[str, str]


class HTTPTransport(Protocol):
    def __call__(self, url: str, headers: Mapping[str, str], body: bytes, timeout: float) -> HTTPResponse: ...


def urllib_transport(url: str, headers: Mapping[str, str], body: bytes, timeout: float) -> HTTPResponse:
    request = Request(url, data=body, headers=dict(headers), method="POST")
    try:
        with urlopen(request, timeout=timeout) as response:
            data = response.read(10 * 1024 * 1024 + 1)
            if len(data) > 10 * 1024 * 1024:
                raise fail("provider_response_too_large", "Provider response exceeds the size limit", "provider")
            return HTTPResponse(response.status, data, dict(response.headers))
    except HTTPError as exc:
        # Keep only a bounded body for safe classification below. Never log or expose it:
        # provider error messages can echo private input.
        status = exc.code
        headers_out = dict(exc.headers) if exc.headers else {}
        try:
            error_body = exc.read(64 * 1024 + 1)
            if len(error_body) > 64 * 1024:
                error_body = b""
        except OSError:
            error_body = b""
        exc.close()
        return HTTPResponse(status, error_body, headers_out)


def openai_json_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """Project a local schema into the strict Structured Outputs subset.

    Local Pydantic validation remains authoritative. Strict Structured Outputs
    requires every object property to be required and forbids extra properties.
    """
    allowed = {
        "$defs", "$ref", "type", "format", "title", "description", "enum",
        "items", "minItems", "maxItems", "minimum", "maximum",
        "exclusiveMinimum", "exclusiveMaximum", "multipleOf", "anyOf",
        "properties", "additionalProperties", "required", "pattern",
    }

    def clean(value: Any) -> Any:
        if isinstance(value, list):
            return [clean(item) for item in value]
        if not isinstance(value, dict):
            return value
        out: dict[str, Any] = {}
        for key, item in value.items():
            if key == "const":
                out["enum"] = [item]
            elif key == "oneOf":
                out["anyOf"] = clean(item)
            elif key in {"properties", "$defs"} and isinstance(item, dict):
                out[key] = {name: clean(child) for name, child in item.items()}
            elif key in allowed:
                out[key] = clean(item)
        properties = out.get("properties")
        if isinstance(properties, dict):
            out["required"] = list(properties)
            out["additionalProperties"] = False
        return out

    projected = clean(schema)
    if projected.get("type") != "object" or not isinstance(projected.get("properties"), dict):
        raise ValueError("Structured output root schema must be an object")
    return projected


class OpenAIProvider:
    def __init__(
        self,
        config: OpenAIProviderConfig,
        *,
        transport: HTTPTransport = urllib_transport,
        sleeper: Callable[[float], None] = time.sleep,
        monotonic: Callable[[], float] = time.monotonic,
        jitter: Callable[[], float] = random.random,
    ):
        self.config = config
        self.transport = transport
        self.sleeper = sleeper
        self.monotonic = monotonic
        self.jitter = jitter

    def generate(self, request: LLMRequest) -> LLMResponse:
        url = f"{self.config.base_url}/responses"
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.config.api_key.get_secret_value()}",
        }
        schema_name = re.sub(r"[^A-Za-z0-9_-]", "_", request.task)[:64] or "edumind_output"
        payload: dict[str, Any] = {
            "model": self.config.model,
            "instructions": request.system_instruction,
            "input": json.dumps(request.user_data, ensure_ascii=False, separators=(",", ":")),
            "text": {"format": {
                "type": "json_schema",
                "name": schema_name,
                "strict": True,
                "schema": openai_json_schema(request.response_schema),
            }},
            "max_output_tokens": self.config.max_output_tokens,
            "store": self.config.store,
        }
        # Standard GPT-4 models reject reasoning parameters. Chat variants of
        # GPT-5 are standard chat models too; unknown model IDs stay conservative.
        if self.config.model.startswith(("o1", "o3", "o4", "gpt-5")) and "-chat-" not in self.config.model:
            payload["reasoning"] = {"effort": self.config.reasoning_effort}
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        if len(body) > self.config.max_request_bytes:
            raise fail("provider_input_too_large", "Reduce source/schema batch before inference", "provider")
        started = self.monotonic()
        for attempt in range(1, self.config.max_retries + 2):
            response = None
            attempt_started = time.monotonic()
            try:
                response = self.transport(url, headers, body, self.config.timeout_seconds)
            except AICoreError as exc:
                self._record_call(request, attempt, attempt_started, response, exc.error.code)
                raise
            except (TimeoutError, URLError, OSError) as exc:
                code = "provider_timeout" if isinstance(exc, TimeoutError) or isinstance(getattr(exc, "reason", None), TimeoutError) else "provider_network_error"
                error = fail(code, "OpenAI request could not complete", "provider", retryable=True)
            else:
                if response.status == 200:
                    try:
                        result = self._parse_response(response, request, attempt, started)
                    except AICoreError as exc:
                        self._record_call(request, attempt, attempt_started, response, exc.error.code)
                        raise
                    self._record_call(request, attempt, attempt_started, response)
                    return result
                error = self._http_error(response.status, response.body)
            self._record_call(request, attempt, attempt_started, response, error.error.code)
            if not error.error.retryable or attempt > self.config.max_retries:
                raise error from None
            delay = self.config.backoff_seconds * 2 ** (attempt - 1) * (1 + self.jitter() * .25)
            if response:
                retry_header = next((v for k, v in response.headers.items() if k.lower() == "retry-after"), None)
                if retry_header:
                    try:
                        retry_delay = float(retry_header)
                        if retry_delay >= 0:
                            delay = max(delay, retry_delay)
                    except ValueError:
                        pass
            self.sleeper(min(delay, self.config.max_backoff_seconds))
        raise AssertionError("Bounded retry loop did not terminate")

    def _record_call(self, request, attempt, started, response, error_code=None):
        emit_provider_call(ProviderCallEvent(
            operation="generate", task=request.task, model=self.config.model,
            prompt_version=request.prompt_version, attempt=attempt,
            latency_ms=max(0.0, (time.monotonic() - started) * 1000),
            status="failed" if error_code else "succeeded", error_code=error_code,
            http_status=response.status if response else None,
            **(usage_fields(response.body) if response and response.status == 200 else {}),
        ))

    @staticmethod
    def _http_error(status: int, body: bytes = b"") -> AICoreError:
        codes = {
            400: "provider_bad_request", 401: "provider_authentication",
            402: "provider_billing", 403: "provider_permission_denied",
            404: "provider_model_not_found", 408: "provider_timeout",
            409: "provider_conflict", 429: "provider_rate_limited",
        }
        if status == 429:
            try:
                payload = json.loads(body)
                details = payload.get("error", {}) if isinstance(payload, dict) else {}
                upstream_code = details.get("code") if isinstance(details, dict) else None
                upstream_type = details.get("type") if isinstance(details, dict) else None
            except (UnicodeDecodeError, json.JSONDecodeError, TypeError):
                upstream_code = upstream_type = None
            quota_codes = {
                "insufficient_quota", "credit_balance_exhausted",
                "organization_usage_limit_exceeded", "organization_spend_limit_exceeded",
                "project_spend_limit_exceeded",
            }
            if upstream_type == "insufficient_quota" or upstream_code in quota_codes:
                return fail(
                    "provider_insufficient_quota",
                    "OpenAI organization or project usage/billing limit was reached",
                    "provider",
                )
        return fail(
            codes.get(status, "provider_unavailable" if status >= 500 else "provider_http_error"),
            f"OpenAI returned HTTP {status}", "provider",
            retryable=status in {408, 409, 429, 500, 502, 503, 504},
        )

    def _parse_response(self, response: HTTPResponse, request: LLMRequest, attempt: int, started: float) -> LLMResponse:
        try:
            data = json.loads(response.body)
            status = data.get("status")
            if status != "completed":
                code = "provider_incomplete" if status in {"incomplete", "in_progress", "queued"} else "invalid_provider_response"
                raise fail(code, "OpenAI response did not complete", "provider")
            texts: list[str] = []
            refused = False
            for item in data.get("output", []):
                if not isinstance(item, dict) or item.get("type") != "message":
                    continue
                for content in item.get("content", []):
                    if not isinstance(content, dict):
                        continue
                    if content.get("type") == "refusal":
                        refused = True
                    elif content.get("type") == "output_text" and isinstance(content.get("text"), str):
                        texts.append(content["text"])
            if refused:
                raise fail("provider_blocked", "OpenAI refused this request", "provider")
            text = "".join(texts)
            if not text.strip():
                raise fail("empty_provider_output", "OpenAI returned no usable text", "provider")
            usage = usage_fields(response.body)
            metadata = ProviderMetadata(
                model=data.get("model") or self.config.model,
                mode="real_model", prompt_version=request.prompt_version,
                latency_ms=max(0.0, (self.monotonic() - started) * 1000), attempts=attempt,
                input_tokens=usage.get("input_tokens"), output_tokens=usage.get("output_tokens"),
                total_tokens=usage.get("total_tokens"),
                cached_input_tokens=usage.get("cached_input_tokens"),
                reasoning_tokens=usage.get("thinking_tokens"),
                provider_response_id=data.get("id"),
            )
            return LLMResponse(text=text, metadata=metadata)
        except AICoreError:
            raise
        except (ValueError, TypeError, KeyError, AttributeError):
            raise fail("invalid_provider_response", "Malformed OpenAI response", "provider") from None
