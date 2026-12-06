"""WebSocket connection manager for real-time dashboard and browser push updates."""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any, Dict, Set

from fastapi import WebSocket

logger = logging.getLogger("crowdrescue.ws")


class WebSocketBroadcaster:
    """Thread-safe WebSocket hub pushing live telemetry and emergency alerts."""

    def __init__(self) -> None:
        self.active_connections: Set[WebSocket] = set()
        self.loop: asyncio.AbstractEventLoop | None = None

    def set_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self.loop = loop

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        self.active_connections.add(websocket)
        logger.info("WebSocket client connected (total=%d)", len(self.active_connections))

    def disconnect(self, websocket: WebSocket) -> None:
        self.active_connections.discard(websocket)
        logger.info("WebSocket client disconnected (total=%d)", len(self.active_connections))

    async def broadcast(self, payload: Dict[str, Any]) -> None:
        if not self.active_connections:
            return
        message = json.dumps(payload, default=str)
        dead: list[WebSocket] = []
        for ws in list(self.active_connections):
            try:
                await ws.send_text(message)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.active_connections.discard(ws)

    def publish_event_threadsafe(self, payload: Dict[str, Any]) -> None:
        """Called from camera worker threads to push onto the FastAPI asyncio loop."""
        if self.loop is None or self.loop.is_closed():
            return
        try:
            asyncio.run_coroutine_threadsafe(self.broadcast(payload), self.loop)
        except Exception as exc:
            logger.debug("WS broadcast skipped: %s", exc)


ws_broadcaster = WebSocketBroadcaster()
