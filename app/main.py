"""FastAPI app: ingest of iSpindel posts, forwarding policy, dashboard API and live events (SSE)."""

import asyncio
import csv
import io
import json
import logging
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Any, Literal

import httpx
from fastapi import BackgroundTasks, FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from pydantic import BaseModel, Field, StringConstraints, model_validator

from . import __version__
from .config import Settings
from .db import READING_FIELDS, VIEW_ACTIVE, VIEW_ALL, Database, View
from .forwarder import Forwarder, mask_url
from .gravity import (MAX_CALIBRATION_POINTS, MAX_FORMULA_CHARS, GravityPolicy, compile_formula,
                      fit_polynomial, format_polynomial, hampel, plato_to_sg, sg_to_plato, temp_correct)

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
                # Slow client: drop its backlog and tell it to reload instead of silently losing events.
                while not queue.empty():
                    queue.get_nowait()
                queue.put_nowait("event: resync\ndata: {}\n\n")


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
    gravity_mode: Literal["device", "formula"] | None = None
    gravity_formula: str | None = Field(default=None, max_length=MAX_FORMULA_CHARS)
    grainfather_unit: Literal["SG", "P"] | None = None
    display_unit: Literal["SG", "P"] | None = None     # dashboard only
    temp_compensation: bool | None = None


# Plausible reference values; outside these the value was most likely typed in the wrong unit.
SG_RANGE = (0.95, 1.2)
PLATO_RANGE = (0.0, 40.0)


def check_gravity(value: float, unit: str, what: str) -> float:
    """Raise a German validation message if a typed-in gravity is implausible; return it as SG."""
    lo, hi = SG_RANGE if unit == "SG" else PLATO_RANGE
    if not lo <= value <= hi:
        label = "SG" if unit == "SG" else "°P"
        de = lambda v: f"{v:g}".replace(".", ",")  # noqa: E731 - German decimal comma for the UI
        raise ValueError(f"{what} {de(value)} {label} liegt außerhalb von {de(lo)}–{de(hi)} {label}")
    return plato_to_sg(value) if unit == "P" else value


class CalibrationPoint(BaseModel):
    tilt: float = Field(ge=0, le=90)
    value: float                              # reading as taken (hydrometer in the liquid at `temp`)
    unit: Literal["SG", "P"] = "SG"
    note: str = Field(default="", max_length=100)
    temp: float | None = Field(default=None, ge=-10, le=100)   # °C of the liquid, from the iSpindel; None = 20 °C

    @model_validator(mode="after")
    def plausible_value(self) -> "CalibrationPoint":
        check_gravity(self.value, self.unit, "Referenzwert")
        return self

    def sg(self) -> float:
        return check_gravity(self.value, self.unit, "Referenzwert")



class Calibration(BaseModel):
    points: list[CalibrationPoint] = Field(max_length=MAX_CALIBRATION_POINTS)


class FitRequest(Calibration):
    degree: int = Field(default=2, ge=1, le=3)


class Selection(BaseModel):
    """Readings of one view (active / all / brew id) in a time window, optionally of one device."""
    since: float | None = None
    until: float | None = None
    device: str | None = None
    view: str = VIEW_ACTIVE


class DeleteRequest(Selection):
    expected_count: int | None = None    # count the user confirmed; a different count is rejected (409)


# Leading/trailing blanks are stripped; a blank name is rejected (422).
BrewName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class AssignRequest(Selection):
    batch_id: int | None = None          # None + no new_batch_name = remove the assignment
    new_batch_name: BrewName | None = None
    archive: bool = False                # archive the target brew afterwards


class BatchCreate(BaseModel):
    name: BrewName
    current: bool = False


class BatchUpdate(BaseModel):
    name: BrewName | None = None
    archived: bool | None = None
    current: bool | None = None
    og_mode: Literal["auto", "manual"] | None = None
    og: float | None = None                  # manual original gravity, in og_unit (stored as SG)
    og_unit: Literal["SG", "P"] = "SG"

    @model_validator(mode="after")
    def plausible_og(self) -> "BatchUpdate":
        if self.og is not None:
            check_gravity(self.og, self.og_unit, "Stammwürze")
        return self

    def og_sg(self) -> float | None:
        return None if self.og is None else check_gravity(self.og, self.og_unit, "Stammwürze")


class FlagItem(BaseModel):
    id: int
    flag: Literal["ignored", "corrected"] | None = None   # None removes the mark
    gravity: float | None = None                        # corrected value in unit (flag = corrected)
    unit: Literal["SG", "P"] = "SG"

    @model_validator(mode="after")
    def plausible_gravity(self) -> "FlagItem":
        if self.flag == "corrected":
            if self.gravity is None:
                raise ValueError("Korrekturwert fehlt")
            check_gravity(self.gravity, self.unit, "Korrekturwert")
        return self

    def sg(self) -> float | None:
        return check_gravity(self.gravity, self.unit, "Korrekturwert") if self.flag == "corrected" else None


class FlagRequest(BaseModel):
    items: list[FlagItem] = Field(min_length=1, max_length=1000)


class IdsRequest(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=1000)


class ForwardNow(BaseModel):
    device: str | None = None


class FormulaPreview(BaseModel):
    formula: str = Field(max_length=MAX_FORMULA_CHARS)
    angle: float
    temperature: float | None = None
    temp_units: str | None = None


def parse_view(view: str) -> View:
    if view in (VIEW_ACTIVE, VIEW_ALL):
        return view
    try:
        return int(view)
    except ValueError:
        raise HTTPException(422, f"Unbekannte Ansicht {view!r}") from None


def create_app(settings: Settings | None = None,
               transport: httpx.AsyncBaseTransport | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    db = Database(settings.db_path)
    forwarder = Forwarder(settings.grainfather_url, settings.forward_timeout, transport)
    broker = Broker()
    policy = ForwardPolicy(db, settings)
    gravity = GravityPolicy(db, settings.gravity_formula, settings.grainfather_unit)

    # Brew (Sud) that new readings are assigned to.
    def current_batch_id() -> int | None:
        value = db.get_settings().get("current_batch_id", "")
        return int(value) if value else None

    def set_current_batch(batch_id: int | None) -> None:
        db.set_setting("current_batch_id", "" if batch_id is None else str(batch_id))

    def batches_state() -> dict:
        return {"batches": db.batches(), "current_batch_id": current_batch_id()}

    def get_batch(batch_id: int) -> dict:
        batch = db.batch(batch_id)
        if batch is None:
            raise HTTPException(404, "Sud nicht gefunden")
        return batch

    def data_changed() -> dict:
        state = batches_state()
        broker.publish("reload", state)
        return state

    db.fail_pending_forwards("Abgebrochen: Relay wurde während der Weiterleitung neu gestartet")

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        log.info("iSpindel Relay %s – DB: %s – Grainfather: %s", __version__, settings.db_path,
                 mask_url(forwarder.url) if forwarder.enabled else "disabled")
        if forwarder.enabled:
            log.info("Forwarding %s, min. interval %d s", "ON" if policy.enabled else "OFF", policy.min_interval)
        log.info("Gravity: %s, sent to Grainfather as %s",
                 f"own formula {gravity.formula_text}" if gravity.mode == "formula" else "iSpindel value",
                 gravity.unit)
        yield
        await forwarder.aclose()
        db.close()

    app = FastAPI(title="iSpindel Relay", version=__version__, lifespan=lifespan)

    def purge() -> None:
        if settings.retention_days > 0:
            removed = db.purge_older_than(time.time() - settings.retention_days * 86400)
            if removed:
                log.info("Purged %d readings older than %d days", removed, settings.retention_days)

    async def forward_reading(reading_id: int, body: bytes, content_type: str | None) -> dict | None:
        result = await forwarder.forward(body, content_type)
        row = db.update_forward(reading_id, status=result.status, http=result.http,
                                ms=result.ms, response=result.response)
        if row:
            broker.publish("update", row)
        return row

    @app.get("/", include_in_schema=False)
    async def index() -> FileResponse:
        # no-cache: the browser revalidates (ETag), so a new version shows up right after a deployment
        return FileResponse(STATIC_DIR / "index.html", headers={"Cache-Control": "no-cache"})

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
            **gravity.as_dict(),
            "last_forward": db.last_forward(),
        }

    @app.put("/api/settings")
    async def put_settings(update: SettingsUpdate) -> JSONResponse:
        try:
            gravity.update(update.gravity_formula, update.grainfather_unit, update.gravity_mode,
                           update.display_unit, update.temp_compensation)
        except ValueError as exc:
            return JSONResponse({"detail": str(exc)}, status_code=422)
        policy.update(update.forward_enabled, update.forward_min_interval)
        log.info("Settings changed: forwarding %s, min. interval %d s, gravity %s, formula %r, unit %s, "
                 "display %s, compensation @20 °C %s", "ON" if policy.enabled else "OFF", policy.min_interval, gravity.mode,
                 gravity.formula_text, gravity.unit, gravity.display_unit, "ON" if gravity.temp_comp else "OFF")
        current = {**policy.as_dict(), **gravity.as_dict()}
        broker.publish("settings", current)
        return JSONResponse(current)

    @app.post("/api/gravity/preview")
    async def preview_gravity(req: FormulaPreview) -> JSONResponse:
        try:
            raw = compile_formula(req.formula)(req.angle, req.temperature)
        except ValueError as exc:
            return JSONResponse({"detail": str(exc)}, status_code=422)
        sg = gravity.compensate(raw, req.temperature, req.temp_units)   # what would be stored and sent
        return JSONResponse({"sg": sg, "plato": sg_to_plato(sg), "raw_sg": raw, "compensated": sg != raw})

    @app.get("/api/gravity/calibration")
    async def get_calibration() -> dict:
        return {"points": gravity.calibration}

    @app.put("/api/gravity/calibration")
    async def put_calibration(req: Calibration) -> dict:
        gravity.set_calibration([pt.model_dump(exclude_none=True) for pt in req.points])
        return {"points": gravity.calibration}

    # The reading and the iSpindel are in the same liquid at the same temperature, so the formula is fitted to the
    # reading as it is (like everywhere else, the formula gives uncorrected values). sg20/fit20 are the same values
    # corrected to 20 °C with the point's temperature, for display.
    @app.post("/api/gravity/fit")
    async def fit_gravity(req: FitRequest) -> JSONResponse:
        try:
            coefficients = fit_polynomial([(pt.tilt, pt.sg()) for pt in req.points], req.degree)
        except ValueError as exc:
            return JSONResponse({"detail": str(exc)}, status_code=422)
        formula = format_polynomial(coefficients)
        fitted = compile_formula(formula)   # evaluate the rounded formula the user will actually get
        residuals = []
        for pt in req.points:
            sg, fit = pt.sg(), fitted(pt.tilt)
            residuals.append({"tilt": pt.tilt, "sg": sg, "fit": fit, "delta": fit - sg,
                              "sg20": temp_correct(sg, pt.temp), "fit20": temp_correct(fit, pt.temp)})
        rmse = (sum(r["delta"] ** 2 for r in residuals) / len(residuals)) ** 0.5
        return JSONResponse({"formula": formula, "coefficients": coefficients, "residuals": residuals, "rmse": rmse})

    # Manual send: the newest reading, converted with the current formula/unit, regardless of
    # master switch and throttle. Counts as a send attempt for the throttle.
    @app.post("/api/forward/now")
    async def forward_now(req: ForwardNow) -> JSONResponse:
        if not forwarder.enabled:
            return JSONResponse({"detail": "GRAINFATHER_URL ist nicht gesetzt"}, status_code=409)
        row = db.latest_reading(req.device)
        if row is None:
            return JSONResponse({"detail": "Noch kein Datensatz zum Senden"}, status_code=404)
        try:
            payload = json.loads(row["raw"])
        except json.JSONDecodeError:
            payload = None
        if not isinstance(payload, dict):
            return JSONResponse({"detail": "Letzter Datensatz ist kein iSpindel-JSON"}, status_code=422)
        converted = gravity.convert(payload, row["raw"].encode(), extract_fields(payload))
        policy.last_attempt = time.time()
        broker.publish("settings", policy.as_dict())
        broker.publish("update", db.prepare_resend(row["id"], gravity_corr=converted.gravity_sg,
                                                   fwd_payload=converted.body.decode("utf-8", errors="replace")))
        log.info("Manual send of reading #%d", row["id"])
        return JSONResponse(await forward_reading(row["id"], converted.body, "application/json"))

    @app.get("/api/devices")
    async def get_devices() -> list[dict]:
        return db.devices()

    @app.get("/api/readings")
    async def get_readings(hours: float | None = 24, device: str | None = None, view: str = VIEW_ACTIVE,
                           limit: int = Query(20000, ge=1, le=100000)) -> list[dict]:
        since = time.time() - hours * 3600 if hours else None
        return db.readings(since=since, device=device, view=parse_view(view), limit=limit)

    @app.get("/api/readings.csv")
    async def get_readings_csv(hours: float | None = None, device: str | None = None,
                               view: str = VIEW_ACTIVE) -> Response:
        since = time.time() - hours * 3600 if hours else None
        rows = db.readings(since=since, device=device, view=parse_view(view), limit=1_000_000)
        columns = ["id", "received_at", "remote_addr", "batch_id", *READING_FIELDS, "flag", "gravity_corrected",
                   "fwd_status", "fwd_http", "fwd_ms", "fwd_response", "fwd_payload", "raw"]
        buffer = io.StringIO()
        writer = csv.writer(buffer, delimiter=";")
        writer.writerow(columns)
        for row in rows:
            row["received_at"] = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(row["received_at"]))
            writer.writerow([row.get(c) for c in columns])
        return Response(buffer.getvalue(), media_type="text/csv",
                        headers={"Content-Disposition": 'attachment; filename="ispindel.csv"'})

    @app.delete("/api/readings/{reading_id}")
    async def delete_reading(reading_id: int) -> dict:
        if not db.delete_reading(reading_id):
            raise HTTPException(404, "Datensatz nicht gefunden")
        log.info("Deleted reading #%d", reading_id)
        return {"deleted": 1, **data_changed()}

    @app.post("/api/readings/delete")
    async def delete_reading_ids(req: IdsRequest) -> dict:
        deleted = db.delete_reading_ids(req.ids)
        log.info("Deleted %d readings by id", deleted)
        return {"deleted": deleted, **data_changed()}

    # Flags keep the original values: "ignored" leaves a reading out of all calculations, "corrected" replaces its
    # gravity in display and calculations. What was already forwarded to Grainfather is not touched.
    @app.post("/api/readings/flags")
    async def flag_readings(req: FlagRequest) -> dict:
        changed = db.set_flags([(item.id, item.flag, item.sg()) for item in req.items])
        if not changed:
            raise HTTPException(404, "Datensatz nicht gefunden")
        log.info("Flagged %d readings (%s)", changed, ", ".join(sorted({str(i.flag) for i in req.items})))
        return {"changed": changed, **data_changed()}

    # Outlier candidates (Hampel filter) in the gravity of a selection (stored values, SG @20 °C with the compensation
    # on). value/expected are in the scale the chart shows and a correction replaces; deviation = value - expected (SG).
    @app.post("/api/outliers")
    async def find_outliers(sel: Selection) -> dict:
        rows = db.gravity_series(**selection_args(sel))
        candidates = []
        for i, expected in hampel([r["gravity"] for r in rows]):
            r = rows[i]
            candidates.append({"id": r["id"], "received_at": r["received_at"], "value": r["gravity"],
                               "expected": expected, "deviation": r["gravity"] - expected})
        return {"checked": len(rows), "candidates": candidates}

    def selection_args(sel: Selection) -> dict:
        return {"since": sel.since, "until": sel.until, "device": sel.device or None, "view": parse_view(sel.view)}

    @app.post("/api/selection/count")
    async def count_selection(sel: Selection) -> dict:
        return db.count_readings(**selection_args(sel))

    @app.post("/api/selection/assign")
    async def assign_selection(req: AssignRequest) -> dict:
        args = selection_args(req)
        batch_id = req.batch_id
        if req.new_batch_name:
            batch_id = db.create_batch(req.new_batch_name)
        elif batch_id is not None:
            get_batch(batch_id)
        elif req.archive:
            raise HTTPException(422, "Zum Archivieren einen Sud wählen oder anlegen")
        moved = db.assign_readings(batch_id, **args)
        if req.archive:
            db.update_batch(batch_id, archived=True)
            if current_batch_id() == batch_id:
                set_current_batch(None)
        log.info("Assigned %d readings to brew %s%s", moved, batch_id, " (archived)" if req.archive else "")
        return {"moved": moved, "batch_id": batch_id, **data_changed()}

    def selection_args_confirmed(sel: DeleteRequest) -> dict:
        args = selection_args(sel)
        if sel.expected_count is not None:
            count = db.count_readings(**args)["count"]
            if count != sel.expected_count:
                raise HTTPException(409, f"Die Auswahl umfasst inzwischen {count} statt {sel.expected_count} "
                                         "Datensätze – bitte erneut prüfen und bestätigen")
        return args

    @app.post("/api/selection/delete")
    async def delete_selection(sel: DeleteRequest) -> dict:
        deleted = db.delete_readings(**selection_args_confirmed(sel))
        log.info("Deleted %d readings (%s)", deleted, sel.model_dump())
        return {"deleted": deleted, **data_changed()}

    # Gravity of existing readings with the current source, formula and compensation, e.g. after a new calibration.
    @app.post("/api/selection/recalculate")
    async def recalculate_selection(sel: DeleteRequest) -> dict:
        done, skipped = db.recalculate_gravity(gravity.compute, **selection_args_confirmed(sel))
        log.info("Recalculated gravity of %d readings, %d skipped (%s)", done, skipped, sel.model_dump())
        return {"recalculated": done, "skipped": skipped, **data_changed()}

    @app.get("/api/batches")
    async def get_batches() -> dict:
        return batches_state()

    @app.post("/api/batches")
    async def create_batch(req: BatchCreate) -> dict:
        batch_id = db.create_batch(req.name)
        if req.current:
            set_current_batch(batch_id)
        return {"batch_id": batch_id, **data_changed()}

    @app.patch("/api/batches/{batch_id}")
    async def update_batch(batch_id: int, req: BatchUpdate) -> dict:
        batch = get_batch(batch_id)
        if req.og_mode == "manual" and req.og is None and batch["og_manual"] is None:
            raise HTTPException(422, "Bitte eine Stammwürze eingeben")
        db.update_batch(batch_id, name=req.name, archived=req.archived, og_mode=req.og_mode, og_manual=req.og_sg())
        if req.current is True:
            db.update_batch(batch_id, archived=False)
            set_current_batch(batch_id)
        elif (req.current is False or req.archived) and current_batch_id() == batch_id:
            set_current_batch(None)
        return data_changed()

    @app.delete("/api/batches/{batch_id}")
    async def delete_batch(batch_id: int, with_readings: bool = False) -> dict:
        get_batch(batch_id)
        affected = db.delete_batch(batch_id, with_readings=with_readings)
        if current_batch_id() == batch_id:
            set_current_batch(None)
        log.info("Deleted brew %d, %d readings %s", batch_id, affected, "deleted" if with_readings else "kept")
        return {"affected": affected, **data_changed()}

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
                        # A real event, not a comment: the client uses it to detect dead connections.
                        yield f"event: ping\ndata: {json.dumps({'t': time.time()})}\n\n"
            finally:
                broker.unsubscribe(queue)

        return StreamingResponse(stream(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    # The iSpindel "HTTP" service posts JSON to whatever path is configured on the
    # device, so accept any path.
    @app.post("/{path:path}")
    async def ingest(path: str, request: Request, background: BackgroundTasks) -> JSONResponse:
        # A POST to an unknown API path (typo, outdated cached UI) is an error, not a measurement.
        if path == "api" or path.startswith("api/"):
            raise HTTPException(404, "Unbekannter API-Pfad")
        body = await request.body()
        raw = body.decode("utf-8", errors="replace")
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            payload = None
            log.warning("Received non-JSON payload on /%s: %.200s", path, raw)

        fields = extract_fields(payload)
        converted = gravity.convert(payload, body, fields)
        fields["gravity_corr"] = converted.gravity_sg
        if converted.note:
            log.warning("Gravity formula not applied: %s", converted.note)
        now = time.time()
        # Without a device name (non-JSON post, port scanner, misconfigured device) it is not a measurement
        # of the running brew: logged, but neither assigned to the brew nor forwarded (it would only use up
        # the throttle window of the next real reading).
        named = bool(fields.get("device_name"))
        if not forwarder.enabled:
            fwd_status, skip_reason = "disabled", None
        elif not named:
            fwd_status, skip_reason = "skipped", "Kein iSpindel-Datensatz (ohne Gerätenamen)"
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
            fwd_payload=converted.body.decode("utf-8", errors="replace"),
            batch_id=current_batch_id() if named else None,
        )
        log.info("Reading #%d from %s: RSSI=%s gravity=%s corrected=%s temp=%s battery=%s – forward: %s",
                 row["id"], fields.get("device_name"), fields.get("rssi"), fields.get("gravity"),
                 fields.get("gravity_corr"), fields.get("temperature"), fields.get("battery"),
                 skip_reason or fwd_status)
        broker.publish("reading", row)
        if fwd_status == "pending":
            broker.publish("settings", policy.as_dict())   # new throttle start
            # Answer the iSpindel right away so it can go back to sleep; forward afterwards.
            background.add_task(forward_reading, row["id"], converted.body, request.headers.get("content-type"))
        background.add_task(purge)
        return JSONResponse({"status": "ok", "id": row["id"]})

    return app
