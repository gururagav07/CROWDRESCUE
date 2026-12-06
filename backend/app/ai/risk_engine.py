"""Multi-indicator crowd risk analysis engine with calibrated thresholds."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List


@dataclass
class RiskAssessment:
    risk_score: float
    risk_category: str  # NORMAL, MODERATE, HIGH, CRITICAL
    indicators: Dict[str, Any]
    reason: str
    recommended_response: str
    requires_human_verification: bool = True


def evaluate_crowd_risk(
    people_count: int,
    area_sqm: float,
    max_capacity: int,
    avg_flow_speed: float,
    surge_index: float,
    compression_index: float,
    blocked_exit_flag: bool,
    fall_detected_flag: bool,
    warning_psm: float = 1.5,
    high_psm: float = 2.5,
    critical_psm: float = 4.0,
) -> RiskAssessment:
    """
    Evaluate multi-indicator crowd risk.

    IMPORTANT: Does NOT claim to predict stampedes from density alone.
    Combines spatial density, occupancy ratio, optical flow velocity,
    sudden surge delta, compression indicators, exit blockage, and fall flags.
    Always requires human operator verification before declaring an emergency.
    """
    safe_area = max(area_sqm, 1.0)
    safe_cap = max(max_capacity, 1)

    density_psm = people_count / safe_area
    occupancy_pct = (people_count / safe_cap) * 100.0

    # Weighted sub-scores (0-100 scale)
    if density_psm >= critical_psm:
        density_score = 45.0
    elif density_psm >= high_psm:
        density_score = 32.0
    elif density_psm >= warning_psm:
        density_score = 18.0
    else:
        density_score = min(15.0, (density_psm / max(warning_psm, 0.1)) * 15.0)

    occupancy_score = min(25.0, (occupancy_pct / 100.0) * 25.0)
    surge_score = min(15.0, max(0.0, (surge_index - 1.5) * 3.5))
    compression_score = min(15.0, compression_index * 15.0)
    blockage_bonus = 12.0 if blocked_exit_flag else 0.0
    fall_bonus = 20.0 if fall_detected_flag else 0.0

    raw_score = min(
        100.0,
        density_score + occupancy_score + surge_score + compression_score + blockage_bonus + fall_bonus,
    )

    reasons: List[str] = []
    if density_psm >= critical_psm:
        reasons.append(f"Crowd density ({density_psm:.2f} people/m²) exceeds critical threshold ({critical_psm:.1f})")
    elif density_psm >= high_psm:
        reasons.append(f"Crowd density ({density_psm:.2f} people/m²) exceeds high-risk threshold ({high_psm:.1f})")
    elif density_psm >= warning_psm:
        reasons.append(f"Increasing crowd density ({density_psm:.2f} people/m²)")

    if occupancy_pct >= 90.0:
        reasons.append(f"Zone occupancy at {occupancy_pct:.1f}% of maximum capacity")
    elif occupancy_pct >= 70.0:
        reasons.append(f"Elevated occupancy at {occupancy_pct:.1f}%")

    if surge_index >= 4.0:
        reasons.append(f"Sudden crowd surge detected (surge index {surge_index:.2f})")
    if compression_index >= 0.65:
        reasons.append("Crowd compression / stagnant high-density cluster indicator")
    if blocked_exit_flag:
        reasons.append("Potential passageway or exit congestion detected")
    if fall_detected_flag:
        reasons.append("Possible person collapse/fall indicator requiring verification")

    # Multi-indicator classification
    if raw_score >= 75.0 or (density_psm >= critical_psm and (compression_index >= 0.5 or occupancy_pct >= 95.0)):
        category = "CRITICAL"
        rec = (
            "Immediately review live camera feed, verify conditions visually, "
            "and dispatch authorized response personnel to manage flow and open secondary exits."
        )
    elif raw_score >= 52.0 or density_psm >= high_psm or occupancy_pct >= 85.0 or fall_detected_flag:
        category = "HIGH"
        rec = (
            "Review live camera feed immediately, prepare crowd control personnel, "
            "and verify whether intervention or medical assistance is required."
        )
    elif raw_score >= 28.0 or density_psm >= warning_psm or occupancy_pct >= 65.0:
        category = "MODERATE"
        rec = "Monitor zone closely for further density buildup or directional surges."
    else:
        category = "NORMAL"
        rec = "Normal crowd conditions. Continue automated monitoring."

    if not reasons:
        reasons.append("All crowd density, flow, and occupancy indicators within normal thresholds.")

    return RiskAssessment(
        risk_score=round(raw_score, 1),
        risk_category=category,
        indicators={
            "density_psm": round(density_psm, 3),
            "occupancy_pct": round(occupancy_pct, 1),
            "avg_flow_speed": round(avg_flow_speed, 2),
            "surge_index": round(surge_index, 2),
            "compression_index": round(compression_index, 2),
            "blocked_exit": blocked_exit_flag,
            "fall_indicator": fall_detected_flag,
        },
        reason="; ".join(reasons),
        recommended_response=rec,
        requires_human_verification=True,
    )
