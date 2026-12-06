"""Multi-channel notification delivery (Dashboard, Browser Push, SMTP Email, Twilio SMS, WhatsApp)."""

from __future__ import annotations

import logging
import smtplib
from email.message import EmailMessage
from typing import Any, Dict, List, Optional

import httpx
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import AlertRecipient, Camera, EmergencyAlert, Location, MonitoringZone, Notification, SystemSetting

logger = logging.getLogger("crowdrescue.notifications")

SEVERITY_RANK = {"INFO": 1, "WARNING": 2, "HIGH": 3, "CRITICAL": 4}


def _get_runtime_comm_config(db: Session) -> Dict[str, Any]:
    """Merge .env settings with SystemSetting overrides stored in DB."""
    settings = get_settings()
    cfg: Dict[str, Any] = {
        "smtp_host": settings.SMTP_HOST,
        "smtp_port": settings.SMTP_PORT,
        "smtp_username": settings.SMTP_USERNAME,
        "smtp_password": settings.SMTP_PASSWORD,
        "smtp_from_email": settings.SMTP_FROM_EMAIL,
        "smtp_from_name": settings.SMTP_FROM_NAME,
        "smtp_use_tls": settings.SMTP_USE_TLS,
        "twilio_account_sid": settings.TWILIO_ACCOUNT_SID,
        "twilio_auth_token": settings.TWILIO_AUTH_TOKEN,
        "twilio_from_number": settings.TWILIO_FROM_NUMBER,
        "whatsapp_api_token": settings.WHATSAPP_API_TOKEN,
        "whatsapp_phone_number_id": settings.WHATSAPP_PHONE_NUMBER_ID,
        "whatsapp_api_version": settings.WHATSAPP_API_VERSION,
        "browser_push_enabled": True,
    }
    rows = db.query(SystemSetting).filter(SystemSetting.key.in_([
        "smtp_config", "sms_config", "whatsapp_config", "browser_push_enabled"
    ])).all()
    for row in rows:
        val = row.value_json or {}
        if row.key == "smtp_config":
            for k in ("smtp_host", "smtp_port", "smtp_username", "smtp_password", "smtp_from_email", "smtp_from_name", "smtp_use_tls"):
                if val.get(k) not in (None, ""):
                    cfg[k] = val[k]
        elif row.key == "sms_config":
            for k in ("twilio_account_sid", "twilio_auth_token", "twilio_from_number"):
                if val.get(k) not in (None, ""):
                    cfg[k] = val[k]
        elif row.key == "whatsapp_config":
            for k in ("whatsapp_api_token", "whatsapp_phone_number_id", "whatsapp_api_version"):
                if val.get(k) not in (None, ""):
                    cfg[k] = val[k]
        elif row.key == "browser_push_enabled":
            cfg["browser_push_enabled"] = bool(val.get("value", True))
    return cfg


def format_alert_message(
    alert: EmergencyAlert,
    location_name: str,
    camera_code: str,
    zone_name: str,
) -> tuple[str, str]:
    """Build standard CrowdRescue emergency alert subject and body."""
    subject = f"CROWDRESCUE – {alert.severity} EMERGENCY ALERT"
    time_str = alert.detected_at.astimezone().strftime("%I:%M %p (%Y-%m-%d)")
    body = (
        f"Location: {location_name}\n"
        f"Camera: {camera_code}\n"
        f"Zone: {zone_name}\n"
        f"People detected: {alert.people_detected}\n"
        f"Risk level: {alert.severity}\n"
        f"Time: {time_str}\n\n"
        f"Reason:\n{alert.description}\n\n"
        f"Recommended action:\n{alert.recommended_action}\n"
    )
    return subject, body


def send_smtp_email(cfg: Dict[str, Any], to_email: str, subject: str, body: str) -> tuple[str, str, Optional[str]]:
    """Actually transmit an email over SMTP. Never claims SENT unless SMTP accepts."""
    host = str(cfg.get("smtp_host") or "").strip()
    from_email = str(cfg.get("smtp_from_email") or "").strip()
    if not host or not from_email:
        return "NOT_CONFIGURED", "", "SMTP host or sender address is not configured"

    port = int(cfg.get("smtp_port") or 587)
    username = str(cfg.get("smtp_username") or "").strip()
    password = str(cfg.get("smtp_password") or "")
    from_name = str(cfg.get("smtp_from_name") or "CrowdRescue Emergency Ops")
    use_tls = bool(cfg.get("smtp_use_tls", True))

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = f"{from_name} <{from_email}>"
    msg["To"] = to_email
    msg.set_content(body)

    try:
        with smtplib.SMTP(host, port, timeout=12) as server:
            server.ehlo()
            if use_tls:
                try:
                    server.starttls()
                    server.ehlo()
                except smtplib.SMTPNotSupportedError:
                    pass
            if username and password:
                server.login(username, password)
            refused = server.send_message(msg)
        if refused:
            return "FAILED", str(refused), f"SMTP refused recipient(s): {refused}"
        return "DELIVERED", f"Accepted by SMTP {host}:{port}", None
    except Exception as exc:
        logger.error("SMTP delivery failed to %s: %s", to_email, exc)
        return "FAILED", "", str(exc)


def send_twilio_sms(cfg: Dict[str, Any], to_phone: str, body: str) -> tuple[str, str, Optional[str]]:
    """Send SMS via Twilio REST API. Reports NOT_CONFIGURED if credentials missing."""
    sid = str(cfg.get("twilio_account_sid") or "").strip()
    token = str(cfg.get("twilio_auth_token") or "").strip()
    from_num = str(cfg.get("twilio_from_number") or "").strip()
    if not sid or not token or not from_num:
        return "NOT_CONFIGURED", "", "Twilio SMS credentials are not configured"

    url = f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json"
    try:
        with httpx.Client(timeout=12.0) as client:
            resp = client.post(
                url,
                auth=(sid, token),
                data={"From": from_num, "To": to_phone, "Body": body[:1500]},
            )
        if resp.status_code in (200, 201):
            data = resp.json()
            return "SENT", f"Twilio SID: {data.get('sid', 'unknown')}", None
        return "FAILED", resp.text[:300], f"Twilio HTTP {resp.status_code}"
    except Exception as exc:
        logger.error("Twilio SMS failed to %s: %s", to_phone, exc)
        return "FAILED", "", str(exc)


def send_whatsapp_message(cfg: Dict[str, Any], to_number: str, body: str) -> tuple[str, str, Optional[str]]:
    """Optional WhatsApp Business Cloud API delivery."""
    token = str(cfg.get("whatsapp_api_token") or "").strip()
    phone_id = str(cfg.get("whatsapp_phone_number_id") or "").strip()
    version = str(cfg.get("whatsapp_api_version") or "v20.0").strip()
    if not token or not phone_id:
        return "NOT_CONFIGURED", "", "WhatsApp Business API credentials are not configured"

    url = f"https://graph.facebook.com/{version}/{phone_id}/messages"
    try:
        with httpx.Client(timeout=12.0) as client:
            resp = client.post(
                url,
                headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
                json={
                    "messaging_product": "whatsapp",
                    "to": to_number.lstrip("+"),
                    "type": "text",
                    "text": {"body": body[:3500]},
                },
            )
        if resp.status_code in (200, 201):
            return "SENT", resp.text[:300], None
        return "FAILED", resp.text[:300], f"WhatsApp HTTP {resp.status_code}"
    except Exception as exc:
        logger.error("WhatsApp send failed to %s: %s", to_number, exc)
        return "FAILED", "", str(exc)


def dispatch_alert_notifications(
    db: Session,
    alert: EmergencyAlert,
    ws_broadcaster: Optional[Any] = None,
) -> List[Notification]:
    """Dispatch notifications across Dashboard, Browser Push, Email, SMS, and WhatsApp."""
    loc = db.query(Location).filter(Location.id == alert.location_id).first() if alert.location_id else None
    cam = db.query(Camera).filter(Camera.id == alert.camera_id).first() if alert.camera_id else None
    zone = db.query(MonitoringZone).filter(MonitoringZone.id == alert.zone_id).first() if alert.zone_id else None

    loc_name = loc.name if loc else "Unassigned Location"
    cam_code = cam.camera_code if cam else "SYSTEM"
    zone_name = zone.name if zone else "General Area"

    subject, body = format_alert_message(alert, loc_name, cam_code, zone_name)
    cfg = _get_runtime_comm_config(db)
    created_notifications: List[Notification] = []

    # 1. Dashboard Notification (always persisted)
    dash_notif = Notification(
        alert_id=alert.id,
        channel="DASHBOARD",
        recipient_target="Control Room Dashboard",
        subject=subject,
        body=body,
        delivery_status="DELIVERED",
        provider_response="Persisted to dashboard alert stream",
    )
    db.add(dash_notif)
    created_notifications.append(dash_notif)

    # 2. Browser Push Notification (via WebSocket event)
    if cfg.get("browser_push_enabled", True):
        push_notif = Notification(
            alert_id=alert.id,
            channel="BROWSER_PUSH",
            recipient_target="Connected Operators",
            subject=subject,
            body=body,
            delivery_status="SENT" if ws_broadcaster else "NOT_CONFIGURED",
            provider_response="WebSocket push queued" if ws_broadcaster else "No active WebSocket broadcaster",
        )
        db.add(push_notif)
        created_notifications.append(push_notif)

    # 3. External Recipients (Email / SMS / WhatsApp)
    alert_rank = SEVERITY_RANK.get(alert.severity, 1)
    recipients_q = db.query(AlertRecipient).filter(AlertRecipient.is_active.is_(True))
    if alert.location_id:
        recipients_q = recipients_q.filter(
            (AlertRecipient.location_id == alert.location_id) | (AlertRecipient.location_id.is_(None))
        )
    recipients = recipients_q.all()

    for rec in recipients:
        min_rank = SEVERITY_RANK.get(rec.min_severity, 3)
        if alert_rank < min_rank:
            continue

        if rec.notify_email and rec.email:
            st, resp_txt, err = send_smtp_email(cfg, rec.email, subject, body)
            n = Notification(
                alert_id=alert.id,
                recipient_id=rec.id,
                channel="EMAIL",
                recipient_target=rec.email,
                subject=subject,
                body=body,
                delivery_status=st,
                provider_response=resp_txt,
                error_message=err,
            )
            db.add(n)
            created_notifications.append(n)

        if rec.notify_sms and rec.phone:
            sms_body = f"[{alert.severity}] {loc_name} / {zone_name} ({cam_code}): {alert.title}. People={alert.people_detected}. {alert.recommended_action}"
            st, resp_txt, err = send_twilio_sms(cfg, rec.phone, sms_body)
            n = Notification(
                alert_id=alert.id,
                recipient_id=rec.id,
                channel="SMS",
                recipient_target=rec.phone,
                subject=subject,
                body=sms_body,
                delivery_status=st,
                provider_response=resp_txt,
                error_message=err,
            )
            db.add(n)
            created_notifications.append(n)

        if rec.notify_whatsapp and rec.whatsapp_number:
            st, resp_txt, err = send_whatsapp_message(cfg, rec.whatsapp_number, f"{subject}\n\n{body}")
            n = Notification(
                alert_id=alert.id,
                recipient_id=rec.id,
                channel="WHATSAPP",
                recipient_target=rec.whatsapp_number,
                subject=subject,
                body=body,
                delivery_status=st,
                provider_response=resp_txt,
                error_message=err,
            )
            db.add(n)
            created_notifications.append(n)

    db.flush()

    if ws_broadcaster is not None:
        ws_broadcaster.publish_event_threadsafe({
            "type": "emergency_alert",
            "alert": {
                "id": alert.id,
                "alert_code": alert.alert_code,
                "alert_type": alert.alert_type,
                "severity": alert.severity,
                "title": alert.title,
                "description": alert.description,
                "recommended_action": alert.recommended_action,
                "location_name": loc_name,
                "camera_code": cam_code,
                "zone_name": zone_name,
                "people_detected": alert.people_detected,
                "risk_score": alert.risk_score,
                "status": alert.status,
                "detected_at": alert.detected_at.isoformat(),
            },
        })

    return created_notifications


def get_channel_status_summary(db: Session) -> Dict[str, Any]:
    """Return accurate configuration status for notification providers."""
    cfg = _get_runtime_comm_config(db)
    smtp_ok = bool(cfg.get("smtp_host") and cfg.get("smtp_from_email"))
    sms_ok = bool(cfg.get("twilio_account_sid") and cfg.get("twilio_auth_token") and cfg.get("twilio_from_number"))
    wa_ok = bool(cfg.get("whatsapp_api_token") and cfg.get("whatsapp_phone_number_id"))
    return {
        "dashboard": {"configured": True, "status": "ACTIVE"},
        "browser_push": {
            "configured": bool(cfg.get("browser_push_enabled", True)),
            "status": "ACTIVE" if cfg.get("browser_push_enabled", True) else "DISABLED",
        },
        "email_smtp": {
            "configured": smtp_ok,
            "status": "CONFIGURED" if smtp_ok else "NOT CONFIGURED",
            "host": cfg.get("smtp_host") or "",
            "port": cfg.get("smtp_port") or 587,
            "from_email": cfg.get("smtp_from_email") or "",
        },
        "sms_twilio": {
            "configured": sms_ok,
            "status": "CONFIGURED" if sms_ok else "NOT CONFIGURED",
            "from_number": cfg.get("twilio_from_number") or "",
        },
        "whatsapp_business": {
            "configured": wa_ok,
            "status": "CONFIGURED" if wa_ok else "NOT CONFIGURED",
        },
    }
