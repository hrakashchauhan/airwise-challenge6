import { useEffect, useRef, useState } from 'react';
import * as maplibregl from 'maplibre-gl';
import type { Map as MapLibreMap, Marker } from 'maplibre-gl';
import 'maplibre-gl/dist/maplibre-gl.css';
import { isLiveConfigured } from '../api';
import type { City, DeviceSavedPlace } from '../types';

type MapStation = {
  station_id: string;
  name: string;
  latitude: number;
  longitude: number;
  provider: 'cpcb_ogd' | 'openaq_v3';
  agency: string;
  city?: string | null;
  state?: string | null;
  reported_official_aqi?: number | null;
  computed_cpcb_aqi?: number | null;
  observed_at?: string | null;
};

type MapCluster = {
  cluster_id: string;
  latitude: number;
  longitude: number;
  station_count: number;
  providers: string[];
  sample_names: string[];
};

type MapStationsPayload = {
  stations?: unknown;
  clusters?: unknown;
  stale?: boolean;
  limitations?: unknown;
};

const MAX_QUERY_SPAN_DEGREES = 34;

function isMapStation(value: unknown): value is MapStation {
  if (!value || typeof value !== 'object') return false;
  const item = value as Partial<MapStation>;
  return (
    typeof item.station_id === 'string' &&
    typeof item.name === 'string' &&
    Number.isFinite(item.latitude) &&
    Number.isFinite(item.longitude) &&
    (item.provider === 'cpcb_ogd' || item.provider === 'openaq_v3')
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
    item.station_count > 0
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

function stationPopupContent(station: MapStation): HTMLDivElement {
  const content = document.createElement('div');
  const title = document.createElement('strong');
  title.textContent = station.name;
  content.append(title);
  const source = document.createElement('div');
  source.textContent = station.provider === 'cpcb_ogd' ? 'CPCB / data.gov.in' : 'OpenAQ v3';
  content.append(source);
  if (station.reported_official_aqi != null) {
    const aqi = document.createElement('div');
    aqi.textContent = `Official AQI: ${station.reported_official_aqi}`;
    content.append(aqi);
  }
  if (station.computed_cpcb_aqi != null) {
    const aqi = document.createElement('div');
    aqi.textContent = `Computed CPCB AQI: ${station.computed_cpcb_aqi}`;
    content.append(aqi);
  }
  return content;
}

function clusterPopupContent(cluster: MapCluster): HTMLDivElement {
  const content = document.createElement('div');
  const title = document.createElement('strong');
  title.textContent = `${cluster.station_count} verified station${cluster.station_count === 1 ? '' : 's'}`;
  content.append(title);
  const source = document.createElement('div');
  source.textContent = `Sources: ${cluster.providers.join(', ') || 'not reported'}`;
  content.append(source);
  return content;
}

export function IndiaAirshedMap({
  selectedCity,
  pinnedPlaces,
  onSelectCity: _onSelectCity,
}: {
  selectedCity: City;
  pinnedPlaces: DeviceSavedPlace[];
  onSelectCity: (city: City) => void;
}) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<MapLibreMap | null>(null);
  const markersRef = useRef<Marker[]>([]);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const [stationNote, setStationNote] = useState('');

  useEffect(() => {
    if (import.meta.env.MODE === 'test') {
      setLoading(false);
      return;
    }
    if (!containerRef.current || mapRef.current) return;
    const styleUrl =
      import.meta.env.VITE_MAP_STYLE_URL?.trim() ||
      'https://tiles.openfreemap.org/styles/liberty';

    const map = new maplibregl.Map({
      container: containerRef.current,
      style: styleUrl,
      center: [selectedCity.longitude, selectedCity.latitude],
      zoom: 5,
      attributionControl: false,
    });
    map.addControl(new maplibregl.NavigationControl({ visualizePitch: true }), 'top-right');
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
      zoom: Math.max(map.getZoom(), 6),
      duration: 700,
    });
  }, [selectedCity.latitude, selectedCity.longitude]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    if (!isLiveConfigured()) {
      setLoading(false);
      setError('');
      setStationNote('Station markers require a configured AIRWISE environmental API.');
      return;
    }

    let cancelled = false;
    let controller: AbortController | null = null;
    const loadStations = async () => {
      if (cancelled) return;
      setLoading(true);
      setError('');
      setStationNote('');
      controller?.abort();
      controller = new AbortController();
      try {
        const rawBase = import.meta.env.VITE_API_BASE_URL.trim();
        const base = rawBase.replace(/\/$/, '').replace(/\/api\/v1$/, '');
        const bbox = boundedBbox(map);
        // MapLibre reports fractional zoom levels after a fly/gesture, while the
        // API deliberately accepts an integer zoom. Round and bound it here so
        // a normal pan or cluster click cannot turn into a 422 response.
        const zoom = Math.max(1, Math.min(20, Math.round(map.getZoom())));
        const response = await fetch(
          `${base}/api/v1/map/stations?bbox=${encodeURIComponent(bbox)}&zoom=${zoom}&limit=150`,
          { signal: controller.signal },
        );
        if (!response.ok) throw new Error(`Station request failed (${response.status})`);
        const payload = (await response.json()) as MapStationsPayload;
        if (cancelled) return;
        const stations = Array.isArray(payload.stations) ? payload.stations.filter(isMapStation) : [];
        const clusters = Array.isArray(payload.clusters) ? payload.clusters.filter(isMapCluster) : [];

        markersRef.current.forEach((marker) => marker.remove());
        markersRef.current = [];
        for (const station of stations) {
          const element = document.createElement('button');
          element.type = 'button';
          element.className = 'airwise-map-marker';
          element.style.cssText =
            'width:14px;height:14px;border:2px solid #fff;border-radius:50%;background:#1677a1;box-shadow:0 1px 5px rgba(0,0,0,.35);cursor:pointer';
          element.setAttribute('aria-label', station.name);

          const popup = new maplibregl.Popup({ offset: 12, closeButton: false }).setDOMContent(
            stationPopupContent(station),
          );
          const marker = new maplibregl.Marker({ element })
            .setLngLat([station.longitude, station.latitude])
            .setPopup(popup)
            .addTo(map);
          markersRef.current.push(marker);
        }

        for (const cluster of clusters) {
          const element = document.createElement('button');
          element.type = 'button';
          element.className = 'airwise-map-cluster';
          element.textContent = String(cluster.station_count);
          element.style.cssText =
            'min-width:26px;height:26px;padding:0 6px;border:2px solid #fff;border-radius:999px;background:#0d5a76;color:#fff;font-weight:700;box-shadow:0 1px 5px rgba(0,0,0,.35);cursor:pointer';
          element.setAttribute(
            'aria-label',
            `${cluster.station_count} verified station${cluster.station_count === 1 ? '' : 's'}; zoom in to inspect`,
          );
          element.addEventListener('click', () => {
            map.flyTo({ center: [cluster.longitude, cluster.latitude], zoom: Math.min(map.getZoom() + 2, 12) });
          });
          const popup = new maplibregl.Popup({ offset: 12, closeButton: false }).setDOMContent(
            clusterPopupContent(cluster),
          );
          const marker = new maplibregl.Marker({ element })
            .setLngLat([cluster.longitude, cluster.latitude])
            .setPopup(popup)
            .addTo(map);
          markersRef.current.push(marker);
        }

        const limitations = Array.isArray(payload.limitations)
          ? payload.limitations.filter((item): item is string => typeof item === 'string')
          : [];
        const noteParts: string[] = [];
        if (payload.stale) noteParts.push('Marker data may be stale; original provider timestamps are preserved.');
        if (stations.length + clusters.length === 0) {
          noteParts.push(limitations.join(' ') || 'No verified station markers were returned for this map view.');
        } else if (limitations.length > 0) {
          noteParts.push(limitations.join(' '));
        }
        setStationNote(noteParts.join(' '));
      } catch (err) {
        if (err instanceof DOMException && err.name === 'AbortError') return;
        if (!cancelled) {
          setError(err instanceof Error ? err.message : 'Could not load station markers.');
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    };

    const onLoad = () => void loadStations();
    const onMoveEnd = () => void loadStations();
    map.once('load', onLoad);
    map.on('moveend', onMoveEnd);
    if (map.loaded()) void loadStations();

    return () => {
      cancelled = true;
      controller?.abort();
      map.off('moveend', onMoveEnd);
    };
  }, [selectedCity.latitude, selectedCity.longitude]);

  const pinnedCount = pinnedPlaces.length;
  return (
    <div className="airshed-map-frame">
      <div style={{ display: 'flex', justifyContent: 'space-between', gap: '12px', alignItems: 'start' }}>
        <div>
          <h2 style={{ fontSize: 'var(--text-h3)' }}>Real station map</h2>
          <span className="text-secondary" style={{ fontSize: 'var(--text-caption)' }}>
            Ground stations from CPCB/OpenAQ. Satellite fire detections are not AQI readings.
          </span>
        </div>
        <span className="meta-pill">{pinnedCount} pinned</span>
      </div>
      <div
        ref={containerRef}
        role="region"
        aria-label={`Interactive air-quality map centered on ${selectedCity.city}`}
        style={{ height: '480px', width: '100%', borderRadius: '12px', overflow: 'hidden' }}
      />
      {loading && (
        <span className="text-secondary" role="status" style={{ fontSize: 'var(--text-caption)' }}>
          Loading real station markers…
        </span>
      )}
      {error && (
        <span role="alert" className="text-secondary" style={{ fontSize: 'var(--text-caption)' }}>
          {error}
        </span>
      )}
      {stationNote && !error && (
        <span role="status" className="text-secondary" style={{ fontSize: 'var(--text-caption)' }}>
          {stationNote}
        </span>
      )}
    </div>
  );
}
