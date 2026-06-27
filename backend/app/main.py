from __future__ import annotations

import base64
import csv
import hashlib
import hmac
import io
import json
import math
import os
import statistics
import time
from collections import defaultdict
from datetime import datetime, timedelta
from typing import Any

from fastapi import Depends, FastAPI, File, Header, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import JSON, Boolean, Column, DateTime, Float, ForeignKey, Integer, String, create_engine
from sqlalchemy.orm import Session, declarative_base, relationship, sessionmaker


DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./decisionhub.db")
SECRET_KEY = os.getenv("SECRET_KEY", "decisionhub-local-secret")
TOKEN_TTL_MINUTES = int(os.getenv("TOKEN_TTL_MINUTES", "480"))

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

REQUEST_COUNT = 0
REQUEST_LATENCY_SECONDS: list[float] = []


class Role(Base):
    __tablename__ = "roles"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(60), unique=True, index=True, nullable=False)
    permissions = Column(JSON, default=list)
    description = Column(String(255), default="")


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(80), unique=True, index=True, nullable=False)
    full_name = Column(String(120), nullable=False)
    role = Column(String(60), nullable=False)
    password_hash = Column(String(128), nullable=False)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class DataSource(Base):
    __tablename__ = "data_sources"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(120), nullable=False)
    source_type = Column(String(40), nullable=False)
    status = Column(String(30), default="connected")
    config = Column(JSON, default=dict)
    created_at = Column(DateTime, default=datetime.utcnow)
    last_sync_at = Column(DateTime, nullable=True)


class IntegrationSchedule(Base):
    __tablename__ = "integration_schedules"

    id = Column(Integer, primary_key=True, index=True)
    source_id = Column(Integer, ForeignKey("data_sources.id"), nullable=True)
    name = Column(String(120), nullable=False)
    cron = Column(String(80), default="0 * * * *")
    status = Column(String(30), default="active")
    next_run_at = Column(DateTime, default=lambda: datetime.utcnow() + timedelta(hours=1))


class DataRecord(Base):
    __tablename__ = "data_records"

    id = Column(Integer, primary_key=True, index=True)
    source = Column(String(120), nullable=False)
    department = Column(String(80), nullable=False)
    category = Column(String(80), default="general")
    metric = Column(String(80), nullable=False)
    value = Column(Float, nullable=False)
    period = Column(String(20), nullable=False)
    payload = Column(JSON, default=dict)
    created_at = Column(DateTime, default=datetime.utcnow)


class KPI(Base):
    __tablename__ = "kpis"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(120), nullable=False)
    department = Column(String(80), nullable=False)
    formula = Column(String(255), nullable=False)
    target = Column(Float, nullable=False)
    warning_threshold = Column(Float, nullable=False)
    critical_threshold = Column(Float, nullable=False)
    direction = Column(String(30), default="higher_is_better")
    unit = Column(String(20), default="")
    owner = Column(String(120), default="Business Manager")
    status = Column(String(30), default="healthy")
    created_at = Column(DateTime, default=datetime.utcnow)
    readings = relationship("KPIReading", back_populates="kpi", cascade="all, delete-orphan")


class KPIReading(Base):
    __tablename__ = "kpi_readings"

    id = Column(Integer, primary_key=True, index=True)
    kpi_id = Column(Integer, ForeignKey("kpis.id"), nullable=False)
    value = Column(Float, nullable=False)
    period = Column(String(20), nullable=False)
    status = Column(String(30), default="healthy")
    created_at = Column(DateTime, default=datetime.utcnow)
    kpi = relationship("KPI", back_populates="readings")


class Alert(Base):
    __tablename__ = "alerts"

    id = Column(Integer, primary_key=True, index=True)
    alert_type = Column(String(40), nullable=False)
    severity = Column(String(30), nullable=False)
    title = Column(String(160), nullable=False)
    message = Column(String(500), nullable=False)
    kpi_id = Column(Integer, nullable=True)
    status = Column(String(30), default="open")
    created_at = Column(DateTime, default=datetime.utcnow)


class Recommendation(Base):
    __tablename__ = "recommendations"

    id = Column(Integer, primary_key=True, index=True)
    trigger = Column(String(120), nullable=False)
    priority = Column(String(30), default="medium")
    title = Column(String(160), nullable=False)
    action = Column(String(500), nullable=False)
    impact = Column(String(160), default="")
    status = Column(String(30), default="proposed")
    created_at = Column(DateTime, default=datetime.utcnow)


class Notification(Base):
    __tablename__ = "notifications"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, nullable=True)
    title = Column(String(160), nullable=False)
    message = Column(String(500), nullable=False)
    status = Column(String(30), default="unread")
    created_at = Column(DateTime, default=datetime.utcnow)


class Report(Base):
    __tablename__ = "reports"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(160), nullable=False)
    report_type = Column(String(60), nullable=False)
    filters = Column(JSON, default=dict)
    frequency = Column(String(40), default="manual")
    last_generated_at = Column(DateTime, nullable=True)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    actor = Column(String(80), nullable=False)
    action = Column(String(80), nullable=False)
    entity = Column(String(80), nullable=False)
    entity_id = Column(String(80), nullable=True)
    details = Column(JSON, default=dict)
    created_at = Column(DateTime, default=datetime.utcnow)


class LoginRequest(BaseModel):
    username: str
    password: str


class RoleIn(BaseModel):
    name: str
    permissions: list[str]
    description: str = ""


class RestIntegrationIn(BaseModel):
    name: str
    endpoint_url: str
    method: str = "GET"
    sample_records: list[dict[str, Any]] = Field(default_factory=list)


class ScheduleIn(BaseModel):
    source_id: int | None = None
    name: str
    cron: str = "0 * * * *"


class KPIIn(BaseModel):
    name: str
    department: str
    formula: str
    target: float
    warning_threshold: float
    critical_threshold: float
    direction: str = "higher_is_better"
    unit: str = ""
    owner: str = "Business Manager"


class ReportIn(BaseModel):
    name: str
    report_type: str = "executive"
    filters: dict[str, Any] = Field(default_factory=dict)
    frequency: str = "manual"


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def hash_password(password: str) -> str:
    return hashlib.sha256(f"{SECRET_KEY}:{password}".encode()).hexdigest()


def create_token(username: str) -> str:
    expires_at = int((datetime.utcnow() + timedelta(minutes=TOKEN_TTL_MINUTES)).timestamp())
    payload = f"{username}:{expires_at}"
    signature = hmac.new(SECRET_KEY.encode(), payload.encode(), hashlib.sha256).hexdigest()
    return base64.urlsafe_b64encode(f"{payload}:{signature}".encode()).decode()


def verify_token(token: str) -> str:
    try:
        decoded = base64.urlsafe_b64decode(token.encode()).decode()
        username, expires_at_raw, signature = decoded.rsplit(":", 2)
    except Exception as exc:
        raise HTTPException(status_code=401, detail="Invalid token") from exc

    payload = f"{username}:{expires_at_raw}"
    expected = hmac.new(SECRET_KEY.encode(), payload.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(signature, expected):
        raise HTTPException(status_code=401, detail="Invalid token signature")
    if int(expires_at_raw) < int(datetime.utcnow().timestamp()):
        raise HTTPException(status_code=401, detail="Token expired")
    return username


def get_current_user(
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> User:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Missing bearer token")
    username = verify_token(authorization.split(" ", 1)[1])
    user = db.query(User).filter(User.username == username, User.is_active.is_(True)).first()
    if not user:
        raise HTTPException(status_code=401, detail="Inactive or missing user")
    return user


def require_permission(permission: str):
    def checker(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> User:
        role = db.query(Role).filter(Role.name == user.role).first()
        permissions = role.permissions if role else []
        if "*" not in permissions and permission not in permissions:
            raise HTTPException(status_code=403, detail=f"Missing permission: {permission}")
        return user

    return checker


def audit(db: Session, actor: str, action: str, entity: str, entity_id: Any = None, details: dict[str, Any] | None = None) -> None:
    db.add(
        AuditLog(
            actor=actor,
            action=action,
            entity=entity,
            entity_id=str(entity_id) if entity_id is not None else None,
            details=details or {},
        )
    )


def latest_period(db: Session) -> str:
    record = db.query(DataRecord).order_by(DataRecord.period.desc()).first()
    return record.period if record else datetime.utcnow().strftime("%Y-%m")


def metric_values(db: Session, metric: str, period: str | None = None) -> list[float]:
    query = db.query(DataRecord).filter(DataRecord.metric == metric)
    if period:
        query = query.filter(DataRecord.period == period)
    return [row.value for row in query.all()]


def metric_context(db: Session, period: str | None = None) -> dict[str, float]:
    context: dict[str, float] = {}
    query = db.query(DataRecord)
    if period:
        query = query.filter(DataRecord.period == period)
    grouped: dict[str, list[float]] = defaultdict(list)
    for row in query.all():
        grouped[row.metric].append(row.value)
    for metric, values in grouped.items():
        context[metric] = round(sum(values), 4)
        context[f"avg_{metric}"] = round(sum(values) / len(values), 4)
    return context


def safe_eval_formula(formula: str, context: dict[str, float]) -> float:
    allowed_names = {key: float(value) for key, value in context.items()}
    allowed_names.update({"min": min, "max": max, "abs": abs, "round": round})
    code = compile(formula, "<kpi-formula>", "eval")
    for name in code.co_names:
        if name not in allowed_names:
            raise HTTPException(status_code=400, detail=f"Unknown metric in formula: {name}")
    return float(eval(code, {"__builtins__": {}}, allowed_names))


def kpi_status(kpi: KPI, value: float) -> str:
    if kpi.direction == "lower_is_better":
        if value >= kpi.critical_threshold:
            return "critical"
        if value >= kpi.warning_threshold:
            return "warning"
        return "healthy"
    if value <= kpi.critical_threshold:
        return "critical"
    if value <= kpi.warning_threshold:
        return "warning"
    return "healthy"


def evaluate_kpi(db: Session, kpi: KPI, period: str | None = None) -> KPIReading:
    period = period or latest_period(db)
    value = safe_eval_formula(kpi.formula, metric_context(db, period))
    status = kpi_status(kpi, value)
    kpi.status = status
    reading = KPIReading(kpi_id=kpi.id, value=round(value, 2), period=period, status=status)
    db.add(reading)
    return reading


def normalize_record(row: dict[str, Any], source: str) -> DataRecord:
    lowered = {str(key).strip().lower(): value for key, value in row.items()}
    metric = str(lowered.get("metric") or lowered.get("kpi") or lowered.get("name") or "revenue").strip()
    value_raw = lowered.get("value") or lowered.get("amount") or lowered.get("total") or 0
    try:
        value = float(str(value_raw).replace(",", ""))
    except ValueError:
        value = 0.0
    return DataRecord(
        source=source,
        department=str(lowered.get("department") or "General").strip(),
        category=str(lowered.get("category") or "general").strip(),
        metric=metric,
        value=value,
        period=str(lowered.get("period") or datetime.utcnow().strftime("%Y-%m")).strip(),
        payload=lowered,
    )


def row_dict(model: Any, extra: dict[str, Any] | None = None) -> dict[str, Any]:
    data = {
        column.name: getattr(model, column.name)
        for column in model.__table__.columns
        if column.name not in {"password_hash"}
    }
    for key, value in list(data.items()):
        if isinstance(value, datetime):
            data[key] = value.isoformat()
    if extra:
        data.update(extra)
    return data


def dashboard_payload(db: Session, dashboard_type: str) -> dict[str, Any]:
    period = latest_period(db)
    kpis = db.query(KPI).all()
    records = db.query(DataRecord).filter(DataRecord.period == period).all()
    alerts = db.query(Alert).filter(Alert.status == "open").order_by(Alert.created_at.desc()).limit(8).all()
    recommendations = db.query(Recommendation).order_by(Recommendation.created_at.desc()).limit(6).all()

    totals = defaultdict(float)
    for record in records:
        totals[record.metric] += record.value

    if dashboard_type == "sales":
        visible = ["revenue", "conversion", "pipeline"]
    elif dashboard_type == "operations":
        visible = ["inventory", "fulfillment_time", "operating_cost"]
    else:
        visible = list(totals.keys())

    cards = [
        {
            "label": metric.replace("_", " ").title(),
            "value": round(value, 2),
            "period": period,
            "status": "watch" if metric in {"inventory", "operating_cost"} else "healthy",
        }
        for metric, value in totals.items()
        if metric in visible
    ]

    return {
        "type": dashboard_type,
        "period": period,
        "cards": cards[:8],
        "kpis": [row_dict(kpi, {"latest_value": kpi.readings[-1].value if kpi.readings else None}) for kpi in kpis],
        "alerts": [row_dict(alert) for alert in alerts],
        "recommendations": [row_dict(item) for item in recommendations],
        "trend": build_trend(db),
    }


def build_trend(db: Session, metric: str | None = None) -> list[dict[str, Any]]:
    query = db.query(DataRecord)
    if metric:
        query = query.filter(DataRecord.metric == metric)
    grouped: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for row in query.all():
        grouped[row.period][row.metric] += row.value
    return [{"period": period, **values} for period, values in sorted(grouped.items())]


def generate_recommendations(db: Session) -> list[Recommendation]:
    recommendations: list[Recommendation] = []
    open_alerts = db.query(Alert).filter(Alert.status == "open").all()
    existing = {item.trigger for item in db.query(Recommendation).all()}

    playbooks = {
        "revenue": (
            "Recover revenue momentum",
            "Launch a targeted promotion campaign, review discount guardrails, and prioritize high-intent segments.",
            "Expected to improve short-term revenue and dashboard adoption confidence.",
        ),
        "conversion": (
            "Improve sales conversion",
            "Audit funnel drop-off, optimize pricing tests, and increase budget for channels with qualified leads.",
            "Expected to lift conversion and reduce reporting time for sales decisions.",
        ),
        "inventory": (
            "Reduce excess inventory",
            "Lower reorder quantity, rebalance stock across locations, and pause slow-moving SKUs.",
            "Expected to reduce carrying cost and operational risk.",
        ),
        "fulfillment_time": (
            "Accelerate fulfillment",
            "Add capacity on constrained steps and prioritize orders breaching SLA thresholds.",
            "Expected to improve operations performance and customer satisfaction.",
        ),
    }

    for alert in open_alerts:
        trigger = alert.title.lower()
        for keyword, (title, action, impact) in playbooks.items():
            if keyword in trigger and keyword not in existing:
                item = Recommendation(
                    trigger=keyword,
                    priority="high" if alert.severity == "critical" else "medium",
                    title=title,
                    action=action,
                    impact=impact,
                )
                db.add(item)
                recommendations.append(item)
                existing.add(keyword)
    return recommendations


def build_simple_pdf(lines: list[str]) -> bytes:
    escaped_lines = [line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)") for line in lines]
    text_commands = ["BT", "/F1 12 Tf", "72 760 Td"]
    for index, line in enumerate(escaped_lines):
        if index:
            text_commands.append("0 -18 Td")
        text_commands.append(f"({line}) Tj")
    text_commands.append("ET")
    stream = "\n".join(text_commands)
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        f"<< /Length {len(stream.encode())} >>\nstream\n{stream}\nendstream",
    ]
    pdf = "%PDF-1.4\n"
    offsets = [0]
    for index, obj in enumerate(objects, start=1):
        offsets.append(len(pdf.encode()))
        pdf += f"{index} 0 obj\n{obj}\nendobj\n"
    xref = len(pdf.encode())
    pdf += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n"
    for offset in offsets[1:]:
        pdf += f"{offset:010d} 00000 n \n"
    pdf += f"trailer << /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF"
    return pdf.encode()


def seed_data() -> None:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        if db.query(Role).count():
            return

        roles = [
            Role(name="Admin", permissions=["*"], description="Full platform administration"),
            Role(
                name="Executive",
                permissions=["dashboard:read", "analytics:read", "report:read", "recommendation:read"],
                description="Executive decision maker",
            ),
            Role(
                name="Analyst",
                permissions=[
                    "data:write",
                    "data:read",
                    "kpi:write",
                    "kpi:read",
                    "analytics:read",
                    "alert:read",
                    "report:write",
                    "report:read",
                    "recommendation:read",
                ],
                description="Business and data analyst",
            ),
        ]
        db.add_all(roles)
        db.add_all(
            [
                User(username="admin", full_name="Hoang Phuc Nguyen", role="Admin", password_hash=hash_password("admin123")),
                User(username="executive", full_name="Executive Manager", role="Executive", password_hash=hash_password("demo123")),
                User(username="analyst", full_name="Data Analyst", role="Analyst", password_hash=hash_password("demo123")),
            ]
        )
        db.add_all(
            [
                DataSource(name="Sales CRM", source_type="rest_api", status="connected", config={"sync": "hourly"}),
                DataSource(name="ERP Inventory", source_type="csv", status="connected", config={"sync": "daily"}),
                DataSource(name="Operations Sheet", source_type="excel", status="connected", config={"sync": "daily"}),
            ]
        )
        periods = ["2026-01", "2026-02", "2026-03", "2026-04", "2026-05", "2026-06"]
        seed_values = {
            "revenue": [890000, 940000, 960000, 920000, 870000, 830000],
            "conversion": [12.5, 13.1, 12.9, 11.6, 10.8, 9.9],
            "pipeline": [1800000, 1850000, 1930000, 1880000, 1820000, 1790000],
            "inventory": [420000, 450000, 480000, 530000, 590000, 640000],
            "fulfillment_time": [36, 34, 37, 42, 47, 51],
            "operating_cost": [310000, 325000, 329000, 340000, 352000, 367000],
        }
        departments = {
            "revenue": "Sales",
            "conversion": "Sales",
            "pipeline": "Sales",
            "inventory": "Operations",
            "fulfillment_time": "Operations",
            "operating_cost": "Finance",
        }
        records = []
        for metric, values in seed_values.items():
            for period, value in zip(periods, values):
                records.append(
                    DataRecord(
                        source="seed",
                        department=departments[metric],
                        category="performance",
                        metric=metric,
                        value=value,
                        period=period,
                        payload={"seeded": True},
                    )
                )
        db.add_all(records)
        db.flush()

        kpis = [
            KPI(
                name="Monthly Revenue",
                department="Sales",
                formula="revenue",
                target=950000,
                warning_threshold=900000,
                critical_threshold=850000,
                direction="higher_is_better",
                unit="USD",
                owner="Sales Manager",
            ),
            KPI(
                name="Sales Conversion",
                department="Sales",
                formula="conversion",
                target=13,
                warning_threshold=11,
                critical_threshold=10,
                direction="higher_is_better",
                unit="%",
                owner="Sales Manager",
            ),
            KPI(
                name="Inventory Exposure",
                department="Operations",
                formula="inventory",
                target=430000,
                warning_threshold=560000,
                critical_threshold=620000,
                direction="lower_is_better",
                unit="USD",
                owner="Operations Manager",
            ),
            KPI(
                name="Fulfillment Time",
                department="Operations",
                formula="fulfillment_time",
                target=36,
                warning_threshold=45,
                critical_threshold=50,
                direction="lower_is_better",
                unit="hours",
                owner="Operations Manager",
            ),
        ]
        db.add_all(kpis)
        db.flush()
        for kpi in kpis:
            evaluate_kpi(db, kpi, "2026-06")

        db.add_all(
            [
                Alert(
                    alert_type="threshold",
                    severity="critical",
                    title="revenue below critical threshold",
                    message="Monthly revenue is below the configured KPI threshold.",
                    kpi_id=kpis[0].id,
                ),
                Alert(
                    alert_type="performance",
                    severity="critical",
                    title="inventory above critical threshold",
                    message="Inventory exposure is above the configured operations threshold.",
                    kpi_id=kpis[2].id,
                ),
            ]
        )
        db.add(Report(name="Executive KPI Pack", report_type="executive", frequency="weekly", filters={"period": "2026-06"}))
        audit(db, "system", "seed", "database", details={"project": "DecisionHub"})
        db.commit()
        generate_recommendations(db)
        db.commit()
    finally:
        db.close()


app = FastAPI(
    title="DecisionHub API",
    version="1.0.0",
    description="Business Intelligence and Decision Support System API.",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("CORS_ALLOW_ORIGINS", "*").split(","),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def collect_metrics(request, call_next):
    global REQUEST_COUNT
    start = time.perf_counter()
    response = await call_next(request)
    REQUEST_COUNT += 1
    REQUEST_LATENCY_SECONDS.append(time.perf_counter() - start)
    if len(REQUEST_LATENCY_SECONDS) > 500:
        del REQUEST_LATENCY_SECONDS[:250]
    return response


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "decisionhub-api"}


@app.post("/api/auth/login")
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    user = db.query(User).filter(User.username == payload.username, User.is_active.is_(True)).first()
    if not user or user.password_hash != hash_password(payload.password):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    audit(db, user.username, "login", "auth")
    db.commit()
    return {"access_token": create_token(user.username), "token_type": "bearer", "user": row_dict(user)}


@app.get("/api/auth/me")
def me(user: User = Depends(get_current_user)) -> dict[str, Any]:
    return row_dict(user)


@app.get("/api/auth/roles")
def list_roles(_: User = Depends(require_permission("dashboard:read")), db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    return [row_dict(role) for role in db.query(Role).order_by(Role.name).all()]


@app.post("/api/auth/roles")
def create_role(payload: RoleIn, user: User = Depends(require_permission("*")), db: Session = Depends(get_db)) -> dict[str, Any]:
    role = Role(name=payload.name, permissions=payload.permissions, description=payload.description)
    db.add(role)
    audit(db, user.username, "create", "role", payload.name)
    db.commit()
    db.refresh(role)
    return row_dict(role)


@app.get("/api/data/records")
def list_records(
    metric: str | None = None,
    department: str | None = None,
    limit: int = 200,
    _: User = Depends(require_permission("data:read")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    query = db.query(DataRecord)
    if metric:
        query = query.filter(DataRecord.metric == metric)
    if department:
        query = query.filter(DataRecord.department == department)
    return [row_dict(row) for row in query.order_by(DataRecord.period.desc()).limit(limit).all()]


@app.post("/api/integrations/upload/csv")
async def upload_csv(
    file: UploadFile = File(...),
    user: User = Depends(require_permission("data:write")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    content = (await file.read()).decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(content))
    source = DataSource(name=file.filename or "csv-upload", source_type="csv", status="synced", last_sync_at=datetime.utcnow())
    db.add(source)
    created = [normalize_record(row, source.name) for row in reader]
    db.add_all(created)
    audit(db, user.username, "upload", "csv", source.name, {"records": len(created)})
    db.commit()
    return {"source": row_dict(source), "records_ingested": len(created)}


@app.post("/api/integrations/upload/excel")
async def upload_excel(
    file: UploadFile = File(...),
    user: User = Depends(require_permission("data:write")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        from openpyxl import load_workbook
    except ImportError as exc:
        raise HTTPException(status_code=500, detail="openpyxl is required for Excel uploads") from exc

    workbook = load_workbook(io.BytesIO(await file.read()), data_only=True)
    sheet = workbook.active
    headers = [str(cell.value).strip() for cell in next(sheet.iter_rows(min_row=1, max_row=1))]
    rows = []
    for row in sheet.iter_rows(min_row=2, values_only=True):
        rows.append({headers[index]: value for index, value in enumerate(row)})

    source = DataSource(name=file.filename or "excel-upload", source_type="excel", status="synced", last_sync_at=datetime.utcnow())
    db.add(source)
    created = [normalize_record(row, source.name) for row in rows]
    db.add_all(created)
    audit(db, user.username, "upload", "excel", source.name, {"records": len(created)})
    db.commit()
    return {"source": row_dict(source), "records_ingested": len(created)}


@app.get("/api/integrations/sources")
def list_sources(_: User = Depends(require_permission("data:read")), db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    return [row_dict(source) for source in db.query(DataSource).order_by(DataSource.created_at.desc()).all()]


@app.post("/api/integrations/rest")
def register_rest_integration(
    payload: RestIntegrationIn,
    user: User = Depends(require_permission("data:write")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    source = DataSource(
        name=payload.name,
        source_type="rest_api",
        status="connected",
        config={"endpoint_url": payload.endpoint_url, "method": payload.method},
        last_sync_at=datetime.utcnow() if payload.sample_records else None,
    )
    db.add(source)
    created = [normalize_record(row, source.name) for row in payload.sample_records]
    db.add_all(created)
    audit(db, user.username, "register", "rest_api", source.name, {"records": len(created)})
    db.commit()
    db.refresh(source)
    return {"source": row_dict(source), "records_ingested": len(created)}


@app.post("/api/integrations/schedules")
def create_schedule(
    payload: ScheduleIn,
    user: User = Depends(require_permission("data:write")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    schedule = IntegrationSchedule(source_id=payload.source_id, name=payload.name, cron=payload.cron)
    db.add(schedule)
    audit(db, user.username, "create", "schedule", payload.name)
    db.commit()
    db.refresh(schedule)
    return row_dict(schedule)


@app.get("/api/integrations/schedules")
def list_schedules(_: User = Depends(require_permission("data:read")), db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    return [row_dict(schedule) for schedule in db.query(IntegrationSchedule).order_by(IntegrationSchedule.next_run_at).all()]


@app.post("/api/integrations/sync/{source_id}")
def sync_source(
    source_id: int,
    user: User = Depends(require_permission("data:write")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    source = db.query(DataSource).filter(DataSource.id == source_id).first()
    if not source:
        raise HTTPException(status_code=404, detail="Source not found")
    source.status = "synced"
    source.last_sync_at = datetime.utcnow()
    audit(db, user.username, "sync", "data_source", source.id)
    db.commit()
    return row_dict(source)


@app.get("/api/kpis")
def list_kpis(_: User = Depends(require_permission("kpi:read")), db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    payload = []
    for kpi in db.query(KPI).order_by(KPI.department, KPI.name).all():
        latest = db.query(KPIReading).filter(KPIReading.kpi_id == kpi.id).order_by(KPIReading.created_at.desc()).first()
        payload.append(row_dict(kpi, {"latest_value": latest.value if latest else None, "latest_period": latest.period if latest else None}))
    return payload


@app.post("/api/kpis")
def create_kpi(payload: KPIIn, user: User = Depends(require_permission("kpi:write")), db: Session = Depends(get_db)) -> dict[str, Any]:
    kpi = KPI(**payload.model_dump())
    db.add(kpi)
    db.flush()
    reading = evaluate_kpi(db, kpi)
    audit(db, user.username, "create", "kpi", kpi.id, {"reading": reading.value})
    db.commit()
    db.refresh(kpi)
    return row_dict(kpi, {"latest_value": reading.value, "latest_period": reading.period})


@app.post("/api/kpis/{kpi_id}/evaluate")
def evaluate_single_kpi(
    kpi_id: int,
    user: User = Depends(require_permission("kpi:write")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    kpi = db.query(KPI).filter(KPI.id == kpi_id).first()
    if not kpi:
        raise HTTPException(status_code=404, detail="KPI not found")
    reading = evaluate_kpi(db, kpi)
    audit(db, user.username, "evaluate", "kpi", kpi.id, {"value": reading.value, "status": reading.status})
    db.commit()
    return row_dict(reading)


@app.get("/api/dashboards/{dashboard_type}")
def get_dashboard(
    dashboard_type: str,
    _: User = Depends(require_permission("dashboard:read")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    allowed = {"executive", "sales", "operations", "department"}
    if dashboard_type not in allowed:
        raise HTTPException(status_code=404, detail="Dashboard type not found")
    return dashboard_payload(db, dashboard_type)


@app.get("/api/analytics/trends")
def trend_analysis(
    metric: str | None = None,
    _: User = Depends(require_permission("analytics:read")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return {"metric": metric or "all", "series": build_trend(db, metric)}


@app.get("/api/analytics/comparative")
def comparative_analysis(
    _: User = Depends(require_permission("analytics:read")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    periods = sorted({row.period for row in db.query(DataRecord.period).all()})
    if len(periods) < 2:
        return {"periods": periods, "comparison": []}
    current, previous = periods[-1], periods[-2]
    current_values = metric_context(db, current)
    previous_values = metric_context(db, previous)
    comparison = []
    for metric, current_value in current_values.items():
        if metric.startswith("avg_"):
            continue
        previous_value = previous_values.get(metric, 0)
        change = ((current_value - previous_value) / previous_value * 100) if previous_value else 0
        comparison.append({"metric": metric, "current": current_value, "previous": previous_value, "change_percent": round(change, 2)})
    return {"current_period": current, "previous_period": previous, "comparison": comparison}


@app.get("/api/analytics/forecast")
def forecasting(
    metric: str = "revenue",
    periods_ahead: int = 3,
    _: User = Depends(require_permission("analytics:read")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    series = build_trend(db, metric)
    points = [(index, item.get(metric, 0.0)) for index, item in enumerate(series)]
    if len(points) < 2:
        return {"metric": metric, "forecast": []}
    xs, ys = zip(*points)
    x_mean = statistics.mean(xs)
    y_mean = statistics.mean(ys)
    denominator = sum((x - x_mean) ** 2 for x in xs) or 1
    slope = sum((x - x_mean) * (y - y_mean) for x, y in points) / denominator
    intercept = y_mean - slope * x_mean
    forecast = [
        {"period_index": len(points) + step, "value": round(intercept + slope * (len(points) + step), 2)}
        for step in range(1, periods_ahead + 1)
    ]
    return {"metric": metric, "history": series, "forecast": forecast}


@app.get("/api/analytics/drilldown")
def drilldown_analysis(
    metric: str = "revenue",
    _: User = Depends(require_permission("analytics:read")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    rows = db.query(DataRecord).filter(DataRecord.metric == metric).all()
    department_totals: dict[str, float] = defaultdict(float)
    category_totals: dict[str, float] = defaultdict(float)
    for row in rows:
        department_totals[row.department] += row.value
        category_totals[row.category] += row.value
    return {
        "metric": metric,
        "by_department": [{"name": key, "value": round(value, 2)} for key, value in department_totals.items()],
        "by_category": [{"name": key, "value": round(value, 2)} for key, value in category_totals.items()],
    }


@app.get("/api/analytics/anomalies")
def detect_anomalies(
    metric: str | None = None,
    _: User = Depends(require_permission("analytics:read")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    rows = db.query(DataRecord).all()
    grouped: dict[str, list[DataRecord]] = defaultdict(list)
    for row in rows:
        if metric and row.metric != metric:
            continue
        grouped[row.metric].append(row)

    anomalies = []
    for metric_name, metric_rows in grouped.items():
        values = [row.value for row in metric_rows]
        if len(values) < 3:
            continue
        mean = statistics.mean(values)
        stdev = statistics.pstdev(values) or 1
        for row in metric_rows:
            z_score = abs((row.value - mean) / stdev)
            if z_score >= 1.6:
                anomalies.append(
                    {
                        "metric": metric_name,
                        "period": row.period,
                        "value": row.value,
                        "z_score": round(z_score, 2),
                        "severity": "critical" if z_score >= 2 else "warning",
                    }
                )
    return {"anomalies": anomalies}


@app.get("/api/alerts")
def list_alerts(_: User = Depends(require_permission("alert:read")), db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    return [row_dict(alert) for alert in db.query(Alert).order_by(Alert.created_at.desc()).all()]


@app.post("/api/alerts/scan")
def scan_alerts(user: User = Depends(require_permission("kpi:write")), db: Session = Depends(get_db)) -> dict[str, Any]:
    created = []
    for kpi in db.query(KPI).all():
        reading = evaluate_kpi(db, kpi)
        if reading.status in {"warning", "critical"}:
            alert = Alert(
                alert_type="threshold",
                severity=reading.status,
                title=f"{kpi.formula} KPI is {reading.status}",
                message=f"{kpi.name} is {reading.value}{kpi.unit} for {reading.period}.",
                kpi_id=kpi.id,
            )
            db.add(alert)
            created.append(alert)
            db.add(Notification(title=alert.title, message=alert.message, status="unread"))
    audit(db, user.username, "scan", "alerts", details={"created": len(created)})
    db.commit()
    generate_recommendations(db)
    db.commit()
    return {"alerts_created": len(created), "alerts": [row_dict(alert) for alert in created]}


@app.get("/api/notifications")
def notification_center(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    return [
        row_dict(notification)
        for notification in db.query(Notification)
        .filter((Notification.user_id == user.id) | (Notification.user_id.is_(None)))
        .order_by(Notification.created_at.desc())
        .limit(50)
        .all()
    ]


@app.get("/api/recommendations")
def list_recommendations(_: User = Depends(require_permission("recommendation:read")), db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    generate_recommendations(db)
    db.commit()
    return [row_dict(item) for item in db.query(Recommendation).order_by(Recommendation.created_at.desc()).all()]


@app.get("/api/reports")
def list_reports(_: User = Depends(require_permission("report:read")), db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    return [row_dict(report) for report in db.query(Report).order_by(Report.name).all()]


@app.post("/api/reports")
def create_report(payload: ReportIn, user: User = Depends(require_permission("report:write")), db: Session = Depends(get_db)) -> dict[str, Any]:
    report = Report(**payload.model_dump())
    db.add(report)
    audit(db, user.username, "create", "report", payload.name)
    db.commit()
    db.refresh(report)
    return row_dict(report)


@app.get("/api/reports/export/{fmt}")
def export_report(
    fmt: str,
    report_type: str = "executive",
    user: User = Depends(require_permission("report:read")),
    db: Session = Depends(get_db),
):
    payload = dashboard_payload(db, report_type if report_type in {"executive", "sales", "operations", "department"} else "executive")
    rows = payload["cards"]
    generated_at = datetime.utcnow().isoformat()

    report = Report(name=f"{report_type.title()} Export", report_type=report_type, frequency="manual", last_generated_at=datetime.utcnow())
    db.add(report)
    audit(db, user.username, "export", "report", report_type, {"format": fmt})
    db.commit()

    if fmt == "csv":
        output = io.StringIO()
        writer = csv.DictWriter(output, fieldnames=["label", "value", "period", "status"])
        writer.writeheader()
        writer.writerows(rows)
        return StreamingResponse(
            iter([output.getvalue()]),
            media_type="text/csv",
            headers={"Content-Disposition": "attachment; filename=decisionhub-report.csv"},
        )
    if fmt == "xlsx":
        try:
            from openpyxl import Workbook
        except ImportError as exc:
            raise HTTPException(status_code=500, detail="openpyxl is required for Excel exports") from exc
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "DecisionHub"
        sheet.append(["label", "value", "period", "status"])
        for row in rows:
            sheet.append([row["label"], row["value"], row["period"], row["status"]])
        data = io.BytesIO()
        workbook.save(data)
        data.seek(0)
        return StreamingResponse(
            data,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": "attachment; filename=decisionhub-report.xlsx"},
        )
    if fmt == "pdf":
        pdf = build_simple_pdf(
            [
                "DecisionHub Executive Report",
                f"Generated at: {generated_at}",
                f"Period: {payload['period']}",
                *[f"{row['label']}: {row['value']} ({row['status']})" for row in rows[:12]],
            ]
        )
        return Response(content=pdf, media_type="application/pdf", headers={"Content-Disposition": "attachment; filename=decisionhub-report.pdf"})
    raise HTTPException(status_code=404, detail="Unsupported report format")


@app.get("/api/audit")
def audit_logs(user: User = Depends(require_permission("*")), db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    return [row_dict(log) for log in db.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(200).all()]


@app.get("/metrics")
def metrics(db: Session = Depends(get_db)) -> Response:
    latency_avg = statistics.mean(REQUEST_LATENCY_SECONDS) if REQUEST_LATENCY_SECONDS else 0
    latency_p95 = sorted(REQUEST_LATENCY_SECONDS)[math.floor(len(REQUEST_LATENCY_SECONDS) * 0.95) - 1] if REQUEST_LATENCY_SECONDS else 0
    lines = [
        "# HELP decisionhub_http_requests_total Total HTTP requests.",
        "# TYPE decisionhub_http_requests_total counter",
        f"decisionhub_http_requests_total {REQUEST_COUNT}",
        "# HELP decisionhub_http_request_latency_seconds_avg Average request latency.",
        "# TYPE decisionhub_http_request_latency_seconds_avg gauge",
        f"decisionhub_http_request_latency_seconds_avg {latency_avg:.6f}",
        "# HELP decisionhub_http_request_latency_seconds_p95 P95 request latency.",
        "# TYPE decisionhub_http_request_latency_seconds_p95 gauge",
        f"decisionhub_http_request_latency_seconds_p95 {latency_p95:.6f}",
        "# HELP decisionhub_kpis_total Total configured KPIs.",
        "# TYPE decisionhub_kpis_total gauge",
        f"decisionhub_kpis_total {db.query(KPI).count()}",
        "# HELP decisionhub_open_alerts_total Total open alerts.",
        "# TYPE decisionhub_open_alerts_total gauge",
        f"decisionhub_open_alerts_total {db.query(Alert).filter(Alert.status == 'open').count()}",
    ]
    return Response("\n".join(lines) + "\n", media_type="text/plain")


seed_data()

