# CrowdRescue – Intelligent Emergency People Monitoring System

CrowdRescue is an AI-powered crowd monitoring, emergency detection, people counting, and multi-channel alert management platform designed for public spaces including railway stations, airports, shopping malls, stadiums, temples, festivals, colleges, hospitals, and bus terminals.

## Architecture

```
CAMERA INPUT (USB Webcam / IP / RTSP / Video File)
     │
     ▼
OPENCV VIDEO PROCESSING
     │
     ▼
YOLO11 PERSON DETECTION + BYTETRACK TRACKING
     │
     ├──► VIRTUAL LINE PEOPLE COUNTING (Entry / Exit / Occupancy)
     ├──► POLYGON ZONE ASSIGNMENT & DENSITY HEATMAP
     ├──► FARNEBACK OPTICAL FLOW (Speed / Surge / Compression)
     └──► YOLO11-POSE + TEMPORAL FALL DETECTION
     │
     ▼
MULTI-INDICATOR CROWD RISK ENGINE (Human-in-the-loop Verification)
     │
     ▼
EMERGENCY ALERT ENGINE (Deduplication, Cooldown, Escalation)
     │
     ▼
FASTAPI BACKEND ──► SQL DATABASE (15 Tables) & NOTIFICATIONS (Dashboard / Push / SMTP / SMS / WhatsApp)
     │
     ▼
WEBSOCKET (/ws/live) ──► REACT + TYPESCRIPT + TAILWIND OPERATIONS DASHBOARD
```

## Key Features

- **Real-Time Operations Dashboard**: Displays all live metrics (total people detected, active cameras, monitored/normal/warning/critical zones, active emergencies, alerts today, average density, camera connectivity) updated over WebSockets without page reload.
- **Live AI Camera Monitoring**: Connect USB webcams, IP cameras, RTSP streams, or video files; draw bounding boxes, ByteTrack IDs, virtual entry/exit lines, and custom polygon zones.
- **People Counting System**: Line-crossing logic using ByteTrack IDs with per-track cooldown to prevent double counting.
- **Crowd Density Heatmap**: 4-band spatial concentration overlay (GREEN = Low, YELLOW = Moderate, ORANGE = High, RED = Critical) with zone-wise bars.
- **Multi-Indicator Crowd Risk Analysis**: Combines density (people/m²), occupancy %, optical flow velocity, sudden surge index, compression/turbulence, blocked exit detection, and fall indicators. Does not claim to predict stampedes from density alone and always requires human operator verification.
- **Fall Detection**: Uses YOLO11-Pose torso angles, bounding-box aspect ratio, and prolonged immobility duration; operators confirm or mark false alarms.
- **Emergency Management Center**: Acknowledge, assign response teams, mark investigating, mark false alarm, or resolve incidents with full audit history.
- **Analytics & Reports**: Hourly/daily/weekly/monthly views, date-range filters, and real downloadable **PDF**, **CSV**, and **Excel (.xlsx)** exports.
- **RBAC Security**: `SUPER_ADMIN`, `ADMINISTRATOR`, `OPERATOR`, and `RESPONDER` roles with bcrypt password hashing, JWT auth, and audit logs.

## Prerequisites

- **Python 3.10+** (with CUDA recommended for GPU acceleration)
- **Node.js 18+ / 22 LTS**
- Optional: **PostgreSQL** or **MySQL** (defaults to zero-config SQLite `backend/crowdrescue.db`)

## Quick Installation (Windows)

1. Copy `.env.example` to `.env` and update `SECRET_KEY`, `DATABASE_URL`, and optional SMTP/Twilio credentials:
   ```powershell
   copy .env.example .env
   ```
2. Run the Windows installer script or install manually:
   ```powershell
   scripts\install_windows.bat
   ```
   Or manually:
   ```powershell
   cd backend
   pip install -r requirements.txt
   cd ..\frontend
   npm install
   ```

## Running the Application

Run `scripts\start_crowdrescue.bat` or start both services manually:

- **Backend**:
  ```powershell
  cd backend
  python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
  ```
- **Frontend**:
  ```powershell
  cd frontend
  npm run dev
  ```

Open **http://localhost:5173** in your browser.

### Default Seeded Accounts
| Username | Password | Role |
|---|---|---|
| `superadmin` | `CrowdRescue@2026!` | `SUPER_ADMIN` |
| `operator1` | `Operator@2026!` | `OPERATOR` |
| `responder1` | `Responder@2026!` | `RESPONDER` |

> **Security Note:** Change default passwords and `SECRET_KEY` immediately before deploying to production. Missing external providers (SMTP / Twilio SMS / WhatsApp) are accurately reported as `NOT CONFIGURED` — CrowdRescue never fabricates delivery success.
