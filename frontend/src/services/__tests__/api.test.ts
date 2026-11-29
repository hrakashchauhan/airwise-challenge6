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

    expect(body.goals).toEqual(['safe_commute']);
    expect(body.time_of_day).toBe('morning');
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
