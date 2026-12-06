"""Unit tests for FallDetector (pose + temporal immobility) and RiskEngine."""

from __future__ import annotations

import time
from app.ai.fall_detector import FallDetector
from app.ai.risk_engine import evaluate_crowd_risk


def test_fall_detector_requires_temporal_immobility_and_pose():
    det = FallDetector(aspect_ratio_threshold=1.25, immobility_seconds=0.4)

    # 1. Upright frames first
    for _ in range(3):
        cands = det.update(
            [{"track_id": 7, "bbox": (200, 80, 260, 260), "confidence": 0.9}],
            frame_height=360,
        )
        assert cands == [], "Upright person must not trigger fall"

    # 2. Single sudden horizontal frame must NOT immediately trigger fall
    cands = det.update(
        [{"track_id": 7, "bbox": (180, 220, 320, 290), "confidence": 0.88}],
        frame_height=360,
    )
    assert cands == [], "Single horizontal frame must not immediately trigger fall"

    # 3. Sustained horizontal + immobile + horizontal pose keypoints
    time.sleep(0.45)
    # COCO keypoints: 5,6 shoulders (x=200,y=245), 11,12 hips (x=280,y=250) -> horizontal torso (~86 deg)
    kpts = [[0.0, 0.0] for _ in range(17)]
    kpts[5] = [200.0, 245.0]
    kpts[6] = [205.0, 248.0]
    kpts[11] = [280.0, 250.0]
    kpts[12] = [282.0, 252.0]

    cands = det.update(
        [{"track_id": 7, "bbox": (180, 220, 320, 290), "confidence": 0.88}],
        frame_height=360,
        pose_keypoints_by_bbox={0: kpts},
    )
    assert len(cands) == 1, f"Expected 1 fall candidate after sustained immobility, got {cands}"
    assert cands[0].pose_angle_deg is not None and cands[0].pose_angle_deg >= 70.0


def test_risk_engine_multi_indicator():
    low = evaluate_crowd_risk(
        people_count=10,
        area_sqm=100.0,
        max_capacity=200,
        avg_flow_speed=1.5,
        surge_index=0.8,
        compression_index=0.1,
        blocked_exit_flag=False,
        fall_detected_flag=False,
    )
    assert low.risk_category == "NORMAL"
    assert low.requires_human_verification is True

    crit = evaluate_crowd_risk(
        people_count=195,
        area_sqm=40.0,
        max_capacity=200,
        avg_flow_speed=0.2,
        surge_index=5.5,
        compression_index=0.85,
        blocked_exit_flag=True,
        fall_detected_flag=False,
    )
    assert crit.risk_category == "CRITICAL"
    assert crit.risk_score >= 75.0
    assert crit.requires_human_verification is True


if __name__ == "__main__":
    test_fall_detector_requires_temporal_immobility_and_pose()
    test_risk_engine_multi_indicator()
    print("AI unit tests PASSED (FallDetector + RiskEngine)")
