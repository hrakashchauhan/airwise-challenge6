import { useEffect, useState } from 'react';
import { api, isLiveConfigured } from '../api';
import type { CurrentAirQualityResponse } from '../types';

export function useNearbyAir(
  latitude: number,
  longitude: number,
  enabled = isLiveConfigured(),
  refreshRevision = 0,
) {
  const [data, setData] = useState<CurrentAirQualityResponse | null>(null);
  const [loading, setLoading] = useState(enabled);
  const [error, setError] = useState('');
  const [retrievedAt, setRetrievedAt] = useState<string | null>(null);

  useEffect(() => {
    if (!enabled) {
      setData(null);
      setLoading(false);
      setError('');
      setRetrievedAt(null);
      return;
    }

    const controller = new AbortController();
    let current = true;
    setData(null);
    setLoading(true);
    setError('');
    setRetrievedAt(null);

    void api.currentAir(latitude, longitude, controller.signal)
      .then((response) => {
        if (current) {
          setData(response);
          setRetrievedAt(new Date().toISOString());
        }
      })
      .catch((reason: unknown) => {
        if (current && !(reason instanceof DOMException && reason.name === 'AbortError')) {
          setData(null);
          setRetrievedAt(null);
          setError(reason instanceof Error ? reason.message : 'Nearby station readings could not be loaded.');
        }
      })
      .finally(() => {
        if (current) setLoading(false);
      });

    return () => {
      current = false;
      controller.abort();
    };
  }, [latitude, longitude, enabled, refreshRevision]);

  return { data, loading, error, retrievedAt };
}
