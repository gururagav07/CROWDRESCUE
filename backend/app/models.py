"""Relational database schema for CrowdRescue (15 required tables)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    JSON,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


# 1. Roles
class Role(Base):
    __tablename__ = "roles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    description: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    permissions_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    users = relationship("User", back_populates="role")


# 2. Users (no unnecessary PII: only operational identity & role assignment)
class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    email: Mapped[str] = mapped_column(String(160), unique=True, nullable=False, index=True)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role_id: Mapped[int] = mapped_column(ForeignKey("roles.id", ondelete="RESTRICT"), nullable=False, index=True)
    assigned_location_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("locations.id", ondelete="SET NULL"), nullable=True, index=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    last_login_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    role = relationship("Role", back_populates="users")
    assigned_location = relationship("Location", foreign_keys=[assigned_location_id])


# 3. Locations
class Location(Base):
    __tablename__ = "locations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(64), nullable=False, default="Railway Station")
    address_summary: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    total_capacity: Mapped[int] = mapped_column(Integer, nullable=False, default=500)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    cameras = relationship("Camera", back_populates="location", cascade="all, delete-orphan")
    zones = relationship("MonitoringZone", back_populates="location", cascade="all, delete-orphan")
    recipients = relationship("AlertRecipient", back_populates="location", cascade="all, delete-orphan")
    response_teams = relationship("ResponseTeam", back_populates="location", cascade="all, delete-orphan")


# 4. Cameras
class Camera(Base):
    __tablename__ = "cameras"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    camera_code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    location_id: Mapped[int] = mapped_column(ForeignKey("locations.id", ondelete="CASCADE"), nullable=False, index=True)
    source_type: Mapped[str] = mapped_column(String(32), nullable=False, default="WEBCAM")  # WEBCAM, IP_CAMERA, RTSP, VIDEO_FILE
    source_uri: Mapped[str] = mapped_column(String(512), nullable=False, default="0")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="STOPPED", index=True)  # ONLINE, OFFLINE, CONNECTING, ERROR, STOPPED
    is_monitoring: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    fps_target: Mapped[float] = mapped_column(Float, default=15.0, nullable=False)
    confidence_threshold: Mapped[float] = mapped_column(Float, default=0.40, nullable=False)
    entry_line_json: Mapped[dict] = mapped_column(
        JSON,
        nullable=False,
        default=lambda: {"x1": 0.1, "y1": 0.55, "x2": 0.9, "y2": 0.55, "entry_direction": "DOWN"},
    )
    last_frame_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    uptime_seconds: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    location = relationship("Location", back_populates="cameras")
    zones = relationship("MonitoringZone", back_populates="camera")


# 5. Monitoring_Zones
class MonitoringZone(Base):
    __tablename__ = "monitoring_zones"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    zone_code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    location_id: Mapped[int] = mapped_column(ForeignKey("locations.id", ondelete="CASCADE"), nullable=False, index=True)
    camera_id: Mapped[Optional[int]] = mapped_column(ForeignKey("cameras.id", ondelete="SET NULL"), nullable=True, index=True)
    area_sqm: Mapped[float] = mapped_column(Float, nullable=False, default=100.0)
    max_capacity: Mapped[int] = mapped_column(Integer, nullable=False, default=200)
    current_occupancy: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    current_density: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    risk_level: Mapped[str] = mapped_column(String(24), nullable=False, default="NORMAL", index=True)
    polygon_json: Mapped[list] = mapped_column(
        JSON,
        nullable=False,
        default=lambda: [[0.05, 0.10], [0.95, 0.10], [0.95, 0.95], [0.05, 0.95]],
    )
    density_warning_threshold: Mapped[float] = mapped_column(Float, nullable=False, default=1.5)
    density_high_threshold: Mapped[float] = mapped_column(Float, nullable=False, default=2.5)
    density_critical_threshold: Mapped[float] = mapped_column(Float, nullable=False, default=4.0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    location = relationship("Location", back_populates="zones")
    camera = relationship("Camera", back_populates="zones")


# 6. People_Count_Events
class PeopleCountEvent(Base):
    __tablename__ = "people_count_events"
    __table_args__ = (
        Index("ix_people_count_cam_ts", "camera_id", "timestamp"),
        Index("ix_people_count_zone_ts", "zone_id", "timestamp"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    camera_id: Mapped[int] = mapped_column(ForeignKey("cameras.id", ondelete="CASCADE"), nullable=False)
    zone_id: Mapped[Optional[int]] = mapped_column(ForeignKey("monitoring_zones.id", ondelete="SET NULL"), nullable=True)
    track_id: Mapped[int] = mapped_column(Integer, nullable=False)
    event_type: Mapped[str] = mapped_column(String(16), nullable=False)  # ENTRY, EXIT
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


# 7. Occupancy_History
class OccupancyHistory(Base):
    __tablename__ = "occupancy_history"
    __table_args__ = (
        Index("ix_occ_hist_zone_ts", "zone_id", "timestamp"),
        Index("ix_occ_hist_loc_ts", "location_id", "timestamp"),
        Index("ix_occ_hist_cam_ts", "camera_id", "timestamp"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    location_id: Mapped[int] = mapped_column(ForeignKey("locations.id", ondelete="CASCADE"), nullable=False)
    zone_id: Mapped[Optional[int]] = mapped_column(ForeignKey("monitoring_zones.id", ondelete="SET NULL"), nullable=True)
    camera_id: Mapped[int] = mapped_column(ForeignKey("cameras.id", ondelete="CASCADE"), nullable=False)
    people_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    entries_cumulative: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    exits_cumulative: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    occupancy_pct: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    density_psm: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    avg_speed: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    risk_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    risk_level: Mapped[str] = mapped_column(String(24), nullable=False, default="NORMAL")
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


# 8. Crowd_Risk_Events
class CrowdRiskEvent(Base):
    __tablename__ = "crowd_risk_events"
    __table_args__ = (
        Index("ix_risk_events_loc_ts", "location_id", "detected_at"),
        Index("ix_risk_events_cat_ts", "risk_category", "detected_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    location_id: Mapped[int] = mapped_column(ForeignKey("locations.id", ondelete="CASCADE"), nullable=False)
    zone_id: Mapped[Optional[int]] = mapped_column(ForeignKey("monitoring_zones.id", ondelete="SET NULL"), nullable=True)
    camera_id: Mapped[int] = mapped_column(ForeignKey("cameras.id", ondelete="CASCADE"), nullable=False)
    risk_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    risk_category: Mapped[str] = mapped_column(String(24), nullable=False, default="NORMAL")
    density_psm: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    occupancy_pct: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    avg_flow_speed: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    surge_index: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    compression_index: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    blocked_exit_flag: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    fall_detected_flag: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    indicators_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    reason: Mapped[str] = mapped_column(Text, nullable=False, default="")
    recommended_response: Mapped[str] = mapped_column(Text, nullable=False, default="")
    requires_human_verification: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    verified_by_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    detected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


# 9. Response_Teams
class ResponseTeam(Base):
    __tablename__ = "response_teams"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    team_code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    location_id: Mapped[int] = mapped_column(ForeignKey("locations.id", ondelete="CASCADE"), nullable=False, index=True)
    lead_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    contact_phone: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    contact_email: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="AVAILABLE")  # AVAILABLE, DISPATCHED, ON_SCENE, OFF_DUTY
    specialty: Mapped[str] = mapped_column(String(64), nullable=False, default="Crowd Control & Medical")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    location = relationship("Location", back_populates="response_teams")


# 10. Emergency_Alerts
class EmergencyAlert(Base):
    __tablename__ = "emergency_alerts"
    __table_args__ = (
        Index("ix_alerts_status_sev", "status", "severity"),
        Index("ix_alerts_dedup", "deduplication_key", "detected_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    alert_code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    alert_type: Mapped[str] = mapped_column(String(48), nullable=False, index=True)
    severity: Mapped[str] = mapped_column(String(24), nullable=False, index=True)  # INFO, WARNING, HIGH, CRITICAL
    camera_id: Mapped[Optional[int]] = mapped_column(ForeignKey("cameras.id", ondelete="SET NULL"), nullable=True, index=True)
    location_id: Mapped[Optional[int]] = mapped_column(ForeignKey("locations.id", ondelete="SET NULL"), nullable=True, index=True)
    zone_id: Mapped[Optional[int]] = mapped_column(ForeignKey("monitoring_zones.id", ondelete="SET NULL"), nullable=True, index=True)
    people_detected: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    risk_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    recommended_action: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="ACTIVE", index=True)  # ACTIVE, ACKNOWLEDGED, INVESTIGATING, CONFIRMED, FALSE_ALARM, RESOLVED
    deduplication_key: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    occurrence_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    escalation_level: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    assigned_team_id: Mapped[Optional[int]] = mapped_column(ForeignKey("response_teams.id", ondelete="SET NULL"), nullable=True)
    acknowledged_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    acknowledged_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    resolved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    snapshot_path: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    detected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


# 11. Alert_Recipients
class AlertRecipient(Base):
    __tablename__ = "alert_recipients"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    location_id: Mapped[Optional[int]] = mapped_column(ForeignKey("locations.id", ondelete="CASCADE"), nullable=True, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    role_label: Mapped[str] = mapped_column(String(64), nullable=False, default="Duty Officer")
    email: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    phone: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    whatsapp_number: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    min_severity: Mapped[str] = mapped_column(String(24), nullable=False, default="HIGH")  # INFO, WARNING, HIGH, CRITICAL
    notify_email: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    notify_sms: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    notify_whatsapp: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    location = relationship("Location", back_populates="recipients")


# 12. Incident_Reports
class IncidentReport(Base):
    __tablename__ = "incident_reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    alert_id: Mapped[int] = mapped_column(ForeignKey("emergency_alerts.id", ondelete="CASCADE"), nullable=False, index=True)
    responder_id: Mapped[Optional[int]] = mapped_column(ForeignKey("response_teams.id", ondelete="SET NULL"), nullable=True)
    created_by_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    verification_outcome: Mapped[str] = mapped_column(String(32), nullable=False, default="UNDER_INVESTIGATION")
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    actions_taken: Mapped[str] = mapped_column(Text, nullable=False, default="")
    assistance_notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


# 13. Notifications
class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (
        Index("ix_notifications_alert_chan", "alert_id", "channel"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    alert_id: Mapped[int] = mapped_column(ForeignKey("emergency_alerts.id", ondelete="CASCADE"), nullable=False, index=True)
    recipient_id: Mapped[Optional[int]] = mapped_column(ForeignKey("alert_recipients.id", ondelete="SET NULL"), nullable=True)
    channel: Mapped[str] = mapped_column(String(24), nullable=False)  # DASHBOARD, BROWSER_PUSH, EMAIL, SMS, WHATSAPP
    recipient_target: Mapped[str] = mapped_column(String(160), nullable=False)
    subject: Mapped[str] = mapped_column(String(255), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    delivery_status: Mapped[str] = mapped_column(String(32), nullable=False)  # SENT, DELIVERED, FAILED, NOT_CONFIGURED, DEMO_MODE, COOLDOWN_SKIPPED
    provider_response: Mapped[str] = mapped_column(Text, nullable=False, default="")
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


# 14. System_Settings
class SystemSetting(Base):
    __tablename__ = "system_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    key: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    value_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    category: Mapped[str] = mapped_column(String(48), nullable=False, default="GENERAL", index=True)
    is_secret: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    description: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    updated_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


# 15. Audit_Logs
class AuditLog(Base):
    __tablename__ = "audit_logs"
    __table_args__ = (
        Index("ix_audit_user_ts", "user_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    username: Mapped[str] = mapped_column(String(64), nullable=False, default="system")
    action: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    resource_type: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    resource_id: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    details_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    ip_address: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
