"""Pydantic v2 request and response schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field


# --- Auth & Users ---
class LoginRequest(BaseModel):
    username: str
    password: str


class RoleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    description: str


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    username: str
    email: str
    full_name: str
    role: RoleOut
    assigned_location_id: Optional[int] = None
    is_active: bool
    last_login_at: Optional[datetime] = None
    created_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=64)
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=8, max_length=128)
    role_name: str
    assigned_location_id: Optional[int] = None


class UserUpdate(BaseModel):
    email: Optional[EmailStr] = None
    full_name: Optional[str] = None
    role_name: Optional[str] = None
    assigned_location_id: Optional[int] = None
    is_active: Optional[bool] = None
    password: Optional[str] = Field(default=None, min_length=8)


# --- Locations ---
class LocationCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    category: str = "Railway Station"
    address_summary: str = ""
    total_capacity: int = Field(default=500, ge=1)


class LocationUpdate(BaseModel):
    name: Optional[str] = None
    category: Optional[str] = None
    address_summary: Optional[str] = None
    total_capacity: Optional[int] = Field(default=None, ge=1)
    is_active: Optional[bool] = None


class LocationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    category: str
    address_summary: str
    total_capacity: int
    is_active: bool
    created_at: datetime


# --- Cameras ---
class EntryLineConfig(BaseModel):
    x1: float = Field(ge=0.0, le=1.0)
    y1: float = Field(ge=0.0, le=1.0)
    x2: float = Field(ge=0.0, le=1.0)
    y2: float = Field(ge=0.0, le=1.0)
    entry_direction: str = "DOWN"  # DOWN, UP, LEFT, RIGHT


class CameraCreate(BaseModel):
    camera_code: str = Field(min_length=2, max_length=32)
    name: str = Field(min_length=2, max_length=120)
    location_id: int
    source_type: str = "WEBCAM"  # WEBCAM, IP_CAMERA, RTSP, VIDEO_FILE
    source_uri: str = "0"
    fps_target: float = Field(default=15.0, ge=1.0, le=60.0)
    confidence_threshold: float = Field(default=0.40, ge=0.10, le=0.95)
    entry_line_json: Optional[Dict[str, Any]] = None


class CameraUpdate(BaseModel):
    name: Optional[str] = None
    location_id: Optional[int] = None
    source_type: Optional[str] = None
    source_uri: Optional[str] = None
    fps_target: Optional[float] = Field(default=None, ge=1.0, le=60.0)
    confidence_threshold: Optional[float] = Field(default=None, ge=0.10, le=0.95)
    entry_line_json: Optional[Dict[str, Any]] = None


class CameraOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    camera_code: str
    name: str
    location_id: int
    source_type: str
    source_uri: str
    status: str
    is_monitoring: bool
    fps_target: float
    confidence_threshold: float
    entry_line_json: Dict[str, Any]
    last_frame_at: Optional[datetime] = None
    last_error: Optional[str] = None
    uptime_seconds: float
    created_at: datetime
    updated_at: datetime


# --- Monitoring Zones ---
class ZoneCreate(BaseModel):
    zone_code: str = Field(min_length=2, max_length=32)
    name: str = Field(min_length=2, max_length=120)
    location_id: int
    camera_id: Optional[int] = None
    area_sqm: float = Field(default=100.0, gt=0.0)
    max_capacity: int = Field(default=200, ge=1)
    polygon_json: List[List[float]] = Field(default_factory=lambda: [[0.05, 0.1], [0.95, 0.1], [0.95, 0.95], [0.05, 0.95]])
    density_warning_threshold: float = Field(default=1.5, gt=0.0)
    density_high_threshold: float = Field(default=2.5, gt=0.0)
    density_critical_threshold: float = Field(default=4.0, gt=0.0)


class ZoneUpdate(BaseModel):
    name: Optional[str] = None
    location_id: Optional[int] = None
    camera_id: Optional[int] = None
    area_sqm: Optional[float] = Field(default=None, gt=0.0)
    max_capacity: Optional[int] = Field(default=None, ge=1)
    polygon_json: Optional[List[List[float]]] = None
    density_warning_threshold: Optional[float] = Field(default=None, gt=0.0)
    density_high_threshold: Optional[float] = Field(default=None, gt=0.0)
    density_critical_threshold: Optional[float] = Field(default=None, gt=0.0)
    is_active: Optional[bool] = None


class ZoneOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    zone_code: str
    name: str
    location_id: int
    camera_id: Optional[int] = None
    area_sqm: float
    max_capacity: int
    current_occupancy: int
    current_density: float
    risk_level: str
    polygon_json: List[List[float]]
    density_warning_threshold: float
    density_high_threshold: float
    density_critical_threshold: float
    is_active: bool
    updated_at: datetime


# --- Emergency Alerts & Incidents ---
class AlertActionRequest(BaseModel):
    status: str  # ACKNOWLEDGED, INVESTIGATING, CONFIRMED, FALSE_ALARM, RESOLVED
    assigned_team_id: Optional[int] = None
    notes: Optional[str] = None


class IncidentReportCreate(BaseModel):
    alert_id: int
    responder_id: Optional[int] = None
    verification_outcome: str = "UNDER_INVESTIGATION"
    summary: str = Field(min_length=3)
    actions_taken: str = ""
    assistance_notes: str = ""


class AlertRecipientCreate(BaseModel):
    location_id: Optional[int] = None
    name: str
    role_label: str = "Duty Officer"
    email: str = ""
    phone: str = ""
    whatsapp_number: str = ""
    min_severity: str = "HIGH"
    notify_email: bool = True
    notify_sms: bool = False
    notify_whatsapp: bool = False


class ResponseTeamCreate(BaseModel):
    team_code: str
    name: str
    location_id: int
    lead_user_id: Optional[int] = None
    contact_phone: str = ""
    contact_email: str = ""
    specialty: str = "Crowd Control & Medical"


class SystemSettingUpdate(BaseModel):
    value_json: Dict[str, Any]
