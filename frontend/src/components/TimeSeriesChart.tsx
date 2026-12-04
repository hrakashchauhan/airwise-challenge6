import { useEffect, useMemo, useState } from 'react';
import {
  formatIstShortTime,
  formatIstTimestamp,
  formatPollutantValue,
  POLLUTANT_META,
} from '../domain/airQuality';
import type { ForecastPoint, PollutantCode } from '../types';
import { SegmentedControl } from './Primitives';

type SeriesDatum = {
  validTime: string;
  shortLabel: string;
  value: number | null;
  unit: string;
  averagingPeriod: string | null;
};

export function TimeSeriesChart({
  title,
  subtitle,
  sourceAttribution,
  points,
  pollutant,
  defaultView = 'chart',
}: {
  title: string;
  subtitle: string;
  sourceAttribution: string;
  points: ForecastPoint[];
  pollutant: PollutantCode;
  defaultView?: 'chart' | 'table';
}) {
  const [viewMode, setViewMode] = useState<'chart' | 'table'>(defaultView);
  const [activeIndex, setActiveIndex] = useState<number | null>(null);

  useEffect(() => {
    setActiveIndex(null);
  }, [pollutant, points]);

  const meta = POLLUTANT_META[pollutant];

  const series = useMemo<SeriesDatum[]>(() => {
    return points.map((pt) => {
      const match = pt.pollutants.find((p) => p.pollutant === pollutant);
      const val =
        match && match.value !== null && Number.isFinite(match.value) ? match.value : null;
      return {
        validTime: pt.valid_time,
        shortLabel: formatIstShortTime(pt.valid_time),
        value: val,
        unit: match?.unit || 'μg/m³',
        averagingPeriod: match?.averaging_period ?? null,
      };
    });
  }, [points, pollutant]);

  const stats = useMemo(() => {
    const valid = series.filter((d): d is SeriesDatum & { value: number } => d.value !== null);
    const missingCount = series.length - valid.length;
    if (valid.length === 0) {
      return { min: 0, max: 100, hasValid: false, missingCount, unit: 'μg/m³' };
    }
    const vals = valid.map((v) => v.value);
    const rawMin = Math.min(...vals);
    const rawMax = Math.max(...vals);
    const pad = Math.max(5, (rawMax - rawMin) * 0.15);
    return {
      min: Math.max(0, Math.floor(rawMin - pad)),
      max: Math.ceil(rawMax + pad),
      hasValid: true,
      missingCount,
      unit: valid[0].unit,
    };
  }, [series]);

  // Build SVG segments that break cleanly at null values (never interpolating missing intervals)
  const geometry = useMemo(() => {
    const width = 680;
    const height = 200;
    const padLeft = 44;
    const padRight = 18;
    const padTop = 16;
    const padBottom = 30;
    const plotW = width - padLeft - padRight;
    const plotH = height - padTop - padBottom;
    const denom = Math.max(1, series.length - 1);
    const range = Math.max(1, stats.max - stats.min);

    const coords = series.map((d, idx) => {
      const x = padLeft + (idx / denom) * plotW;
      const y =
        d.value === null
          ? null
          : padTop + plotH - ((d.value - stats.min) / range) * plotH;
      return { ...d, idx, x, y };
    });

    const segments: { x: number; y: number }[][] = [];
    let current: { x: number; y: number }[] = [];
    for (const pt of coords) {
      if (pt.y === null) {
        if (current.length > 0) {
          segments.push(current);
          current = [];
        }
      } else {
        current.push({ x: pt.x, y: pt.y });
      }
    }
    if (current.length > 0) {
      segments.push(current);
    }

    const linePaths = segments
      .filter((seg) => seg.length >= 2)
      .map(
        (seg) =>
          seg
            .map((p, i) => `${i === 0 ? 'M' : 'L'}${p.x.toFixed(1)},${p.y.toFixed(1)}`)
            .join(' '),
      );

    const areaPaths = segments
      .filter((seg) => seg.length >= 2)
      .map((seg) => {
        const first = seg[0];
        const last = seg[seg.length - 1];
        const top = seg
          .map((p, i) => `${i === 0 ? 'M' : 'L'}${p.x.toFixed(1)},${p.y.toFixed(1)}`)
          .join(' ');
        const baselineY = (padTop + plotH).toFixed(1);
        return `${top} L${last.x.toFixed(1)},${baselineY} L${first.x.toFixed(1)},${baselineY} Z`;
      });

    return { width, height, padLeft, padRight, padTop, plotW, plotH, coords, linePaths, areaPaths };
  }, [series, stats.max, stats.min]);

  const activeDatum =
    activeIndex !== null && geometry.coords[activeIndex]
      ? geometry.coords[activeIndex]
      : geometry.coords.find((c) => c.value !== null) ?? null;

  if (series.length === 0) {
    return (
      <div className="surface surface--subtle">
        <strong style={{ display: 'block', fontSize: 'var(--text-body-sm)' }}>{title}</strong>
        <p className="text-secondary" style={{ fontSize: 'var(--text-label)', marginTop: '4px' }}>
          No forecast or time-series intervals are currently available for this location.
        </p>
      </div>
    );
  }

  return (
    <div className="chart-box">
      <div className="chart-header">
        <div style={{ display: 'grid', gap: '4px' }}>
          <h3 style={{ fontSize: 'var(--text-h3)' }}>
            {title} · {meta.label} ({stats.unit})
          </h3>
          <span className="text-secondary" style={{ fontSize: 'var(--text-caption)' }}>
            {subtitle}
            {stats.missingCount > 0
              ? ` · ${stats.missingCount} missing ${stats.missingCount === 1 ? 'interval' : 'intervals'} shown as gaps (never zero)`
              : ''}
          </span>
        </div>

        <SegmentedControl
          label={`${meta.label} display format`}
          value={viewMode}
          options={[
            { value: 'chart', label: 'Chart' },
            { value: 'table', label: 'Table' },
          ]}
          onChange={setViewMode}
        />
      </div>

      {viewMode === 'chart' && stats.hasValid ? (
        <>
          <div className="chart-tooltip-bar" aria-live="polite">
            {activeDatum ? (
              <>
                <span>
                  <strong>{formatIstTimestamp(activeDatum.validTime)}</strong>
                </span>
                <span className="tabular">
                  {meta.label}:{' '}
                  <strong>
                    {activeDatum.value === null
                      ? 'Missing (not reported)'
                      : `${formatPollutantValue(activeDatum.value)} ${activeDatum.unit}`}
                  </strong>
                </span>
              </>
            ) : (
              <span>Select or focus a point on the timeline to inspect its exact timestamp and unit.</span>
            )}
          </div>

          <div className="chart-canvas-wrap">
            <svg
              className="chart-svg"
              viewBox={`0 0 ${geometry.width} ${geometry.height}`}
              role="group"
              aria-label={`${title} for ${meta.label} in ${stats.unit}. Use the Table toggle for full row-by-row values.`}
            >
              {/* Horizontal reference gridlines */}
              {[0, 0.5, 1].map((frac) => {
                const y = geometry.padTop + geometry.plotH * (1 - frac);
                const val = Math.round(stats.min + (stats.max - stats.min) * frac);
                return (
                  <g key={frac}>
                    <line
                      x1={geometry.padLeft}
                      x2={geometry.width - geometry.padRight}
                      y1={y}
                      y2={y}
                      stroke="var(--color-chart-grid)"
                      strokeDasharray={frac === 0 ? undefined : '4 4'}
                    />
                    <text
                      x={geometry.padLeft - 8}
                      y={y + 4}
                      textAnchor="end"
                      fontSize="11"
                      fill="var(--color-text-tertiary)"
                    >
                      {val}
                    </text>
                  </g>
                );
              })}

              {/* Area fills */}
              {geometry.areaPaths.map((d, idx) => (
                <path key={`area-${idx}`} d={d} fill="var(--color-chart-area)" />
              ))}

              {/* Line paths (broken at missing-data gaps) */}
              {geometry.linePaths.map((d, idx) => (
                <path
                  key={`line-${idx}`}
                  d={d}
                  fill="none"
                  stroke="var(--color-chart-line)"
                  strokeWidth="2.4"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
              ))}

              {/* Interactive keyboard-focusable points & X-axis labels */}
              {geometry.coords.map((pt, i) => {
                const showLabel =
                  i === 0 ||
                  i === geometry.coords.length - 1 ||
                  i % Math.max(1, Math.floor(geometry.coords.length / 4)) === 0;
                return (
                  <g key={`${pt.validTime}-${i}`}>
                    {showLabel && (
                      <text
                        x={pt.x}
                        y={geometry.height - 6}
                        textAnchor={
                          i === 0
                            ? 'start'
                            : i === geometry.coords.length - 1
                              ? 'end'
                              : 'middle'
                        }
                        fontSize="10.5"
                        fill="var(--color-text-tertiary)"
                      >
                        {pt.shortLabel}
                      </text>
                    )}
                    {pt.y !== null && (
                      <circle
                        cx={pt.x}
                        cy={pt.y}
                        r={activeIndex === i ? 5.5 : 3.5}
                        fill={
                          activeIndex === i
                            ? 'var(--color-chart-line)'
                            : 'var(--color-chart-point-bg)'
                        }
                        stroke="var(--color-chart-line)"
                        strokeWidth="2"
                        tabIndex={0}
                        role="button"
                        aria-label={`${formatIstTimestamp(pt.validTime)}: ${meta.label} ${formatPollutantValue(
                          pt.value,
                        )} ${pt.unit}`}
                        onMouseEnter={() => setActiveIndex(i)}
                        onFocus={() => setActiveIndex(i)}
                        onKeyDown={(e) => {
                          if (e.key === 'Enter' || e.key === ' ') {
                            e.preventDefault();
                            setActiveIndex(i);
                          } else if (e.key === 'ArrowRight' && i + 1 < geometry.coords.length) {
                            e.preventDefault();
                            const nextEl = e.currentTarget.ownerSVGElement?.querySelectorAll<SVGElement>(
                              'circle[role="button"]',
                            );
                            nextEl?.[i + 1]?.focus();
                          } else if (e.key === 'ArrowLeft' && i > 0) {
                            e.preventDefault();
                            const prevEl = e.currentTarget.ownerSVGElement?.querySelectorAll<SVGElement>(
                              'circle[role="button"]',
                            );
                            prevEl?.[i - 1]?.focus();
                          }
                        }}
                      />
                    )}
                  </g>
                );
              })}
            </svg>
          </div>
        </>
      ) : (
        <div className="data-table-wrap">
          <table className="data-table">
            <caption>
              24-hour model forecast · {title} — {meta.label} ({stats.unit}) · {sourceAttribution}
            </caption>
            <thead>
              <tr>
                <th scope="col">Valid time (IST)</th>
                <th scope="col">{meta.label}</th>
                <th scope="col">Unit</th>
                <th scope="col">Interval</th>
              </tr>
            </thead>
            <tbody>
              {series.map((row, idx) => (
                <tr key={`${row.validTime}-${idx}`}>
                  <td className="tabular">{formatIstTimestamp(row.validTime)}</td>
                  <td data-numeric="true" className="tabular">
                    {row.value === null ? 'Missing (not reported)' : formatPollutantValue(row.value)}
                  </td>
                  <td>{row.value === null ? '—' : row.unit}</td>
                  <td>{row.averagingPeriod ? row.averagingPeriod.replaceAll('_', ' ') : 'Model step'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <span className="text-tertiary" style={{ fontSize: 'var(--text-caption)' }}>
        Source: {sourceAttribution}
      </span>
    </div>
  );
}
