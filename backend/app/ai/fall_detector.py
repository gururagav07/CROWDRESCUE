"""Temporal human pose & posture-based fall detection engine."""

from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple


@dataclass
class TrackFallState:
    track_id: int
    first_seen: float
    last_seen: float
    last_centroid: Tuple[float, float]
    upright_frames: int = 0
    horizontal_start_ts: Optional[float] = None
    immobile_start_ts: Optional[float] = None
    last_vertical_drop_rate: float = 0.0
    pose_angle_deg: Optional[float] = None
    flagged_at: Optional[float] = None


@dataclass
class FallCandidate:
    track_id: int
    bbox: Tuple[int, int, int, int]
    aspect_ratio: float
    immobility_seconds: float
    pose_angle_deg: Optional[float]
    confidence: float
    reason: str


class FallDetector:
    """
    Temporal + pose-verified fall detector.

    Does NOT assume every horizontal posture is a fall.
    Requires:
      1. Horizontal posture (bbox width/height >= threshold OR pose torso angle >= 55 deg)
      2. Either prior upright posture / rapid vertical drop OR prolonged immobility on ground
      3. Temporal persistence (>= immobility_seconds) to avoid false positives from bending/sitting.
    """

    def __init__(
        self,
        aspect_ratio_threshold: float = 1.25,
        immobility_seconds: float = 3.0,
    ) -> None:
        self.aspect_ratio_threshold = aspect_ratio_threshold
        self.immobility_seconds = immobility_seconds
        self.tracks: Dict[int, TrackFallState] = {}

    @staticmethod
    def compute_torso_angle_from_keypoints(keypoints_xy: List[List[float]]) -> Optional[float]:
        """
        Compute torso angle in degrees from vertical (0 = upright, 90 = horizontal)
        using COCO keypoints: 5/6 (shoulders) and 11/12 (hips).
        """
        if len(keypoints_xy) < 13:
            return None
        ls, rs = keypoints_xy[5], keypoints_xy[6]
        lh, rh = keypoints_xy[11], keypoints_xy[12]

        valid_shoulders = [p for p in (ls, rs) if p[0] > 1 and p[1] > 1]
        valid_hips = [p for p in (lh, rh) if p[0] > 1 and p[1] > 1]
        if not valid_shoulders or not valid_hips:
            return None

        sx = sum(p[0] for p in valid_shoulders) / len(valid_shoulders)
        sy = sum(p[1] for p in valid_shoulders) / len(valid_shoulders)
        hx = sum(p[0] for p in valid_hips) / len(valid_hips)
        hy = sum(p[1] for p in valid_hips) / len(valid_hips)

        dx = abs(sx - hx)
        dy = abs(sy - hy)
        if dx < 1e-3 and dy < 1e-3:
            return None
        angle_from_vertical = math.degrees(math.atan2(dx, max(dy, 1e-3)))
        return round(angle_from_vertical, 1)

    def update(
        self,
        detections: List[Dict],
        frame_height: int,
        pose_keypoints_by_bbox: Optional[Dict[int, List[List[float]]]] = None,
    ) -> List[FallCandidate]:
        now = time.time()
        active_ids = set()
        candidates: List[FallCandidate] = []

        for idx, det in enumerate(detections):
            tid = int(det.get("track_id", -1))
            if tid < 0:
                continue
            active_ids.add(tid)
            x1, y1, x2, y2 = det["bbox"]
            w = max(1, x2 - x1)
            h = max(1, y2 - y1)
            cx = (x1 + x2) / 2.0
            cy = (y1 + y2) / 2.0
            aspect = w / float(h)

            state = self.tracks.get(tid)
            if state is None:
                state = TrackFallState(
                    track_id=tid,
                    first_seen=now,
                    last_seen=now,
                    last_centroid=(cx, cy),
                )
                self.tracks[tid] = state

            dt = max(0.05, now - state.last_seen)
            dist = math.hypot(cx - state.last_centroid[0], cy - state.last_centroid[1])
            dy = cy - state.last_centroid[1]
            state.last_vertical_drop_rate = dy / dt

            # Pose verification if keypoints are provided
            pose_angle = None
            if pose_keypoints_by_bbox and idx in pose_keypoints_by_bbox:
                pose_angle = self.compute_torso_angle_from_keypoints(pose_keypoints_by_bbox[idx])
                state.pose_angle_deg = pose_angle

            is_horizontal_bbox = aspect >= self.aspect_ratio_threshold
            is_horizontal_pose = (state.pose_angle_deg is not None and state.pose_angle_deg >= 55.0)
            is_low_in_frame = (y2 >= frame_height * 0.45) and (h < frame_height * 0.45)

            if not is_horizontal_bbox and not is_horizontal_pose:
                state.upright_frames += 1
                state.horizontal_start_ts = None
                state.immobile_start_ts = None
                state.flagged_at = None
            else:
                if state.horizontal_start_ts is None:
                    state.horizontal_start_ts = now
                if dist < 12.0:  # minimal movement between frames -> immobile
                    if state.immobile_start_ts is None:
                        state.immobile_start_ts = now
                else:
                    state.immobile_start_ts = now

                horiz_dur = now - state.horizontal_start_ts
                immob_dur = now - (state.immobile_start_ts or now)

                # Require temporal persistence + immobility OR pose confirmation after upright history
                has_collapse_context = state.upright_frames >= 3 or immob_dur >= self.immobility_seconds
                pose_confirmed = is_horizontal_pose or (is_horizontal_bbox and is_low_in_frame)

                if horiz_dur >= self.immobility_seconds and immob_dur >= (self.immobility_seconds * 0.75) and has_collapse_context and pose_confirmed:
                    conf = 0.65
                    if is_horizontal_pose:
                        conf += 0.20
                    if state.upright_frames >= 3:
                        conf += 0.10
                    reason = (
                        f"Horizontal posture sustained {horiz_dur:.1f}s "
                        f"(aspect={aspect:.2f}"
                        + (f", torso_angle={state.pose_angle_deg:.0f}°" if state.pose_angle_deg is not None else "")
                        + f", immobile={immob_dur:.1f}s). Requires human verification."
                    )
                    candidates.append(
                        FallCandidate(
                            track_id=tid,
                            bbox=(x1, y1, x2, y2),
                            aspect_ratio=round(aspect, 2),
                            immobility_seconds=round(immob_dur, 1),
                            pose_angle_deg=state.pose_angle_deg,
                            confidence=min(0.98, round(conf, 2)),
                            reason=reason,
                        )
                    )

            state.last_seen = now
            state.last_centroid = (cx, cy)

        # Prune stale tracks
        stale = [tid for tid, st in self.tracks.items() if tid not in active_ids and (now - st.last_seen) > 8.0]
        for tid in stale:
            del self.tracks[tid]

        return candidates
