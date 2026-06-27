# DecisionHub Architecture

## Logical architecture

```text
React + TypeScript Dashboard
  -> API Gateway / Nginx
  -> FastAPI Backend
       - Authentication and RBAC
       - Data Integration
       - KPI Management
       - Dashboard Center
       - Analytics Engine
       - Alert and Notification System
       - Recommendation Engine
       - Reporting Center
  -> Kafka event backbone
  -> PostgreSQL operational store
  -> MongoDB document store
  -> Redis cache and job coordination
  -> Prometheus metrics
  -> Grafana observability
```

## Backend modules

- `Auth/RBAC`: token authentication, seeded roles, permission checks, audit logging.
- `Data Integration`: CSV upload, Excel upload, REST API registration, scheduled sync metadata.
- `KPI Management`: formula configuration, threshold direction, tracking readings, status calculation.
- `Dashboard Center`: executive, sales, operations, and department payloads.
- `Analytics Engine`: trend, comparative, forecast, drill-down, anomaly detection.
- `Alert System`: threshold scan, open alert list, notification center.
- `Recommendation Engine`: rule-based playbooks for revenue, conversion, inventory, and fulfillment.
- `Reporting Center`: PDF, Excel, CSV export and scheduled report records.

## Deployment view

The default local backend uses SQLite for quick development. Docker Compose uses PostgreSQL through SQLAlchemy and also starts MongoDB, Redis, Kafka, Prometheus, Grafana, and optional Airflow.

