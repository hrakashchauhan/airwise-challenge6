import type { ReactNode } from 'react';
import { SUPPORTED_CITIES } from '../domain/locations';
import { Icon, type IconName } from '../components/Icon';
import { useAir } from './AirContext';
import { useAuth } from './AuthContext';
import { RouteLink, useRouter, type CanonicalRoute } from './router';
import { useTheme } from './ThemeContext';

const PRIMARY_NAV_DEFS: {
  route: CanonicalRoute;
  to: string;
  key: 'navToday' | 'navExplore' | 'navPlan' | 'navTrends' | 'navLearning' | 'navSaved';
  mobileEn: string;
  mobileHi: string;
  icon: IconName;
}[] = [
  { route: 'today', to: '/', key: 'navToday', mobileEn: 'Today', mobileHi: 'आज', icon: 'home' },
  { route: 'explore', to: '/explore', key: 'navExplore', mobileEn: 'Explore', mobileHi: 'खोजें', icon: 'compass' },
  { route: 'plan', to: '/plan', key: 'navPlan', mobileEn: 'Plan', mobileHi: 'योजना', icon: 'calendar' },
  { route: 'trends', to: '/trends', key: 'navTrends', mobileEn: 'Trends', mobileHi: 'रुझान', icon: 'chart' },
  { route: 'saved', to: '/saved', key: 'navSaved', mobileEn: 'Saved', mobileHi: 'सहेजे', icon: 'bookmark' },
  { route: 'learning', to: '/learning', key: 'navLearning', mobileEn: 'Learn', mobileHi: 'Learn', icon: 'info' },
];

export function AppShell({ children }: { children: ReactNode }) {
  const { route } = useRouter();
  const { resolvedTheme, locale, t, cycleTheme } = useTheme();
  const { user, displayName, sessionExpired, dismissSessionExpired, cloudError } = useAuth();
  const {
    city,
    liveConfigured,
    isOffline,
    serviceStatus,
    busy,
    error,
    announcement,
    locationStatus,
    locationMessage,
    selectCity,
    refreshAll,
  } = useAir();

  const avatarInitial = (user ? displayName || user.email || 'U' : 'G')[0].toUpperCase();
  const isPresetCity = SUPPORTED_CITIES.some((c) => c.city === city.city);

  return (
    <div className="app-layout">
      <a className="skip-link" href="#main-content">
        Skip to main content
      </a>

      <header className="site-header">
        <div className="site-header-inner">
          <RouteLink to="/" className="brand-link" aria-label="AIRWISE Home">
            <span className="brand-emblem">
              <Icon name="leaf" size={19} />
            </span>
            <span className="brand-wordmark">
              <strong>AIRWISE</strong>
              <span>{t.brandTagline}</span>
            </span>
          </RouteLink>

          <nav className="desktop-nav" aria-label="Main navigation">
            {PRIMARY_NAV_DEFS.map((item) => {
              const active =
                route === item.route || (item.route === 'saved' && route === 'alerts');
              return (
                <RouteLink
                  key={item.to}
                  to={item.to}
                  className="nav-pill"
                  aria-current={active ? 'page' : undefined}
                >
                  <Icon name={item.icon} size={16} />
                  <span>{t[item.key]}</span>
                </RouteLink>
              );
            })}
          </nav>

          <div className="header-controls">
            <label className="location-switcher-pill">
              <Icon name="pin" size={15} />
              <span className="sr-only">Selected city</span>
              <select
                aria-label="Selected city"
                value={isPresetCity ? city.city : '__custom__'}
                onChange={(e) => {
                  const found = SUPPORTED_CITIES.find((x) => x.city === e.target.value);
                  if (found) selectCity(found);
                }}
              >
                {SUPPORTED_CITIES.map((c) => (
                  <option key={c.city} value={c.city}>
                    {c.city}, {c.state}
                  </option>
                ))}
                {!isPresetCity && <option value="__custom__">{city.city}</option>}
              </select>
            </label>

            <button
              type="button"
              className="icon-control"
              onClick={cycleTheme}
              aria-label={
                resolvedTheme === 'dark' ? 'Switch to light appearance' : 'Switch to dark appearance'
              }
              title={resolvedTheme === 'dark' ? 'Light appearance' : 'Dark appearance'}
            >
              <Icon name={resolvedTheme === 'dark' ? 'sun' : 'moon'} size={17} />
            </button>

            <RouteLink
              to="/settings"
              className="account-pill"
              aria-label="Account, preferences, and settings"
              aria-current={
                route === 'settings' || route.startsWith('auth-') ? 'page' : undefined
              }
            >
              <span className="avatar-circle" aria-hidden="true">
                {avatarInitial}
              </span>
              <span className="account-pill-label">
                {user ? displayName || 'Account' : t.navSettings}
              </span>
            </RouteLink>
          </div>
        </div>
      </header>

      <main id="main-content" className="main-stage" tabIndex={-1}>
        <div className="system-strips">
          {/* Mode & verified API connection bar */}
          <div className="utility-strip">
            <div className="utility-status-group">
              {serviceStatus && (
                <span role="status" className="utility-status-text">
                  {serviceStatus}
                </span>
              )}
              {busy && <span>Updating environmental context…</span>}
            </div>

            <div className="utility-controls-group">
              {!liveConfigured && <span className="meta-pill">Environmental API not configured</span>}

              <button
                type="button"
                className="text-action utility-refresh-btn"
                onClick={refreshAll}
                aria-label="Refresh air data"
              >
                <Icon name="refresh" size={13} />
                <span>{t.refresh}</span>
              </button>
            </div>
          </div>

          {isOffline && (
            <div className="status-banner status-banner--warning" role="status">
              <div className="status-banner-main">
                <Icon name="alert" size={18} />
                <div>
                  <strong>You appear to be offline.</strong> Live forecasts cannot refresh until
                  connectivity returns; previously loaded or device-saved items remain viewable.
                </div>
              </div>
            </div>
          )}

          {locationMessage && locationStatus !== 'idle' && (
            <div
              className={`status-banner ${
                locationStatus === 'success'
                  ? 'status-banner--success'
                  : 'status-banner--warning'
              }`}
              role={locationStatus === 'pending' ? 'status' : 'status'}
            >
              <div className="status-banner-main">
                <Icon name={locationStatus === 'success' ? 'check' : 'pin'} size={18} />
                <div>
                  <strong>
                    {locationStatus === 'pending'
                      ? 'Getting coarse location'
                      : locationStatus === 'success'
                        ? 'Location selected'
                        : 'Manual location available'}
                  </strong>
                  {' '}{locationMessage}
                </div>
              </div>
              {locationStatus !== 'pending' && locationStatus !== 'success' && (
                <div className="status-banner-actions">
                  <RouteLink to="/explore" className="btn btn--sm btn--secondary">
                    Choose city or enter coordinates
                  </RouteLink>
                </div>
              )}
            </div>
          )}

          {!liveConfigured && (
            <div className="status-banner status-banner--warning" role="status">
              <div className="status-banner-main">
                <Icon name="info" size={18} />
                <span>
                  Environmental data is unavailable because the AIRWISE API is not configured. Daily planning remains general and is not based on a current local reading.
                </span>
              </div>
            </div>
          )}

          {sessionExpired && (
            <div className="status-banner status-banner--warning" role="alert">
              <div className="status-banner-main">
                <Icon name="info" size={18} />
                <div>
                  <strong>Your account session expired.</strong> Guest mode still works; sign in
                  again to access synced history.
                </div>
              </div>
              <div className="status-banner-actions">
                <RouteLink to="/auth/login" className="btn btn--sm btn--primary">
                  Sign in
                </RouteLink>
                <button
                  type="button"
                  className="btn btn--sm btn--ghost"
                  onClick={dismissSessionExpired}
                >
                  Dismiss
                </button>
              </div>
            </div>
          )}

          {error && (
            <div className="status-banner status-banner--danger" role="alert">
              <div className="status-banner-main">
                <Icon name="alert" size={18} />
                <span>{error}</span>
              </div>
              <div className="status-banner-actions">
                <button type="button" className="btn btn--sm btn--secondary" onClick={refreshAll}>
                  Retry
                </button>
              </div>
            </div>
          )}

          {cloudError && (
            <div className="status-banner status-banner--danger" role="alert">
              <div className="status-banner-main">
                <Icon name="alert" size={18} />
                <span>{cloudError}</span>
              </div>
            </div>
          )}
        </div>

        {/* Polite screen-reader live region */}
        <div className="sr-only" role="status" aria-live="polite">
          {announcement || (busy ? 'Loading AIRWISE data…' : '')}
        </div>

        {children}
      </main>

      <footer className="site-footer">
        <span>{t.footerDisclaimer}</span>
        <div className="site-footer-links">
          <RouteLink to="/alerts">{t.alertsStatusLink}</RouteLink>
          <RouteLink to="/settings">{t.privacySettingsLink}</RouteLink>
          {!user && <RouteLink to="/auth/login">{t.signInLink}</RouteLink>}
        </div>
      </footer>

      <nav className="mobile-tabbar" aria-label="Mobile navigation">
        {PRIMARY_NAV_DEFS.map((item) => {
          const active =
            route === item.route || (item.route === 'saved' && route === 'alerts');
          return (
            <RouteLink
              key={item.to}
              to={item.to}
              className="mobile-tab"
              aria-label={t[item.key]}
              aria-current={active ? 'page' : undefined}
            >
              <Icon name={item.icon} size={19} />
              <span>{locale === 'hi' ? item.mobileHi : item.mobileEn}</span>
            </RouteLink>
          );
        })}
      </nav>
    </div>
  );
}
