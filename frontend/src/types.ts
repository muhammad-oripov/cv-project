export type Zone = {
  id: string;
  camera_id: string;
  name: string;
  x: number;
  y: number;
  width: number;
  height: number;
  updated_at?: string;
};

export type MonitorStatus = {
  camera_id: string;
  status: "starting" | "ok" | "absence_pending" | "alert" | "camera_unavailable" | "outside_schedule";
  message: string;
  person_present: boolean;
  people_count_in_zone: number;
  schedule_active: boolean;
  schedule?: Schedule;
  duration_seconds: number | null;
  updated_at: number | null;
  zone?: Zone;
};

export type EventLog = {
  id: number;
  camera_id: string;
  zone_id: string;
  event_type: string;
  status: string;
  message: string;
  duration_seconds: number | null;
  snapshot_path: string | null;
  snapshot_url: string | null;
  review_status: "unreviewed" | "confirmed" | "false_alarm" | "ignored";
  review_note: string | null;
  reviewed_at: string | null;
  created_at: string;
};

export type NotificationTest = {
  enabled: boolean;
  sent: boolean;
  message: string;
};

export type AdminUser = {
  username: string;
};

export type Schedule = {
  id: string;
  enabled: boolean;
  active_now: boolean;
  timezone: string;
  workdays: number[];
  start_time: string;
  end_time: string;
  break_start: string;
  break_end: string;
  updated_at?: string;
};

export type ReportPeriod = "today" | "week" | "month";

export type AbsenceIncident = {
  alert_id: number;
  recovery_id: number | null;
  started_at: string;
  recovered_at: string | null;
  duration_seconds: number | null;
  review_status: string;
  review_note: string | null;
};

export type AbsenceReport = {
  period_start: string;
  period_end: string;
  incident_count: number;
  completed_incident_count: number;
  total_downtime_seconds: number;
  average_downtime_seconds: number;
  longest_downtime_seconds: number;
  confirmed_alert_count: number;
  false_alarm_count: number;
  unreviewed_alert_count: number;
  incidents: AbsenceIncident[];
};
