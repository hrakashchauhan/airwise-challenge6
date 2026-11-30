import { useEffect, useState, type FormEvent } from 'react';
import { SignIn, SignUp } from '@clerk/react';
import { api } from '../api';
import { useAuth } from '../app/AuthContext';
import { RouteLink, useRouter } from '../app/router';
import { Icon } from '../components/Icon';
import { PasswordField } from '../components/Primitives';
import { validateEmailAddress, validatePasswordStrength } from '../domain/validation';
import {
  getSupabaseClient,
  parseAuthCallbackState,
  signInWithGoogleOAuth,
} from '../supabase';

export function AuthPage() {
  const { route, search, hash, navigate, getReturnToParam } = useRouter();
  const {
    supabaseConfigured,
    user,
    authLoading,
    recoveryMode,
    setDisplayName,
    clearRecoveryMode,
  } = useAuth();

  const returnTo = getReturnToParam();
  const callbackState = parseAuthCallbackState(search, hash);

  const [nameInput, setNameInput] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmNewPassword, setConfirmNewPassword] = useState('');

  const [submitting, setSubmitting] = useState(false);
  const [oauthStarting, setOauthStarting] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');
  const [statusMsg, setStatusMsg] = useState('');
  const [verificationPending, setVerificationPending] = useState(false);

  // Reset transient feedback and sensitive password fields when switching auth routes
  useEffect(() => {
    setErrorMsg('');
    setStatusMsg('');
    setVerificationPending(false);
    setPassword('');
    setConfirmPassword('');
    setNewPassword('');
    setConfirmNewPassword('');
  }, [route]);

  // Redirect signed-in user away from login/signup/callback once authenticated (unless resetting password)
  useEffect(() => {
    if (authLoading) return;
    if (route === 'auth-callback') {
      if (callbackState.errorCode || callbackState.errorDescription) {
        return;
      }
      if (recoveryMode || callbackState.type === 'recovery') {
        navigate('/auth/reset-password', { replace: true });
        return;
      }
      if (user) {
        navigate(callbackState.nextPath || '/', { replace: true });
      }
      return;
    }

    if (user && (route === 'auth-login' || route === 'auth-signup')) {
      navigate(returnTo, { replace: true });
    }
  }, [
    authLoading,
    callbackState.errorCode,
    callbackState.errorDescription,
    callbackState.nextPath,
    callbackState.type,
    navigate,
    recoveryMode,
    returnTo,
    route,
    user,
  ]);

  const clerkConfigured = Boolean(import.meta.env.VITE_CLERK_PUBLISHABLE_KEY?.trim());
  const googleOAuthEnabled = import.meta.env.VITE_SUPABASE_GOOGLE_ENABLED === 'true';

  if (!clerkConfigured && !supabaseConfigured) {
    return (
      <div className="auth-stage">
        <section className="auth-sheet" aria-labelledby="auth-unconfigured-heading">
          <span className="eyebrow">ACCOUNT AUTHENTICATION</span>
          <h1 id="auth-unconfigured-heading" style={{ fontSize: 'var(--text-h2)' }}>
            Authentication is not configured in this build
          </h1>
          <p className="text-secondary" style={{ fontSize: 'var(--text-body-sm)' }}>
            Sign up, login, Google OAuth, and password recovery require configured authentication
            environment variables in this build. All public air-quality, location exploration, and
            daily planning features remain available in guest mode.
          </p>
          <div>
            <RouteLink to="/" className="btn btn--primary">
              Continue in guest mode
            </RouteLink>
          </div>
        </section>
      </div>
    );
  }

  if (clerkConfigured && (route === 'auth-login' || route === 'auth-signup')) {
    return (
      <div className="auth-stage">
        <section className="auth-sheet" aria-labelledby="auth-sheet-heading">
          <h1 id="auth-sheet-heading" className="sr-only">
            {route === 'auth-signup' ? 'Create an AIRWISE account' : 'Sign in to AIRWISE'}
          </h1>
          {route === 'auth-signup' ? (
            <SignUp
              routing="path"
              path="/auth/signup"
              signInUrl={`/auth/login?returnTo=${encodeURIComponent(returnTo)}`}
              fallbackRedirectUrl={returnTo}
            />
          ) : (
            <SignIn
              routing="path"
              path="/auth/login"
              signUpUrl={`/auth/signup?returnTo=${encodeURIComponent(returnTo)}`}
              fallbackRedirectUrl={returnTo}
            />
          )}
        </section>
      </div>
    );
  }

  // OAuth / Email Callback Screen
  if (route === 'auth-callback') {
    const hasError = Boolean(callbackState.errorCode || callbackState.errorDescription);
    return (
      <div className="auth-stage">
        <section className="auth-sheet" aria-labelledby="callback-heading">
          <span className="eyebrow">AUTHENTICATION CALLBACK</span>
          <h1 id="callback-heading" style={{ fontSize: 'var(--text-h2)' }}>
            {hasError
              ? callbackState.isExpiredOrInvalidLink
                ? 'This verification or recovery link has expired'
                : 'Sign-in could not be completed'
              : 'Completing sign-in…'}
          </h1>
          <p className="text-secondary" style={{ fontSize: 'var(--text-body-sm)' }}>
            {hasError
              ? callbackState.errorDescription ||
                'The authentication request was cancelled, expired, or blocked by provider configuration.'
              : 'Verifying your session with Supabase Auth. You will be redirected shortly.'}
          </p>
          <div style={{ display: 'flex', gap: '10px', flexWrap: 'wrap' }}>
            {callbackState.isExpiredOrInvalidLink && (
              <RouteLink to="/auth/forgot-password" className="btn btn--primary">
                Request a new reset link
              </RouteLink>
            )}
            <RouteLink to="/auth/login" className="btn btn--secondary">
              Return to sign in
            </RouteLink>
            <RouteLink to="/" className="btn btn--ghost">
              Continue as guest
            </RouteLink>
          </div>
        </section>
      </div>
    );
  }

  const handleGoogleSignIn = async () => {
    if (oauthStarting || submitting) return;
    setErrorMsg('');
    setStatusMsg('');
    setOauthStarting(true);
    try {
      const { errorMessage } = await signInWithGoogleOAuth(returnTo);
      if (errorMessage) {
        setErrorMsg(errorMessage);
      }
    } finally {
      setOauthStarting(false);
    }
  };

  const handleLoginSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (submitting || oauthStarting) return;
    setErrorMsg('');
    setStatusMsg('');

    const emailErr = validateEmailAddress(email);
    if (emailErr) {
      setErrorMsg(emailErr);
      return;
    }
    const pwErr = validatePasswordStrength(password, 'login');
    if (pwErr) {
      setErrorMsg(pwErr);
      return;
    }

    const client = getSupabaseClient();
    if (!client) return;

    setSubmitting(true);
    try {
      const { error } = await client.auth.signInWithPassword({
        email: email.trim(),
        password,
      });
      if (error) {
        setErrorMsg(error.message);
        return;
      }
      setPassword('');
      setStatusMsg('Signed in successfully.');
      navigate(returnTo, { replace: true });
    } finally {
      setSubmitting(false);
    }
  };

  const handleSignupSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (submitting || oauthStarting) return;
    setErrorMsg('');
    setStatusMsg('');

    const emailErr = validateEmailAddress(email);
    if (emailErr) {
      setErrorMsg(emailErr);
      return;
    }
    const pwErr = validatePasswordStrength(password, 'signup');
    if (pwErr) {
      setErrorMsg(pwErr);
      return;
    }
    if (password !== confirmPassword) {
      setErrorMsg('Passwords do not match.');
      return;
    }

    const client = getSupabaseClient();
    if (!client) return;

    setSubmitting(true);
    try {
      const trimmedName = nameInput.trim().slice(0, 80);
      const { data, error } = await client.auth.signUp({
        email: email.trim(),
        password,
        options: {
          emailRedirectTo: `${window.location.origin}/auth/callback?next=${encodeURIComponent(returnTo)}`,
          ...(trimmedName ? { data: { display_name: trimmedName } } : {}),
        },
      });
      if (error) {
        setErrorMsg(error.message);
        return;
      }
      setPassword('');
      setConfirmPassword('');

      if (data.session) {
        if (trimmedName) {
          setDisplayName(trimmedName);
          void api.me.updateProfile({ display_name: trimmedName, onboarding_completed: true }).catch(() => undefined);
        }
        setStatusMsg('Account created and signed in.');
        navigate(returnTo, { replace: true });
      } else {
        setVerificationPending(true);
        setStatusMsg(
          'Verification pending: open the confirmation link sent to your email before signing in.',
        );
      }
    } finally {
      setSubmitting(false);
    }
  };

  const handleForgotSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (submitting) return;
    setErrorMsg('');
    setStatusMsg('');

    const emailErr = validateEmailAddress(email);
    if (emailErr) {
      setErrorMsg(emailErr);
      return;
    }

    const client = getSupabaseClient();
    if (!client) return;

    setSubmitting(true);
    try {
      const { error } = await client.auth.resetPasswordForEmail(email.trim(), {
        redirectTo: `${window.location.origin}/auth/reset-password`,
      });
      if (error) {
        setErrorMsg(error.message);
        return;
      }
      setStatusMsg('If an account matches this email, a password reset link has been sent.');
    } finally {
      setSubmitting(false);
    }
  };

  const handleResetPasswordSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (submitting) return;
    setErrorMsg('');
    setStatusMsg('');

    const pwErr = validatePasswordStrength(newPassword, 'reset');
    if (pwErr) {
      setErrorMsg(pwErr);
      return;
    }
    if (newPassword !== confirmNewPassword) {
      setErrorMsg('Passwords do not match.');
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
      setConfirmNewPassword('');
      clearRecoveryMode();
      setStatusMsg('Password updated. You can now continue to AIRWISE.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="auth-stage">
      <section className="auth-sheet" aria-labelledby="auth-sheet-heading">
        {/* Route Mode Switcher */}
        <div className="segmented" role="tablist" aria-label="Account access mode">
          <button
            type="button"
            role="tab"
            aria-selected={route === 'auth-login'}
            className={`segmented-btn ${route === 'auth-login' ? 'is-active' : ''}`}
            onClick={() => navigate(`/auth/login?returnTo=${encodeURIComponent(returnTo)}`)}
          >
            Log in
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={route === 'auth-signup'}
            className={`segmented-btn ${route === 'auth-signup' ? 'is-active' : ''}`}
            onClick={() => navigate(`/auth/signup?returnTo=${encodeURIComponent(returnTo)}`)}
          >
            Create account
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={route === 'auth-forgot' || route === 'auth-reset'}
            className={`segmented-btn ${
              route === 'auth-forgot' || route === 'auth-reset' ? 'is-active' : ''
            }`}
            onClick={() => navigate('/auth/forgot-password')}
          >
            Forgot password
          </button>
        </div>

        {route === 'auth-login' && (
          <>
            <div style={{ display: 'grid', gap: '6px' }}>
              <h1 id="auth-sheet-heading" style={{ fontSize: 'var(--text-h1)' }}>
                Welcome back
              </h1>
              <p className="text-secondary" style={{ fontSize: 'var(--text-body-sm)' }}>
                Sign in to access your synced air checks, saved plans, and 7/30-day reports. Guest
                features remain open without an account.
              </p>
            </div>

            {googleOAuthEnabled && (
              <>
                <button
                  type="button"
                  className="btn btn--secondary"
                  disabled={oauthStarting || submitting}
                  onClick={() => void handleGoogleSignIn()}
                >
                  <Icon name="user" size={16} />
                  <span>{oauthStarting ? 'Redirecting to Google…' : 'Continue with Google'}</span>
                </button>
                <div className="auth-divider">or with email</div>
              </>
            )}

            <form onSubmit={(e) => void handleLoginSubmit(e)} style={{ display: 'grid', gap: 'var(--space-4)' }} noValidate>
              <div className="field">
                <label className="field-label" htmlFor="login-email">
                  Email address
                </label>
                <input
                  id="login-email"
                  type="email"
                  className="input"
                  required
                  autoComplete="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="name@example.com"
                />
              </div>

              <PasswordField
                id="login-password"
                label="Password"
                required
                autoComplete="current-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Enter your password"
              />

              <button type="submit" className="btn btn--primary" disabled={submitting || oauthStarting}>
                {submitting ? 'Signing in…' : 'Log in'}
              </button>
            </form>
          </>
        )}

        {route === 'auth-signup' && (
          <>
            <div style={{ display: 'grid', gap: '6px' }}>
              <h1 id="auth-sheet-heading" style={{ fontSize: 'var(--text-h1)' }}>
                Create your AIRWISE account
              </h1>
              <p className="text-secondary" style={{ fontSize: 'var(--text-body-sm)' }}>
                Supabase generates your private account identifier automatically. Email verification
                is required before new email accounts can sign in.
              </p>
            </div>

            {googleOAuthEnabled && (
              <>
                <button
                  type="button"
                  className="btn btn--secondary"
                  disabled={oauthStarting || submitting}
                  onClick={() => void handleGoogleSignIn()}
                >
                  <Icon name="user" size={16} />
                  <span>{oauthStarting ? 'Redirecting to Google…' : 'Continue with Google'}</span>
                </button>
                <div className="auth-divider">or register with email</div>
              </>
            )}

            <form onSubmit={(e) => void handleSignupSubmit(e)} style={{ display: 'grid', gap: 'var(--space-4)' }} noValidate>
              <div className="field">
                <label className="field-label" htmlFor="signup-name">
                  Display name (optional)
                </label>
                <input
                  id="signup-name"
                  type="text"
                  className="input"
                  maxLength={80}
                  autoComplete="name"
                  value={nameInput}
                  onChange={(e) => setNameInput(e.target.value)}
                  placeholder="How should AIRWISE greet you?"
                />
              </div>

              <div className="field">
                <label className="field-label" htmlFor="signup-email">
                  Email address
                </label>
                <input
                  id="signup-email"
                  type="email"
                  className="input"
                  required
                  autoComplete="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="name@example.com"
                />
              </div>

              <PasswordField
                id="signup-password"
                label="Password"
                required
                minLength={8}
                autoComplete="new-password"
                hint="At least 8 characters."
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="At least 8 characters"
              />

              <PasswordField
                id="signup-confirm-password"
                label="Confirm password"
                required
                minLength={8}
                autoComplete="new-password"
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                placeholder="Repeat password"
              />

              <button type="submit" className="btn btn--primary" disabled={submitting || oauthStarting}>
                {submitting ? 'Creating account…' : 'Create account'}
              </button>
            </form>
          </>
        )}

        {route === 'auth-forgot' && (
          <>
            <div style={{ display: 'grid', gap: '6px' }}>
              <h1 id="auth-sheet-heading" style={{ fontSize: 'var(--text-h1)' }}>
                Reset your password
              </h1>
              <p className="text-secondary" style={{ fontSize: 'var(--text-body-sm)' }}>
                Enter your email address and AIRWISE will request a password recovery link through
                Supabase Auth.
              </p>
            </div>

            <form onSubmit={(e) => void handleForgotSubmit(e)} style={{ display: 'grid', gap: 'var(--space-4)' }} noValidate>
              <div className="field">
                <label className="field-label" htmlFor="reset-email">
                  Email address
                </label>
                <input
                  id="reset-email"
                  type="email"
                  className="input"
                  required
                  autoComplete="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="name@example.com"
                />
              </div>

              <button type="submit" className="btn btn--primary" disabled={submitting}>
                {submitting ? 'Sending…' : 'Send reset link'}
              </button>
            </form>
          </>
        )}

        {route === 'auth-reset' && (
          <>
            <div style={{ display: 'grid', gap: '6px' }}>
              <h1 id="auth-sheet-heading" style={{ fontSize: 'var(--text-h1)' }}>
                Choose a new password
              </h1>
              <p className="text-secondary" style={{ fontSize: 'var(--text-body-sm)' }}>
                {callbackState.isExpiredOrInvalidLink
                  ? 'This password reset link is invalid or has expired. Request a fresh link below.'
                  : 'Enter and confirm your new password (at least 8 characters).'}
              </p>
            </div>

            {callbackState.isExpiredOrInvalidLink ? (
              <RouteLink to="/auth/forgot-password" className="btn btn--primary">
                Request new reset link
              </RouteLink>
            ) : (
              <form onSubmit={(e) => void handleResetPasswordSubmit(e)} style={{ display: 'grid', gap: 'var(--space-4)' }} noValidate>
                <PasswordField
                  id="new-reset-password"
                  label="New password"
                  required
                  minLength={8}
                  autoComplete="new-password"
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                  placeholder="At least 8 characters"
                />

                <PasswordField
                  id="confirm-reset-password"
                  label="Confirm new password"
                  required
                  minLength={8}
                  autoComplete="new-password"
                  value={confirmNewPassword}
                  onChange={(e) => setConfirmNewPassword(e.target.value)}
                  placeholder="Repeat new password"
                />

                <button type="submit" className="btn btn--primary" disabled={submitting}>
                  {submitting ? 'Updating…' : 'Update password'}
                </button>
              </form>
            )}
          </>
        )}

        {errorMsg && (
          <div className="status-banner status-banner--danger" role="alert">
            <span>{errorMsg}</span>
          </div>
        )}

        {statusMsg && (
          <div
            className={`status-banner ${
              verificationPending ? 'status-banner--info' : 'status-banner--success'
            }`}
            role="status"
          >
            <span>{statusMsg}</span>
          </div>
        )}

        <div
          style={{
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            flexWrap: 'wrap',
            gap: '8px',
            paddingTop: 'var(--space-2)',
            borderTop: '1px solid var(--color-divider)',
            fontSize: 'var(--text-caption)',
          }}
        >
          <RouteLink to="/">Continue in guest mode</RouteLink>
          {route !== 'auth-login' && <RouteLink to="/auth/login">Return to log in</RouteLink>}
        </div>
      </section>
    </div>
  );
}
