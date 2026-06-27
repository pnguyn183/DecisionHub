# Requirements Traceability

| Requirement | Implementation |
| --- | --- |
| Module 1 Authentication & RBAC | `backend/app/main.py` auth endpoints, token verification, `Role`, `User`, permission dependency, frontend Admin view |
| Module 2 Data Integration | CSV upload, Excel upload, REST registration, schedules, sync endpoints, frontend Data view |
| Module 3 KPI Management | `KPI`, `KPIReading`, formula evaluation, thresholds, KPI builder and tracking table |
| Module 4 Dashboard Center | `/api/dashboards/{type}`, Overview and Dashboards frontend views |
| Module 5 Analytics Engine | `/api/analytics/trends`, `/comparative`, `/forecast`, `/drilldown`, `/anomalies` |
| Module 6 Alert System | `/api/alerts`, `/api/alerts/scan`, `/api/notifications`, Alerts frontend view |
| Module 7 Recommendation Engine | `/api/recommendations`, rule playbooks for revenue down, conversion down, inventory up, fulfillment delay |
| Module 8 Reporting Center | `/api/reports`, `/api/reports/export/{csv,xlsx,pdf}`, Reports frontend view |
| FR-001 User authentication | `POST /api/auth/login`, `GET /api/auth/me` |
| FR-002 Upload and synchronize data | Upload, REST integration, schedules, sync endpoints |
| FR-003 Define and manage KPIs | `POST /api/kpis`, `GET /api/kpis`, `POST /api/kpis/{id}/evaluate` |
| FR-004 Build dashboards | Dashboard API and React dashboard center |
| FR-005 Generate analytics reports | Analytics endpoints and report exports |
| FR-006 Detect anomalies | `/api/analytics/anomalies` |
| FR-007 Generate recommendations | `/api/recommendations` |
| FR-008 Export reports | PDF, Excel, CSV export endpoints |
| API Response < 300 ms | Lightweight FastAPI endpoints plus `/metrics` latency gauges |
| Dashboard Loading < 2 seconds | Parallel frontend API loading and compact dashboard payload |
| Availability > 99.9% | Docker services, health endpoint, Prometheus/Grafana observability |
| RBAC Security | Role permission checks on protected endpoints |
| Audit Logging | `AuditLog` model and `/api/audit` |
| Scalability > 1M records/day | Batch ingest contract, Kafka/Redis/PostgreSQL architecture path, stateless API container |

