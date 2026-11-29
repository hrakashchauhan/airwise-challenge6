import { describe, expect, it } from 'vitest';
import {
  classifyConcentrationBand,
  describeRecordType,
  evaluateFreshness,
  formatAveragingPeriod,
  formatIstShortTime,
  formatIstTimestamp,
  formatPollutantValue,
  isComparableUgM3,
  selectPrimaryPollutant,
} from '../airQuality';
import { resolveEvidenceList } from '../evidence';
import type { AirSummary } from '../../types';

function makeSummary(overrides: Partial<AirSummary> = {}): AirSummary {
  return {
    location: { latitude: 28.6139, longitude: 77.209, display_name: 'Delhi' },
    record_type: 'forecast',
    source: {
      provider: 'open_meteo_cams',
      source_name: 'Open-Meteo Air Quality API (CAMS Global)',
      data_kind: 'model_forecast',
      model_name: 'CAMS Global',
      grid_resolution_km: 45,
      time_step_hours: 3,
    },
    retrieved_at: '2026-11-29T12:00:00Z',
    valid_time: '2026-11-29T12:00:00Z',
    pollutants: [
      { pollutant: 'pm2_5', value: 72.4, unit: 'μg/m³', averaging_period: '1h_model_step' },
      { pollutant: 'pm10', value: null, unit: 'μg/m³', averaging_period: '1h_model_step' },
    ],
    quality_status: 'valid',
    limitations: ['Modelled forecast (~45 km grid), not CPCB AQI.'],
    ...overrides,
  };
}

describe('airQuality domain rules & provenance guardrails', () => {
  it('never formats null or NaN as numeric zero (DATA-04)', () => {
    expect(formatPollutantValue(null)).toBe('Not reported');
    expect(formatPollutantValue(undefined)).toBe('Not reported');
    expect(formatPollutantValue(Number.NaN)).toBe('Not reported');
    expect(formatPollutantValue(0)).toBe('0');
    expect(formatPollutantValue(84.24)).toBe('84.2');
  });

  it('selects PM2.5 first when valid, falling back to PM10 when PM2.5 is null', () => {
    const withPm25 = selectPrimaryPollutant([
      { pollutant: 'pm10', value: 110, unit: 'μg/m³', averaging_period: '1h' },
      { pollutant: 'pm2_5', value: 42, unit: 'μg/m³', averaging_period: '1h' },
    ]);
    expect(withPm25?.pollutant).toBe('pm2_5');

    const withNullPm25 = selectPrimaryPollutant([
      { pollutant: 'pm2_5', value: null, unit: 'μg/m³', averaging_period: '1h' },
      { pollutant: 'pm10', value: 110, unit: 'μg/m³', averaging_period: '1h' },
    ]);
    expect(withNullPm25?.pollutant).toBe('pm10');
  });

  it('classifies concentration planning bands without inventing AQI numbers', () => {
    expect(classifyConcentrationBand(makeSummary({ record_type: 'demo', pollutants: [] })).band).toBe(
      'unknown',
    );
    expect(
      classifyConcentrationBand(
        makeSummary({
          pollutants: [{ pollutant: 'pm2_5', value: 18, unit: 'μg/m³', averaging_period: '1h' }],
        }),
      ).band,
    ).toBe('lower');
    expect(
      classifyConcentrationBand(
        makeSummary({
          pollutants: [{ pollutant: 'pm2_5', value: 45, unit: 'μg/m³', averaging_period: '1h' }],
        }),
      ).band,
    ).toBe('elevated');
    expect(
      classifyConcentrationBand(
        makeSummary({
          pollutants: [{ pollutant: 'pm2_5', value: 75, unit: 'μg/m³', averaging_period: '1h' }],
        }),
      ).band,
    ).toBe('high');
    expect(
      classifyConcentrationBand(
        makeSummary({
          pollutants: [{ pollutant: 'pm2_5', value: 120, unit: 'μg/m³', averaging_period: '1h' }],
        }),
      ).band,
    ).toBe('very_high');
    // Incompatible units are excluded rather than misclassified
    expect(
      classifyConcentrationBand(
        makeSummary({
          pollutants: [{ pollutant: 'pm2_5', value: 120, unit: 'ppm', averaging_period: '1h' }],
        }),
      ).band,
    ).toBe('unknown');
  });

  it('distinguishes fresh, delayed, stale, and demo freshness states (DATA-03)', () => {
    const baseMs = Date.parse('2026-11-29T13:00:00Z');
    expect(evaluateFreshness(makeSummary(), baseMs).state).toBe('fresh');
    expect(
      evaluateFreshness(makeSummary({ valid_time: '2026-11-29T08:00:00Z' }), baseMs).state,
    ).toBe('delayed');
    expect(
      evaluateFreshness(makeSummary({ valid_time: '2026-11-29T04:00:00Z' }), baseMs).state,
    ).toBe('stale');
    expect(evaluateFreshness(makeSummary({ quality_status: 'stale' }), baseMs).state).toBe('stale');
  });

  it('keeps observation, forecast, stale, and demo record badges distinct (DATA-01, DATA-02)', () => {
    expect(describeRecordType(makeSummary({ record_type: 'observation' })).badgeText).toBe(
      'STATION OBSERVATION',
    );
    expect(describeRecordType(makeSummary({ record_type: 'forecast' })).badgeText).toBe(
      'MODEL FORECAST',
    );
    expect(describeRecordType(makeSummary({ quality_status: 'stale' })).badgeText).toBe(
      'STALE DATA',
    );
    expect(describeRecordType(makeSummary({ record_type: 'demo' })).badgeText).toBe(
      'DEMO — NOT LIVE DATA',
    );
  });

  it('formats UTC timestamps in IST and resolves curated evidence citations', () => {
    expect(formatIstTimestamp('2026-11-29T12:00:00Z')).toContain('IST');
    expect(formatIstTimestamp('not-a-date')).toBe('Time unavailable');

    const citations = resolveEvidenceList(['E003', 'E003', 'UNKNOWN_ID', 'E011']);
    expect(citations.map((c) => c.id)).toEqual(['E003', 'E011']);
    expect(citations[0].publisher).toContain('WHO');
  });

  it('validates comparable μg/m³ units, averaging windows, unavailable/future freshness, and model_estimate badge', () => {
    expect(isComparableUgM3('μg/m³')).toBe(true);
    expect(isComparableUgM3('ug/m3')).toBe(true);
    expect(isComparableUgM3('ppm')).toBe(false);
    expect(isComparableUgM3(null)).toBe(false);

    expect(formatAveragingPeriod('1h_model_step')).toBe('1-hour model step');
    expect(formatAveragingPeriod('24h')).toBe('24-hour average');
    expect(formatAveragingPeriod(null)).toBe('Interval not specified');

    const baseMs = Date.parse('2026-11-29T12:00:00Z');
    expect(
      evaluateFreshness(makeSummary({ valid_time: '2026-11-29T18:00:00Z' }), baseMs).label,
    ).toBe('Upcoming forecast step');
    expect(
      evaluateFreshness(makeSummary({ quality_status: 'unavailable' }), baseMs).state,
    ).toBe('unavailable');
    expect(describeRecordType(makeSummary({ record_type: 'model_estimate' })).badgeText).toBe(
      'MODEL ESTIMATE',
    );
    expect(describeRecordType(makeSummary({ quality_status: 'unavailable' })).badgeText).toBe(
      'DATA UNAVAILABLE',
    );
    expect(formatIstShortTime('2026-11-29T12:00:00Z')).not.toBe('—');
    expect(formatIstShortTime(null)).toBe('—');
  });
});
