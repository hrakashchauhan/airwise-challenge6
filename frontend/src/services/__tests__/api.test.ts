import { beforeEach, describe, expect, it, vi } from 'vitest';
import { api, ApiError, toPlanBody } from '../../api';

const mockSupabaseHelpers = vi.hoisted(() => ({
  getAccessToken: vi.fn(async (): Promise<string | null> => 'tok-initial'),
  refreshAccessToken: vi.fn(async (): Promise<string | null> => 'tok-refreshed'),
}));

vi.mock('../../supabase', async (importOriginal) => {
  const actual = await importOriginal<typeof import('../../supabase')>();
  return {
    ...actual,
    getAccessToken: mockSupabaseHelpers.getAccessToken,
    refreshAccessToken: mockSupabaseHelpers.refreshAccessToken,
  };
});

describe('API transport safety, cancellation & retry boundaries', () => {
  beforeEach(() => {
    vi.unstubAllGlobals();
    vi.stubEnv('VITE_DATA_MODE', 'live');
    vi.stubEnv('VITE_API_BASE_URL', 'http://localhost:8000');
  });

  it('aborts in-flight requests cleanly via AbortSignal without retrying (PERF-01)', async () => {
    const controller = new AbortController();
    const fetchSpy = vi.fn(
      (_url: RequestInfo | URL, init?: RequestInit) =>
        new Promise<Response>((_resolve, reject) => {
          init?.signal?.addEventListener('abort', () => {
            reject(new DOMException('Aborted', 'AbortError'));
          });
        }),
    );
    vi.stubGlobal('fetch', fetchSpy);

    const promise = api.summary(28.61, 77.2, controller.signal);
    controller.abort();

    await expect(promise).rejects.toMatchObject({
      code: 'REQUEST_ABORTED',
      isAborted: true,
    });
    expect(fetchSpy).toHaveBeenCalledTimes(1);
  });

  it('retries transient 503 GET once, but never retries non-idempotent POST writes', async () => {
    const getSpy = vi
      .fn()
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ error: { code: 'WARMING', message: 'Waking' } }), {
          status: 503,
        }),
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ status: 'ok', api_version: '1.0.0' }), { status: 200 }),
      );
    vi.stubGlobal('fetch', getSpy);

    const health = await api.health();
    expect(health.status).toBe('ok');
    expect(getSpy).toHaveBeenCalledTimes(2);

    const postSpy = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ error: { code: 'FAIL', message: 'Down' } }), {
        status: 503,
      }),
    );
    vi.stubGlobal('fetch', postSpy);

    await expect(api.plan({ persona: 'resident', budget_preference: 'no_cost' })).rejects.toBeInstanceOf(
      ApiError,
    );
    expect(postSpy).toHaveBeenCalledTimes(1);
  });

  it('includes goals and time_of_day in toPlanBody when provided', () => {
    const body = toPlanBody(
      'outdoor_worker',
      'low_cost',
      ['outdoor_work'],
      {
        location: { latitude: 25.59, longitude: 85.13, display_name: 'Patna' },
        record_type: 'forecast',
        source: { provider: 'open_meteo_cams', source_name: 'CAMS', data_kind: 'model_forecast' },
        retrieved_at: '2026-11-29T12:00:00Z',
        valid_time: '2026-11-29T12:00:00Z',
        pollutants: [],
        limitations: [],
      },
      { cooking_or_combustion_present: false, visible_smoke: false, ventilation_limited: false },
      { goals: ['safe_commute'], timeOfDay: 'morning' },
    );

    expect(body.latitude).toBe(25.59);
    expect(body.longitude).toBe(85.13);
    expect(body.goals).toEqual(['safe_commute']);
    expect(body.time_of_day).toBe('morning');
  });

  it('requests nearby ground observations and FIRMS context from explicit real-data endpoints', async () => {
    const fetchSpy = vi.fn(async (_input: RequestInfo | URL) => new Response(JSON.stringify({}), { status: 200 }));
    vi.stubGlobal('fetch', fetchSpy);

    await api.currentAir(28.6139, 77.209);
    await api.fires('76.8,28.3,77.6,29.0');

    expect(String(fetchSpy.mock.calls[0][0])).toContain(
      '/api/v1/air-quality/current?latitude=28.6139&longitude=77.209',
    );
    expect(String(fetchSpy.mock.calls[1][0])).toContain(
      '/api/v1/context/fires?bbox=76.8%2C28.3%2C77.6%2C29.0&days=1&limit=20',
    );
  });

  it('uses authenticated, encoded account-saved-place endpoints without inventing country metadata', async () => {
    const calls: Array<{ url: string; init?: RequestInit }> = [];
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        calls.push({ url, init });
        if ((init?.method || 'GET') === 'POST') {
          return new Response(
            JSON.stringify({
              id: 'place-1',
              user_id: 'u1',
              label: 'Home',
              latitude: 9.9312,
              longitude: 76.2673,
              admin_area: 'Kerala',
            }),
            { status: 201 },
          );
        }
        return new Response(JSON.stringify({ deleted: true, id: 'place/1' }), { status: 200 });
      }),
    );

    await api.me.createSavedPlace({
      label: 'Home',
      latitude: 9.9312,
      longitude: 76.2673,
      admin_area: 'Kerala',
    });
    await api.me.deleteSavedPlace('place/1');

    expect(calls[0].url).toContain('/api/v1/me/saved-places');
    expect(calls[0].init?.method).toBe('POST');
    expect(JSON.parse(String(calls[0].init?.body))).toEqual({
      label: 'Home',
      latitude: 9.9312,
      longitude: 76.2673,
      admin_area: 'Kerala',
    });
    expect(calls[1].url).toContain('/api/v1/me/saved-places/place%2F1');
    expect(calls[1].init?.method).toBe('DELETE');
  });

  it('refreshes JWT once on 401 and surfaces Retry-After on 429 rate-limit responses', async () => {
    mockSupabaseHelpers.getAccessToken.mockResolvedValue('tok-initial');
    mockSupabaseHelpers.refreshAccessToken.mockResolvedValue('tok-refreshed');

    const authHeaders: string[] = [];
    vi.stubGlobal(
      'fetch',
      vi.fn(async (_input: RequestInfo | URL, init?: RequestInit) => {
        const hdrs = new Headers(init?.headers);
        authHeaders.push(hdrs.get('Authorization') || '');
        if (authHeaders.length === 1) {
          return new Response(JSON.stringify({ error: { code: 'EXPIRED', message: 'Expired' } }), {
            status: 401,
          });
        }
        return new Response(
          JSON.stringify({ user_id: 'u1', display_name: 'Asha', locale: 'en', onboarding_completed: true }),
          { status: 200 },
        );
      }),
    );

    const profile = await api.me.getProfile();
    expect(profile.display_name).toBe('Asha');
    expect(authHeaders).toEqual(['Bearer tok-initial', 'Bearer tok-refreshed']);

    vi.stubGlobal(
      'fetch',
      vi.fn(
        async () =>
          new Response(JSON.stringify({ error: { code: 'RATE_LIMIT', message: 'Too many requests' } }), {
            status: 429,
            headers: { 'Retry-After': '30', 'X-Request-ID': 'req-429' },
          }),
      ),
    );

    await expect(api.sources()).rejects.toMatchObject({
      status: 429,
      retryAfter: 30,
      requestId: 'req-429',
    });
  });
});
