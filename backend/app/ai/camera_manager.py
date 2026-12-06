"""Multi-camera AI video processing manager using YOLO11, ByteTrack, Pose, and Optical Flow."""

from __future__ import annotations

import logging
import math
import threading
import time
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import cv2
import numpy as np
import torch
from ultralytics import YOLO

from app.ai.fall_detector import FallCandidate, FallDetector
from app.ai.risk_engine import RiskAssessment, evaluate_crowd_risk
from app.config import BASE_DIR, get_settings
from app.database import db_session
from app.models import (
    Camera,
    CrowdRiskEvent,
    MonitoringZone,
    OccupancyHistory,
    PeopleCountEvent,
    SystemSetting,
)
from app.services.alerts import raise_or_update_alert
from app.services.ws_manager import ws_broadcaster

logger = logging.getLogger("crowdrescue.camera_manager")

SNAPSHOT_DIR = BASE_DIR / "backend" / "snapshots"
SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)


def _side_of_line(px: float, py: float, x1: float, y1: float, x2: float, y2: float) -> float:
    """Signed cross-product determining which side of the virtual line a point lies on."""
    return (x2 - x1) * (py - y1) - (y2 - y1) * (px - x1)


class CameraWorker:
    """Dedicated background AI processing worker for a single camera source."""

    def __init__(self, camera_id: int, manager: "CameraManager") -> None:
        self.camera_id = camera_id
        self.manager = manager
        self.stop_event = threading.Event()
        self.thread: Optional[threading.Thread] = None
        self.lock = threading.Lock()

        self.latest_jpeg: Optional[bytes] = None
        self.latest_heatmap_jpeg: Optional[bytes] = None
        self.latest_telemetry: Dict[str, Any] = {}
        self.show_heatmap_overlay: bool = False

        # Tracking & counting state
        self.track_sides: Dict[int, float] = {}
        self.track_last_cross: Dict[int, float] = {}
        self.entries_today: int = 0
        self.exits_today: int = 0
        self.peak_occupancy_today: int = 0
        self.last_day_str: str = datetime.now(timezone.utc).strftime("%Y-%m-%d")

        # Optical flow state
        self.prev_gray: Optional[np.ndarray] = None
        self.flow_speed_history: deque[float] = deque(maxlen=25)

        # Temporal heatmap grid (18x32)
        self.heat_rows = 18
        self.heat_cols = 32
        self.heatmap_accum = np.zeros((self.heat_rows, self.heat_cols), dtype=np.float32)

        # Fall detector
        self.fall_detector = FallDetector()

        # Per-camera YOLO detection instance for isolated ByteTrack persistence
        settings = get_settings()
        self.device = (
            "cuda:0"
            if (settings.AI_DEVICE == "auto" and torch.cuda.is_available())
            else ("cpu" if settings.AI_DEVICE == "auto" else settings.AI_DEVICE)
        )
        self.det_model: Optional[YOLO] = None
        self.start_ts = time.time()

    def start(self) -> None:
        if self.thread and self.thread.is_alive():
            return
        self.stop_event.clear()
        self.thread = threading.Thread(target=self._run_loop, name=f"cam-worker-{self.camera_id}", daemon=True)
        self.thread.start()

    def stop(self) -> None:
        self.stop_event.set()
        if self.thread and self.thread.is_alive():
            self.thread.join(timeout=4.0)

    def _load_today_counts(self) -> None:
        today_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
        with db_session() as db:
            self.entries_today = (
                db.query(PeopleCountEvent)
                .filter(
                    PeopleCountEvent.camera_id == self.camera_id,
                    PeopleCountEvent.event_type == "ENTRY",
                    PeopleCountEvent.timestamp >= today_start,
                )
                .count()
            )
            self.exits_today = (
                db.query(PeopleCountEvent)
                .filter(
                    PeopleCountEvent.camera_id == self.camera_id,
                    PeopleCountEvent.event_type == "EXIT",
                    PeopleCountEvent.timestamp >= today_start,
                )
                .count()
            )

    def _open_capture(self, source_type: str, source_uri: str) -> cv2.VideoCapture:
        if source_type == "WEBCAM":
            try:
                idx = int(source_uri)
            except ValueError:
                idx = 0
            cap = cv2.VideoCapture(idx, cv2.CAP_DSHOW)
            if not cap.isOpened():
                cap.release()
                cap = cv2.VideoCapture(idx)
            return cap
        return cv2.VideoCapture(source_uri)

    def _update_camera_status(self, status: str, is_monitoring: bool, last_error: Optional[str] = None) -> None:
        with db_session() as db:
            cam = db.query(Camera).filter(Camera.id == self.camera_id).first()
            if cam:
                cam.status = status
                cam.is_monitoring = is_monitoring
                cam.last_error = last_error
                if status == "ONLINE":
                    cam.last_frame_at = datetime.now(timezone.utc)
                    cam.uptime_seconds = round(time.time() - self.start_ts, 1)

    def _build_heatmap_visual(self, frame: np.ndarray, detections: List[Dict]) -> Tuple[np.ndarray, List[List[float]]]:
        h, w = frame.shape[:2]
        instant = np.zeros((self.heat_rows, self.heat_cols), dtype=np.float32)

        for det in detections:
            x1, y1, x2, y2 = det["bbox"]
            fx = min(self.heat_cols - 1, max(0, int(((x1 + x2) / 2.0) / w * self.heat_cols)))
            fy = min(self.heat_rows - 1, max(0, int((y2 * 0.85 + y1 * 0.15) / h * self.heat_rows)))
            instant[fy, fx] += 1.0

        # Smooth spatially and decay temporally for continuous crowd density map
        instant = cv2.GaussianBlur(instant, (5, 5), 1.4)
        self.heatmap_accum = (self.heatmap_accum * 0.78) + (instant * 0.65)
        norm_grid = np.clip(self.heatmap_accum / 2.5, 0.0, 1.0)

        # Custom 4-band color mapping: GREEN -> YELLOW -> ORANGE -> RED
        color_grid = np.zeros((self.heat_rows, self.heat_cols, 3), dtype=np.uint8)
        for r in range(self.heat_rows):
            for c in range(self.heat_cols):
                v = float(norm_grid[r, c])
                if v < 0.12:
                    color_grid[r, c] = (34, 139, 34)  # Deep low-density green (BGR)
                elif v < 0.35:
                    color_grid[r, c] = (60, 210, 60)  # Green
                elif v < 0.58:
                    color_grid[r, c] = (30, 220, 240)  # Yellow
                elif v < 0.80:
                    color_grid[r, c] = (20, 140, 255)  # Orange
                else:
                    color_grid[r, c] = (30, 30, 245)  # Red critical

        heatmap_up = cv2.resize(color_grid, (w, h), interpolation=cv2.INTER_CUBIC)
        blended = cv2.addWeighted(frame, 0.52, heatmap_up, 0.48, 0)
        return blended, np.round(norm_grid, 3).tolist()

    def _compute_optical_flow(self, frame: np.ndarray) -> Tuple[float, float, float, float]:
        """Compute crowd movement speed, dominant angle, surge index, and compression index."""
        small = cv2.resize(frame, (160, 90))
        gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
        if self.prev_gray is None:
            self.prev_gray = gray
            return 0.0, 0.0, 0.0, 0.0

        flow = cv2.calcOpticalFlowFarneback(
            self.prev_gray, gray, None, 0.5, 3, 15, 3, 5, 1.2, 0
        )
        self.prev_gray = gray

        mag, ang = cv2.cartToPolar(flow[..., 0], flow[..., 1], angleInDegrees=True)
        # Filter micro-camera noise (< 0.35 px)
        active_mask = mag > 0.35
        if not np.any(active_mask):
            self.flow_speed_history.append(0.0)
            return 0.0, 0.0, 0.0, 0.0

        active_mag = mag[active_mask]
        avg_speed = float(np.mean(active_mag))
        dom_angle = float(np.mean(ang[active_mask]))

        # Directional variance: high variance when crowd pushes in conflicting directions
        ang_rad = np.deg2rad(ang[active_mask])
        mean_cos = float(np.mean(np.cos(ang_rad)))
        mean_sin = float(np.mean(np.sin(ang_rad)))
        coherence = math.hypot(mean_cos, mean_sin)  # 1.0 = uniform flow, 0.0 = chaotic/opposing
        turbulence = max(0.0, 1.0 - coherence)

        self.flow_speed_history.append(avg_speed)
        baseline = float(np.mean(list(self.flow_speed_history)[:-1])) if len(self.flow_speed_history) > 3 else avg_speed
        surge_index = max(0.0, (avg_speed - baseline) * 1.8 + (avg_speed * 0.45))

        return round(avg_speed, 2), round(dom_angle, 1), round(surge_index, 2), round(turbulence, 2)

    def _run_loop(self) -> None:
        settings = get_settings()
        self._load_today_counts()
        self._update_camera_status("CONNECTING", True, None)

        with db_session() as db:
            cam = db.query(Camera).filter(Camera.id == self.camera_id).first()
            if not cam:
                return
            source_type = cam.source_type
            source_uri = cam.source_uri
            cam_code = cam.camera_code
            cam_name = cam.name
            loc_id = cam.location_id

        logger.info("Starting camera worker %s (%s: %s) on device=%s", cam_code, source_type, source_uri, self.device)

        try:
            if self.det_model is None:
                self.det_model = YOLO(settings.YOLO_DETECTION_MODEL)
        except Exception as exc:
            err_msg = f"Failed to load YOLO model: {exc}"
            logger.error(err_msg)
            self._update_camera_status("ERROR", False, err_msg)
            return

        cap = self._open_capture(source_type, source_uri)
        if not cap.isOpened():
            err_msg = f"Unable to open camera source ({source_type}: {source_uri})"
            logger.error(err_msg)
            self._update_camera_status("OFFLINE", False, err_msg)
            with db_session() as db:
                raise_or_update_alert(
                    db,
                    alert_type="CAMERA_DISCONNECTED",
                    severity="HIGH",
                    title=f"Camera {cam_code} failed to connect",
                    description=err_msg,
                    recommended_action="Verify camera power, USB/network connection, and stream URI.",
                    camera_id=self.camera_id,
                    location_id=loc_id,
                    ws_broadcaster=ws_broadcaster,
                )
            return

        self._update_camera_status("ONLINE", True, None)
        consecutive_failures = 0
        last_persist_ts = 0.0
        last_ws_ts = 0.0
        frame_idx = 0

        try:
            while not self.stop_event.is_set():
                loop_start = time.time()

                # Reset daily counters at UTC midnight
                today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
                if today_str != self.last_day_str:
                    self.entries_today = 0
                    self.exits_today = 0
                    self.peak_occupancy_today = 0
                    self.last_day_str = today_str

                ret, frame = cap.read()
                if not ret or frame is None:
                    if source_type == "VIDEO_FILE":
                        cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                        continue
                    consecutive_failures += 1
                    if consecutive_failures >= 15:
                        err_msg = f"Camera {cam_code} stream lost after {consecutive_failures} read failures"
                        logger.warning(err_msg)
                        self._update_camera_status("OFFLINE", False, err_msg)
                        with db_session() as db:
                            raise_or_update_alert(
                                db,
                                alert_type="CAMERA_DISCONNECTED",
                                severity="HIGH",
                                title=f"Camera {cam_code} disconnected",
                                description=err_msg,
                                recommended_action="Inspect camera feed and reconnect stream.",
                                camera_id=self.camera_id,
                                location_id=loc_id,
                                ws_broadcaster=ws_broadcaster,
                            )
                        break
                    time.sleep(0.1)
                    continue

                consecutive_failures = 0
                frame_idx += 1

                # Resize for consistent real-time AI inference
                proc_w = settings.FRAME_PROCESS_WIDTH
                proc_h = settings.FRAME_PROCESS_HEIGHT
                frame = cv2.resize(frame, (proc_w, proc_h))

                # Read live camera & zone configs from DB periodically (every 10 frames)
                with db_session() as db:
                    cam_row = db.query(Camera).filter(Camera.id == self.camera_id).first()
                    if not cam_row or not cam_row.is_monitoring:
                        break
                    conf_thresh = cam_row.confidence_threshold
                    entry_line = cam_row.entry_line_json or {"x1": 0.1, "y1": 0.55, "x2": 0.9, "y2": 0.55, "entry_direction": "DOWN"}
                    zones = (
                        db.query(MonitoringZone)
                        .filter(MonitoringZone.camera_id == self.camera_id, MonitoringZone.is_active.is_(True))
                        .all()
                    )
                    zone_configs = [
                        {
                            "id": z.id,
                            "zone_code": z.zone_code,
                            "name": z.name,
                            "area_sqm": z.area_sqm,
                            "max_capacity": z.max_capacity,
                            "polygon": z.polygon_json or [[0.05, 0.1], [0.95, 0.1], [0.95, 0.95], [0.05, 0.95]],
                            "w_thresh": z.density_warning_threshold,
                            "h_thresh": z.density_high_threshold,
                            "c_thresh": z.density_critical_threshold,
                        }
                        for z in zones
                    ]
                    # Read global thresholds if overridden
                    s_rows = db.query(SystemSetting).filter(SystemSetting.key.in_([
                        "ai_confidence_threshold", "fall_aspect_ratio_threshold", "fall_immobility_seconds"
                    ])).all()
                    for sr in s_rows:
                        val = (sr.value_json or {}).get("value")
                        if sr.key == "fall_aspect_ratio_threshold" and val:
                            self.fall_detector.aspect_ratio_threshold = float(val)
                        elif sr.key == "fall_immobility_seconds" and val:
                            self.fall_detector.immobility_seconds = float(val)

                # 1. YOLO11 + ByteTrack Person Detection & Tracking
                results = self.det_model.track(
                    frame,
                    classes=[0],
                    conf=conf_thresh,
                    persist=True,
                    tracker="bytetrack.yaml",
                    verbose=False,
                    device=self.device,
                )

                detections: List[Dict[str, Any]] = []
                r0 = results[0]
                if r0.boxes is not None and len(r0.boxes) > 0:
                    boxes_xyxy = r0.boxes.xyxy.cpu().numpy()
                    confs = r0.boxes.conf.cpu().numpy()
                    ids = (
                        r0.boxes.id.int().cpu().tolist()
                        if r0.boxes.id is not None
                        else list(range(10000, 10000 + len(boxes_xyxy)))
                    )
                    for box, cf, tid in zip(boxes_xyxy, confs, ids):
                        x1, y1, x2, y2 = [int(v) for v in box]
                        detections.append({
                            "track_id": int(tid),
                            "bbox": (x1, y1, x2, y2),
                            "confidence": float(cf),
                            "cx": (x1 + x2) / 2.0,
                            "cy": (y1 + y2) / 2.0,
                            "foot_x": (x1 + x2) / 2.0,
                            "foot_y": float(y2),
                        })

                # 2. Optional Pose Estimation on frames with horizontal posture candidates
                pose_map: Dict[int, List[List[float]]] = {}
                has_horiz_candidate = any(
                    ((d["bbox"][2] - d["bbox"][0]) / max(1, d["bbox"][3] - d["bbox"][1])) >= (self.fall_detector.aspect_ratio_threshold * 0.85)
                    for d in detections
                )
                if has_horiz_candidate:
                    pose_model = self.manager.get_pose_model(self.device)
                    if pose_model is not None:
                        try:
                            p_res = pose_model.predict(frame, conf=max(0.25, conf_thresh - 0.1), verbose=False, device=self.device)
                            if p_res and p_res[0].keypoints is not None and p_res[0].boxes is not None:
                                p_boxes = p_res[0].boxes.xyxy.cpu().numpy()
                                p_kpts = p_res[0].keypoints.xy.cpu().numpy()
                                for idx_d, det in enumerate(detections):
                                    dx1, dy1, dx2, dy2 = det["bbox"]
                                    dcx, dcy = (dx1 + dx2) / 2.0, (dy1 + dy2) / 2.0
                                    best_i, best_dist = -1, 60.0
                                    for pi, pb in enumerate(p_boxes):
                                        pcx, pcy = (pb[0] + pb[2]) / 2.0, (pb[1] + pb[3]) / 2.0
                                        dist = math.hypot(dcx - pcx, dcy - pcy)
                                        if dist < best_dist:
                                            best_dist = dist
                                            best_i = pi
                                    if best_i >= 0 and best_i < len(p_kpts):
                                        pose_map[idx_d] = p_kpts[best_i].tolist()
                        except Exception as exc:
                            logger.debug("Pose check skipped: %s", exc)

                # 3. Virtual Line Crossing (Entry / Exit Counting without double counting)
                lx1 = float(entry_line.get("x1", 0.1)) * proc_w
                ly1 = float(entry_line.get("y1", 0.55)) * proc_h
                lx2 = float(entry_line.get("x2", 0.9)) * proc_w
                ly2 = float(entry_line.get("y2", 0.55)) * proc_h
                entry_dir = str(entry_line.get("entry_direction", "DOWN")).upper()

                now_ts = time.time()
                crossing_events: List[Tuple[int, str, float]] = []
                for det in detections:
                    tid = det["track_id"]
                    side = _side_of_line(det["cx"], det["cy"], lx1, ly1, lx2, ly2)
                    prev_side = self.track_sides.get(tid)
                    if prev_side is not None and abs(side) > 8.0:
                        crossed = (prev_side < 0 and side > 0) or (prev_side > 0 and side < 0)
                        last_c = self.track_last_cross.get(tid, 0.0)
                        if crossed and (now_ts - last_c) > 2.5:
                            # Positive side transition corresponds to DOWN/RIGHT depending on line orientation
                            if entry_dir in ("DOWN", "RIGHT"):
                                ev_type = "ENTRY" if side > 0 else "EXIT"
                            else:
                                ev_type = "ENTRY" if side < 0 else "EXIT"
                            if ev_type == "ENTRY":
                                self.entries_today += 1
                            else:
                                self.exits_today += 1
                            self.track_last_cross[tid] = now_ts
                            crossing_events.append((tid, ev_type, det["confidence"]))
                    if abs(side) > 8.0:
                        self.track_sides[tid] = side

                # Prune stale track sides
                active_tids = {d["track_id"] for d in detections}
                for old_tid in list(self.track_sides.keys()):
                    if old_tid not in active_tids and (now_ts - self.track_last_cross.get(old_tid, now_ts)) > 15.0:
                        self.track_sides.pop(old_tid, None)

                # 4. Optical Flow & Movement Analysis
                avg_flow_speed, dom_angle, surge_index, turbulence = self._compute_optical_flow(frame)
                unusual_movement = surge_index >= 4.0 or turbulence >= 0.72

                # 5. Fall Detection
                fall_candidates: List[FallCandidate] = self.fall_detector.update(detections, proc_h, pose_map)
                fall_detected = len(fall_candidates) > 0

                # 6. Zone-wise Occupancy, Density, & Multi-Indicator Risk Evaluation
                visible_count = len(detections)
                self.peak_occupancy_today = max(self.peak_occupancy_today, visible_count)

                zone_results: List[Dict[str, Any]] = []
                highest_risk: RiskAssessment = evaluate_crowd_risk(
                    people_count=visible_count,
                    area_sqm=sum(z["area_sqm"] for z in zone_configs) or 100.0,
                    max_capacity=sum(z["max_capacity"] for z in zone_configs) or 200,
                    avg_flow_speed=avg_flow_speed,
                    surge_index=surge_index,
                    compression_index=turbulence,
                    blocked_exit_flag=False,
                    fall_detected_flag=fall_detected,
                )

                for zcfg in zone_configs:
                    poly = np.array([[int(p[0] * proc_w), int(p[1] * proc_h)] for p in zcfg["polygon"]], dtype=np.int32)
                    z_count = 0
                    for det in detections:
                        if cv2.pointPolygonTest(poly, (det["foot_x"], det["foot_y"]), False) >= 0:
                            z_count += 1
                    z_density = z_count / max(zcfg["area_sqm"], 1.0)
                    z_occ_pct = (z_count / max(zcfg["max_capacity"], 1)) * 100.0
                    # Exit blockage indicator: high density near zone with near-zero flow speed
                    blocked_exit = (
                        ("exit" in zcfg["name"].lower() or "gate" in zcfg["name"].lower())
                        and z_occ_pct >= 65.0
                        and avg_flow_speed < 0.45
                    )
                    compression_idx = min(1.0, turbulence * 0.6 + (0.4 if (z_density >= zcfg["w_thresh"] and avg_flow_speed < 0.5) else 0.0))

                    # Check if fall candidate lies inside this zone
                    z_fall = any(
                        cv2.pointPolygonTest(poly, ((fc.bbox[0] + fc.bbox[2]) / 2.0, float(fc.bbox[3])), False) >= 0
                        for fc in fall_candidates
                    )

                    assessment = evaluate_crowd_risk(
                        people_count=z_count,
                        area_sqm=zcfg["area_sqm"],
                        max_capacity=zcfg["max_capacity"],
                        avg_flow_speed=avg_flow_speed,
                        surge_index=surge_index,
                        compression_index=compression_idx,
                        blocked_exit_flag=blocked_exit,
                        fall_detected_flag=z_fall,
                        warning_psm=zcfg["w_thresh"],
                        high_psm=zcfg["h_thresh"],
                        critical_psm=zcfg["c_thresh"],
                    )
                    if assessment.risk_score >= highest_risk.risk_score:
                        highest_risk = assessment

                    zone_results.append({
                        "zone_id": zcfg["id"],
                        "zone_code": zcfg["zone_code"],
                        "name": zcfg["name"],
                        "occupancy": z_count,
                        "max_capacity": zcfg["max_capacity"],
                        "occupancy_pct": round(z_occ_pct, 1),
                        "density_psm": round(z_density, 3),
                        "risk_score": assessment.risk_score,
                        "risk_level": assessment.risk_category,
                        "blocked_exit": blocked_exit,
                        "fall_detected": z_fall,
                        "assessment": assessment,
                        "poly_px": poly,
                    })

                # 7. Heatmap Generation
                heatmap_frame, heat_grid = self._build_heatmap_visual(frame, detections)

                # 8. Annotate Live Frame
                annotated = heatmap_frame.copy() if self.show_heatmap_overlay else frame.copy()

                # Draw custom polygon zones
                zone_color_map = {
                    "NORMAL": (80, 210, 80),
                    "MODERATE": (40, 210, 240),
                    "HIGH": (20, 140, 255),
                    "CRITICAL": (40, 40, 250),
                }
                for zr in zone_results:
                    col = zone_color_map.get(zr["risk_level"], (80, 210, 80))
                    cv2.polylines(annotated, [zr["poly_px"]], True, col, 2)
                    pt = zr["poly_px"][0]
                    cv2.putText(
                        annotated,
                        f"{zr['zone_code']}: {zr['occupancy']}/{zr['max_capacity']} ({zr['risk_level']})",
                        (int(pt[0]) + 4, int(pt[1]) + 18),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.45,
                        col,
                        1,
                        cv2.LINE_AA,
                    )

                # Draw virtual entry/exit counting line
                cv2.line(annotated, (int(lx1), int(ly1)), (int(lx2), int(ly2)), (255, 210, 40), 2)
                cv2.putText(
                    annotated,
                    f"COUNT LINE ({entry_dir}) IN:{self.entries_today} OUT:{self.exits_today}",
                    (int(lx1), max(16, int(ly1) - 8)),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.46,
                    (255, 225, 80),
                    1,
                    cv2.LINE_AA,
                )

                # Draw person bounding boxes & ByteTrack IDs
                fall_tids = {fc.track_id for fc in fall_candidates}
                for det in detections:
                    x1, y1, x2, y2 = det["bbox"]
                    tid = det["track_id"]
                    is_fall = tid in fall_tids
                    box_col = (0, 0, 255) if is_fall else (255, 200, 0)
                    cv2.rectangle(annotated, (x1, y1), (x2, y2), box_col, 2)
                    conf_txt = f"{det['confidence']:.2f}"
                    label = f"ID:{tid} {'FALL?' if is_fall else conf_txt}"
                    cv2.putText(
                        annotated,
                        label,
                        (x1, max(14, y1 - 6)),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.46,
                        box_col,
                        1,
                        cv2.LINE_AA,
                    )

                # HUD Top Banner
                cv2.rectangle(annotated, (0, 0), (proc_w, 28), (12, 18, 32), -1)
                hud_text = (
                    f"{cam_code} | People:{visible_count} | In:{self.entries_today} Out:{self.exits_today} "
                    f"| Flow:{avg_flow_speed:.1f} | Risk:{highest_risk.risk_category} ({highest_risk.risk_score:.0f})"
                )
                cv2.putText(annotated, hud_text, (10, 19), cv2.FONT_HERSHEY_SIMPLEX, 0.48, (220, 245, 255), 1, cv2.LINE_AA)

                ok_jpg, buf_jpg = cv2.imencode(".jpg", annotated, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
                ok_heat, buf_heat = cv2.imencode(".jpg", heatmap_frame, [int(cv2.IMWRITE_JPEG_QUALITY), 80])

                # 9. Persist events, zone stats, occupancy history, & alerts
                should_persist_hist = (now_ts - last_persist_ts) >= 3.0
                if crossing_events or should_persist_hist or fall_detected or highest_risk.risk_category in ("HIGH", "CRITICAL"):
                    with db_session() as db:
                        cam_db = db.query(Camera).filter(Camera.id == self.camera_id).first()
                        if cam_db:
                            cam_db.status = "ONLINE"
                            cam_db.last_frame_at = datetime.now(timezone.utc)
                            cam_db.uptime_seconds = round(now_ts - self.start_ts, 1)

                        for tid, ev_type, cf in crossing_events:
                            db.add(
                                PeopleCountEvent(
                                    camera_id=self.camera_id,
                                    zone_id=zone_results[0]["zone_id"] if zone_results else None,
                                    track_id=tid,
                                    event_type=ev_type,
                                    confidence=cf,
                                )
                            )

                        # Update MonitoringZone live metrics
                        for zr in zone_results:
                            z_row = db.query(MonitoringZone).filter(MonitoringZone.id == zr["zone_id"]).first()
                            if z_row:
                                z_row.current_occupancy = zr["occupancy"]
                                z_row.current_density = zr["density_psm"]
                                z_row.risk_level = zr["risk_level"]

                        if should_persist_hist:
                            last_persist_ts = now_ts
                            total_cap = sum(z["max_capacity"] for z in zone_configs) or 200
                            total_area = sum(z["area_sqm"] for z in zone_configs) or 100.0
                            db.add(
                                OccupancyHistory(
                                    location_id=loc_id,
                                    zone_id=zone_results[0]["zone_id"] if zone_results else None,
                                    camera_id=self.camera_id,
                                    people_count=visible_count,
                                    entries_cumulative=self.entries_today,
                                    exits_cumulative=self.exits_today,
                                    occupancy_pct=round((visible_count / total_cap) * 100.0, 1),
                                    density_psm=round(visible_count / total_area, 3),
                                    avg_speed=avg_flow_speed,
                                    risk_score=highest_risk.risk_score,
                                    risk_level=highest_risk.risk_category,
                                )
                            )

                        # Save snapshot & raise alerts for HIGH / CRITICAL / FALL / SURGE / BLOCKED_EXIT
                        snap_rel: Optional[str] = None
                        if ok_jpg and (fall_detected or highest_risk.risk_category in ("HIGH", "CRITICAL")):
                            snap_name = f"{cam_code}_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}.jpg"
                            snap_file = SNAPSHOT_DIR / snap_name
                            snap_file.write_bytes(buf_jpg.tobytes())
                            snap_rel = f"/api/snapshots/{snap_name}"

                        for fc in fall_candidates:
                            target_zid = zone_results[0]["zone_id"] if zone_results else None
                            raise_or_update_alert(
                                db,
                                alert_type="POSSIBLE_FALL",
                                severity="HIGH",
                                title=f"Possible fall detected on {cam_code} (Track #{fc.track_id})",
                                description=fc.reason,
                                recommended_action="Immediately inspect camera feed and dispatch medical/security staff if confirmed.",
                                camera_id=self.camera_id,
                                location_id=loc_id,
                                zone_id=target_zid,
                                people_detected=visible_count,
                                risk_score=max(70.0, highest_risk.risk_score),
                                snapshot_path=snap_rel,
                                ws_broadcaster=ws_broadcaster,
                            )

                        for zr in zone_results:
                            ass: RiskAssessment = zr["assessment"]
                            if ass.risk_category in ("HIGH", "CRITICAL"):
                                db.add(
                                    CrowdRiskEvent(
                                        location_id=loc_id,
                                        zone_id=zr["zone_id"],
                                        camera_id=self.camera_id,
                                        risk_score=ass.risk_score,
                                        risk_category=ass.risk_category,
                                        density_psm=zr["density_psm"],
                                        occupancy_pct=zr["occupancy_pct"],
                                        avg_flow_speed=avg_flow_speed,
                                        surge_index=surge_index,
                                        compression_index=turbulence,
                                        blocked_exit_flag=zr["blocked_exit"],
                                        fall_detected_flag=zr["fall_detected"],
                                        indicators_json=ass.indicators,
                                        reason=ass.reason,
                                        recommended_response=ass.recommended_response,
                                        requires_human_verification=True,
                                    )
                                )
                                alert_type = "CRITICAL_DENSITY" if ass.risk_category == "CRITICAL" else "HIGH_OCCUPANCY"
                                if zr["blocked_exit"]:
                                    alert_type = "BLOCKED_EXIT"
                                elif surge_index >= 4.0:
                                    alert_type = "CROWD_SURGE"

                                raise_or_update_alert(
                                    db,
                                    alert_type=alert_type,
                                    severity=ass.risk_category,
                                    title=f"{ass.risk_category} crowd risk in {zr['name']}",
                                    description=ass.reason,
                                    recommended_action=ass.recommended_response,
                                    camera_id=self.camera_id,
                                    location_id=loc_id,
                                    zone_id=zr["zone_id"],
                                    people_detected=zr["occupancy"],
                                    risk_score=ass.risk_score,
                                    snapshot_path=snap_rel,
                                    ws_broadcaster=ws_broadcaster,
                                )

                        if unusual_movement and not any(zr["risk_level"] in ("HIGH", "CRITICAL") for zr in zone_results):
                            raise_or_update_alert(
                                db,
                                alert_type="UNUSUAL_MOVEMENT",
                                severity="WARNING",
                                title=f"Unusual crowd movement detected on {cam_code}",
                                description=f"Optical flow surge index={surge_index:.2f}, directional turbulence={turbulence:.2f}.",
                                recommended_action="Review camera stream to verify crowd flow conditions.",
                                camera_id=self.camera_id,
                                location_id=loc_id,
                                zone_id=zone_results[0]["zone_id"] if zone_results else None,
                                people_detected=visible_count,
                                risk_score=highest_risk.risk_score,
                                ws_broadcaster=ws_broadcaster,
                            )

                # Update in-memory telemetry & frames
                total_cap = sum(z["max_capacity"] for z in zone_configs) or 200
                total_area = sum(z["area_sqm"] for z in zone_configs) or 100.0
                telemetry = {
                    "camera_id": self.camera_id,
                    "camera_code": cam_code,
                    "camera_name": cam_name,
                    "status": "ONLINE",
                    "people_detected": visible_count,
                    "entries_today": self.entries_today,
                    "exits_today": self.exits_today,
                    "current_occupancy": visible_count,
                    "max_capacity": total_cap,
                    "occupancy_pct": round((visible_count / total_cap) * 100.0, 1),
                    "peak_occupancy_today": self.peak_occupancy_today,
                    "crowd_density_psm": round(visible_count / total_area, 3),
                    "avg_flow_speed": avg_flow_speed,
                    "dominant_direction_deg": dom_angle,
                    "surge_index": surge_index,
                    "compression_index": turbulence,
                    "unusual_movement": unusual_movement,
                    "fall_candidates": [
                        {
                            "track_id": fc.track_id,
                            "aspect_ratio": fc.aspect_ratio,
                            "immobility_seconds": fc.immobility_seconds,
                            "pose_angle_deg": fc.pose_angle_deg,
                            "confidence": fc.confidence,
                            "reason": fc.reason,
                        }
                        for fc in fall_candidates
                    ],
                    "risk_score": highest_risk.risk_score,
                    "risk_level": highest_risk.risk_category,
                    "risk_reason": highest_risk.reason,
                    "recommended_response": highest_risk.recommended_response,
                    "requires_human_verification": True,
                    "heatmap_grid": heat_grid,
                    "zones": [
                        {k: v for k, v in zr.items() if k not in ("assessment", "poly_px")}
                        for zr in zone_results
                    ],
                    "last_updated": datetime.now(timezone.utc).isoformat(),
                }

                with self.lock:
                    if ok_jpg:
                        self.latest_jpeg = buf_jpg.tobytes()
                    if ok_heat:
                        self.latest_heatmap_jpeg = buf_heat.tobytes()
                    self.latest_telemetry = telemetry

                if (now_ts - last_ws_ts) >= 0.8:
                    last_ws_ts = now_ts
                    ws_broadcaster.publish_event_threadsafe({"type": "camera_telemetry", "data": telemetry})

                # Throttle inference interval gently
                elapsed_ms = (time.time() - loop_start) * 1000.0
                sleep_ms = max(10.0, settings.AI_INFERENCE_INTERVAL_MS - elapsed_ms)
                time.sleep(sleep_ms / 1000.0)
        except Exception as exc:
            logger.exception("Camera worker %s crashed: %s", cam_code, exc)
            self._update_camera_status("ERROR", False, str(exc))
        finally:
            cap.release()
            with db_session() as db:
                cam_end = db.query(Camera).filter(Camera.id == self.camera_id).first()
                if cam_end and cam_end.status == "ONLINE":
                    cam_end.status = "STOPPED"
                    cam_end.is_monitoring = False
            logger.info("Camera worker %s stopped.", cam_code)


class CameraManager:
    """Registry managing all active camera AI workers and shared pose model."""

    def __init__(self) -> None:
        self.workers: Dict[int, CameraWorker] = {}
        self.lock = threading.Lock()
        self._pose_model: Optional[YOLO] = None
        self._pose_lock = threading.Lock()

    def get_pose_model(self, device: str) -> Optional[YOLO]:
        with self._pose_lock:
            if self._pose_model is None:
                try:
                    settings = get_settings()
                    self._pose_model = YOLO(settings.YOLO_POSE_MODEL)
                except Exception as exc:
                    logger.warning("Could not load pose model: %s", exc)
                    return None
            return self._pose_model

    def start_camera(self, camera_id: int) -> None:
        with self.lock:
            existing = self.workers.get(camera_id)
            if existing and existing.thread and existing.thread.is_alive():
                return
            worker = CameraWorker(camera_id, self)
            self.workers[camera_id] = worker
            worker.start()

    def stop_camera(self, camera_id: int) -> None:
        with self.lock:
            worker = self.workers.pop(camera_id, None)
        if worker:
            worker.stop()
        with db_session() as db:
            cam = db.query(Camera).filter(Camera.id == camera_id).first()
            if cam:
                cam.is_monitoring = False
                cam.status = "STOPPED"

    def stop_all(self) -> None:
        with self.lock:
            ids = list(self.workers.keys())
        for cid in ids:
            self.stop_camera(cid)

    def set_heatmap_overlay(self, camera_id: int, enabled: bool) -> None:
        worker = self.workers.get(camera_id)
        if worker:
            worker.show_heatmap_overlay = enabled

    def get_latest_jpeg(self, camera_id: int, heatmap_only: bool = False) -> Optional[bytes]:
        worker = self.workers.get(camera_id)
        if not worker:
            return None
        with worker.lock:
            return worker.latest_heatmap_jpeg if heatmap_only else worker.latest_jpeg

    def get_telemetry(self, camera_id: int) -> Optional[Dict[str, Any]]:
        worker = self.workers.get(camera_id)
        if not worker:
            return None
        with worker.lock:
            return dict(worker.latest_telemetry) if worker.latest_telemetry else None

    def get_all_telemetry(self) -> List[Dict[str, Any]]:
        out: List[Dict[str, Any]] = []
        with self.lock:
            workers = list(self.workers.values())
        for w in workers:
            with w.lock:
                if w.latest_telemetry:
                    out.append(dict(w.latest_telemetry))
        return out


camera_manager = CameraManager()
