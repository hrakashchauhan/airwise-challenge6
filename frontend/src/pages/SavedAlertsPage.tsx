import { useEffect, useRef, useState, type FormEvent } from 'react';
import { api } from '../api';
import { useAir } from '../app/AirContext';
import { useAuth } from '../app/AuthContext';
import { useRouter } from '../app/router';
import { Icon } from '../components/Icon';
import { formatPrecisionLabel, SUPPORTED_CITIES } from '../domain/locations';
import type { City, CloudSavedPlace } from '../types';

export function SavedAlertsPage() {
  const { navigate } = useRouter();
  const { user } = useAuth();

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
  const [cloudPlaces, setCloudPlaces] = useState<CloudSavedPlace[]>([]);
  const [cloudLoading, setCloudLoading] = useState(false);
  const [cloudSaving, setCloudSaving] = useState(false);
  const [cloudError, setCloudError] = useState('');
  const activeCloudUserIdRef = useRef<string | null>(user?.id ?? null);
  const cloudReadOwnerRef = useRef<string | null>(null);
  const cloudWriteOwnerRef = useRef<string | null>(null);
  const cloudErrorOwnerRef = useRef<string | null>(null);
  const currentUserId = user?.id ?? null;
  activeCloudUserIdRef.current = currentUserId;
  const visibleCloudPlaces = currentUserId
    ? cloudPlaces.filter((place) => place.user_id === currentUserId)
    : [];
  const isCloudLoading = Boolean(
    currentUserId && cloudLoading && cloudReadOwnerRef.current === currentUserId,
  );
  const isCloudSaving = Boolean(
    currentUserId && cloudSaving && cloudWriteOwnerRef.current === currentUserId,
  );
  const visibleCloudError =
    currentUserId && cloudErrorOwnerRef.current === currentUserId ? cloudError : '';

  useEffect(() => {
    if (!user) {
      cloudReadOwnerRef.current = null;
      cloudWriteOwnerRef.current = null;
      cloudErrorOwnerRef.current = null;
      setCloudPlaces([]);
      setCloudLoading(false);
      setCloudSaving(false);
      setCloudError('');
      return;
    }
    const requestUserId = user.id;
    const controller = new AbortController();
    cloudReadOwnerRef.current = requestUserId;
    cloudErrorOwnerRef.current = requestUserId;
    setCloudPlaces([]);
    setCloudLoading(true);
    setCloudError('');
    void api.me
      .listSavedPlaces(controller.signal)
      .then((response) => {
        if (!controller.signal.aborted && activeCloudUserIdRef.current === requestUserId) {
          setCloudPlaces(response.items);
        }
      })
      .catch((error: unknown) => {
        if (!controller.signal.aborted && activeCloudUserIdRef.current === requestUserId) {
          setCloudError(error instanceof Error ? error.message : 'Account-synced places could not be loaded.');
        }
      })
      .finally(() => {
        if (!controller.signal.aborted && activeCloudUserIdRef.current === requestUserId) {
          setCloudLoading(false);
        }
      });
    return () => controller.abort();
  }, [user]);

  const addPlace = (placeCity: City, label?: string) => {
    if (user && isCloudSaving) return;
    addDevicePlace(placeCity, label);
    if (!user) return;
    const requestUserId = user.id;

    const cleanLabel = (label?.trim() || placeCity.city).slice(0, 80);
    if (
      visibleCloudPlaces.some(
        (place) =>
          Math.abs(place.latitude - placeCity.latitude) < 0.0001 &&
          Math.abs(place.longitude - placeCity.longitude) < 0.0001,
      )
    ) {
      cloudErrorOwnerRef.current = requestUserId;
      setCloudError('This location is already saved to your account.');
      return;
    }

    cloudWriteOwnerRef.current = requestUserId;
    cloudErrorOwnerRef.current = requestUserId;
    setCloudSaving(true);
    setCloudError('');
    void api.me
      .createSavedPlace({
        label: cleanLabel,
        latitude: placeCity.latitude,
        longitude: placeCity.longitude,
        admin_area: placeCity.state,
      })
      .then((created) => {
        if (activeCloudUserIdRef.current === requestUserId && created.user_id === requestUserId) {
          setCloudPlaces((current) => [created, ...current.filter((place) => place.id !== created.id)]);
        }
      })
      .catch((error: unknown) => {
        if (activeCloudUserIdRef.current === requestUserId) {
          setCloudError(error instanceof Error ? error.message : 'Could not save this place to your account.');
        }
      })
      .finally(() => {
        if (activeCloudUserIdRef.current === requestUserId) {
          setCloudSaving(false);
        }
      });
  };

  const removeCloudPlace = (id: string) => {
    if (!user || isCloudSaving) return;
    const requestUserId = user.id;
    cloudWriteOwnerRef.current = requestUserId;
    cloudErrorOwnerRef.current = requestUserId;
    setCloudSaving(true);
    setCloudError('');
    void api.me
      .deleteSavedPlace(id)
      .then(() => {
        if (activeCloudUserIdRef.current === requestUserId) {
          setCloudPlaces((current) => current.filter((place) => place.id !== id));
        }
      })
      .catch((error: unknown) => {
        if (activeCloudUserIdRef.current === requestUserId) {
          setCloudError(error instanceof Error ? error.message : 'Could not remove this account-synced place.');
        }
      })
      .finally(() => {
        if (activeCloudUserIdRef.current === requestUserId) {
          setCloudSaving(false);
        }
      });
  };

  const handleAddPlace = (e: FormEvent) => {
    e.preventDefault();
    const found = SUPPORTED_CITIES.find((c) => c.city === selectedPresetName);
    if (!found) return;
    addPlace(found, customLabel);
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
          <span className="eyebrow">SAVED PLACES</span>
          <h1>Saved places</h1>
          <p>
            Pin frequently checked Indian cities for one-tap access and choose your default starting location.
          </p>
        </div>
      </div>

      <div className="status-banner status-banner--info" role="status">
        <div className="status-banner-main">
          <Icon name="info" size={18} />
          <div>
            {user ? (
              <>
                <strong>Device pins and account-synced places are shown separately.</strong> New
                pins are saved to this browser and requested for your signed-in account. If the
                account service is unavailable, AIRWISE says so rather than claiming a sync.
              </>
            ) : (
              <>
                <strong>Stored on this browser only.</strong> Sign in to save places to your
                account when the account service is available; AIRWISE never simulates cloud sync.
              </>
            )}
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
            <button type="submit" className="btn btn--primary" disabled={isCloudSaving}>
              <Icon name="bookmark" size={15} />
              <span>{isCloudSaving ? 'Saving account place…' : 'Add to Saved Places'}</span>
            </button>
            <button
              type="button"
              className="btn btn--secondary"
              disabled={isCloudSaving}
              onClick={() => addPlace(city)}
            >
              <span>{user ? `Pin & sync active city (${city.city})` : `Pin active city (${city.city})`}</span>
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
                      className={`btn btn--sm ${isCurrentActive ? 'btn--primary' : 'btn--secondary'}`}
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

      {user && (
        <section className="surface surface--subtle" aria-labelledby="account-places-heading">
          <div style={{ display: 'grid', gap: 'var(--space-3)' }}>
            <div>
              <span className="eyebrow">SIGNED-IN ACCOUNT</span>
              <h2 id="account-places-heading" style={{ fontSize: 'var(--text-h3)', marginTop: '4px' }}>
                Account-synced places
              </h2>
              <p className="text-secondary" style={{ fontSize: 'var(--text-caption)', marginTop: '4px' }}>
                These records are owned by your signed-in account and can be available on another
                device after the account database and RLS migration are provisioned.
              </p>
            </div>

            {visibleCloudError && <p className="field-error" role="alert">Account place sync: {visibleCloudError}</p>}
            {isCloudLoading ? (
              <p className="text-secondary" role="status">Loading account-synced places.</p>
            ) : visibleCloudPlaces.length === 0 ? (
              <p className="text-secondary" role="status">
                No account-synced places yet. Add a pin above to save it to this account as well.
              </p>
            ) : (
              <div className="places-grid">
                {visibleCloudPlaces.map((place) => (
                  <article key={place.id} className="place-card">
                    <h3 style={{ fontSize: 'var(--text-h3)' }}>{place.label}</h3>
                    <span className="text-secondary" style={{ fontSize: 'var(--text-caption)' }}>
                      {place.admin_area || 'Saved account location'}
                    </span>
                    <span className="text-tertiary tabular" style={{ fontSize: 'var(--text-caption)' }}>
                      {place.latitude.toFixed(4)}, {place.longitude.toFixed(4)}
                    </span>
                    <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
                      <button
                        type="button"
                        className="btn btn--sm btn--secondary"
                        onClick={() => {
                          selectCity({
                            city: place.label,
                            state: place.admin_area || 'Saved account location',
                            latitude: place.latitude,
                            longitude: place.longitude,
                            precision: 'saved_account_place',
                          });
                          navigate('/');
                        }}
                      >
                        Inspect air
                      </button>
                      <button
                        type="button"
                        className="text-action text-action--danger"
                        disabled={isCloudSaving}
                        onClick={() => removeCloudPlace(place.id)}
                      >
                        Remove from account
                      </button>
                    </div>
                  </article>
                ))}
              </div>
            )}
          </div>
        </section>
      )}
    </div>
  );
}