"""The web app. Everyone on the network can open it, unless someone starts it with --local."""
from __future__ import annotations

from pathlib import Path
from urllib.parse import urlparse

from fastapi import FastAPI, Request
from fastapi.exception_handlers import http_exception_handler
from fastapi.responses import JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException

from .chat.agent import Chats
from .i18n import LANGUAGES, current, t
from .jobs import Jobs
from .services import device as device_service
from .services import figma, live, token
from .services.normalize import SizeMismatch
from .routes.common import Shared, render
from .services.runner import release_stale
from .store import Store, UserError

HERE = Path(__file__).resolve().parent
LOCAL = {"127.0.0.1", "localhost", "::1"}


def create_app(store: Store | None = None, *, list_devices=device_service.list_devices, list_serials=device_service.list_serials,
               device_factory=device_service.Device, live_screen=live.Screen, figma_client=figma.FigmaClient,
               jobs_options: dict | None = None, shared: bool = False, make_llm=None) -> FastAPI:
    app = FastAPI(title="UI Match", docs_url=None, redoc_url=None)
    app.state.store = store or Store()
    app.state.jobs = Jobs(app.state.store, device_factory=device_factory, **(jobs_options or {}))
    app.state.list_devices, app.state.list_serials, app.state.device_factory = list_devices, list_serials, device_factory
    app.state.serials = Shared(lambda: app.state.list_serials(), 1.5)
    app.state.devices = Shared(lambda: app.state.list_devices(), 10)
    app.state.live_screen, app.state.encoders = live_screen, app.state.store.encoders()  # serial -> which of live.ENCODERS works
    app.state.watched, app.state.agents = {}, {}  # project -> when a page was last open, and when an agent last waited for a review
    app.state.figma = lambda value=None: figma_client(value or token.get(app.state.store) or "")
    app.state.chats = Chats(app.state.store, {"figma": app.state.figma, "serials": lambda: app.state.serials(), "execution": {"device_factory": device_factory, **(jobs_options or {})}},
                            app.state.agents, make_llm)
    app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")
    release_stale(app.state.store)
    app.state.chats.recover()

    def allowed(connection, changes: bool = True) -> bool:
        """Other websites open in the same browser must not read or change anything here."""
        elsewhere = changes and connection.headers.get("sec-fetch-site") == "cross-site"
        if shared:  # any name leads here: of the computer, of a container, of a proxy in front of it that changes `host`
            return not elsewhere
        host = urlparse(f"//{connection.headers.get('host', '')}").hostname or ""
        if host not in LOCAL:
            return False
        origin = connection.headers.get("origin")
        foreign = origin and urlparse(origin).netloc != connection.headers.get("host")
        return not (elsewhere or changes and foreign)
    app.state.allowed = allowed

    @app.middleware("http")
    async def local_only(request: Request, call_next):
        chosen = request.cookies.get("language")
        current.set(chosen if chosen in LANGUAGES else None)
        if not allowed(request, request.method not in ("GET", "HEAD")):
            return PlainTextResponse(t("UI Match chỉ nhận yêu cầu từ chính máy này."), 403)
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = "default-src 'self'; img-src 'self' data: blob:; media-src 'self' blob:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        return response

    @app.exception_handler(HTTPException)
    async def missing(request: Request, error: HTTPException):
        if error.status_code == 404 and request.method == "GET" and "text/html" in request.headers.get("accept", "") and "hx-request" not in request.headers:
            return render(request, "error.html", {"title": "Không có trang này", "message": "", "back": "/"}, 404)
        return await http_exception_handler(request, error)

    @app.exception_handler(UserError)
    @app.exception_handler(device_service.DeviceError)
    @app.exception_handler(figma.FigmaError)
    @app.exception_handler(SizeMismatch)
    async def explain(request: Request, error: Exception):
        said = " ".join(t(x) for x in (error.title, error.help_text) if x) if isinstance(error, figma.FigmaError) else t(str(error))
        if "text/html" in request.headers.get("accept", "") and "hx-request" not in request.headers:
            back = urlparse(request.headers.get("referer", "")).path or "/"
            return render(request, "error.html", {"message": said, "back": back}, 400)
        return JSONResponse({"detail": said}, 400)

    from .routes import chat, designs, live as live_routes, mapping, pages, runs
    for module in (chat, pages, designs, mapping, runs, live_routes):
        app.include_router(module.router)
    return app
