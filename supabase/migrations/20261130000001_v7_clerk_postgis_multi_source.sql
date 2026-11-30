-- ============================================================================
-- AIRWISE v7 Staged Migration: PostGIS + Clerk TEXT RLS + Multi-Source Provenance
-- IMPORTANT: Staged migration only. Review in Supabase SQL Editor / branch before
-- applying to production. Do NOT cast Clerk sub (`user_...`) to UUID.
-- ============================================================================

BEGIN;

CREATE EXTENSION IF NOT EXISTS pgcrypto;
CREATE SCHEMA IF NOT EXISTS extensions;
CREATE EXTENSION IF NOT EXISTS postgis WITH SCHEMA extensions;

-- 1. Hardened updated_at trigger helper (immutable empty search_path)
CREATE OR REPLACE FUNCTION public.v7_set_updated_at()
RETURNS TRIGGER
LANGUAGE plpgsql
SET search_path = ''
AS $$
BEGIN
    NEW.updated_at := timezone('utc', now());
    RETURN NEW;
END;
$$;

-- 2. Identity mapping & webhook idempotency (server/service_role owned only)
CREATE TABLE IF NOT EXISTS public.auth_identity_map (
    subject_id TEXT PRIMARY KEY CHECK (length(trim(subject_id)) >= 3),
    provider TEXT NOT NULL CHECK (provider IN ('clerk', 'supabase')),
    verified_email TEXT,
    display_name TEXT,
    legacy_user_id UUID REFERENCES auth.users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now()),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now())
);

DROP TRIGGER IF EXISTS trg_v7_auth_identity_map_updated_at ON public.auth_identity_map;
CREATE TRIGGER trg_v7_auth_identity_map_updated_at
BEFORE UPDATE ON public.auth_identity_map
FOR EACH ROW EXECUTE FUNCTION public.v7_set_updated_at();

ALTER TABLE public.auth_identity_map ENABLE ROW LEVEL SECURITY;

CREATE TABLE IF NOT EXISTS public.webhook_events (
    event_id TEXT PRIMARY KEY CHECK (length(trim(event_id)) >= 3),
    event_type TEXT NOT NULL,
    subject_id TEXT,
    received_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now())
);

ALTER TABLE public.webhook_events ENABLE ROW LEVEL SECURITY;

-- 3. Clerk-compatible TEXT user profile & saved places (per-operation RLS)
CREATE TABLE IF NOT EXISTS public.app_profiles (
    user_id TEXT PRIMARY KEY CHECK (length(trim(user_id)) >= 3),
    display_name TEXT CHECK (display_name IS NULL OR length(display_name) <= 100),
    locale TEXT NOT NULL DEFAULT 'en' CHECK (locale IN ('en', 'hi')),
    persona TEXT DEFAULT 'resident',
    budget_preference TEXT DEFAULT 'no_cost',
    history_enabled BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now()),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now())
);

DROP TRIGGER IF EXISTS trg_v7_app_profiles_updated_at ON public.app_profiles;
CREATE TRIGGER trg_v7_app_profiles_updated_at
BEFORE UPDATE ON public.app_profiles
FOR EACH ROW EXECUTE FUNCTION public.v7_set_updated_at();

ALTER TABLE public.app_profiles ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS v7_app_profiles_select_own ON public.app_profiles;
CREATE POLICY v7_app_profiles_select_own ON public.app_profiles
    FOR SELECT TO authenticated
    USING (user_id = (select auth.jwt() ->> 'sub'));

DROP POLICY IF EXISTS v7_app_profiles_insert_own ON public.app_profiles;
CREATE POLICY v7_app_profiles_insert_own ON public.app_profiles
    FOR INSERT TO authenticated
    WITH CHECK (user_id = (select auth.jwt() ->> 'sub'));

DROP POLICY IF EXISTS v7_app_profiles_update_own ON public.app_profiles;
CREATE POLICY v7_app_profiles_update_own ON public.app_profiles
    FOR UPDATE TO authenticated
    USING (user_id = (select auth.jwt() ->> 'sub'))
    WITH CHECK (user_id = (select auth.jwt() ->> 'sub'));

DROP POLICY IF EXISTS v7_app_profiles_delete_own ON public.app_profiles;
CREATE POLICY v7_app_profiles_delete_own ON public.app_profiles
    FOR DELETE TO authenticated
    USING (user_id = (select auth.jwt() ->> 'sub'));

CREATE TABLE IF NOT EXISTS public.saved_places (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id TEXT NOT NULL CHECK (length(trim(user_id)) >= 3),
    label TEXT NOT NULL CHECK (length(trim(label)) BETWEEN 1 AND 80),
    latitude DOUBLE PRECISION NOT NULL CHECK (latitude BETWEEN -90.0 AND 90.0),
    longitude DOUBLE PRECISION NOT NULL CHECK (longitude BETWEEN -180.0 AND 180.0),
    location extensions.geography(Point, 4326)
        GENERATED ALWAYS AS (extensions.ST_SetSRID(extensions.ST_MakePoint(longitude, latitude), 4326)::extensions.geography) STORED,
    admin_area TEXT CHECK (admin_area IS NULL OR length(admin_area) <= 120),
    country_code TEXT CHECK (country_code IS NULL OR length(country_code) <= 8),
    notes TEXT CHECK (notes IS NULL OR length(notes) <= 240),
    created_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now())
);

CREATE INDEX IF NOT EXISTS idx_v7_saved_places_user_created ON public.saved_places (user_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_v7_saved_places_geo ON public.saved_places USING GIST (location);

ALTER TABLE public.saved_places ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS v7_saved_places_select_own ON public.saved_places;
CREATE POLICY v7_saved_places_select_own ON public.saved_places
    FOR SELECT TO authenticated
    USING (user_id = (select auth.jwt() ->> 'sub'));

DROP POLICY IF EXISTS v7_saved_places_insert_own ON public.saved_places;
CREATE POLICY v7_saved_places_insert_own ON public.saved_places
    FOR INSERT TO authenticated
    WITH CHECK (user_id = (select auth.jwt() ->> 'sub'));

DROP POLICY IF EXISTS v7_saved_places_update_own ON public.saved_places;
CREATE POLICY v7_saved_places_update_own ON public.saved_places
    FOR UPDATE TO authenticated
    USING (user_id = (select auth.jwt() ->> 'sub'))
    WITH CHECK (user_id = (select auth.jwt() ->> 'sub'));

DROP POLICY IF EXISTS v7_saved_places_delete_own ON public.saved_places;
CREATE POLICY v7_saved_places_delete_own ON public.saved_places
    FOR DELETE TO authenticated
    USING (user_id = (select auth.jwt() ->> 'sub'));

-- 4. Multi-source air-quality, weather, satellite & spatial catalog (strict source separation)
CREATE TABLE IF NOT EXISTS public.air_quality_stations (
    station_id TEXT PRIMARY KEY,
    provider TEXT NOT NULL CHECK (provider IN ('cpcb_ogd', 'openaq_v3')),
    source_kind TEXT NOT NULL DEFAULT 'ground_observation' CHECK (source_kind = 'ground_observation'),
    station_name TEXT NOT NULL,
    agency TEXT NOT NULL,
    country_code TEXT,
    state_name TEXT,
    city_name TEXT,
    is_monitor BOOLEAN NOT NULL DEFAULT TRUE,
    latitude DOUBLE PRECISION NOT NULL CHECK (latitude BETWEEN -90.0 AND 90.0),
    longitude DOUBLE PRECISION NOT NULL CHECK (longitude BETWEEN -180.0 AND 180.0),
    location extensions.geography(Point, 4326)
        GENERATED ALWAYS AS (extensions.ST_SetSRID(extensions.ST_MakePoint(longitude, latitude), 4326)::extensions.geography) STORED,
    source_url TEXT,
    last_observed_at TIMESTAMPTZ,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now())
);

CREATE INDEX IF NOT EXISTS idx_v7_stations_geo ON public.air_quality_stations USING GIST (location);
CREATE INDEX IF NOT EXISTS idx_v7_stations_provider ON public.air_quality_stations (provider, country_code);

CREATE TABLE IF NOT EXISTS public.air_quality_sensors (
    sensor_id BIGINT PRIMARY KEY,
    station_id TEXT NOT NULL REFERENCES public.air_quality_stations(station_id) ON DELETE CASCADE,
    parameter TEXT NOT NULL,
    unit TEXT NOT NULL,
    averaging_period TEXT NOT NULL DEFAULT '1h',
    updated_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now())
);

CREATE TABLE IF NOT EXISTS public.observations (
    id BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    station_id TEXT NOT NULL REFERENCES public.air_quality_stations(station_id) ON DELETE CASCADE,
    sensor_id BIGINT REFERENCES public.air_quality_sensors(sensor_id) ON DELETE SET NULL,
    source_kind TEXT NOT NULL DEFAULT 'ground_observation' CHECK (source_kind = 'ground_observation'),
    provider TEXT NOT NULL CHECK (provider IN ('cpcb_ogd', 'openaq_v3')),
    parameter TEXT NOT NULL,
    value DOUBLE PRECISION NOT NULL CHECK (value >= 0.0),
    unit TEXT NOT NULL,
    averaging_period TEXT NOT NULL,
    observed_at TIMESTAMPTZ NOT NULL,
    ingested_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now()),
    anomaly_flag BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE INDEX IF NOT EXISTS idx_v7_observations_station_time ON public.observations (station_id, parameter, observed_at DESC);

CREATE TABLE IF NOT EXISTS public.reported_aqi (
    id BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    station_id TEXT NOT NULL REFERENCES public.air_quality_stations(station_id) ON DELETE CASCADE,
    source_kind TEXT NOT NULL CHECK (source_kind IN ('reported_official_aqi', 'computed_cpcb_aqi')),
    aqi_value INTEGER NOT NULL CHECK (aqi_value BETWEEN 0 AND 1000),
    aqi_category TEXT NOT NULL,
    dominant_pollutant TEXT,
    methodology_note TEXT NOT NULL,
    valid_from TIMESTAMPTZ,
    valid_to TIMESTAMPTZ NOT NULL,
    ingested_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now())
);

CREATE TABLE IF NOT EXISTS public.model_runs (
    run_id TEXT PRIMARY KEY,
    provider TEXT NOT NULL CHECK (provider IN ('open_meteo_cams', 'open_meteo_weather')),
    source_kind TEXT NOT NULL CHECK (source_kind IN ('model_forecast', 'weather_context')),
    model_name TEXT NOT NULL,
    attribution TEXT NOT NULL,
    non_commercial_only BOOLEAN NOT NULL DEFAULT TRUE,
    retrieved_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS public.forecast_values (
    id BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    run_id TEXT NOT NULL REFERENCES public.model_runs(run_id) ON DELETE CASCADE,
    source_kind TEXT NOT NULL DEFAULT 'model_forecast' CHECK (source_kind = 'model_forecast'),
    latitude DOUBLE PRECISION NOT NULL,
    longitude DOUBLE PRECISION NOT NULL,
    valid_at TIMESTAMPTZ NOT NULL,
    pm2_5 DOUBLE PRECISION,
    pm10 DOUBLE PRECISION,
    no2 DOUBLE PRECISION,
    o3 DOUBLE PRECISION,
    so2 DOUBLE PRECISION,
    co DOUBLE PRECISION,
    unit TEXT NOT NULL DEFAULT 'µg/m³'
);

CREATE INDEX IF NOT EXISTS idx_v7_forecast_grid_time ON public.forecast_values (latitude, longitude, valid_at DESC);

CREATE TABLE IF NOT EXISTS public.weather_context (
    id BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    run_id TEXT REFERENCES public.model_runs(run_id) ON DELETE SET NULL,
    source_kind TEXT NOT NULL DEFAULT 'weather_context' CHECK (source_kind = 'weather_context'),
    latitude DOUBLE PRECISION NOT NULL,
    longitude DOUBLE PRECISION NOT NULL,
    valid_at TIMESTAMPTZ NOT NULL,
    temperature_2m_c DOUBLE PRECISION,
    relative_humidity_2m_pct DOUBLE PRECISION,
    precipitation_mm DOUBLE PRECISION,
    wind_speed_10m_kmh DOUBLE PRECISION,
    wind_direction_10m_deg DOUBLE PRECISION,
    attribution TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS public.fire_detections (
    hotspot_id TEXT PRIMARY KEY,
    source_kind TEXT NOT NULL DEFAULT 'satellite_detection' CHECK (source_kind = 'satellite_detection'),
    latitude DOUBLE PRECISION NOT NULL CHECK (latitude BETWEEN -90.0 AND 90.0),
    longitude DOUBLE PRECISION NOT NULL CHECK (longitude BETWEEN -180.0 AND 180.0),
    location extensions.geography(Point, 4326)
        GENERATED ALWAYS AS (extensions.ST_SetSRID(extensions.ST_MakePoint(longitude, latitude), 4326)::extensions.geography) STORED,
    acquired_at TIMESTAMPTZ NOT NULL,
    satellite TEXT NOT NULL,
    instrument TEXT NOT NULL,
    confidence TEXT NOT NULL,
    frp_mw DOUBLE PRECISION,
    attribution TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_v7_fire_geo ON public.fire_detections USING GIST (location);

CREATE TABLE IF NOT EXISTS public.spatial_boundaries (
    boundary_id TEXT PRIMARY KEY,
    source_kind TEXT NOT NULL DEFAULT 'spatial_context' CHECK (source_kind = 'spatial_context'),
    country_code TEXT NOT NULL,
    admin_level TEXT NOT NULL,
    name TEXT NOT NULL,
    dataset_year INTEGER,
    license TEXT NOT NULL,
    attribution TEXT NOT NULL,
    geom extensions.geography(MultiPolygon, 4326)
);

CREATE TABLE IF NOT EXISTS public.provider_cache (
    cache_key TEXT PRIMARY KEY,
    provider TEXT NOT NULL,
    payload JSONB NOT NULL,
    cached_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now()),
    expires_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS public.provider_fetch_log (
    id BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    provider TEXT NOT NULL,
    outcome TEXT NOT NULL,
    http_status INTEGER,
    duration_ms DOUBLE PRECISION,
    recorded_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now())
);

-- Enable RLS across all environmental & cache tables (read public catalogs only; writes service_role only)
ALTER TABLE public.air_quality_stations ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.air_quality_sensors ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.observations ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.reported_aqi ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.model_runs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.forecast_values ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.weather_context ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.fire_detections ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.spatial_boundaries ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.provider_cache ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.provider_fetch_log ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS v7_public_read_stations ON public.air_quality_stations;
CREATE POLICY v7_public_read_stations ON public.air_quality_stations FOR SELECT TO anon, authenticated USING (true);

DROP POLICY IF EXISTS v7_public_read_sensors ON public.air_quality_sensors;
CREATE POLICY v7_public_read_sensors ON public.air_quality_sensors FOR SELECT TO anon, authenticated USING (true);

DROP POLICY IF EXISTS v7_public_read_observations ON public.observations;
CREATE POLICY v7_public_read_observations ON public.observations FOR SELECT TO anon, authenticated USING (true);

DROP POLICY IF EXISTS v7_public_read_reported_aqi ON public.reported_aqi;
CREATE POLICY v7_public_read_reported_aqi ON public.reported_aqi FOR SELECT TO anon, authenticated USING (true);

DROP POLICY IF EXISTS v7_public_read_boundaries ON public.spatial_boundaries;
CREATE POLICY v7_public_read_boundaries ON public.spatial_boundaries FOR SELECT TO anon, authenticated USING (true);

COMMIT;
