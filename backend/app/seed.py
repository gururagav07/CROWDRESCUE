"""Initial database seeding for roles, default superadmin, locations, and settings."""

from __future__ import annotations

import logging
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import (
    AlertRecipient,
    Camera,
    Location,
    MonitoringZone,
    ResponseTeam,
    Role,
    SystemSetting,
    User,
)
from app.security import hash_password

logger = logging.getLogger("crowdrescue.seed")

ROLE_DEFINITIONS = [
    {
        "name": "SUPER_ADMIN",
        "description": "Complete system access: manage admins, locations, cameras, and AI settings.",
        "permissions_json": {"all": True},
    },
    {
        "name": "ADMINISTRATOR",
        "description": "Manage assigned locations, monitoring zones, alerts, and view analytics.",
        "permissions_json": {
            "manage_zones": True,
            "manage_alerts": True,
            "view_analytics": True,
            "manage_cameras": True,
        },
    },
    {
        "name": "OPERATOR",
        "description": "View live cameras, receive emergency alerts, acknowledge incidents, update status.",
        "permissions_json": {
            "view_cameras": True,
            "acknowledge_alerts": True,
            "update_incidents": True,
        },
    },
    {
        "name": "RESPONDER",
        "description": "View assigned emergencies, update response status, submit incident reports.",
        "permissions_json": {
            "view_assigned_emergencies": True,
            "update_response_status": True,
            "submit_reports": True,
        },
    },
]

DEFAULT_SETTINGS = [
    ("ai_confidence_threshold", {"value": 0.40}, "AI", False, "YOLO11 person detection confidence threshold (0.1 - 0.95)"),
    ("fall_aspect_ratio_threshold", {"value": 1.25}, "AI", False, "Width/Height ratio threshold indicating horizontal posture"),
    ("fall_immobility_seconds", {"value": 3.0}, "AI", False, "Minimum seconds of horizontal immobility before flagging possible fall"),
    ("density_warning_psm", {"value": 1.5}, "THRESHOLDS", False, "People per square meter threshold for MODERATE/WARNING risk"),
    ("density_high_psm", {"value": 2.5}, "THRESHOLDS", False, "People per square meter threshold for HIGH risk"),
    ("density_critical_psm", {"value": 4.0}, "THRESHOLDS", False, "People per square meter threshold for CRITICAL risk"),
    ("occupancy_warning_pct", {"value": 70.0}, "THRESHOLDS", False, "Occupancy % threshold for warning alert"),
    ("occupancy_critical_pct", {"value": 90.0}, "THRESHOLDS", False, "Occupancy % threshold for critical alert"),
    ("surge_speed_threshold", {"value": 6.5}, "THRESHOLDS", False, "Optical flow surge magnitude threshold"),
    ("alert_cooldown_seconds", {"value": 60}, "NOTIFICATIONS", False, "Minimum seconds between repeated notifications for the same alert key"),
    ("alert_escalation_seconds", {"value": 300}, "NOTIFICATIONS", False, "Seconds before unacknowledged HIGH/CRITICAL alert escalates"),
    ("monitoring_schedule", {"enabled": False, "start_hour": 6, "end_hour": 23}, "SYSTEM", False, "Scheduled monitoring window (24h)"),
    ("browser_push_enabled", {"value": True}, "NOTIFICATIONS", False, "Enable browser push notifications for alerts"),
]


def seed_database(db: Session) -> None:
    """Populate initial roles, admin account, starter locations/cameras/zones, and settings."""
    settings = get_settings()

    # 1. Roles
    role_map: dict[str, Role] = {}
    for role_def in ROLE_DEFINITIONS:
        role = db.query(Role).filter(Role.name == role_def["name"]).first()
        if not role:
            role = Role(**role_def)
            db.add(role)
            db.flush()
        role_map[role.name] = role

    # 2. Locations (only create starter infrastructure if none exists)
    if db.query(Location).count() == 0:
        loc_railway = Location(
            name="Central Railway Station",
            category="Railway Station",
            address_summary="Concourse & Platforms 1-4, Sector 1",
            total_capacity=600,
        )
        loc_mall = Location(
            name="Metro Square Shopping Mall",
            category="Shopping Mall",
            address_summary="Atrium & West Food Court, Downtown",
            total_capacity=450,
        )
        db.add_all([loc_railway, loc_mall])
        db.flush()

        # Starter Camera 0 (local USB webcam) - STOPPED until user starts monitoring
        cam01 = Camera(
            camera_code="CAM_01",
            name="Main Concourse Webcam",
            location_id=loc_railway.id,
            source_type="WEBCAM",
            source_uri="0",
            status="STOPPED",
            is_monitoring=False,
            fps_target=15.0,
            confidence_threshold=settings.AI_CONFIDENCE_THRESHOLD,
            entry_line_json={"x1": 0.10, "y1": 0.55, "x2": 0.90, "y2": 0.55, "entry_direction": "DOWN"},
        )
        db.add(cam01)
        db.flush()

        # Starter Monitoring Zones (real values remain 0 until camera runs)
        zones = [
            MonitoringZone(
                zone_code="ZONE_A",
                name="Zone A - Main Entrance",
                location_id=loc_railway.id,
                camera_id=cam01.id,
                area_sqm=80.0,
                max_capacity=200,
                current_occupancy=0,
                current_density=0.0,
                risk_level="NORMAL",
                polygon_json=[[0.05, 0.08], [0.95, 0.08], [0.95, 0.54], [0.05, 0.54]],
            ),
            MonitoringZone(
                zone_code="ZONE_B",
                name="Zone B - Platform Waiting Area",
                location_id=loc_railway.id,
                camera_id=cam01.id,
                area_sqm=100.0,
                max_capacity=250,
                current_occupancy=0,
                current_density=0.0,
                risk_level="NORMAL",
                polygon_json=[[0.05, 0.55], [0.95, 0.55], [0.95, 0.95], [0.05, 0.95]],
            ),
            MonitoringZone(
                zone_code="ZONE_C",
                name="Zone C - Atrium Exit Gate",
                location_id=loc_mall.id,
                camera_id=None,
                area_sqm=60.0,
                max_capacity=150,
                current_occupancy=0,
                current_density=0.0,
                risk_level="NORMAL",
                polygon_json=[[0.10, 0.10], [0.90, 0.10], [0.90, 0.90], [0.10, 0.90]],
            ),
        ]
        db.add_all(zones)

        # Starter Response Teams
        teams = [
            ResponseTeam(
                team_code="TEAM_ALPHA",
                name="Alpha Quick Response Unit",
                location_id=loc_railway.id,
                contact_phone="+10000000001",
                contact_email="alpha@crowdrescue.local",
                status="AVAILABLE",
                specialty="Crowd De-escalation & Medical First Aid",
            ),
            ResponseTeam(
                team_code="TEAM_BRAVO",
                name="Bravo Mall Security",
                location_id=loc_mall.id,
                contact_phone="+10000000002",
                contact_email="bravo@crowdrescue.local",
                status="AVAILABLE",
                specialty="Evacuation & Passageway Clearance",
            ),
        ]
        db.add_all(teams)

        # Starter Alert Recipient
        db.add(
            AlertRecipient(
                location_id=loc_railway.id,
                name="Station Control Duty Officer",
                role_label="Control Room Lead",
                email=settings.SEED_ADMIN_EMAIL,
                phone="",
                min_severity="HIGH",
                notify_email=True,
                notify_sms=False,
                notify_whatsapp=False,
                is_active=True,
            )
        )

    # 3. Default Users
    if db.query(User).filter(User.username == settings.SEED_ADMIN_USERNAME).first() is None:
        db.add(
            User(
                username=settings.SEED_ADMIN_USERNAME,
                email=settings.SEED_ADMIN_EMAIL,
                full_name="System Super Administrator",
                password_hash=hash_password(settings.SEED_ADMIN_PASSWORD),
                role_id=role_map["SUPER_ADMIN"].id,
                is_active=True,
            )
        )
    if db.query(User).filter(User.username == "operator1").first() is None:
        first_loc = db.query(Location).first()
        db.add(
            User(
                username="operator1",
                email="operator1@crowdrescue.local",
                full_name="Control Room Operator",
                password_hash=hash_password("Operator@2026!"),
                role_id=role_map["OPERATOR"].id,
                assigned_location_id=first_loc.id if first_loc else None,
                is_active=True,
            )
        )
    if db.query(User).filter(User.username == "responder1").first() is None:
        first_loc = db.query(Location).first()
        db.add(
            User(
                username="responder1",
                email="responder1@crowdrescue.local",
                full_name="Field Emergency Responder",
                password_hash=hash_password("Responder@2026!"),
                role_id=role_map["RESPONDER"].id,
                assigned_location_id=first_loc.id if first_loc else None,
                is_active=True,
            )
        )

    # 4. System Settings
    for key, val, cat, is_secret, desc in DEFAULT_SETTINGS:
        if db.query(SystemSetting).filter(SystemSetting.key == key).first() is None:
            db.add(
                SystemSetting(
                    key=key,
                    value_json=val,
                    category=cat,
                    is_secret=is_secret,
                    description=desc,
                )
            )

    db.commit()
    logger.info("Database seed verification complete.")
