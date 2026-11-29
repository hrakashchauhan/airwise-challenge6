import { useEffect, useRef, useState } from 'react';
import * as maplibregl from 'maplibre-gl';
import type { Map as MapLibreMap, Marker } from 'maplibre-gl';
import 'maplibre-gl/dist/maplibre-gl.css';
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

    let cancelled = false;
    const loadStations = async () => {
      setLoading(true);
      setError('');
      try {
        const rawBase =
          import.meta.env.VITE_API_BASE_URL?.trim() ||
          'http://localhost:8000/api/v1';
        const base = rawBase.replace(/\/$/, '').replace(/\/api\/v1$/, '');
        const bounds = map.getBounds();
        const bbox = [
          bounds.getWest(),
          bounds.getSouth(),
          bounds.getEast(),
          bounds.getNorth(),
        ].join(',');
        const response = await fetch(
          `${base}/api/v1/map/stations?bbox=${encodeURIComponent(bbox)}&zoom=${map.getZoom()}&limit=150`,
        );
        if (!response.ok) throw new Error(`Station request failed (${response.status})`);
        const payload = (await response.json()) as {
          stations?: MapStation[];
        };
        if (cancelled) return;

        markersRef.current.forEach((marker) => marker.remove());
        markersRef.current = [];
        for (const station of payload.stations || []) {
          const element = document.createElement('button');
          element.type = 'button';
          element.className = 'airwise-map-marker';
          element.style.cssText =
            'width:14px;height:14px;border:2px solid #fff;border-radius:50%;background:#1677a1;box-shadow:0 1px 5px rgba(0,0,0,.35);cursor:pointer';
          element.setAttribute('aria-label', station.name);

          const popup = new maplibregl.Popup({ offset: 12, closeButton: false }).setHTML(
            `<strong>${station.name}</strong><br/>${station.provider === 'cpcb_ogd' ? 'CPCB / data.gov.in' : 'OpenAQ v3'}${station.reported_official_aqi != null ? `<br/>Official AQI: ${station.reported_official_aqi}` : ''}${station.computed_cpcb_aqi != null ? `<br/>Computed CPCB AQI: ${station.computed_cpcb_aqi}` : ''}`,
          );
          const marker = new maplibregl.Marker({ element })
            .setLngLat([station.longitude, station.latitude])
            .setPopup(popup)
            .addTo(map);
          markersRef.current.push(marker);
        }
      } catch (err) {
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
    </div>
  );
}
