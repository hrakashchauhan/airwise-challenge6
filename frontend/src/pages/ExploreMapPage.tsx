import { useDeferredValue, useEffect, useState, type FormEvent } from 'react';
import { api, isLiveConfigured } from '../api';
import { useAir } from '../app/AirContext';
import { useRouter } from '../app/router';
import { ProvenanceBadge } from '../components/AirDataComponents';
import { Icon } from '../components/Icon';
import { IndiaAirshedMap } from '../components/IndiaAirshedMap';
import { formatIstTimestamp, formatPollutantValue, POLLUTANT_META } from '../domain/airQuality';
import { formatPrecisionLabel, searchSupportedCities } from '../domain/locations';
import { validateCoordinatesInput } from '../domain/validation';
import type { CurrentAirQualityResponse, FireHotspotsResponse } from '../types';

export function ExploreMapPage() {
  const { navigate } = useRouter();
  const {
    city,
    summary,
    sources,
    recentLocations,
    devicePlaces,
    selectCity,
    requestBrowserLocation,
    clearRecentLocationHistory,
    addDevicePlace,
  } = useAir();

  const [query, setQuery] = useState('');
  const deferredQuery = useDeferredValue(query);
  const matches = searchSupportedCities(deferredQuery);

  const [latInput, setLatInput] = useState('');
  const [lonInput, setLonInput] = useState('');
  const [labelInput, setLabelInput] = useState('');
  const [coordError, setCoordError] = useState<string | null>(null);
  const [nearbyAir, setNearbyAir] = useState<CurrentAirQualityResponse | null>(null);
  const [nearbyAirLoading, setNearbyAirLoading] = useState(false);
  const [nearbyAirError, setNearbyAirError] = useState('');
  const [fires, setFires] = useState<FireHotspotsResponse | null>(null);
  const [firesLoading, setFiresLoading] = useState(false);
  const [firesError, setFiresError] = useState('');

  useEffect(() => {
    if (!isLiveConfigured()) {
      setNearbyAir(null);
      setNearbyAirLoading(false);
      setNearbyAirError('');
      setFires(null);
      setFiresLoading(false);
      setFiresError('');
      return;
    }

    const controller = new AbortController();
    const fireBbox = [
      Math.max(-180, city.longitude - 0.4),
      Math.max(-90, city.latitude - 0.4),
      Math.min(180, city.longitude + 0.4),
      Math.min(90, city.latitude + 0.4),
    ].join(',');

    setNearbyAirLoading(true);
    setNearbyAirError('');
    void api
      .currentAir(city.latitude, city.longitude, controller.signal)
      .then((response) => {
        if (!controller.signal.aborted) setNearbyAir(response);
      })
      .catch((error: unknown) => {
        if (!controller.signal.aborted) {
          setNearbyAir(null);
          setNearbyAirError(error instanceof Error ? error.message : 'Nearby ground observations could not be loaded.');
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) setNearbyAirLoading(false);
      });

    setFiresLoading(true);
    setFiresError('');
    void api
      .fires(fireBbox, controller.signal)
      .then((response) => {
        if (!controller.signal.aborted) setFires(response);
      })
      .catch((error: unknown) => {
        if (!controller.signal.aborted) {
          setFires(null);
          setFiresError(error instanceof Error ? error.message : 'Satellite hotspot context could not be loaded.');
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) setFiresLoading(false);
      });

    return () => controller.abort();
  }, [city.latitude, city.longitude]);

  const handleCustomCoordinates = (e: FormEvent) => {
    e.preventDefault();
    setCoordError(null);
    const check = validateCoordinatesInput(latInput, lonInput);
    if (!check.ok) {
      setCoordError(check.error);
      return;
    }
    const customCity = {
      city: labelInput.trim().slice(0, 60) || `Point ${check.latitude.toFixed(2)}°, ${check.longitude.toFixed(2)}°`,
      state: 'Custom coordinates',
      latitude: check.latitude,
      longitude: check.longitude,
      precision: 'custom_coordinates',
    };
    selectCity(customCity);
    setLatInput('');
    setLonInput('');
    setLabelInput('');
  };

  return (
    <div className="page-stack">
      <div className="section-header" style={{ marginBottom: 0 }}>
        <div className="section-header-copy">
          <span className="eyebrow">LOCATION EXPLORATION &amp; GEOGRAPHIC CONTEXT</span>
          <h1>Explore locations &amp; airshed coverage</h1>
          <p>
            Select a supported Indian city-centre preset, enter coarse coordinates, or inspect
            which environmental data adapters are genuinely active today.
          </p>
        </div>
        <button type="button" className="btn btn--secondary" onClick={requestBrowserLocation}>
          <Icon name="pin" size={16} />
          <span>Use my coarse location</span>
        </button>
      </div>

      <div className="explore-grid">
        {/* Left column: Search, Recent Locations, Custom Coordinates */}
        <div className="column-stack">
          <section className="surface" aria-labelledby="city-search-heading">
            <div style={{ display: 'grid', gap: 'var(--space-4)' }}>
              <div style={{ display: 'grid', gap: '4px' }}>
                <h2 id="city-search-heading" style={{ fontSize: 'var(--text-h3)' }}>
                  Find a supported city
                </h2>
                <span className="text-secondary" style={{ fontSize: 'var(--text-caption)' }}>
                  Search by city or state across AIRWISE’s verified Indian reference presets.
                </span>
              </div>

              <div className="field">
                <label className="sr-only" htmlFor="explore-city-search">
                  Search city or state
                </label>
                <div className="search-combobox">
                  <span className="search-icon-left">
                    <Icon name="search" size={16} />
                  </span>
                  <input
                    id="explore-city-search"
                    type="search"
                    className="input"
                    value={query}
                    onChange={(e) => setQuery(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === 'Escape' && query) {
                        e.preventDefault();
                        setQuery('');
                      }
                      if (e.key === 'Enter' && matches.length === 1) {
                        e.preventDefault();
                        selectCity(matches[0]);
                      }
                    }}
                    placeholder="Search Delhi, Kochi, Patna, Maharashtra…"
                    autoComplete="off"
                  />
                  {query && (
                    <button
                      type="button"
                      className="search-clear-btn"
                      aria-label="Clear search query"
                      onClick={() => setQuery('')}
                    >
                      <Icon name="close" size={14} />
                    </button>
                  )}
                </div>
              </div>

              {matches.length === 0 ? (
                <div
                  className="surface surface--sunken"
                  style={{ padding: 'var(--space-4)', display: 'grid', gap: '8px' }}
                  role="status"
                >
                  <strong style={{ fontSize: 'var(--text-body-sm)' }}>
                    No preset city matched “{query.trim()}”
                  </strong>
                  <span className="text-secondary" style={{ fontSize: 'var(--text-label)' }}>
                    AIRWISE does not fabricate city names or silently substitute another town. You
                    can enter approximate decimal coordinates below or clear the search.
                  </span>
                  <div>
                    <button
                      type="button"
                      className="btn btn--sm btn--secondary"
                      onClick={() => setQuery('')}
                    >
                      Show all 13 presets
                    </button>
                  </div>
                </div>
              ) : (
                <ul className="city-result-list" aria-label="Matching supported cities">
                  {matches.map((item) => {
                    const active =
                      item.city.toLowerCase() === city.city.toLowerCase() &&
                      Math.abs(item.latitude - city.latitude) < 0.02;
                    return (
                      <li key={item.city}>
                        <button
                          type="button"
                          className={`city-result-btn ${active ? 'is-active' : ''}`}
                          onClick={() => selectCity(item)}
                          aria-current={active ? 'true' : undefined}
                        >
                          <div>
                            <strong style={{ display: 'block', fontSize: 'var(--text-body-sm)' }}>
                              {item.city}, {item.state}
                            </strong>
                            <span
                              className="text-tertiary tabular"
                              style={{ fontSize: 'var(--text-caption)' }}
                            >
                              {item.latitude.toFixed(2)}°N, {item.longitude.toFixed(2)}°E · Coarse
                              city centre
                            </span>
                          </div>
                          <span className="meta-pill">{active ? 'Active' : 'Select'}</span>
                        </button>
                      </li>
                    );
                  })}
                </ul>
              )}

              {recentLocations.length > 0 && (
                <div style={{ display: 'grid', gap: '8px', paddingTop: '8px', borderTop: '1px solid var(--color-divider)' }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                    <span className="eyebrow">RECENT ON THIS BROWSER</span>
                    <button
                      type="button"
                      className="text-action"
                      style={{ fontSize: 'var(--text-caption)' }}
                      onClick={clearRecentLocationHistory}
                    >
                      Clear recent
                    </button>
                  </div>
                  <div className="choice-grid">
                    {recentLocations.map((rec) => (
                      <button
                        key={`${rec.city}-${rec.latitude}`}
                        type="button"
                        className="choice-chip"
                        onClick={() => selectCity(rec)}
                      >
                        {rec.city}
                      </button>
                    ))}
                  </div>
                </div>
              )}
            </div>
          </section>

          {/* Manual Coordinate Fallback */}
          <section className="surface" aria-labelledby="custom-coord-heading">
            <form onSubmit={handleCustomCoordinates} style={{ display: 'grid', gap: 'var(--space-3)' }}>
              <h2 id="custom-coord-heading" style={{ fontSize: 'var(--text-h3)' }}>
                Manual coordinate lookup
              </h2>
              <p className="text-secondary" style={{ fontSize: 'var(--text-label)' }}>
                If your town or district is not in the preset list, enter approximate WGS84
                coordinates to query the regional CAMS ~45 km forecast grid directly.
              </p>

              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 'var(--space-3)' }}>
                <div className="field">
                  <label className="field-label" htmlFor="coord-lat">
                    Latitude (°N)
                  </label>
                  <input
                    id="coord-lat"
                    className="input tabular"
                    inputMode="decimal"
                    placeholder="e.g. 11.2588"
                    value={latInput}
                    onChange={(e) => setLatInput(e.target.value)}
                  />
                </div>
                <div className="field">
                  <label className="field-label" htmlFor="coord-lon">
                    Longitude (°E)
                  </label>
                  <input
                    id="coord-lon"
                    className="input tabular"
                    inputMode="decimal"
                    placeholder="e.g. 75.7804"
                    value={lonInput}
                    onChange={(e) => setLonInput(e.target.value)}
                  />
                </div>
              </div>

              <div className="field">
                <label className="field-label" htmlFor="coord-label">
                  Area label (optional)
                </label>
                <input
                  id="coord-label"
                  className="input"
                  maxLength={60}
                  placeholder="e.g. Kozhikode district"
                  value={labelInput}
                  onChange={(e) => setLabelInput(e.target.value)}
                />
              </div>

              {coordError && (
                <p className="field-error" role="alert">
                  {coordError}
                </p>
              )}

              <div>
                <button type="submit" className="btn btn--secondary">
                  Load coordinates
                </button>
              </div>
            </form>
          </section>
        </div>

        {/* Right column: Map + Active Location Detail + Adapter Status */}
        <div className="column-stack">
          <section className="surface">
            <IndiaAirshedMap
              selectedCity={city}
              pinnedPlaces={devicePlaces}
              onSelectCity={(chosen) => selectCity(chosen)}
            />
          </section>

          <section className="surface surface--subtle" aria-labelledby="selected-detail-heading">
            <div style={{ display: 'grid', gap: 'var(--space-3)' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', gap: '8px', flexWrap: 'wrap' }}>
                <div>
                  <span className="eyebrow">ACTIVE LOCATION INSPECTOR</span>
                  <h2 id="selected-detail-heading" style={{ fontSize: 'var(--text-h2)', marginTop: '4px' }}>
                    {city.city}, {city.state}
                  </h2>
                </div>
                <ProvenanceBadge summary={summary} />
              </div>

              <p className="text-secondary tabular" style={{ fontSize: 'var(--text-label)' }}>
                Coordinates: {city.latitude.toFixed(4)}°, {city.longitude.toFixed(4)}° ·{' '}
                {formatPrecisionLabel(city.precision)}
              </p>

              <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
                <button
                  type="button"
                  className="btn btn--primary btn--sm"
                  onClick={() => navigate('/')}
                >
                  <span>Open Today summary</span>
                  <Icon name="arrowRight" size={14} />
                </button>
                <button
                  type="button"
                  className="btn btn--secondary btn--sm"
                  onClick={() => addDevicePlace(city)}
                >
                  <Icon name="bookmark" size={14} />
                  <span>Pin to Saved Places</span>
                </button>
              </div>
            </div>
          </section>

          <section className="surface" aria-labelledby="nearby-observations-heading">
            <div style={{ display: 'grid', gap: 'var(--space-3)' }}>
              <div>
                <span className="eyebrow">GROUND MEASUREMENTS NEAR THIS POINT</span>
                <h2 id="nearby-observations-heading" style={{ fontSize: 'var(--text-h3)', marginTop: '4px' }}>
                  Nearby verified ground observations
                </h2>
                <p className="text-secondary" style={{ fontSize: 'var(--text-caption)', marginTop: '4px' }}>
                  Values are reported at named stations, not interpolated to this location. OpenAQ
                  concentrations are never labelled as official CPCB AQI.
                </p>
              </div>

              {!isLiveConfigured() ? (
                <p className="text-secondary" role="status">
                  Configure the AIRWISE API to request nearby verified observations.
                </p>
              ) : nearbyAirLoading ? (
                <p className="text-secondary" role="status">Loading nearby verified observations.</p>
              ) : nearbyAirError ? (
                <p className="field-error" role="alert">
                  Nearby ground observations are unavailable: {nearbyAirError}
                </p>
              ) : nearbyAir ? (
                <>
                  {nearbyAir.ground_observations.length === 0 ? (
                    <p className="text-secondary" role="status">
                      No current supported ground-station concentration was returned within the search radius.
                    </p>
                  ) : (
                    <div className="source-adapter-grid">
                      {nearbyAir.ground_observations.map((station) => (
                        <article key={station.station_id} className="adapter-card">
                          <div style={{ display: 'flex', justifyContent: 'space-between', gap: '8px', alignItems: 'start' }}>
                            <div>
                              <strong style={{ display: 'block', fontSize: 'var(--text-label)' }}>{station.name}</strong>
                              <span className="text-secondary" style={{ fontSize: 'var(--text-caption)' }}>
                                {station.provider === 'cpcb_ogd'
                                  ? 'CPCB / data.gov.in ground station'
                                  : station.is_monitor
                                    ? 'OpenAQ v3 ground monitor'
                                    : 'OpenAQ v3 low-cost ground sensor'}
                              </span>
                            </div>
                            <span className="meta-pill">{station.freshness}</span>
                          </div>
                          {station.observed_at && (
                            <span className="text-tertiary tabular" style={{ fontSize: 'var(--text-caption)' }}>
                              Reported: {formatIstTimestamp(station.observed_at)}
                            </span>
                          )}
                          {station.provider === 'cpcb_ogd' && station.reported_official_aqi != null && (
                            <strong style={{ fontSize: 'var(--text-caption)' }}>
                              Reported official CPCB AQI: {station.reported_official_aqi}
                            </strong>
                          )}
                          {station.provider === 'cpcb_ogd' && station.reported_official_aqi == null && station.computed_cpcb_aqi != null && (
                            <strong style={{ fontSize: 'var(--text-caption)' }}>
                              Computed CPCB NAQI: {station.computed_cpcb_aqi}
                            </strong>
                          )}
                          <div style={{ display: 'flex', gap: '6px', flexWrap: 'wrap' }}>
                            {station.pollutants.map((pollutant) => (
                              <span key={pollutant.pollutant} className="meta-pill">
                                {POLLUTANT_META[pollutant.pollutant].label} {formatPollutantValue(pollutant.value)} {pollutant.unit || 'unit not reported'}
                              </span>
                            ))}
                          </div>
                          <a href={station.source_url} target="_blank" rel="noopener noreferrer">
                            Open source record <span className="sr-only">for {station.name}</span>
                          </a>
                        </article>
                      ))}
                    </div>
                  )}
                  {nearbyAir.limitations.length > 0 && (
                    <ul className="text-secondary" style={{ margin: 0, paddingLeft: 'var(--space-5)', fontSize: 'var(--text-caption)' }}>
                      {nearbyAir.limitations.slice(0, 4).map((limitation) => <li key={limitation}>{limitation}</li>)}
                    </ul>
                  )}
                </>
              ) : null}
            </div>
          </section>

          <section className="surface surface--subtle" aria-labelledby="fire-context-heading">
            <div style={{ display: 'grid', gap: 'var(--space-3)' }}>
              <div>
                <span className="eyebrow">SATELLITE CONTEXT</span>
                <h2 id="fire-context-heading" style={{ fontSize: 'var(--text-h3)', marginTop: '4px' }}>
                  NASA FIRMS hotspots nearby
                </h2>
                <p className="text-secondary" style={{ fontSize: 'var(--text-caption)', marginTop: '4px' }}>
                  Thermal hotspot detections are not air-quality readings and do not establish local pollution causality.
                </p>
              </div>

              {!isLiveConfigured() ? (
                <p className="text-secondary" role="status">Configure the AIRWISE API to request optional satellite context.</p>
              ) : firesLoading ? (
                <p className="text-secondary" role="status">Loading NASA FIRMS hotspot context.</p>
              ) : firesError ? (
                <p className="text-secondary" role="status">NASA FIRMS hotspot context is unavailable: {firesError}</p>
              ) : fires ? (
                <>
                  <p className="text-secondary" style={{ fontSize: 'var(--text-label)' }}>{fires.advisory_note}</p>
                  {fires.stale && <p className="field-error">Satellite hotspot results may be stale.</p>}
                  {fires.hotspots.length === 0 ? (
                    <p className="text-secondary" role="status">No hotspot detections were returned for this small area and time window.</p>
                  ) : (
                    <ul className="source-adapter-grid" aria-label="NASA FIRMS hotspot detections" style={{ listStyle: 'none', padding: 0, margin: 0 }}>
                      {fires.hotspots.slice(0, 8).map((hotspot) => (
                        <li key={hotspot.hotspot_id} className="adapter-card">
                          <strong>{hotspot.satellite} / {hotspot.instrument}</strong>
                          <span className="text-secondary tabular" style={{ fontSize: 'var(--text-caption)' }}>
                            Detected: {formatIstTimestamp(hotspot.acquired_at)} · confidence: {hotspot.confidence}
                          </span>
                          <span className="text-tertiary tabular" style={{ fontSize: 'var(--text-caption)' }}>
                            {hotspot.latitude.toFixed(3)}, {hotspot.longitude.toFixed(3)}{hotspot.frp_mw != null ? ` · FRP ${hotspot.frp_mw} MW` : ''}
                          </span>
                        </li>
                      ))}
                    </ul>
                  )}
                  {fires.limitations.length > 0 && (
                    <ul className="text-secondary" style={{ margin: 0, paddingLeft: 'var(--space-5)', fontSize: 'var(--text-caption)' }}>
                      {fires.limitations.slice(0, 3).map((limitation) => <li key={limitation}>{limitation}</li>)}
                    </ul>
                  )}
                </>
              ) : null}
            </div>
          </section>

          {/* Source Adapter Status Transparency */}
          <section className="surface" aria-labelledby="adapters-heading">
            <div style={{ display: 'grid', gap: 'var(--space-3)' }}>
              <div>
                <span className="eyebrow">COVERAGE TRANSPARENCY</span>
                <h2 id="adapters-heading" style={{ fontSize: 'var(--text-h3)', marginTop: '4px' }}>
                  Environmental source connectors
                </h2>
                <p className="text-secondary" style={{ fontSize: 'var(--text-caption)', marginTop: '4px' }}>
                  Physical ground-station markers require verified CPCB OGD or OpenAQ v3 connector
                  credentials (Phase 2: DEP-01 &amp; DEP-02). AIRWISE never plots synthetic stations.
                </p>
              </div>

              {sources.length > 0 ? (
                <div className="source-adapter-grid">
                  {sources.map((src) => (
                    <div key={src.provider} className="adapter-card">
                      <div style={{ display: 'flex', justifyContent: 'space-between', gap: '8px' }}>
                        <strong style={{ fontSize: 'var(--text-label)' }}>{src.provider}</strong>
                        <span className="meta-pill" style={{ textTransform: 'capitalize' }}>
                          {src.status}
                        </span>
                      </div>
                      {src.note && (
                        <span className="text-secondary" style={{ fontSize: 'var(--text-caption)' }}>
                          {src.note}
                        </span>
                      )}
                      {src.last_success_at && (
                        <span className="text-tertiary tabular" style={{ fontSize: 'var(--text-caption)' }}>
                          Last success: {formatIstTimestamp(src.last_success_at)}
                        </span>
                      )}
                    </div>
                  ))}
                </div>
              ) : (
                <p className="text-secondary" style={{ fontSize: 'var(--text-label)' }}>
                  Environmental source connector status is unavailable because the AIRWISE API could not be reached.
                </p>
              )}
            </div>
          </section>
        </div>
      </div>
    </div>
  );
}
