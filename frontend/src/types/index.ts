export type RoleName = "SUPER_ADMIN" | "ADMINISTRATOR" | "OPERATOR" | "RESPONDER";

export interface User {
  id: number;
  username: string;
  email: string;
  full_name: string;
  role: { id: number; name: RoleName; description: string };
  assigned_location_id: number | null;
  is_active: boolean;
  last_login_at: string | null;
  created_at: string;
}

export interface Location {
  id: number;
  name: string;
  category: string;
  address_summary: string;
  total_capacity: number;
  is_active: boolean;
  created_at: string;
}

export interface Camera {
  id: number;
  camera_code: string;
  name: string;
  location_id: number;
  source_type: "WEBCAM" | "IP_CAMERA" | "RTSP" | "VIDEO_FILE";
  source_uri: string;
  status: "ONLINE" | "OFFLINE" | "CONNECTING" | "ERROR" | "STOPPED";
  is_monitoring: boolean;
  fps_target: number;
  confidence_threshold: number;
  entry_line_json: {
    x1: number;
    y1: number;
    x2: number;
    y2: number;
    entry_direction: string;
  };
  last_frame_at: string | null;
  last_error: string | null;
  uptime_seconds: number;
}

export interface MonitoringZone {
  id: number;
  zone_code: string;
  name: string;
  location_id: number;
  camera_id: number | null;
  area_sqm: number;
  max_capacity: number;
  current_occupancy: number;
  current_density: number;
  risk_level: "NORMAL" | "MODERATE" | "HIGH" | "CRITICAL";
  polygon_json: number[][];
  density_warning_threshold: number;
  density_high_threshold: number;
  density_critical_threshold: number;
  is_active: boolean;
  updated_at: string;
}

export interface CameraTelemetry {
  camera_id: number;
  camera_code: string;
  camera_name: string;
  status: string;
  people_detected: number;
  entries_today: number;
  exits_today: number;
  current_occupancy: number;
  max_capacity: number;
  occupancy_pct: number;
  peak_occupancy_today: number;
  crowd_density_psm: number;
  avg_flow_speed: number;
  dominant_direction_deg: number;
  surge_index: number;
  compression_index: number;
  unusual_movement: boolean;
  fall_candidates: {
    track_id: number;
    aspect_ratio: number;
    immobility_seconds: number;
    pose_angle_deg: number | null;
    confidence: number;
    reason: string;
  }[];
  risk_score: number;
  risk_level: "NORMAL" | "MODERATE" | "HIGH" | "CRITICAL";
  risk_reason: string;
  recommended_response: string;
  requires_human_verification: boolean;
  heatmap_grid?: number[][];
  zones: {
    zone_id: number;
    zone_code: string;
    name: string;
    occupancy: number;
    max_capacity: number;
    occupancy_pct: number;
    density_psm: number;
    risk_score: number;
    risk_level: string;
    blocked_exit: boolean;
    fall_detected: boolean;
  }[];
  last_updated: string;
}

export interface EmergencyAlert {
  id: number;
  alert_code: string;
  alert_type: string;
  severity: "INFO" | "WARNING" | "HIGH" | "CRITICAL";
  camera_id: number | null;
  camera_code: string;
  camera_name: string;
  location_id: number | null;
  location_name: string;
  zone_id: number | null;
  zone_name: string;
  people_detected: number;
  risk_score: number;
  title: string;
  description: string;
  recommended_action: string;
  status: "ACTIVE" | "ACKNOWLEDGED" | "INVESTIGATING" | "CONFIRMED" | "FALSE_ALARM" | "RESOLVED";
  occurrence_count: number;
  escalation_level: number;
  assigned_team_id: number | null;
  assigned_team_name: string | null;
  snapshot_path: string | null;
  detected_at: string;
  acknowledged_at: string | null;
  resolved_at: string | null;
}

export interface ResponseTeam {
  id: number;
  team_code: string;
  name: string;
  location_id: number;
  contact_phone: string;
  contact_email: string;
  status: string;
  specialty: string;
}

export interface AlertRecipient {
  id: number;
  location_id: number | null;
  name: string;
  role_label: string;
  email: string;
  phone: string;
  whatsapp_number: string;
  min_severity: string;
  notify_email: boolean;
  notify_sms: boolean;
  notify_whatsapp: boolean;
  is_active: boolean;
}

export interface DashboardSummary {
  kpis: {
    total_people_detected: number;
    active_cameras: number;
    total_cameras: number;
    total_monitored_zones: number;
    normal_zones: number;
    warning_zones: number;
    critical_zones: number;
    active_emergencies: number;
    alerts_today: number;
    average_crowd_density: number;
    entries_today: number;
    exits_today: number;
    total_capacity: number;
    occupancy_pct: number;
    connectivity: { online: number; offline: number; stopped: number };
  };
  zone_risk_distribution: { name: string; value: number; color: string }[];
  density_series: {
    time: string;
    people: number;
    density: number;
    occupancy_pct: number;
    risk_score: number;
    speed: number;
  }[];
  emergency_timeline: {
    id: number;
    alert_code: string;
    alert_type: string;
    severity: string;
    title: string;
    status: string;
    location: string;
    camera: string;
    zone: string;
    people_detected: number;
    risk_score: number;
    detected_at: string;
  }[];
  recent_notifications: {
    id: number;
    channel: string;
    recipient: string;
    subject: string;
    status: string;
    error: string | null;
    sent_at: string;
  }[];
  cameras_live: {
    id: number;
    camera_code: string;
    name: string;
    location: string;
    status: string;
    is_monitoring: boolean;
    people_detected: number;
    crowd_density_psm: number;
    risk_level: string;
    last_updated: string | null;
  }[];
}
