from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class AIProviderRouting(BaseSettings):
    """TDD §2 / AI_ENGINE.md §2 — task type -> provider, config not code, so a
    provider swap is an env change + redeploy, not a code change."""

    intent_classification: str = "kimi"
    extraction: str = "kimi"
    ocr_validation: str = "claude"
    analytics_answer: str = "claude"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "development"
    log_level: str = "info"
    secret_key: str = ""

    database_url: str = "postgresql+asyncpg://cashpilot:cashpilot@localhost:5432/cashpilot"

    redis_url: str = "redis://localhost:6379/0"
    celery_broker_url: str = "redis://localhost:6379/1"
    celery_result_backend: str = "redis://localhost:6379/2"

    telegram_bot_token: str = ""
    telegram_webhook_secret_path_token: str = ""
    telegram_webhook_secret_header: str = ""

    whatsapp_access_token: str = ""
    whatsapp_phone_number_id: str = ""
    whatsapp_verify_token: str = ""
    whatsapp_app_secret: str = ""

    google_client_id: str = ""
    google_client_secret: str = ""
    google_oauth_redirect_uri: str = ""

    openai_api_key: str = ""
    anthropic_api_key: str = ""
    gemini_api_key: str = ""
    kimi_api_key: str = ""

    azure_document_intelligence_endpoint: str = ""
    azure_document_intelligence_key: str = ""

    fx_provider: str = "frankfurter"

    object_storage_endpoint: str = ""
    object_storage_bucket: str = "cashpilot-receipts"
    object_storage_access_key_id: str = ""
    object_storage_secret_access_key: str = ""

    oauth_token_encryption_key: str = ""
    jwt_signing_key: str = ""

    prometheus_metrics_enabled: bool = True
    sentry_dsn: str = ""

    confirmation_threshold: float = 0.75
    ocr_fallback_threshold: float = 0.6

    ai_routing: AIProviderRouting = Field(default_factory=AIProviderRouting)


@lru_cache
def get_settings() -> Settings:
    return Settings()
