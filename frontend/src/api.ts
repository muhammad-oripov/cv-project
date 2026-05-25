import type { AbsenceReport, AdminUser, EventLog, MonitorStatus, NotificationTest, ReportPeriod, Schedule, Zone } from "./types";

export const API_BASE = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000";
export const CAMERA_ID = import.meta.env.VITE_CAMERA_ID ?? "default";

export class UnauthorizedError extends Error {
  constructor() {
    super("Not authenticated");
    this.name = "UnauthorizedError";
  }
}

function apiUrl(path: string): string {
  return `${API_BASE}${path}`;
}

export function streamUrl(): string {
  return apiUrl(`/api/stream/${CAMERA_ID}`);
}

export function websocketUrl(): string {
  return apiUrl("/ws/status").replace(/^http/, "ws");
}

export function snapshotUrl(path: string | null): string | null {
  if (!path) {
    return null;
  }
  if (path.startsWith("http")) {
    return path;
  }
  return apiUrl(path);
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(apiUrl(path), {
    credentials: "include",
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
    ...init,
  });

  if (response.status === 401) {
    throw new UnauthorizedError();
  }

  if (!response.ok) {
    throw new Error(await response.text());
  }

  return response.json() as Promise<T>;
}

export function login(username: string, password: string): Promise<AdminUser> {
  return requestJson<AdminUser>("/api/auth/login", {
    method: "POST",
    body: JSON.stringify({ username, password }),
  });
}

export function logout(): Promise<{ ok: boolean }> {
  return requestJson<{ ok: boolean }>("/api/auth/logout", {
    method: "POST",
    body: "{}",
  });
}

export function fetchCurrentUser(): Promise<AdminUser> {
  return requestJson<AdminUser>("/api/auth/me");
}

export function fetchStatus(): Promise<MonitorStatus> {
  return requestJson<MonitorStatus>("/api/status");
}

export function fetchEvents(): Promise<EventLog[]> {
  return requestJson<EventLog[]>("/api/events?limit=100");
}

export function reviewEvent(eventId: number, review_status: EventLog["review_status"], review_note = ""): Promise<EventLog> {
  return requestJson<EventLog>(`/api/events/${eventId}/review`, {
    method: "PATCH",
    body: JSON.stringify({ review_status, review_note }),
  });
}

export function fetchSchedule(): Promise<Schedule> {
  return requestJson<Schedule>("/api/schedule");
}

export function saveSchedule(schedule: Schedule): Promise<Schedule> {
  return requestJson<Schedule>("/api/schedule", {
    method: "PUT",
    body: JSON.stringify(schedule),
  });
}

export function fetchAbsenceReport(period: ReportPeriod): Promise<AbsenceReport> {
  return requestJson<AbsenceReport>(`/api/reports/absence?period=${period}`);
}

export function absenceReportCsvUrl(period: ReportPeriod): string {
  return apiUrl(`/api/reports/absence.csv?period=${period}`);
}

export function saveZone(zone: Zone): Promise<Zone> {
  return requestJson<Zone>("/api/zones", {
    method: "POST",
    body: JSON.stringify(zone),
  });
}

export function testNotification(): Promise<NotificationTest> {
  return requestJson<NotificationTest>("/api/notifications/test", {
    method: "POST",
    body: "{}",
  });
}
