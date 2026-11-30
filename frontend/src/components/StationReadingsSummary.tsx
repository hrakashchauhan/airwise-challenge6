import {
  formatAveragingPeriod,
  formatIstTimestamp,
  formatPollutantValue,
  POLLUTANT_META,
} from '../domain/airQuality';
import type { CurrentAirQualityResponse, GroundStation } from '../types';

function stationSource(station: GroundStation) {
  if (station.provider === 'cpcb_ogd') return 'CPCB / data.gov.in official station feed';
  return station.is_monitor ? 'OpenAQ v3 monitoring station' : 'OpenAQ v3 reported sensor';
}

function StationReading({ station }: { station: GroundStation }) {
  const firstReadings = station.pollutants.slice(0, 3);
  return (
    <article className="station-reading-row">
      <div className="station-reading-heading">
        <div>
          <h3>{station.name}</h3>
          <span>{stationSource(station)} · {station.agency}</span>
        </div>
        <span className={`freshness-pill freshness-pill--${station.freshness.toLowerCase().replaceAll(/[^a-z0-9]+/g, '-')}`}>
          {station.freshness}
        </span>
      </div>
      <div className="station-reading-values" aria-label={`Reported pollutant measurements at ${station.name}`}>
        {firstReadings.length > 0 ? (
          firstReadings.map((reading) => {
            const observedAt = reading.observed_at || reading.valid_time;
            return (
              <span key={reading.pollutant} className="station-reading-value">
                <span>{POLLUTANT_META[reading.pollutant]?.shortName || reading.pollutant.toUpperCase()}</span>
                <strong>{formatPollutantValue(reading.value)}</strong>
                <small>
                  {reading.unit || 'unit not reported'} · {formatAveragingPeriod(reading.averaging_period)}
                  {observedAt ? ` · observed ${formatIstTimestamp(observedAt)}` : ''}
                </small>
              </span>
            );
          })
        ) : (
          <span className="text-secondary">No numeric pollutant value was reported for this station.</span>
        )}
      </div>
      <div className="station-reading-footer">
        <span className="tabular">
          {station.observed_at ? `Observed ${formatIstTimestamp(station.observed_at)}` : 'Observation time not reported'}
        </span>
        {station.reported_official_aqi != null && (
          <strong>Official CPCB AQI {station.reported_official_aqi}</strong>
        )}
        {station.reported_official_aqi == null && station.computed_cpcb_aqi != null && (
          <span>Computed CPCB NAQI {station.computed_cpcb_aqi}</span>
        )}
        <a href={station.source_url} target="_blank" rel="noopener noreferrer">
          Source record <span className="sr-only">for {station.name}</span>
        </a>
      </div>
    </article>
  );
}

export function StationReadingsSummary({
  data,
  loading,
  error,
  compact = false,
}: {
  data: CurrentAirQualityResponse | null;
  loading: boolean;
  error: string;
  compact?: boolean;
}) {
  const stations = data?.ground_observations ?? [];
  const list = compact ? stations.slice(0, 2) : stations;
  const groundQueryCompleted = Boolean(
    data?.sources_used.some((provider) => provider === 'cpcb_ogd' || provider === 'openaq_v3'),
  );

  return (
    <section className={`station-readings-panel ${compact ? 'station-readings-panel--compact' : ''}`} aria-labelledby="station-readings-heading">
      <div className="station-readings-heading">
        <div>
          <span className="eyebrow">VERIFIED STATION OBSERVATIONS</span>
          <h2 id="station-readings-heading">Nearby verified readings</h2>
        </div>
        {data && <span className="meta-pill">{stations.length} returned</span>}
      </div>
      <p className="station-readings-intro">
        These values belong to named ground stations. They are not interpolated estimates for your exact location.
      </p>

      {loading ? (
        <div className="station-reading-loading" role="status" aria-label="Loading nearby station readings">
          <span />
          <span />
          <span />
        </div>
      ) : error ? (
        <div className="station-reading-state station-reading-state--error" role="alert">
          Station readings could not be retrieved: {error}
        </div>
      ) : data && stations.length === 0 ? (
        <div className="station-reading-state" role="status">
          <strong>No verified ground readings were returned.</strong>
          <span>
            {groundQueryCompleted
              ? 'A ground-source query completed without a matching reading. This is a coverage result, not an authentication failure.'
              : 'This response does not confirm a completed ground-source query. Provider status is shown separately; no reading is substituted.'}
          </span>
        </div>
      ) : data ? (
        <div className="station-readings-list">
          {list.map((station) => <StationReading key={station.station_id} station={station} />)}
          {stations.length > list.length && (
            <p className="text-secondary station-more-count">{stations.length - list.length} more station readings are available in Explore.</p>
          )}
        </div>
      ) : (
        <div className="station-reading-state" role="status">
          Nearby station data has not been requested in this build.
        </div>
      )}
      {data?.limitations.length ? (
        <details className="station-limitations">
          <summary>Provider and coverage notes</summary>
          <ul>{data.limitations.slice(0, 5).map((item) => <li key={item}>{item}</li>)}</ul>
        </details>
      ) : null}
    </section>
  );
}
