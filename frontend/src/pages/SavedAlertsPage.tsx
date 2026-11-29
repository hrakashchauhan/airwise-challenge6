import { useState, type FormEvent } from 'react';
import { useAir } from '../app/AirContext';
import { RouteLink, useRouter } from '../app/router';
import { Icon } from '../components/Icon';
import { SegmentedControl } from '../components/Primitives';
import { formatPrecisionLabel, SUPPORTED_CITIES } from '../domain/locations';

export function SavedAlertsPage() {
  const { route, navigate } = useRouter();
  const activeTab: 'saved' | 'alerts' = route === 'alerts' ? 'alerts' : 'saved';

  const {
    city,
    devicePlaces,
    selectCity,
    addDevicePlace,
    setPrimaryDevicePlace,
    renameDevicePlace,
    removeDevicePlace,
  } = useAir();

  const [selectedPresetName, setSelectedPresetName] = useState<string>(SUPPORTED_CITIES[0].city);
  const [customLabel, setCustomLabel] = useState('');
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editingText, setEditingText] = useState('');

  const handleAddPlace = (e: FormEvent) => {
    e.preventDefault();
    const found = SUPPORTED_CITIES.find((c) => c.city === selectedPresetName);
    if (!found) return;
    addDevicePlace(found, customLabel);
    setCustomLabel('');
  };

  const handleSaveRename = (id: string) => {
    if (editingText.trim()) {
      renameDevicePlace(id, editingText);
    }
    setEditingId(null);
    setEditingText('');
  };

  return (
    <div className="page-stack">
      <div className="section-header" style={{ marginBottom: 0 }}>
        <div className="section-header-copy">
          <span className="eyebrow">PLACES &amp; NOTIFICATIONS</span>
          <h1>{activeTab === 'alerts' ? 'Alerts & notification status' : 'Saved places'}</h1>
          <p>
            {activeTab === 'alerts'
              ? 'Transparent status for automated notifications and threshold alerts.'
              : 'Pin frequently checked Indian cities for one-tap access and choose your default starting location.'}
          </p>
        </div>

        <SegmentedControl
          label="Saved places or alerts"
          value={activeTab}
          options={[
            { value: 'saved', label: 'Saved places' },
            { value: 'alerts', label: 'Alerts status' },
          ]}
          onChange={(val) => navigate(val === 'alerts' ? '/alerts' : '/saved')}
        />
      </div>

      {activeTab === 'saved' ? (
        <>
          {/* Honest Storage Boundary Banner (DEP-04) */}
          <div className="status-banner status-banner--info" role="status">
            <div className="status-banner-main">
              <Icon name="info" size={18} />
              <div>
                <strong>Stored on this browser only.</strong> Pinned places below persist in local
                browser storage. Cross-device account sync is scheduled for Phase 2 (DEP-04)—AIRWISE
                does not simulate cloud sync where the endpoint is not yet deployed.
              </div>
            </div>
          </div>

          {/* Add Place Form */}
          <section className="surface" aria-labelledby="add-place-heading">
            <form onSubmit={handleAddPlace} style={{ display: 'grid', gap: 'var(--space-4)' }}>
              <h2 id="add-place-heading" style={{ fontSize: 'var(--text-h3)' }}>
                Pin a city preset
              </h2>

              <div className="planner-controls-grid">
                <div className="field">
                  <label className="field-label" htmlFor="saved-city-select">
                    City preset
                  </label>
                  <select
                    id="saved-city-select"
                    className="select"
                    value={selectedPresetName}
                    onChange={(e) => setSelectedPresetName(e.target.value)}
                  >
                    {SUPPORTED_CITIES.map((c) => (
                      <option key={c.city} value={c.city}>
                        {c.city}, {c.state}
                      </option>
                    ))}
                  </select>
                </div>

                <div className="field">
                  <label className="field-label" htmlFor="saved-place-label">
                    Custom label (optional)
                  </label>
                  <input
                    id="saved-place-label"
                    className="input"
                    maxLength={60}
                    placeholder="e.g. Home — Kochi or Campus"
                    value={customLabel}
                    onChange={(e) => setCustomLabel(e.target.value)}
                  />
                </div>
              </div>

              <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
                <button type="submit" className="btn btn--primary">
                  <Icon name="bookmark" size={15} />
                  <span>Add to Saved Places</span>
                </button>
                <button
                  type="button"
                  className="btn btn--secondary"
                  onClick={() => addDevicePlace(city)}
                >
                  <span>Pin active city ({city.city})</span>
                </button>
              </div>
            </form>
          </section>

          {/* Pinned Places Grid */}
          {devicePlaces.length === 0 ? (
            <div className="state-panel">
              <span className="state-icon">
                <Icon name="bookmark" size={20} />
              </span>
              <h2>No pinned places yet</h2>
              <p>
                Add a city above to switch between home, campus, or family locations in one tap.
                Your primary place loads automatically when you open AIRWISE on this browser.
              </p>
            </div>
          ) : (
            <div className="places-grid">
              {devicePlaces.map((place) => {
                const isEditing = editingId === place.id;
                const isCurrentActive =
                  place.city.toLowerCase() === city.city.toLowerCase() &&
                  Math.abs(place.latitude - city.latitude) < 0.02;

                return (
                  <article
                    key={place.id}
                    className={`place-card ${place.isPrimary ? 'place-card--primary' : ''}`}
                  >
                    <div
                      style={{
                        display: 'flex',
                        justifyContent: 'space-between',
                        alignItems: 'flex-start',
                        gap: '8px',
                      }}
                    >
                      <div>
                        {isEditing ? (
                          <div style={{ display: 'flex', gap: '6px', alignItems: 'center' }}>
                            <label className="sr-only" htmlFor={`rename-${place.id}`}>
                              Place label
                            </label>
                            <input
                              id={`rename-${place.id}`}
                              className="input"
                              style={{ minHeight: '36px', padding: '4px 10px' }}
                              maxLength={60}
                              value={editingText}
                              onChange={(e) => setEditingText(e.target.value)}
                              onKeyDown={(e) => {
                                if (e.key === 'Enter') {
                                  e.preventDefault();
                                  handleSaveRename(place.id);
                                }
                                if (e.key === 'Escape') {
                                  setEditingId(null);
                                }
                              }}
                            />
                            <button
                              type="button"
                              className="btn btn--sm btn--primary"
                              onClick={() => handleSaveRename(place.id)}
                            >
                              Save
                            </button>
                          </div>
                        ) : (
                          <h2 style={{ fontSize: 'var(--text-h3)' }}>{place.label}</h2>
                        )}
                        <span className="text-secondary" style={{ fontSize: 'var(--text-caption)' }}>
                          {place.city}, {place.state}
                        </span>
                      </div>

                      {place.isPrimary && <span className="meta-pill">Primary</span>}
                    </div>

                    <span className="text-tertiary tabular" style={{ fontSize: 'var(--text-caption)' }}>
                      {place.latitude.toFixed(2)}°N, {place.longitude.toFixed(2)}°E ·{' '}
                      {formatPrecisionLabel(place.precision)}
                    </span>

                    <div
                      style={{
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'space-between',
                        flexWrap: 'wrap',
                        gap: '8px',
                        paddingTop: '8px',
                        borderTop: '1px solid var(--color-divider)',
                      }}
                    >
                      <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
                        <button
                          type="button"
                          className={`btn btn--sm ${
                            isCurrentActive ? 'btn--primary' : 'btn--secondary'
                          }`}
                          onClick={() => {
                            selectCity({
                              city: place.city,
                              state: place.state,
                              latitude: place.latitude,
                              longitude: place.longitude,
                              precision: place.precision,
                            });
                            navigate('/');
                          }}
                        >
                          {isCurrentActive ? 'View Today' : 'Inspect air'}
                        </button>

                        {!place.isPrimary && (
                          <button
                            type="button"
                            className="btn btn--sm btn--ghost"
                            onClick={() => setPrimaryDevicePlace(place.id)}
                          >
                            Set primary
                          </button>
                        )}
                      </div>

                      <div style={{ display: 'flex', gap: '6px' }}>
                        {!isEditing && (
                          <button
                            type="button"
                            className="text-action"
                            onClick={() => {
                              setEditingId(place.id);
                              setEditingText(place.label);
                            }}
                          >
                            Rename
                          </button>
                        )}
                        <button
                          type="button"
                          className="text-action text-action--danger"
                          aria-label={`Remove ${place.label}`}
                          onClick={() => removeDevicePlace(place.id)}
                        >
                          Remove
                        </button>
                      </div>
                    </div>
                  </article>
                );
              })}
            </div>
          )}
        </>
      ) : (
        /* Truthful Alerts Status Surface (DEP-05 — Zero Fake Delivery Toggles) */
        <section className="surface" aria-labelledby="alerts-status-heading">
          <div style={{ display: 'grid', gap: 'var(--space-4)', maxWidth: '68ch' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '10px', flexWrap: 'wrap' }}>
              <span className="provenance-badge provenance-badge--unavailable">
                <Icon name="bell" size={14} />
                <span>DELIVERY INACTIVE · PHASE 2 DEPENDENCY</span>
              </span>
            </div>

            <h2 id="alerts-status-heading" style={{ fontSize: 'var(--text-h2)' }}>
              Automated push, email, and SMS alerts are not active in this release
            </h2>

            <p className="text-secondary">
              AIRWISE never displays simulated notification toggles or fake “alert scheduled”
              confirmations when background delivery infrastructure is not connected. Background
              threshold evaluation and notification dispatch are scheduled for Phase 2 (DEP-05).
            </p>

            <div className="surface surface--sunken" style={{ padding: 'var(--space-4)', display: 'grid', gap: '8px' }}>
              <strong style={{ fontSize: 'var(--text-body-sm)' }}>
                What you can do right now
              </strong>
              <ul className="disclosure-list">
                <li>
                  Pin your home or commute city in <RouteLink to="/saved">Saved Places</RouteLink>{' '}
                  so Today loads your primary area immediately.
                </li>
                <li>
                  Check the <RouteLink to="/trends">24h–72h Forecast Trajectory</RouteLink> before
                  planning outdoor shifts, school runs, or exercise.
                </li>
                <li>
                  Save immutable air-check snapshots to track comparable PM2.5 and PM10 trends over
                  7-day and 30-day windows.
                </li>
              </ul>
            </div>
          </div>
        </section>
      )}
    </div>
  );
}
