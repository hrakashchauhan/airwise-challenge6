import { lazy, Suspense, useMemo } from 'react';
import { useAir } from '../app/AirContext';
import { RouteLink } from '../app/router';
import { useTheme } from '../app/ThemeContext';
import {
  ActionCard,
  PollutantStrip,
  ProvenanceBadge,
  SourceDisclosure,
} from '../components/AirDataComponents';
import { EvidenceExplainerDrawer } from '../components/EvidenceExplainerDrawer';
import { WelcomeOnboarding } from '../components/WelcomeOnboarding';
import { Icon } from '../components/Icon';
import { StationReadingsSummary } from '../components/StationReadingsSummary';
import { TimeSeriesChart } from '../components/TimeSeriesChart';
import { useNearbyAir } from '../hooks/useNearbyAir';
import {
  classifyConcentrationBand,
  describeRecordType,
  evaluateFreshness,
  formatAveragingPeriod,
  formatRelativeAge,
  formatIstTimestamp,
  formatPollutantValue,
  POLLUTANT_META,
  selectPrimaryPollutant,
} from '../domain/airQuality';
import { formatPrecisionLabel } from '../domain/locations';
import type { AirSummary } from '../types';

const IndiaAirshedMap = lazy(() =>
  import('../components/IndiaAirshedMap').then((module) => ({ default: module.IndiaAirshedMap })),
);

function getBandLabel(band: string, t: ReturnType<typeof useTheme>['t']): string {
  switch (band) {
    case 'lower': return t.bandLower;
    case 'elevated': return t.bandElevated;
    case 'high': return t.bandHigh;
    case 'very_high': return t.bandVeryHigh;
    default: return t.bandUnknown;
  }
}

function getDataTypeLabel(recordType: string, t: ReturnType<typeof useTheme>['t']): string {
  switch (recordType) {
    case 'observation': return t.dataTypeObservation;
    case 'forecast': return t.dataTypeForecast;
    case 'model_estimate': return t.dataTypeModel;
    default: return t.dataTypeUnavailable;
  }
}

function getFreshnessLabel(freshness: ReturnType<typeof evaluateFreshness>, t: ReturnType<typeof useTheme>['t']): string {
  switch (freshness.state) {
    case 'fresh': return t.freshnessFresh;
    case 'delayed': return t.freshnessDelayed;
    case 'stale': return t.freshnessStale;
    default: return t.freshnessUnknown;
  }
}

// AQI category colors (non-color indicators included for accessibility)
const AQI_CATEGORY = {
  good: { label: 'Good', icon: 'check', color: 'band-lower' },
  moderate: { label: 'Moderate', icon: 'alert', color: 'band-elevated' },
  unhealthy_sensitive: { label: 'Unhealthy for Sensitive Groups', icon: 'alert', color: 'band-high' },
  unhealthy: { label: 'Unhealthy', icon: 'alert', color: 'band-very-high' },
  very_unhealthy: { label: 'Very Unhealthy', icon: 'alert', color: 'band-very-high' },
  hazardous: { label: 'Hazardous', icon: 'alert', color: 'band-very-high' },
  unknown: { label: 'Unknown', icon: 'info', color: 'band-unknown' },
} as const;

function getAQICategory(pm25: number | null): keyof typeof AQI_CATEGORY {
  if (pm25 === null || !Number.isFinite(pm25)) return 'unknown';
  if (pm25 <= 12) return 'good';
  if (pm25 <= 35.4) return 'moderate';
  if (pm25 <= 55.4) return 'unhealthy_sensitive';
  if (pm25 <= 150.4) return 'unhealthy';
  if (pm25 <= 250.4) return 'very_unhealthy';
  return 'hazardous';
}

export function TodayPage() {
  const { t } = useTheme();
  const {
    city,
    dataRefreshRevision,
    selectCity,
    liveConfigured,
    welcomeVisible,
    summary,
    forecast,
    plan,
    sourceNote,
    busy,
    persona,
    budget,
    indoor,
    doneActionIds,
    notFeasibleReasons,
    devicePlaces,
    requestBrowserLocation,
    toggleActionDone,
    markActionNotFeasible,
    saveCurrentAirCheck,
    addDevicePlace,
  } = useAir();

  const nearbyAir = useNearbyAir(city.latitude, city.longitude, liveConfigured, dataRefreshRevision);
  const nowMs = Date.now();
  const freshStation = nearbyAir.data?.ground_observations
    .map((station) => ({
      station,
      pollutants: station.pollutants.filter((item) => {
        if (item.value === null || !Number.isFinite(item.value)) return false;
        const validTime = item.observed_at || item.valid_time;
        if (!validTime) return false;
        const ageMinutes = (nowMs - Date.parse(validTime)) / 60_000;
        return Number.isFinite(ageMinutes) && ageMinutes >= -5 && ageMinutes <= 120;
      }),
    }))
    .find(({ station, pollutants }) =>
      station.freshness.toLowerCase() === 'fresh' && selectPrimaryPollutant(pollutants) !== null,
    ) ?? null;
  const stationLead = freshStation?.station ?? null;
  const stationLeadPollutants = freshStation?.pollutants ?? [];
  const stationPrimary = selectPrimaryPollutant(stationLeadPollutants);
  const stationValidTime = stationPrimary?.observed_at || stationPrimary?.valid_time || stationLead?.observed_at || null;
  const leadSummary: AirSummary = stationLead
    ? {
        location: {
          latitude: stationLead.latitude,
          longitude: stationLead.longitude,
          display_name: stationLead.name,
        },
        record_type: 'observation',
        source: {
          provider: stationLead.provider,
          source_name: stationLead.name,
          data_kind: 'station_observation',
          source_url: stationLead.source_url,
        },
        retrieved_at: nearbyAir.retrievedAt ?? summary.retrieved_at,
        valid_time: stationValidTime,
        pollutants: stationLeadPollutants,
        quality_status: 'valid',
        limitations: nearbyAir.data?.limitations ?? [],
      }
    : summary;
  const summaryUnavailable = summary.record_type === 'unknown' || summary.quality_status === 'unavailable';
  const isUnavailable = leadSummary.record_type === 'unknown' || leadSummary.quality_status === 'unavailable';
  const primary = stationLead ? stationPrimary : selectPrimaryPollutant(leadSummary.pollutants);
  const band = classifyConcentrationBand(leadSummary);
  const freshness = evaluateFreshness(leadSummary);
  const recordMeta = describeRecordType(leadSummary);
  const camsPrimary = selectPrimaryPollutant(summary.pollutants);
  const isPinned = devicePlaces.some(
    (p) =>
      p.city.toLowerCase() === city.city.toLowerCase() &&
      Math.abs(p.latitude - city.latitude) < 0.02,
  );
  const hasFreshGroundModelConflict =
    stationLead &&
    (summary.record_type === 'forecast' || summary.record_type === 'model_estimate') &&
    camsPrimary &&
    stationPrimary &&
    stationPrimary.value !== null &&
    camsPrimary.value !== null &&
    ((stationPrimary.value >= 60 && camsPrimary.value < 60) ||
      (stationPrimary.value < 60 && camsPrimary.value >= 60));
  const isStaleDisplay =
    leadSummary.quality_status === 'stale' ||
    freshness.state === 'stale' ||
    (stationLead?.freshness || '').toLowerCase() === 'stale';

  // Simplified status messages for better UX
  const statusMessages = useMemo(() => {
    const messages = [];
    if (isStaleDisplay) {
      messages.push({
        type: 'warning' as const,
        title: 'Reading may be outdated',
        description: 'This data is older than 2 hours. Conditions may have changed.',
      });
    }
    if (hasFreshGroundModelConflict) {
      messages.push({
        type: 'warning' as const,
        title: 'Sources differ',
        description: 'Nearby station and regional forecast show different levels. We show the more concerning reading.',
      });
    }
    if (isUnavailable && !busy) {
      messages.push({
        type: 'info' as const,
        title: 'No live reading available',
        description: t.errorNoStationsNearby,
      });
    }
    if (!liveConfigured && !busy) {
      messages.push({
        type: 'info' as const,
        title: 'Using general guidance',
        description: t.errorApiNotConfigured,
      });
    }
    return messages;
  }, [isStaleDisplay, hasFreshGroundModelConflict, isUnavailable, busy, liveConfigured, t]);

  const bandLabel = getBandLabel(band.band, t);
  const dataTypeLabel = getDataTypeLabel(leadSummary.record_type, t);
  const freshnessLabel = getFreshnessLabel(freshness, t);
  
  // Get PM2.5 value for AQI category
  const pm25Value = leadSummary.pollutants.find(p => p.pollutant === 'pm2_5')?.value ?? null;
  const aqiCategory = getAQICategory(pm25Value);
  const aqiInfo = AQI_CATEGORY[aqiCategory];

  return (
    <div className="page-stack">
      {/* First-visit Welcome Onboarding - guided flow */}
      <WelcomeOnboarding />

      {/* Status banners - simplified language */}
      {statusMessages.map((msg, idx) => (
        <div key={idx} className={`status-banner status-banner--${msg.type}`} role="status">
          <div className="status-banner-main">
            <Icon name={msg.type === 'warning' ? 'alert' : 'info'} size={18} />
            <div>
              <strong>{msg.title}</strong>
              <span style={{ marginLeft: '8px' }}>{msg.description}</span>
            </div>
          </div>
        </div>
      ))}

      {/* Primary Today Hero - simplified, action-oriented */}
      <section className="today-hero" aria-labelledby="today-city-heading">
        <div className="today-hero-top">
          <div className="today-location-block">
            <span className="eyebrow">{t.todayEyebrow}</span>
            <h1 id="today-city-heading">{city.city}</h1>
            <div className="today-location-sub">
              <span>{city.state} — {formatPrecisionLabel(city.precision)}</span>
              <RouteLink to="/explore">{t.todayChangeLocation}</RouteLink>
            </div>
          </div>

          <div className="today-hero-actions" style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
            <ProvenanceBadge summary={leadSummary} />
            {!welcomeVisible && (
              <button
                type="button"
                className="btn btn--sm btn--ghost"
                onClick={requestBrowserLocation}
              >
                <Icon name="pin" size={14} />
                <span>{t.todayUseLocation}</span>
              </button>
            )}
            {!isPinned && (
              <button
                type="button"
                className="btn btn--sm btn--ghost"
                onClick={() => addDevicePlace(city)}
              >
                <Icon name="bookmark" size={14} />
                <span>{t.todayPinPlace}</span>
              </button>
            )}
          </div>
        </div>

        {busy ? (
          <div className="skeleton-grid" role="status" aria-live="polite" aria-busy="true" aria-label={t.loading}>
            <div className="skeleton-block" />
            <div className="skeleton-block" />
            <div className="skeleton-block" />
          </div>
        ) : (
          <>
            <div className="today-primary-reading">
              <div className="headline-metric">
                {/* Enhanced primary reading with AQI category */}
                {primary && primary.value !== null ? (
                  <>
                    <div className="aqi-category-display">
                      <span className={`aqi-badge aqi-badge--${aqiInfo.color}`}>
                        <Icon name={aqiInfo.icon} size={16} />
                        <span>{aqiInfo.label}</span>
                      </span>
                      <span className="aqi-category-text" aria-live="polite">
                        {aqiCategory !== 'unknown' ? `PM2.5: ${formatPollutantValue(pm25Value)} μg/m³` : 'Air quality data unavailable'}
                      </span>
                    </div>
                    
                    <div className="headline-metric-row">
                      <span className="headline-number tabular">
                        {formatPollutantValue(primary.value)}
                      </span>
                      <span className="headline-unit">
                        {primary.unit || 'μg/m³'} · {formatAveragingPeriod(primary.averaging_period)}
                      </span>
                    </div>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '10px', flexWrap: 'wrap' }}>
                      <span className={`band-pill band-pill--${band.band}`}>{bandLabel}</span>
                      <span className="text-secondary" style={{ fontSize: 'var(--text-body-sm)' }}>
                        {band.summaryLine}
                      </span>
                    </div>
                    <div className="data-type-badge">
                      <span className="meta-pill">{dataTypeLabel}</span>
                      <span className="meta-pill">{freshnessLabel}</span>
                    </div>
                  </>
                ) : (
                  <div className="headline-metric-row">
                    <span style={{ fontSize: 'var(--text-h2)', fontWeight: 650, color: 'var(--color-text-secondary)' }}>
                      {t.noData}
                    </span>
                  </div>
                )}

                {/* Primary action - clear and prominent */}
                {primary && primary.value !== null && !isUnavailable && (
                  <RouteLink to="/plan" className="btn btn--primary" style={{ marginTop: 'var(--space-3)' }}>
                    <Icon name="calendar" size={16} />
                    <span>{t.actionViewPlan}</span>
                  </RouteLink>
                )}
              </div>

              <PollutantStrip pollutants={leadSummary.pollutants} isUnavailable={isUnavailable} />

              {/* Model context - simplified, collapsible */}
              {stationLead && (summary.record_type === 'forecast' || summary.record_type === 'model_estimate') && (
                <details className="model-context-strip">
                  <summary>
                    <span className="eyebrow">{t.sourceLabel}: Regional model forecast</span>
                    <Icon name="chevronDown" size={16} />
                  </summary>
                  <div className="model-context-value">
                    <strong>
                      {camsPrimary
                        ? `${formatPollutantValue(camsPrimary.value)} ${camsPrimary.unit || '—'}`
                        : t.noData}
                    </strong>
                    <span>
                      {camsPrimary ? `${POLLUTANT_META[camsPrimary.pollutant].label} · ` : ''}
                      {summary.valid_time ? `Valid ${formatIstTimestamp(summary.valid_time)}` : 'Time not reported'}
                    </span>
                    <p className="text-secondary" style={{ fontSize: 'var(--text-caption)', marginTop: '4px' }}>
                      This is a regional model estimate (~45 km grid), not a local station reading.
                    </p>
                  </div>
                </details>
              )}
            </div>
          </>
        )}

        <div className="provenance-footer">
          <div className="provenance-meta-items">
            <span>
              <strong>{leadSummary.source.source_name}</strong>
              {stationLead ? ` · ${stationLead.agency}` : ` (${recordMeta.subtitle})`}
            </span>
            <span className="tabular">
              {stationLead
                ? `${stationValidTime ? `Observed ${formatIstTimestamp(stationValidTime)} · ${formatRelativeAge(stationValidTime)}` : 'Time not reported'} · ${stationLead.freshness}`
                : summary.valid_time
                  ? `Valid ${formatIstTimestamp(summary.valid_time)}`
                  : `Retrieved ${formatIstTimestamp(summary.retrieved_at)} · ${freshnessLabel}`}
            </span>
            {sourceNote && <span>{sourceNote}</span>}
          </div>

          <button
            type="button"
            className="btn btn--sm btn--secondary"
            onClick={() => void saveCurrentAirCheck(leadSummary)}
            disabled={isUnavailable}
            title={isUnavailable ? 'A verified reading is required to save.' : undefined}
          >
            <Icon name="check" size={14} />
            <span>{t.todaySaveCheck}</span>
          </button>
        </div>
      </section>

      {/* Map & Nearby Stations - simplified */}
      <section className="today-map-overview" aria-label="Nearby monitoring stations">
        <div className="today-map-pane">
          <div className="today-map-heading">
            <div>
              <span className="eyebrow">NEARBY STATIONS</span>
              <h2>Monitoring stations around {city.city}</h2>
              <p>Verified stations only. Tap a station for details.</p>
            </div>
            <RouteLink to="/explore" className="btn btn--secondary btn--sm">
              {t.actionViewMap} <Icon name="arrowRight" size={14} />
            </RouteLink>
          </div>
          <Suspense fallback={<div className="map-loading-placeholder" role="status">{t.loading}</div>}>
            <IndiaAirshedMap
              selectedCity={city}
              pinnedPlaces={devicePlaces}
              onSelectCity={selectCity}
              compact
              refreshKey={dataRefreshRevision}
            />
          </Suspense>
        </div>
        <StationReadingsSummary
          data={nearbyAir.data}
          loading={nearbyAir.loading}
          error={nearbyAir.error}
          compact
        />
      </section>

      {/* Two-column layout: Actions + Details */}
      <div className="editorial-columns">
        <div className="column-stack">
          {/* Today's Practical Guidance - simplified */}
          <section className="surface" aria-labelledby="next-actions-heading">
            <div className="section-header">
              <div className="section-header-copy">
                <span className="eyebrow">TODAY'S RECOMMENDATIONS</span>
                <h2 id="next-actions-heading">{t.todayNextActionsHeading}</h2>
                <p>
                  {plan.record_type === 'forecast'
                    ? 'Based on forecast for the next 24 hours. Check local readings for current conditions.'
                    : summaryUnavailable
                      ? 'General guidance — no live reading available for this location right now.'
                      : `For your ${persona.replaceAll('_', ' ')} routine and ${budget.replaceAll('_', ' ')} budget.`}
                </p>
              </div>
              <RouteLink to="/plan" className="btn btn--sm btn--secondary">
                <span>{t.todayTailorPlan}</span>
                <Icon name="arrowRight" size={14} />
              </RouteLink>
            </div>

            <div className="action-list">
              {plan.actions.slice(0, 3).map((action, idx) => (
                <ActionCard
                  key={action.id}
                  action={action}
                  index={idx}
                  completed={doneActionIds.includes(action.id)}
                  notFeasibleReason={notFeasibleReasons[action.id]}
                  onToggleDone={toggleActionDone}
                  onMarkNotFeasible={markActionNotFeasible}
                  compact
                />
              ))}
            </div>

            {plan.limitations.length > 0 && (
              <details className="limitations-disclosure">
                <summary>Limitations & notes</summary>
                <ul className="disclosure-list">
                  {plan.limitations.map((lim, i) => <li key={i}>{lim}</li>)}
                </ul>
              </details>
            )}
          </section>

          {/* 24-Hour Forecast Preview - simplified */}
          <section className="surface" aria-labelledby="today-forecast-heading">
            <div className="section-header" style={{ marginBottom: 'var(--space-3)' }}>
              <div className="section-header-copy">
                <span className="eyebrow">UPCOMING HOURS</span>
                <h2 id="today-forecast-heading">24-hour forecast</h2>
              </div>
              <RouteLink to="/trends" className="text-action">
                <span>{t.actionViewTrends} & history</span>
                <Icon name="arrowRight" size={14} />
              </RouteLink>
            </div>

            {forecast && forecast.points.length > 0 ? (
              <TimeSeriesChart
                title="PM2.5 forecast (next 24h)"
                subtitle={`Regional forecast · Model output, not street-level · ${forecast.source.grid_resolution_km ? `~${forecast.source.grid_resolution_km} km grid` : ''}`}
                sourceAttribution={`${forecast.source.source_name} · ${t.lastUpdated} ${formatIstTimestamp(forecast.retrieved_at)}`}
                points={forecast.points}
                pollutant="pm2_5"
              />
            ) : (
              <p className="text-secondary" style={{ fontSize: 'var(--text-body-sm)' }}>
                {t.noData}
              </p>
            )}
            {forecast && (
              <details className="forecast-details">
                <summary>Forecast details</summary>
                <div style={{ marginTop: 'var(--space-3)' }}>
                  {forecast.quality_status && forecast.quality_status !== 'valid' && (
                    <p className="text-secondary" role="status" style={{ fontSize: 'var(--text-caption)' }}>
                      Quality: {forecast.quality_status}.
                    </p>
                  )}
                  {forecast.limitations.length > 0 && (
                    <p className="text-tertiary" style={{ fontSize: 'var(--text-caption)' }}>
                      {forecast.limitations.join(' ')}
                    </p>
                  )}
                </div>
              </details>
            )}
          </section>
        </div>

        <aside className="column-stack" aria-label="Indoor air and data details">
          {/* Household Indoor Context - simplified */}
          <section className="surface surface--subtle" aria-labelledby="household-card-heading">
            <div style={{ display: 'grid', gap: 'var(--space-3)' }}>
              <div
                style={{
                  display: 'flex',
                  justifyContent: 'space-between',
                  alignItems: 'center',
                  gap: '8px',
                }}
              >
                <span className="eyebrow">
                  <Icon name="home" size={14} /> {t.todayHouseholdEyebrow}
                </span>
                <span className="meta-pill">Not measured</span>
              </div>

              <h2 id="household-card-heading" style={{ fontSize: 'var(--text-h3)' }}>
                {indoor.visible_smoke
                  ? 'Visible smoke — address source first'
                  : indoor.cooking_or_combustion_present
                    ? 'Cooking or burning noted'
                    : 'Indoor air depends on cooking, ventilation & outside air'}
              </h2>

              <p className="text-secondary" style={{ fontSize: 'var(--text-body-sm)' }}>
                {t.indoorGuidance}
              </p>

              <div>
                <RouteLink to="/plan#indoor" className="btn btn--sm btn--secondary">
                  <span>{t.todayOpenIndoor}</span>
                  <Icon name="arrowRight" size={14} />
                </RouteLink>
              </div>
            </div>
          </section>

          {/* Data Provenance - collapsible (progressive disclosure) */}
          <details className="surface source-disclosure-collapsible">
            <summary>
              <span className="eyebrow">
                <Icon name="shield" size={14} /> DATA SOURCE & LIMITS
              </span>
              <Icon name="chevronDown" size={16} />
            </summary>
            <SourceDisclosure summary={leadSummary} />
          </details>

          {/* Evidence Explainer - collapsible */}
          <EvidenceExplainerDrawer
            city={city}
            liveConfigured={liveConfigured}
            persona={persona}
            budget={budget}
            defaultExpanded={false}
          />
        </aside>
      </div>
    </div>
  );
}
