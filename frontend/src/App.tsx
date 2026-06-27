import {
  Activity,
  Bell,
  CalendarClock,
  Database,
  Download,
  FileText,
  Gauge,
  LayoutDashboard,
  Lightbulb,
  LineChart,
  LogOut,
  Plus,
  RefreshCcw,
  ShieldCheck,
  Upload
} from "lucide-react";
import { FormEvent, useEffect, useMemo, useState } from "react";
import { api } from "./lib/api";

type ViewKey = "overview" | "integrations" | "kpis" | "dashboards" | "analytics" | "alerts" | "reports" | "admin";

type Workspace = {
  dashboard: Record<string, any>;
  sources: any[];
  schedules: any[];
  kpis: any[];
  alerts: any[];
  recommendations: any[];
  reports: any[];
  roles: any[];
  audit: any[];
  trend: any;
  comparative: any;
  forecast: any;
  drilldown: any;
  anomalies: any;
  notifications: any[];
};

const initialWorkspace: Workspace = {
  dashboard: { cards: [], kpis: [], alerts: [], recommendations: [], trend: [] },
  sources: [],
  schedules: [],
  kpis: [],
  alerts: [],
  recommendations: [],
  reports: [],
  roles: [],
  audit: [],
  trend: { series: [] },
  comparative: { comparison: [] },
  forecast: { history: [], forecast: [] },
  drilldown: { by_department: [], by_category: [] },
  anomalies: { anomalies: [] },
  notifications: []
};

const navItems = [
  { key: "overview", label: "Overview", icon: LayoutDashboard },
  { key: "integrations", label: "Data", icon: Database },
  { key: "kpis", label: "KPI", icon: Gauge },
  { key: "dashboards", label: "Dashboards", icon: Activity },
  { key: "analytics", label: "Analytics", icon: LineChart },
  { key: "alerts", label: "Alerts", icon: Bell },
  { key: "reports", label: "Reports", icon: FileText },
  { key: "admin", label: "Admin", icon: ShieldCheck }
] as const;

function formatValue(value: unknown, unit = ""): string {
  if (typeof value !== "number") return value === null || value === undefined ? "-" : String(value);
  if (Math.abs(value) >= 1000000) return `${(value / 1000000).toFixed(2)}M${unit ? ` ${unit}` : ""}`;
  if (Math.abs(value) >= 1000) return `${Math.round(value).toLocaleString()}${unit ? ` ${unit}` : ""}`;
  return `${value.toLocaleString(undefined, { maximumFractionDigits: 2 })}${unit ? ` ${unit}` : ""}`;
}

function StatusBadge({ status }: { status?: string }) {
  const normalized = (status ?? "healthy").toLowerCase();
  return <span className={`status status-${normalized}`}>{normalized}</span>;
}

function Panel({
  title,
  action,
  children,
  className = ""
}: {
  title: string;
  action?: React.ReactNode;
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <section className={`panel ${className}`}>
      <div className="panel-head">
        <h2>{title}</h2>
        {action}
      </div>
      {children}
    </section>
  );
}

function MetricCard({ item }: { item: any }) {
  return (
    <article className="metric-card">
      <div>
        <span>{item.label ?? item.name}</span>
        <strong>{formatValue(item.value ?? item.latest_value, item.unit)}</strong>
      </div>
      <StatusBadge status={item.status} />
    </article>
  );
}

function Bars({ rows, metric = "revenue" }: { rows: any[]; metric?: string }) {
  const values = rows.map((row) => Number(row[metric] ?? row.value ?? 0));
  const max = Math.max(...values, 1);
  return (
    <div className="bars">
      {rows.slice(-8).map((row, index) => {
        const value = Number(row[metric] ?? row.value ?? 0);
        return (
          <div className="bar-item" key={`${row.period ?? row.period_index}-${index}`}>
            <span style={{ height: `${Math.max((value / max) * 100, 5)}%` }} />
            <small>{row.period ?? `+${row.period_index}`}</small>
          </div>
        );
      })}
    </div>
  );
}

function DataTable({ rows, columns }: { rows: any[]; columns: string[] }) {
  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            {columns.map((column) => (
              <th key={column}>{column.replaceAll("_", " ")}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.length === 0 ? (
            <tr>
              <td colSpan={columns.length}>No records</td>
            </tr>
          ) : (
            rows.map((row, index) => (
              <tr key={row.id ?? index}>
                {columns.map((column) => (
                  <td key={column}>
                    {column === "status" || column === "severity" ? (
                      <StatusBadge status={row[column]} />
                    ) : typeof row[column] === "number" ? (
                      formatValue(row[column], row.unit)
                    ) : Array.isArray(row[column]) ? (
                      row[column].join(", ")
                    ) : (
                      String(row[column] ?? "-")
                    )}
                  </td>
                ))}
              </tr>
            ))
          )}
        </tbody>
      </table>
    </div>
  );
}

export default function App() {
  const [activeView, setActiveView] = useState<ViewKey>("overview");
  const [token, setToken] = useState(() => localStorage.getItem("decisionhub_token"));
  const [user, setUser] = useState<any>(() => {
    const cached = localStorage.getItem("decisionhub_user");
    return cached ? JSON.parse(cached) : null;
  });
  const [workspace, setWorkspace] = useState<Workspace>(initialWorkspace);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [dashboardType, setDashboardType] = useState("executive");
  const [metric, setMetric] = useState("revenue");
  const [loginForm, setLoginForm] = useState({ username: "admin", password: "admin123" });
  const [kpiForm, setKpiForm] = useState({
    name: "Gross Margin Watch",
    department: "Finance",
    formula: "revenue - operating_cost",
    target: "560000",
    warning_threshold: "520000",
    critical_threshold: "480000",
    direction: "higher_is_better",
    unit: "USD",
    owner: "Finance Manager"
  });
  const [restForm, setRestForm] = useState({
    name: "Marketing API",
    endpoint_url: "https://api.example.com/metrics",
    metric: "conversion",
    value: "10.4",
    department: "Marketing",
    period: "2026-06"
  });
  const [scheduleForm, setScheduleForm] = useState({ name: "Hourly CRM Sync", cron: "0 * * * *" });
  const [reportForm, setReportForm] = useState({ name: "Weekly Executive Brief", report_type: "executive", frequency: "weekly" });
  const [roleForm, setRoleForm] = useState({ name: "Ops Lead", permissions: "dashboard:read,analytics:read,alert:read" });
  const [uploadFile, setUploadFile] = useState<File | null>(null);

  const metricOptions = useMemo(() => {
    const names = new Set<string>();
    workspace.trend.series.forEach((row: any) => {
      Object.keys(row).forEach((key) => {
        if (key !== "period") names.add(key);
      });
    });
    return Array.from(names);
  }, [workspace.trend.series]);

  async function loadWorkspace(nextDashboardType = dashboardType, nextMetric = metric) {
    if (!token) return;
    setLoading(true);
    setError("");
    const safe = async <T,>(call: Promise<T>, fallback: T) => {
      try {
        return await call;
      } catch {
        return fallback;
      }
    };
    try {
      const [
        dashboard,
        sources,
        schedules,
        kpis,
        alerts,
        recommendations,
        reports,
        roles,
        audit,
        trend,
        comparative,
        forecast,
        drilldown,
        anomalies,
        notifications
      ] = await Promise.all([
        api.get<Record<string, any>>(`/api/dashboards/${nextDashboardType}`, token),
        safe(api.get<any[]>("/api/integrations/sources", token), []),
        safe(api.get<any[]>("/api/integrations/schedules", token), []),
        safe(api.get<any[]>("/api/kpis", token), []),
        safe(api.get<any[]>("/api/alerts", token), []),
        safe(api.get<any[]>("/api/recommendations", token), []),
        safe(api.get<any[]>("/api/reports", token), []),
        safe(api.get<any[]>("/api/auth/roles", token), []),
        safe(api.get<any[]>("/api/audit", token), []),
        safe(api.get<any>(`/api/analytics/trends?metric=${nextMetric}`, token), { series: [] }),
        safe(api.get<any>("/api/analytics/comparative", token), { comparison: [] }),
        safe(api.get<any>(`/api/analytics/forecast?metric=${nextMetric}`, token), { history: [], forecast: [] }),
        safe(api.get<any>(`/api/analytics/drilldown?metric=${nextMetric}`, token), { by_department: [], by_category: [] }),
        safe(api.get<any>(`/api/analytics/anomalies?metric=${nextMetric}`, token), { anomalies: [] }),
        safe(api.get<any[]>("/api/notifications", token), [])
      ]);
      setWorkspace({ dashboard, sources, schedules, kpis, alerts, recommendations, reports, roles, audit, trend, comparative, forecast, drilldown, anomalies, notifications });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to load workspace");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadWorkspace();
  }, [token]);

  async function handleLogin(event: FormEvent) {
    event.preventDefault();
    setError("");
    try {
      const result = await api.login(loginForm.username, loginForm.password);
      localStorage.setItem("decisionhub_token", result.access_token);
      localStorage.setItem("decisionhub_user", JSON.stringify(result.user));
      setToken(result.access_token);
      setUser(result.user);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Login failed");
    }
  }

  function logout() {
    localStorage.removeItem("decisionhub_token");
    localStorage.removeItem("decisionhub_user");
    setToken(null);
    setUser(null);
    setWorkspace(initialWorkspace);
  }

  async function submitKpi(event: FormEvent) {
    event.preventDefault();
    await api.post(
      "/api/kpis",
      {
        ...kpiForm,
        target: Number(kpiForm.target),
        warning_threshold: Number(kpiForm.warning_threshold),
        critical_threshold: Number(kpiForm.critical_threshold)
      },
      token
    );
    await loadWorkspace();
  }

  async function submitRestIntegration(event: FormEvent) {
    event.preventDefault();
    await api.post(
      "/api/integrations/rest",
      {
        name: restForm.name,
        endpoint_url: restForm.endpoint_url,
        sample_records: [
          {
            metric: restForm.metric,
            value: Number(restForm.value),
            department: restForm.department,
            period: restForm.period,
            category: "integration"
          }
        ]
      },
      token
    );
    await loadWorkspace();
  }

  async function submitSchedule(event: FormEvent) {
    event.preventDefault();
    await api.post("/api/integrations/schedules", scheduleForm, token);
    await loadWorkspace();
  }

  async function uploadDataset() {
    if (!uploadFile) return;
    const formData = new FormData();
    formData.append("file", uploadFile);
    const path = uploadFile.name.endsWith(".xlsx") || uploadFile.name.endsWith(".xls") ? "/api/integrations/upload/excel" : "/api/integrations/upload/csv";
    await api.post(path, formData, token);
    setUploadFile(null);
    await loadWorkspace();
  }

  async function scanAlerts() {
    await api.post("/api/alerts/scan", {}, token);
    await loadWorkspace();
  }

  async function submitReport(event: FormEvent) {
    event.preventDefault();
    await api.post("/api/reports", { ...reportForm, filters: {} }, token);
    await loadWorkspace();
  }

  async function createRole(event: FormEvent) {
    event.preventDefault();
    await api.post(
      "/api/auth/roles",
      {
        name: roleForm.name,
        permissions: roleForm.permissions.split(",").map((item) => item.trim()).filter(Boolean),
        description: "Custom business role"
      },
      token
    );
    await loadWorkspace();
  }

  async function exportReport(format: "csv" | "xlsx" | "pdf") {
    const response = await api.download(`/api/reports/export/${format}?report_type=${reportForm.report_type}`, token);
    const blob = await response.blob();
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = `decisionhub-report.${format}`;
    anchor.click();
    URL.revokeObjectURL(url);
  }

  async function changeDashboard(type: string) {
    setDashboardType(type);
    await loadWorkspace(type, metric);
  }

  async function changeMetric(value: string) {
    setMetric(value);
    await loadWorkspace(dashboardType, value);
  }

  if (!token) {
    return (
      <main className="login-shell">
        <form className="login-panel" onSubmit={handleLogin}>
          <div className="brand-mark">
            <Activity size={28} />
            <div>
              <span>DecisionHub</span>
              <strong>Intelligent Decision Support Platform</strong>
            </div>
          </div>
          <label>
            Username
            <input value={loginForm.username} onChange={(event) => setLoginForm({ ...loginForm, username: event.target.value })} />
          </label>
          <label>
            Password
            <input type="password" value={loginForm.password} onChange={(event) => setLoginForm({ ...loginForm, password: event.target.value })} />
          </label>
          {error ? <p className="error-text">{error}</p> : null}
          <button className="primary-button" type="submit">
            <ShieldCheck size={18} />
            Login
          </button>
        </form>
      </main>
    );
  }

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="sidebar-brand">
          <Activity size={26} />
          <div>
            <span>DecisionHub</span>
            <small>BI + DSS</small>
          </div>
        </div>
        <nav>
          {navItems.map((item) => {
            const Icon = item.icon;
            return (
              <button key={item.key} className={activeView === item.key ? "active" : ""} onClick={() => setActiveView(item.key)}>
                <Icon size={18} />
                <span>{item.label}</span>
              </button>
            );
          })}
        </nav>
      </aside>

      <main className="workspace">
        <header className="topbar">
          <div>
            <p>{new Date().toLocaleDateString()}</p>
            <h1>{navItems.find((item) => item.key === activeView)?.label}</h1>
          </div>
          <div className="topbar-actions">
            {loading ? <span className="loading-pill">Syncing</span> : null}
            {error ? <span className="error-pill">API</span> : null}
            <span className="user-pill">{user?.full_name ?? user?.username}</span>
            <button className="icon-button" onClick={() => loadWorkspace()} title="Refresh">
              <RefreshCcw size={18} />
            </button>
            <button className="icon-button" onClick={logout} title="Logout">
              <LogOut size={18} />
            </button>
          </div>
        </header>

        {activeView === "overview" && (
          <div className="view-grid">
            <div className="metric-grid">
              {workspace.dashboard.cards.map((item: any) => (
                <MetricCard key={item.label} item={item} />
              ))}
            </div>
            <Panel title="Revenue Trend" className="wide">
              <Bars rows={workspace.dashboard.trend ?? []} metric="revenue" />
            </Panel>
            <Panel title="Open Alerts">
              <div className="stack-list">
                {workspace.alerts.slice(0, 5).map((alert) => (
                  <article key={alert.id} className="list-item">
                    <div>
                      <strong>{alert.title}</strong>
                      <span>{alert.message}</span>
                    </div>
                    <StatusBadge status={alert.severity} />
                  </article>
                ))}
              </div>
            </Panel>
            <Panel title="Recommendations">
              <div className="stack-list">
                {workspace.recommendations.slice(0, 5).map((item) => (
                  <article key={item.id} className="list-item">
                    <Lightbulb size={18} />
                    <div>
                      <strong>{item.title}</strong>
                      <span>{item.action}</span>
                    </div>
                  </article>
                ))}
              </div>
            </Panel>
          </div>
        )}

        {activeView === "integrations" && (
          <div className="view-grid">
            <Panel title="Upload Dataset">
              <div className="upload-strip">
                <input type="file" accept=".csv,.xlsx,.xls" onChange={(event) => setUploadFile(event.target.files?.[0] ?? null)} />
                <button className="primary-button" onClick={uploadDataset} disabled={!uploadFile}>
                  <Upload size={17} />
                  Upload
                </button>
              </div>
            </Panel>
            <Panel title="REST API Integration">
              <form className="form-grid" onSubmit={submitRestIntegration}>
                <input value={restForm.name} onChange={(event) => setRestForm({ ...restForm, name: event.target.value })} />
                <input value={restForm.endpoint_url} onChange={(event) => setRestForm({ ...restForm, endpoint_url: event.target.value })} />
                <input value={restForm.metric} onChange={(event) => setRestForm({ ...restForm, metric: event.target.value })} />
                <input value={restForm.value} onChange={(event) => setRestForm({ ...restForm, value: event.target.value })} />
                <input value={restForm.department} onChange={(event) => setRestForm({ ...restForm, department: event.target.value })} />
                <input value={restForm.period} onChange={(event) => setRestForm({ ...restForm, period: event.target.value })} />
                <button className="primary-button" type="submit">
                  <Plus size={17} />
                  Connect
                </button>
              </form>
            </Panel>
            <Panel title="Sources" className="wide">
              <DataTable rows={workspace.sources} columns={["name", "source_type", "status", "last_sync_at"]} />
            </Panel>
            <Panel title="Scheduled Sync">
              <form className="compact-form" onSubmit={submitSchedule}>
                <input value={scheduleForm.name} onChange={(event) => setScheduleForm({ ...scheduleForm, name: event.target.value })} />
                <input value={scheduleForm.cron} onChange={(event) => setScheduleForm({ ...scheduleForm, cron: event.target.value })} />
                <button className="secondary-button" type="submit">
                  <CalendarClock size={17} />
                  Schedule
                </button>
              </form>
              <DataTable rows={workspace.schedules} columns={["name", "cron", "status", "next_run_at"]} />
            </Panel>
          </div>
        )}

        {activeView === "kpis" && (
          <div className="view-grid">
            <Panel title="KPI Builder">
              <form className="form-grid" onSubmit={submitKpi}>
                {Object.entries(kpiForm).map(([key, value]) =>
                  key === "direction" ? (
                    <select key={key} value={value} onChange={(event) => setKpiForm({ ...kpiForm, direction: event.target.value })}>
                      <option value="higher_is_better">higher_is_better</option>
                      <option value="lower_is_better">lower_is_better</option>
                    </select>
                  ) : (
                    <input key={key} value={value} onChange={(event) => setKpiForm({ ...kpiForm, [key]: event.target.value })} />
                  )
                )}
                <button className="primary-button" type="submit">
                  <Plus size={17} />
                  Create KPI
                </button>
              </form>
            </Panel>
            <Panel title="KPI Tracking" className="wide">
              <DataTable rows={workspace.kpis} columns={["name", "department", "formula", "latest_value", "target", "status", "owner"]} />
            </Panel>
          </div>
        )}

        {activeView === "dashboards" && (
          <div className="view-grid">
            <Panel
              title="Dashboard Center"
              className="wide"
              action={
                <div className="segmented">
                  {["executive", "sales", "operations", "department"].map((type) => (
                    <button key={type} className={dashboardType === type ? "selected" : ""} onClick={() => changeDashboard(type)}>
                      {type}
                    </button>
                  ))}
                </div>
              }
            >
              <div className="metric-grid">
                {workspace.dashboard.cards.map((item: any) => (
                  <MetricCard key={item.label} item={item} />
                ))}
              </div>
            </Panel>
            <Panel title="Dashboard KPI State" className="wide">
              <DataTable rows={workspace.dashboard.kpis ?? []} columns={["name", "department", "latest_value", "target", "status"]} />
            </Panel>
          </div>
        )}

        {activeView === "analytics" && (
          <div className="view-grid">
            <Panel
              title="Trend Analysis"
              className="wide"
              action={
                <select value={metric} onChange={(event) => changeMetric(event.target.value)}>
                  {(metricOptions.length ? metricOptions : ["revenue", "conversion", "inventory"]).map((item) => (
                    <option key={item} value={item}>
                      {item}
                    </option>
                  ))}
                </select>
              }
            >
              <Bars rows={workspace.trend.series} metric={metric} />
            </Panel>
            <Panel title="Comparative Analysis">
              <DataTable rows={workspace.comparative.comparison ?? []} columns={["metric", "current", "previous", "change_percent"]} />
            </Panel>
            <Panel title="Forecasting">
              <Bars rows={workspace.forecast.forecast ?? []} metric="value" />
            </Panel>
            <Panel title="Drill-down Analysis">
              <DataTable rows={workspace.drilldown.by_department ?? []} columns={["name", "value"]} />
            </Panel>
            <Panel title="Anomaly Detection" className="wide">
              <DataTable rows={workspace.anomalies.anomalies ?? []} columns={["metric", "period", "value", "z_score", "severity"]} />
            </Panel>
          </div>
        )}

        {activeView === "alerts" && (
          <div className="view-grid">
            <Panel
              title="Alert System"
              className="wide"
              action={
                <button className="primary-button" onClick={scanAlerts}>
                  <RefreshCcw size={17} />
                  Scan
                </button>
              }
            >
              <DataTable rows={workspace.alerts} columns={["alert_type", "severity", "title", "status", "created_at"]} />
            </Panel>
            <Panel title="Notification Center" className="wide">
              <DataTable rows={workspace.notifications} columns={["title", "message", "status", "created_at"]} />
            </Panel>
          </div>
        )}

        {activeView === "reports" && (
          <div className="view-grid">
            <Panel title="Reporting Center">
              <form className="compact-form" onSubmit={submitReport}>
                <input value={reportForm.name} onChange={(event) => setReportForm({ ...reportForm, name: event.target.value })} />
                <select value={reportForm.report_type} onChange={(event) => setReportForm({ ...reportForm, report_type: event.target.value })}>
                  <option value="executive">executive</option>
                  <option value="sales">sales</option>
                  <option value="operations">operations</option>
                  <option value="department">department</option>
                </select>
                <select value={reportForm.frequency} onChange={(event) => setReportForm({ ...reportForm, frequency: event.target.value })}>
                  <option value="manual">manual</option>
                  <option value="daily">daily</option>
                  <option value="weekly">weekly</option>
                  <option value="monthly">monthly</option>
                </select>
                <button className="secondary-button" type="submit">
                  <Plus size={17} />
                  Add
                </button>
              </form>
              <div className="button-row">
                <button className="primary-button" onClick={() => exportReport("pdf")}>
                  <Download size={17} />
                  PDF
                </button>
                <button className="secondary-button" onClick={() => exportReport("xlsx")}>
                  <Download size={17} />
                  Excel
                </button>
                <button className="secondary-button" onClick={() => exportReport("csv")}>
                  <Download size={17} />
                  CSV
                </button>
              </div>
            </Panel>
            <Panel title="Scheduled Reports" className="wide">
              <DataTable rows={workspace.reports} columns={["name", "report_type", "frequency", "last_generated_at"]} />
            </Panel>
          </div>
        )}

        {activeView === "admin" && (
          <div className="view-grid">
            <Panel title="Role Management">
              <form className="compact-form" onSubmit={createRole}>
                <input value={roleForm.name} onChange={(event) => setRoleForm({ ...roleForm, name: event.target.value })} />
                <input value={roleForm.permissions} onChange={(event) => setRoleForm({ ...roleForm, permissions: event.target.value })} />
                <button className="primary-button" type="submit">
                  <Plus size={17} />
                  Role
                </button>
              </form>
              <DataTable rows={workspace.roles} columns={["name", "permissions", "description"]} />
            </Panel>
            <Panel title="Audit Logging" className="wide">
              <DataTable rows={workspace.audit} columns={["actor", "action", "entity", "entity_id", "created_at"]} />
            </Panel>
          </div>
        )}
      </main>
    </div>
  );
}
