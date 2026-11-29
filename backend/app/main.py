"""FastAPI application factory and lifespan wiring for AIRWISE Challenge 6."""
from __future__ import annotations

from contextlib import asynccontextmanager
from typing import Any

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.adapters.open_meteo_cams import OpenMeteoCamsAdapter
from app.config import Settings, get_settings
from app.errors import register_exception_handlers
from app.logging_utils import configure_logging
from app.middleware import RequestContextMiddleware
from app.routers.me import router as me_router
from app.routers.v1 import router as v1_router
from app.security.auth import SupabaseJWTVerifier
from app.services.air_service import AirService
from app.services.assistant_service import AssistantService
from app.services.report_service import ReportService
from app.services.supabase_store import SupabaseUserDataStore


def create_app(
    settings: Settings | None = None,
    *,
    http_transport: httpx.AsyncBaseTransport | None = None,
    jwk_client: Any = None,
) -> FastAPI:
    """Construct and wire the AIRWISE FastAPI modular monolith."""
    cfg = settings or get_settings()
    logger = configure_logging(
        level=cfg.log_level,
        environment=cfg.app_env,
        release=cfg.api_version,
    )

    client_kwargs: dict = {"follow_redirects": False}
    if http_transport is not None:
        client_kwargs["transport"] = http_transport
    http_client = httpx.AsyncClient(**client_kwargs)

    cams_adapter = OpenMeteoCamsAdapter(
        client=http_client,
        logger=logger,
        timeout_seconds=cfg.upstream_timeout_seconds,
        max_retries=cfg.upstream_max_retries,
        retry_base_delay_seconds=cfg.upstream_retry_base_delay_seconds,
    )
    jwt_verifier = SupabaseJWTVerifier(cfg, jwk_client=jwk_client)
    supabase_store = SupabaseUserDataStore(settings=cfg, http_client=http_client, logger=logger)
    report_service = ReportService(supabase_store)
    air_service = AirService(settings=cfg, cams_adapter=cams_adapter, logger=logger)
    assistant_service = AssistantService(
        settings=cfg,
        air_service=air_service,
        http_client=http_client,
        logger=logger,
        supabase_store=supabase_store,
    )

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        try:
            yield
        finally:
            await http_client.aclose()

    app = FastAPI(
        title="AIRWISE Challenge 6 API",
        version=cfg.api_version,
        lifespan=lifespan,
    )
    app.state.settings = cfg
    app.state.logger = logger
    app.state.jwt_verifier = jwt_verifier
    app.state.supabase_store = supabase_store
    app.state.report_service = report_service
    app.state.air_service = air_service
    app.state.assistant_service = assistant_service

    allowed_origins = cfg.parsed_cors_origins()
    if allowed_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=allowed_origins,
            allow_credentials=False,
            allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
            allow_headers=["Content-Type", "X-Request-ID", "Authorization"],
        )

    app.add_middleware(
        RequestContextMiddleware,
        logger=logger,
        max_body_bytes=cfg.max_request_body_bytes,
    )
    register_exception_handlers(app, logger)
    app.include_router(v1_router)
    app.include_router(me_router)
    return app


app = create_app()
