import { useState } from 'react';
import {
  formatPrecisionLabel,
  projectIndiaPoint,
  SUPPORTED_CITIES,
} from '../domain/locations';
import type { City, DeviceSavedPlace } from '../types';
import { SegmentedControl } from './Primitives';

/**
 * Schematic India subcontinent boundary path in the 400x440 normalized coordinate space
 * matching `projectIndiaPoint` (67.5..98.0 E, 6.5..37.5 N). Purely geographic orientation—never
 * implies street-level monitoring coverage.
 */
const INDIA_SCHEMATIC_OUTLINE =
  'M 132 34 L 166 42 L 185 68 L 178 96 L 214 128 L 258 142 L 298 134 L 348 122 L 362 148 L 336 176 L 318 202 L 288 194 L 268 218 L 236 254 L 204 294 L 186 356 L 164 404 L 146 382 L 130 326 L 108 264 L 88 214 L 58 196 L 66 166 L 98 154 L 96 118 L 118 82 Z';

const CITY_LABEL_PLACEMENT: Record<
  string,
  { dx: number; dy: number; anchor: 'start' | 'end' }
> = {
  Delhi: { dx: 12, dy: 4, anchor: 'start' },
  Jaipur: { dx: -9, dy: 3, anchor: 'end' },
  Lucknow: { dx: 8, dy: -5, anchor: 'start' },
  Patna: { dx: 8, dy: 4, anchor: 'start' },
  Kolkata: { dx: 8, dy: 4, anchor: 'start' },
  Ahmedabad: { dx: 8, dy: 4, anchor: 'start' },
  Mumbai: { dx: -9, dy: -2, anchor: 'end' },
  Pune: { dx: 9, dy: 6, anchor: 'start' },
  Hyderabad: { dx: 8, dy: 4, anchor: 'start' },
  Bengaluru: { dx: -9, dy: 4, anchor: 'end' },
  Chennai: { dx: 9, dy: 4, anchor: 'start' },
  Kochi: { dx: -9, dy: 2, anchor: 'end' },
  Thiruvananthapuram: { dx: 9, dy: 5, anchor: 'start' },
};

export function IndiaAirshedMap({
  selectedCity,
  pinnedPlaces,
  onSelectCity,
}: {
  selectedCity: City;
  pinnedPlaces: DeviceSavedPlace[];
  onSelectCity: (city: City) => void;
}) {
  const [viewMode, setViewMode] = useState<'map' | 'list'>('map');

  const isSelectedInPresets = SUPPORTED_CITIES.some(
    (c) =>
      c.city.toLowerCase() === selectedCity.city.toLowerCase() &&
      Math.abs(c.latitude - selectedCity.latitude) < 0.02,
  );

  const selectedProjected = projectIndiaPoint(selectedCity.latitude, selectedCity.longitude);

  return (
    <div className="airshed-map-frame">
      <div
        style={{
          display: 'flex',
          alignItems: 'flex-start',
          justifyContent: 'space-between',
          gap: '12px',
          flexWrap: 'wrap',
        }}
      >
        <div style={{ display: 'grid', gap: '4px' }}>
          <h2 style={{ fontSize: 'var(--text-h3)' }}>
            India Reference Grid &amp; City Presets
          </h2>
          <span className="text-secondary" style={{ fontSize: 'var(--text-caption)' }}>
            Coarse CAMS model reference coordinates (~45 km grid). These markers are city-centre
            lookup points, not physical CPCB ground-station instruments.
          </span>
        </div>

        <SegmentedControl
          label="Geographic display mode"
          value={viewMode}
          options={[
            { value: 'map', label: 'Map view' },
            { value: 'list', label: 'Table view' },
          ]}
          onChange={setViewMode}
        />
      </div>

      {viewMode === 'map' ? (
        <>
          <div className="airshed-svg-stage">
            <svg
              className="airshed-svg"
              viewBox="0 0 400 440"
              role="group"
              aria-label="Schematic map of India showing 13 supported city-centre airshed reference coordinates"
            >
              {/* Latitude / longitude coarse reference grid */}
              {[100, 200, 300].map((x) => (
                <line
                  key={`vx-${x}`}
                  x1={x}
                  x2={x}
                  y1={20}
                  y2={420}
                  stroke="var(--color-chart-grid)"
                  strokeDasharray="3 4"
                />
              ))}
              {[110, 220, 330].map((y) => (
                <line
                  key={`hy-${y}`}
                  x1={24}
                  x2={376}
                  y1={y}
                  y2={y}
                  stroke="var(--color-chart-grid)"
                  strokeDasharray="3 4"
                />
              ))}

              {/* Subcontinent schematic silhouette */}
              <path
                d={INDIA_SCHEMATIC_OUTLINE}
                fill="var(--color-map-land)"
                stroke="var(--color-map-stroke)"
                strokeWidth="1.5"
                strokeLinejoin="round"
              />

              {/* 13 verified city-centre presets */}
              {SUPPORTED_CITIES.map((item) => {
                const pos = projectIndiaPoint(item.latitude, item.longitude);
                const isSelected =
                  item.city.toLowerCase() === selectedCity.city.toLowerCase() &&
                  Math.abs(item.latitude - selectedCity.latitude) < 0.02;
                const isPinned = pinnedPlaces.some(
                  (p) => p.city.toLowerCase() === item.city.toLowerCase(),
                );

                return (
                  <g
                    key={item.city}
                    transform={`translate(${pos.x}, ${pos.y})`}
                    role="button"
                    tabIndex={0}
                    aria-label={`Select ${item.city}, ${item.state} (${item.latitude.toFixed(
                      2,
                    )}°N, ${item.longitude.toFixed(2)}°E)`}
                    aria-pressed={isSelected}
                    style={{ cursor: 'pointer' }}
                    onClick={() => onSelectCity(item)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter' || e.key === ' ') {
                        e.preventDefault();
                        onSelectCity(item);
                      }
                    }}
                  >
                    {isSelected && (
                      <circle
                        r="12"
                        fill="none"
                        stroke="var(--color-map-pin-active)"
                        strokeWidth="1.8"
                        strokeDasharray="3 2"
                      />
                    )}
                    {isPinned && !isSelected && (
                      <rect
                        x="-6"
                        y="-6"
                        width="12"
                        height="12"
                        rx="3"
                        fill="var(--color-surface)"
                        stroke="var(--color-map-pin-active)"
                        strokeWidth="1.8"
                      />
                    )}
                    {!isPinned && !isSelected && (
                      <circle
                        r="5"
                        fill="var(--color-surface)"
                        stroke="var(--color-map-pin)"
                        strokeWidth="1.8"
                      />
                    )}
                    {isSelected && (
                      <circle r="5.5" fill="var(--color-map-pin-active)" />
                    )}
                    {(() => {
                      const labelPos = CITY_LABEL_PLACEMENT[item.city] || {
                        dx: 9,
                        dy: 4,
                        anchor: 'start' as const,
                      };
                      return (
                        <text
                          x={labelPos.dx}
                          y={labelPos.dy}
                          textAnchor={labelPos.anchor}
                          fontSize={isSelected ? '11.5' : '10'}
                          fontWeight={isSelected ? '700' : '550'}
                          fill={
                            isSelected
                              ? 'var(--color-text-primary)'
                              : 'var(--color-text-secondary)'
                          }
                        >
                          {item.city}
                        </text>
                      );
                    })()}
                  </g>
                );
              })}

              {/* Custom or browser-selected coordinate marker if outside the 13 presets */}
              {!isSelectedInPresets && selectedProjected.inBounds && (
                <g transform={`translate(${selectedProjected.x}, ${selectedProjected.y})`}>
                  <circle
                    r="12"
                    fill="none"
                    stroke="var(--color-map-pin-active)"
                    strokeWidth="1.8"
                  />
                  <polygon
                    points="0,-6 6,5 -6,5"
                    fill="var(--color-map-pin-active)"
                  />
                  <text
                    x="10"
                    y="4"
                    fontSize="11"
                    fontWeight="700"
                    fill="var(--color-text-primary)"
                  >
                    {selectedCity.city}
                  </text>
                </g>
              )}
            </svg>
          </div>

          <div className="map-legend" aria-label="Map marker legend">
            <span className="map-legend-item">
              <strong>● + dashed ring:</strong> Active selected location
            </span>
            <span className="map-legend-item">
              <strong>▢ Square:</strong> Pinned on this browser
            </span>
            <span className="map-legend-item">
              <strong>○ Open circle:</strong> Supported city-centre preset (~45 km grid)
            </span>
          </div>
        </>
      ) : (
        <div className="data-table-wrap">
          <table className="data-table">
            <caption>
              Supported Indian city-centre reference coordinates (WGS84 decimal degrees)
            </caption>
            <thead>
              <tr>
                <th scope="col">City</th>
                <th scope="col">State</th>
                <th scope="col">Coordinates</th>
                <th scope="col">Spatial representation</th>
                <th scope="col">Action</th>
              </tr>
            </thead>
            <tbody>
              {SUPPORTED_CITIES.map((item) => {
                const active = item.city.toLowerCase() === selectedCity.city.toLowerCase();
                return (
                  <tr key={item.city}>
                    <td>
                      <strong>{item.city}</strong>
                    </td>
                    <td>{item.state}</td>
                    <td className="tabular">
                      {item.latitude.toFixed(2)}°N, {item.longitude.toFixed(2)}°E
                    </td>
                    <td>{formatPrecisionLabel(item.precision)}</td>
                    <td>
                      <button
                        type="button"
                        className={`btn btn--sm ${active ? 'btn--primary' : 'btn--secondary'}`}
                        onClick={() => onSelectCity(item)}
                      >
                        {active ? 'Selected' : 'Select'}
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
