import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import {
  getAccessToken,
  refreshAccessToken,
  setClerkSessionAccess,
  signOutClerkSession,
} from '../../supabase';

describe('Clerk SDK session access', () => {
  beforeEach(() => vi.stubEnv('VITE_CLERK_PUBLISHABLE_KEY', 'test-publishable-key'));
  afterEach(() => {
    setClerkSessionAccess(null);
    vi.unstubAllEnvs();
  });

  it('uses the active Clerk session for regular and forced-refresh requests', async () => {
    const getToken = vi.fn(async (refresh: boolean) => refresh ? 'updated-token' : 'session-token');
    const signOut = vi.fn(async () => {});
    setClerkSessionAccess({ getToken, signOut });

    expect(await getAccessToken()).toBe('session-token');
    expect(await refreshAccessToken()).toBe('updated-token');
    expect(getToken.mock.calls).toEqual([[false], [true]]);
    expect(await signOutClerkSession()).toBe(true);
    expect(signOut).toHaveBeenCalledOnce();
    expect(await getAccessToken()).toBeNull();
  });

  it('discards a token that arrives after an account switch', async () => {
    let resolveOldToken!: (token: string) => void;
    const oldToken = new Promise<string>((resolve) => { resolveOldToken = resolve; });
    const oldCleanup = setClerkSessionAccess({ getToken: () => oldToken, signOut: async () => {} });
    const oldRequest = getAccessToken();
    setClerkSessionAccess({ getToken: async () => 'new-token', signOut: async () => {} });
    oldCleanup();
    resolveOldToken('old-token');

    expect(await oldRequest).toBeNull();
    expect(await getAccessToken()).toBe('new-token');
  });
});
