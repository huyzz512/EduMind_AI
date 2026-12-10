"""Request-ID, safe request logs, error handling, response headers and auth throttling.

This is development/MVP hardening, not a replacement for TLS, WAF, proxy limits,
centralized logging, durable queues or deployment-level security review.
"""
from time import perf_counter
from uuid import uuid4
import re

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.exception_handlers import http_exception_handler
from fastapi.responses import JSONResponse, Response
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.concurrency import run_in_threadpool

from app.core.config import Settings
from app.core.observability import configure_access_logger
from app.core.rate_limit import LocalAuthRateLimiter, RedisAuthRateLimiter


def install_http_hardening(app: FastAPI, settings: Settings) -> None:
    access_logger = configure_access_logger(settings.log_level)
    limiter_class = RedisAuthRateLimiter if settings.auth_rate_limit_redis_url else LocalAuthRateLimiter
    limiter_options = {"url": settings.auth_rate_limit_redis_url} if settings.auth_rate_limit_redis_url else {}
    app.state.auth_rate_limiter = limiter_class(**limiter_options,
        limit=settings.auth_rate_limit_requests,
        window_seconds=settings.auth_rate_limit_window_seconds,
    )

    @app.exception_handler(StarletteHTTPException)
    async def safe_http_error(request: Request, exc: StarletteHTTPException) -> Response:
        # Link stable AI error codes to the trace ID; never log the upstream message.
        detail = exc.detail if isinstance(exc.detail, str) else ""
        match = re.fullmatch(r"AI processing failed: ([a-z][a-z0-9_]{0,63})", detail)
        if match:
            access_logger.warning("ai_request_failed", extra={"safe_fields": {
                "request_id": getattr(request.state, "request_id", ""),
                "error_code": match.group(1), "status_code": exc.status_code,
            }})
        return await http_exception_handler(request, exc)

    @app.exception_handler(RequestValidationError)
    async def safe_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        # Pydantic's default errors may include `input` (e.g. password), so omit it.
        # Keep field paths/type for debugging and a generic detail for the client.
        errors = [{
            "loc": [str(part) for part in error.get("loc", [])],
            "type": str(error.get("type", "invalid")),
        } for error in exc.errors()]
        return JSONResponse(status_code=422, content={"detail": "Invalid request data", "errors": errors})

    @app.middleware("http")
    async def safe_http_middleware(request: Request, call_next) -> Response:
        # Always generate our own ID: do not reflect/log untrusted X-Request-ID.
        request_id = uuid4().hex
        request.state.request_id = request_id
        started = perf_counter()
        response: Response
        if (settings.auth_rate_limit_enabled and request.method == "POST"
                and request.url.path in {f"{settings.api_v1_prefix}/auth/login", f"{settings.api_v1_prefix}/auth/session-login", f"{settings.api_v1_prefix}/auth/register", f"{settings.api_v1_prefix}/auth/change-password"}):
            # Use the actual transport peer; untrusted forwarding headers are ignored.
            peer = request.client.host if request.client is not None else "unknown"
            allowed, retry_after = await run_in_threadpool(app.state.auth_rate_limiter.allow, peer)
            if not allowed:
                response = JSONResponse(
                    status_code=429,
                    content={"detail": "Too many authentication requests. Try again later."},
                    headers={"Retry-After": str(retry_after)},
                )
            else:
                response = await _call_safely(request, call_next, access_logger, request_id)
        else:
            response = await _call_safely(request, call_next, access_logger, request_id)

        # Apply security headers also to auth failures, validation errors and 500s.
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Frame-Options"] = "DENY"
        if request.url.path.startswith(settings.api_v1_prefix + "/"):
            response.headers["Cache-Control"] = "no-store"

        route = request.scope.get("route")
        route_template = getattr(route, "path", None) if route is not None else None
        # Never log request.url.path/query (could contain sensitive IDs or input).
        duration_ms = round((perf_counter() - started) * 1000, 2)
        access_logger.log(
            30 if duration_ms >= settings.slow_request_ms else 20,
            "slow_request" if duration_ms >= settings.slow_request_ms else "request_finished",
            extra={"safe_fields": {
                "request_id": request_id,
                "method": request.method,
                "route": route_template or "unmatched",
                "status_code": response.status_code,
                "duration_ms": duration_ms,
            }},
        )
        return response


async def _call_safely(request, call_next, logger, request_id):
    try:
        return await call_next(request)
    except Exception as exc:
        # Never include traceback/message: it may contain DB URL, PDF text or JWT.
        logger.error("unhandled_exception", extra={"safe_fields": {
            "request_id": request_id,
            "exception_type": type(exc).__name__,
        }})
        return JSONResponse(status_code=500, content={"detail": "Internal server error"})
