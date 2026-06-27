# DecisionHub

DecisionHub is an Intelligent Decision Support Platform for centralized data integration, KPI monitoring, analytics, anomaly detection, recommendations, and executive reporting.

Prepared by: Hoang Phuc Nguyen  
Role: IT Business Analyst  
Version: 1.0

## What is included

- Authentication and RBAC with seeded Admin, Executive, and Analyst roles
- CSV, Excel, REST API, and scheduled data integration workflows
- KPI formula configuration, threshold management, tracking, and state evaluation
- Executive, Sales, Operations, and Department dashboards
- Trend, comparative, forecasting, drill-down, and anomaly analytics
- Threshold/performance alerting and notification center
- Recommendation engine for revenue, conversion, inventory, and fulfillment signals
- Reporting center with PDF, Excel, CSV export and scheduled report metadata
- Audit logging, Prometheus metrics, Docker deployment, and GitHub Actions CI

## Project structure

```text
project_03/
  backend/                  FastAPI + SQLAlchemy service
  frontend/                 React + TypeScript + Tailwind dashboard
  docs/                     Architecture, roadmap, traceability
  infra/                    Nginx, Prometheus, Grafana provisioning
  docker-compose.yml        Full local platform stack
```

## Local development

Backend:

```powershell
cd D:\project_03\backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Frontend:

```powershell
cd D:\project_03\frontend
npm install
npm run dev
```

Open `http://127.0.0.1:5173`.

Demo login:

| Username | Password | Role |
| --- | --- | --- |
| `admin` | `admin123` | Admin |
| `executive` | `demo123` | Executive |
| `analyst` | `demo123` | Analyst |

## Docker

```powershell
cd D:\project_03
docker compose up --build
```

Services:

- Frontend: `http://localhost:5173`
- Backend API: `http://localhost:8000`
- API docs: `http://localhost:8000/docs`
- Prometheus: `http://localhost:9090`
- Grafana: `http://localhost:3000`

## Verification

```powershell
cd D:\project_03\backend
.\.venv\Scripts\python.exe -m pytest -q

cd D:\project_03\frontend
npm run build
```

