import asyncio
import csv
import io
import json
import logging
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import httpx
from fastapi import BackgroundTasks, FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from pydantic import BaseModel, Field

from . import __version__
from .config import Settings
from .db import READING_FIELDS, Database
from .forwarder import Forwarder, mask_url

log = logging.getLogger("ispindel")

STATIC_DIR = Path(__file__).parent / "static"
SSE_KEEPALIVE_SECONDS = 15

# iSpindel JSON key -> (column, type). Lookup is case-insensitive.
PAYLOAD_KEYS = {
    "name": ("device_name", str),
    "id": ("device_id", str),
    "angle": ("angle", float),
    "temperature": ("temperature", float),
    "temp_units": ("temp_units", str),
    "battery": ("battery", float),
    "gravity": ("gravity", float),
    "interval": ("interval", int),
    "rssi": ("rssi", int),
}


def extract_fields(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict):
        return {}
    lowered = {str(k).lower(): v for k, v in payload.items()}
    fields: dict[str, Any] = {}
    for key, (column, cast) in PAYLOAD_KEYS.items():
        value = lowered.get(key)
        if value is None:
            continue
        try:
            fields[column] = cast(value)
        except (TypeError, ValueError):
            pass
    return fields


class Broker:
    """Fan-out of live events to connected Server-Sent-Events clients."""

    def __init__(self) -> None:
        self._subscribers: set[asyncio.Queue] = set()

    def subscribe(self) -> asyncio.Queue:
        queue: asyncio.Queue = asyncio.Queue(maxsize=100)
        self._subscribers.add(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue) -> None:
        self._subscribers.discard(queue)

    def publish(self, event: str, data: dict) -> None:
        message = f"event: {event}\ndata: {json.dumps(data)}\n\n"
        for queue in list(self._subscribers):
            try:
                queue.put_nowait(message)
            except asyncio.QueueFull:
                pass


class ForwardPolicy:
    """Master switch + throttle for forwarding. Runtime changes are persisted in the DB."""

    def __init__(self, db: Database, settings: Settings) -> None:
        self._db = db
        stored = db.get_settings()
        self.enabled = stored.get("forward_enabled", str(settings.forward_enabled)) == "True"
        self.min_interval = int(stored.get("forward_min_interval", settings.forward_min_interval))
        self.last_attempt = db.last_forward_attempt()

    def as_dict(self) -> dict:
        return {"forward_enabled": self.enabled, "forward_min_interval": self.min_interval,
                "last_forward_at": self.last_attempt}

    def update(self, enabled: bool | None, min_interval: int | None) -> None:
        if enabled is not None:
            self.enabled = enabled
            self._db.set_setting("forward_enabled", str(enabled))
        if min_interval is not None:
            self.min_interval = max(0, min_interval)
            self._db.set_setting("forward_min_interval", str(self.min_interval))

    def decide(self, now: float) -> str | None:
        """Return None if this reading should be forwarded, else the reason for skipping it."""
        if not self.enabled:
            return "Master-Switch aus"
        if self.last_attempt is not None and self.min_interval:
            elapsed = now - self.last_attempt
            if elapsed < self.min_interval:
                return (f"Drosselung: letzte Sendung vor {elapsed:.0f} s, "
                        f"nächste frühestens in {self.min_interval - elapsed:.0f} s")
        # Claim the slot right away so concurrent readings don't both pass.
        self.last_attempt = now
        return None


class SettingsUpdate(BaseModel):
    forward_enabled: bool | None = None
    forward_min_interval: int | None = Field(default=None, ge=0, le=86400)


def create_app(settings: Settings | None = None,
               transport: httpx.AsyncBaseTransport | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    db = Database(settings.db_path)
    forwarder = Forwarder(settings.grainfather_url, settings.forward_timeout, transport)
    broker = Broker()
    policy = ForwardPolicy(db, settings)
    db.fail_pending_forwards("Abgebrochen: Relay wurde während der Weiterleitung neu gestartet")

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        log.info("iSpindel Relay %s – DB: %s – Grainfather: %s", __version__, settings.db_path,
                 mask_url(forwarder.url) if forwarder.enabled else "disabled")
        if forwarder.enabled:
            log.info("Forwarding %s, min. interval %d s", "ON" if policy.enabled else "OFF", policy.min_interval)
        yield
        await forwarder.aclose()
        db.close()

    app = FastAPI(title="iSpindel Relay", version=__version__, lifespan=lifespan)

    def purge() -> None:
        if settings.retention_days > 0:
            removed = db.purge_older_than(time.time() - settings.retention_days * 86400)
            if removed:
                log.info("Purged %d readings older than %d days", removed, settings.retention_days)

    async def forward_reading(reading_id: int, body: bytes, content_type: str | None) -> None:
        result = await forwarder.forward(body, content_type)
        row = db.update_forward(reading_id, status=result.status, http=result.http,
                                ms=result.ms, response=result.response)
        if row:
            broker.publish("update", row)

    @app.get("/", include_in_schema=False)
    async def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/healthz", include_in_schema=False)
    async def healthz() -> dict:
        return {"status": "ok"}

    @app.get("/api/config")
    async def get_config() -> dict:
        return {
            "version": __version__,
            "forwarding": forwarder.enabled,
            "grainfather_url": mask_url(forwarder.url) if forwarder.enabled else None,
            "retention_days": settings.retention_days,
            **policy.as_dict(),
        }

    @app.put("/api/settings")
    async def put_settings(update: SettingsUpdate) -> dict:
        policy.update(update.forward_enabled, update.forward_min_interval)
        log.info("Settings changed: forwarding %s, min. interval %d s",
                 "ON" if policy.enabled else "OFF", policy.min_interval)
        broker.publish("settings", policy.as_dict())
        return policy.as_dict()

    @app.get("/api/devices")
    async def get_devices() -> list[dict]:
        return db.devices()

    @app.get("/api/readings")
    async def get_readings(hours: float | None = 24, device: str | None = None,
                           limit: int = 20000) -> list[dict]:
        since = time.time() - hours * 3600 if hours else None
        return db.readings(since=since, device=device, limit=min(limit, 100000))

    @app.get("/api/readings.csv")
    async def get_readings_csv(hours: float | None = None, device: str | None = None) -> Response:
        since = time.time() - hours * 3600 if hours else None
        rows = db.readings(since=since, device=device, limit=1_000_000)
        columns = ["id", "received_at", "remote_addr", *READING_FIELDS,
                   "fwd_status", "fwd_http", "fwd_ms", "fwd_response", "raw"]
        buffer = io.StringIO()
        writer = csv.writer(buffer, delimiter=";")
        writer.writerow(columns)
        for row in rows:
            row["received_at"] = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(row["received_at"]))
            writer.writerow([row.get(c) for c in columns])
        return Response(buffer.getvalue(), media_type="text/csv",
                        headers={"Content-Disposition": 'attachment; filename="ispindel.csv"'})

    @app.get("/api/events")
    async def events(request: Request) -> StreamingResponse:
        queue = broker.subscribe()

        async def stream():
            try:
                yield "retry: 5000\n\n"
                while not await request.is_disconnected():
                    try:
                        yield await asyncio.wait_for(queue.get(), SSE_KEEPALIVE_SECONDS)
                    except asyncio.TimeoutError:
                        yield ": keepalive\n\n"
            finally:
                broker.unsubscribe(queue)

        return StreamingResponse(stream(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    # The iSpindel "HTTP" service posts JSON to whatever path is configured on the
    # device, so accept any path.
    @app.post("/{path:path}")
    async def ingest(path: str, request: Request, background: BackgroundTasks) -> JSONResponse:
        body = await request.body()
        raw = body.decode("utf-8", errors="replace")
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            payload = None
            log.warning("Received non-JSON payload on /%s: %.200s", path, raw)

        fields = extract_fields(payload)
        now = time.time()
        if not forwarder.enabled:
            fwd_status, skip_reason = "disabled", None
        else:
            skip_reason = policy.decide(now)
            fwd_status = "skipped" if skip_reason else "pending"
        row = db.insert_reading(
            received_at=now,
            remote_addr=request.client.host if request.client else None,
            path="/" + path,
            raw=raw,
            fields=fields,
            fwd_status=fwd_status,
            fwd_response=skip_reason,
        )
        log.info("Reading #%d from %s: RSSI=%s gravity=%s temp=%s battery=%s – forward: %s",
                 row["id"], fields.get("device_name"), fields.get("rssi"), fields.get("gravity"),
                 fields.get("temperature"), fields.get("battery"), skip_reason or fwd_status)
        broker.publish("reading", row)
        if fwd_status == "pending":
            broker.publish("settings", policy.as_dict())

        # Answer the iSpindel right away so it can go back to sleep; forward afterwards.
        if fwd_status == "pending":
            background.add_task(forward_reading, row["id"], body, request.headers.get("content-type"))
        background.add_task(purge)
        return JSONResponse({"status": "ok", "id": row["id"]})

    return app
