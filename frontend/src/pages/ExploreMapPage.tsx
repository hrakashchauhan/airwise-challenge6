import { useDeferredValue, useEffect, useRef, useState, type FormEvent } from 'react';
import { useTheme } from '../app/ThemeContext';
import { api, isLiveConfigured } from '../api';
import { useAir } from '../app/AirContext';
import { useRouter } from '../app/router';
import { ProvenanceBadge } from '../components/AirDataComponents';
import { Icon } from '../components/Icon';
import { IndiaAirshedMap } from '../components/IndiaAirshedMap';
import { SourceHealthPanel } from '../components/SourceHealthPanel';
import { formatIstTimestamp, formatPollutantValue, POLLUTANT_META } from '../domain/airQuality';
import { formatPrecisionLabel, searchSupportedCities } from '../domain/locations';
import { validateCoordinatesInput } from '../domain/validation';
import type {
  CoverageAreaResponse,
  CurrentAirQualityResponse,
  FireHotspotsResponse,
  PlaceSearchItem,
} from '../types';

export function ExploreMapPage() {
  const { t } = useTheme();
  const { navigate } = useRouter();
  const {
    city,
    dataRefreshRevision,
    summary,
    sources,
    sourceNote,
    recentLocations,
    devicePlaces,
    locationStatus,
    locationMessage,
    selectCity,
    requestBrowserLocation,
    clearRecentLocationHistory,
    addDevicePlace,
  } = useAir();

  const [query, setQuery] = useState('');
  const [showAllPresets, setShowAllPresets] = useState(false);
  const deferredQuery = useDeferredValue(query);
  const matches = searchSupportedCities(deferredQuery);
  const visibleMatches = matches.length > 4 && !showAllPresets ? matches.slice(0, 4) : matches;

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
  const [coverage, setCoverage] = useState<CoverageAreaResponse | null>(null);
  const [coverageLoading, setCoverageLoading] = useState(false);
  const [coverageError, setCoverageError] = useState('');
  const [placeSearchResults, setPlaceSearchResults] = useState<PlaceSearchItem[]>([]);
  const [placeSearchAttribution, setPlaceSearchAttribution] = useState('');
  const [placeSearchLoading, setPlaceSearchLoading] = useState(false);
  const [placeSearchError, setPlaceSearchError] = useState('');
  const [reverseNotice, setReverseNotice] = useState('');
  const searchControllerRef = useRef<AbortController | null>(null);
  const reverseLookupKeyRef = useRef('');

  useEffect(() => {
    if (!isLiveConfigured()) {
      setNearbyAir(null);
      setNearbyAirLoading(false);
      setNearbyAirError('');
      setFires(null);
      setFiresLoading(false);
      setFiresError('');
      setCoverage(null);
      setCoverageLoading(false);
      setCoverageError('');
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
          setNearbyAirError(error instanceof Error ? error.message : t.errorNoStationsNearby);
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
          setFiresError(error instanceof Error ? error.message : 'Satellite fire data unavailable.');
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) setFiresLoading(false);
      });

    setCoverageLoading(true);
    setCoverageError('');
    void api
      .coverage(city.latitude, city.longitude, controller.signal)
      .then((response) => {
        if (!controller.signal.aborted) setCoverage(response);
      })
      .catch((error: unknown) => {
        if (!controller.signal.aborted) {
          setCoverage(null);
          setCoverageError(error instanceof Error ? error.message : 'Coverage info unavailable.');
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) setCoverageLoading(false);
      });

    return () => controller.abort();
  }, [city.latitude, city.longitude, dataRefreshRevision]);

  useEffect(() => () => searchControllerRef.current?.abort(), []);

  useEffect(() => {
    const isBrowserPoint = city.precision === 'browser_approximate';
    const isUnlabelledCoordinate = city.precision === 'custom_coordinates' && city.city.startsWith('Point ');
    if (!isBrowserPoint && !isUnlabelledCoordinate) return;

    const lookupKey = `${city.latitude.toFixed(4)},${city.longitude.toFixed(4)}`;
    if (reverseLookupKeyRef.current === lookupKey || !isLiveConfigured()) return;
    reverseLookupKeyRef.current = lookupKey;
    const controller = new AbortController();
    setReverseNotice('Finding place name for these coordinates…');
    void api.reversePlace(city.latitude, city.longitude, controller.signal)
      .then((response) => {
        if (controller.signal.aborted) return;
        const found = response.results[0];
        if (!found) {
          setReverseNotice('No place name found; coordinates stay as-is.');
          return;
        }
        const name = found.short_name.trim() || found.display_name.split(',')[0].trim();
        const state = found.admin_area || found.country_code?.toUpperCase() || city.state;
        setReverseNotice(`${response.attribution} · place label only; coordinates unchanged.`);
        if (name && (city.city === 'Approximate location' || city.city.startsWith('Point '))) {
          selectCity({ ...city, city: name.slice(0, 80), state });
        }
      })
      .catch((error: unknown) => {
        if (!controller.signal.aborted) {
          setReverseNotice(`Place name unavailable: ${error instanceof Error ? error.message : 'geocoder failed'}`);
        }
      });
    return () => controller.abort();
  }, [city.city, city.latitude, city.longitude, city.precision, city.state, selectCity]);

  const handlePlaceSearch = async (event: FormEvent) => {
    event.preventDefault();
    const cleaned = query.trim();
    if (cleaned.length < 2) {
      setPlaceSearchResults([]);
      setPlaceSearchError('Enter at least 2 characters to search.');
      return;
    }
    searchControllerRef.current?.abort();
    const controller = new AbortController();
    searchControllerRef.current = controller;
    setPlaceSearchLoading(true);
    setPlaceSearchError('');
    setPlaceSearchResults([]);
    setPlaceSearchAttribution('');
    try {
      const response = await api.searchPlaces(cleaned, controller.signal);
      if (controller.signal.aborted) return;
      setPlaceSearchResults(response.results.filter((item) =>
        Number.isFinite(item.latitude) && item.latitude >= -90 && item.latitude <= 90 &&
        Number.isFinite(item.longitude) && item.longitude >= -180 && item.longitude <= 180,
      ));
      setPlaceSearchAttribution(response.attribution);
      if (response.results.length === 0) setPlaceSearchError('No places matched. Try a city preset or coordinates below.');
    } catch (error) {
      if (!controller.signal.aborted) {
        setPlaceSearchError(error instanceof Error ? error.message : t.errorNetwork);
      }
    } finally {
      if (!controller.signal.aborted) setPlaceSearchLoading(false);
    }
  };

  const chooseGeocodedPlace = (place: PlaceSearchItem) => {
    const latitude = Math.round(place.latitude * 10_000) / 10_000;
    const longitude = Math.round(place.longitude * 10_000) / 10_000;
    selectCity({
      city: (place.short_name.trim() || place.display_name.split(',')[0].trim()).slice(0, 80),
      state: place.admin_area || place.country_code?.toUpperCase() || 'Geocoded place',
      latitude,
      longitude,
      precision: 'geocoded_place',
    });
    setPlaceSearchResults([]);
    setPlaceSearchAttribution(place.attribution);
    setReverseNotice(`${place.attribution} · coordinates rounded to 4 decimals.`);
    setQuery(place.short_name);
  };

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

  // Simplified station display
  const getStationType = (station: any) => {
    if (station.provider === 'cpcb_ogd') return 'Government station (CPCB)';
    return station.is_monitor ? 'Monitoring station (OpenAQ)' : 'Sensor (OpenAQ)';
  };

  return (
    <div className="page-stack">
      <div className="section-header" style={{ marginBottom: 0 }}>
        <div className="section-header-copy">
          <span className="eyebrow">FIND A PLACE</span>
          <h1>Explore places & map</h1>
          <p>
            Search for a city, pick from presets, or enter coordinates to see air quality.
          </p>
        </div>
        <button type="button" className="btn btn--secondary" onClick={requestBrowserLocation}>
          <Icon name="pin" size={16} />
          <span>{t.todayUseLocation}</span>
        </button>
      </div>
      {locationMessage && (
        <div
          className={`status-banner ${locationStatus === 'success' ? 'status-banner--success' : 'status-banner--warning'}`}
          role="status"
        >
          <div className="status-banner-main">
            <Icon name={locationStatus === 'success' ? 'check' : 'pin'} size={18} />
            <span>{locationMessage}</span>
          </div>
        </div>
      )}

      <div className="explore-grid">
        {/* Left column: Search, Recent, Coordinates */}
        <div className="column-stack">
          <section className="surface" aria-labelledby="city-search-heading">
            <div style={{ display: 'grid', gap: 'var(--space-4)' }}>
              <div style={{ display: 'grid', gap: '4px' }}>
                <h2 id="city-search-heading" style={{ fontSize: 'var(--text-h3)' }}>
                  Search for a place
                </h2>
                <span className="text-secondary" style={{ fontSize: 'var(--text-caption)' }}>
                  Type a city or state name. Presets filter as you type.
                </span>
              </div>

              <form className="location-search-form" onSubmit={(event) => void handlePlaceSearch(event)}>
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
                      aria-describedby="place-search-help"
                      value={query}
                      onChange={(e) => {
                        setQuery(e.target.value);
                        setShowAllPresets(false);
                        searchControllerRef.current?.abort();
                        setPlaceSearchLoading(false);
                        setPlaceSearchResults([]);
                        setPlaceSearchAttribution('');
                        setPlaceSearchError('');
                      }}
                      onKeyDown={(e) => {
                        if (e.key === 'Escape' && query) {
                          e.preventDefault();
                          setQuery('');
                          searchControllerRef.current?.abort();
                          setPlaceSearchLoading(false);
                          setPlaceSearchResults([]);
                          setPlaceSearchAttribution('');
                          setPlaceSearchError('');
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
                        onClick={() => {
                          setQuery('');
                          searchControllerRef.current?.abort();
                          setPlaceSearchLoading(false);
                          setPlaceSearchResults([]);
                          setPlaceSearchAttribution('');
                          setPlaceSearchError('');
                        }}
                      >
                        <Icon name="close" size={14} />
                      </button>
                    )}
                  </div>
                </div>

                <button
                  type="submit"
                  className="btn btn--primary"
                  disabled={placeSearchLoading || query.trim().length < 2}
                >
                  <Icon name="search" size={15} />
                  {placeSearchLoading ? t.loading : 'Search'}
                </button>
                <span id="place-search-help" className="text-tertiary location-search-help">
                  Uses OpenStreetMap. Local presets filter instantly.
                </span>
              </form>

              {matches.length === 0 ? (
                <div
                  className="surface surface--sunken"
                  style={{ padding: 'var(--space-4)', display: 'grid', gap: '8px' }}
                  role="status"
                >
                  <strong style={{ fontSize: 'var(--text-body-sm)' }}>
                    No preset matched “{query.trim()}”
                  </strong>
                  <span className="text-secondary" style={{ fontSize: 'var(--text-label)' }}>
                    AIRWISE doesn't make up city names. Try coordinates below or clear the search.
                  </span>
                  <div>
                    <button
                      type="button"
                      className="btn btn--sm btn--secondary"
                      onClick={() => {
                        setQuery('');
                        setShowAllPresets(true);
                      }}
                    >
                      Show all presets
                    </button>
                  </div>
                </div>
              ) : (
                <ul className="city-result-list" aria-label="Matching supported cities">
                  {visibleMatches.map((item) => {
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
                              {item.latitude.toFixed(2)}°N, {item.longitude.toFixed(2)}°E · City centre
                            </span>
                          </div>
                          <span className="meta-pill">{active ? 'Current' : 'Select'}</span>
                        </button>
                      </li>
                    );
                  })}
                </ul>
              )}

              {matches.length > 4 && (
                <button
                  type="button"
                  className="text-action explore-preset-toggle"
                  onClick={() => setShowAllPresets((visible) => !visible)}
                  aria-expanded={showAllPresets}
                >
                  {showAllPresets ? 'Show fewer' : `Show all ${matches.length} presets`}
                </button>
              )}

              {(placeSearchLoading || placeSearchError || placeSearchResults.length > 0 || reverseNotice) && (
                <section className="geocoder-results" aria-live="polite" aria-labelledby="geocoder-results-heading">
                  <div className="geocoder-results-heading">
                    <div>
                      <span className="eyebrow">SEARCH RESULTS</span>
                      <h3 id="geocoder-results-heading">Place search</h3>
                    </div>
                    {placeSearchAttribution && <span className="geocoder-attribution">{placeSearchAttribution}</span>}
                  </div>
                  {placeSearchLoading && <p role="status" className="text-secondary">{t.loading}</p>}
                  {placeSearchError && <p role="status" className="text-secondary">{placeSearchError}</p>}
                  {placeSearchResults.length > 0 && (
                    <ul className="geocoder-result-list">
                      {placeSearchResults.map((place, index) => (
                        <li key={`${place.latitude}-${place.longitude}-${index}`}>
                          <button type="button" className="geocoder-result" onClick={() => chooseGeocodedPlace(place)}>
                            <span>
                              <strong>{place.short_name}</strong>
                              <small>{place.admin_area || place.display_name}</small>
                            </span>
                            <span className="tabular">{place.latitude.toFixed(3)}°, {place.longitude.toFixed(3)}°</span>
                          </button>
                        </li>
                      ))}
                    </ul>
                  )}
                  {reverseNotice && <p role="status" className="text-tertiary">{reverseNotice}</p>}
                </section>
              )}

              {recentLocations.length > 0 && (
                <details className="explore-secondary-tools">
                  <summary>Recent locations <span>Saved on this browser</span></summary>
                  <div style={{ display: 'grid', gap: '8px', paddingTop: '8px', borderTop: '1px solid var(--color-divider)' }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                      <span className="eyebrow">RECENT</span>
                      <button
                        type="button"
                        className="text-action"
                        style={{ fontSize: 'var(--text-caption)' }}
                        onClick={clearRecentLocationHistory}
                      >
                        Clear all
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
                </details>
              )}
            </div>
          </section>

          {/* Manual Coordinates - collapsible */}
          <details className="explore-secondary-tools">
            <summary>Enter coordinates manually <span>Decimal degrees</span></summary>
            <section className="surface" aria-labelledby="custom-coord-heading">
              <form onSubmit={handleCustomCoordinates} style={{ display: 'grid', gap: 'var(--space-3)' }}>
                <h2 id="custom-coord-heading" style={{ fontSize: 'var(--text-h3)' }}>
                  Manual coordinates
                </h2>
                <p className="text-secondary" style={{ fontSize: 'var(--text-label)' }}>
                  Not in the preset list? Enter latitude/longitude to check air quality.
                </p>

                <div className="manual-coordinates-grid">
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
                    Label (optional)
                  </label>
                  <input
                    id="coord-label"
                    className="input"
                    maxLength={60}
                    placeholder="e.g. My neighborhood"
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
                    Check air quality
                  </button>
                </div>
              </form>
            </section>
          </details>
        </div>

        {/* Right column: Map + Details */}
        <div className="column-stack">
          <section className="surface">
            <IndiaAirshedMap
              selectedCity={city}
              pinnedPlaces={devicePlaces}
              onSelectCity={(chosen) => selectCity(chosen)}
              refreshKey={dataRefreshRevision}
            />
          </section>

          <section className="surface surface--subtle" aria-labelledby="selected-detail-heading">
            <div style={{ display: 'grid', gap: 'var(--space-3)' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', gap: '8px', flexWrap: 'wrap' }}>
                <div>
                  <span className="eyebrow">SELECTED PLACE</span>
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
                  <span>View Today</span>
                  <Icon name="arrowRight" size={14} />
                </button>
                <button
                  type="button"
                  className="btn btn--secondary btn--sm"
                  onClick={() => addDevicePlace(city)}
                >
                  <Icon name="bookmark" size={14} />
                  <span>{t.todayPinPlace}</span>
                </button>
              </div>
            </div>
          </section>

          <section className="surface" aria-labelledby="nearby-observations-heading">
            <div style={{ display: 'grid', gap: 'var(--space-3)' }}>
              <div>
                <span className="eyebrow">NEARBY STATIONS</span>
                <h2 id="nearby-observations-heading" style={{ fontSize: 'var(--text-h3)', marginTop: '4px' }}>
                  Monitoring stations near this point
                </h2>
                <p className="text-secondary" style={{ fontSize: 'var(--text-caption)', marginTop: '4px' }}>
                  Readings are at the station location, not interpolated. Not official CPCB AQI.
                </p>
              </div>

              {!isLiveConfigured() ? (
                <p className="text-secondary" role="status">
                  {t.errorApiNotConfigured}
                </p>
              ) : nearbyAirLoading ? (
                <p className="text-secondary" role="status">{t.loading}</p>
              ) : nearbyAirError ? (
                <p className="field-error" role="alert">
                  {t.errorNoStationsNearby}: {nearbyAirError}
                </p>
              ) : nearbyAir ? (
                <>
                  {nearbyAir.ground_observations.some((station) =>
                    station.freshness.toLowerCase() === 'stale',
                  ) && (
                    <p className="field-error" role="status">
                      Some station data is outdated. Check timestamps before relying on it.
                    </p>
                  )}
                  {nearbyAir.ground_observations.length === 0 ? (
                    <p className="text-secondary" role="status">
                      {t.errorNoStationsNearby}
                    </p>
                  ) : (
                    <div className="source-adapter-grid">
                      {nearbyAir.ground_observations.map((station) => (
                        <article key={station.station_id} className="adapter-card">
                          <div style={{ display: 'flex', justifyContent: 'space-between', gap: '8px', alignItems: 'start' }}>
                            <div>
                              <strong style={{ display: 'block', fontSize: 'var(--text-label)' }}>{station.name}</strong>
                              <span className="text-secondary" style={{ fontSize: 'var(--text-caption)' }}>
                                {getStationType(station)}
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
                              Official CPCB AQI: {station.reported_official_aqi}
                            </strong>
                          )}
                          {station.provider === 'cpcb_ogd' && station.reported_official_aqi == null && station.computed_cpcb_aqi != null && (
                            <strong style={{ fontSize: 'var(--text-caption)' }}>
                              Computed AQI: {station.computed_cpcb_aqi}
                            </strong>
                          )}
                          <div style={{ display: 'flex', gap: '6px', flexWrap: 'wrap' }}>
                            {station.pollutants.map((pollutant) => (
                              <span key={pollutant.pollutant} className="meta-pill">
                                {POLLUTANT_META[pollutant.pollutant].label} {formatPollutantValue(pollutant.value)} {pollutant.unit || '—'}
                              </span>
                            ))}
                          </div>
                          <a href={station.source_url} target="_blank" rel="noopener noreferrer">
                            View source <span className="sr-only">for {station.name}</span>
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
                <span className="eyebrow">FIRE HOTSPOTS</span>
                <h2 id="fire-context-heading" style={{ fontSize: 'var(--text-h3)', marginTop: '4px' }}>
                  Fire hotspots nearby
                </h2>
                <p className="text-secondary" style={{ fontSize: 'var(--text-caption)', marginTop: '4px' }}>
                  Heat detections, not air-quality readings. Don't imply local pollution cause.
                </p>
              </div>

              {!isLiveConfigured() ? (
                <p className="text-secondary" role="status">{t.errorApiNotConfigured}</p>
              ) : firesLoading ? (
                <p className="text-secondary" role="status">{t.loading}</p>
              ) : firesError ? (
                <p className="text-secondary" role="status">Fire data unavailable: {firesError}</p>
              ) : fires ? (
                <>
                  <p className="text-secondary" style={{ fontSize: 'var(--text-label)' }}>{fires.advisory_note}</p>
                  {fires.stale && <p className="field-error">Fire data may be outdated.</p>}
                  {fires.hotspots.length === 0 ? (
                    <p className="text-secondary" role="status">No fire detections in this area and time window.</p>
                  ) : (
                    <ul className="source-adapter-grid" aria-label="Fire hotspot detections" style={{ listStyle: 'none', padding: 0, margin: 0 }}>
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

          <SourceHealthPanel
            sources={sources}
            apiAvailable={isLiveConfigured() && Boolean(sourceNote) && sourceNote !== 'Source status is unavailable.'}
            coverage={coverage}
            coverageLoading={coverageLoading}
            coverageError={coverageError}
            nearbyAir={nearbyAir}
            locationLabel={`${city.city}, ${city.state}`}
          />
        </div>
      </div>
    </div>
  );
}
