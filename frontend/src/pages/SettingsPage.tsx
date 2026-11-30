import { useState } from 'react';
import { useAir } from '../app/AirContext';
import { useAuth } from '../app/AuthContext';
import { RouteLink } from '../app/router';
import { useTheme, type ThemePreference } from '../app/ThemeContext';
import { Icon } from '../components/Icon';
import { ConfirmDialog, PasswordField, SegmentedControl } from '../components/Primitives';
import { formatIstTimestamp } from '../domain/airQuality';
import { getSupabaseClient } from '../supabase';
import type { BudgetCode, PersonaCode } from '../types';

export function SettingsPage() {
  const { preference, prefersReducedMotion, locale, t, setPreference, setLocale } = useTheme();
  const {
    authConfigured,
    user,
    authLoading,
    recoveryMode,
    displayName,
    historyEnabled,
    cloudChecks,
    cloudPlans,
    cloudActions,
    cloudReport,
    aiUsage,
    setDisplayName,
    setHistoryEnabled,
    clearRecoveryMode,
    saveProfileAndPreferences,
    importLocalChecks,
    clearCloudAirChecks,
    deleteAccount,
    cloudError,
    signOut,
  } = useAuth();

  const {
    persona,
    budget,
    routines,
    goals,
    localSavedChecks,
    liveConfigured,
    setPersona,
    setBudget,
    clearLocalChecks,
    announce,
  } = useAir();

  const [savingProfile, setSavingProfile] = useState(false);
  const [profileSavedMsg, setProfileSavedMsg] = useState('');
  const [importing, setImporting] = useState(false);
  const [confirmClearOpen, setConfirmClearOpen] = useState(false);
  const [confirmDeleteAccountOpen, setConfirmDeleteAccountOpen] = useState(false);
  const [deletingAccount, setDeletingAccount] = useState(false);
  const [deleteAccountError, setDeleteAccountError] = useState('');
  const [deleteAccountSuccess, setDeleteAccountSuccess] = useState('');

  // Recovery password inline update if user landed on Settings in recovery mode
  const [newPassword, setNewPassword] = useState('');
  const [updatingPw, setUpdatingPw] = useState(false);
  const [pwStatus, setPwStatus] = useState('');
  const [pwError, setPwError] = useState('');

  const avatarInitial = (user ? displayName || user.email || 'U' : 'G')[0].toUpperCase();

  const handleSaveProfile = async () => {
    if (!user || savingProfile) return;
    setSavingProfile(true);
    setProfileSavedMsg('');
    try {
      const ok = await saveProfileAndPreferences({
        persona,
        budget,
        routine: routines,
        goals,
        historyEnabled,
      });
      if (ok) {
        setProfileSavedMsg('Profile and preferences saved to your account.');
        announce('Profile and preferences saved.');
      }
    } finally {
      setSavingProfile(false);
    }
  };

  const handleImportDeviceChecks = async () => {
    if (!user || importing || localSavedChecks.length === 0) return;
    setImporting(true);
    try {
      const count = await importLocalChecks(localSavedChecks);
      if (count !== null) {
        setProfileSavedMsg(
          `Imported ${count} device ${count === 1 ? 'check' : 'checks'} to your account.`,
        );
      }
    } finally {
      setImporting(false);
    }
  };

  const handleExportData = () => {
    const payload = user
      ? {
          exported_at: new Date().toISOString(),
          profile: { display_name: displayName || null, locale },
          preferences: { persona, budget_preference: budget, routine: routines, goals, history_enabled: historyEnabled },
          air_checks: cloudChecks,
          plans: cloudPlans,
          actions: cloudActions,
          report: cloudReport,
        }
      : {
          exported_at: new Date().toISOString(),
          storage_scope: 'device_local_only',
          air_checks: localSavedChecks,
        };
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = user ? 'airwise-account-export.json' : 'airwise-device-export.json';
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleSignOut = async () => {
    await signOut();
    announce('Signed out.');
  };

  const handleDeleteAccount = async () => {
    if (!user || !liveConfigured || deletingAccount) return;
    setDeletingAccount(true);
    setDeleteAccountError('');
    setDeleteAccountSuccess('');
    try {
      const deleted = await deleteAccount();
      if (deleted) {
        setConfirmDeleteAccountOpen(false);
        setDeleteAccountSuccess('Your AIRWISE account and associated data were deleted.');
      } else {
        setDeleteAccountError('The server could not confirm account deletion. Check the service message below and try again.');
      }
    } finally {
      setDeletingAccount(false);
    }
  };

  const handleRecoveryPasswordUpdate = async () => {
    if (updatingPw) return;
    setPwError('');
    setPwStatus('');
    if (newPassword.length < 8) {
      setPwError('New password must be at least 8 characters.');
      return;
    }
    const client = getSupabaseClient();
    if (!client) return;
    setUpdatingPw(true);
    try {
      const { error } = await client.auth.updateUser({ password: newPassword });
      if (error) {
        setPwError(error.message);
        return;
      }
      setNewPassword('');
      clearRecoveryMode();
      setPwStatus('Password updated.');
    } finally {
      setUpdatingPw(false);
    }
  };

  return (
    <div className="page-stack">
      <div className="section-header" style={{ marginBottom: 0 }}>
        <div className="section-header-copy">
          <span className="eyebrow">{user ? 'YOUR ACCOUNT & SETTINGS' : 'GUEST PROFILE & SETTINGS'}</span>
          <h1>{t.settingsHeading}</h1>
          <p>
            {user
              ? 'Manage your profile, appearance, planning defaults, and privacy controls. Internal account identifiers and tokens are never exposed.'
              : 'Guest mode works without an account. AIRWISE never asks for medical diagnoses, phone numbers, or home addresses.'}
          </p>
        </div>
      </div>

      <div className="settings-layout">
        {/* Group 1: Account & Identity */}
        <section className="settings-group" aria-labelledby="settings-account-heading">
          <div className="settings-group-header">
            <span className="eyebrow">ACCOUNT &amp; IDENTITY</span>
            <h2 id="settings-account-heading" style={{ fontSize: 'var(--text-h3)', marginTop: '4px' }}>
              {user ? user.email || 'Signed-in account' : 'Guest on this device'}
            </h2>
          </div>

          {!authConfigured ? (
            <div className="settings-row">
              <div className="settings-row-copy">
                <strong>Cloud authentication not configured in this build</strong>
                <span>
                  Sign up, login, cloud sync, and account deletion aren’t available in this build
                  because the verified authentication and account API aren’t configured.
                </span>
              </div>
              <span className="meta-pill">GUEST</span>
            </div>
          ) : authLoading ? (
            <div className="settings-row" aria-live="polite">
              <span>Checking session status…</span>
            </div>
          ) : user ? (
            <>
              <div className="settings-row">
                <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
                  <span className="avatar-circle" style={{ width: '38px', height: '38px', fontSize: '0.9rem' }}>
                    {avatarInitial}
                  </span>
                  <div className="settings-row-copy">
                    <strong>{displayName || user.email || 'Authenticated user'}</strong>
                    <span>Signed in via Supabase Auth (PKCE + RLS protected).</span>
                  </div>
                </div>
                <button
                  type="button"
                  className="btn btn--danger btn--sm"
                  onClick={() => void handleSignOut()}
                >
                  Log out
                </button>
              </div>

              <div className="settings-row">
                <div className="field" style={{ flex: '1 1 240px' }}>
                  <label className="field-label" htmlFor="settings-display-name">
                    Display name (optional, max 80 chars)
                  </label>
                  <input
                    id="settings-display-name"
                    className="input"
                    maxLength={80}
                    value={displayName}
                    onChange={(e) => setDisplayName(e.target.value)}
                    placeholder="Optional display name"
                  />
                </div>
              </div>

              <div className="settings-row">
                <label style={{ display: 'flex', alignItems: 'center', gap: '10px', cursor: 'pointer' }}>
                  <input
                    type="checkbox"
                    checked={historyEnabled}
                    onChange={(e) => setHistoryEnabled(e.target.checked)}
                    style={{ width: '18px', height: '18px', accentColor: 'var(--color-interactive-primary)' }}
                  />
                  <span className="settings-row-copy">
                    <strong>Enable cloud history snapshots</strong>
                    <span>Allow saving immutable air checks and daily plans under your account.</span>
                  </span>
                </label>

                <button
                  type="button"
                  className="btn btn--primary btn--sm"
                  disabled={savingProfile}
                  onClick={() => void handleSaveProfile()}
                >
                  {savingProfile ? 'Saving…' : 'Save profile & preferences'}
                </button>
              </div>

              {profileSavedMsg && (
                <div className="settings-row">
                  <span style={{ color: 'var(--color-status-success-fg)', fontWeight: 600, fontSize: 'var(--text-label)' }} role="status">
                    {profileSavedMsg}
                  </span>
                </div>
              )}

              {localSavedChecks.length > 0 && (
                <div className="settings-row">
                  <div className="settings-row-copy">
                    <strong>Import guest checks from this browser</strong>
                    <span>
                      You have {localSavedChecks.length} local air{' '}
                      {localSavedChecks.length === 1 ? 'check' : 'checks'} stored on this device.
                    </span>
                  </div>
                  <button
                    type="button"
                    className="btn btn--secondary btn--sm"
                    disabled={importing}
                    onClick={() => void handleImportDeviceChecks()}
                  >
                    {importing ? 'Importing…' : 'Import device checks'}
                  </button>
                </div>
              )}

              {recoveryMode && (
                <div className="settings-row" style={{ display: 'grid', gap: '12px' }}>
                  <PasswordField
                    label="Set new password (recovery session)"
                    value={newPassword}
                    minLength={8}
                    autoComplete="new-password"
                    onChange={(e) => setNewPassword(e.target.value)}
                    error={pwError || null}
                  />
                  <div>
                    <button
                      type="button"
                      className="btn btn--primary btn--sm"
                      disabled={updatingPw}
                      onClick={() => void handleRecoveryPasswordUpdate()}
                    >
                      {updatingPw ? 'Updating…' : 'Update password'}
                    </button>
                  </div>
                  {pwStatus && <span role="status">{pwStatus}</span>}
                </div>
              )}
            </>
          ) : (
            <div className="settings-row">
              <div className="settings-row-copy">
                <strong>Optional cloud sync</strong>
                <span>
                  Sign in or create an account to sync preferences, saved air checks, and 7/30-day
                  reports across devices.
                </span>
              </div>
              <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
                <RouteLink to="/auth/login?returnTo=/settings" className="btn btn--primary btn--sm">
                  Sign in
                </RouteLink>
                <RouteLink to="/auth/signup?returnTo=/settings" className="btn btn--secondary btn--sm">
                  Create account
                </RouteLink>
              </div>
            </div>
          )}
        </section>

        {/* Group 2: Appearance & Language */}
        <section className="settings-group" aria-labelledby="settings-appearance-heading">
          <div className="settings-group-header">
            <span className="eyebrow">{t.settingsAppearanceEyebrow}</span>
            <h2 id="settings-appearance-heading" style={{ fontSize: 'var(--text-h3)', marginTop: '4px' }}>
              Visual theme, language &amp; motion
            </h2>
          </div>

          <div className="settings-row">
            <div className="settings-row-copy">
              <strong>{t.settingsThemeLabel}</strong>
              <span>Choose Light, Dark, or follow your operating system preference automatically.</span>
            </div>
            <SegmentedControl<ThemePreference>
              label="Color appearance"
              value={preference}
              options={[
                { value: 'light', label: 'Light' },
                { value: 'dark', label: 'Dark' },
                { value: 'system', label: 'System' },
              ]}
              onChange={setPreference}
            />
          </div>

          <div className="settings-row">
            <div className="settings-row-copy">
              <label htmlFor="settings-locale">
                <strong>{t.settingsLanguageLabel}</strong>
              </label>
              <span>{t.settingsLanguageHelp}</span>
            </div>
            <div style={{ minWidth: '200px' }}>
              <select
                id="settings-locale"
                aria-label={t.settingsLanguageLabel}
                className="select"
                value={locale}
                onChange={(e) => {
                  const next = e.target.value === 'hi' ? 'hi' : 'en';
                  setLocale(next);
                  announce(next === 'hi' ? 'इंटरफ़ेस भाषा हिन्दी चुनी गई।' : 'Interface language set to English.');
                }}
              >
                <option value="en">English (India)</option>
                <option value="hi">हिन्दी (Hindi)</option>
              </select>
            </div>
          </div>

          <div className="settings-row">
            <div className="settings-row-copy">
              <strong>Reduced motion</strong>
              <span>
                AIRWISE automatically honours your device’s Reduce Motion preference.
              </span>
            </div>
            <span className="meta-pill">
              {prefersReducedMotion ? 'Reduced motion active' : 'Standard subtle motion'}
            </span>
          </div>
        </section>

        {/* Group 3: Default Planning Context */}
        <section className="settings-group" aria-labelledby="settings-planning-heading">
          <div className="settings-group-header">
            <span className="eyebrow">PLANNING DEFAULTS</span>
            <h2 id="settings-planning-heading" style={{ fontSize: 'var(--text-h3)', marginTop: '4px' }}>
              Routine &amp; affordability profile
            </h2>
          </div>

          <div className="settings-row">
            <div className="field" style={{ flex: '1 1 220px' }}>
              <label className="field-label" htmlFor="settings-persona">
                What best describes your day?
              </label>
              <select
                id="settings-persona"
                className="select"
                value={persona}
                onChange={(e) => setPersona(e.target.value as PersonaCode)}
              >
                <option value="resident">General resident</option>
                <option value="student_commuter">Student / commuter</option>
                <option value="outdoor_worker">Outdoor worker</option>
                <option value="caregiver">Parent / caregiver</option>
                <option value="household_cook">Household cook</option>
                <option value="older_adult">Older adult</option>
              </select>
            </div>

            <div className="field" style={{ flex: '1 1 220px' }}>
              <label className="field-label" htmlFor="settings-budget">
                Budget preference
              </label>
              <select
                id="settings-budget"
                className="select"
                value={budget}
                onChange={(e) => setBudget(e.target.value as BudgetCode)}
              >
                <option value="no_cost">No-cost options</option>
                <option value="low_cost">Low-cost options</option>
                <option value="flexible">Flexible</option>
              </select>
            </div>
          </div>

          {aiUsage && (
            <div className="settings-row">
              <div className="settings-row-copy">
                <strong>Daily grounded explanation quota</strong>
                <span>
                  {aiUsage.ai_configured
                    ? `${aiUsage.remaining_today} of ${aiUsage.daily_limit} requests remaining today (resets ${formatIstTimestamp(aiUsage.reset_at_utc)}).`
                    : 'Runtime LLM explanations are disabled on the server; deterministic explanations have no quota cost.'}
                </span>
              </div>
              <span className="meta-pill">
                {aiUsage.used_today}/{aiUsage.daily_limit} used
              </span>
            </div>
          )}
        </section>

        {/* Group 4: Privacy & Data Controls */}
        <section className="settings-group" aria-labelledby="settings-privacy-heading">
          <div className="settings-group-header">
            <span className="eyebrow">PRIVACY &amp; DATA OWNERSHIP</span>
            <h2 id="settings-privacy-heading" style={{ fontSize: 'var(--text-h3)', marginTop: '4px' }}>
              Export, clear history &amp; account boundaries
            </h2>
          </div>

          <div className="settings-row">
            <div className="settings-row-copy">
              <strong>Export your data (JSON)</strong>
              <span>
                Download a portable copy of your {user ? 'account' : 'device-local'} air checks,
                saved plans, and preferences.
              </span>
            </div>
            <button type="button" className="btn btn--secondary btn--sm" onClick={handleExportData}>
              <Icon name="download" size={14} />
              <span>Export {user ? 'account' : 'device'} history</span>
            </button>
          </div>

          <div className="settings-row">
            <div className="settings-row-copy">
              <strong>Delete saved air checks</strong>
              <span>
                {user
                  ? 'Permanently delete all saved air-check snapshots from your account.'
                  : 'Remove all saved air checks stored in this browser.'}
              </span>
            </div>
            <button
              type="button"
              className="btn btn--danger btn--sm"
              onClick={() => setConfirmClearOpen(true)}
            >
              <Icon name="trash" size={14} />
              <span>{user ? 'Clear cloud checks' : 'Delete device history'}</span>
            </button>
          </div>

          <div className="settings-row">
            <div className="settings-row-copy">
              <strong>Delete your AIRWISE account</strong>
              <span>
                {user
                  ? liveConfigured
                    ? 'Permanently erase this account, saved places, profile, preferences, checks, plans, and account history. Your sign-in identity will also be removed.'
                    : 'Account deletion is unavailable until the AIRWISE API is configured in this build.'
                  : 'Sign in to request deletion of an account. Guest data remains on this device and can be removed with Delete device history above.'}
              </span>
            </div>
            {user ? (
              <button
                type="button"
                className="btn btn--danger btn--sm"
                disabled={!liveConfigured || deletingAccount}
                onClick={() => {
                  setDeleteAccountError('');
                  setConfirmDeleteAccountOpen(true);
                }}
              >
                <Icon name="trash" size={14} />
                <span>Delete account</span>
              </button>
            ) : <span className="meta-pill">ACCOUNT ONLY</span>}
          </div>

          {cloudError && user && (
            <div className="settings-row" role="alert">
              <span className="settings-error-message">{cloudError}</span>
            </div>
          )}
          {deleteAccountError && (
            <div className="settings-row" role="alert">
              <span className="settings-error-message">{deleteAccountError}</span>
            </div>
          )}
          {deleteAccountSuccess && (
            <div className="settings-row" role="status">
              <span className="settings-success-message">{deleteAccountSuccess}</span>
            </div>
          )}
        </section>
      </div>

      <ConfirmDialog
        open={confirmClearOpen}
        title={user ? 'Clear all cloud air checks?' : 'Delete all device history?'}
        description={
          user
            ? 'This removes all saved air-check snapshots under your account.'
            : 'This clears all saved air checks from this browser.'
        }
        confirmLabel="Confirm delete"
        danger
        onConfirm={() => {
          if (user) {
            void clearCloudAirChecks();
          } else {
            clearLocalChecks();
          }
          setConfirmClearOpen(false);
        }}
        onCancel={() => setConfirmClearOpen(false)}
      />
      <ConfirmDialog
        open={confirmDeleteAccountOpen}
        title="Permanently delete this account?"
        description="This action cannot be undone. AIRWISE will remove this account’s stored data and request deletion of its sign-in identity. Device-local guest history is separate."
        confirmLabel="Delete account permanently"
        danger
        busy={deletingAccount}
        onConfirm={() => void handleDeleteAccount()}
        onCancel={() => setConfirmDeleteAccountOpen(false)}
      >
        {(deleteAccountError || cloudError) && (
          <p className="settings-error-message" role="alert">
            {deleteAccountError || cloudError}
          </p>
        )}
      </ConfirmDialog>
    </div>
  );
}
