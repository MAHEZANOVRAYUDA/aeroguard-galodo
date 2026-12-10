"""Local Offline Web-GIS FastAPI application with RFC 7807 errors & static React bundle serving."""

from __future__ import annotations

import logging
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from backend.app.routers import gis, missions, reports, reviews, system
from backend.app.schemas import ApiProblemError, ProblemDetail
from edge.adapters.sqlite_repo import SqliteRepository
from edge.config import EdgeSettings, load_settings

logger = logging.getLogger("aeroguard.api")

PROBLEM_MEDIA_TYPE = "application/problem+json"

LOCAL_ALLOWED_ORIGINS = [
    "http://127.0.0.1:5173",
    "http://localhost:5173",
    "http://127.0.0.1:8000",
    "http://localhost:8000",
    "http://127.0.0.1:8010",
    "http://localhost:8010",
    "http://192.168.50.1:8000",
]

# CSP compliant with MapLibre GL JS v4 WebGL blob workers + optional OSM/Carto/Esri basemap tiles (with offline DEMNAS fallback)
OFFLINE_CSP = (
    "default-src 'self'; "
    "script-src 'self' blob:; "
    "worker-src 'self' blob:; "
    "child-src 'self' blob:; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: blob: https://tile.openstreetmap.org https://*.basemaps.cartocdn.com https://server.arcgisonline.com; "
    "connect-src 'self' data: blob: https://tile.openstreetmap.org https://*.basemaps.cartocdn.com https://server.arcgisonline.com; "
    "font-src 'self' data:; "
    "frame-ancestors 'none'; "
    "base-uri 'self';"
)


def _problem_response(
    *,
    request: Request,
    status: int,
    title: str,
    detail: str,
    problem_type: str = "about:blank",
) -> JSONResponse:
    body = ProblemDetail(
        type=problem_type,
        title=title,
        status=status,
        detail=detail,
        instance=str(request.url.path),
    )
    return JSONResponse(
        status_code=status,
        content=body.model_dump(),
        media_type=PROBLEM_MEDIA_TYPE,
    )


def create_app(
    *,
    settings: EdgeSettings | None = None,
    frontend_dist_dir: Path | None = None,
) -> FastAPI:
    resolved_settings = settings if settings is not None else load_settings()
    if resolved_settings.app_env == "rpi_field" and not resolved_settings.operator_pin.strip():
        raise ValueError("OPERATOR_PIN must be configured when APP_ENV=rpi_field")

    repo = SqliteRepository(
        resolved_settings.sqlite_db_path,
        max_payload_bytes=resolved_settings.max_sync_payload_bytes,
    )
    repo.initialize()

    is_field = resolved_settings.app_env == "rpi_field"
    app = FastAPI(
        title="AEROGUARD-GALODO Local Offline Web-GIS API",
        version="0.2.0",
        description="Local offline API for Edge-AI disaster mapping in West Sumatra.",
        docs_url=None if is_field else "/docs",
        redoc_url=None if is_field else "/redoc",
        openapi_url=None if is_field else "/openapi.json",
    )
    app.state.settings = resolved_settings
    app.state.repo = repo

    app.add_middleware(
        CORSMiddleware,
        allow_origins=LOCAL_ALLOWED_ORIGINS,
        allow_credentials=True,
        allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "Accept", "Range"],
    )
    app.add_middleware(GZipMiddleware, minimum_size=1000)

    @app.middleware("http")
    async def add_security_and_cache_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
        path = request.url.path
        if not path.startswith("/docs") and not path.startswith("/redoc"):
            response.headers["Content-Security-Policy"] = OFFLINE_CSP
        if path.startswith("/assets/"):
            response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        elif path.startswith("/api/v1/media/"):
            response.headers.setdefault("Cache-Control", "public, max-age=86400, immutable")
        elif path.startswith("/api/v1/"):
            response.headers.setdefault("Cache-Control", "no-store")
        return response

    @app.exception_handler(ApiProblemError)
    async def handle_api_problem(request: Request, exc: ApiProblemError) -> JSONResponse:
        return _problem_response(
            request=request,
            status=exc.status,
            title=exc.title,
            detail=exc.detail,
            problem_type=exc.problem_type,
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        return _problem_response(
            request=request,
            status=exc.status_code,
            title="HTTP Error",
            detail=str(exc.detail),
            problem_type=f"https://aeroguard.local/problems/http-{exc.status_code}",
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        first_err = exc.errors()[0] if exc.errors() else {"msg": "Invalid request parameters."}
        loc = ".".join(str(part) for part in first_err.get("loc", []))
        msg = str(first_err.get("msg", "Invalid input"))
        detail = f"{loc}: {msg}" if loc else msg
        return _problem_response(
            request=request,
            status=422,
            title="Validation Error",
            detail=detail,
            problem_type="https://aeroguard.local/problems/validation-error",
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled error on %s %s", request.method, request.url.path)
        return _problem_response(
            request=request,
            status=500,
            title="Internal Server Error",
            detail="Terjadi kesalahan internal pada server lokal AEROGUARD-GALODO.",
            problem_type="https://aeroguard.local/problems/internal-error",
        )

    app.include_router(system.router)
    app.include_router(missions.router)
    app.include_router(reviews.router)
    app.include_router(reports.router)
    app.include_router(gis.router)

    # Serve offline PMTiles archive directory with HTTP Range Request support
    tiles_dir = resolved_settings.offline_tiles_path.parent
    if tiles_dir.exists():
        app.mount("/tiles", StaticFiles(directory=str(tiles_dir)), name="offline-tiles")

    @app.get("/favicon.ico", include_in_schema=False)
    def favicon() -> Response:
        return Response(status_code=204)

    # Serve prebuilt React/MapLibre static bundle (frontend/dist/) directly in offline field mode
    dist_dir = frontend_dist_dir or (Path(__file__).resolve().parents[2] / "frontend" / "dist")
    if dist_dir.exists() and (dist_dir / "index.html").exists():
        assets_dir = dist_dir / "assets"
        if assets_dir.exists():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="frontend-assets")

        @app.get("/", include_in_schema=False)
        def serve_frontend_index() -> FileResponse:
            return FileResponse(dist_dir / "index.html")

    return app


app = create_app()
