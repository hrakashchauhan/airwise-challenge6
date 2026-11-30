export type PollutantCode = 'pm2_5' | 'pm10' | 'no2' | 'o3' | 'so2' | 'co';

export type Pollutant = {
  pollutant: PollutantCode;
  value: number | null;
  unit: string | null;
  averaging_period: string | null;
  valid_time?: string | null;
  observed_at?: string | null;
  quality_note?: string | null;
};

export type DataKind =
  | 'station_observation'
  | 'model_forecast'
  | 'model_estimate'
  | 'demo_fixture'
  | 'unavailable';

export type AirRecordType =
  | 'observation'
  | 'forecast'
  | 'model_estimate'
  | 'demo'
  | 'unknown';

export type QualityStatus =
  | 'valid'
  | 'stale'
  | 'partial'
  | 'suspect'
  | 'unavailable'
  | 'demo';

export type Source = {
  provider: string;
  source_name: string;
  data_kind: DataKind;
  model_name?: string | null;
  grid_resolution_km?: number | null;
  time_step_hours?: number | null;
  source_url?: string;
  licence_note?: string | null;
};

export type AirSummary = {
  location: { latitude: number; longitude: number; display_name: string | null };
  record_type: AirRecordType;
  source: Source;
  retrieved_at: string;
  valid_time: string | null;
  pollutants: Pollutant[];
  quality_status?: QualityStatus;
  limitations: string[];
};

export type PersonaCode =
  | 'resident'
  | 'student_commuter'
  | 'outdoor_worker'
  | 'caregiver'
  | 'household_cook'
  | 'older_adult';

export type BudgetCode = 'no_cost' | 'low_cost' | 'flexible';

export type RoutineActivity =
  | 'commute'
  | 'outdoor_work'
  | 'school'
  | 'cooking'
  | 'exercise'
  | 'caregiving'
  | 'home';

export type GoalCode =
  | 'protect_children'
  | 'safe_commute'
  | 'cleaner_cooking'
  | 'outdoor_fitness'
  | 'reduce_dust'
  | 'general_awareness';

export type TimeOfDay = 'morning' | 'midday' | 'evening' | 'night';

export type ActionStatus =
  | 'saved'
  | 'started'
  | 'completed'
  | 'not_feasible'
  | 'dismissed';

export type ActionReasonCode =
  | 'time'
  | 'cost'
  | 'access'
  | 'work_constraint'
  | 'not_relevant'
  | 'other';

export type IndoorContextState = {
  cooking_or_combustion_present: boolean;
  visible_smoke: boolean;
  ventilation_limited: boolean;
};

export type Action = {
  id: string;
  title: string;
  why: string;
  timing: string;
  effort: 'low' | 'medium' | 'high';
  cost_band: BudgetCode;
  evidence_ids: string[];
  limitations: string[];
  relevant_pollutant_or_condition?: string;
  priority?: 'high' | 'medium' | 'low';
  data_source_ref?: string;
};

export type PlanResponse = {
  plan_id: string;
  rule_version: string;
  record_type: 'observation' | 'forecast' | 'model_estimate' | 'demo' | 'unknown';
  actions: Action[];
  limitations: string[];
};

export type ForecastPoint = {
  valid_time: string;
  pollutants: Pollutant[];
};

export type ForecastResponse = {
  record_type: 'forecast' | 'model_estimate' | 'demo';
  source: Source;
  retrieved_at: string;
  quality_status?: 'valid' | 'stale' | 'partial' | 'suspect' | 'unavailable' | 'demo';
  points: ForecastPoint[];
  limitations: string[];
};

export type AssistantResponse = {
  answer: string;
  evidence_ids: string[];
  limitations: string[];
  ai_enabled: boolean;
  fallback_reason?: string | null;
};

export type SourceStatusItem = {
  provider: string;
  status: 'available' | 'stale' | 'disabled' | 'unavailable' | 'loading' | 'demo';
  note: string | null;
  last_success_at: string | null;
  configuration?: 'configured' | 'missing' | 'disabled' | 'unsupported';
  authentication?: 'not_required' | 'unverified' | 'verified' | 'rejected' | 'missing';
  outcome?:
    | 'pending'
    | 'data'
    | 'empty'
    | 'stale_cache'
    | 'timeout'
    | 'rate_limited'
    | 'network_error'
    | 'provider_error'
    | 'disabled';
};

export type MapStationItem = {
  station_id: string;
  name: string;
  latitude: number;
  longitude: number;
  provider: 'cpcb_ogd' | 'openaq_v3';
  agency: string;
  source_kind?: 'ground_observation';
  country?: string | null;
  city?: string | null;
  state?: string | null;
  is_monitor?: boolean;
  observed_at?: string | null;
  freshness: string;
  reported_official_aqi?: number | null;
  computed_cpcb_aqi?: number | null;
  cpcb_category?: string | null;
  aqi_methodology_note?: string | null;
  dominant_pollutant?: string | null;
  pollutants: Pollutant[];
  source_url: string;
};

export type MapCluster = {
  cluster_id: string;
  latitude: number;
  longitude: number;
  station_count: number;
  providers: string[];
  sample_names: string[];
};

export type MapStationsResponse = {
  bbox: number[];
  zoom: number;
  clustered: boolean;
  clusters: MapCluster[];
  stations: MapStationItem[];
  stale: boolean;
  sources_queried: string[];
  limitations: string[];
};

export type PlaceSearchItem = {
  display_name: string;
  short_name: string;
  latitude: number;
  longitude: number;
  country_code: string | null;
  admin_area: string | null;
  provider: string;
  attribution: string;
  source_kind: 'spatial_context';
};

export type PlaceSearchResponse = {
  query: string;
  results: PlaceSearchItem[];
  attribution: string;
};

export type CoverageAreaResponse = {
  location: { latitude: number; longitude: number; display_name: string | null };
  nearest_stations_count: number;
  providers_available: string[];
  has_official_cpcb: boolean;
  has_openaq: boolean;
  has_forecast_grid: boolean;
  has_weather_context: boolean;
  has_fire_hotspots: boolean;
  boundary_metadata: {
    country_code: string | null;
    admin_levels: string[];
    attribution: string;
    license: string;
    limitations: string[];
  };
  limitations: string[];
};

export type HealthDependency = {
  status: 'healthy' | 'degraded' | 'unavailable' | 'not_configured' | 'loading';
  note: string;
};

export type HealthResponse = {
  status: 'ok';
  api_version: string;
  liveness: 'healthy';
  readiness: 'ready' | 'degraded';
  dependencies: {
    database: HealthDependency;
    authentication: HealthDependency;
    providers: HealthDependency;
  };
};

export type GroundStation = {
  station_id: string;
  name: string;
  latitude: number;
  longitude: number;
  provider: 'cpcb_ogd' | 'openaq_v3';
  agency: string;
  source_kind: 'ground_observation';
  country?: string | null;
  city?: string | null;
  state?: string | null;
  is_monitor: boolean;
  observed_at?: string | null;
  freshness: string;
  reported_official_aqi?: number | null;
  computed_cpcb_aqi?: number | null;
  cpcb_category?: string | null;
  aqi_methodology_note?: string | null;
  dominant_pollutant?: string | null;
  pollutants: Pollutant[];
  source_url: string;
};

export type CurrentAirQualityResponse = {
  location: { latitude: number; longitude: number; display_name: string | null };
  ground_observations: GroundStation[];
  nearest_station: GroundStation | null;
  computed_cpcb_aqi: number | null;
  cpcb_category: string | null;
  cpcb_eligibility_reason: string;
  model_forecast_context: AirSummary | null;
  weather_context: {
    timestamp: string;
    temperature_2m_c?: number | null;
    relative_humidity_2m_pct?: number | null;
    precipitation_mm?: number | null;
    wind_speed_10m_kmh?: number | null;
    wind_direction_10m_deg?: number | null;
  } | null;
  sources_used: string[];
  limitations: string[];
};

export type FireHotspot = {
  hotspot_id: string;
  latitude: number;
  longitude: number;
  acquired_at: string;
  satellite: string;
  instrument: string;
  confidence: string;
  frp_mw?: number | null;
  daynight?: string | null;
  source_kind: 'satellite_detection';
  freshness: string;
};

export type FireHotspotsResponse = {
  bbox: number[];
  days: number;
  hotspots: FireHotspot[];
  source_kind: 'satellite_detection';
  attribution: string;
  stale: boolean;
  advisory_note: string;
  limitations: string[];
};

export type City = {
  city: string;
  state: string;
  latitude: number;
  longitude: number;
  precision: string;
};

export type DeviceSavedPlace = {
  id: string;
  label: string;
  city: string;
  state: string;
  latitude: number;
  longitude: number;
  precision: string;
  isPrimary: boolean;
  createdAt: string;
};

export type CloudProfile = {
  user_id: string;
  display_name: string | null;
  locale: 'en' | 'hi';
  onboarding_completed: boolean;
  created_at?: string | null;
  updated_at?: string | null;
};

export type CloudPreferences = {
  user_id: string;
  persona: string;
  budget_preference: string;
  routine: string[];
  goals: string[];
  history_enabled: boolean;
  updated_at?: string | null;
};

export type CloudSavedPlace = {
  id: string;
  user_id: string;
  label: string;
  latitude: number;
  longitude: number;
  admin_area?: string | null;
  country_code?: string | null;
  notes?: string | null;
  created_at?: string | null;
};

export type CloudAirCheck = {
  id: string;
  saved_at: string;
  location_snapshot: {
    city: string;
    state: string;
    latitude_rounded?: number | null;
    longitude_rounded?: number | null;
  };
  data_snapshot: Partial<AirSummary> & {
    imported_from_device?: boolean;
    mode?: string;
  };
  snapshot_schema_version?: string;
};

export type CloudPlanItem = {
  id: string;
  saved_at: string;
  location_snapshot: {
    city: string;
    state: string;
  };
  plan_snapshot: PlanResponse;
  snapshot_schema_version?: string;
};

export type CloudActionItem = {
  id: string;
  action_id: string;
  rule_id: string;
  rule_version: string;
  title_snapshot: string;
  status: ActionStatus;
  reason_code?: ActionReasonCode | string | null;
  created_at?: string | null;
  status_updated_at: string;
};

export type PollutantTrendReport = {
  pollutant: PollutantCode;
  status: 'comparable' | 'insufficient_data' | 'mixed_incompatible' | 'missing';
  comparable: boolean;
  unit?: string | null;
  record_type?: string | null;
  provider?: string | null;
  sample_count: number;
  earliest_value?: number | null;
  latest_value?: number | null;
  average_value?: number | null;
  min_value?: number | null;
  max_value?: number | null;
  delta?: number | null;
  trend_direction:
    | 'increasing'
    | 'decreasing'
    | 'stable'
    | 'insufficient_data'
    | 'not_comparable';
  note?: string | null;
};

export type ReportCoverage = {
  days_requested: number;
  days_with_checks: number;
  days_with_live_checks: number;
  missing_days_count: number;
  coverage_percent: number;
  total_checks: number;
  live_checks: number;
  demo_checks: number;
  imported_checks: number;
  low_data: boolean;
  low_data_guidance?: string | null;
  missing_data_warnings: string[];
};

export type HistoryReport = {
  report_kind: 'daily' | 'weekly' | 'monthly' | 'custom';
  period_start: string;
  period_end: string;
  timezone: string;
  generated_at: string;
  coverage: ReportCoverage;
  source_breakdown: { record_type: string; provider: string; count: number }[];
  pollutant_trends: PollutantTrendReport[];
  timeline: {
    id: string;
    saved_at: string;
    local_date: string;
    city: string;
    record_type: string;
    provider: string;
    quality_status?: string | null;
    pm2_5?: number | null;
    pm2_5_unit?: string | null;
  }[];
  saved_plans_count: number;
  recommendation_history: {
    action_id: string;
    title: string;
    count: number;
    latest_status?: string | null;
  }[];
  action_completion: {
    total_events: number;
    saved: number;
    started: number;
    completed: number;
    not_feasible: number;
    dismissed: number;
    completion_rate_percent?: number | null;
  };
  limitations: string[];
};

export type TrendsReportResponse = {
  period_start: string;
  period_end: string;
  timezone: string;
  generated_at: string;
  coverage: ReportCoverage;
  source_breakdown: { record_type: string; provider: string; count: number }[];
  pollutant_trends: PollutantTrendReport[];
  limitations: string[];
};

export type CoverageReportResponse = {
  period_start: string;
  period_end: string;
  timezone: string;
  generated_at: string;
  coverage: ReportCoverage;
  source_breakdown: { record_type: string; provider: string; count: number }[];
  limitations: string[];
};

export type AiUsageStatus = {
  usage_date_utc: string;
  used_today: number;
  daily_limit: number;
  remaining_today: number;
  reset_at_utc: string;
  per_minute_limit: number;
  ai_configured: boolean;
};

export type ConcentrationBand =
  | 'lower'
  | 'elevated'
  | 'high'
  | 'very_high'
  | 'unknown';

export type FreshnessState =
  | 'fresh'
  | 'delayed'
  | 'stale'
  | 'demo'
  | 'unavailable';
