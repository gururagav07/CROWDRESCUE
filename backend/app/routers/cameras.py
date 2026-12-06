"""Live AI camera CRUD, control, webcam discovery, MJPEG streaming, and telemetry."""

from __future__ import annotations

import asyncio
from typing import List, Optional

import cv2
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import Response, StreamingResponse
from jose import JWTError, jwt
from sqlalchemy.orm import Session

from app.ai.camera_manager import camera_manager
from app.config import get_settings
from app.database import get_db
from app.models import Camera, Location, User
from app.schemas import CameraCreate, CameraOut, CameraUpdate
from app.security import ALGORITHM, get_client_ip, get_current_user, record_audit_log, require_roles

router = APIRouter(prefix="/api/cameras", tags=["AI Cameras"])


def _verify_query_or_header_token(request: Request, token: Optional[str]) -> None:
    """Verify JWT passed either via Authorization header or ?token= for <img> MJPEG streams."""
    settings = get_settings()
    raw = token
    if not raw:
        auth = request.headers.get("Authorization", "")
        if auth.lower().startswith("bearer "):
            raw = auth.split(" ", 1)[1].strip()
    if not raw:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing authentication token")
    try:
        jwt.decode(raw, settings.SECRET_KEY, algorithms=[ALGORITHM])
    except JWTError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")


@router.get("", response_model=List[CameraOut])
def list_cameras(
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return db.query(Camera).order_by(Camera.id).all()


@router.get("/discover/webcams")
def discover_webcams(_: User = Depends(get_current_user)):
    """Probe local USB camera indices 0..3 using OpenCV."""
    found = []
    for idx in range(4):
        cap = cv2.VideoCapture(idx, cv2.CAP_DSHOW)
        if not cap.isOpened():
            cap.release()
            cap = cv2.VideoCapture(idx)
        if cap.isOpened():
            w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 640)
            h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 480)
            found.append({"index": idx, "uri": str(idx), "label": f"USB Webcam #{idx} ({w}x{h})"})
        cap.release()
    return {"webcams": found}


@router.post("", response_model=CameraOut, status_code=status.HTTP_201_CREATED)
def create_camera(
    payload: CameraCreate,
    request: Request,
    current_user: User = Depends(require_roles("SUPER_ADMIN", "ADMINISTRATOR")),
    db: Session = Depends(get_db),
):
    if db.query(Camera).filter(Camera.camera_code == payload.camera_code.strip()).first():
        raise HTTPException(status_code=400, detail="Camera code already exists")
    if not db.query(Location).filter(Location.id == payload.location_id).first():
        raise HTTPException(status_code=404, detail="Location not found")

    cam = Camera(
        camera_code=payload.camera_code.strip(),
        name=payload.name.strip(),
        location_id=payload.location_id,
        source_type=payload.source_type.upper(),
        source_uri=payload.source_uri.strip(),
        fps_target=payload.fps_target,
        confidence_threshold=payload.confidence_threshold,
        entry_line_json=payload.entry_line_json
        or {"x1": 0.1, "y1": 0.55, "x2": 0.9, "y2": 0.55, "entry_direction": "DOWN"},
        status="STOPPED",
        is_monitoring=False,
    )
    db.add(cam)
    db.flush()
    record_audit_log(
        db,
        action="CAMERA_CREATED",
        resource_type="Camera",
        resource_id=str(cam.id),
        details={"camera_code": cam.camera_code, "source_type": cam.source_type},
        user=current_user,
        ip_address=get_client_ip(request),
    )
    db.commit()
    db.refresh(cam)
    return cam


@router.patch("/{camera_id}", response_model=CameraOut)
def update_camera(
    camera_id: int,
    payload: CameraUpdate,
    request: Request,
    current_user: User = Depends(require_roles("SUPER_ADMIN", "ADMINISTRATOR")),
    db: Session = Depends(get_db),
):
    cam = db.query(Camera).filter(Camera.id == camera_id).first()
    if not cam:
        raise HTTPException(status_code=404, detail="Camera not found")

    for field in ("name", "location_id", "source_type", "source_uri", "fps_target", "confidence_threshold", "entry_line_json"):
        val = getattr(payload, field)
        if val is not None:
            setattr(cam, field, val)

    record_audit_log(
        db,
        action="CAMERA_UPDATED",
        resource_type="Camera",
        resource_id=str(cam.id),
        user=current_user,
        ip_address=get_client_ip(request),
    )
    db.commit()
    db.refresh(cam)
    return cam


@router.delete("/{camera_id}")
def delete_camera(
    camera_id: int,
    request: Request,
    current_user: User = Depends(require_roles("SUPER_ADMIN", "ADMINISTRATOR")),
    db: Session = Depends(get_db),
):
    cam = db.query(Camera).filter(Camera.id == camera_id).first()
    if not cam:
        raise HTTPException(status_code=404, detail="Camera not found")
    camera_manager.stop_camera(camera_id)
    db.delete(cam)
    record_audit_log(
        db,
        action="CAMERA_DELETED",
        resource_type="Camera",
        resource_id=str(camera_id),
        user=current_user,
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"message": "Camera removed"}


@router.post("/{camera_id}/start")
def start_camera(
    camera_id: int,
    request: Request,
    current_user: User = Depends(require_roles("SUPER_ADMIN", "ADMINISTRATOR", "OPERATOR")),
    db: Session = Depends(get_db),
):
    cam = db.query(Camera).filter(Camera.id == camera_id).first()
    if not cam:
        raise HTTPException(status_code=404, detail="Camera not found")
    cam.is_monitoring = True
    cam.status = "CONNECTING"
    cam.last_error = None
    record_audit_log(
        db,
        action="CAMERA_STARTED",
        resource_type="Camera",
        resource_id=str(cam.id),
        user=current_user,
        ip_address=get_client_ip(request),
    )
    db.commit()
    camera_manager.start_camera(camera_id)
    return {"message": f"Camera {cam.camera_code} monitoring started", "status": "CONNECTING"}


@router.post("/{camera_id}/stop")
def stop_camera(
    camera_id: int,
    request: Request,
    current_user: User = Depends(require_roles("SUPER_ADMIN", "ADMINISTRATOR", "OPERATOR")),
    db: Session = Depends(get_db),
):
    cam = db.query(Camera).filter(Camera.id == camera_id).first()
    if not cam:
        raise HTTPException(status_code=404, detail="Camera not found")
    cam.is_monitoring = False
    cam.status = "STOPPED"
    record_audit_log(
        db,
        action="CAMERA_STOPPED",
        resource_type="Camera",
        resource_id=str(cam.id),
        user=current_user,
        ip_address=get_client_ip(request),
    )
    db.commit()
    camera_manager.stop_camera(camera_id)
    return {"message": f"Camera {cam.camera_code} monitoring stopped", "status": "STOPPED"}


@router.post("/{camera_id}/heatmap-toggle")
def toggle_heatmap(
    camera_id: int,
    enabled: bool = True,
    _: User = Depends(get_current_user),
):
    camera_manager.set_heatmap_overlay(camera_id, enabled)
    return {"camera_id": camera_id, "heatmap_overlay": enabled}


@router.get("/{camera_id}/telemetry")
def get_camera_telemetry(
    camera_id: int,
    _: User = Depends(get_current_user),
):
    t = camera_manager.get_telemetry(camera_id)
    return t or {"camera_id": camera_id, "status": "STOPPED", "people_detected": 0}


@router.get("/{camera_id}/frame")
def get_camera_frame(
    camera_id: int,
    request: Request,
    heatmap: bool = False,
    token: Optional[str] = Query(default=None),
):
    _verify_query_or_header_token(request, token)
    jpg = camera_manager.get_latest_jpeg(camera_id, heatmap_only=heatmap)
    if not jpg:
        raise HTTPException(status_code=404, detail="No active frame available")
    return Response(content=jpg, media_type="image/jpeg")


@router.get("/{camera_id}/stream")
async def stream_camera_mjpeg(
    camera_id: int,
    request: Request,
    heatmap: bool = False,
    token: Optional[str] = Query(default=None),
):
    _verify_query_or_header_token(request, token)

    async def _frame_generator():
        while True:
            if await request.is_disconnected():
                break
            jpg = camera_manager.get_latest_jpeg(camera_id, heatmap_only=heatmap)
            if jpg:
                yield (
                    b"--frame\r\n"
                    b"Content-Type: image/jpeg\r\n\r\n" + jpg + b"\r\n"
                )
            await asyncio.sleep(0.08)

    return StreamingResponse(_frame_generator(), media_type="multipart/x-mixed-replace; boundary=frame")
