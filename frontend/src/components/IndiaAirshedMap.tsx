import { useEffect, useRef, useState } from 'react';
import * as maplibregl from 'maplibre-gl';
import mapLibreWorkerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url';
import type { Map as MapLibreMap, Marker } from 'maplibre-gl';
import 'maplibre-gl/dist/maplibre-gl.css';
import { useTheme } from '../app/ThemeContext';
import { api, isLiveConfigured } from '../api';
import { formatIstTimestamp, formatPollutantValue, POLLUTANT_META } from '../domain/airQuality';
import { Icon } from './Icon';
import type { City, DeviceSavedPlace, MapCluster, MapStationItem, PollutantCode } from '../types';

type ProviderFilter = 'all' | MapStationItem['provider'];
type PollutantFilter = 'all' | PollutantCode;
const MAX_QUERY_SPAN_DEGREES = 34;

// Vite must bundle MapLibre's standalone worker explicitly; auto-detection from the
// minified module URL breaks the production map and raises a worker load error.
maplibregl.setWorkerUrl(mapLibreWorkerUrl);

function isMapStation(value: unknown): value is MapStationItem {
  if (!value || typeof value !== 'object') return false;
  const item = value as Partial<MapStationItem>;
  return (
    typeof item.station_id === 'string' &&
    typeof item.name === 'string' &&
    Number.isFinite(item.latitude) &&
    Number.isFinite(item.longitude) &&
    (item.provider === 'cpcb_ogd' || item.provider === 'openaq_v3') &&
    Array.isArray(item.pollutants)
  );
}

function isMapCluster(value: unknown): value is MapCluster {
  if (!value || typeof value !== 'object') return false;
  const item = value as Partial<MapCluster>;
  return (
    typeof item.cluster_id === 'string' &&
    Number.isFinite(item.latitude) &&
    Number.isFinite(item.longitude) &&
    typeof item.station_count === 'number' &&
    item.station_count > 0 &&
    Array.isArray(item.providers)
  );
}

function boundedBbox(map: MapLibreMap): string {
  const bounds = map.getBounds();
  const center = bounds.getCenter();
  let west = bounds.getWest();
  let east = bounds.getEast();
  let south = bounds.getSouth();
  let north = bounds.getNorth();
  const halfSpan = MAX_QUERY_SPAN_DEGREES / 2;

  if (east - west > MAX_QUERY_SPAN_DEGREES) {
    west = Math.max(-180, center.lng - halfSpan);
    east = Math.min(180, center.lng + halfSpan);
  }
  if (north - south > MAX_QUERY_SPAN_DEGREES) {
    south = Math.max(-90, center.lat - halfSpan);
    north = Math.min(90, center.lat + halfSpan);
  }
  return [west, south, east, north].map((value) => value.toFixed(4)).join(',');
}

function stationPopupContent(station: MapStationItem): HTMLDivElement {
  const content = document.createElement('div');
  content.className = 'map-popup-content';
  const title = document.createElement('strong');
  title.textContent = station.name;
  content.append(title);

  const source = document.createElement('div');
  source.textContent = `${station.agency} · ${station.provider === 'cpcb_ogd' ? 'CPCB / data.gov.in' : 'OpenAQ v3'}`;
  content.append(source);

  if (station.observed_at) {
    const timestamp = document.createElement('div');
    timestamp.textContent = `Reported ${formatIstTimestamp(station.observed_at)} · ${station.freshness}`;
    content.append(timestamp);
  } else {
    const freshness = document.createElement('div');
    freshness.textContent = `Freshness: ${station.freshness}`;
    content.append(freshness);
  }

  if (station.reported_official_aqi != null) {
    const aqi = document.createElement('div');
    aqi.textContent = `Reported official CPCB AQI: ${station.reported_official_aqi}`;
    content.append(aqi);
  } else if (station.computed_cpcb_aqi != null) {
    const aqi = document.createElement('div');
    aqi.textContent = `Computed CPCB NAQI: ${station.computed_cpcb_aqi}`;
    content.append(aqi);
  }

  if (station.pollutants.length > 0) {
    const readings = document.createElement('ul');
    readings.className = 'map-popup-readings';
    for (const pollutant of station.pollutants) {
      const row = document.createElement('li');
      const label = POLLUTANT_META[pollutant.pollutant]?.label || pollutant.pollutant.toUpperCase();
      const timestamp = pollutant.observed_at || pollutant.valid_time;
      row.textContent = `${label}: ${formatPollutantValue(pollutant.value)} ${pollutant.unit || 'unit not reported'}${pollutant.averaging_period ? ` · ${pollutant.averaging_period}` : ''}${timestamp ? ` · ${formatIstTimestamp(timestamp)}` : ''}`;
      readings.append(row);
    }
    content.append(readings);
  } else {
    const noReadings = document.createElement('div');
    noReadings.textContent = 'No pollutant values were reported for this station record.';
    content.append(noReadings);
  }

  try {
    const url = new URL(station.source_url);
    if (url.protocol === 'https:' || url.protocol === 'http:') {
      const link = document.createElement('a');
      link.href = url.toString();
      link.target = '_blank';
      link.rel = 'noopener noreferrer';
      link.textContent = 'Open source record';
      content.append(link);
    }
  } catch {
    // A malformed provider link is omitted while the station values remain attributed by text.
  }
  return content;
}

function clusterPopupContent(cluster: MapCluster): HTMLDivElement {
  const content = document.createElement('div');
  content.className = 'map-popup-content';
  const title = document.createElement('strong');
  title.textContent = `${cluster.station_count} verified station${cluster.station_count === 1 ? '' : 's'}`;
  content.append(title);
  const providers = document.createElement('div');
  providers.textContent = `Sources: ${cluster.providers.join(', ') || 'not reported'}`;
  content.append(providers);
  if (cluster.sample_names.length > 0) {
    const samples = document.createElement('div');
    samples.textContent = `Examples: ${cluster.sample_names.join(', ')}`;
    content.append(samples);
  }
  return content;
}

export function IndiaAirshedMap({
  selectedCity,
  pinnedPlaces,
  onSelectCity,
  compact = false,
  refreshKey = 0,
}: {
  selectedCity: City;
  pinnedPlaces: DeviceSavedPlace[];
  onSelectCity: (city: City) => void;
  compact?: boolean;
  refreshKey?: number;
}) {
  const { t } = useTheme();
  // t is used in JSX for aria-labels and button text
  void t;
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<MapLibreMap | null>(null);
  const markersRef = useRef<Marker[]>([]);
  const requestSequenceRef = useRef(0);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const [stationNote, setStationNote] = useState('');
  const [providerFilter, setProviderFilter] = useState<ProviderFilter>('all');
  const [pollutantFilter, setPollutantFilter] = useState<PollutantFilter>('all');
  const [showTouchControls, setShowTouchControls] = useState(false);

  // Detect touch device
  useEffect(() => {
    const hasTouch = 'ontouchstart' in window || navigator.maxTouchPoints > 0;
    setShowTouchControls(hasTouch);
  }, []);

  useEffect(() => {
    if (import.meta.env.MODE === 'test') {
      setLoading(false);
      return;
    }
    if (!containerRef.current || mapRef.current) return;
    const styleUrl =
      import.meta.env.VITE_MAP_STYLE_URL?.trim() || 'https://tiles.openfreemap.org/styles/liberty';

    const map = new maplibregl.Map({
      container: containerRef.current,
      style: styleUrl,
      center: [selectedCity.longitude, selectedCity.latitude],
      zoom: compact ? 5.5 : 5,
      attributionControl: false,
      touchPitch: false,
      touchZoomRotate: true,
      dragPan: true,
      dragRotate: false,
      boxZoom: false,
    });
    map.addControl(new maplibregl.NavigationControl({ showZoom: true, showCompass: !compact }), 'top-right');
    map.addControl(
      new maplibregl.AttributionControl({
        customAttribution:
          import.meta.env.VITE_MAP_ATTRIBUTION ||
          'OpenFreeMap, OpenMapTiles, OpenStreetMap contributors',
      }),
      'bottom-right',
    );
    mapRef.current = map;

    return () => {
      requestSequenceRef.current += 1;
      markersRef.current.forEach((marker) => marker.remove());
      markersRef.current = [];
      map.remove();
      mapRef.current = null;
    };
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    map.flyTo({
      center: [selectedCity.longitude, selectedCity.latitude],
      zoom: Math.max(map.getZoom(), compact ? 6 : 6),
      duration: 700,
    });
  }, [selectedCity.latitude, selectedCity.longitude, compact]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    if (!isLiveConfigured()) {
      setLoading(false);
      setError('');
      setStationNote('Station markers require a configured AIRWISE environmental API.');
      return;
    }

    let disposed = false;
    let controller: AbortController | null = null;
    let latestRequest = 0;
    const loadStations = async () => {
      if (disposed) return;
      controller?.abort();
      controller = new AbortController();
      const requestId = ++requestSequenceRef.current;
      latestRequest = requestId;
      setLoading(true);
      setError('');
      setStationNote('');
      markersRef.current.forEach((marker) => marker.remove());
      markersRef.current = [];

      try {
        // MapLibre reports fractional zoom after gestures; the API contract accepts integers.
        const zoom = Math.max(1, Math.min(20, Math.round(map.getZoom())));
        const payload = await api.mapStations({
          bbox: boundedBbox(map),
          zoom,
          provider: providerFilter === 'all' ? undefined : providerFilter,
          pollutant: pollutantFilter === 'all' ? undefined : pollutantFilter,
          limit: 150,
          signal: controller.signal,
        });
        if (disposed || requestId !== requestSequenceRef.current) return;

        const stations = Array.isArray(payload.stations) ? payload.stations.filter(isMapStation) : [];
        const clusters = Array.isArray(payload.clusters) ? payload.clusters.filter(isMapCluster) : [];
        for (const station of stations) {
          const element = document.createElement('button');
          element.type = 'button';
          element.className = `airwise-map-marker airwise-map-marker--${station.provider}`;
          const readingSummary = station.dominant_pollutant
            ? `${station.dominant_pollutant} reading at ${station.name}`
            : `Verified station ${station.name}`;
          element.setAttribute('aria-label', `${readingSummary}; ${station.freshness}`);
          element.title = station.name;

          const popup = new maplibregl.Popup({ offset: 13, closeButton: true, maxWidth: '320px' }).setDOMContent(
            stationPopupContent(station),
          );
          markersRef.current.push(
            new maplibregl.Marker({ element })
              .setLngLat([station.longitude, station.latitude])
              .setPopup(popup)
              .addTo(map),
          );
        }

        for (const cluster of clusters) {
          const element = document.createElement('button');
          element.type = 'button';
          element.className = 'airwise-map-cluster';
          element.textContent = String(cluster.station_count);
          element.setAttribute(
            'aria-label',
            `${cluster.station_count} verified station${cluster.station_count === 1 ? '' : 's'}; zoom in to inspect`,
          );
          element.addEventListener('click', () => {
            map.flyTo({ center: [cluster.longitude, cluster.latitude], zoom: Math.min(map.getZoom() + 2, 12) });
          });
          const popup = new maplibregl.Popup({ offset: 14, closeButton: true, maxWidth: '280px' }).setDOMContent(
            clusterPopupContent(cluster),
          );
          markersRef.current.push(
            new maplibregl.Marker({ element })
              .setLngLat([cluster.longitude, cluster.latitude])
              .setPopup(popup)
              .addTo(map),
          );
        }

        const limitations = Array.isArray(payload.limitations)
          ? payload.limitations.filter((item): item is string => typeof item === 'string')
          : [];
        const noteParts: string[] = [];
        if (payload.stale) noteParts.push('Station catalog response is stale; provider timestamps remain unchanged.');
        if (stations.length + clusters.length === 0) {
          noteParts.push(
            limitations.join(' ') || 'No verified station markers were returned for this map view.',
          );
        } else if (limitations.length > 0) {
          noteParts.push(limitations.join(' '));
        }
        setStationNote(noteParts.join(' '));
      } catch (err) {
        if (err instanceof DOMException && err.name === 'AbortError') return;
        if (!disposed && requestId === requestSequenceRef.current) {
          setError(err instanceof Error ? err.message : 'Could not load station markers.');
        }
      } finally {
        if (!disposed && latestRequest === requestSequenceRef.current) setLoading(false);
      }
    };

    const onLoad = () => void loadStations();
    const onMoveEnd = () => void loadStations();
    map.once('load', onLoad);
    map.on('moveend', onMoveEnd);
    if (map.loaded()) void loadStations();

    return () => {
      disposed = true;
      requestSequenceRef.current += 1;
      controller?.abort();
      map.off('load', onLoad);
      map.off('moveend', onMoveEnd);
    };
  }, [selectedCity.latitude, selectedCity.longitude, providerFilter, pollutantFilter, refreshKey]);

  const useCurrentMapCenter = () => {
    const center = mapRef.current?.getCenter();
    if (!center || !Number.isFinite(center.lat) || !Number.isFinite(center.lng)) return;
    onSelectCity({
      city: `Point ${center.lat.toFixed(2)}°, ${center.lng.toFixed(2)}°`,
      state: 'Map center',
      latitude: Math.round(center.lat * 10_000) / 10_000,
      longitude: Math.round(center.lng * 10_000) / 10_000,
      precision: 'custom_coordinates',
    });
  };

  return (
    <div className={`airshed-map-frame ${compact ? 'airshed-map-frame--compact' : ''}`}>
      <div className="map-heading-row">
        <div>
          <span className="eyebrow">GROUND OBSERVATIONS</span>
          <h2>{compact ? 'Stations around this location' : 'Live station map'}</h2>
          <span className="text-secondary map-subtitle">
            Verified CPCB and OpenAQ stations only. Model forecasts and satellite detections use separate views.
          </span>
        </div>
        {!compact && <span className="meta-pill">{pinnedPlaces.length} saved</span>}
      </div>

      <div className="map-toolbar" aria-label="Station map filters">
        <label className="map-filter-control">
          <span>Source</span>
          <select
            value={providerFilter}
            onChange={(event) => setProviderFilter(event.target.value as ProviderFilter)}
            aria-label="Filter stations by source"
          >
            <option value="all">All sources</option>
            <option value="cpcb_ogd">Government (CPCB)</option>
            <option value="openaq_v3">OpenAQ sensors</option>
          </select>
        </label>
        <label className="map-filter-control">
          <span>Pollutant</span>
          <select
            value={pollutantFilter}
            onChange={(event) => setPollutantFilter(event.target.value as PollutantFilter)}
            aria-label="Filter stations by pollutant"
          >
            <option value="all">Any pollutant</option>
            <option value="pm2_5">PM2.5</option>
            <option value="pm10">PM10</option>
            <option value="no2">NO₂</option>
            <option value="o3">O₃</option>
            <option value="so2">SO₂</option>
            <option value="co">CO</option>
          </select>
        </label>
        {!compact && (
          <button type="button" className="btn btn--sm btn--secondary" onClick={useCurrentMapCenter}>
            Use map center
          </button>
        )}
      </div>

      <div
        ref={containerRef}
        role="region"
        aria-label={`Air quality map centered on ${selectedCity.city}`}
        className={`map-viewport ${compact ? 'map-viewport--compact' : ''}`}
      />

      {/* Touch-friendly zoom controls for mobile */}
      {showTouchControls && !compact && (
        <div className="map-touch-controls" aria-label="Map zoom controls">
          <button
            type="button"
            className="map-touch-btn"
            onClick={() => mapRef.current?.zoomIn()}
            aria-label="Zoom in"
          >
            <Icon name="plus" size={20} />
          </button>
          <button
            type="button"
            className="map-touch-btn"
            onClick={() => mapRef.current?.zoomOut()}
            aria-label="Zoom out"
          >
            <Icon name="minus" size={20} />
          </button>
          <button
            type="button"
            className="map-touch-btn"
            onClick={() => {
              const map = mapRef.current;
              if (map) {
                map.flyTo({
                  center: [selectedCity.longitude, selectedCity.latitude],
                  zoom: 5.5,
                  duration: 500,
                });
              }
            }}
            aria-label="Recenter map"
          >
            <Icon name="target" size={20} />
          </button>
        </div>
      )}

      <div className="map-live-feedback">
        {loading && (
          <span className="text-secondary" role="status">
            Loading stations…
          </span>
        )}
        {!loading && error && (
          <span role="alert" className="field-error">
            Could not load stations: {error}
          </span>
        )}
        {!error && stationNote && (
          <span role="status" className="text-secondary">
            {stationNote}
          </span>
        )}
      </div>
    </div>
  );
}
