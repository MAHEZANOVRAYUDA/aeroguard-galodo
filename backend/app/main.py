"""Local Offline Web-GIS FastAPI application with RFC 7807 errors & static React bundle serving."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from backend.app.routers import missions, reports, reviews, system
from backend.app.schemas import ApiProblemError, ProblemDetail
from edge.adapters.sqlite_repo import SqliteRepository
from edge.config import EdgeSettings, load_settings

PROBLEM_MEDIA_TYPE = "application/problem+json"

LOCAL_ALLOWED_ORIGINS = [
    "http://127.0.0.1:5173",
    "http://localhost:5173",
    "http://127.0.0.1:8000",
    "http://localhost:8000",
    "http://192.168.50.1:8000",
]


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
    repo = SqliteRepository(
        resolved_settings.sqlite_db_path,
        max_payload_bytes=resolved_settings.max_sync_payload_bytes,
    )
    repo.initialize()

    app = FastAPI(
        title="AEROGUARD-GALODO Local Offline Web-GIS API",
        version="0.1.0",
        description="Local offline API for Edge-AI disaster mapping in West Sumatra.",
    )
    app.state.settings = resolved_settings
    app.state.repo = repo

    app.add_middleware(
        CORSMiddleware,
        allow_origins=LOCAL_ALLOWED_ORIGINS,
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type", "Accept"],
    )

    @app.middleware("http")
    async def add_security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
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
