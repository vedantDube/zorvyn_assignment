from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.main import create_app


def make_client(tmp_path: Path) -> TestClient:
    app = create_app(tmp_path / "finance.db")
    return TestClient(app)


def auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def login(client: TestClient, email: str, password: str) -> str:
    response = client.post("/auth/token", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


def test_viewer_cannot_create_records(tmp_path):
    client = make_client(tmp_path)
    register_response = client.post(
        "/auth/register",
        json={"email": "viewer@example.com", "password": "Password123!", "role": "viewer"},
    )
    assert register_response.status_code == 201, register_response.text

    token = login(client, "viewer@example.com", "Password123!")
    response = client.post(
        "/records",
        json={
            "amount": 1200,
            "kind": "income",
            "category": "Salary",
            "record_date": "2026-04-01",
            "note": "Monthly pay",
        },
        headers=auth_headers(token),
    )
    assert response.status_code == 403


def test_admin_can_manage_records_and_summary(tmp_path):
    client = make_client(tmp_path)
    admin_token = login(client, "admin@example.com", "Admin123!")

    create_response = client.post(
        "/records",
        json={
            "amount": 5000,
            "kind": "income",
            "category": "Salary",
            "record_date": "2026-04-01",
            "note": "Base salary",
        },
        headers=auth_headers(admin_token),
    )
    assert create_response.status_code == 201, create_response.text

    summary_response = client.get("/summary", headers=auth_headers(admin_token))
    assert summary_response.status_code == 200, summary_response.text
    summary = summary_response.json()
    assert summary["income_total"] == 5000.0
    assert summary["expense_total"] == 0.0
    assert summary["net_total"] == 5000.0
    assert summary["record_count"] == 1

    list_response = client.get("/records", headers=auth_headers(admin_token))
    assert list_response.status_code == 200, list_response.text
    assert list_response.json()["total"] == 1
