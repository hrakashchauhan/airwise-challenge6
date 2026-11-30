import cityDataset from '../cities.json';
import type { City, DeviceSavedPlace } from '../types';

export const SUPPORTED_CITIES: City[] = (cityDataset as { records: City[] }).records;

const RECENT_LOCATIONS_KEY = 'airwise-recent-locations';
const DEVICE_PLACES_KEY = 'airwise-device-places';
const SELECTED_CITY_KEY = 'airwise-selected-city';
const WELCOME_DISMISSED_KEY = 'airwise-welcome-dismissed';

export function searchSupportedCities(query: string): City[] {
  const cleaned = query.trim().toLowerCase();
  if (!cleaned) return SUPPORTED_CITIES;

  const prefixMatches: City[] = [];
  const substringMatches: City[] = [];

  for (const item of SUPPORTED_CITIES) {
    const cityLower = item.city.toLowerCase();
    const stateLower = item.state.toLowerCase();
    const combined = `${cityLower}, ${stateLower}`;

    if (cityLower.startsWith(cleaned) || stateLower.startsWith(cleaned) || combined.startsWith(cleaned)) {
      prefixMatches.push(item);
    } else if (cityLower.includes(cleaned) || stateLower.includes(cleaned) || combined.includes(cleaned)) {
      substringMatches.push(item);
    }
  }

  return [...prefixMatches, ...substringMatches];
}

export function formatPrecisionLabel(precision: string): string {
  switch (precision) {
    case 'approximate_city_centre':
      return 'Approximate city-centre point (~45 km CAMS grid)';
    case 'browser_approximate':
      return 'Approximate browser coarse coordinates';
    case 'custom_coordinates':
      return 'Custom WGS84 coordinates (~45 km CAMS grid)';
    case 'geocoded_place':
      return 'Geocoded place point';
    default:
      return precision.replaceAll('_', ' ');
  }
}

function isValidCityShape(value: unknown): value is City {
  if (!value || typeof value !== 'object') return false;
  const candidate = value as Record<string, unknown>;
  return (
    typeof candidate.city === 'string' &&
    candidate.city.length > 0 &&
    typeof candidate.state === 'string' &&
    typeof candidate.latitude === 'number' &&
    Number.isFinite(candidate.latitude) &&
    candidate.latitude >= -90 &&
    candidate.latitude <= 90 &&
    typeof candidate.longitude === 'number' &&
    Number.isFinite(candidate.longitude) &&
    candidate.longitude >= -180 &&
    candidate.longitude <= 180 &&
    typeof candidate.precision === 'string'
  );
}

export function readStoredSelectedCity(): City | null {
  try {
    const raw = localStorage.getItem(SELECTED_CITY_KEY);
    if (!raw) return null;
    const parsed: unknown = JSON.parse(raw);
    if (!isValidCityShape(parsed)) return null;
    if (parsed.precision === 'browser_approximate') {
      localStorage.removeItem(SELECTED_CITY_KEY);
      return null;
    }
    return parsed;
  } catch {
    return null;
  }
}

export function writeStoredSelectedCity(city: City): void {
  try {
    localStorage.setItem(SELECTED_CITY_KEY, JSON.stringify(city));
  } catch {
    // Ignore storage quota failures
  }
}

export function readRecentLocations(): City[] {
  try {
    const raw = localStorage.getItem(RECENT_LOCATIONS_KEY);
    if (!raw) return [];
    const parsed: unknown = JSON.parse(raw);
    if (!Array.isArray(parsed)) return [];
    const locations = parsed
      .filter(isValidCityShape)
      .filter((city) => city.precision !== 'browser_approximate')
      .slice(0, 6);
    if (locations.length !== parsed.length) {
      localStorage.setItem(RECENT_LOCATIONS_KEY, JSON.stringify(locations));
    }
    return locations;
  } catch {
    return [];
  }
}

export function pushRecentLocation(city: City): City[] {
  const existing = readRecentLocations().filter(
    (item) =>
      !(
        item.city.toLowerCase() === city.city.toLowerCase() &&
        Math.abs(item.latitude - city.latitude) < 0.01 &&
        Math.abs(item.longitude - city.longitude) < 0.01
      ),
  );
  const next = [city, ...existing].slice(0, 6);
  try {
    localStorage.setItem(RECENT_LOCATIONS_KEY, JSON.stringify(next));
  } catch {
    // Ignore storage quota failures
  }
  return next;
}

export function clearRecentLocations(): void {
  try {
    localStorage.removeItem(RECENT_LOCATIONS_KEY);
  } catch {
    // Ignore
  }
}

export function readDeviceSavedPlaces(): DeviceSavedPlace[] {
  try {
    const raw = localStorage.getItem(DEVICE_PLACES_KEY);
    if (!raw) return [];
    const parsed: unknown = JSON.parse(raw);
    if (!Array.isArray(parsed)) return [];
    return parsed
      .filter((item): item is DeviceSavedPlace => {
        if (!item || typeof item !== 'object') return false;
        const rec = item as Record<string, unknown>;
        return (
          typeof rec.id === 'string' &&
          typeof rec.label === 'string' &&
          isValidCityShape(rec)
        );
      })
      .slice(0, 20);
  } catch {
    return [];
  }
}

export function writeDeviceSavedPlaces(places: DeviceSavedPlace[]): void {
  try {
    localStorage.setItem(DEVICE_PLACES_KEY, JSON.stringify(places.slice(0, 20)));
  } catch {
    // Ignore
  }
}

export function isWelcomeDismissed(): boolean {
  try {
    return localStorage.getItem(WELCOME_DISMISSED_KEY) === 'true';
  } catch {
    return false;
  }
}

export function markWelcomeDismissed(): void {
  try {
    localStorage.setItem(WELCOME_DISMISSED_KEY, 'true');
  } catch {
    // Ignore
  }
}

/**
 * Projects Indian WGS84 coordinates (approx. lat 6.5..37.5 N, lon 68..97.5 E)
 * onto a normalized 400x440 SVG canvas for the India Airshed Reference Map.
 */
export function projectIndiaPoint(latitude: number, longitude: number): {
  x: number;
  y: number;
  inBounds: boolean;
} {
  const minLon = 67.5;
  const maxLon = 98.0;
  const minLat = 6.5;
  const maxLat = 37.5;

  const inBounds =
    latitude >= minLat && latitude <= maxLat && longitude >= minLon && longitude <= maxLon;

  const clampedLon = Math.min(maxLon, Math.max(minLon, longitude));
  const clampedLat = Math.min(maxLat, Math.max(minLat, latitude));

  const padX = 36;
  const padY = 28;
  const width = 400 - padX * 2;
  const height = 440 - padY * 2;

  const x = padX + ((clampedLon - minLon) / (maxLon - minLon)) * width;
  const y = padY + ((maxLat - clampedLat) / (maxLat - minLat)) * height;

  return { x: Math.round(x * 10) / 10, y: Math.round(y * 10) / 10, inBounds };
}
