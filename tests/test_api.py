import uuid

import psycopg
import pytest
from fastapi.testclient import TestClient

import app.main
from app.database import get_connection
from app.main import app as fastapi_app

client = TestClient(fastapi_app)


@pytest.fixture
def data():
    """Create a throwaway customer, recipient and a second customer with its own
    recipient, so tests never touch the sample data. Clean up afterwards."""
    suffix = uuid.uuid4().hex[:8]
    with get_connection() as conn:
        customer = conn.execute(
            "INSERT INTO customers (full_name, email) VALUES (%s, %s) RETURNING id",
            ("Test Customer", f"test-{suffix}@example.com"),
        ).fetchone()["id"]
        other = conn.execute(
            "INSERT INTO customers (full_name, email) VALUES (%s, %s) RETURNING id",
            ("Other Customer", f"other-{suffix}@example.com"),
        ).fetchone()["id"]
        recipient = conn.execute(
            "INSERT INTO recipients (customer_id, full_name, phone) "
            "VALUES (%s, 'Test Recipient', '+263770000001') RETURNING id",
            (customer,),
        ).fetchone()["id"]
        other_recipient = conn.execute(
            "INSERT INTO recipients (customer_id, full_name, phone) "
            "VALUES (%s, 'Other Recipient', '+263770000002') RETURNING id",
            (other,),
        ).fetchone()["id"]

    yield {
        "customer": customer,
        "recipient": recipient,
        "other_recipient": other_recipient,
    }

    ids = [customer, other]
    with get_connection() as conn:
        conn.execute("DELETE FROM transfers WHERE customer_id = ANY(%s)", (ids,))
        conn.execute("DELETE FROM recipients WHERE customer_id = ANY(%s)", (ids,))
        conn.execute("DELETE FROM customers WHERE id = ANY(%s)", (ids,))


def make_transfer(data, amount="100.00"):
    return client.post(
        "/transfers",
        json={
            "customerId": data["customer"],
            "recipientId": data["recipient"],
            "amount": amount,
        },
    )


# ---------- health ----------

def test_health_ok():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_health_returns_error_when_database_is_down(monkeypatch):
    def broken_connection():
        raise psycopg.OperationalError("database is down")

    monkeypatch.setattr(app.main, "get_connection", broken_connection)
    response = client.get("/health")
    assert response.status_code == 503


# ---------- create transfer ----------

def test_create_transfer_calculates_fee_and_total(data):
    response = make_transfer(data, "100.00")
    assert response.status_code == 201
    body = response.json()
    assert body["amount"] == "100.00"
    assert body["fee"] == "3.00"
    assert body["total"] == "103.00"
    assert body["status"] == "PENDING"
    assert body["customerId"] == data["customer"]


def test_create_transfer_applies_minimum_fee(data):
    body = make_transfer(data, "50.00").json()
    assert body["fee"] == "2.00"
    assert body["total"] == "52.00"


def test_create_transfer_accepts_json_number(data):
    response = make_transfer(data, 66.67)
    assert response.status_code == 201
    assert response.json()["amount"] == "66.67"
    assert response.json()["fee"] == "2.00"


@pytest.mark.parametrize(
    "amount",
    ["9.99", "1000.01", "0", "-5", "abc", "10.005", None, True],
)
def test_create_transfer_rejects_invalid_amount(data, amount):
    response = make_transfer(data, amount)
    assert response.status_code == 400
    assert "detail" in response.json()


def test_create_transfer_accepts_limits(data):
    assert make_transfer(data, "10.00").status_code == 201
    assert make_transfer(data, "1000.00").status_code == 201


def test_create_transfer_missing_fields_returns_400():
    response = client.post("/transfers", json={})
    assert response.status_code == 400


def test_create_transfer_unknown_customer(data):
    response = client.post(
        "/transfers",
        json={"customerId": 999999, "recipientId": data["recipient"], "amount": "50"},
    )
    assert response.status_code == 400
    assert "customer" in response.json()["detail"]


def test_create_transfer_unknown_recipient(data):
    response = client.post(
        "/transfers",
        json={"customerId": data["customer"], "recipientId": 999999, "amount": "50"},
    )
    assert response.status_code == 400
    assert "recipient" in response.json()["detail"]


def test_create_transfer_recipient_of_another_customer(data):
    response = client.post(
        "/transfers",
        json={
            "customerId": data["customer"],
            "recipientId": data["other_recipient"],
            "amount": "50",
        },
    )
    assert response.status_code == 400
    assert "does not belong" in response.json()["detail"]


# ---------- get transfer ----------

def test_get_transfer(data):
    created = make_transfer(data).json()
    response = client.get(f"/transfers/{created['id']}")
    assert response.status_code == 200
    assert response.json() == created


def test_get_transfer_not_found():
    assert client.get("/transfers/999999999").status_code == 404


# ---------- cancel ----------

def test_cancel_pending_transfer(data):
    created = make_transfer(data).json()
    response = client.patch(f"/transfers/{created['id']}/cancel")
    assert response.status_code == 200
    assert response.json()["status"] == "CANCELLED"


def test_cancel_twice_returns_409(data):
    created = make_transfer(data).json()
    assert client.patch(f"/transfers/{created['id']}/cancel").status_code == 200
    second = client.patch(f"/transfers/{created['id']}/cancel")
    assert second.status_code == 409


def test_cancel_paid_transfer_returns_409(data):
    created = make_transfer(data).json()
    with get_connection() as conn:
        conn.execute("UPDATE transfers SET status = 'PAID' WHERE id = %s", (created["id"],))
    response = client.patch(f"/transfers/{created['id']}/cancel")
    assert response.status_code == 409


def test_cancel_missing_transfer_returns_404():
    assert client.patch("/transfers/999999999/cancel").status_code == 404


# ---------- list customer transfers ----------

def test_list_transfers_newest_first(data):
    first = make_transfer(data, "20.00").json()
    second = make_transfer(data, "30.00").json()
    response = client.get(f"/customers/{data['customer']}/transfers")
    assert response.status_code == 200
    ids = [item["id"] for item in response.json()]
    assert ids == [second["id"], first["id"]]


def test_list_transfers_status_filter(data):
    pending = make_transfer(data, "20.00").json()
    cancelled = make_transfer(data, "30.00").json()
    client.patch(f"/transfers/{cancelled['id']}/cancel")

    response = client.get(f"/customers/{data['customer']}/transfers?status=CANCELLED")
    assert [item["id"] for item in response.json()] == [cancelled["id"]]

    response = client.get(f"/customers/{data['customer']}/transfers?status=PENDING")
    assert [item["id"] for item in response.json()] == [pending["id"]]


def test_list_transfers_invalid_status_returns_400(data):
    response = client.get(f"/customers/{data['customer']}/transfers?status=BOGUS")
    assert response.status_code == 400


def test_list_transfers_unknown_customer_returns_404():
    assert client.get("/customers/999999999/transfers").status_code == 404
