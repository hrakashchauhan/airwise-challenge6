import { formatIstTimestamp } from '../domain/airQuality';
import type { CoverageAreaResponse, CurrentAirQualityResponse, SourceStatusItem } from '../types';

const PROVIDER_LABELS: Record<string, string> = {
  cpcb_ogd: 'CPCB · data.gov.in',
  openaq_v3: 'OpenAQ v3',
  nasa_firms: 'NASA FIRMS',
  nasa_firms_fire: 'NASA FIRMS',
  open_meteo_cams: 'CAMS Global forecast',
  open_meteo_weather: 'Open-Meteo weather',
  nominatim: 'Nominatim geocoding',
  imd_weather: 'IMD weather',
  imd: 'IMD weather',
  openai: 'OpenAI explanations',
  assistant: 'AIRWISE explanations',
};

const STATUS_LABELS: Record<SourceStatusItem['status'], string> = {
  available: 'Operational',
  stale: 'Degraded · stale data',
  unavailable: 'Unavailable',
  disabled: 'Disabled',
  loading: 'Awaiting first check',
  demo: 'Test fixture',
};

const CONFIG_LABELS: Record<NonNullable<SourceStatusItem['configuration']>, string> = {
  configured: 'Configuration present',
  missing: 'Configuration missing',
  disabled: 'Disabled by configuration',
  unsupported: 'Not supported in this release',
};

const AUTH_LABELS: Record<NonNullable<SourceStatusItem['authentication']>, string> = {
  not_required: 'Authentication not required',
  unverified: 'Authentication not verified',
  verified: 'Authentication verified',
  rejected: 'Authentication rejected',
  missing: 'Credential missing',
};

const OUTCOME_LABELS: Record<NonNullable<SourceStatusItem['outcome']>, string> = {
  pending: 'No completed provider request yet',
  data: 'Usable data returned',
  empty: 'Request succeeded · no matching data',
  stale_cache: 'Serving a verified stale response',
  timeout: 'Provider request timed out',
  rate_limited: 'Provider rate limit reached',
  network_error: 'Provider network error',
  provider_error: 'Provider returned an error',
  disabled: 'Provider request is disabled',
};

function providerName(provider: string): string {
  return PROVIDER_LABELS[provider.toLowerCase()] || provider.replaceAll('_', ' ');
}

function coverageCountFor(source: SourceStatusItem, air: CurrentAirQualityResponse | null) {
  if (!air) return null;
  return air.ground_observations.filter((item) => item.provider === source.provider).length;
}

export function SourceHealthPanel({
  sources,
  apiAvailable,
  coverage,
  coverageLoading = false,
  coverageError = '',
  nearbyAir,
  locationLabel,
}: {
  sources: SourceStatusItem[];
  apiAvailable: boolean;
  coverage: CoverageAreaResponse | null;
  coverageLoading?: boolean;
  coverageError?: string;
  nearbyAir: CurrentAirQualityResponse | null;
  locationLabel: string;
}) {
  const operational = sources.filter((source) => source.status === 'available').length;
  const degraded = sources.filter((source) => source.status === 'stale' || source.status === 'unavailable').length;
  const disabled = sources.filter((source) => source.status === 'disabled').length;
  const pending = sources.filter((source) => source.status === 'loading').length;
  const demo = sources.filter((source) => source.status === 'demo').length;
  const stationReadings = nearbyAir?.ground_observations.length ?? null;

  return (
    <section className="surface source-health-panel" aria-labelledby="source-health-heading">
      <div className="source-health-heading-row">
        <div className="section-header-copy">
          <span className="eyebrow">SOURCE HEALTH</span>
          <h2 id="source-health-heading">What AIRWISE could verify</h2>
          <p>
            Provider status reflects completed requests. A configured key alone does not mark a source operational.
          </p>
        </div>
        <span className={`source-health-overall ${degraded > 0 ? 'is-degraded' : operational > 0 ? 'is-operational' : 'is-pending'}`}>
          {apiAvailable ? `${operational} of ${sources.length} operational` : 'API status unavailable'}
        </span>
      </div>

      {apiAvailable && sources.length > 0 ? (
        <>
          <div className="source-health-counts" aria-label="Provider status totals">
            <span className="source-health-count source-health-count--operational">
              <strong>{operational}</strong> operational
            </span>
            <span className="source-health-count source-health-count--degraded">
              <strong>{degraded}</strong> degraded
            </span>
            <span className="source-health-count source-health-count--disabled">
              <strong>{disabled}</strong> disabled
            </span>
            {pending > 0 && <span className="source-health-count"><strong>{pending}</strong> checking</span>}
            {demo > 0 && <span className="source-health-count"><strong>{demo}</strong> test only</span>}
          </div>

          <div className="source-health-list">
            {sources.map((source) => {
              const localCount = coverageCountFor(source, nearbyAir);
              const lastSuccess = source.last_success_at
                ? formatIstTimestamp(source.last_success_at)
                : 'No successful retrieval recorded';
              return (
                <details key={source.provider} className="source-health-item">
                  <summary>
                    <span className={`source-status-dot source-status-dot--${source.status}`} aria-hidden="true" />
                    <span className="source-health-provider">{providerName(source.provider)}</span>
                    <span className={`source-status-label source-status-label--${source.status}`}>
                      {STATUS_LABELS[source.status]}
                    </span>
                    <span className="source-health-last-success tabular">
                      {source.last_success_at ? `Last success ${lastSuccess}` : 'No successful retrieval'}
                    </span>
                  </summary>
                  <div className="source-health-details">
                    <dl>
                      <div>
                        <dt>Configuration</dt>
                        <dd>{source.configuration ? CONFIG_LABELS[source.configuration] : 'Not reported by API'}</dd>
                      </div>
                      <div>
                        <dt>Authentication</dt>
                        <dd>{source.authentication ? AUTH_LABELS[source.authentication] : 'Not reported by API'}</dd>
                      </div>
                      <div>
                        <dt>Last request outcome</dt>
                        <dd>{source.outcome ? OUTCOME_LABELS[source.outcome] : 'Not reported by API'}</dd>
                      </div>
                      <div>
                        <dt>Last successful retrieval</dt>
                        <dd className="tabular">{lastSuccess}</dd>
                      </div>
                      <div>
                        <dt>Current-location readings</dt>
                        <dd>
                          {localCount === null
                            ? 'Not available for this location'
                            : `${localCount} station ${localCount === 1 ? 'reading' : 'readings'} returned`}
                        </dd>
                      </div>
                    </dl>
                    {source.note && <p className="source-health-diagnostic">{source.note}</p>}
                  </div>
                </details>
              );
            })}
          </div>
        </>
      ) : (
        <p className="source-health-empty" role="status">
          {apiAvailable
            ? 'The API has not returned any provider health records yet.'
            : 'Source status could not be retrieved from the AIRWISE API. Provider health is unknown.'}
        </p>
      )}

      <div className="source-coverage-strip" aria-live="polite">
        <div className="source-coverage-heading">
          <span className="eyebrow">LOCATION COVERAGE</span>
          <strong>{locationLabel}</strong>
        </div>
        <div className="source-coverage-metrics">
          <span className="source-coverage-metric">
            <strong>{coverageLoading ? '…' : coverage ? coverage.nearest_stations_count : '—'}</strong>
            <span>station catalog records near this point</span>
          </span>
          <span className="source-coverage-metric">
            <strong>{stationReadings === null ? '—' : stationReadings}</strong>
            <span>current ground readings returned</span>
          </span>
        </div>
        {(coverageError || coverage?.limitations?.length) && (
          <details className="source-coverage-note">
            <summary>Coverage limits</summary>
            <ul>
              {coverageError && <li>{coverageError}</li>}
              {coverage?.limitations.slice(0, 4).map((item) => <li key={item}>{item}</li>)}
              {coverage?.boundary_metadata.limitations.slice(0, 2).map((item) => <li key={`boundary-${item}`}>{item}</li>)}
            </ul>
          </details>
        )}
        <p>Catalog proximity and live pollutant readings are different measures. A zero count means no station records matched this query.</p>
      </div>
    </section>
  );
}
