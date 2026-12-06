from fastapi.testclient import TestClient

from app.main import app
from app.models import BankTxn, Customer, Invoice


def test_health_endpoint() -> None:
    client = TestClient(app)
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_seed_counts(db_session) -> None:
    assert db_session.query(Customer).count() == 5
    assert db_session.query(Invoice).count() == 25
    assert db_session.query(BankTxn).count() == 12

