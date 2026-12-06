"""FastAPI application entry point for CrowdRescue."""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from jose import JWTError, jwt

from app.ai.camera_manager import SNAPSHOT_DIR, camera_manager
from app.config import get_settings
from app.database import Base, SessionLocal, engine
from app.models import Camera
from app.routers import alerts, analytics, auth, cameras, dashboard, settings_router, zones
from app.security import ALGORITHM
from app.seed import seed_database
from app.services.ws_manager import ws_broadcaster

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("crowdrescue.main")

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    ws_broadcaster.set_loop(asyncio.get_running_loop())
    logger.info("Initializing CrowdRescue database tables...")
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_database(db)
        # Resume any cameras that were marked active before restart
        active_cams = db.query(Camera).filter(Camera.is_monitoring.is_(True)).all()
        for cam in active_cams:
            camera_manager.start_camera(cam.id)
    finally:
        db.close()

    yield

    logger.info("Shutting down CrowdRescue camera workers...")
    camera_manager.stop_all()


app = FastAPI(
    title="CrowdRescue – Intelligent Emergency People Monitoring System",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/api/snapshots", StaticFiles(directory=str(SNAPSHOT_DIR)), name="snapshots")

app.include_router(auth.router)
app.include_router(dashboard.router)
app.include_router(cameras.router)
app.include_router(zones.router)
app.include_router(alerts.router)
app.include_router(analytics.router)
app.include_router(settings_router.router)


@app.get("/api/health")
def health_check():
    return {
        "status": "ok",
        "service": settings.APP_NAME,
        "active_workers": len(camera_manager.workers),
    }


@app.websocket("/ws/live")
async def websocket_live(websocket: WebSocket, token: str = ""):
    if token:
        try:
            jwt.decode(token, settings.SECRET_KEY, algorithms=[ALGORITHM])
        except JWTError:
            await websocket.close(code=1008)
            return
    await ws_broadcaster.connect(websocket)
    try:
        while True:
            # Keep connection alive and handle client pings
            msg = await websocket.receive_text()
            if msg == "ping":
                await websocket.send_text('{"type":"pong"}')
    except WebSocketDisconnect:
        ws_broadcaster.disconnect(websocket)
    except Exception:
        ws_broadcaster.disconnect(websocket)
