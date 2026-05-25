import {
  Activity,
  AlertTriangle,
  Bell,
  CalendarClock,
  CheckCircle2,
  Clock,
  Download,
  FileCheck2,
  Lock,
  LogOut,
  Users,
  RefreshCw,
  Save,
  Send,
  Settings2,
  Video,
} from "lucide-react";
import { FormEvent, PointerEvent, useEffect, useMemo, useRef, useState } from "react";

import {
  CAMERA_ID,
  UnauthorizedError,
  absenceReportCsvUrl,
  fetchAbsenceReport,
  fetchCurrentUser,
  fetchEvents,
  fetchSchedule,
  fetchStatus,
  login,
  logout,
  reviewEvent,
  saveSchedule,
  saveZone,
  snapshotUrl,
  streamUrl,
  testNotification,
  websocketUrl,
} from "./api";
import type { AbsenceReport, EventLog, MonitorStatus, ReportPeriod, Schedule, Zone } from "./types";

const fallbackZone: Zone = {
  id: "default-zone",
  camera_id: CAMERA_ID,
  name: "Main workplace",
  x: 0.2,
  y: 0.2,
  width: 0.6,
  height: 0.6,
};

const fallbackSchedule: Schedule = {
  id: "default",
  enabled: false,
  active_now: true,
  timezone: "Asia/Tashkent",
  workdays: [0, 1, 2, 3, 4, 5],
  start_time: "08:00",
  end_time: "20:00",
  break_start: "",
  break_end: "",
};

function App() {
  const [status, setStatus] = useState<MonitorStatus | null>(null);
  const [events, setEvents] = useState<EventLog[]>([]);
  const [schedule, setSchedule] = useState<Schedule>(fallbackSchedule);
  const [draftSchedule, setDraftSchedule] = useState<Schedule>(fallbackSchedule);
  const [report, setReport] = useState<AbsenceReport | null>(null);
  const [reportPeriod, setReportPeriod] = useState<ReportPeriod>("today");
  const [zone, setZone] = useState<Zone>(fallbackZone);
  const [draftZone, setDraftZone] = useState<Zone>(fallbackZone);
  const [authChecked, setAuthChecked] = useState(false);
  const [isAuthenticated, setIsAuthenticated] = useState(false);
  const [adminUser, setAdminUser] = useState("");
  const [notice, setNotice] = useState("");

  async function refresh() {
    const [statusResult, eventsResult, scheduleResult, reportResult] = await Promise.all([
      fetchStatus(),
      fetchEvents(),
      fetchSchedule(),
      fetchAbsenceReport(reportPeriod),
    ]);
    setStatus(statusResult);
    if (statusResult.zone) {
      setZone(statusResult.zone);
      setDraftZone(statusResult.zone);
    }
    setEvents(eventsResult);
    setSchedule(scheduleResult);
    setDraftSchedule(scheduleResult);
    setReport(reportResult);
  }

  useEffect(() => {
    fetchCurrentUser()
      .then((user) => {
        setAdminUser(user.username);
        setIsAuthenticated(true);
      })
      .catch((error) => {
        if (!(error instanceof UnauthorizedError)) {
          setNotice(error.message);
        }
        setIsAuthenticated(false);
      })
      .finally(() => setAuthChecked(true));
  }, []);

  useEffect(() => {
    if (!isAuthenticated) {
      return undefined;
    }

    refresh().catch((error) => setNotice(error.message));
    const interval = window.setInterval(() => {
      fetchEvents().then(setEvents).catch(handleAuthError);
    }, 5000);

    const socket = new WebSocket(websocketUrl());
    socket.onmessage = (message) => {
      const nextStatus = JSON.parse(message.data) as MonitorStatus;
      setStatus(nextStatus);
      if (nextStatus.zone) {
        setZone(nextStatus.zone);
        setDraftZone((current) => (current.id === nextStatus.zone?.id ? current : nextStatus.zone ?? current));
      }
    };
    socket.onerror = () => setNotice("Status websocket is unavailable.");

    return () => {
      window.clearInterval(interval);
      socket.close();
    };
  }, [isAuthenticated]);

  useEffect(() => {
    if (!isAuthenticated) {
      return undefined;
    }

    fetchAbsenceReport(reportPeriod).then(setReport).catch((error) => setNotice(error.message));
    const interval = window.setInterval(() => {
      fetchAbsenceReport(reportPeriod).then(setReport).catch(handleAuthError);
    }, 5000);
    return () => window.clearInterval(interval);
  }, [reportPeriod, isAuthenticated]);

  async function handleSaveZone() {
    const saved = await saveZone(draftZone);
    setZone(saved);
    setDraftZone(saved);
    setNotice("Zone saved.");
  }

  async function handleTestNotification() {
    const result = await testNotification();
    setNotice(result.message);
  }

  async function handleSaveSchedule() {
    const saved = await saveSchedule(draftSchedule);
    setSchedule(saved);
    setDraftSchedule(saved);
    setNotice("Schedule saved.");
    setReport(await fetchAbsenceReport(reportPeriod));
  }

  async function handleReviewEvent(eventId: number, reviewStatus: EventLog["review_status"]) {
    await reviewEvent(eventId, reviewStatus);
    const [eventsResult, reportResult] = await Promise.all([fetchEvents(), fetchAbsenceReport(reportPeriod)]);
    setEvents(eventsResult);
    setReport(reportResult);
    setNotice("Event review saved.");
  }

  function handleAuthError(error: unknown) {
    if (error instanceof UnauthorizedError) {
      setIsAuthenticated(false);
      setAdminUser("");
    }
  }

  async function handleLogin(username: string, password: string) {
    const user = await login(username, password);
    setAdminUser(user.username);
    setIsAuthenticated(true);
    setNotice("");
  }

  async function handleLogout() {
    await logout().catch(() => undefined);
    setIsAuthenticated(false);
    setAdminUser("");
  }

  if (!authChecked) {
    return (
      <main className="login-shell">
        <div className="login-panel">
          <Lock size={24} />
          <h1>Checking Session</h1>
        </div>
      </main>
    );
  }

  if (!isAuthenticated) {
    return <LoginScreen onLogin={handleLogin} notice={notice} />;
  }

  return (
    <main className="app-shell">
      <header className="topbar">
        <div>
          <p className="eyebrow">Workplace Presence</p>
          <h1>Camera Monitor</h1>
        </div>
        <div className="topbar-actions">
          <span className="admin-chip">{adminUser}</span>
          <button className="icon-button" type="button" onClick={() => refresh()} aria-label="Refresh dashboard">
            <RefreshCw size={18} />
          </button>
          <button className="icon-button" type="button" onClick={handleLogout} aria-label="Log out">
            <LogOut size={18} />
          </button>
          <button className="button secondary" type="button" onClick={handleTestNotification}>
            <Send size={16} />
            Test Telegram
          </button>
        </div>
      </header>

      <section className="status-strip">
        <StatusTile icon={<Activity size={18} />} label="Status" value={statusLabel(status?.status)} tone={status?.status ?? "starting"} />
        <StatusTile icon={<Video size={18} />} label="Camera" value={status?.camera_id ?? CAMERA_ID} tone="neutral" />
        <StatusTile icon={<Users size={18} />} label="People in zone" value={String(status?.people_count_in_zone ?? 0)} tone={(status?.people_count_in_zone ?? 0) > 0 ? "ok" : "neutral"} />
        <StatusTile icon={<CalendarClock size={18} />} label="Schedule" value={status?.schedule_active === false ? "Paused" : "Active"} tone={status?.schedule_active === false ? "outside_schedule" : "ok"} />
        <StatusTile icon={<Clock size={18} />} label="Absence" value={formatDuration(status?.duration_seconds)} tone="neutral" />
        <StatusTile icon={<Bell size={18} />} label="Person" value={status?.person_present ? "Detected" : "Not detected"} tone={status?.person_present ? "ok" : "neutral"} />
      </section>

      {notice ? <div className="notice">{notice}</div> : null}

      <section className="business-grid">
        <ReportPanel period={reportPeriod} setPeriod={setReportPeriod} report={report} />
        <SchedulePanel schedule={draftSchedule} setSchedule={setDraftSchedule} onSave={handleSaveSchedule} />
      </section>

      <section className="workspace-grid">
        <CameraPanel zone={zone} draftZone={draftZone} setDraftZone={setDraftZone} onSave={handleSaveZone} />
        <aside className="side-panel">
          <ZonePanel draftZone={draftZone} setDraftZone={setDraftZone} onSave={handleSaveZone} />
          <EventPanel events={events} onRefresh={() => fetchEvents().then(setEvents)} onReview={handleReviewEvent} />
        </aside>
      </section>
    </main>
  );
}

function LoginScreen({ onLogin, notice }: { onLogin: (username: string, password: string) => Promise<void>; notice: string }) {
  const [username, setUsername] = useState("admin");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await onLogin(username, password);
    } catch (loginError) {
      setError(loginError instanceof UnauthorizedError ? "Invalid admin credentials." : "Login failed.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="login-shell">
      <form className="login-panel" onSubmit={submit}>
        <div className="login-icon">
          <Lock size={24} />
        </div>
        <p className="eyebrow">Admin Access</p>
        <h1>Camera Monitor</h1>
        <label>
          Username
          <input autoComplete="username" value={username} onChange={(event) => setUsername(event.target.value)} />
        </label>
        <label>
          Password
          <input autoComplete="current-password" type="password" value={password} onChange={(event) => setPassword(event.target.value)} />
        </label>
        {error || notice ? <div className="notice compact">{error || notice}</div> : null}
        <button className="button primary full" type="submit" disabled={busy}>
          <Lock size={16} />
          {busy ? "Signing in" : "Sign in"}
        </button>
      </form>
    </main>
  );
}

function ReportPanel({
  period,
  setPeriod,
  report,
}: {
  period: ReportPeriod;
  setPeriod: (period: ReportPeriod) => void;
  report: AbsenceReport | null;
}) {
  return (
    <section className="panel report-panel">
      <div className="section-heading compact">
        <div>
          <p className="eyebrow">Operations</p>
          <h2>Downtime Report</h2>
        </div>
        <a className="button secondary" href={absenceReportCsvUrl(period)}>
          <Download size={16} />
          CSV
        </a>
      </div>
      <div className="segmented">
        {(["today", "week", "month"] as ReportPeriod[]).map((value) => (
          <button className={period === value ? "active" : ""} type="button" key={value} onClick={() => setPeriod(value)}>
            {value}
          </button>
        ))}
      </div>
      <div className="kpi-grid">
        <Kpi label="Downtime" value={formatDuration(report?.total_downtime_seconds ?? 0)} />
        <Kpi label="Incidents" value={String(report?.incident_count ?? 0)} />
        <Kpi label="Longest" value={formatDuration(report?.longest_downtime_seconds ?? 0)} />
        <Kpi label="False alarms" value={String(report?.false_alarm_count ?? 0)} />
      </div>
    </section>
  );
}

function Kpi({ label, value }: { label: string; value: string }) {
  return (
    <div className="kpi-card">
      <span>{label}</span>
      <strong>{value}</strong>
    </div>
  );
}

function SchedulePanel({
  schedule,
  setSchedule,
  onSave,
}: {
  schedule: Schedule;
  setSchedule: (schedule: Schedule) => void;
  onSave: () => Promise<void>;
}) {
  const days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

  function toggleDay(day: number) {
    const workdays = schedule.workdays.includes(day)
      ? schedule.workdays.filter((value) => value !== day)
      : [...schedule.workdays, day].sort();
    setSchedule({ ...schedule, workdays });
  }

  return (
    <section className="panel schedule-panel">
      <div className="section-heading compact">
        <div>
          <p className="eyebrow">Shift</p>
          <h2>Working Schedule</h2>
        </div>
        <button className="button primary" type="button" onClick={onSave}>
          <Save size={16} />
          Save
        </button>
      </div>
      <label className="checkbox-row">
        <input type="checkbox" checked={schedule.enabled} onChange={(event) => setSchedule({ ...schedule, enabled: event.target.checked })} />
        Enable schedule
      </label>
      <div className="day-grid">
        {days.map((label, day) => (
          <button className={schedule.workdays.includes(day) ? "active" : ""} type="button" key={label} onClick={() => toggleDay(day)}>
            {label}
          </button>
        ))}
      </div>
      <div className="schedule-grid">
        <label>
          Timezone
          <input value={schedule.timezone} onChange={(event) => setSchedule({ ...schedule, timezone: event.target.value })} />
        </label>
        <label>
          Start
          <input type="time" value={schedule.start_time} onChange={(event) => setSchedule({ ...schedule, start_time: event.target.value })} />
        </label>
        <label>
          End
          <input type="time" value={schedule.end_time} onChange={(event) => setSchedule({ ...schedule, end_time: event.target.value })} />
        </label>
        <label>
          Break start
          <input type="time" value={schedule.break_start} onChange={(event) => setSchedule({ ...schedule, break_start: event.target.value })} />
        </label>
        <label>
          Break end
          <input type="time" value={schedule.break_end} onChange={(event) => setSchedule({ ...schedule, break_end: event.target.value })} />
        </label>
      </div>
    </section>
  );
}

function StatusTile({
  icon,
  label,
  value,
  tone,
}: {
  icon: React.ReactNode;
  label: string;
  value: string;
  tone: string;
}) {
  return (
    <div className={`status-tile tone-${tone}`}>
      <div className="tile-icon">{icon}</div>
      <div>
        <span>{label}</span>
        <strong>{value}</strong>
      </div>
    </div>
  );
}

function CameraPanel({
  zone,
  draftZone,
  setDraftZone,
  onSave,
}: {
  zone: Zone;
  draftZone: Zone;
  setDraftZone: (zone: Zone) => void;
  onSave: () => Promise<void>;
}) {
  const frameRef = useRef<HTMLDivElement | null>(null);
  const dragStart = useRef<{ x: number; y: number } | null>(null);

  function pointerPosition(event: PointerEvent<HTMLDivElement>) {
    const bounds = frameRef.current?.getBoundingClientRect();
    if (!bounds) {
      return { x: 0, y: 0 };
    }
    return {
      x: clamp((event.clientX - bounds.left) / bounds.width),
      y: clamp((event.clientY - bounds.top) / bounds.height),
    };
  }

  function handlePointerDown(event: PointerEvent<HTMLDivElement>) {
    const point = pointerPosition(event);
    dragStart.current = point;
    setDraftZone({ ...draftZone, x: point.x, y: point.y, width: 0.01, height: 0.01 });
    event.currentTarget.setPointerCapture(event.pointerId);
  }

  function handlePointerMove(event: PointerEvent<HTMLDivElement>) {
    if (!dragStart.current) {
      return;
    }
    const point = pointerPosition(event);
    const start = dragStart.current;
    const x = Math.min(start.x, point.x);
    const y = Math.min(start.y, point.y);
    const width = Math.max(0.01, Math.abs(point.x - start.x));
    const height = Math.max(0.01, Math.abs(point.y - start.y));
    setDraftZone({ ...draftZone, x, y, width, height });
  }

  function handlePointerUp(event: PointerEvent<HTMLDivElement>) {
    dragStart.current = null;
    event.currentTarget.releasePointerCapture(event.pointerId);
  }

  const zoneChanged = useMemo(() => JSON.stringify(zone) !== JSON.stringify(draftZone), [zone, draftZone]);

  return (
    <section className="camera-panel">
      <div className="section-heading">
        <div>
          <p className="eyebrow">Live</p>
          <h2>Camera Stream</h2>
        </div>
        <button className="button primary" type="button" onClick={onSave} disabled={!zoneChanged}>
          <Save size={16} />
          Save Zone
        </button>
      </div>
      <div
        ref={frameRef}
        className="stream-frame"
        onPointerDown={handlePointerDown}
        onPointerMove={handlePointerMove}
        onPointerUp={handlePointerUp}
      >
        <img src={streamUrl()} alt="Live camera stream" draggable={false} />
        <div className="zone-overlay current" style={zoneStyle(zone)} />
        <div className="zone-overlay draft" style={zoneStyle(draftZone)} />
      </div>
    </section>
  );
}

function ZonePanel({
  draftZone,
  setDraftZone,
  onSave,
}: {
  draftZone: Zone;
  setDraftZone: (zone: Zone) => void;
  onSave: () => Promise<void>;
}) {
  function updateField(field: keyof Pick<Zone, "x" | "y" | "width" | "height">, value: string) {
    const next = clamp(Number(value) / 100);
    setDraftZone({ ...draftZone, [field]: next });
  }

  return (
    <section className="panel">
      <div className="section-heading compact">
        <div>
          <p className="eyebrow">Setup</p>
          <h2>Zone</h2>
        </div>
        <Settings2 size={18} />
      </div>
      <label>
        Name
        <input value={draftZone.name} onChange={(event) => setDraftZone({ ...draftZone, name: event.target.value })} />
      </label>
      <div className="input-grid">
        <NumberInput label="X" value={draftZone.x} onChange={(value) => updateField("x", value)} />
        <NumberInput label="Y" value={draftZone.y} onChange={(value) => updateField("y", value)} />
        <NumberInput label="W" value={draftZone.width} onChange={(value) => updateField("width", value)} />
        <NumberInput label="H" value={draftZone.height} onChange={(value) => updateField("height", value)} />
      </div>
      <button className="button primary full" type="button" onClick={onSave}>
        <Save size={16} />
        Save Zone
      </button>
    </section>
  );
}

function NumberInput({ label, value, onChange }: { label: string; value: number; onChange: (value: string) => void }) {
  return (
    <label>
      {label}
      <input type="number" min="0" max="100" value={Math.round(value * 100)} onChange={(event) => onChange(event.target.value)} />
    </label>
  );
}

function EventPanel({
  events,
  onRefresh,
  onReview,
}: {
  events: EventLog[];
  onRefresh: () => Promise<void>;
  onReview: (eventId: number, reviewStatus: EventLog["review_status"]) => Promise<void>;
}) {
  return (
    <section className="panel events-panel">
      <div className="section-heading compact">
        <div>
          <p className="eyebrow">Logs</p>
          <h2>Events</h2>
        </div>
        <button className="icon-button" type="button" onClick={onRefresh} aria-label="Refresh events">
          <RefreshCw size={17} />
        </button>
      </div>
      <div className="event-list">
        {events.length === 0 ? <div className="empty">No events yet</div> : null}
        {events.map((event) => (
          <article className="event-row" key={event.id}>
            <div className={`event-icon status-${event.status}`}>
              {event.status === "alert" ? <AlertTriangle size={18} /> : <CheckCircle2 size={18} />}
            </div>
            <div className="event-content">
              <div className="event-title">
                <strong>{event.event_type.replaceAll("_", " ")}</strong>
                <time>{formatDate(event.created_at)}</time>
              </div>
              <div className={`review-badge review-${event.review_status}`}>{event.review_status.replaceAll("_", " ")}</div>
              <p>{event.message}</p>
              {event.snapshot_url ? <img src={snapshotUrl(event.snapshot_url) ?? undefined} alt={`Event ${event.id} snapshot`} /> : null}
              {event.event_type === "absence_alert" ? (
                <div className="review-controls">
                  <button type="button" onClick={() => onReview(event.id, "confirmed")}>
                    <FileCheck2 size={15} />
                    Confirm
                  </button>
                  <button type="button" onClick={() => onReview(event.id, "false_alarm")}>
                    <AlertTriangle size={15} />
                    False alarm
                  </button>
                  <button type="button" onClick={() => onReview(event.id, "ignored")}>
                    Ignore
                  </button>
                </div>
              ) : null}
            </div>
          </article>
        ))}
      </div>
    </section>
  );
}

function zoneStyle(zone: Zone) {
  return {
    left: `${zone.x * 100}%`,
    top: `${zone.y * 100}%`,
    width: `${zone.width * 100}%`,
    height: `${zone.height * 100}%`,
  };
}

function clamp(value: number) {
  if (Number.isNaN(value)) {
    return 0;
  }
  return Math.max(0, Math.min(1, value));
}

function statusLabel(status?: string) {
  if (status === "ok") {
    return "OK";
  }
  if (status === "absence_pending") {
    return "Pending";
  }
  if (status === "alert") {
    return "Alert";
  }
  if (status === "camera_unavailable") {
    return "Camera unavailable";
  }
  if (status === "outside_schedule") {
    return "Outside schedule";
  }
  return "Starting";
}

function formatDuration(seconds?: number | null) {
  if (seconds === null || seconds === undefined) {
    return "0s";
  }
  if (seconds < 60) {
    return `${Math.round(seconds)}s`;
  }
  return `${Math.floor(seconds / 60)}m ${Math.round(seconds % 60)}s`;
}

function formatDate(value: string) {
  return new Intl.DateTimeFormat(undefined, {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    month: "short",
    day: "numeric",
  }).format(new Date(value));
}

export default App;
