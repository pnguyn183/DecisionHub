# DecisionHub Backend

FastAPI service for authentication, RBAC, data integration, KPI management, dashboards, analytics, alerts, recommendations, reporting, audit logs, and Prometheus metrics.

## Run locally

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Demo accounts:

| Username | Password | Role |
| --- | --- | --- |
| `admin` | `admin123` | Admin |
| `executive` | `demo123` | Executive |
| `analyst` | `demo123` | Analyst |

## Key endpoints

- `POST /api/auth/login`
- `POST /api/integrations/upload/csv`
- `POST /api/integrations/upload/excel`
- `POST /api/integrations/rest`
- `GET /api/kpis`
- `POST /api/kpis/{id}/evaluate`
- `GET /api/dashboards/{executive|sales|operations|department}`
- `GET /api/analytics/trends`
- `GET /api/analytics/comparative`
- `GET /api/analytics/forecast`
- `GET /api/analytics/drilldown`
- `GET /api/analytics/anomalies`
- `POST /api/alerts/scan`
- `GET /api/recommendations`
- `GET /api/reports/export/{csv|xlsx|pdf}`
- `GET /metrics`

