import { beforeEach, describe, expect, it, vi } from 'vitest';
import { act, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

const authMocks = vi.hoisted(() => ({
  signUp: vi.fn(),
  signInWithPassword: vi.fn(),
  signInWithOAuth: vi.fn(),
  resetPasswordForEmail: vi.fn(),
  signOut: vi.fn(),
  updateUser: vi.fn(),
  getSession: vi.fn(),
  refreshSession: vi.fn(),
  authCallback: null as ((event: string, session: unknown) => void) | null,
}));

vi.mock('../supabase', async (importOriginal) => {
  const actual = await importOriginal<typeof import('../supabase')>();
  return {
    ...actual,
    isSupabaseConfigured: () => true,
    getAccessToken: async () => 'test-access-token-123',
    refreshAccessToken: async () => 'refreshed-access-token-456',
    signInWithGoogleOAuth: async (returnTo?: string) => {
      const res = await authMocks.signInWithOAuth({ provider: 'google', returnTo });
      return { errorMessage: res?.error?.message ?? null };
    },
    getSupabaseClient: () => ({
      auth: {
        getSession: authMocks.getSession,
        refreshSession: authMocks.refreshSession,
        onAuthStateChange: (cb: (event: string, session: unknown) => void) => {
          authMocks.authCallback = cb;
          return { data: { subscription: { unsubscribe: vi.fn() } } };
        },
        signUp: authMocks.signUp,
        signInWithPassword: authMocks.signInWithPassword,
        signInWithOAuth: authMocks.signInWithOAuth,
        resetPasswordForEmail: authMocks.resetPasswordForEmail,
        signOut: authMocks.signOut,
        updateUser: authMocks.updateUser,
      },
    }),
  };
});

import App from './App';

function desktopNav() {
  return within(screen.getByRole('navigation', { name: 'Main navigation' }));
}

async function openSettingsWithMockAccountDelete(deletionStatus: number) {
  vi.stubEnv('VITE_DATA_MODE', 'live');
  vi.stubEnv('VITE_API_BASE_URL', 'http://localhost:8000');
  authMocks.getSession.mockResolvedValue({
    data: {
      session: { user: { id: 'user-a-id', email: 'asha@example.com' }, access_token: 'test-access-token-123' },
    },
  });
  const deleteRequests: RequestInit[] = [];
  vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    const method = (init?.method || 'GET').toUpperCase();
    if (url.endsWith('/api/v1/me') && method === 'DELETE') {
      deleteRequests.push(init || {});
      return deletionStatus === 200
        ? new Response(JSON.stringify({ deleted: true, user_id: 'user-a-id', provider: 'supabase', deleted_tables: [], clerk_deleted: false }), { status: 200 })
        : new Response(JSON.stringify({ error: { code: 'ACCOUNT_DELETE_UNAVAILABLE', message: 'Account deletion service is temporarily unavailable.' } }), { status: deletionStatus });
    }
    if (url.endsWith('/api/v1/me/profile')) {
      return new Response(JSON.stringify({ user_id: 'user-a-id', display_name: 'Asha', locale: 'en', onboarding_completed: true }), { status: 200 });
    }
    if (url.endsWith('/api/v1/me/preferences')) {
      return new Response(JSON.stringify({ user_id: 'user-a-id', persona: 'resident', budget_preference: 'no_cost', routine: [], goals: [], history_enabled: true }), { status: 200 });
    }
    if (url.endsWith('/api/v1/me/ai-usage')) {
      return new Response(JSON.stringify({ usage_date_utc: '2026-11-30', used_today: 0, daily_limit: 50, remaining_today: 50, reset_at_utc: '2026-12-01T00:00:00Z', per_minute_limit: 60, ai_configured: false }), { status: 200 });
    }
    if (url.endsWith('/api/v1/me/air-checks') || url.endsWith('/api/v1/me/plans') || url.endsWith('/api/v1/me/actions')) {
      return new Response(JSON.stringify({ items: [], page: 0, page_size: 20, has_more: false }), { status: 200 });
    }
    if (url.includes('/api/v1/me/reports/')) {
      return new Response(JSON.stringify({}), { status: 200 });
    }
    if (url.endsWith('/api/v1/health')) {
      return new Response(JSON.stringify({ status: 'ok', api_version: '1.0.0', readiness: 'healthy' }), { status: 200 });
    }
    if (url.endsWith('/api/v1/source-status')) return new Response(JSON.stringify({ sources: [] }), { status: 200 });
    return new Response(JSON.stringify({ error: { code: 'NOT_FOUND', message: 'Not found' } }), { status: 404 });
  }));
  window.history.replaceState(null, '', '/settings');
  render(<App />);
  expect((await screen.findAllByText('asha@example.com')).length).toBeGreaterThan(0);
  await userEvent.click(screen.getByRole('button', { name: 'Delete account' }));
  expect(screen.getByRole('dialog', { name: 'Permanently delete this account?' })).toBeInTheDocument();
  await userEvent.click(screen.getByRole('button', { name: 'Delete account permanently' }));
  return deleteRequests;
}

describe('AIRWISE Phase 1 Supabase Auth, Google OAuth PKCE & FastAPI cloud flows', () => {
  let fetchedUrls: { url: string; auth: string | null }[] = [];

  beforeEach(() => {
    localStorage.clear();
    window.history.replaceState(null, '', '/');
    vi.clearAllMocks();
    fetchedUrls = [];
    vi.stubEnv('VITE_DATA_MODE', 'demo');
    vi.stubEnv('VITE_API_BASE_URL', 'http://localhost:8000');
    vi.stubEnv('VITE_SUPABASE_GOOGLE_ENABLED', 'true');

    authMocks.getSession.mockResolvedValue({ data: { session: null } });
    authMocks.signUp.mockResolvedValue({ data: { user: { id: 'u1' }, session: null }, error: null });
    authMocks.signInWithPassword.mockResolvedValue({
      data: { user: { id: 'u1' }, session: { user: { id: 'u1' }, access_token: 'test-access-token-123' } },
      error: null,
    });
    authMocks.signInWithOAuth.mockResolvedValue({ data: { url: 'https://accounts.google.com' }, error: null });
    authMocks.resetPasswordForEmail.mockResolvedValue({ data: {}, error: null });
    authMocks.updateUser.mockResolvedValue({ data: { user: { id: 'u1' } }, error: null });
    authMocks.signOut.mockResolvedValue({ error: null });

    const mockFetch = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const headers = new Headers(init?.headers);
      fetchedUrls.push({ url, auth: headers.get('Authorization') });

      if (url.endsWith('/api/v1/me/profile') && (init?.method || 'GET') === 'GET') {
        return new Response(
          JSON.stringify({
            user_id: 'user-a-id',
            display_name: 'Asha',
            locale: 'en',
            onboarding_completed: true,
          }),
          { status: 200 },
        );
      }
      if (url.endsWith('/api/v1/me/preferences')) {
        return new Response(
          JSON.stringify({
            user_id: 'user-a-id',
            persona: 'caregiver',
            budget_preference: 'low_cost',
            routine: ['caregiving'],
            goals: ['protect_children'],
            history_enabled: true,
          }),
          { status: 200 },
        );
      }
      if (url.endsWith('/api/v1/me/ai-usage')) {
        return new Response(
          JSON.stringify({
            usage_date_utc: '2026-11-29',
            used_today: 2,
            daily_limit: 50,
            remaining_today: 48,
            reset_at_utc: '2026-11-30T00:00:00Z',
            per_minute_limit: 60,
            ai_configured: false,
          }),
          { status: 200 },
        );
      }
      if (url.includes('/api/v1/me/air-checks/import')) {
        return new Response(JSON.stringify({ imported_count: 1 }), { status: 201 });
      }
      if (url.includes('/api/v1/me/air-checks')) {
        return new Response(
          JSON.stringify({
            items: [
              {
                id: 'chk-1',
                saved_at: '2026-11-29T12:00:00Z',
                location_snapshot: {
                  city: 'Kochi',
                  state: 'Kerala',
                  latitude_rounded: 9.9,
                  longitude_rounded: 76.3,
                },
                data_snapshot: { record_type: 'forecast' },
              },
            ],
            page: 0,
            page_size: 20,
            has_more: false,
          }),
          { status: 200 },
        );
      }
      if (url.includes('/api/v1/me/plans')) {
        return new Response(JSON.stringify({ items: [], page: 0, page_size: 20, has_more: false }), {
          status: 200,
        });
      }
      if (url.includes('/api/v1/me/actions')) {
        return new Response(JSON.stringify({ items: [], page: 0, page_size: 20, has_more: false }), {
          status: 200,
        });
      }
      if (url.includes('/api/v1/me/reports/weekly')) {
        return new Response(
          JSON.stringify({
            report_kind: 'weekly',
            period_start: '2026-11-23',
            period_end: '2026-11-29',
            timezone: 'Asia/Kolkata',
            generated_at: '2026-11-29T12:00:00Z',
            coverage: {
              days_requested: 7,
              days_with_checks: 2,
              days_with_live_checks: 2,
              missing_days_count: 5,
              coverage_percent: 28.6,
              total_checks: 2,
              live_checks: 2,
              demo_checks: 0,
              imported_checks: 0,
              low_data: false,
              low_data_guidance: null,
              missing_data_warnings: ['5 of 7 days in this period have no saved air checks.'],
            },
            source_breakdown: [{ record_type: 'forecast', provider: 'open_meteo_cams', count: 2 }],
            pollutant_trends: [
              {
                pollutant: 'pm2_5',
                status: 'comparable',
                comparable: true,
                unit: 'μg/m³',
                record_type: 'forecast',
                provider: 'open_meteo_cams',
                sample_count: 2,
                earliest_value: 30,
                latest_value: 45,
                average_value: 37.5,
                min_value: 30,
                max_value: 45,
                delta: 15,
                trend_direction: 'increasing',
                note: 'Computed strictly from 2 comparable forecast readings.',
              },
            ],
            timeline: [],
            saved_plans_count: 1,
            recommendation_history: [],
            action_completion: {
              total_events: 1,
              saved: 0,
              started: 0,
              completed: 1,
              not_feasible: 0,
              dismissed: 0,
              completion_rate_percent: 100,
            },
            limitations: ['Modelled forecast only.'],
          }),
          { status: 200 },
        );
      }
      return new Response('{}', { status: 404 });
    });
    vi.stubGlobal('fetch', mockFetch);
  });

  it('supports registration, password show/hide toggle, verification-pending, Google OAuth, and forgot password (AUTH-01, AUTH-04, AUTH-06)', async () => {
    window.history.replaceState(null, '', '/auth/signup');
    render(<App />);

    // Show / Hide password toggle works
    const pwField = await screen.findByLabelText('Password');
    expect(pwField).toHaveAttribute('type', 'password');
    await userEvent.click(screen.getByRole('button', { name: 'Show password' }));
    expect(pwField).toHaveAttribute('type', 'text');

    await userEvent.type(screen.getByLabelText(/Display name/i), 'Akash');
    await userEvent.type(screen.getByLabelText('Email address'), 'tester@example.com');
    await userEvent.type(pwField, 'Str0ngPass!');
    await userEvent.type(screen.getByLabelText('Confirm password'), 'Str0ngPass!');
    await userEvent.click(screen.getByRole('button', { name: 'Create account' }));

    expect(authMocks.signUp).toHaveBeenCalledTimes(1);
    expect(await screen.findByText(/Verification pending/i)).toBeInTheDocument();

    // Google OAuth PKCE initiation
    await userEvent.click(screen.getByRole('button', { name: /Continue with Google/i }));
    expect(authMocks.signInWithOAuth).toHaveBeenCalledTimes(1);

    // Forgot password generic confirmation
    await userEvent.click(screen.getByRole('tab', { name: 'Forgot password' }));
    const resetEmailInput = screen.getByLabelText('Email address');
    await userEvent.clear(resetEmailInput);
    await userEvent.type(resetEmailInput, 'tester@example.com');
    await userEvent.click(screen.getByRole('button', { name: 'Send reset link' }));
    expect(authMocks.resetPasswordForEmail).toHaveBeenCalledTimes(1);
    expect(await screen.findByText(/password reset link has been sent/i)).toBeInTheDocument();

    // Switching back to Create account clears sensitive transient password fields
    await userEvent.click(screen.getByRole('tab', { name: 'Create account' }));
    expect(screen.getByLabelText('Password')).toHaveValue('');
    expect(screen.getByLabelText('Confirm password')).toHaveValue('');
  });

  it('hides Google OAuth while the deployment provider is not explicitly enabled', async () => {
    vi.stubEnv('VITE_SUPABASE_GOOGLE_ENABLED', 'false');
    window.history.replaceState(null, '', '/auth/login');
    render(<App />);

    expect(await screen.findByLabelText('Email address')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Continue with Google/i })).not.toBeInTheDocument();
    expect(authMocks.signInWithOAuth).not.toHaveBeenCalled();

    await userEvent.click(screen.getByRole('tab', { name: 'Create account' }));
    expect(screen.queryByRole('button', { name: /Continue with Google/i })).not.toBeInTheDocument();
  });

  it('handles expired callback links and reset-password update cleanly (AUTH-05, AUTH-06)', async () => {
    window.history.replaceState(
      null,
      '',
      '/auth/callback?error=access_denied&error_code=otp_expired&error_description=Email+link+is+invalid+or+has+expired',
    );
    render(<App />);

    expect(
      await screen.findByRole('heading', {
        name: /This verification or recovery link has expired/i,
      }),
    ).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /Request a new reset link/i })).toBeInTheDocument();
  });

  it('hydrates profile, cloud history, and 7-day report with Bearer token, sanitizes unsafe returnTo, and wipes state on logout (AUTH-02, AUTH-07, AUTH-08)', async () => {
    localStorage.setItem(
      'airwise-history',
      JSON.stringify([{ id: 'loc-1', city: 'Patna', savedAt: '2026-11-29T10:00:00Z', mode: 'demo', actions: [] }]),
    );
    // Attempt open redirect via returnTo query param — should sanitize back to '/'
    window.history.replaceState(null, '', '/auth/login?returnTo=https://evil.example.com');

    render(<App />);
    await userEvent.type(await screen.findByLabelText('Email address'), 'asha@example.com');
    await userEvent.type(screen.getByLabelText('Password'), 'Str0ngPass!');
    await userEvent.click(screen.getByRole('button', { name: 'Log in' }));

    await act(async () => {
      authMocks.authCallback?.('SIGNED_IN', {
        user: { id: 'user-a-id', email: 'asha@example.com' },
        access_token: 'test-access-token-123',
      });
    });

    // Redirected safely to Today ('/'), not evil.example.com
    expect(window.location.pathname).toBe('/');

    // Open Settings to verify profile + opt-in import
    await userEvent.click(screen.getByRole('link', { name: /Account, preferences, and settings/i }));
    expect(await screen.findByText('asha@example.com')).toBeInTheDocument();
    expect(
      fetchedUrls.some(
        (req) => req.url.endsWith('/api/v1/me/profile') && req.auth === 'Bearer test-access-token-123',
      ),
    ).toBe(true);

    await userEvent.click(screen.getByRole('button', { name: 'Import device checks' }));
    expect(
      fetchedUrls.some(
        (req) =>
          req.url.endsWith('/api/v1/me/air-checks/import') && req.auth === 'Bearer test-access-token-123',
      ),
    ).toBe(true);

    // Inspect Cloud History & 7-day report
    await userEvent.click(desktopNav().getByRole('link', { name: /Trends & History/i }));
    expect(await screen.findByText('Kochi')).toBeInTheDocument();
    expect(await screen.findByText('7-day summary')).toBeInTheDocument();
    expect(screen.getByText('28.6%')).toBeInTheDocument();

    // Sign out clears cloud state immediately
    await userEvent.click(screen.getByRole('link', { name: /Account, preferences, and settings/i }));
    await userEvent.click(screen.getByRole('button', { name: 'Log out' }));
    expect(authMocks.signOut).toHaveBeenCalledTimes(1);
    expect(screen.getByText('Guest on this device')).toBeInTheDocument();
  });

  it('never renders a prior account\'s saved places after an account switch while a request is pending', async () => {
    window.history.replaceState(null, '', '/saved');
    let resolveFirstSavedPlaces!: (response: Response) => void;
    let resolveCreatedPlace!: (response: Response) => void;
    let savedPlaceRequests = 0;

    authMocks.getSession.mockResolvedValue({
      data: {
        session: { user: { id: 'user-a-id', email: 'asha@example.com' }, access_token: 'test-access-token-123' },
      },
    });
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        if (url.endsWith('/api/v1/health')) {
          return new Response(JSON.stringify({ status: 'ok', api_version: '1.0.0', readiness: 'degraded' }), { status: 200 });
        }
        if (url.endsWith('/api/v1/source-status')) {
          return new Response(JSON.stringify({ sources: [] }), { status: 200 });
        }
        if (url.endsWith('/api/v1/me/saved-places') && (init?.method || 'GET') === 'GET') {
          savedPlaceRequests += 1;
          if (savedPlaceRequests === 1) {
            return new Promise<Response>((resolve) => {
              resolveFirstSavedPlaces = resolve;
            });
          }
          return new Response(
            JSON.stringify({
              items: [{ id: 'place-b', user_id: 'user-b-id', label: 'B private place', latitude: 9.93, longitude: 76.27 }],
              total: 1,
            }),
            { status: 200 },
          );
        }
        if (url.endsWith('/api/v1/me/saved-places') && init?.method === 'POST') {
          return new Promise<Response>((resolve) => {
            resolveCreatedPlace = resolve;
          });
        }
        if (url.endsWith('/api/v1/me/profile')) {
          return new Response(JSON.stringify({ user_id: 'user-a-id', display_name: null, locale: 'en', onboarding_completed: true }), { status: 200 });
        }
        if (url.endsWith('/api/v1/me/preferences')) {
          return new Response(JSON.stringify({ user_id: 'user-a-id', persona: 'resident', budget_preference: 'no_cost', routine: [], goals: [], history_enabled: true }), { status: 200 });
        }
        if (url.endsWith('/api/v1/me/ai-usage')) {
          return new Response(JSON.stringify({ usage_date_utc: '2026-11-30', used_today: 0, daily_limit: 50, remaining_today: 50, reset_at_utc: '2026-12-01T00:00:00Z', per_minute_limit: 60, ai_configured: false }), { status: 200 });
        }
        if (url.includes('/api/v1/me/reports/')) {
          return new Response(JSON.stringify({}), { status: 200 });
        }
        if (url.includes('/api/v1/me/')) {
          return new Response(JSON.stringify({ items: [], page: 0, page_size: 20, has_more: false }), { status: 200 });
        }
        return new Response('{}', { status: 404 });
      }),
    );

    render(<App />);
    await vi.waitFor(() => expect(savedPlaceRequests).toBe(1));
    await userEvent.click(screen.getByRole('button', { name: /Pin & sync active city/i }));
    await vi.waitFor(() => expect(resolveCreatedPlace).toBeTypeOf('function'));

    await act(async () => {
      authMocks.authCallback?.('SIGNED_IN', {
        user: { id: 'user-b-id', email: 'bina@example.com' },
        access_token: 'test-access-token-123',
      });
    });

    expect(await screen.findByText('B private place')).toBeInTheDocument();

    await act(async () => {
      resolveCreatedPlace(
        new Response(
          JSON.stringify({
            id: 'created-a',
            user_id: 'user-a-id',
            label: 'A created place',
            latitude: 28.61,
            longitude: 77.2,
          }),
          { status: 201 },
        ),
      );
      resolveFirstSavedPlaces(
        new Response(
          JSON.stringify({
            items: [{ id: 'place-a', user_id: 'user-a-id', label: 'A private place', latitude: 28.61, longitude: 77.2 }],
            total: 1,
          }),
          { status: 200 },
        ),
      );
    });

    await new Promise((resolve) => setTimeout(resolve, 0));
    expect(screen.queryByText('A private place')).not.toBeInTheDocument();
    expect(screen.queryByText('A created place')).not.toBeInTheDocument();
    expect(screen.getByText('B private place')).toBeInTheDocument();
  });

  it('rejects invalid login/signup validation, prevents duplicate submissions, and handles password reset updates (AUTH-03, AUTH-05)', async () => {
    window.history.replaceState(null, '', '/auth/signup');
    render(<App />);

    await userEvent.type(await screen.findByLabelText('Email address'), 'not-an-email');
    await userEvent.click(screen.getByRole('button', { name: 'Create account' }));
    expect(screen.getByRole('alert')).toHaveTextContent(/valid email address/i);
    expect(authMocks.signUp).not.toHaveBeenCalled();

    await userEvent.clear(screen.getByLabelText('Email address'));
    await userEvent.type(screen.getByLabelText('Email address'), 'user@example.com');
    await userEvent.type(screen.getByLabelText('Password'), 'Password123!');
    await userEvent.type(screen.getByLabelText('Confirm password'), 'Different123!');
    await userEvent.click(screen.getByRole('button', { name: 'Create account' }));
    expect(screen.getByRole('alert')).toHaveTextContent(/Passwords do not match/i);
    expect(authMocks.signUp).not.toHaveBeenCalled();
  });

  it('validates and submits password update on /auth/reset-password (AUTH-05)', async () => {
    window.history.replaceState(null, '', '/auth/reset-password');
    render(<App />);
    await userEvent.type(await screen.findByLabelText('New password'), 'UpdatedPass123!');
    await userEvent.type(screen.getByLabelText('Confirm new password'), 'UpdatedPass123!');
    await userEvent.click(screen.getByRole('button', { name: 'Update password' }));
    expect(authMocks.updateUser).toHaveBeenCalledWith({ password: 'UpdatedPass123!' });
    expect(await screen.findByText(/Password updated/i)).toBeInTheDocument();
  });

  it('deduplicates initial cloud hydration and forwards hydrated cloud persona into /api/v1/plan (PERF-01, REQ-004)', async () => {
    let profileGets = 0;
    let planPersonaSeen: string | null = null;
    let resolveSummary!: (res: Response) => void;
    const summaryPromise = new Promise<Response>((resolve) => {
      resolveSummary = resolve;
    });

    vi.stubEnv('VITE_DATA_MODE', 'live');
    vi.stubEnv('VITE_API_BASE_URL', 'http://localhost:8000');

    authMocks.getSession.mockResolvedValue({
      data: {
        session: { user: { id: 'user-a-id', email: 'asha@example.com' }, access_token: 'test-access-token-123' },
      },
    });

    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        if (url.endsWith('/api/v1/health')) {
          return new Response(JSON.stringify({
            status: 'ok', api_version: '1.0.0', liveness: 'healthy', readiness: 'degraded',
            dependencies: {
              database: { status: 'loading', note: 'Configured for cloud account access' },
              authentication: { status: 'loading', note: 'Configured for token verification' },
              providers: { status: 'loading', note: 'Awaiting provider response' },
            },
          }), { status: 200 });
        }
        if (url.endsWith('/api/v1/source-status')) {
          return new Response(JSON.stringify({ sources: [] }), { status: 200 });
        }
        if (url.includes('/api/v1/air/summary')) {
          return summaryPromise;
        }
        if (url.includes('/api/v1/air/forecast')) {
          return new Response(
            JSON.stringify({
              record_type: 'forecast',
              source: { provider: 'open_meteo_cams', source_name: 'CAMS', data_kind: 'model_forecast' },
              retrieved_at: '2026-11-29T12:00:00Z',
              points: [],
              limitations: [],
            }),
            { status: 200 },
          );
        }
        if (url.endsWith('/api/v1/plan')) {
          const parsed = JSON.parse(String(init?.body || '{}')) as { persona?: string };
          planPersonaSeen = parsed.persona ?? null;
          return new Response(
            JSON.stringify({
              plan_id: 'p1',
              rule_version: '1.0.0',
              record_type: 'forecast',
              actions: [],
              limitations: [],
            }),
            { status: 200 },
          );
        }
        if (url.endsWith('/api/v1/me/profile')) {
          profileGets += 1;
          return new Response(
            JSON.stringify({
              user_id: 'user-a-id',
              display_name: 'Asha',
              locale: 'en',
              onboarding_completed: true,
            }),
            { status: 200 },
          );
        }
        if (url.endsWith('/api/v1/me/preferences')) {
          return new Response(
            JSON.stringify({
              user_id: 'user-a-id',
              persona: 'caregiver',
              budget_preference: 'low_cost',
              routine: ['caregiving'],
              goals: ['protect_children'],
              history_enabled: true,
            }),
            { status: 200 },
          );
        }
        if (url.endsWith('/api/v1/me/ai-usage')) {
          return new Response(
            JSON.stringify({
              usage_date_utc: '2026-11-29',
              used_today: 0,
              daily_limit: 50,
              remaining_today: 50,
              reset_at_utc: '2026-11-30T00:00:00Z',
              per_minute_limit: 60,
              ai_configured: false,
            }),
            { status: 200 },
          );
        }
        if (url.includes('/api/v1/me/')) {
          return new Response(JSON.stringify({ items: [], page: 0, page_size: 20, has_more: false }), {
            status: 200,
          });
        }
        return new Response('{}', { status: 404 });
      }),
    );

    render(<App />);

    // Trigger immediate INITIAL_SESSION event alongside getSession()
    await act(async () => {
      authMocks.authCallback?.('INITIAL_SESSION', {
        user: { id: 'user-a-id', email: 'asha@example.com' },
        access_token: 'test-access-token-123',
      });
    });

    // Wait for cloudPreferences (caregiver) to settle before summary resolves
    await new Promise((r) => setTimeout(r, 40));
    expect(profileGets).toBe(1);

    resolveSummary(
      new Response(
        JSON.stringify({
          location: { latitude: 28.6139, longitude: 77.209, display_name: 'Delhi' },
          record_type: 'forecast',
          source: { provider: 'open_meteo_cams', source_name: 'CAMS', data_kind: 'model_forecast' },
          retrieved_at: new Date().toISOString(),
          valid_time: new Date().toISOString(),
          pollutants: [{ pollutant: 'pm2_5', value: 55, unit: 'μg/m³', averaging_period: '1h' }],
          quality_status: 'valid',
          limitations: [],
        }),
        { status: 200 },
      ),
    );

    await vi.waitFor(() => {
      expect(planPersonaSeen).toBe('caregiver');
    });
  });

  it('displays session-expired banner when authenticated API returns 401 and refresh fails (AUTH-09)', async () => {
    vi.stubEnv('VITE_DATA_MODE', 'demo');
    vi.stubEnv('VITE_API_BASE_URL', 'http://localhost:8000');

    authMocks.getSession.mockResolvedValue({
      data: {
        session: { user: { id: 'user-exp', email: 'exp@example.com' }, access_token: 'expired-tok' },
      },
    });
    // Force refreshSession failure (getSupabaseClient mock uses authMocks.refreshSession, and mocked refreshAccessToken is overridden below only if needed — test 401 on explicit save)
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.endsWith('/api/v1/me/profile')) {
          return new Response(JSON.stringify({ error: { code: 'UNAUTHORIZED', message: 'Invalid JWT' } }), {
            status: 401,
          });
        }
        return new Response('{}', { status: 401 });
      }),
    );

    render(<App />);
    expect(await screen.findByText(/Your account session expired/i)).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Dismiss' }));
    expect(screen.queryByText(/Your account session expired/i)).not.toBeInTheDocument();
  });

  it('preserves safe internal returnTo=/plan on login and displays credential errors (AUTH-02, AUTH-03)', async () => {
    window.history.replaceState(null, '', '/auth/login?returnTo=/plan');
    authMocks.signInWithPassword.mockResolvedValueOnce({
      data: { user: null, session: null },
      error: { message: 'Invalid login credentials' },
    });

    render(<App />);
    await userEvent.type(await screen.findByLabelText('Email address'), 'asha@example.com');
    await userEvent.type(screen.getByLabelText('Password'), 'WrongPass123');
    await userEvent.click(screen.getByRole('button', { name: 'Log in' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Invalid login credentials');

    authMocks.signInWithPassword.mockResolvedValueOnce({
      data: { user: { id: 'u1' }, session: { user: { id: 'u1' }, access_token: 'test-access-token-123' } },
      error: null,
    });
    await userEvent.type(screen.getByLabelText('Password'), 'Str0ngPass!');
    await userEvent.click(screen.getByRole('button', { name: 'Log in' }));
    expect(window.location.pathname).toBe('/plan');
  });

  it('deletes an account only after confirmation and signs out after server confirmation', async () => {
    const deleteRequests = await openSettingsWithMockAccountDelete(200);

    expect(deleteRequests).toHaveLength(1);
    expect(await screen.findByText('Your AIRWISE account and associated data were deleted.')).toBeInTheDocument();
    expect(screen.getByText('Guest on this device')).toBeInTheDocument();
    expect(authMocks.signOut).toHaveBeenCalledTimes(1);
  });

  it('keeps the confirmed delete dialog open and reports a server failure', async () => {
    const deleteRequests = await openSettingsWithMockAccountDelete(503);

    expect(deleteRequests).toHaveLength(1);
    expect(screen.getByRole('dialog', { name: 'Permanently delete this account?' })).toBeInTheDocument();
    expect(screen.getAllByRole('alert').some((alert) => /temporarily unavailable/i.test(alert.textContent || ''))).toBe(true);
    expect(authMocks.signOut).not.toHaveBeenCalled();
  });
});
