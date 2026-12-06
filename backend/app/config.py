from functools import lru_cache
from typing import Literal

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

_DEFAULT_DEV_SECRET = "remit-dev-secret-change-in-production-001"
_DEFAULT_DEV_WEBHOOK_SECRET = "remit-webhook-dev-secret-change-in-prod"
_KNOWN_PLACEHOLDER_SECRETS = {
    _DEFAULT_DEV_SECRET,
    _DEFAULT_DEV_WEBHOOK_SECRET,
    "changeme",
    "secret",
    "replace-me",
    "your-secret-key",
}


def normalize_db_url(url: str) -> str:
    cleaned = url.strip()
    if not cleaned:
        raise ValueError("DATABASE_URL must not be empty")
    if cleaned.startswith("postgres://"):
        return "postgresql+psycopg://" + cleaned[len("postgres://") :]
    if cleaned.startswith("postgresql://"):
        return "postgresql+psycopg://" + cleaned[len("postgresql://") :]
    return cleaned


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore", populate_by_name=True
    )

    environment: Literal["development", "production"] = "development"
    seed_demo_data: bool = False
    database_url: str = "sqlite:///./remit.db"
    anthropic_api_key: str = ""
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Matching thresholds and solver caps
    match_tolerance_pct: float = 0.05
    match_tolerance_abs_paise: int = 10_000
    max_candidates: int = 30
    max_combo_size: int = 6
    dp_bucket_paise: int = 100
    high_confidence_threshold: float = 0.90
    review_confidence_threshold: float = 0.60
    ambiguity_gap_threshold: float = 0.05
    customer_match_threshold: float = 60.0
    customer_ambiguity_gap: float = 5.0

    # Scoring weights
    weight_reference: float = 0.35
    weight_amount: float = 0.35
    weight_payer: float = 0.15
    weight_date: float = 0.15

    # Variance classification
    tds_rates_pct: list[float] = Field(default_factory=lambda: [1.0, 2.0, 10.0])
    tds_tolerance_pct: float = 0.003
    bank_charge_max_paise: int = 100_000
    rounding_max_paise: int = 1000
    early_discount_rates_pct: list[float] = Field(default_factory=lambda: [5.0])

    # Follow-up stages (days overdue)
    gentle_max_days: int = 7
    firm_max_days: int = 21

    # Security / input limits
    max_note_length: int = 1000
    max_csv_rows: int = 5000

    # Auth & RBAC
    jwt_secret_key: str = Field(
        default=_DEFAULT_DEV_SECRET,
        validation_alias=AliasChoices("SECRET_KEY", "JWT_SECRET_KEY"),
    )
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 7
    auth_cookie_secure: bool = False
    auth_cookie_samesite: str = "lax"
    login_max_attempts: int = 5
    login_lockout_minutes: int = 15
    analyst_approve_limit_paise: int = 10_000_000  # ₹1,00,000
    maker_checker_threshold_paise: int = 10_000_000  # ₹1,00,000

    # Multi-currency & FX
    reporting_currency: str = "INR"
    fx_staleness_days: int = 7
    fx_spread_pct: float = 0.02
    fx_rounding_max_minor: int = 500
    currency_mismatch_penalty: float = 0.10

    # Bank feed webhooks & queue
    bank_feed_webhook_secret: str = Field(
        default=_DEFAULT_DEV_WEBHOOK_SECRET,
        validation_alias=AliasChoices("WEBHOOK_SECRET", "BANK_FEED_WEBHOOK_SECRET"),
    )
    bank_feed_timestamp_tolerance_sec: int = 300
    bank_feed_max_payload_bytes: int = 262_144
    bank_feed_max_retries: int = 3

    # ERP two-way sync
    erp_inbox_dir: str = "./erp_data/inbox"
    erp_outbox_dir: str = "./erp_data/outbox"
    erp_circuit_failure_threshold: int = 3
    erp_circuit_reset_seconds: int = 60

    # Calibrated ML ranker
    ml_mode: str = "shadow"  # shadow | assist
    ml_feature_version: str = "v1"
    ml_models_dir: str = "./models"
    ml_min_training_rows: int = 30
    ml_min_val_precision: float = 0.55
    ml_assist_max_delta: float = 0.10

    @property
    def cors_origin_list(self) -> list[str]:
        origins: list[str] = []
        for raw in self.cors_origins.split(","):
            cleaned = raw.strip().rstrip("/")
            if cleaned:
                origins.append(cleaned)
        return origins


def validate_production_settings(settings: Settings) -> None:
    if settings.environment != "production":
        return

    for name, val in (
        ("SECRET_KEY", settings.jwt_secret_key),
        ("WEBHOOK_SECRET", settings.bank_feed_webhook_secret),
    ):
        stripped = val.strip()
        if not stripped or len(stripped) < 32 or stripped in _KNOWN_PLACEHOLDER_SECRETS:
            raise ValueError(
                f"{name} must be at least 32 characters and not a default placeholder in production"
            )

    if "*" in settings.cors_origin_list:
        raise ValueError("CORS_ORIGINS cannot contain '*' when ENVIRONMENT=production")


@lru_cache
def get_settings() -> Settings:
    return Settings()
