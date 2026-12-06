"""Analytics, aggregations, and downloadable PDF / CSV / Excel reports."""

from __future__ import annotations

import csv
import io
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import (
    Camera,
    EmergencyAlert,
    MonitoringZone,
    OccupancyHistory,
    PeopleCountEvent,
    User,
)
from app.security import get_current_user

router = APIRouter(prefix="/api/analytics", tags=["Analytics & Reports"])


def _parse_range(start_date: Optional[str], end_date: Optional[str], range_mode: str):
    now = datetime.now(timezone.utc)
    if end_date:
        end_dt = datetime.fromisoformat(end_date).replace(hour=23, minute=59, second=59, tzinfo=timezone.utc)
    else:
        end_dt = now

    if start_date:
        start_dt = datetime.fromisoformat(start_date).replace(hour=0, minute=0, second=0, tzinfo=timezone.utc)
    else:
        days = {"hourly": 1, "daily": 7, "weekly": 30, "monthly": 90}.get(range_mode, 7)
        start_dt = end_dt - timedelta(days=days)
    return start_dt, end_dt


@router.get("/overview")
def get_analytics_overview(
    range_mode: str = Query(default="daily", pattern="^(hourly|daily|weekly|monthly)$"),
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    start_dt, end_dt = _parse_range(start_date, end_date, range_mode)

    hist = (
        db.query(OccupancyHistory)
        .filter(OccupancyHistory.timestamp >= start_dt, OccupancyHistory.timestamp <= end_dt)
        .order_by(OccupancyHistory.timestamp.asc())
        .all()
    )
    events = (
        db.query(PeopleCountEvent)
        .filter(PeopleCountEvent.timestamp >= start_dt, PeopleCountEvent.timestamp <= end_dt)
        .all()
    )
    alerts = (
        db.query(EmergencyAlert)
        .filter(EmergencyAlert.detected_at >= start_dt, EmergencyAlert.detected_at <= end_dt)
        .all()
    )
    zones = db.query(MonitoringZone).all()
    cameras = db.query(Camera).all()

    peak_occupancy = max((h.people_count for h in hist), default=0)
    avg_occupancy = round(sum(h.people_count for h in hist) / len(hist), 1) if hist else 0.0
    total_entries = sum(1 for e in events if e.event_type == "ENTRY")
    total_exits = sum(1 for e in events if e.event_type == "EXIT")

    false_alerts = sum(1 for a in alerts if a.status == "FALSE_ALARM")
    false_alert_rate = round((false_alerts / len(alerts)) * 100.0, 1) if alerts else 0.0

    # Group timeline buckets
    buckets: dict[str, dict] = defaultdict(lambda: {"people_sum": 0, "count": 0, "peak": 0, "entries": 0, "exits": 0})
    fmt = "%H:00" if range_mode == "hourly" else ("%Y-%m-%d" if range_mode in ("daily", "weekly") else "%Y-%m")
    for h in hist:
        key = h.timestamp.astimezone().strftime(fmt)
        b = buckets[key]
        b["people_sum"] += h.people_count
        b["count"] += 1
        b["peak"] = max(b["peak"], h.people_count)
    for e in events:
        key = e.timestamp.astimezone().strftime(fmt)
        if e.event_type == "ENTRY":
            buckets[key]["entries"] += 1
        else:
            buckets[key]["exits"] += 1

    time_series = [
        {
            "bucket": k,
            "avg_occupancy": round(v["people_sum"] / v["count"], 1) if v["count"] else 0,
            "peak_occupancy": v["peak"],
            "entries": v["entries"],
            "exits": v["exits"],
        }
        for k, v in sorted(buckets.items())
    ]

    # Emergency frequency by type
    freq_map: dict[str, int] = defaultdict(int)
    for a in alerts:
        freq_map[a.alert_type] += 1
    emergency_frequency = [{"type": k, "count": v} for k, v in sorted(freq_map.items(), key=lambda x: -x[1])]

    return {
        "range": {"mode": range_mode, "start": start_dt.isoformat(), "end": end_dt.isoformat()},
        "summary": {
            "peak_occupancy": peak_occupancy,
            "average_occupancy": avg_occupancy,
            "total_entries": total_entries,
            "total_exits": total_exits,
            "total_emergencies": len(alerts),
            "false_alerts": false_alerts,
            "false_alert_rate_pct": false_alert_rate,
        },
        "time_series": time_series,
        "zone_distribution": [
            {
                "zone_code": z.zone_code,
                "name": z.name,
                "current_occupancy": z.current_occupancy,
                "max_capacity": z.max_capacity,
                "density": z.current_density,
                "risk_level": z.risk_level,
            }
            for z in zones
        ],
        "emergency_frequency": emergency_frequency,
        "camera_uptime": [
            {
                "camera_code": c.camera_code,
                "name": c.name,
                "status": c.status,
                "uptime_seconds": c.uptime_seconds,
            }
            for c in cameras
        ],
    }


@router.get("/export")
def export_report(
    format: str = Query(default="csv", pattern="^(csv|pdf|xlsx)$"),
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    start_dt, end_dt = _parse_range(start_date, end_date, "daily")
    alerts = (
        db.query(EmergencyAlert)
        .filter(EmergencyAlert.detected_at >= start_dt, EmergencyAlert.detected_at <= end_dt)
        .order_by(EmergencyAlert.detected_at.desc())
        .all()
    )
    hist = (
        db.query(OccupancyHistory)
        .filter(OccupancyHistory.timestamp >= start_dt, OccupancyHistory.timestamp <= end_dt)
        .order_by(OccupancyHistory.timestamp.desc())
        .limit(500)
        .all()
    )

    if format == "csv":
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["Alert Code", "Type", "Severity", "Status", "People Detected", "Risk Score", "Title", "Detected At"])
        for a in alerts:
            writer.writerow([a.alert_code, a.alert_type, a.severity, a.status, a.people_detected, a.risk_score, a.title, a.detected_at.isoformat()])
        buf.seek(0)
        return StreamingResponse(
            iter([buf.getvalue()]),
            media_type="text/csv",
            headers={"Content-Disposition": "attachment; filename=crowdrescue_report.csv"},
        )

    if format == "xlsx":
        wb = Workbook()
        ws1 = wb.active
        ws1.title = "Emergency Alerts"
        headers = ["Alert Code", "Type", "Severity", "Status", "People Detected", "Risk Score", "Title", "Detected At"]
        ws1.append(headers)
        fill = PatternFill(start_color="0F172A", end_color="0F172A", fill_type="solid")
        for col_idx in range(1, len(headers) + 1):
            cell = ws1.cell(row=1, column=col_idx)
            cell.font = Font(bold=True, color="38BDF8")
            cell.fill = fill
        for a in alerts:
            ws1.append([a.alert_code, a.alert_type, a.severity, a.status, a.people_detected, a.risk_score, a.title, a.detected_at.isoformat()])

        ws2 = wb.create_sheet("Occupancy History")
        ws2.append(["Timestamp", "Camera ID", "People Count", "Entries", "Exits", "Occupancy %", "Density (p/m²)", "Risk Score", "Risk Level"])
        for h in hist:
            ws2.append([h.timestamp.isoformat(), h.camera_id, h.people_count, h.entries_cumulative, h.exits_cumulative, h.occupancy_pct, h.density_psm, h.risk_score, h.risk_level])

        out = io.BytesIO()
        wb.save(out)
        out.seek(0)
        return StreamingResponse(
            out,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": "attachment; filename=crowdrescue_report.xlsx"},
        )

    # PDF via ReportLab
    pdf_buf = io.BytesIO()
    doc = SimpleDocTemplate(pdf_buf, pagesize=letter)
    styles = getSampleStyleSheet()
    elements = [
        Paragraph("CrowdRescue – Intelligent Emergency Monitoring Report", styles["Title"]),
        Paragraph(f"Period: {start_dt.strftime('%Y-%m-%d')} to {end_dt.strftime('%Y-%m-%d')} UTC", styles["Normal"]),
        Spacer(1, 14),
        Paragraph(f"Total Alerts Recorded: {len(alerts)} | Occupancy Samples: {len(hist)}", styles["Heading3"]),
        Spacer(1, 10),
    ]
    table_data = [["Code", "Type", "Severity", "Status", "People", "Risk", "Timestamp"]]
    for a in alerts[:50]:
        table_data.append([
            a.alert_code,
            a.alert_type,
            a.severity,
            a.status,
            str(a.people_detected),
            str(a.risk_score),
            a.detected_at.strftime("%Y-%m-%d %H:%M"),
        ])
    if len(table_data) == 1:
        table_data.append(["-", "No alerts in range", "-", "-", "0", "0", "-"])
    tbl = Table(table_data, repeatRows=1)
    tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#38bdf8")),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.whitesmoke, colors.lightgrey]),
    ]))
    elements.append(tbl)
    doc.build(elements)
    pdf_buf.seek(0)
    return StreamingResponse(
        pdf_buf,
        media_type="application/pdf",
        headers={"Content-Disposition": "attachment; filename=crowdrescue_report.pdf"},
    )
