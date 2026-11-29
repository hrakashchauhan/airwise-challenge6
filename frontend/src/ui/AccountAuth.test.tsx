import { beforeEach, describe, expect, it, vi } from 'vitest';
import { act, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

const authMocks = vi.hoisted(() => ({
  signUp: vi.fn(),
  signInWithPassword: vi.fn(),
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

describe('AIRWISE Supabase Auth & FastAPI cloud history flows', () => {
  let fetchedUrls: { url: string; auth: string | null }[] = [];

  beforeEach(() => {
    localStorage.clear();
    vi.clearAllMocks();
    fetchedUrls = [];
    vi.stubEnv('VITE_DATA_MODE', 'demo');
    vi.stubEnv('VITE_API_BASE_URL', 'http://localhost:8000');

    authMocks.getSession.mockResolvedValue({ data: { session: null } });
    authMocks.signUp.mockResolvedValue({ data: { user: { id: 'u1' }, session: null }, error: null });
    authMocks.signInWithPassword.mockResolvedValue({
      data: { user: { id: 'u1' }, session: { user: { id: 'u1' }, access_token: 'test-access-token-123' } },
      error: null,
    });
    authMocks.resetPasswordForEmail.mockResolvedValue({ data: {}, error: null });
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
            goals: [],
            history_enabled: true,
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

  it('shows verification-pending state on sign up and generic confirmation on password reset', async () => {
    render(<App />);
    await userEvent.click(desktopNav().getByRole('button', { name: 'Profile & privacy' }));

    await userEvent.click(screen.getByRole('tab', { name: 'Create account' }));
    await userEvent.type(screen.getByLabelText('Email address'), 'tester@example.com');
    await userEvent.type(screen.getByLabelText('Password'), 'Str0ngPass!');
    await userEvent.type(screen.getByLabelText('Confirm password'), 'Str0ngPass!');
    await userEvent.click(screen.getByRole('button', { name: 'Create account' }));

    expect(authMocks.signUp).toHaveBeenCalledTimes(1);
    expect(await screen.findByText(/Verification pending/i)).toBeInTheDocument();

    await userEvent.click(screen.getByRole('tab', { name: 'Forgot password' }));
    await userEvent.click(screen.getByRole('button', { name: 'Send reset link' }));
    expect(authMocks.resetPasswordForEmail).toHaveBeenCalledTimes(1);
    expect(await screen.findByText(/password reset link has been sent/i)).toBeInTheDocument();
  });

  it('fetches profile, history, and weekly report from FastAPI with Bearer token and clears state on logout', async () => {
    localStorage.setItem(
      'airwise-history',
      JSON.stringify([{ id: 'loc-1', city: 'Patna', savedAt: '2026-11-29T10:00:00Z', mode: 'demo', actions: [] }]),
    );

    render(<App />);
    await userEvent.click(desktopNav().getByRole('button', { name: 'Profile & privacy' }));

    await userEvent.type(screen.getByLabelText('Email address'), 'asha@example.com');
    await userEvent.type(screen.getByLabelText('Password'), 'Str0ngPass!');
    await userEvent.click(screen.getByRole('button', { name: 'Log in' }));

    await act(async () => {
      authMocks.authCallback?.('SIGNED_IN', {
        user: { id: 'user-a-id', email: 'asha@example.com' },
        access_token: 'test-access-token-123',
      });
    });

    expect(await screen.findByText('asha@example.com')).toBeInTheDocument();
    expect(
      fetchedUrls.some(
        (req) => req.url.endsWith('/api/v1/me/profile') && req.auth === 'Bearer test-access-token-123',
      ),
    ).toBe(true);

    // Explicit opt-in import goes through FastAPI
    await userEvent.click(screen.getByRole('button', { name: 'Import device checks' }));
    expect(
      fetchedUrls.some(
        (req) =>
          req.url.endsWith('/api/v1/me/air-checks/import') && req.auth === 'Bearer test-access-token-123',
      ),
    ).toBe(true);

    // Cloud history displays Kochi snapshot and 7-day FastAPI report
    await userEvent.click(desktopNav().getByRole('button', { name: 'History' }));
    expect(await screen.findByText('Kochi')).toBeInTheDocument();
    expect(await screen.findByText('7-day summary')).toBeInTheDocument();
    expect(screen.getByText('28.6%')).toBeInTheDocument();

    // Logout clears cloud state immediately
    await userEvent.click(desktopNav().getByRole('button', { name: 'Profile & privacy' }));
    await userEvent.click(screen.getByRole('button', { name: 'Log out' }));
    expect(authMocks.signOut).toHaveBeenCalledTimes(1);
    expect(screen.getByText('Guest on this device')).toBeInTheDocument();
  });
});
