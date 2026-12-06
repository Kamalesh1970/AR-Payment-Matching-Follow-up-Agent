from functools import lru_cache
from typing import List

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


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
    tds_rates_pct: List[float] = Field(default_factory=lambda: [1.0, 2.0, 10.0])
    tds_tolerance_pct: float = 0.003
    bank_charge_max_paise: int = 100_000
    rounding_max_paise: int = 1000
    early_discount_rates_pct: List[float] = Field(default_factory=lambda: [5.0])

    # Follow-up stages (days overdue)
    gentle_max_days: int = 7
    firm_max_days: int = 21

    # Security / input limits
    max_note_length: int = 1000
    max_csv_rows: int = 5000

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()

