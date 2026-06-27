import os

os.environ["DATABASE_URL"] = "sqlite:///./test_decisionhub.db"

from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def token(username: str = "admin", password: str = "admin123") -> dict[str, str]:
    response = client.post("/api/auth/login", json={"username": username, "password": password})
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_login_and_dashboard():
    headers = token()
    response = client.get("/api/dashboards/executive", headers=headers)
    assert response.status_code == 200
    payload = response.json()
    assert payload["type"] == "executive"
    assert payload["kpis"]


def test_kpi_create_and_evaluate():
    headers = token()
    response = client.post(
        "/api/kpis",
        headers=headers,
        json={
            "name": "Operating Cost Control",
            "department": "Finance",
            "formula": "operating_cost",
            "target": 320000,
            "warning_threshold": 350000,
            "critical_threshold": 365000,
            "direction": "lower_is_better",
            "unit": "USD",
            "owner": "Finance Manager",
        },
    )
    assert response.status_code == 200
    kpi_id = response.json()["id"]
    evaluated = client.post(f"/api/kpis/{kpi_id}/evaluate", headers=headers)
    assert evaluated.status_code == 200
    assert evaluated.json()["status"] in {"healthy", "warning", "critical"}


def test_alert_scan_and_recommendations():
    headers = token()
    scan = client.post("/api/alerts/scan", headers=headers)
    assert scan.status_code == 200
    recommendations = client.get("/api/recommendations", headers=headers)
    assert recommendations.status_code == 200
    assert isinstance(recommendations.json(), list)


def test_report_export_csv_and_metrics():
    headers = token()
    report = client.get("/api/reports/export/csv", headers=headers)
    assert report.status_code == 200
    assert "label,value,period,status" in report.text
    metrics = client.get("/metrics")
    assert metrics.status_code == 200
    assert "decisionhub_http_requests_total" in metrics.text

