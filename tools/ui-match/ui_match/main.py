"""The web app. It only listens on 127.0.0.1."""
from __future__ import annotations

from pathlib import Path
from urllib.parse import urlparse

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles

from .i18n import LANGUAGES, current, t
from .jobs import Jobs
from .services import device as device_service
from .services import figma, token
from .services.normalize import SizeMismatch
from .routes.common import render
from .services.runner import release_stale
from .store import Store, UserError

HERE = Path(__file__).resolve().parent
LOCAL = {"127.0.0.1", "localhost", "::1"}


def create_app(store: Store | None = None, *, list_devices=device_service.list_devices, device_factory=device_service.Device,
               figma_client=figma.FigmaClient, jobs_options: dict | None = None) -> FastAPI:
    app = FastAPI(title="UI Match", docs_url=None, redoc_url=None)
    app.state.store = store or Store()
    app.state.jobs = Jobs(app.state.store, device_factory=device_factory, **(jobs_options or {}))
    app.state.list_devices, app.state.device_factory = list_devices, device_factory
    app.state.figma = lambda value=None: figma_client(value or token.get() or "")
    app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")
    release_stale(app.state.store)

    @app.middleware("http")
    async def local_only(request: Request, call_next):
        """Other websites open in the same browser must not read or change anything here."""
        chosen = request.cookies.get("language")
        current.set(chosen if chosen in LANGUAGES else None)
        host = urlparse(f"//{request.headers.get('host', '')}").hostname
        origin = request.headers.get("origin")
        foreign = origin and urlparse(origin).netloc != request.headers.get("host")
        if host not in LOCAL or (request.method not in ("GET", "HEAD") and (foreign or request.headers.get("sec-fetch-site") == "cross-site")):
            return PlainTextResponse(t("UI Match chỉ nhận yêu cầu từ chính máy này."), 403)
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        return response

    @app.exception_handler(UserError)
    @app.exception_handler(device_service.DeviceError)
    @app.exception_handler(figma.FigmaError)
    @app.exception_handler(SizeMismatch)
    async def explain(request: Request, error: Exception):
        if "text/html" in request.headers.get("accept", "") and "hx-request" not in request.headers:
            back = urlparse(request.headers.get("referer", "")).path or "/"
            return render(request, "error.html", {"message": str(error), "back": back}, 400)
        return JSONResponse({"detail": t(str(error))}, 400)

    from .routes import designs, mapping, pages, runs
    for module in (pages, designs, mapping, runs):
        app.include_router(module.router)
    return app
