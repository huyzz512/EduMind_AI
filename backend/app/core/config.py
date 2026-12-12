from functools import lru_cache
from pathlib import Path
from typing import Literal
from datetime import date
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# __file__ ở backend/app/core/config.py -> parents[2] là backend/
BACKEND_DIR = Path(__file__).resolve().parents[2]


class ProviderTokenPrice(BaseModel):
    """Operator-supplied USD rates, never assumed current or treated as an invoice."""
    model_config = ConfigDict(extra="forbid")
    effective_date: date
    input_per_million: Decimal = Field(ge=0, allow_inf_nan=False)
    output_per_million: Decimal = Field(ge=0, allow_inf_nan=False)
    cached_input_per_million: Decimal | None = Field(default=None, ge=0, allow_inf_nan=False)


class Settings(BaseSettings):
    """Đọc cấu hình từ biến môi trường hoặc backend/.env."""

    app_name: str = "EduMind AI API"
    app_version: str = "0.9.0"
    environment: Literal["development", "test", "production"] = "development"
    # Avoid colliding with generic host/tooling variables such as DEBUG=release.
    debug: bool = Field(default=False, validation_alias="APP_DEBUG")
    api_v1_prefix: str = "/api/v1"

    # Step 11: safe structured logs and auth endpoint throttling (per process).
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    auth_rate_limit_enabled: bool = True
    auth_rate_limit_requests: int = Field(default=30, ge=1, le=10000)
    auth_rate_limit_window_seconds: int = Field(default=60, ge=1, le=3600)
    auth_rate_limit_redis_url: str | None = None
    slow_request_ms: int = Field(default=1500, ge=100, le=120000)
    cors_origins: list[str] = Field(default_factory=lambda: [
        "http://localhost:3000", "http://127.0.0.1:3000"
    ])

    # Không có mặc định: cần tự cấu hình DB, tránh kết nối nhầm cơ sở dữ liệu.
    database_url: str | None = None

    # KHÁC mật khẩu PostgreSQL: khoá ngẫu nhiên để ký JWT.
    # Bắt buộc >= 32 ký tự. Không để giá trị thật vào Git.
    jwt_secret_key: str | None = None
    jwt_access_token_minutes: int = Field(default=30, ge=1, le=1440)
    browser_session_hours: int = Field(default=72, ge=1, le=168)  # 1..7 days, HttpOnly cookie

    # Private development file storage (not exposed as StaticFiles).
    # In Docker/production use persistent volume or object storage adapter.
    upload_dir: Path = BACKEND_DIR / "uploads"
    max_upload_bytes: int = Field(default=15 * 1024 * 1024, ge=1024, le=50 * 1024 * 1024)
    # Local fast-start is optional; the independent PDF worker recovers persisted jobs.
    pdf_background_tasks_enabled: bool = True
    pdf_lease_seconds: int = Field(default=120, ge=30, le=3600)
    pdf_poll_seconds: float = Field(default=2.0, ge=0.2, le=30)

    @field_validator("upload_dir", mode="before")
    @classmethod
    def resolve_upload_root(cls, value):
        # The same .env is read by API, workers and root-level tools.
        path = Path(value)
        return path if path.is_absolute() else (BACKEND_DIR.parent / path).resolve()

    # Step 7: explicit mode. Fixture hashing is NOT semantic AI.
    embedding_mode: Literal["disabled", "fixture_test", "real_model"] = "disabled"
    bge_model_path: Path | None = None
    bge_model_revision: str | None = None
    bge_device: str = "cpu"

    # Step 8: never auto-call paid model; fixture is explicit and blocked in production.
    llm_mode: Literal["disabled", "fixture_test", "real_model"] = "disabled"
    openai_api_key: str | None = None  # secret only in backend/.env; never expose in responses
    openai_base_url: str = "https://api.openai.com/v1"
    llm_model: str = "gpt-4o-mini"
    llm_fast_model: str | None = None
    max_context_tokens: int = Field(default=3000, ge=128, le=32000)
    # User-facing learning and retrieval may use a different model without
    # invalidating knowledge prepared with llm_model.
    learning_llm_model: str | None = None
    review_llm_model: str = "gpt-4o-mini"
    # Additional independent verification pass. Disabled unless explicitly opted in.
    # If enabled, consent from the learning request is still required.
    quality_semantic_review_enabled: bool = False
    # V2 is opt-in. Platform readiness is separate from feature selection.
    ai_pipeline_v2_enabled: bool = False
    # Durable PostgreSQL queue with optional Redis wakeups.
    ai_v2_queue_enabled: bool = False
    # Stage 3: explicit opt-in to paid OpenAI preparation via the queued worker.
    ai_v2_preparation_enabled: bool = False
    # Stage 3B opt-in; does NOT switch the user-facing v1 endpoints.
    ai_v2_generation_enabled: bool = False
    ai_v2_qa_enabled: bool = False
    qa_reranker_model_path: Path | None = None
    qa_reranker_revision: str | None = Field(default=None, pattern=r"^[0-9a-f]{40}$")
    qa_reranker_device: str = "cpu"
    qa_reranker_batch_size: int = Field(default=4, ge=1, le=16)
    qa_reranker_max_length: int = Field(default=512, ge=64, le=1024)
    qa_cpu_threads: int = Field(default=2, ge=1, le=8)
    ai_v2_qa_top_k: int = Field(default=4, ge=1, le=10)
    ai_v2_qa_token_budget: int = Field(default=4000, ge=256, le=6000)
    ai_v2_qa_min_relevance: float = Field(default=.5, ge=0, le=1, allow_inf_nan=False)
    ai_v2_redis_url: str | None = None
    ai_v2_poll_seconds: float = Field(default=2.0, ge=0.2, le=30.0)
    ai_v2_lease_seconds: int = Field(default=120, ge=30, le=3600)
    ai_v2_max_active_jobs: int = Field(default=8, ge=1, le=100)
    ai_v2_daily_paid_job_limit: int = Field(default=100, ge=1, le=10000)
    # JSON keyed by exact model ID. Empty means money estimates are unmeasured.
    ai_usage_prices_usd_json: str = "{}"

    @field_validator("qa_reranker_model_path", "qa_reranker_revision", mode="before")
    @classmethod
    def empty_qa_setting(cls, value):
        return None if value == "" else value

    @field_validator("ai_usage_prices_usd_json")
    @classmethod
    def valid_prices(cls, value: str) -> str:
        TypeAdapter(dict[str, ProviderTokenPrice]).validate_json(value or "{}")
        return value or "{}"

    @property
    def extraction_model(self) -> str:
        return self.llm_fast_model or self.llm_model

    @property
    def ai_usage_prices_usd(self) -> dict[str, ProviderTokenPrice]:
        return TypeAdapter(dict[str, ProviderTokenPrice]).validate_json(self.ai_usage_prices_usd_json)

    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    """Lưu cache cấu hình trong một tiến trình để không đọc .env nhiều lần."""
    return Settings()
