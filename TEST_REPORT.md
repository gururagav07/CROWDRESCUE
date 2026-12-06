# CrowdRescue – Verification & Test Report

**Test Date:** 2026-12-06  
**Environment:** Windows 11, Python 3.10 (`C:\Users\Asus\anaconda3\envs\crowdrescue`), PyTorch 2.5.1+cu121 (CUDA enabled), Ultralytics 8.4.227, OpenCV 5.1.0, Node.js v22.14.0, Vite 6.4.6.

---

## 1. Summary of Verified Working Features

| Component / Feature | Verification Method | Result | Observed Evidence |
|---|---|---|---|
| **Backend Server (FastAPI)** | `uvicorn app.main:app --host 127.0.0.1 --port 8000` + `GET /api/health` | **PASS** | HTTP 200 `{"status": "ok", "service": "CrowdRescue", "active_workers": 0}` |
| **Frontend Server & Build** | `tsc -b && vite build` + `GET http://127.0.0.1:5173` | **PASS** | Production bundle built (`dist/index.html`, JS/CSS); Vite dev server returned HTTP 200 |
| **Database Schema (15 Tables)** | SQLAlchemy `Base.metadata.create_all` & `seed_database` | **PASS** | All 15 tables created and seeded in SQLite (`backend/crowdrescue.db`): `alert_recipients`, `audit_logs`, `cameras`, `crowd_risk_events`, `emergency_alerts`, `incident_reports`, `locations`, `monitoring_zones`, `notifications`, `occupancy_history`, `people_count_events`, `response_teams`, `roles`, `system_settings`, `users` |
| **Authentication & RBAC** | `POST /api/auth/login` (`superadmin`) | **PASS** | Validated bcrypt password hash and issued JWT bearer token |
| **USB Webcam Discovery & Live AI** | `GET /api/cameras/discover/webcams`, `POST /api/cameras/1/start`, `GET /api/cameras/1/frame`, `GET /api/cameras/1/telemetry` | **PASS** | Detected `USB Webcam #0 (640x480)`; `CAM_01` reached `ONLINE`; YOLO11 detected `1` person live; JPEG frame (`31,901` bytes) served |
| **Multi-Person YOLO11 + Threshold Alert + DB Persistence** | Bundled `bus.jpg` video stream (`CAM_VERIFY`) + calibrated zone (`ZONE_VERIFY`) | **PASS** | YOLO11 + ByteTrack detected `4` people; Dashboard KPI updated (`total_people_detected=3+`); `CRITICAL` alert `ALT-060025-EFC00` persisted, acknowledged, and resolved in DB |
| **WebSocket Live Telemetry** | `ws://127.0.0.1:8000/ws/live` listener during active camera & alert events | **PASS** | Received `11` real-time messages including `camera_telemetry`, `emergency_alert`, and `pong` |
| **Email SMTP Delivery** | Local RFC-5321 TCP `MiniSMTPServer` (`127.0.0.1:2525`) + `POST /api/settings/test-email` + alert dispatch | **PASS** | `delivery_status: "DELIVERED"`; SMTP server received `2` actual email messages over TCP (1 test email + 1 critical alert email) |
| **Fall Detection & Multi-Indicator Risk Engine** | `backend/tests/test_ai_modules.py` (`FallDetector` + `evaluate_crowd_risk`) | **PASS** | Verified single horizontal frame does not false-trigger; sustained immobility + horizontal pose angle (`>= 70°`) triggers fall candidate; multi-indicator risk engine enforces `requires_human_verification=True` |
| **Analytics & Reports Export** | `GET /api/analytics/overview`, `GET /api/analytics/export?format=csv|pdf|xlsx` | **PASS** | All three formats (`CSV`, `PDF` via ReportLab, `XLSX` via OpenPyXL) returned HTTP 200 with valid non-empty binary payloads |
| **Honest Unconfigured Provider Handling** | `POST /api/settings/test-sms` without Twilio credentials | **PASS** | Returned `delivery_status: "NOT_CONFIGURED"` rather than fabricating delivery |

---

## 2. Features Requiring External Credentials or External Hardware

The following integrations are implemented in code and tested up to provider boundary, and require live external credentials or network resources to run in production:

1. **External Email SMTP Relay** (e.g., Gmail / Microsoft 365 / SendGrid): Verified end-to-end against a real local SMTP TCP server (`DELIVERED`). Requires valid `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, and `SMTP_PASSWORD` in `.env` or Settings UI for external internet email delivery.
2. **SMS Alerts (Twilio)**: Implemented via Twilio REST API (`https://api.twilio.com/...`). Accurately reports `NOT CONFIGURED` until `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, and `TWILIO_FROM_NUMBER` are configured.
3. **WhatsApp Business Cloud API (Optional)**: Implemented via Meta Graph API (`https://graph.facebook.com/...`). Reports `NOT CONFIGURED` until `WHATSAPP_API_TOKEN` and `WHATSAPP_PHONE_NUMBER_ID` are set.
4. **PostgreSQL / MySQL Database Server**: SQLAlchemy ORM and drivers (`psycopg2-binary`, `pymysql`) are installed; currently running against local SQLite (`backend/crowdrescue.db`). Switching to PostgreSQL or MySQL requires setting `DATABASE_URL` in `.env` to a running DB server.
5. **External RTSP / IP Cameras**: RTSP read/disconnect alerting was verified with an unreachable stream; live remote RTSP feeds require accessible network IP/RTSP cameras.

---

## 3. Incomplete / Known Limitations

- **Live Multi-Person Fall Video**: `FallDetector` was verified via unit tests with synthetic upright-to-horizontal keypoints and sustained immobility (`test_ai_modules.py`), and `YOLO11-Pose` weights (`yolo11n-pose.pt`) were downloaded and loaded cleanly; a real-world person collapsing in front of the live webcam was not staged physically during automated testing.
- **Line-Crossing Count Persistence in E2E**: Virtual entry/exit line crossing is active in `CameraWorker` using ByteTrack IDs and per-track side transitions; the `bus.jpg` panning test video confirmed multi-person detection & critical density alerting, while live human walk-through testing across the virtual line is recommended when positioning physical cameras.
