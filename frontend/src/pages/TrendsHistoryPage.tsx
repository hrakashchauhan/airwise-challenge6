import { useState } from 'react';
import { api } from '../api';
import { useAir } from '../app/AirContext';
import { useAuth } from '../app/AuthContext';
import { RouteLink } from '../app/router';
import { Icon } from '../components/Icon';
import { ConfirmDialog, SegmentedControl } from '../components/Primitives';
import { TimeSeriesChart } from '../components/TimeSeriesChart';
import { formatIstTimestamp, POLLUTANT_META } from '../domain/airQuality';
import type { CloudAirCheck, CloudPlanItem, PollutantCode } from '../types';

const POLLUTANT_TABS: { value: PollutantCode; label: string }[] = [
  { value: 'pm2_5', label: 'PM2.5' },
  { value: 'pm10', label: 'PM10' },
  { value: 'no2', label: 'NO₂' },
  { value: 'o3', label: 'O₃' },
  { value: 'so2', label: 'SO₂' },
  { value: 'co', label: 'CO' },
];

export function TrendsHistoryPage() {
  const {
    user,
    cloudChecks,
    cloudChecksPage,
    cloudChecksMore,
    cloudPlans,
    cloudActions,
    reportWindow,
    cloudReport,
    reportError,
    cloudBusy,
    loadCloudData,
    switchReportWindow,
    deleteCloudAirCheck,
    clearCloudAirChecks,
    deleteCloudPlan,
  } = useAuth();

  const {
    city,
    mode,
    forecast,
    forecastHours,
    localSavedChecks,
    setForecastHours,
    removeLocalCheck,
    clearLocalChecks,
  } = useAir();

  const [selectedPollutant, setSelectedPollutant] = useState<PollutantCode>('pm2_5');
  const [confirmClearOpen, setConfirmClearOpen] = useState(false);
  const [clearing, setClearing] = useState(false);
  const [inspectedCheck, setInspectedCheck] = useState<CloudAirCheck | null>(null);
  const [inspectedPlan, setInspectedPlan] = useState<CloudPlanItem | null>(null);

  const exportHistoryJson = () => {
    const payload = user
      ? {
          exported_at: new Date().toISOString(),
          air_checks: cloudChecks,
          plans: cloudPlans,
          actions: cloudActions,
          report: cloudReport,
        }
      : {
          exported_at: new Date().toISOString(),
          storage_scope: 'device_local_only',
          air_checks: localSavedChecks,
        };
    const blob = new Blob([JSON.stringify(payload, null, 2)], {
      type: 'application/json',
    });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = user ? 'airwise-account-history.json' : 'airwise-device-history.json';
    link.click();
    URL.revokeObjectURL(url);
  };

  const handleConfirmClear = async () => {
    setClearing(true);
    try {
      if (user) {
        await clearCloudAirChecks();
      } else {
        clearLocalChecks();
      }
    } finally {
      setClearing(false);
      setConfirmClearOpen(false);
    }
  };

  const handleInspectCheck = async (item: CloudAirCheck) => {
    try {
      const fresh = await api.me.getAirCheck(item.id);
      setInspectedCheck(fresh);
    } catch {
      setInspectedCheck(item);
    }
  };

  const handleInspectPlan = async (item: CloudPlanItem) => {
    try {
      const fresh = await api.me.getPlan(item.id);
      setInspectedPlan(fresh);
    } catch {
      setInspectedPlan(item);
    }
  };

  return (
    <div className="page-stack">
      <div className="section-header" style={{ marginBottom: 0 }}>
        <div className="section-header-copy">
          <span className="eyebrow">FORECAST TRAJECTORY &amp; IMMUTABLE HISTORY</span>
          <h1>Trends &amp; saved checks</h1>
          <p>
            Modelled forecast curves and your saved air-check snapshots are kept strictly separate.
            AIRWISE never presents a forecast as historical station data or interpolates across
            missing days.
          </p>
        </div>
      </div>

      {/* Section 1: 24h / 48h / 72h Forecast Trajectory */}
      <section className="surface" aria-labelledby="forecast-trends-heading">
        <div className="section-header">
          <div className="section-header-copy">
            <span className="eyebrow">UPCOMING MODEL FORECAST · {city.city.toUpperCase()}</span>
            <h2 id="forecast-trends-heading">{forecastHours}-hour pollutant forecast</h2>
          </div>

          <SegmentedControl
            label="Forecast horizon"
            value={String(forecastHours) as '24' | '48' | '72'}
            options={[
              { value: '24', label: '24 hours' },
              { value: '48', label: '48 hours' },
              { value: '72', label: '72 hours' },
            ]}
            onChange={(val) => setForecastHours(Number(val) as 24 | 48 | 72)}
          />
        </div>

        <div style={{ marginBottom: 'var(--space-4)' }}>
          <SegmentedControl
            label="Select pollutant parameter"
            value={selectedPollutant}
            options={POLLUTANT_TABS}
            onChange={setSelectedPollutant}
          />
        </div>

        {mode === 'demo' || !forecast ? (
          <div className="surface surface--sunken" style={{ padding: 'var(--space-5)' }}>
            <strong style={{ display: 'block', fontSize: 'var(--text-body-sm)' }}>
              {mode === 'demo'
                ? 'No forecast series in demo mode'
                : 'Forecast series currently unavailable'}
            </strong>
            <p className="text-secondary" style={{ fontSize: 'var(--text-label)', marginTop: '4px' }}>
              Connect Live API mode to inspect 24h–72h CAMS Global pollutant concentration curves
              and tabular breakdowns. Historical upstream station time-series are tracked for Phase 2
              (DEP-03).
            </p>
          </div>
        ) : (
          <>
            <TimeSeriesChart
              title={`${city.city} ${forecastHours}h forecast`}
              subtitle={`Modelled forecast (${forecast.source.model_name || forecast.source.provider}) · Not a CPCB station history`}
              sourceAttribution={`${forecast.source.source_name} · Retrieved ${formatIstTimestamp(
                forecast.retrieved_at,
              )}`}
              points={forecast.points}
              pollutant={selectedPollutant}
            />
            {forecast.limitations.length > 0 && (
              <p
                className="text-tertiary"
                style={{ fontSize: 'var(--text-caption)', marginTop: 'var(--space-3)' }}
              >
                {forecast.limitations.join(' ')}
              </p>
            )}
          </>
        )}
      </section>

      {/* Section 2: Saved History & Deterministic Reports */}
      <section className="surface" aria-labelledby="saved-history-heading">
        <div className="section-header">
          <div className="section-header-copy">
            <span className="eyebrow">{user ? 'YOUR ACCOUNT HISTORY' : 'YOUR DEVICE SNAPSHOTS'}</span>
            <h2 id="saved-history-heading">Recent air checks</h2>
            <p>
              {user
                ? 'Immutable snapshots and comparable trend summaries served by the AIRWISE backend under row-level security.'
                : 'Only checks you explicitly save appear here. Guest snapshots remain in this browser only.'}
            </p>
          </div>

          <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
            {(user ? cloudChecks.length > 0 || cloudPlans.length > 0 : localSavedChecks.length > 0) && (
              <button type="button" className="btn btn--secondary btn--sm" onClick={exportHistoryJson}>
                <Icon name="download" size={14} />
                <span>Export JSON</span>
              </button>
            )}
            {(user ? cloudChecks.length > 0 : localSavedChecks.length > 0) && (
              <button
                type="button"
                className="btn btn--danger btn--sm"
                onClick={() => setConfirmClearOpen(true)}
              >
                <Icon name="trash" size={14} />
                <span>{user ? 'Clear checks' : 'Clear all'}</span>
              </button>
            )}
          </div>
        </div>

        {user ? (
          <div style={{ display: 'grid', gap: 'var(--space-5)' }}>
            {reportError && !cloudReport && (
              <div className="status-banner status-banner--warning" role="status">
                <span>Report summary could not be loaded right now ({reportError}). Saved checks remain listed below.</span>
              </div>
            )}
            {/* Cloud 7-day / 30-day deterministic report */}
            {cloudReport && (
              <div
                className="surface surface--subtle"
                aria-label="Account air-quality report"
                style={{ display: 'grid', gap: 'var(--space-4)' }}
              >
                <div
                  style={{
                    display: 'flex',
                    justifyContent: 'space-between',
                    alignItems: 'flex-start',
                    gap: '12px',
                    flexWrap: 'wrap',
                  }}
                >
                  <div>
                    <span className="eyebrow">DETERMINISTIC HISTORY REPORT</span>
                    <h3 style={{ fontSize: 'var(--text-h3)', marginTop: '4px' }}>
                      {reportWindow === 'weekly' ? '7-day summary' : '30-day summary'}
                    </h3>
                    <span className="text-tertiary tabular" style={{ fontSize: 'var(--text-caption)' }}>
                      {cloudReport.period_start} to {cloudReport.period_end} ({cloudReport.timezone})
                    </span>
                  </div>

                  <div className="segmented" role="tablist" aria-label="Report window">
                    <button
                      type="button"
                      role="tab"
                      aria-selected={reportWindow === 'weekly'}
                      className={`segmented-btn ${reportWindow === 'weekly' ? 'is-active' : ''}`}
                      onClick={() => void switchReportWindow('weekly')}
                    >
                      7 days
                    </button>
                    <button
                      type="button"
                      role="tab"
                      aria-selected={reportWindow === 'monthly'}
                      className={`segmented-btn ${reportWindow === 'monthly' ? 'is-active' : ''}`}
                      onClick={() => void switchReportWindow('monthly')}
                    >
                      30 days
                    </button>
                  </div>
                </div>

                <div className="kpi-strip">
                  <div className="kpi-tile">
                    <span className="kpi-tile-label">Coverage</span>
                    <strong className="kpi-tile-value">
                      {cloudReport.coverage.coverage_percent}%
                    </strong>
                    <span className="text-tertiary tabular" style={{ fontSize: 'var(--text-caption)' }}>
                      {cloudReport.coverage.days_with_checks}/{cloudReport.coverage.days_requested} days
                      checked
                    </span>
                  </div>
                  <div className="kpi-tile">
                    <span className="kpi-tile-label">Live checks</span>
                    <strong className="kpi-tile-value">{cloudReport.coverage.live_checks}</strong>
                    <span className="text-tertiary tabular" style={{ fontSize: 'var(--text-caption)' }}>
                      {cloudReport.coverage.demo_checks} demo excluded
                    </span>
                  </div>
                  <div className="kpi-tile">
                    <span className="kpi-tile-label">Saved plans</span>
                    <strong className="kpi-tile-value">{cloudReport.saved_plans_count}</strong>
                    <span className="text-tertiary tabular" style={{ fontSize: 'var(--text-caption)' }}>
                      {cloudReport.action_completion.completed} actions completed
                    </span>
                  </div>
                </div>

                {cloudReport.coverage.missing_data_warnings.length > 0 && (
                  <ul className="disclosure-list">
                    {cloudReport.coverage.missing_data_warnings.map((w, idx) => (
                      <li key={idx}>{w}</li>
                    ))}
                  </ul>
                )}

                {cloudReport.pollutant_trends.length > 0 && (
                  <div className="source-adapter-grid">
                    {cloudReport.pollutant_trends
                      .filter((t) => t.sample_count > 0 || t.pollutant === 'pm2_5')
                      .map((trend) => (
                        <div key={trend.pollutant} className="adapter-card">
                          <strong>{POLLUTANT_META[trend.pollutant]?.label || trend.pollutant}</strong>
                          <span style={{ fontSize: 'var(--text-label)' }}>
                            {trend.comparable && trend.average_value != null
                              ? `Avg ${trend.average_value} ${trend.unit || ''} · ${trend.trend_direction.replaceAll('_', ' ')}`
                              : trend.status.replaceAll('_', ' ')}
                          </span>
                          <span className="text-tertiary" style={{ fontSize: 'var(--text-caption)' }}>
                            {trend.note || `${trend.sample_count} saved samples`}
                          </span>
                        </div>
                      ))}
                  </div>
                )}
              </div>
            )}

            {cloudBusy && <p className="text-secondary">Loading saved account history…</p>}

            {cloudChecks.length === 0 && cloudPlans.length === 0 && !cloudBusy ? (
              <div className="state-panel">
                <span className="state-icon">
                  <Icon name="clock" size={20} />
                </span>
                <h3>No cloud checks saved yet</h3>
                <p>Save an air check from Today or a daily plan from the Plan view to keep a snapshot.</p>
                <RouteLink to="/" className="btn btn--primary">
                  <span>Go to overview</span>
                  <Icon name="arrowRight" size={15} />
                </RouteLink>
              </div>
            ) : (
              <>
                <div className="history-rows">
                  {cloudChecks.map((item) => (
                    <article key={item.id} className="history-row">
                      <div style={{ display: 'grid', gap: '3px' }}>
                        <strong>{item.location_snapshot.city}</strong>
                        <span className="text-secondary tabular" style={{ fontSize: 'var(--text-caption)' }}>
                          {formatIstTimestamp(item.saved_at)}
                        </span>
                        <span className="meta-pill" style={{ justifySelf: 'start' }}>
                          {item.data_snapshot.record_type === 'demo'
                            ? 'DEMO — NOT LIVE DATA'
                            : `Snapshot · ${item.data_snapshot.record_type || 'saved'}`}
                        </span>
                      </div>
                      <div style={{ display: 'flex', gap: '8px', alignItems: 'center' }}>
                        <button
                          type="button"
                          className="btn btn--sm btn--ghost"
                          onClick={() => void handleInspectCheck(item)}
                        >
                          Inspect
                        </button>
                        <button
                          type="button"
                          className="text-action text-action--danger"
                          aria-label={`Delete check for ${item.location_snapshot.city}`}
                          onClick={() => void deleteCloudAirCheck(item.id)}
                        >
                          Delete
                        </button>
                      </div>
                    </article>
                  ))}
                </div>

                {cloudChecksMore && (
                  <div>
                    <button
                      type="button"
                      className="btn btn--secondary btn--sm"
                      onClick={() => void loadCloudData(cloudChecksPage + 1, true)}
                    >
                      Load older checks
                    </button>
                  </div>
                )}

                {cloudPlans.length > 0 && (
                  <div style={{ display: 'grid', gap: 'var(--space-3)' }}>
                    <h3 style={{ fontSize: 'var(--text-h3)' }}>Saved daily plans</h3>
                    <div className="history-rows">
                      {cloudPlans.map((planItem) => (
                        <article key={planItem.id} className="history-row">
                          <div style={{ display: 'grid', gap: '3px' }}>
                            <strong>
                              {planItem.location_snapshot.city} ·{' '}
                              {planItem.plan_snapshot.actions.length} actions
                            </strong>
                            <span className="text-secondary tabular" style={{ fontSize: 'var(--text-caption)' }}>
                              {formatIstTimestamp(planItem.saved_at)} · {planItem.plan_snapshot.rule_version}
                            </span>
                          </div>
                          <div style={{ display: 'flex', gap: '8px', alignItems: 'center' }}>
                            <button
                              type="button"
                              className="btn btn--sm btn--ghost"
                              onClick={() => void handleInspectPlan(planItem)}
                            >
                              View actions
                            </button>
                            <button
                              type="button"
                              className="text-action text-action--danger"
                              aria-label={`Delete saved plan for ${planItem.location_snapshot.city}`}
                              onClick={() => void deleteCloudPlan(planItem.id)}
                            >
                              Delete
                            </button>
                          </div>
                        </article>
                      ))}
                    </div>
                  </div>
                )}

                {cloudActions.length > 0 && (
                  <div style={{ display: 'grid', gap: 'var(--space-3)' }}>
                    <h3 style={{ fontSize: 'var(--text-h3)' }}>Recent action feedback</h3>
                    <div className="history-rows">
                      {cloudActions.slice(0, 8).map((act) => (
                        <article key={act.id} className="history-row">
                          <div style={{ display: 'grid', gap: '2px' }}>
                            <strong>{act.title_snapshot}</strong>
                            <span className="text-secondary tabular" style={{ fontSize: 'var(--text-caption)' }}>
                              {formatIstTimestamp(act.status_updated_at)}
                            </span>
                          </div>
                          <span className="meta-pill">
                            {act.status.replaceAll('_', ' ')}
                            {act.reason_code ? ` (${act.reason_code.replaceAll('_', ' ')})` : ''}
                          </span>
                        </article>
                      ))}
                    </div>
                  </div>
                )}
              </>
            )}
          </div>
        ) : localSavedChecks.length === 0 ? (
          <div className="state-panel">
            <span className="state-icon">
              <Icon name="clock" size={20} />
            </span>
            <h3>No saved checks yet</h3>
            <p>
              Save an air check from Today to keep an immutable local snapshot on this browser. Sign
              in only if you want cross-device sync.
            </p>
            <RouteLink to="/" className="btn btn--primary">
              <span>Go to overview</span>
              <Icon name="arrowRight" size={15} />
            </RouteLink>
          </div>
        ) : (
          <div className="history-rows">
            {localSavedChecks.map((item) => (
              <article key={item.id} className="history-row">
                <div style={{ display: 'grid', gap: '3px' }}>
                  <strong>{item.city}</strong>
                  <span className="text-secondary tabular" style={{ fontSize: 'var(--text-caption)' }}>
                    {formatIstTimestamp(item.savedAt)}
                  </span>
                  <span className="meta-pill" style={{ justifySelf: 'start' }}>
                    {item.mode === 'demo' ? 'DEMO — NOT LIVE DATA' : 'Live API snapshot'}
                  </span>
                </div>
                <button
                  type="button"
                  className="text-action text-action--danger"
                  aria-label={`Delete check for ${item.city}`}
                  onClick={() => removeLocalCheck(item.id)}
                >
                  Delete
                </button>
              </article>
            ))}
          </div>
        )}
      </section>

      {/* Destructive Clear Confirmation Dialog */}
      <ConfirmDialog
        open={confirmClearOpen}
        title={user ? 'Clear all saved cloud air checks?' : 'Clear all saved device checks?'}
        description={
          user
            ? 'This permanently removes your saved air-check snapshots from your AIRWISE account.'
            : 'This removes all saved air checks from this browser’s local storage.'
        }
        confirmLabel="Clear checks"
        danger
        busy={clearing}
        onConfirm={() => void handleConfirmClear()}
        onCancel={() => setConfirmClearOpen(false)}
      />

      {/* Snapshot Detail Modal */}
      <ConfirmDialog
        open={Boolean(inspectedCheck)}
        title={
          inspectedCheck
            ? `${inspectedCheck.location_snapshot.city} snapshot`
            : 'Saved check'
        }
        description={
          inspectedCheck ? `Saved ${formatIstTimestamp(inspectedCheck.saved_at)}` : undefined
        }
        confirmLabel="Done"
        cancelLabel="Close"
        onConfirm={() => setInspectedCheck(null)}
        onCancel={() => setInspectedCheck(null)}
      >
        {inspectedCheck && (
          <div style={{ display: 'grid', gap: '8px', fontSize: 'var(--text-label)' }}>
            <div>
              <strong>Record type:</strong> {inspectedCheck.data_snapshot.record_type || 'saved'}
            </div>
            {inspectedCheck.data_snapshot.source && (
              <div>
                <strong>Source:</strong> {inspectedCheck.data_snapshot.source.source_name}
              </div>
            )}
            {Array.isArray(inspectedCheck.data_snapshot.pollutants) &&
              inspectedCheck.data_snapshot.pollutants.length > 0 && (
                <ul className="disclosure-list">
                  {inspectedCheck.data_snapshot.pollutants.map((p) => (
                    <li key={p.pollutant}>
                      {POLLUTANT_META[p.pollutant]?.label || p.pollutant}:{' '}
                      {p.value === null ? 'Not reported' : `${p.value} ${p.unit || ''}`}
                    </li>
                  ))}
                </ul>
              )}
          </div>
        )}
      </ConfirmDialog>

      <ConfirmDialog
        open={Boolean(inspectedPlan)}
        title={
          inspectedPlan
            ? `${inspectedPlan.location_snapshot.city} daily plan snapshot`
            : 'Saved plan'
        }
        description={
          inspectedPlan
            ? `Saved ${formatIstTimestamp(inspectedPlan.saved_at)} · ${inspectedPlan.plan_snapshot.rule_version}`
            : undefined
        }
        confirmLabel="Done"
        cancelLabel="Close"
        onConfirm={() => setInspectedPlan(null)}
        onCancel={() => setInspectedPlan(null)}
      >
        {inspectedPlan && (
          <ul className="disclosure-list">
            {inspectedPlan.plan_snapshot.actions.map((a) => (
              <li key={a.id}>
                <strong>{a.title}</strong> ({a.timing})
              </li>
            ))}
          </ul>
        )}
      </ConfirmDialog>
    </div>
  );
}
