import pytest

from app.config import normalize_db_url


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
