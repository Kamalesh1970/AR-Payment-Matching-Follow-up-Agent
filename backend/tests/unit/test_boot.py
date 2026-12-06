from fastapi.testclient import TestClient

from app.db import get_db
from app.main import app, create_app
from app.models import BankTxn, Customer, Invoice, User
from app.seed.data import seed_demo_if_empty


def test_health_endpoint() -> None:
    client = TestClient(app)
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_health_ready_ok_and_503_when_db_down() -> None:
    client = TestClient(app)
    resp = client.get("/health/ready")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ready"}

    class BrokenSession:
        def execute(self, _stmt):
            raise RuntimeError("connection refused")

    broken_app = create_app()
    broken_app.dependency_overrides[get_db] = lambda: BrokenSession()
    broken_client = TestClient(broken_app)
    resp_down = broken_client.get("/health/ready")
    assert resp_down.status_code == 503
    body = resp_down.json()
    assert body["code"] == "DB_UNAVAILABLE"
    assert "message" in body and "details" in body


def test_seed_counts(db_session) -> None:
    assert db_session.query(Customer).count() == 5
    assert db_session.query(Invoice).count() == 25
    assert db_session.query(BankTxn).count() == 12


def test_seed_demo_if_empty_is_idempotent(db_session) -> None:
    # db_session fixture already seeded once; calling again must do nothing
    assert seed_demo_if_empty(db_session) is None
    assert db_session.query(Customer).count() == 5
    assert db_session.query(Invoice).count() == 25
    assert db_session.query(BankTxn).count() == 12
    assert db_session.query(User).count() == 5
