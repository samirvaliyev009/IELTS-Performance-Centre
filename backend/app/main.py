from __future__ import annotations

import logging
import secrets
from contextlib import asynccontextmanager
from urllib.parse import urlparse

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.exc import OperationalError
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import maintenance
from .config import APP_NAME, FRONTEND_DIST, RUN_DIR, VERSION
from .database import engine
from .routers import auth, data, grammar, mocks, planner, progress, settings, speaking, tests, vocabulary, writing
from .services.ai import AIError, AINotConfigured
from .services.backup import BackupError

log = logging.getLogger("ielts")
STOP_TOKEN_FILE = RUN_DIR / "stop.token"


@asynccontextmanager
async def lifespan(_: FastAPI):
    maintenance.prepare()
    STOP_TOKEN_FILE.write_text(secrets.token_urlsafe(32), encoding="utf-8")
    yield
    STOP_TOKEN_FILE.unlink(missing_ok=True)
    engine.dispose()


app = FastAPI(title=APP_NAME, version=VERSION, lifespan=lifespan, docs_url="/api/docs", openapi_url="/api/openapi.json", redoc_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])


@app.middleware("http")
async def guard(request: Request, call_next):
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        # other web pages must not be able to send requests to the local server
        origin = request.headers.get("origin")
        if origin and urlparse(origin).netloc != request.headers.get("host"):
            return JSONResponse({"detail": "Requests from other websites are not allowed."}, 403)
    if maintenance.busy.is_set() and request.url.path.startswith("/api/") and request.url.path != "/api/health":
        return JSONResponse({"detail": "A backup is being restored. Please wait a moment."}, 503, {"Retry-After": "5"})
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    if not request.url.path.startswith("/api/docs"):
        response.headers.setdefault("Content-Security-Policy", "default-src 'self'; img-src 'self' data: blob:; media-src 'self' blob:; style-src 'self' 'unsafe-inline'; font-src 'self' data:; "
                                                               "connect-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'; form-action 'self'")
    if request.url.path.startswith("/api/") and "cache-control" not in response.headers:
        response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(RequestValidationError)
async def invalid(_: Request, exc: RequestValidationError) -> JSONResponse:
    first = exc.errors()[0]
    field = " → ".join(str(p) for p in first["loc"] if p not in ("body", "query", "path"))
    message = str(first["msg"]).removeprefix("Value error, ")
    return JSONResponse({"detail": f"{field.replace('_', ' ').capitalize()}: {message}" if field else message}, 422)


@app.exception_handler(AINotConfigured)
async def not_configured(_: Request, exc: AINotConfigured) -> JSONResponse:
    return JSONResponse({"detail": str(exc), "code": "not_configured"}, 409)


@app.exception_handler(AIError)
async def ai_failed(_: Request, exc: AIError) -> JSONResponse:
    return JSONResponse({"detail": str(exc), "code": "ai_error"}, 502)


@app.exception_handler(BackupError)
async def backup_failed(_: Request, exc: BackupError) -> JSONResponse:
    return JSONResponse({"detail": str(exc)}, 400)


@app.exception_handler(OperationalError)
async def database_down(_: Request, exc: OperationalError) -> JSONResponse:
    log.error("database error: %s", exc)
    return JSONResponse({"detail": "The database is not reachable. Run restart.bat and try again."}, 503)


@app.exception_handler(Exception)
async def unexpected(request: Request, exc: Exception) -> JSONResponse:
    log.exception("unexpected error on %s %s", request.method, request.url.path, exc_info=exc)
    return JSONResponse({"detail": "Something went wrong on the server. Details are in data/logs/server.log."}, 500)


for module in (auth, settings, progress, speaking, writing, tests, vocabulary, grammar, mocks, planner, data):
    app.include_router(module.router)


@app.get("/api/health")
def health() -> dict:
    if maintenance.busy.is_set():
        return {"application": APP_NAME, "version": VERSION, "status": "restoring"}
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
    return {"application": APP_NAME, "version": VERSION, "status": "ok"}


@app.post("/api/internal/stop", include_in_schema=False)
def stop(request: Request) -> dict:
    """Used by stop.bat for a clean shutdown; the token is readable only from the data folder."""
    expected = STOP_TOKEN_FILE.read_text(encoding="utf-8") if STOP_TOKEN_FILE.exists() else ""
    if not expected or not secrets.compare_digest(request.headers.get("x-stop-token", ""), expected):
        raise HTTPException(403, "Not allowed.")
    server = getattr(app.state, "server", None)
    if server is None:
        raise HTTPException(409, "The server was not started by the launcher.")
    server.should_exit = True  # uvicorn finishes open requests, then runs the shutdown code
    return {"ok": True}


@app.api_route("/api/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"], include_in_schema=False)
def unknown_api(path: str) -> None:
    raise HTTPException(404, "This address does not exist.")


if (FRONTEND_DIST / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="assets")


@app.get("/{path:path}", include_in_schema=False)
def frontend(path: str) -> FileResponse:
    """Files of the built interface; every other address is handled by the interface itself."""
    index = FRONTEND_DIST / "index.html"
    if not index.is_file():
        raise HTTPException(503, "The interface has not been built. Run “npm install” and “npm run build” in the frontend folder.")
    candidate = (FRONTEND_DIST / path).resolve()
    if path and candidate.is_file() and candidate.is_relative_to(FRONTEND_DIST.resolve()):
        return FileResponse(candidate)
    return FileResponse(index, headers={"Cache-Control": "no-cache"})
