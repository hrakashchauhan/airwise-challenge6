import { useState, type FormEvent } from 'react';
import { getSupabaseClient, isSupabaseConfigured, type User } from '../supabase';

type AuthMode = 'login' | 'signup' | 'reset';

type AccountSectionProps = {
  user: User | null;
  authLoading: boolean;
  recoveryMode: boolean;
  displayName: string;
  onDisplayNameChange: (value: string) => void;
  onSaveCloudProfile: () => Promise<void>;
  onSignOut: () => Promise<void>;
  onClearRecovery: () => void;
  localSavedCount: number;
  onImportLocalChecks: () => Promise<void>;
};

export function AccountSection({
  user,
  authLoading,
  recoveryMode,
  displayName,
  onDisplayNameChange,
  onSaveCloudProfile,
  onSignOut,
  onClearRecovery,
  localSavedCount,
  onImportLocalChecks,
}: AccountSectionProps) {
  const [authMode, setAuthMode] = useState<AuthMode>('login');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [statusMsg, setStatusMsg] = useState('');
  const [errorMsg, setErrorMsg] = useState('');

  if (!isSupabaseConfigured()) {
    return (
      <div className="unavailable-card">
        <span className="eyebrow">ACCOUNT FEATURES</span>
        <p>
          Sign up, login, cloud sync and account deletion aren’t available in this build because the verified
          authentication and account API aren’t configured.
        </p>
      </div>
    );
  }

  if (authLoading) {
    return (
      <div className="account-card" aria-live="polite">
        <span className="eyebrow">ACCOUNT SESSION</span>
        <p>Checking session status…</p>
      </div>
    );
  }

  const handleAuthSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (submitting) return;
    setErrorMsg('');
    setStatusMsg('');

    const client = getSupabaseClient();
    if (!client) return;

    const cleanEmail = email.trim();
    if (!cleanEmail) {
      setErrorMsg('Please enter an email address.');
      return;
    }

    setSubmitting(true);
    try {
      if (authMode === 'signup') {
        if (password.length < 8) {
          setErrorMsg('Password must be at least 8 characters.');
          return;
        }
        if (password !== confirmPassword) {
          setErrorMsg('Passwords do not match.');
          return;
        }
        const { data, error } = await client.auth.signUp({
          email: cleanEmail,
          password,
          options: { emailRedirectTo: window.location.origin },
        });
        if (error) {
          setErrorMsg(error.message);
          return;
        }
        if (data.session) {
          setStatusMsg('Account created and signed in.');
        } else {
          setStatusMsg(
            'Verification pending: please open the confirmation link sent to your email before logging in.',
          );
        }
        setPassword('');
        setConfirmPassword('');
      } else if (authMode === 'login') {
        if (!password) {
          setErrorMsg('Please enter your password.');
          return;
        }
        const { error } = await client.auth.signInWithPassword({
          email: cleanEmail,
          password,
        });
        if (error) {
          setErrorMsg(error.message);
          return;
        }
        setPassword('');
        setStatusMsg('Signed in successfully.');
      } else {
        const { error } = await client.auth.resetPasswordForEmail(cleanEmail, {
          redirectTo: window.location.origin,
        });
        if (error) {
          setErrorMsg(error.message);
          return;
        }
        setStatusMsg('If an account matches this email, a password reset link has been sent.');
      }
    } finally {
      setSubmitting(false);
    }
  };

  const handlePasswordUpdate = async (e: FormEvent) => {
    e.preventDefault();
    if (submitting) return;
    setErrorMsg('');
    setStatusMsg('');
    if (newPassword.length < 8) {
      setErrorMsg('New password must be at least 8 characters.');
      return;
    }
    const client = getSupabaseClient();
    if (!client) return;
    setSubmitting(true);
    try {
      const { error } = await client.auth.updateUser({ password: newPassword });
      if (error) {
        setErrorMsg(error.message);
        return;
      }
      setNewPassword('');
      onClearRecovery();
      setStatusMsg('Password updated.');
    } finally {
      setSubmitting(false);
    }
  };

  if (user) {
    return (
      <div className="account-card">
        <div className="account-head">
          <div>
            <span className="eyebrow">SIGNED-IN ACCOUNT</span>
            <h3>{user.email || 'Authenticated user'}</h3>
          </div>
          <button type="button" className="text-button danger-text" onClick={() => void onSignOut()}>
            Log out
          </button>
        </div>
        <p className="account-note">
          Your saved air checks, plans, and preferences are linked to your account under row-level security.
        </p>

        <div className="account-field">
          <label htmlFor="cloud-display-name">Display name (optional, max 80 chars)</label>
          <div className="account-inline">
            <input
              id="cloud-display-name"
              maxLength={80}
              value={displayName}
              onChange={(e) => onDisplayNameChange(e.target.value)}
              placeholder="Optional name"
            />
            <button
              type="button"
              className="primary-button"
              onClick={() => void onSaveCloudProfile()}
            >
              Save profile &amp; preferences
            </button>
          </div>
        </div>

        {localSavedCount > 0 && (
          <div className="import-banner">
            <span>
              You have {localSavedCount} guest air {localSavedCount === 1 ? 'check' : 'checks'} saved on this device.
              Import them to your account only if you choose to.
            </span>
            <button type="button" className="text-button" onClick={() => void onImportLocalChecks()}>
              Import device checks
            </button>
          </div>
        )}

        {recoveryMode && (
          <form className="recovery-form" onSubmit={handlePasswordUpdate}>
            <label htmlFor="new-password">Set new password (recovery session)</label>
            <div className="account-inline">
              <input
                id="new-password"
                type="password"
                minLength={8}
                autoComplete="new-password"
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                placeholder="At least 8 characters"
              />
              <button type="submit" className="primary-button" disabled={submitting}>
                Update password
              </button>
            </div>
          </form>
        )}

        {errorMsg && <p className="account-error" role="alert">{errorMsg}</p>}
        {statusMsg && <p className="account-success" role="status">{statusMsg}</p>}
      </div>
    );
  }

  return (
    <div className="account-card">
      <span className="eyebrow">OPTIONAL CLOUD ACCOUNT</span>
      <h3>Sign in to sync checks and plans across devices</h3>
      <p className="account-note">
        Guest mode works without signing up. Email confirmation is required before new accounts can sign in.
      </p>

      <div className="auth-tabs" role="tablist" aria-label="Account actions">
        <button
          type="button"
          role="tab"
          aria-selected={authMode === 'login'}
          className={authMode === 'login' ? 'active' : ''}
          onClick={() => {
            setAuthMode('login');
            setErrorMsg('');
            setStatusMsg('');
          }}
        >
          Log in
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={authMode === 'signup'}
          className={authMode === 'signup' ? 'active' : ''}
          onClick={() => {
            setAuthMode('signup');
            setErrorMsg('');
            setStatusMsg('');
          }}
        >
          Create account
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={authMode === 'reset'}
          className={authMode === 'reset' ? 'active' : ''}
          onClick={() => {
            setAuthMode('reset');
            setErrorMsg('');
            setStatusMsg('');
          }}
        >
          Forgot password
        </button>
      </div>

      <form className="auth-form" onSubmit={handleAuthSubmit}>
        <label>
          Email address
          <input
            type="email"
            required
            autoComplete="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="you@example.com"
          />
        </label>

        {authMode !== 'reset' && (
          <label>
            Password
            <input
              type="password"
              required
              minLength={8}
              autoComplete={authMode === 'signup' ? 'new-password' : 'current-password'}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="At least 8 characters"
            />
          </label>
        )}

        {authMode === 'signup' && (
          <label>
            Confirm password
            <input
              type="password"
              required
              minLength={8}
              autoComplete="new-password"
              value={confirmPassword}
              onChange={(e) => setConfirmPassword(e.target.value)}
              placeholder="Repeat password"
            />
          </label>
        )}

        <button type="submit" className="primary-button" disabled={submitting}>
          {submitting
            ? 'Please wait…'
            : authMode === 'signup'
              ? 'Create account'
              : authMode === 'login'
                ? 'Log in'
                : 'Send reset link'}
        </button>
      </form>

      {errorMsg && <p className="account-error" role="alert">{errorMsg}</p>}
      {statusMsg && <p className="account-success" role="status">{statusMsg}</p>}
    </div>
  );
}
