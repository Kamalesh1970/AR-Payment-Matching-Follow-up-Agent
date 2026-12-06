import pytest

from app.config import Settings, normalize_db_url, validate_production_settings
from app.main import create_app


def test_normalize_db_url_prefixes() -> None:
    assert (
        normalize_db_url("postgres://user:pass@host:5432/remit")
        == "postgresql+psycopg://user:pass@host:5432/remit"
    )
    assert (
        normalize_db_url("postgresql://user:pass@host:5432/remit")
        == "postgresql+psycopg://user:pass@host:5432/remit"
    )
    assert (
        normalize_db_url("postgresql+psycopg://user:pass@host:5432/remit")
        == "postgresql+psycopg://user:pass@host:5432/remit"
    )
    assert normalize_db_url("sqlite:///./remit.db") == "sqlite:///./remit.db"


def test_normalize_db_url_empty_raises() -> None:
    with pytest.raises(ValueError, match="DATABASE_URL"):
        normalize_db_url("")
    with pytest.raises(ValueError, match="DATABASE_URL"):
        normalize_db_url("   ")


def test_cors_origins_strips_whitespace_and_trailing_slashes() -> None:
    s = Settings(cors_origins=" https://web.onrender.com/ , http://localhost:5173/ , ")
    assert s.cors_origin_list == ["https://web.onrender.com", "http://localhost:5173"]


def test_seed_demo_data_defaults_false() -> None:
    assert Settings().seed_demo_data is False


def test_production_fail_fast_validation() -> None:
    good_secret = "a-very-strong-random-production-secret-32chars"
    good_webhook = "b-very-strong-random-webhook-secret-32chars"

    with pytest.raises(ValueError, match="SECRET_KEY"):
        create_app(
            Settings(
                environment="production",
                jwt_secret_key="short",
                bank_feed_webhook_secret=good_webhook,
                cors_origins="https://web.onrender.com",
            )
        )

    with pytest.raises(ValueError, match="WEBHOOK_SECRET"):
        validate_production_settings(
            Settings(
                environment="production",
                jwt_secret_key=good_secret,
                bank_feed_webhook_secret="remit-webhook-dev-secret-change-in-prod",
                cors_origins="https://web.onrender.com",
            )
        )

    with pytest.raises(ValueError, match="CORS_ORIGINS"):
        validate_production_settings(
            Settings(
                environment="production",
                jwt_secret_key=good_secret,
                bank_feed_webhook_secret=good_webhook,
                cors_origins="*",
            )
        )

    # Valid production settings pass
    validate_production_settings(
        Settings(
            environment="production",
            jwt_secret_key=good_secret,
            bank_feed_webhook_secret=good_webhook,
            cors_origins="https://web.onrender.com/",
        )
    )
