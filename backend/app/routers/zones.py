"""Locations and polygon-based Monitoring Zones CRUD endpoints."""

from __future__ import annotations

from typing import List

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Location, MonitoringZone, User
from app.schemas import LocationCreate, LocationOut, LocationUpdate, ZoneCreate, ZoneOut, ZoneUpdate
from app.security import get_client_ip, get_current_user, record_audit_log, require_roles

router = APIRouter(prefix="/api", tags=["Locations & Monitoring Zones"])


# --- Locations ---
@router.get("/locations", response_model=List[LocationOut])
def list_locations(_: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return db.query(Location).order_by(Location.id).all()


@router.post("/locations", response_model=LocationOut, status_code=status.HTTP_201_CREATED)
def create_location(
    payload: LocationCreate,
    request: Request,
    current_user: User = Depends(require_roles("SUPER_ADMIN", "ADMINISTRATOR")),
    db: Session = Depends(get_db),
):
    if db.query(Location).filter(Location.name == payload.name.strip()).first():
        raise HTTPException(status_code=400, detail="Location name already exists")
    loc = Location(
        name=payload.name.strip(),
        category=payload.category,
        address_summary=payload.address_summary,
        total_capacity=payload.total_capacity,
    )
    db.add(loc)
    db.flush()
    record_audit_log(
        db,
        action="LOCATION_CREATED",
        resource_type="Location",
        resource_id=str(loc.id),
        user=current_user,
        ip_address=get_client_ip(request),
    )
    db.commit()
    db.refresh(loc)
    return loc


@router.patch("/locations/{location_id}", response_model=LocationOut)
def update_location(
    location_id: int,
    payload: LocationUpdate,
    request: Request,
    current_user: User = Depends(require_roles("SUPER_ADMIN", "ADMINISTRATOR")),
    db: Session = Depends(get_db),
):
    loc = db.query(Location).filter(Location.id == location_id).first()
    if not loc:
        raise HTTPException(status_code=404, detail="Location not found")
    for field in ("name", "category", "address_summary", "total_capacity", "is_active"):
        val = getattr(payload, field)
        if val is not None:
            setattr(loc, field, val)
    record_audit_log(
        db,
        action="LOCATION_UPDATED",
        resource_type="Location",
        resource_id=str(loc.id),
        user=current_user,
        ip_address=get_client_ip(request),
    )
    db.commit()
    db.refresh(loc)
    return loc


# --- Monitoring Zones ---
@router.get("/zones", response_model=List[ZoneOut])
def list_zones(_: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return db.query(MonitoringZone).order_by(MonitoringZone.id).all()


@router.post("/zones", response_model=ZoneOut, status_code=status.HTTP_201_CREATED)
def create_zone(
    payload: ZoneCreate,
    request: Request,
    current_user: User = Depends(require_roles("SUPER_ADMIN", "ADMINISTRATOR")),
    db: Session = Depends(get_db),
):
    if db.query(MonitoringZone).filter(MonitoringZone.zone_code == payload.zone_code.strip()).first():
        raise HTTPException(status_code=400, detail="Zone code already exists")
    if not db.query(Location).filter(Location.id == payload.location_id).first():
        raise HTTPException(status_code=404, detail="Location not found")

    zone = MonitoringZone(
        zone_code=payload.zone_code.strip(),
        name=payload.name.strip(),
        location_id=payload.location_id,
        camera_id=payload.camera_id,
        area_sqm=payload.area_sqm,
        max_capacity=payload.max_capacity,
        polygon_json=payload.polygon_json,
        density_warning_threshold=payload.density_warning_threshold,
        density_high_threshold=payload.density_high_threshold,
        density_critical_threshold=payload.density_critical_threshold,
    )
    db.add(zone)
    db.flush()
    record_audit_log(
        db,
        action="ZONE_CREATED",
        resource_type="MonitoringZone",
        resource_id=str(zone.id),
        user=current_user,
        ip_address=get_client_ip(request),
    )
    db.commit()
    db.refresh(zone)
    return zone


@router.patch("/zones/{zone_id}", response_model=ZoneOut)
def update_zone(
    zone_id: int,
    payload: ZoneUpdate,
    request: Request,
    current_user: User = Depends(require_roles("SUPER_ADMIN", "ADMINISTRATOR")),
    db: Session = Depends(get_db),
):
    zone = db.query(MonitoringZone).filter(MonitoringZone.id == zone_id).first()
    if not zone:
        raise HTTPException(status_code=404, detail="Zone not found")

    for field in (
        "name",
        "location_id",
        "camera_id",
        "area_sqm",
        "max_capacity",
        "polygon_json",
        "density_warning_threshold",
        "density_high_threshold",
        "density_critical_threshold",
        "is_active",
    ):
        val = getattr(payload, field)
        if val is not None:
            setattr(zone, field, val)

    record_audit_log(
        db,
        action="ZONE_UPDATED",
        resource_type="MonitoringZone",
        resource_id=str(zone.id),
        user=current_user,
        ip_address=get_client_ip(request),
    )
    db.commit()
    db.refresh(zone)
    return zone


@router.delete("/zones/{zone_id}")
def delete_zone(
    zone_id: int,
    request: Request,
    current_user: User = Depends(require_roles("SUPER_ADMIN", "ADMINISTRATOR")),
    db: Session = Depends(get_db),
):
    zone = db.query(MonitoringZone).filter(MonitoringZone.id == zone_id).first()
    if not zone:
        raise HTTPException(status_code=404, detail="Zone not found")
    db.delete(zone)
    record_audit_log(
        db,
        action="ZONE_DELETED",
        resource_type="MonitoringZone",
        resource_id=str(zone_id),
        user=current_user,
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"message": "Monitoring zone deleted"}
