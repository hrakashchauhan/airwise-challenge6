import { lazy, Suspense } from 'react';
import { useAir } from '../app/AirContext';
import { useAuth } from '../app/AuthContext';
import { RouteLink } from '../app/router';
import { useTheme } from '../app/ThemeContext';
import {
  ActionCard,
  PollutantStrip,
  ProvenanceBadge,
  SourceDisclosure,
} from '../components/AirDataComponents';
import { EvidenceExplainerDrawer } from '../components/EvidenceExplainerDrawer';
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

export function TodayPage() {
  const { user } = useAuth();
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
    dismissWelcome,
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

  return (
    <div className="page-stack">
      {/* First-visit Welcome Banner (non-blocking, guest-first) */}
      {welcomeVisible && (
        <section className="welcome-hero" aria-labelledby="welcome-heading">
          <div className="welcome-copy">
            <span className="eyebrow">
              <Icon name="leaf" size={14} /> {t.welcomeEyebrow}
            </span>
            <p id="welcome-heading" className="welcome-heading">
              {t.welcomeHeading}
            </p>
            <p>{t.welcomeBody}</p>
          </div>

          <div className="welcome-actions">
            <span style={{ fontSize: 'var(--text-label)', fontWeight: 620 }}>
              {t.welcomeChooseStart}
            </span>
            <div className="welcome-btn-row">
              <RouteLink to="/explore" className="btn btn--primary">
                <Icon name="search" size={16} />
                <span>{t.exploreLocationsBtn}</span>
              </RouteLink>
              <button
                type="button"
                className="btn btn--secondary"
                onClick={requestBrowserLocation}
              >
                <Icon name="pin" size={16} />
                <span>{t.todayUseLocation}</span>
              </button>
              <button type="button" className="btn btn--ghost" onClick={dismissWelcome}>
                {t.continueGuestBtn}
              </button>
            </div>
            <div
              style={{
                display: 'flex',
                justifyContent: 'space-between',
                alignItems: 'center',
                flexWrap: 'wrap',
                gap: '8px',
                fontSize: 'var(--text-caption)',
                color: 'var(--color-text-tertiary)',
              }}
            >
              <span>{t.welcomePrivacyNote}</span>
              {!user && <RouteLink to="/auth/login">{t.signInOrRegister}</RouteLink>}
            </div>
          </div>
        </section>
      )}

      {isStaleDisplay && (
        <div className="status-banner status-banner--warning" role="status">
          <div className="status-banner-main">
            <Icon name="alert" size={18} />
            <span>
              <strong>Stale evidence.</strong> The displayed reading may no longer represent current conditions.
              Use the timestamp and provider details before acting.
            </span>
          </div>
        </div>
      )}
      {hasFreshGroundModelConflict && (
        <div className="status-banner status-banner--warning" role="status">
          <div className="status-banner-main">
            <Icon name="alert" size={18} />
            <span>
              <strong>Sources disagree.</strong> A recent ground station reports a different concentration
              range from the regional model. The more concerning fresh station evidence is shown, while
              both sources remain labeled; guidance is conditional rather than a statement of street-level safety.
            </span>
          </div>
        </div>
      )}
      {isUnavailable && !busy && (
        <div className="status-banner status-banner--warning" role="status">
          <div className="status-banner-main">
            <Icon name="info" size={18} />
            <span>
              <strong>No current environmental reading.</strong> No verified usable concentration is available
              for this location; missing data is not zero.
            </span>
          </div>
        </div>
      )}

      {/* Primary Today Hero */}
      <section className="today-hero" aria-labelledby="today-city-heading">
        <div className="today-hero-top">
          <div className="today-location-block">
            <span className="eyebrow">{t.todayEyebrow}</span>
            <h1 id="today-city-heading">{city.city}</h1>
            <div className="today-location-sub">
              <span>
                {city.state} — {formatPrecisionLabel(city.precision)}
              </span>
              <RouteLink to="/explore">{t.todayChangeLocation}</RouteLink>
            </div>
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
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
          <div className="skeleton-grid" role="status" aria-live="polite" aria-busy="true" aria-label="Loading air-quality readings">
            <div className="skeleton-block" />
            <div className="skeleton-block" />
            <div className="skeleton-block" />
          </div>
        ) : (
          <>
            <div className="today-primary-reading">
              <div className="headline-metric">
                <span className="eyebrow">
                  {primary
                    ? `PRIMARY POLLUTANT · ${POLLUTANT_META[primary.pollutant].label} (${POLLUTANT_META[primary.pollutant].shortName})`
                    : 'AMBIENT CONCENTRATION SUMMARY'}
                </span>

                {primary && primary.value !== null ? (
                  <div className="headline-metric-row">
                    <span className="headline-number tabular">
                      {formatPollutantValue(primary.value)}
                    </span>
                    <span className="headline-unit">
                      {primary.unit || 'μg/m³'} ·{' '}
                      {formatAveragingPeriod(primary.averaging_period)}
                    </span>
                  </div>
                ) : (
                  <div className="headline-metric-row">
                    <span
                      style={{
                        fontSize: 'var(--text-h2)',
                        fontWeight: 650,
                        color: 'var(--color-text-secondary)',
                      }}
                    >
                      {isUnavailable ? 'No current environmental reading' : 'No verified numeric reading'}
                    </span>
                  </div>
                )}

                <div style={{ display: 'flex', alignItems: 'center', gap: '10px', flexWrap: 'wrap' }}>
                  <span className={`band-pill band-pill--${band.band}`}>{band.label}</span>
                  <span className="text-secondary" style={{ fontSize: 'var(--text-body-sm)' }}>
                    {band.summaryLine}
                  </span>
                </div>
              </div>

              <div className="aqi-scale-note">
                <strong>AQI scale &amp; methodology status</strong>
                <span>
                  {leadSummary.record_type === 'observation'
                    ? 'Showing station pollutant concentrations in μg/m³. Official CPCB National AQI requires verified 24h/8h multi-pollutant station sub-indices.'
                    : summaryUnavailable
                      ? 'No official AQI or concentration reading is available for this location right now.'
                      : 'Official Indian CPCB National AQI is not reported by regional model forecasts. Values above are modelled μg/m³ concentrations.'}
                </span>
              </div>
            </div>

            <PollutantStrip pollutants={leadSummary.pollutants} isUnavailable={isUnavailable} />
            {stationLead && (summary.record_type === 'forecast' || summary.record_type === 'model_estimate') && (
              <div className="model-context-strip" aria-label="Separate regional model forecast context">
                <div>
                  <span className="eyebrow">SEPARATE MODEL FORECAST</span>
                  <strong>{summary.source.source_name}</strong>
                  <span>{summary.source.model_name || 'Regional forecast'} · not a station reading</span>
                </div>
                <div className="model-context-value">
                  <strong>
                    {camsPrimary
                      ? `${formatPollutantValue(camsPrimary.value)} ${camsPrimary.unit || 'unit not reported'}`
                      : 'No model value returned'}
                  </strong>
                  <span>
                    {camsPrimary ? `${POLLUTANT_META[camsPrimary.pollutant].label} · ` : ''}
                    {summary.valid_time ? `Valid ${formatIstTimestamp(summary.valid_time)}` : 'Valid time not reported'}
                  </span>
                </div>
              </div>
            )}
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
                ? `${stationValidTime ? `Observed ${formatIstTimestamp(stationValidTime)} · ${formatRelativeAge(stationValidTime)}` : 'Observation time not reported'} · ${stationLead.freshness}`
                : summary.valid_time
                  ? `Valid ${formatIstTimestamp(summary.valid_time)}`
                  : `Retrieved ${formatIstTimestamp(summary.retrieved_at)} · ${freshness.label}`}
            </span>
            {sourceNote && <span>{sourceNote}</span>}
          </div>

          <button
            type="button"
            className="btn btn--sm btn--secondary"
            onClick={() => void saveCurrentAirCheck(leadSummary)}
            disabled={isUnavailable}
            title={isUnavailable ? 'A verified environmental reading is required before this can be saved.' : undefined}
          >
            <Icon name="check" size={14} />
            <span>{t.todaySaveCheck}</span>
          </button>
        </div>
      </section>

      <section className="today-map-overview" aria-label="Live station map and nearby observations">
        <div className="today-map-pane">
          <div className="today-map-heading">
            <div>
              <span className="eyebrow">YOUR LOCAL AIRSHED</span>
              <h2>Ground stations around {city.city}</h2>
              <p>Only verified station locations are marked. Forecast grids remain separate.</p>
            </div>
            <RouteLink to="/explore" className="btn btn--secondary btn--sm">
              Explore map <Icon name="arrowRight" size={14} />
            </RouteLink>
          </div>
          <Suspense fallback={<div className="map-loading-placeholder" role="status">Loading interactive map…</div>}>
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

      {/* Editorial Asymmetric Two-Column Decision & Provenance Layout */}
      <div className="editorial-columns">
        <div className="column-stack">
          {/* Today's Practical Guidance */}
          <section className="surface" aria-labelledby="next-actions-heading">
            <div className="section-header">
              <div className="section-header-copy">
                <span className="eyebrow">YOUR DAY, UNDERSTOOD</span>
                <h2 id="next-actions-heading">{t.todayNextActionsHeading}</h2>
                <p>
                  {plan.record_type === 'forecast'
                    ? 'Precautions include the backend’s next-24-hour CAMS forecast. Treat the predicted window as regional guidance and check local readings.'
                    : summaryUnavailable
                      ? 'General preparedness steps—not triggered by a current local environmental measurement.'
                      : `Selected deterministically (${plan.rule_version}) for your ${persona.replaceAll(
                          '_',
                          ' ',
                        )} routine and ${budget.replaceAll('_', ' ')} preference.`}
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
              <p
                className="text-tertiary"
                style={{ fontSize: 'var(--text-caption)', marginTop: 'var(--space-4)' }}
              >
                {plan.limitations.join(' ')}
              </p>
            )}
          </section>

          {/* 24-Hour Forecast Preview */}
          <section className="surface" aria-labelledby="today-forecast-heading">
            <div className="section-header" style={{ marginBottom: 'var(--space-3)' }}>
              <div className="section-header-copy">
                <span className="eyebrow">UPCOMING HOURS</span>
                <h2 id="today-forecast-heading">24-hour concentration trajectory</h2>
              </div>
              <RouteLink to="/trends" className="text-action">
                <span>Full 72h trends &amp; history</span>
                <Icon name="arrowRight" size={14} />
              </RouteLink>
            </div>

            {forecast && forecast.points.length > 0 ? (
              <TimeSeriesChart
                title="24-hour model forecast"
                subtitle={`${forecast.source.model_name || forecast.source.source_name}${
                  forecast.source.grid_resolution_km
                    ? ` · ~${forecast.source.grid_resolution_km} km coarse grid`
                    : ''
                }`}
                sourceAttribution={`${forecast.source.source_name} · Retrieved ${formatIstTimestamp(
                  forecast.retrieved_at,
                )}`}
                points={forecast.points}
                pollutant="pm2_5"
              />
            ) : (
              <p className="text-secondary" style={{ fontSize: 'var(--text-body-sm)' }}>
                {summaryUnavailable
                  ? 'No forecast series is available for this location. Model forecasts, when available, represent broad ~45 km regional grids rather than street-level readings.'
                  : 'No 24-hour forecast series was returned for this location.'}
              </p>
            )}
            {forecast && (
              <div style={{ marginTop: 'var(--space-3)' }}>
                {forecast.quality_status && forecast.quality_status !== 'valid' && (
                  <p className="text-secondary" role="status" style={{ fontSize: 'var(--text-caption)' }}>
                    Forecast quality: {forecast.quality_status}.
                  </p>
                )}
                {forecast.limitations.length > 0 && (
                  <p className="text-tertiary" style={{ fontSize: 'var(--text-caption)' }}>
                    {forecast.limitations.join(' ')}
                  </p>
                )}
              </div>
            )}
          </section>
        </div>

        <aside className="column-stack" aria-label="Household context and data provenance">
          {/* Household Indoor Context Summary */}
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
                <span className="meta-pill">Unmeasured indoors</span>
              </div>

              <h2 id="household-card-heading" style={{ fontSize: 'var(--text-h3)' }}>
                {indoor.visible_smoke
                  ? 'Visible indoor smoke reported — address source first'
                  : indoor.cooking_or_combustion_present
                    ? 'Active cooking or combustion noted'
                    : 'Indoor air depends on both kitchen sources and outside air'}
              </h2>

              <p className="text-secondary" style={{ fontSize: 'var(--text-body-sm)' }}>
                Outdoor readings never measure your room. Cooking fuel, incense, coils, and exhaust
                access change whether opening or closing windows makes sense.
              </p>

              <div>
                <RouteLink to="/plan#indoor" className="btn btn--sm btn--secondary">
                  <span>{t.todayOpenIndoor}</span>
                  <Icon name="arrowRight" size={14} />
                </RouteLink>
              </div>
            </div>
          </section>

          {/* Data Provenance & Limitations */}
          <SourceDisclosure summary={leadSummary} />

          {/* Secondary Grounded Explainer (Replaces chatbot tab) */}
          <EvidenceExplainerDrawer
            city={city}
            liveConfigured={liveConfigured}
            persona={persona}
            budget={budget}
          />
        </aside>
      </div>
    </div>
  );
}
