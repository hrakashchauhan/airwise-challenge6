"""FastAPI application entrypoint and strict security/middleware configuration."""
from __future__ import annotations

from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from jwt import PyJWKClient

from app.adapters.data_gov_cpcb import CpcbOgdAdapter
from app.adapters.imd_weather import ImdWeatherAdapter
from app.adapters.nasa_firms import NasaFirmsAdapter
from app.adapters.open_meteo_cams import OpenMeteoCamsAdapter
from app.adapters.open_meteo_weather import OpenMeteoWeatherAdapter
from app.adapters.openaq_v3 import OpenAQv3Adapter
from app.adapters.places_geocoder import PlacesGeocoderAdapter
from app.config import Settings, get_settings
from app.errors import register_exception_handlers
from app.logging_utils import configure_logging
from app.middleware import RequestContextMiddleware
from app.routers.me import router as me_router
from app.routers.v1 import router as v1_router
from app.routers.webhooks import router as webhooks_router
from app.security.auth import SupabaseJWTVerifier
from app.services.air_service import AirService
from app.services.assistant_service import AssistantService
from app.services.geospatial_service import GeospatialService
from app.services.report_service import ReportService
from app.services.supabase_store import SupabaseUserDataStore


def create_app(
    settings: Settings | None = None,
    *,
    http_transport: httpx.AsyncBaseTransport | None = None,
    jwk_client: PyJWKClient | None = None,
) -> FastAPI:
    """Assemble the FastAPI instance cleanly for production or isolated offline tests."""
    cfg = settings or get_settings()
    logger = configure_logging(level=cfg.log_level, environment=cfg.app_env, release=cfg.api_version)

    client_kwargs: dict[str, object] = {
        "timeout": httpx.Timeout(max(cfg.upstream_timeout_seconds, cfg.openai_timeout_seconds)),
        "follow_redirects": False,
    }
    if http_transport is not None:
        client_kwargs["transport"] = http_transport
    http_client = httpx.AsyncClient(**client_kwargs)

    cams_adapter = OpenMeteoCamsAdapter(
        client=http_client,
        logger=logger,
        timeout_seconds=cfg.upstream_timeout_seconds,
        max_retries=cfg.upstream_max_retries,
        retry_base_delay_seconds=cfg.upstream_retry_base_delay_seconds,
        endpoint_url=cfg.openmeteo_air_quality_base_url,
    )
    cpcb_adapter = CpcbOgdAdapter(
        enabled=cfg.airwise_enable_live_cpcb,
        api_key=cfg.resolved_data_gov_key(),
        resource_id=cfg.resolved_data_gov_resource_id(),
        timeout_seconds=cfg.upstream_timeout_seconds,
        max_retries=cfg.upstream_max_retries,
        retry_base_delay_seconds=cfg.upstream_retry_base_delay_seconds,
        fresh_ttl_seconds=cfg.cache_fresh_ttl_seconds,
        stale_ttl_seconds=cfg.cache_stale_ttl_seconds,
        http_transport=http_transport,
    )
    openaq_adapter = OpenAQv3Adapter(
        enabled=cfg.airwise_enable_openaq,
        api_key=cfg.resolved_openaq_key(),
        timeout_seconds=cfg.upstream_timeout_seconds,
        max_retries=cfg.upstream_max_retries,
        retry_base_delay_seconds=cfg.upstream_retry_base_delay_seconds,
        fresh_ttl_seconds=cfg.cache_fresh_ttl_seconds,
        stale_ttl_seconds=cfg.cache_stale_ttl_seconds,
        http_transport=http_transport,
    )
    weather_adapter = OpenMeteoWeatherAdapter(
        enabled=cfg.airwise_enable_open_meteo_weather,
        non_commercial_confirmed=cfg.airwise_open_meteo_non_commercial_confirmed,
        timeout_seconds=cfg.upstream_timeout_seconds,
        max_retries=cfg.upstream_max_retries,
        retry_base_delay_seconds=cfg.upstream_retry_base_delay_seconds,
        fresh_ttl_seconds=cfg.cache_fresh_ttl_seconds,
        stale_ttl_seconds=cfg.cache_stale_ttl_seconds,
        endpoint_url=cfg.openmeteo_weather_base_url,
        http_transport=http_transport,
    )
    imd_weather_adapter = ImdWeatherAdapter(
        enabled=cfg.airwise_enable_imd_weather,
        api_key=cfg.resolved_imd_api_key(),
        email=cfg.resolved_imd_api_email(),
        password=cfg.resolved_imd_api_password(),
        timeout_seconds=cfg.upstream_timeout_seconds,
        max_retries=cfg.upstream_max_retries,
        retry_base_delay_seconds=cfg.upstream_retry_base_delay_seconds,
        fresh_ttl_seconds=cfg.cache_fresh_ttl_seconds,
        stale_ttl_seconds=cfg.cache_stale_ttl_seconds,
        http_transport=http_transport,
    )
    firms_adapter = NasaFirmsAdapter(
        enabled=cfg.airwise_enable_firms_fire,
        map_key=cfg.resolved_firms_key(),
        source=cfg.nasa_firms_source,
        timeout_seconds=cfg.upstream_timeout_seconds,
        fresh_ttl_seconds=max(cfg.cache_fresh_ttl_seconds, 1800),
        stale_ttl_seconds=cfg.cache_stale_ttl_seconds,
        http_transport=http_transport,
    )
    geocoder_adapter = PlacesGeocoderAdapter(
        provider=cfg.geocoder_provider,
        base_url=cfg.geocoder_base_url,
        user_agent=cfg.geocoder_user_agent,
        timeout_seconds=cfg.upstream_timeout_seconds,
        http_transport=http_transport,
    )

    jwt_verifier = SupabaseJWTVerifier(cfg, jwk_client=jwk_client)
    supabase_store = SupabaseUserDataStore(settings=cfg, http_client=http_client, logger=logger)
    report_service = ReportService(supabase_store)
    air_service = AirService(
        settings=cfg,
        cams_adapter=cams_adapter,
        logger=logger,
        cpcb_adapter=cpcb_adapter,
        openaq_adapter=openaq_adapter,
        weather_adapter=weather_adapter,
        imd_adapter=imd_weather_adapter,
        firms_adapter=firms_adapter,
        geocoder_adapter=geocoder_adapter,
    )
    geospatial_service = GeospatialService(
        settings=cfg,
        cpcb_adapter=cpcb_adapter,
        openaq_adapter=openaq_adapter,
        weather_adapter=weather_adapter,
        imd_weather_adapter=imd_weather_adapter,
        firms_adapter=firms_adapter,
        geocoder_adapter=geocoder_adapter,
        logger=logger,
    )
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
        title="AIRWISE Production Platform API",
        version=cfg.api_version,
        lifespan=lifespan,
    )
    app.state.settings = cfg
    app.state.logger = logger
    app.state.jwt_verifier = jwt_verifier
    app.state.supabase_store = supabase_store
    app.state.report_service = report_service
    app.state.air_service = air_service
    app.state.geospatial_service = geospatial_service
    app.state.assistant_service = assistant_service
    app.state.seen_webhook_events = set()

    allowed_origins = cfg.parsed_cors_origins()
    if allowed_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=allowed_origins,
            allow_origin_regex=r"^https://appassets\.androidplatform\.net$",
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
    app.include_router(webhooks_router)
    return app


app = create_app()
