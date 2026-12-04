import { useState } from 'react';
import { useTheme, type ThemePreference } from '../app/ThemeContext';
import { useAir } from '../app/AirContext';
import { useAuth } from '../app/AuthContext';
import { RouteLink } from '../app/router';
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

  // Recovery password inline update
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
        setProfileSavedMsg('Profile and preferences saved.');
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
        setProfileSavedMsg(`Imported ${count} check${count === 1 ? '' : 's'} to your account.`);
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
        setDeleteAccountError('Could not confirm deletion. Try again.');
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
      setPwError('Password must be at least 8 characters.');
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
          <span className="eyebrow">{user ? 'ACCOUNT & SETTINGS' : 'GUEST SETTINGS'}</span>
          <h1>{t.settingsHeading}</h1>
          <p>
            {user
              ? 'Manage your profile, appearance, planning defaults, and data.'
              : 'Use AIRWISE without an account. No medical info, phone numbers, or addresses needed.'}
          </p>
        </div>
      </div>

      <div className="settings-layout">
        {/* Group 1: Account & Identity */}
        <section className="settings-group" aria-labelledby="settings-account-heading">
          <div className="settings-group-header">
            <span className="eyebrow">ACCOUNT</span>
            <h2 id="settings-account-heading" style={{ fontSize: 'var(--text-h3)', marginTop: '4px' }}>
              {user ? user.email || 'Signed in' : 'Guest on this device'}
            </h2>
          </div>

          {!authConfigured ? (
            <div className="settings-row">
              <div className="settings-row-copy">
                <strong>Account sync not configured</strong>
                <span>Sign in, cloud sync, and account deletion need a configured backend.</span>
              </div>
              <span className="meta-pill">GUEST MODE</span>
            </div>
          ) : authLoading ? (
            <div className="settings-row" aria-live="polite"><span>Checking session…</span></div>
          ) : user ? (
            <>
              <div className="settings-row">
                <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
                  <span className="avatar-circle" style={{ width: '38px', height: '38px', fontSize: '0.9rem' }}>
                    {avatarInitial}
                  </span>
                  <div className="settings-row-copy">
                    <strong>{displayName || user.email || 'Signed in'}</strong>
                    <span>Signed in with your managed account.</span>
                  </div>
                </div>
                <button type="button" className="btn btn--danger btn--sm" aria-label="Log out" onClick={() => void handleSignOut()}>
                  Sign out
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
                    placeholder="Optional name"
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
                    <strong>Save history to account</strong>
                    <span>Keep checks and plans synced across devices.</span>
                  </span>
                </label>
                <button
                  type="button"
                  className="btn btn--primary btn--sm"
                  disabled={savingProfile}
                  onClick={() => void handleSaveProfile()}
                >
                  {savingProfile ? 'Saving…' : 'Save profile'}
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
                    <strong>Import checks from this browser</strong>
                    <span>You have {localSavedChecks.length} saved check{localSavedChecks.length === 1 ? '' : 's'} on this device.</span>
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
                    label="New password (recovery)"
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
            <>
            <div className="settings-row">
              <div className="settings-row-copy">
                <strong>Guest mode</strong>
                <span>Account sync is available when you sign in. Your guest data stays on this device.</span>
              </div>
              <span className="meta-pill">DEVICE ONLY</span>
            </div>
            
            <div className="settings-row">
              <div className="settings-row-copy">
                <strong>Optional: create an account</strong>
                <span>Sync preferences, saved checks, and reports across devices.</span>
              </div>
              <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
                <RouteLink to="/auth/login?returnTo=/settings" className="btn btn--primary btn--sm">Sign in</RouteLink>
                <RouteLink to="/auth/signup?returnTo=/settings" className="btn btn--secondary btn--sm">Create account</RouteLink>
              </div>
            </div>
            </>
          )}
        </section>

        {/* Group 2: Appearance & Language */}
        <section className="settings-group" aria-labelledby="settings-appearance-heading">
          <div className="settings-group-header">
            <span className="eyebrow">{t.settingsAppearanceEyebrow}</span>
            <h2 id="settings-appearance-heading" style={{ fontSize: 'var(--text-h3)', marginTop: '4px' }}>
              Theme, language & motion
            </h2>
          </div>

          <div className="settings-row">
            <div className="settings-row-copy">
              <strong>{t.settingsThemeLabel}</strong>
              <span>Light, Dark, or follow your system.</span>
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
              <label htmlFor="settings-locale"><strong>{t.settingsLanguageLabel}</strong></label>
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
                  announce(next === 'hi' ? 'इंटरफ़ेस भाषा हिन्दी चुनी गई।' : 'Language set to English.');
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
              <span>AIRWISE follows your device's Reduce Motion setting.</span>
            </div>
            <span className="meta-pill">
              {prefersReducedMotion ? 'Reduced motion on' : 'Standard motion'}
            </span>
          </div>
        </section>

        {/* Group 3: Default Planning Context */}
        <section className="settings-group" aria-labelledby="settings-planning-heading">
          <div className="settings-group-header">
            <span className="eyebrow">PLANNING DEFAULTS</span>
            <h2 id="settings-planning-heading" style={{ fontSize: 'var(--text-h3)', marginTop: '4px' }}>
              Your routine & budget
            </h2>
          </div>

          <div className="settings-row">
            <div className="field" style={{ flex: '1 1 220px' }}>
              <label className="field-label" htmlFor="settings-persona">What describes your day?</label>
              <select id="settings-persona" className="select" value={persona} onChange={(e) => setPersona(e.target.value as PersonaCode)}>
                <option value="resident">General resident</option>
                <option value="student_commuter">Student / commuter</option>
                <option value="outdoor_worker">Outdoor worker</option>
                <option value="caregiver">Parent / caregiver</option>
                <option value="household_cook">Household cook</option>
                <option value="older_adult">Older adult</option>
              </select>
            </div>
            <div className="field" style={{ flex: '1 1 220px' }}>
              <label className="field-label" htmlFor="settings-budget">Budget preference</label>
              <select id="settings-budget" className="select" value={budget} onChange={(e) => setBudget(e.target.value as BudgetCode)}>
                <option value="no_cost">Free options only</option>
                <option value="low_cost">Low-cost options</option>
                <option value="flexible">Any budget</option>
              </select>
            </div>
          </div>

          {aiUsage && (
            <div className="settings-row">
              <div className="settings-row-copy">
                <strong>AI explanations quota</strong>
                <span>
                  {aiUsage.ai_configured
                    ? `${aiUsage.remaining_today} of ${aiUsage.daily_limit} left today (resets ${formatIstTimestamp(aiUsage.reset_at_utc)}).`
                    : 'AI explanations disabled; deterministic ones have no limit.'}
                </span>
              </div>
              <span className="meta-pill">{aiUsage.used_today}/{aiUsage.daily_limit} used</span>
            </div>
          )}
        </section>

        {/* Group 4: Privacy & Data */}
        <section className="settings-group" aria-labelledby="settings-privacy-heading">
          <div className="settings-group-header">
            <span className="eyebrow">PRIVACY & DATA</span>
            <h2 id="settings-privacy-heading" style={{ fontSize: 'var(--text-h3)', marginTop: '4px' }}>
              Export, clear, or delete account
            </h2>
          </div>

          <div className="settings-row">
            <div className="settings-row-copy">
              <strong>Export your data (JSON)</strong>
              <span>Download your {user ? 'account' : 'device'} checks, plans, and preferences.</span>
            </div>
            <button type="button" className="btn btn--secondary btn--sm" onClick={handleExportData}>
              <Icon name="download" size={14} /> Export
            </button>
          </div>

          <div className="settings-row">
            <div className="settings-row-copy">
              <strong>Delete saved checks</strong>
              <span>{user ? 'Remove all saved checks from your account.' : 'Remove all saved checks from this browser.'}</span>
            </div>
            <button type="button" className="btn btn--danger btn--sm" onClick={() => setConfirmClearOpen(true)}>
              <Icon name="trash" size={14} /> {user ? 'Clear account checks' : 'Clear device checks'}
            </button>
          </div>

          <div className="settings-row">
            <div className="settings-row-copy">
              <strong>Delete account</strong>
              <span>
                {user
                  ? liveConfigured
                    ? 'Permanently delete your account, data, and sign-in.'
                    : 'Account deletion needs a configured backend.'
                  : 'Sign in to delete an account. Device data cleared above.'}
              </span>
            </div>
            {user ? (
              <button
                type="button"
                className="btn btn--danger btn--sm"
                disabled={!liveConfigured || deletingAccount}
                onClick={() => { setDeleteAccountError(''); setConfirmDeleteAccountOpen(true); }}
              >
                <Icon name="trash" size={14} /> Delete account
              </button>
            ) : (
              <span className="meta-pill">REQUIRES ACCOUNT</span>
            )}
          </div>

          {cloudError && user && <div className="settings-row" role="alert"><span className="settings-error-message">{cloudError}</span></div>}
          {deleteAccountError && <div className="settings-row" role="alert"><span className="settings-error-message">{deleteAccountError}</span></div>}
          {deleteAccountSuccess && <div className="settings-row" role="status"><span className="settings-success-message">{deleteAccountSuccess}</span></div>}
        </section>
      </div>

      <ConfirmDialog
        open={confirmClearOpen}
        title={user ? 'Clear all account checks?' : 'Clear all device checks?'}
        description={user ? 'Removes all saved checks from your account.' : 'Removes all saved checks from this browser.'}
        confirmLabel="Clear all"
        danger
        onConfirm={() => { if (user) { void clearCloudAirChecks(); } else { clearLocalChecks(); } setConfirmClearOpen(false); }}
        onCancel={() => setConfirmClearOpen(false)}
      />
      <ConfirmDialog
        open={confirmDeleteAccountOpen}
        title="Permanently delete this account?"
        description="Cannot be undone. Removes account data and sign-in. Device data is separate."
        confirmLabel="Delete account permanently"
        danger
        busy={deletingAccount}
        onConfirm={() => void handleDeleteAccount()}
        onCancel={() => setConfirmDeleteAccountOpen(false)}
      >
        {(deleteAccountError || cloudError) && <p className="settings-error-message" role="alert">{deleteAccountError || cloudError}</p>}
      </ConfirmDialog>
    </div>
  );
}
