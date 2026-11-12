"""Gemini generateContent REST adapter; no SDK, network calls, or key loading at import."""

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

from edumind_ai_core.config import DEFAULT_GEMINI_MODEL
from edumind_ai_core.contracts.base import ContractModel, NonEmptyStr
from edumind_ai_core.contracts.errors import AICoreError, fail
from edumind_ai_core.providers.base import LLMRequest, LLMResponse, ProviderMetadata
from edumind_ai_core.providers.telemetry import ProviderCallEvent, emit_provider_call, usage_fields


class GeminiProviderConfig(ContractModel):
    model: NonEmptyStr = DEFAULT_GEMINI_MODEL
    api_key: SecretStr = Field(exclude=True, repr=False)
    timeout_seconds: Annotated[float, Field(gt=0, le=300, allow_inf_nan=False)] = 30.0
    max_retries: Annotated[int, Field(strict=True, ge=0, le=5)] = 2
    max_output_tokens: Annotated[int, Field(strict=True, ge=1, le=65536)] = 4096
    max_request_bytes: Annotated[int, Field(strict=True, ge=1)] = 1024 * 1024
    backoff_seconds: Annotated[float, Field(ge=0, le=10, allow_inf_nan=False)] = 1.0
    max_backoff_seconds: Annotated[float, Field(gt=0, le=60, allow_inf_nan=False)] = 8.0
    thinking_level: Literal["minimal", "low", "medium", "high"] | None = None

    @field_validator("api_key")
    @classmethod
    def nonblank_key(cls, value: SecretStr) -> SecretStr:
        if not value.get_secret_value().strip():
            raise ValueError("Gemini API key is required")
        return value

    @field_validator("model")
    @classmethod
    def safe_model_name(cls, value: str) -> str:
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", value):
            raise ValueError("Use a bare Gemini model identifier")
        return value

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> "GeminiProviderConfig":
        env = os.environ if environ is None else environ
        key = env.get("GEMINI_API_KEY") or env.get("GOOGLE_API_KEY")
        if not key:
            raise fail("missing_api_key", "Set GEMINI_API_KEY or GOOGLE_API_KEY explicitly", "provider_config")
        try:
            return cls(
                api_key=SecretStr(key),
                model=env.get("EDUMIND_AI_LLM_MODEL", DEFAULT_GEMINI_MODEL),
                timeout_seconds=float(env.get("EDUMIND_AI_LLM_TIMEOUT_SECONDS", "30")),
                max_retries=int(env.get("EDUMIND_AI_LLM_MAX_RETRIES", "2")),
            )
        except (ValueError, TypeError):
            raise fail("invalid_provider_config", "Invalid Gemini provider configuration", "provider_config") from None


@dataclass(frozen=True)
class HTTPResponse:
    status: int
    body: bytes
    headers: Mapping[str, str]


class HTTPTransport(Protocol):
    def __call__(self, url: str, headers: Mapping[str, str], body: bytes, timeout: float) -> HTTPResponse: ...


def urllib_transport(url: str, headers: Mapping[str, str], body: bytes, timeout: float) -> HTTPResponse:
    req = Request(url, data=body, headers=dict(headers), method="POST")
    try:
        with urlopen(req, timeout=timeout) as response:
            data = response.read(10 * 1024 * 1024 + 1)
            if len(data) > 10 * 1024 * 1024:
                raise fail("provider_response_too_large", "Provider response exceeds the size limit", "provider")
            return HTTPResponse(response.status, data, dict(response.headers))
    except HTTPError as exc:
        # Error response bodies may echo prompts/keys. Do not retain or expose them.
        status = exc.code
        headers_out = dict(exc.headers) if exc.headers else {}
        exc.close()
        return HTTPResponse(status, b"", headers_out)


def gemini_json_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """Remove provider-unsupported annotations; retain the full schema for local parsing.

    The API JSON Schema subset is not the local validation policy. In particular,
    arbitrary minLength, pattern and discriminator checks are enforced by Pydantic.
    """
    allowed = {"$id", "$defs", "$ref", "$anchor", "type", "format", "title", "description", "enum", "items", "prefixItems", "minItems", "maxItems", "minimum", "maximum", "anyOf", "oneOf", "properties", "additionalProperties", "required", "propertyOrdering"}

    def clean(value: Any) -> Any:
        if isinstance(value, list):
            return [clean(item) for item in value]
        if not isinstance(value, dict):
            return value
        out = {}
        for key, item in value.items():
            if key == "const":
                out["enum"] = [item]
            elif key in {"properties", "$defs"}:
                out[key] = {name: clean(child) for name, child in item.items()}
            elif key in allowed:
                out[key] = clean(item)
        return out

    return clean(schema)


class GeminiProvider:
    def __init__(
        self,
        config: GeminiProviderConfig,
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
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.config.model}:generateContent"
        headers = {"Content-Type": "application/json", "x-goog-api-key": self.config.api_key.get_secret_value()}
        generation_config = {
            "responseMimeType": "application/json",
            "responseJsonSchema": gemini_json_schema(request.response_schema),
            "maxOutputTokens": self.config.max_output_tokens,
        }
        if self.config.thinking_level is not None:
            generation_config["thinkingConfig"] = {"thinkingLevel": self.config.thinking_level.upper()}
        body = json.dumps({
            "systemInstruction": {"parts": [{"text": request.system_instruction}]},
            "contents": [{"role": "user", "parts": [{"text": json.dumps(request.user_data, ensure_ascii=False)}]}],
            "generationConfig": generation_config,
        }, ensure_ascii=False).encode("utf-8")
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
                error = fail(code, "Gemini request could not complete", "provider", retryable=True)
            else:
                if response.status == 200:
                    try:
                        result = self._parse_response(response, request, attempt, started)
                    except AICoreError as exc:
                        self._record_call(request, attempt, attempt_started, response, exc.error.code)
                        raise
                    self._record_call(request, attempt, attempt_started, response)
                    return result
                error = self._http_error(response.status)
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
        emit_provider_call(ProviderCallEvent(operation="generate", task=request.task,
            model=self.config.model, prompt_version=request.prompt_version, attempt=attempt,
            latency_ms=max(0.0, (time.monotonic() - started) * 1000),
            status="failed" if error_code else "succeeded", error_code=error_code,
            http_status=response.status if response else None,
            **(usage_fields(response.body) if response and response.status == 200 else {})))

    @staticmethod
    def _http_error(status: int) -> AICoreError:
        codes = {400: "provider_bad_request", 401: "provider_authentication", 402: "provider_billing", 403: "provider_permission_denied", 404: "provider_model_not_found", 408: "provider_timeout", 429: "provider_rate_limited"}
        return fail(codes.get(status, "provider_unavailable" if status >= 500 else "provider_http_error"), f"Gemini returned HTTP {status}", "provider", retryable=status in {408, 429, 500, 502, 503, 504})

    def _parse_response(self, response: HTTPResponse, request: LLMRequest, attempt: int, started: float) -> LLMResponse:
        try:
            data = json.loads(response.body)
            if data.get("promptFeedback", {}).get("blockReason"):
                raise fail("provider_blocked", "Gemini blocked this request", "provider")
            candidates = data.get("candidates", [])
            if len(candidates) != 1:
                raise fail("invalid_provider_response", "Expected exactly one Gemini candidate", "provider")
            candidate = candidates[0]
            if candidate.get("finishReason") != "STOP":
                raise fail("provider_incomplete", "Gemini output was blocked or incomplete", "provider")
            parts = candidate["content"]["parts"]
            text = "".join(part.get("text", "") for part in parts if not part.get("thought", False))
            if not text.strip():
                raise fail("empty_provider_output", "Gemini returned no usable text", "provider")
            usage = data.get("usageMetadata", {})
            metadata = ProviderMetadata(
                model=self.config.model, mode="real_model", prompt_version=request.prompt_version,
                latency_ms=max(0.0, (self.monotonic() - started) * 1000), attempts=attempt,
                input_tokens=usage.get("promptTokenCount"), output_tokens=usage.get("candidatesTokenCount"),
                total_tokens=usage.get("totalTokenCount"), provider_response_id=data.get("responseId"),
            )
            return LLMResponse(text=text, metadata=metadata)
        except AICoreError:
            raise
        except (ValueError, TypeError, KeyError, AttributeError):
            raise fail("invalid_provider_response", "Malformed Gemini response", "provider") from None
