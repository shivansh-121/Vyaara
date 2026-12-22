"""FastAPI application entrypoint with structured logging, CORS, request correlation, and health checks."""

import uuid
import logging
import secrets
import time
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.responses import Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.v1.router import api_router
from app.core.bootstrap import bootstrap_system_data
from app.core.config import get_settings
from app.core.database import SessionLocal, get_db
from app.core.exceptions import DomainError
from app.core.logging import configure_logging, request_id_ctx
from app.core.metrics import ACTIVE_REQUESTS, record_request

logger = logging.getLogger("vyaara.startup")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    settings.assert_production_safety()
    configure_logging()
    if settings.environment != "test":
        with SessionLocal() as db:
            try:
                # Only bootstrap if migrations have created the tables
                db.execute(text("SELECT 1 FROM roles LIMIT 1"))
                bootstrap_system_data(db)
            except Exception:
                db.rollback()
                logger.exception("System bootstrap failed; refusing to start.")
                raise
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-CSRF-Token", "X-Request-ID", "X-Client-Type", "Idempotency-Key"],
        expose_headers=["X-Request-ID"],
    )

    @app.middleware("http")
    async def metrics_middleware(request: Request, call_next):
        started = time.monotonic()
        ACTIVE_REQUESTS.inc()
        status_code = 500
        try:
            response = await call_next(request)
            status_code = response.status_code
            return response
        finally:
            duration = time.monotonic() - started
            route = request.scope.get("route")
            route_name = getattr(route, "path", request.url.path)
            record_request(request.method, route_name, status_code, duration)
            ACTIVE_REQUESTS.dec()

    @app.middleware("http")
    async def csrf_middleware(request: Request, call_next):
        if (
            request.method in {"POST", "PUT", "PATCH", "DELETE"}
            and request.cookies.get("vyaara_access_token")
            and not request.headers.get("Authorization")
            and request.headers.get("X-Client-Type", "").lower() != "mobile"
        ):
            origin = request.headers.get("origin")
            # Cross-site SPA (e.g. vercel.app -> onrender.com) cannot read the backend CSRF cookie via JS;
            # browsers strictly enforce Origin, so an exact allowlisted Origin is safe.
            if origin and origin in settings.cors_origins:
                return await call_next(request)
            cookie_token = request.cookies.get("vyaara_csrf_token")
            header_token = request.headers.get("X-CSRF-Token")
            if not cookie_token or not header_token or not secrets.compare_digest(cookie_token, header_token):
                return JSONResponse(
                    status_code=403,
                    content={"detail": {"code": "CSRF_VALIDATION_FAILED", "message": "Invalid CSRF token."}},
                )
        return await call_next(request)

    @app.middleware("http")
    async def request_context_middleware(request: Request, call_next):
        req_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        token = request_id_ctx.set(req_id)
        try:
            response = await call_next(request)
            response.headers["X-Request-ID"] = req_id
            response.headers["X-Content-Type-Options"] = "nosniff"
            response.headers["X-Frame-Options"] = "DENY"
            response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
            response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=(), payment=()"
            response.headers["X-Permitted-Cross-Domain-Policies"] = "none"
            response.headers["Content-Security-Policy"] = (
                "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
            )
            if request.url.path.startswith(settings.api_v1_prefix + "/auth"):
                response.headers["Cache-Control"] = "no-store"
                response.headers["Pragma"] = "no-cache"
            return response
        finally:
            request_id_ctx.reset(token)

    @app.exception_handler(DomainError)
    async def domain_error_handler(_request: Request, exc: DomainError):
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": {"code": exc.code, "message": exc.message, "details": exc.details}},
        )

    @app.get("/health", tags=["Health"])
    def health_check(db: Session = Depends(get_db)):
        db.execute(text("SELECT 1"))
        return {"status": "ok", "environment": settings.environment}

    @app.get("/metrics", include_in_schema=False)
    def metrics() -> Response:
        return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)

    app.include_router(api_router, prefix=settings.api_v1_prefix)
    return app


app = create_app()
