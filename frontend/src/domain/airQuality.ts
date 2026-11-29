import type {
  AirSummary,
  ConcentrationBand,
  FreshnessState,
  Pollutant,
  PollutantCode,
} from '../types';

export const POLLUTANT_META: Record<
  PollutantCode,
  { label: string; shortName: string; description: string }
> = {
  pm2_5: {
    label: 'PM2.5',
    shortName: 'Fine particles',
    description: 'Fine inhalable particles (≤ 2.5 µm) from combustion, traffic, cooking smoke, and regional haze.',
  },
  pm10: {
    label: 'PM10',
    shortName: 'Coarse particles',
    description: 'Inhalable particles (≤ 10 µm) including road dust, construction dust, and smoke.',
  },
  no2: {
    label: 'NO₂',
    shortName: 'Nitrogen dioxide',
    description: 'Combustion gas primarily associated with road traffic, generators, and fuel burning.',
  },
  o3: {
    label: 'O₃',
    shortName: 'Ground-level ozone',
    description: 'Secondary gas formed in sunlight from precursor emissions; often peaks around midday/afternoon.',
  },
  so2: {
    label: 'SO₂',
    shortName: 'Sulphur dioxide',
    description: 'Combustion gas linked to coal, heavy fuels, and industrial sources.',
  },
  co: {
    label: 'CO',
    shortName: 'Carbon monoxide',
    description: 'Incomplete-combustion gas relevant near traffic corridors and enclosed household fuel burning.',
  },
};

const ALLOWED_UG_M3 = new Set(['μg/m³', 'ug/m3', 'µg/m³', 'ug/m^3', 'mcg/m3']);

export function isComparableUgM3(unit: string | null | undefined): boolean {
  if (!unit) return false;
  return ALLOWED_UG_M3.has(unit.trim().toLowerCase().replace(/\s+/g, ''));
}

export function formatPollutantValue(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return 'Not reported';
  }
  return value.toLocaleString('en-IN', {
    minimumFractionDigits: value < 10 && !Number.isInteger(value) ? 1 : 0,
    maximumFractionDigits: 1,
  });
}

export function formatAveragingPeriod(period: string | null | undefined): string {
  if (!period) return 'Interval not specified';
  if (period === '1h_model_step') return '1-hour model step';
  if (period === '3h_model_step') return '3-hour model step';
  if (period === '1h') return '1-hour average';
  if (period === '8h') return '8-hour average';
  if (period === '24h') return '24-hour average';
  return period.replaceAll('_', ' ');
}

export function selectPrimaryPollutant(pollutants: Pollutant[]): Pollutant | null {
  if (!pollutants || pollutants.length === 0) return null;
  const pm25 = pollutants.find((p) => p.pollutant === 'pm2_5' && p.value !== null && Number.isFinite(p.value));
  if (pm25) return pm25;
  const pm10 = pollutants.find((p) => p.pollutant === 'pm10' && p.value !== null && Number.isFinite(p.value));
  if (pm10) return pm10;
  return pollutants.find((p) => p.value !== null && Number.isFinite(p.value)) ?? null;
}

/**
 * Mirrors backend `classify_concentration_tier` in `recommendation_engine.py`.
 * Explicitly does NOT calculate official Indian CPCB National AQI (which requires 24h/8h station sub-indices).
 */
export function classifyConcentrationBand(summary: AirSummary): {
  band: ConcentrationBand;
  label: string;
  summaryLine: string;
  basis: string;
} {
  if (summary.record_type === 'demo' || summary.quality_status === 'demo') {
    return {
      band: 'unknown',
      label: 'Demo mode — no live reading',
      summaryLine: 'Illustrative demo state only. Connect live data to inspect modelled or station readings.',
      basis: 'DEMO — NOT LIVE DATA',
    };
  }
  if (summary.quality_status === 'unavailable' || summary.pollutants.length === 0) {
    return {
      band: 'unknown',
      label: 'No current reading',
      summaryLine: 'No verified pollutant concentrations were returned for this location.',
      basis: 'Missing upstream values',
    };
  }

  let rank = 0;
  const basisParts: string[] = [];

  const getUgVal = (code: PollutantCode): number | null => {
    const item = summary.pollutants.find((p) => p.pollutant === code);
    if (!item || item.value === null || !Number.isFinite(item.value)) return null;
    if (item.unit && !isComparableUgM3(item.unit)) return null;
    return item.value;
  };

  const pm25 = getUgVal('pm2_5');
  const pm10 = getUgVal('pm10');
  const no2 = getUgVal('no2');
  const o3 = getUgVal('o3');
  const so2 = getUgVal('so2');

  if (pm25 !== null) {
    basisParts.push(`PM2.5 ${formatPollutantValue(pm25)} μg/m³`);
    if (pm25 >= 90) rank = Math.max(rank, 4);
    else if (pm25 >= 60) rank = Math.max(rank, 3);
    else if (pm25 >= 30) rank = Math.max(rank, 2);
    else rank = Math.max(rank, 1);
  }
  if (pm10 !== null) {
    basisParts.push(`PM10 ${formatPollutantValue(pm10)} μg/m³`);
    if (pm10 >= 250) rank = Math.max(rank, 4);
    else if (pm10 >= 100) rank = Math.max(rank, 3);
    else if (pm10 >= 50) rank = Math.max(rank, 2);
    else rank = Math.max(rank, 1);
  }
  if (no2 !== null && (rank < 2 || pm25 === null)) {
    if (no2 >= 80) {
      basisParts.push(`NO₂ ${formatPollutantValue(no2)} μg/m³`);
      rank = Math.max(rank, 2);
    } else if (basisParts.length === 0) {
      basisParts.push(`NO₂ ${formatPollutantValue(no2)} μg/m³`);
      rank = Math.max(rank, 1);
    }
  }
  if (o3 !== null && (rank < 2 || pm25 === null)) {
    if (o3 >= 100) {
      basisParts.push(`O₃ ${formatPollutantValue(o3)} μg/m³`);
      rank = Math.max(rank, 2);
    } else if (basisParts.length === 0) {
      basisParts.push(`O₃ ${formatPollutantValue(o3)} μg/m³`);
      rank = Math.max(rank, 1);
    }
  }
  if (so2 !== null && basisParts.length === 0) {
    basisParts.push(`SO₂ ${formatPollutantValue(so2)} μg/m³`);
    rank = Math.max(rank, so2 >= 80 ? 2 : 1);
  }

  const basis = basisParts.join(' · ') || 'Available concentrations';

  switch (rank) {
    case 1:
      return {
        band: 'lower',
        label: 'Lower ambient concentration',
        summaryLine: 'Ambient particle concentrations are in a lower range; routine indoor smoke control still matters.',
        basis,
      };
    case 2:
      return {
        band: 'elevated',
        label: 'Moderate–elevated concentration',
        summaryLine: 'Noticeable particle load. Consider timing strenuous outdoor effort away from traffic peaks.',
        basis,
      };
    case 3:
      return {
        band: 'high',
        label: 'High particle concentration',
        summaryLine: 'Elevated ambient haze. Pace prolonged outdoor exertion and manage indoor smoke carefully.',
        basis,
      };
    case 4:
      return {
        band: 'very_high',
        label: 'Very high particle concentration',
        summaryLine: 'Heavy ambient particle load. Prioritise practical exposure reduction, breaks, and clean indoor air.',
        basis,
      };
    default:
      return {
        band: 'unknown',
        label: 'Concentration band unavailable',
        summaryLine: 'Insufficient comparable μg/m³ pollutant values to classify exposure band.',
        basis,
      };
  }
}

export function evaluateFreshness(summary: AirSummary, nowMs: number = Date.now()): {
  state: FreshnessState;
  label: string;
  ageText: string;
} {
  if (summary.record_type === 'demo' || summary.quality_status === 'demo') {
    return { state: 'demo', label: 'Demo fixture', ageText: 'Synthetic illustration' };
  }
  if (summary.quality_status === 'unavailable') {
    return { state: 'unavailable', label: 'Unavailable', ageText: 'No valid timestamp' };
  }
  if (summary.quality_status === 'stale') {
    return { state: 'stale', label: 'Stale reading', ageText: formatRelativeAge(summary.valid_time || summary.retrieved_at, nowMs) };
  }

  const refIso = summary.valid_time || summary.retrieved_at;
  const parsed = refIso ? Date.parse(refIso) : Number.NaN;
  if (Number.isNaN(parsed)) {
    return { state: 'unavailable', label: 'Timestamp unknown', ageText: 'Time unavailable' };
  }

  const diffMinutes = Math.round((nowMs - parsed) / 60_000);
  // Forecast valid_time can be slightly in the future (e.g., top of upcoming hour)
  if (diffMinutes < -180) {
    return { state: 'fresh', label: 'Upcoming forecast step', ageText: formatIstTimestamp(refIso) };
  }
  if (diffMinutes <= 180) {
    return { state: 'fresh', label: 'Current cadence', ageText: formatRelativeAge(refIso, nowMs) };
  }
  if (diffMinutes <= 360) {
    return { state: 'delayed', label: 'Delayed update', ageText: formatRelativeAge(refIso, nowMs) };
  }
  return { state: 'stale', label: 'Stale (>6h old)', ageText: formatRelativeAge(refIso, nowMs) };
}

export function formatRelativeAge(iso: string | null | undefined, nowMs: number = Date.now()): string {
  if (!iso) return 'Time unavailable';
  const ts = Date.parse(iso);
  if (Number.isNaN(ts)) return 'Time unavailable';
  const diffMin = Math.round((nowMs - ts) / 60_000);
  if (Math.abs(diffMin) <= 2) return 'Just now';
  if (diffMin < 0) {
    const aheadMin = Math.abs(diffMin);
    return aheadMin < 60 ? `Valid in ${aheadMin}m` : `Valid in ${Math.round(aheadMin / 60)}h`;
  }
  if (diffMin < 60) return `${diffMin}m ago`;
  const hours = Math.floor(diffMin / 60);
  if (hours < 48) return `${hours}h ago`;
  return `${Math.floor(hours / 24)}d ago`;
}

export function formatIstTimestamp(iso: string | null | undefined): string {
  if (!iso) return 'Time unavailable';
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return 'Time unavailable';
  return `${new Intl.DateTimeFormat('en-IN', {
    dateStyle: 'medium',
    timeStyle: 'short',
    timeZone: 'Asia/Kolkata',
  }).format(date)} IST`;
}

export function formatIstShortTime(iso: string | null | undefined): string {
  if (!iso) return '—';
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return '—';
  return new Intl.DateTimeFormat('en-IN', {
    weekday: 'short',
    hour: '2-digit',
    minute: '2-digit',
    hour12: true,
    timeZone: 'Asia/Kolkata',
  }).format(date);
}

export function describeRecordType(summary: AirSummary): {
  badgeText: string;
  tone: 'observation' | 'forecast' | 'model_estimate' | 'stale' | 'demo' | 'unavailable';
  subtitle: string;
} {
  if (summary.record_type === 'demo' || summary.quality_status === 'demo') {
    return {
      badgeText: 'DEMO — NOT LIVE DATA',
      tone: 'demo',
      subtitle: 'Illustrative demo state · No live environmental measurements',
    };
  }
  if (summary.quality_status === 'stale') {
    return {
      badgeText: 'STALE DATA',
      tone: 'stale',
      subtitle: 'Last cached record · Too old to treat as current conditions',
    };
  }
  if (summary.quality_status === 'unavailable') {
    return {
      badgeText: 'DATA UNAVAILABLE',
      tone: 'unavailable',
      subtitle: 'No verified measurement or model output available',
    };
  }
  if (summary.record_type === 'observation') {
    return {
      badgeText: 'STATION OBSERVATION',
      tone: 'observation',
      subtitle: 'Source-reported monitoring station measurement',
    };
  }
  if (summary.record_type === 'model_estimate') {
    return {
      badgeText: 'MODEL ESTIMATE',
      tone: 'model_estimate',
      subtitle: 'Regional atmospheric model estimate · Not a physical station reading',
    };
  }
  return {
    badgeText: 'MODEL FORECAST',
    tone: 'forecast',
    subtitle: 'Regional atmospheric model forecast · Not a CPCB station observation',
  };
}
