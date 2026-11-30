-- ============================================================================
-- AIRWISE v7 Rollback Script for 20261130000001_v7_clerk_postgis_multi_source.sql
-- Removes ONLY v7 objects while preserving baseline 001 tables cleanly.
-- Manual rollback only. Review dependent migrations and back up account data first.
-- ============================================================================

BEGIN;

DROP TABLE IF EXISTS public.provider_fetch_log CASCADE;
DROP TABLE IF EXISTS public.provider_cache CASCADE;
DROP TABLE IF EXISTS public.spatial_boundaries CASCADE;
DROP TABLE IF EXISTS public.fire_detections CASCADE;
DROP TABLE IF EXISTS public.weather_context CASCADE;
DROP TABLE IF EXISTS public.forecast_values CASCADE;
DROP TABLE IF EXISTS public.model_runs CASCADE;
DROP TABLE IF EXISTS public.reported_aqi CASCADE;
DROP TABLE IF EXISTS public.observations CASCADE;
DROP TABLE IF EXISTS public.air_quality_sensors CASCADE;
DROP TABLE IF EXISTS public.air_quality_stations CASCADE;
DROP TABLE IF EXISTS public.saved_places CASCADE;
DROP TABLE IF EXISTS public.app_profiles CASCADE;
DROP TABLE IF EXISTS public.webhook_events CASCADE;
DROP TABLE IF EXISTS public.auth_identity_map CASCADE;

DROP FUNCTION IF EXISTS public.v7_set_updated_at();

COMMIT;
