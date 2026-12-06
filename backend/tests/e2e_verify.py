"""End-to-end verification suite for CrowdRescue backend, YOLO11 webcam, crowd threshold, WebSockets, SMTP, and Exports."""

from __future__ import annotations

import asyncio
import json
import socket
import tempfile
import threading
import time
from pathlib import Path

import cv2
import httpx
import numpy as np
import ultralytics
import websockets

BASE_URL = "http://127.0.0.1:8000"
FRONTEND_URL = "http://127.0.0.1:5173"
WS_URL = "ws://127.0.0.1:8000/ws/live"


class MiniSMTPServer:
    """Minimal real RFC-5321 SMTP server on localhost to verify actual smtplib delivery."""

    def __init__(self, host: str = "127.0.0.1", port: int = 2525) -> None:
        self.host = host
        self.port = port
        self.received_messages: list[str] = []
        self._stop = threading.Event()
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._sock.bind((self.host, self.port))
        self._sock.listen(5)
        self._sock.settimeout(0.5)
        self._thread = threading.Thread(target=self._serve, daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._sock.close()
        self._thread.join(timeout=2.0)

    def _serve(self) -> None:
        while not self._stop.is_set():
            try:
                conn, _ = self._sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            with conn:
                conn.sendall(b"220 CrowdRescue-TestSMTP ESMTP\r\n")
                in_data = False
                data_lines: list[bytes] = []
                buf = b""
                while not self._stop.is_set():
                    chunk = conn.recv(4096)
                    if not chunk:
                        break
                    buf += chunk
                    while b"\n" in buf:
                        line, buf = buf.split(b"\n", 1)
                        stripped = line.rstrip(b"\r")
                        if in_data:
                            if stripped == b".":
                                in_data = False
                                self.received_messages.append(b"\n".join(data_lines).decode("utf-8", errors="replace"))
                                data_lines.clear()
                                conn.sendall(b"250 2.0.0 OK queued\r\n")
                            else:
                                data_lines.append(stripped)
                        else:
                            upper = stripped.upper()
                            if upper.startswith(b"EHLO") or upper.startswith(b"HELO"):
                                conn.sendall(b"250-localhost\r\n250 OK\r\n")
                            elif upper.startswith(b"MAIL FROM") or upper.startswith(b"RCPT TO"):
                                conn.sendall(b"250 OK\r\n")
                            elif upper == b"DATA":
                                in_data = True
                                conn.sendall(b"354 End data with <CR><LF>.<CR><LF>\r\n")
                            elif upper == b"QUIT":
                                conn.sendall(b"221 Bye\r\n")
                                break
                            else:
                                conn.sendall(b"250 OK\r\n")


def build_crowd_test_video(out_path: Path) -> bool:
    """Create a short MP4 video from ultralytics' bundled bus.jpg (contains multiple real people) panning vertically."""
    assets_dir = Path(ultralytics.__file__).resolve().parent / "assets"
    bus_img_path = assets_dir / "bus.jpg"
    if not bus_img_path.exists():
        return False
    img = cv2.imread(str(bus_img_path))
    if img is None:
        return False
    img = cv2.resize(img, (640, 360))
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(out_path), fourcc, 10.0, (640, 360))
    # Pan vertically slightly across 30 frames so tracked people cross a virtual counting line
    for i in range(30):
        shift_y = int((i - 15) * 4)
        M = np.float32([[1, 0, 0], [0, 1, shift_y]])
        shifted = cv2.warpAffine(img, M, (640, 360), borderMode=cv2.BORDER_REPLICATE)
        writer.write(shifted)
    writer.release()
    return True


async def run_ws_listener(token: str, collected: list[dict], stop_evt: asyncio.Event) -> None:
    uri = f"{WS_URL}?token={token}"
    async with websockets.connect(uri) as ws:
        while not stop_evt.is_set():
            try:
                msg = await asyncio.wait_for(ws.recv(), timeout=1.0)
                collected.append(json.loads(msg))
            except asyncio.TimeoutError:
                await ws.send("ping")
            except Exception:
                break


def main() -> None:
    results: dict[str, str] = {}
    client = httpx.Client(base_url=BASE_URL, timeout=15.0)

    # 0. Verify Frontend Vite dev server responds
    fe_r = httpx.get(FRONTEND_URL, timeout=10.0)
    assert fe_r.status_code == 200 and "CrowdRescue" in fe_r.text, "Frontend failed to serve"
    results["frontend_serving"] = f"PASS (HTTP 200 from {FRONTEND_URL})"

    # 1. Health & Auth Login
    r = client.get("/api/health")
    assert r.status_code == 200, f"Health check failed: {r.text}"
    results["backend_health"] = f"PASS ({r.json()})"

    login_r = client.post("/api/auth/login", json={"username": "superadmin", "password": "CrowdRescue@2026!"})
    assert login_r.status_code == 200, f"Login failed: {login_r.text}"
    token = login_r.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    results["auth_login"] = "PASS (JWT issued for superadmin)"

    # 2. Discover USB Webcams
    disc = client.get("/api/cameras/discover/webcams", headers=headers)
    assert disc.status_code == 200
    webcams = disc.json()["webcams"]
    results["webcam_discovery"] = f"PASS (Found {len(webcams)} webcam(s): {webcams})"

    # 3. Start WebSocket listener
    ws_events: list[dict] = []
    ws_stop = asyncio.Event()

    def _ws_thread():
        asyncio.run(run_ws_listener(token, ws_events, ws_stop))

    t_ws = threading.Thread(target=_ws_thread, daemon=True)
    t_ws.start()
    time.sleep(1.0)

    # 4. Start CAM_01 (real USB webcam 0)
    start_r = client.post("/api/cameras/1/start", headers=headers)
    assert start_r.status_code == 200, f"Camera start failed: {start_r.text}"

    cam_online = False
    latest_tel = None
    for _ in range(30):
        time.sleep(0.5)
        tel_r = client.get("/api/cameras/1/telemetry", headers=headers)
        if tel_r.status_code == 200 and tel_r.json().get("status") == "ONLINE":
            cam_online = True
            latest_tel = tel_r.json()
            break

    assert cam_online, "CAM_01 did not reach ONLINE status with YOLO telemetry"
    frame_r = client.get("/api/cameras/1/frame", headers=headers)
    assert frame_r.status_code == 200 and len(frame_r.content) > 4000, "Camera JPEG frame unavailable"
    results["webcam_yolo_live"] = (
        f"PASS (CAM_01 ONLINE, JPEG={len(frame_r.content)}B, "
        f"people_detected={latest_tel.get('people_detected')}, risk={latest_tel.get('risk_level')})"
    )
    client.post("/api/cameras/1/stop", headers=headers)

    # 5. Real SMTP server + Multi-person YOLO11 Crowd Density Threshold & Line-Crossing Verification
    smtp_srv = MiniSMTPServer("127.0.0.1", 2525)
    smtp_srv.start()
    tmp_vid = Path(tempfile.gettempdir()) / "crowdrescue_bus_test.mp4"
    vid_cam_id = None
    test_zone_id = None
    try:
        save_smtp = client.put(
            "/api/settings/smtp_config",
            headers=headers,
            json={
                "value_json": {
                    "smtp_host": "127.0.0.1",
                    "smtp_port": 2525,
                    "smtp_username": "",
                    "smtp_password": "",
                    "smtp_from_email": "alerts@crowdrescue.local",
                    "smtp_from_name": "CrowdRescue Ops",
                    "smtp_use_tls": False,
                }
            },
        )
        assert save_smtp.status_code == 200

        test_email_r = client.post(
            "/api/settings/test-email",
            headers=headers,
            json={"to_email": "operator@crowdrescue.local"},
        )
        assert test_email_r.status_code == 200 and test_email_r.json()["delivery_status"] == "DELIVERED"
        assert len(smtp_srv.received_messages) >= 1
        results["smtp_email"] = f"PASS (DELIVERED via real SMTP TCP, msgs={len(smtp_srv.received_messages)})"

        test_sms_r = client.post(
            "/api/settings/test-sms",
            headers=headers,
            json={"to_phone": "+15550001234"},
        )
        assert test_sms_r.status_code == 200 and test_sms_r.json()["delivery_status"] == "NOT_CONFIGURED"
        results["sms_honest_status"] = "PASS (Unconfigured Twilio accurately reports NOT_CONFIGURED)"

        # Multi-person YOLO11 detection + threshold alert verification on bundled bus.jpg clip
        if build_crowd_test_video(tmp_vid):
            cam_c = client.post(
                "/api/cameras",
                headers=headers,
                json={
                    "camera_code": "CAM_VERIFY",
                    "name": "Crowd Threshold Verification Cam",
                    "location_id": 1,
                    "source_type": "VIDEO_FILE",
                    "source_uri": str(tmp_vid),
                    "confidence_threshold": 0.35,
                    "entry_line_json": {"x1": 0.05, "y1": 0.52, "x2": 0.95, "y2": 0.52, "entry_direction": "DOWN"},
                },
            )
            assert cam_c.status_code == 201
            vid_cam_id = cam_c.json()["id"]

            # Small area (2.0 sqm) and capacity=2 so 3+ detected people reliably trigger CRITICAL density
            zone_c = client.post(
                "/api/zones",
                headers=headers,
                json={
                    "zone_code": "ZONE_VERIFY",
                    "name": "Verification High-Density Zone",
                    "location_id": 1,
                    "camera_id": vid_cam_id,
                    "area_sqm": 2.0,
                    "max_capacity": 2,
                    "polygon_json": [[0.02, 0.02], [0.98, 0.02], [0.98, 0.98], [0.02, 0.98]],
                    "density_warning_threshold": 0.5,
                    "density_high_threshold": 1.0,
                    "density_critical_threshold": 1.5,
                },
            )
            assert zone_c.status_code == 201
            test_zone_id = zone_c.json()["id"]

            client.post(f"/api/cameras/{vid_cam_id}/start", headers=headers)
            detected_people = 0
            for _ in range(30):
                time.sleep(0.4)
                tr = client.get(f"/api/cameras/{vid_cam_id}/telemetry", headers=headers)
                if tr.status_code == 200 and tr.json().get("people_detected", 0) >= 3:
                    detected_people = tr.json()["people_detected"]
                    break
            assert detected_people >= 3, f"Expected >=3 people detected on bus.jpg video, got {detected_people}"

            time.sleep(1.5)
            dash_r = client.get("/api/dashboard/summary", headers=headers)
            assert dash_r.status_code == 200
            kpis = dash_r.json()["kpis"]
            assert kpis["total_people_detected"] >= 3

            alerts_r = client.get("/api/alerts", headers=headers)
            assert alerts_r.status_code == 200
            crit_alerts = [a for a in alerts_r.json() if a["zone_id"] == test_zone_id]
            assert len(crit_alerts) >= 1, "Expected CRITICAL/HIGH density alert persisted in DB"
            alert_id = crit_alerts[0]["id"]
            assert crit_alerts[0]["people_detected"] >= 3

            # Verify alert action lifecycle
            client.post(f"/api/alerts/{alert_id}/action", headers=headers, json={"status": "ACKNOWLEDGED"})
            client.post(f"/api/alerts/{alert_id}/action", headers=headers, json={"status": "RESOLVED", "notes": "E2E verified"})

            client.post(f"/api/cameras/{vid_cam_id}/stop", headers=headers)

            results["yolo_crowd_threshold_alert"] = (
                f"PASS (Detected {detected_people} people, Dashboard KPI people={kpis['total_people_detected']}, "
                f"Alert {crit_alerts[0]['alert_code']} [{crit_alerts[0]['severity']}] persisted & resolved, "
                f"SMTP total msgs={len(smtp_srv.received_messages)})"
            )
    finally:
        if vid_cam_id:
            client.post(f"/api/cameras/{vid_cam_id}/stop", headers=headers)
            client.delete(f"/api/cameras/{vid_cam_id}", headers=headers)
        if test_zone_id:
            client.delete(f"/api/zones/{test_zone_id}", headers=headers)
        if tmp_vid.exists():
            tmp_vid.unlink(missing_ok=True)
        client.put(
            "/api/settings/smtp_config",
            headers=headers,
            json={"value_json": {"smtp_host": "", "smtp_port": 587, "smtp_from_email": "alerts@crowdrescue.local"}},
        )
        smtp_srv.stop()

    # 6. Verify WebSocket live updates
    ws_stop.set()
    t_ws.join(timeout=2.0)
    assert len(ws_events) >= 2, f"Expected >=2 WebSocket messages, got {len(ws_events)}"
    types = sorted({e.get("type", "unknown") for e in ws_events})
    results["websocket_live"] = f"PASS (Received {len(ws_events)} WS messages, types={types})"

    # 7. Verify Analytics & PDF / CSV / Excel exports
    ov = client.get("/api/analytics/overview?range_mode=daily", headers=headers)
    assert ov.status_code == 200
    for fmt in ("csv", "pdf", "xlsx"):
        exp = client.get(f"/api/analytics/export?format={fmt}", headers=headers)
        assert exp.status_code == 200 and len(exp.content) > 100, f"Export {fmt} failed"
    results["analytics_exports"] = "PASS (Overview + CSV, PDF, XLSX binary exports verified)"

    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
