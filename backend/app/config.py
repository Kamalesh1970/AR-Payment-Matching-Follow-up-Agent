from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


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
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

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
    jwt_secret_key: str = "remit-dev-secret-change-in-production-001"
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
    bank_feed_webhook_secret: str = "remit-webhook-dev-secret-change-in-prod"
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
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
