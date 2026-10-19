from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core.config import Settings, get_settings
from app.core.http_hardening import install_http_hardening


def create_app(settings_override: Settings | None = None) -> FastAPI:
    settings = settings_override or get_settings()

    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description="API cho ung dung hoc tap EduMind AI",
        docs_url="/docs" if settings.environment != "production" else None,
        redoc_url="/redoc" if settings.environment != "production" else None,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
        expose_headers=["X-Request-ID", "Retry-After"],
    )

    application.include_router(api_router, prefix=settings.api_v1_prefix)

    # Step 11: request IDs, privacy-safe JSON logs, 429 throttling, error responses.
    install_http_hardening(application, settings)

    @application.get("/", tags=["System"])
    def home() -> dict[str, str]:
        return {
            "service": settings.app_name,
            "version": settings.app_version,
            "message": "EduMind AI backend is running",
        }

    return application


app = create_app()
