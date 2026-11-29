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
  onAuthStateChange: vi.fn(),
  authCallback: null as ((event: string, session: unknown) => void) | null,
  fetchUserProfileAndPrefs: vi.fn(),
  fetchCloudAirChecks: vi.fn(),
  fetchCloudPlans: vi.fn(),
  fetchCloudActions: vi.fn(),
  importGuestChecksToCloud: vi.fn(),
  saveUserProfileAndPrefs: vi.fn(),
}));

vi.mock('../supabase', async (importOriginal) => {
  const actual = await importOriginal<typeof import('../supabase')>();
  return {
    ...actual,
    isSupabaseConfigured: () => true,
    getSupabaseClient: () => ({
      auth: {
        getSession: authMocks.getSession,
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
    fetchUserProfileAndPrefs: authMocks.fetchUserProfileAndPrefs,
    fetchCloudAirChecks: authMocks.fetchCloudAirChecks,
    fetchCloudPlans: authMocks.fetchCloudPlans,
    fetchCloudActions: authMocks.fetchCloudActions,
    importGuestChecksToCloud: authMocks.importGuestChecksToCloud,
    saveUserProfileAndPrefs: authMocks.saveUserProfileAndPrefs,
  };
});

import App from './App';

function desktopNav() {
  return within(screen.getByRole('navigation', { name: 'Main navigation' }));
}

describe('AIRWISE Supabase Auth & cloud history flows', () => {
  beforeEach(() => {
    localStorage.clear();
    vi.clearAllMocks();
    vi.stubEnv('VITE_DATA_MODE', 'demo');
    vi.stubEnv('VITE_API_BASE_URL', '');
    authMocks.getSession.mockResolvedValue({ data: { session: null } });
    authMocks.signUp.mockResolvedValue({ data: { user: { id: 'u1' }, session: null }, error: null });
    authMocks.signInWithPassword.mockResolvedValue({ data: { user: { id: 'u1' }, session: { user: { id: 'u1' } } }, error: null });
    authMocks.resetPasswordForEmail.mockResolvedValue({ data: {}, error: null });
    authMocks.signOut.mockResolvedValue({ error: null });
    authMocks.fetchUserProfileAndPrefs.mockResolvedValue({
      displayName: 'Asha',
      persona: 'caregiver',
      budget: 'low_cost',
      historyEnabled: true,
    });
    authMocks.fetchCloudAirChecks.mockResolvedValue({
      items: [
        {
          id: 'chk-1',
          saved_at: '2026-11-29T12:00:00Z',
          location_snapshot: { city: 'Kochi', state: 'Kerala', latitude_rounded: 9.9, longitude_rounded: 76.3 },
          data_snapshot: { record_type: 'forecast' },
        },
      ],
      hasMore: false,
    });
    authMocks.fetchCloudPlans.mockResolvedValue({ items: [], hasMore: false });
    authMocks.fetchCloudActions.mockResolvedValue({ items: [], hasMore: false });
    authMocks.importGuestChecksToCloud.mockResolvedValue(1);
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

  it('restores cloud profile and history after sign-in, supports opt-in import, and clears state on logout', async () => {
    localStorage.setItem(
      'airwise-history',
      JSON.stringify([{ id: 'loc-1', city: 'Patna', savedAt: '2026-11-29T10:00:00Z', mode: 'demo', actions: [] }]),
    );

    render(<App />);
    await userEvent.click(desktopNav().getByRole('button', { name: 'Profile & privacy' }));

    await userEvent.type(screen.getByLabelText('Email address'), 'asha@example.com');
    await userEvent.type(screen.getByLabelText('Password'), 'Str0ngPass!');
    await userEvent.click(screen.getByRole('button', { name: 'Log in' }));

    // Simulate Supabase onAuthStateChange firing SIGNED_IN
    await act(async () => {
      authMocks.authCallback?.('SIGNED_IN', { user: { id: 'user-a-id', email: 'asha@example.com' } });
    });

    expect(await screen.findByText('asha@example.com')).toBeInTheDocument();
    expect(authMocks.importGuestChecksToCloud).not.toHaveBeenCalled();

    // Explicit opt-in import only
    await userEvent.click(screen.getByRole('button', { name: 'Import device checks' }));
    expect(authMocks.importGuestChecksToCloud).toHaveBeenCalledWith('user-a-id', expect.any(Array));

    // Cloud history displays Kochi snapshot
    await userEvent.click(desktopNav().getByRole('button', { name: 'History' }));
    expect(await screen.findByText('Kochi')).toBeInTheDocument();

    // Logout clears cloud state immediately
    await userEvent.click(desktopNav().getByRole('button', { name: 'Profile & privacy' }));
    await userEvent.click(screen.getByRole('button', { name: 'Log out' }));
    expect(authMocks.signOut).toHaveBeenCalledTimes(1);
    expect(screen.getByText('Guest on this device')).toBeInTheDocument();
  });
});
