"""Local authenticated control plane with a small, bounded JSON API."""

import asyncio
import hmac
import logging
from pathlib import Path
from typing import Literal
from uuid import UUID

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from pydantic import BaseModel, ConfigDict, StrictBool
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .domain import DLQ, GROUPS, TOPIC, DeploymentEvent
from .errors import BACKEND_ERRORS

LOG = logging.getLogger("eventlab.api")
STATIC = Path(__file__).parent / "static"


class GuardMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        async def secured_send(message):
            if message["type"] == "http.response.start":
                message["headers"] += [
                    (b"cache-control", b"no-store"),
                    (b"x-content-type-options", b"nosniff"),
                    (b"x-frame-options", b"DENY"),
                    (b"referrer-policy", b"no-referrer"),
                    (b"content-security-policy", (b"default-src 'self'; script-src 'self'; style-src 'self'; "
                     b"connect-src 'self'; img-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")),
                ]
            await send(message)

        if scope["method"] in ("POST", "PUT", "PATCH"):
            headers = dict(scope.get("headers", ()))
            origin = headers.get(b"origin")
            if origin is not None and origin not in {b"http://127.0.0.1:18004", b"http://localhost:18004"}:
                return await JSONResponse({"detail": "origin denied"}, status_code=403)(scope, receive, secured_send)
            body = bytearray()
            try:
                async with asyncio.timeout(5):
                    while True:
                        chunk = await receive()
                        if chunk["type"] == "http.disconnect":
                            return
                        piece = chunk.get("body", b"")
                        if len(body) + len(piece) > 16384:
                            return await JSONResponse({"detail": "request too large"}, status_code=413)(scope, receive, secured_send)
                        body.extend(piece)
                        if not chunk.get("more_body", False):
                            break
            except TimeoutError:
                return await JSONResponse({"detail": "request body timed out"}, status_code=408)(scope, receive, secured_send)
            original_receive = receive
            delivered = False

            async def replay_receive():
                nonlocal delivered
                if delivered:
                    return await original_receive()
                delivered = True
                return {"type": "http.request", "body": bytes(body), "more_body": False}

            receive = replay_receive
        return await self.app(scope, receive, secured_send)


class PauseRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    paused: StrictBool


def metrics_text(snapshot, broker):
    lines = ["# TYPE eventlab_broker_available gauge", f"eventlab_broker_available {int(broker['available'])}",
             "# TYPE eventlab_unique_events gauge"]
    for group in GROUPS:
        lines.append(f'eventlab_unique_events{{consumer="{group}"}} {snapshot["counts"][group]}')
    rows = {r["consumer"]: r for r in snapshot["workers"] if r["consumer"] in GROUPS}
    lines.append("# TYPE eventlab_consumer_lag gauge")
    for group in GROUPS:
        lag = broker.get("groups", {}).get(group, {}).get("lag")
        if lag is not None:
            lines.append(f'eventlab_consumer_lag{{consumer="{group}"}} {lag}')
    lines.append("# TYPE eventlab_worker_online gauge")
    for group, row in rows.items():
        lines.append(f'eventlab_worker_online{{consumer="{group}"}} {int(row["online"])}')
    lines.append("# TYPE eventlab_duplicate_deliveries_total counter")
    for group, row in rows.items():
        lines.append(f'eventlab_duplicate_deliveries_total{{consumer="{group}"}} {row["duplicates"]}')
    lines.append("# TYPE eventlab_commit_gap_crashes_total counter")
    for group, row in rows.items():
        lines.append(f'eventlab_commit_gap_crashes_total{{consumer="{group}"}} {row["commit_gap_crashes"]}')
    lines += ["# TYPE eventlab_dead_letters gauge", f'eventlab_dead_letters {snapshot["counts"]["dlq"]}',
              "# TYPE eventlab_deployment_events gauge"]
    for status in ("started", "succeeded", "failed", "rolled_back"):
        lines.append(f'eventlab_deployment_events{{status="{status}"}} {snapshot["analytics"][status]}')
    return "\n".join(lines) + "\n"


def create_app(store, broker, token: str, revision="local"):
    if not isinstance(token, str) or len(token) < 32 or not token.isascii():
        raise RuntimeError("generated lab token is required")
    app = FastAPI(title="Event-Driven Platform", docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "api"])
    app.add_middleware(GuardMiddleware)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_request, _exc):
        return JSONResponse({"detail": "invalid request; check the versioned event contract"}, status_code=422)

    def auth(authorization: str | None = Header(default=None)):
        if not authorization or not authorization.startswith("Bearer "):
            raise HTTPException(status_code=401, detail="lab token required")
        value = authorization[7:]
        if not value.isascii() or not hmac.compare_digest(value, token):
            raise HTTPException(status_code=401, detail="invalid lab token")

    def unavailable(exc):
        LOG.warning("backend unavailable: %s", type(exc).__name__)
        return HTTPException(status_code=503, detail="backend unavailable; write acknowledgment may be uncertain")

    def state():
        try:
            result = store.snapshot()
        except BACKEND_ERRORS as exc:
            raise unavailable(exc) from None
        try:
            result["broker"] = broker.snapshot()
        except BACKEND_ERRORS:
            result["broker"] = {"available": False, "groups": {}, "topic": TOPIC, "partitions": None}
        return result

    @app.get("/")
    def index():
        return FileResponse(STATIC / "index.html")

    @app.get("/assets/studio.js")
    def js():
        return FileResponse(STATIC / "studio.js", media_type="text/javascript")

    @app.get("/assets/studio.css")
    def css():
        return FileResponse(STATIC / "studio.css", media_type="text/css")

    @app.get("/healthz")
    def health():
        return {"status": "ok", "revision": revision}

    @app.get("/readyz")
    def ready():
        try:
            store.ready()
            broker.ready()
        except BACKEND_ERRORS as exc:
            raise unavailable(exc) from None
        return {"status": "ready"}

    @app.get("/metrics")
    def metrics():
        result = state()
        return PlainTextResponse(metrics_text(result, result["broker"]), media_type="text/plain; version=0.0.4")

    @app.get("/api/state", dependencies=[Depends(auth)])
    def api_state():
        return jsonable_encoder(state())

    @app.post("/api/events", status_code=201, dependencies=[Depends(auth)])
    def publish(event: DeploymentEvent):
        try:
            position = broker.publish(event)
        except BACKEND_ERRORS as exc:
            raise unavailable(exc) from None
        return {"event": event.payload(), "position": position, "acknowledged": True}

    @app.post("/api/replay/{event_id}", status_code=201, dependencies=[Depends(auth)])
    def replay(event_id: UUID):
        try:
            event = store.event(event_id)
        except BACKEND_ERRORS as exc:
            raise unavailable(exc) from None
        if event is None:
            raise HTTPException(status_code=404, detail="event not found in audit projection")
        try:
            return {"event_id": str(event_id), "position": broker.publish(event), "acknowledged": True}
        except BACKEND_ERRORS as exc:
            raise unavailable(exc) from None

    @app.post("/api/drills/poison", status_code=201, dependencies=[Depends(auth)])
    def poison():
        try:
            return {"position": broker.poison(), "expected_dlq": DLQ, "acknowledged": True}
        except BACKEND_ERRORS as exc:
            raise unavailable(exc) from None

    @app.post("/api/drills/commit-gap", status_code=201, dependencies=[Depends(auth)])
    def commit_gap():
        event = DeploymentEvent(service="event-platform", event_type="deployment.succeeded",
                                revision="c0ffee0", duration_ms=1234)
        try:
            armed = store.arm_commit_gap(event.event_id)
        except BACKEND_ERRORS as exc:
            raise unavailable(exc) from None
        if not armed:
            raise HTTPException(status_code=409, detail="analytics must be online, resumed and unarmed")
        try:
            position = broker.publish(event)
        except BACKEND_ERRORS as exc:
            try:
                store.disarm_commit_gap(event.event_id)
            except BACKEND_ERRORS:
                LOG.warning("commit-gap arm cleanup unavailable")
            raise unavailable(exc) from None
        return {"event": event.payload(), "position": position, "acknowledged": True}

    @app.post("/api/consumers/{group}/pause", dependencies=[Depends(auth)])
    def pause(group: Literal["audit", "analytics"], request: PauseRequest):
        try:
            store.set_pause(group, request.paused)
        except BACKEND_ERRORS as exc:
            raise unavailable(exc) from None
        return {"consumer": group, "pause_requested": request.paused}

    return app
