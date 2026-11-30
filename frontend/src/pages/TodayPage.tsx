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
import { TimeSeriesChart } from '../components/TimeSeriesChart';
import {
  classifyConcentrationBand,
  describeRecordType,
  evaluateFreshness,
  formatAveragingPeriod,
  formatIstTimestamp,
  formatPollutantValue,
  POLLUTANT_META,
  selectPrimaryPollutant,
} from '../domain/airQuality';
import { formatPrecisionLabel } from '../domain/locations';

export function TodayPage() {
  const { user } = useAuth();
  const { t } = useTheme();
  const {
    city,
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

  const isUnavailable = summary.record_type === 'unknown' || summary.quality_status === 'unavailable';
  const primary = selectPrimaryPollutant(summary.pollutants);
  const band = classifyConcentrationBand(summary);
  const freshness = evaluateFreshness(summary);
  const recordMeta = describeRecordType(summary);
  const isPinned = devicePlaces.some(
    (p) =>
      p.city.toLowerCase() === city.city.toLowerCase() &&
      Math.abs(p.latitude - city.latitude) < 0.02,
  );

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
            <ProvenanceBadge summary={summary} />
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
          <div className="skeleton-grid" aria-label="Loading air-quality readings">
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
                  {summary.record_type === 'observation'
                    ? 'Showing station pollutant concentrations in μg/m³. Official CPCB National AQI requires verified 24h/8h multi-pollutant station sub-indices.'
                    : isUnavailable
                      ? 'No official AQI or concentration reading is available for this location right now.'
                      : 'Official Indian CPCB National AQI is not reported by regional model forecasts. Values above are modelled μg/m³ concentrations.'}
                </span>
              </div>
            </div>

            <PollutantStrip pollutants={summary.pollutants} isUnavailable={isUnavailable} />
          </>
        )}

        <div className="provenance-footer">
          <div className="provenance-meta-items">
            <span>
              <strong>{summary.source.source_name}</strong> ({recordMeta.subtitle})
            </span>
            <span className="tabular">
              {summary.valid_time
                ? `Valid ${formatIstTimestamp(summary.valid_time)}`
                : `Retrieved ${formatIstTimestamp(summary.retrieved_at)}`}{' '}
              · {freshness.label}
            </span>
            {sourceNote && <span>{sourceNote}</span>}
          </div>

          <button
            type="button"
            className="btn btn--sm btn--secondary"
            onClick={() => void saveCurrentAirCheck()}
            disabled={isUnavailable}
            title={isUnavailable ? 'A verified environmental reading is required before this can be saved.' : undefined}
          >
            <Icon name="check" size={14} />
            <span>{t.todaySaveCheck}</span>
          </button>
        </div>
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
                  {isUnavailable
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
                {isUnavailable
                  ? 'No forecast series is available for this location. Model forecasts, when available, represent broad ~45 km regional grids rather than street-level readings.'
                  : 'No 24-hour forecast series was returned for this location.'}
              </p>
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
          <SourceDisclosure summary={summary} />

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
