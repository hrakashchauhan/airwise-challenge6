import { getAccessToken, refreshAccessToken, type LocalSavedCheck } from './supabase';
import type {
  Action,
  ActionReasonCode,
  ActionStatus,
  AirSummary,
  AiUsageStatus,
  AssistantResponse,
  City,
  CloudActionItem,
  CloudAirCheck,
  CloudPlanItem,
  CloudPreferences,
  CloudProfile,
  CloudSavedPlace,
  CoverageAreaResponse,
  CoverageReportResponse,
  CurrentAirQualityResponse,
  FireHotspotsResponse,
  ForecastResponse,
  GoalCode,
  HealthResponse,
  HistoryReport,
  IndoorContextState,
  MapStationsResponse,
  PlanResponse,
  PlaceSearchResponse,
  Pollutant,
  PollutantCode,
  SourceStatusItem,
  TimeOfDay,
  TrendsReportResponse,
} from './types';

function getBase(): string {
  const raw = import.meta.env.VITE_API_BASE_URL?.trim() ?? '';
  return raw.replace(/\/$/, '').replace(/\/api\/v1$/, '');
}

export function isLiveConfigured(): boolean {
  return import.meta.env.VITE_DATA_MODE === 'live' && Boolean(getBase());
}

export const API_TIMEOUTS_MS = {
  // Render can take a few seconds to wake a sleeping instance. Keep the
  // mobile client patient long enough for a real request to complete while
  // still bounding a genuinely unreachable upstream.
  defaultGet: 45_000,
  assistant: 35_000,
  authenticatedWrite: 25_000,
} as const;

export class ApiError extends Error {
  status: number;
  code: string;
  requestId: string | null;
  retryAfter: number | null;
  isTimeout: boolean;
  isNetwork: boolean;
  isAborted: boolean;

  constructor(
    message: string,
    options: {
      status: number;
      code: string;
      requestId?: string | null;
      retryAfter?: number | null;
      isTimeout?: boolean;
      isNetwork?: boolean;
      isAborted?: boolean;
    },
  ) {
    super(message);
    this.name = 'ApiError';
    this.status = options.status;
    this.code = options.code;
    this.requestId = options.requestId ?? null;
    this.retryAfter = options.retryAfter ?? null;
    this.isTimeout = Boolean(options.isTimeout);
    this.isNetwork = Boolean(options.isNetwork);
    this.isAborted = Boolean(options.isAborted);
  }
}

function friendlyMessageForStatus(status: number, serverMessage?: string): string {
  if (status === 401) return 'Your session expired or is invalid. Please sign in again.';
  if (status === 403) return 'You do not have permission to access this resource.';
  if (status === 404) return serverMessage || 'The requested item was not found.';
  if (status === 422) return serverMessage || 'Some submitted values were invalid.';
  if (status === 429) return 'Rate limit reached. Please wait briefly before trying again.';
  // Preserve the backend's explicit, sanitized source/configuration reason.
  // A 503 from a healthy API can mean a provider is disabled or has no
  // coverage; calling every case a cold start hides the actionable state.
  if (status === 503 && serverMessage) return serverMessage;
  if (status >= 502 && status <= 504) return 'AIRWISE service is waking up or temporarily unavailable.';
  return serverMessage || `AIRWISE service returned ${status}`;
}

function retryDelayMs(): number {
  return import.meta.env.MODE === 'test' ? 5 : 600;
}

async function parseErrorResponse(response: Response): Promise<ApiError> {
  const requestId = response.headers.get('X-Request-ID');
  const retryHeader = response.headers.get('Retry-After');
  const retryAfter = retryHeader && !Number.isNaN(Number(retryHeader)) ? Number(retryHeader) : null;

  let code = `HTTP_${response.status}`;
  let serverMessage = '';
  try {
    const body = (await response.json()) as {
      error?: { code?: string; message?: string; request_id?: string };
    };
    if (body?.error) {
      code = body.error.code || code;
      serverMessage = body.error.message || '';
    }
  } catch {
    // Response was not JSON
  }

  return new ApiError(friendlyMessageForStatus(response.status, serverMessage), {
    status: response.status,
    code,
    requestId,
    retryAfter,
  });
}

async function rawRequest<T>(
  path: string,
  init: RequestInit = {},
  options: { timeoutMs?: number; retryOnTransientGet?: boolean; signal?: AbortSignal } = {},
): Promise<T> {
  const method = (init.method || 'GET').toUpperCase();
  const timeoutMs = options.timeoutMs ?? API_TIMEOUTS_MS.defaultGet;
  const maxAttempts = options.retryOnTransientGet && method === 'GET' ? 2 : 1;
  const externalSignal = options.signal ?? init.signal ?? undefined;

  let lastErr: unknown;
  for (let attempt = 0; attempt < maxAttempts; attempt += 1) {
    if (externalSignal?.aborted) {
      throw new ApiError('Request cancelled.', {
        status: 0,
        code: 'REQUEST_ABORTED',
        isAborted: true,
      });
    }

    const controller = new AbortController();
    let timedOut = false;
    const onExternalAbort = () => controller.abort();
    externalSignal?.addEventListener('abort', onExternalAbort, { once: true });

    const timeout = window.setTimeout(() => {
      timedOut = true;
      controller.abort();
    }, timeoutMs);

    try {
      const response = await fetch(`${getBase()}${path}`, {
        ...init,
        signal: controller.signal,
        headers: {
          'Content-Type': 'application/json',
          ...init.headers,
        },
      });
      if (!response.ok) {
        const apiErr = await parseErrorResponse(response);
        if (attempt < maxAttempts - 1 && (response.status === 502 || response.status === 503)) {
          lastErr = apiErr;
          await new Promise((r) => window.setTimeout(r, retryDelayMs()));
          continue;
        }
        throw apiErr;
      }
      return (await response.json()) as T;
    } catch (err) {
      if (err instanceof ApiError) {
        throw err;
      }
      if (externalSignal?.aborted && !timedOut) {
        throw new ApiError('Request cancelled.', {
          status: 0,
          code: 'REQUEST_ABORTED',
          isAborted: true,
        });
      }
      const isAbort = timedOut || (err instanceof DOMException && err.name === 'AbortError');
      const wrapped = new ApiError(
        isAbort
          ? 'AIRWISE request timed out while waiting for the server.'
          : 'Could not reach the AIRWISE backend service.',
        {
          status: 0,
          code: isAbort ? 'REQUEST_TIMEOUT' : 'NETWORK_ERROR',
          isTimeout: isAbort,
          isNetwork: !isAbort,
        },
      );
      lastErr = wrapped;
      if (attempt < maxAttempts - 1 && !isAbort) {
        await new Promise((r) => window.setTimeout(r, retryDelayMs()));
        continue;
      }
      throw wrapped;
    } finally {
      window.clearTimeout(timeout);
      externalSignal?.removeEventListener('abort', onExternalAbort);
    }
  }
  throw lastErr;
}

async function authenticatedRequest<T>(
  path: string,
  init: RequestInit = {},
  timeoutMs: number = API_TIMEOUTS_MS.authenticatedWrite,
  signal?: AbortSignal,
): Promise<T> {
  const abortedError = () => new ApiError('Request cancelled.', {
    status: 0,
    code: 'REQUEST_ABORTED',
    isAborted: true,
  });
  if (signal?.aborted) throw abortedError();
  if (!getBase()) {
    throw new ApiError('AIRWISE API base URL is not configured.', {
      status: 0,
      code: 'API_NOT_CONFIGURED',
    });
  }
  let token = await getAccessToken();
  if (signal?.aborted) throw abortedError();
  if (!token) {
    throw new ApiError('Please sign in to access your account history.', {
      status: 401,
      code: 'AUTH_REQUIRED',
    });
  }

  try {
    return await rawRequest<T>(
      path,
      {
        ...init,
        headers: {
          ...init.headers,
          Authorization: `Bearer ${token}`,
        },
      },
      { timeoutMs, retryOnTransientGet: false, signal },
    );
  } catch (err) {
    if (err instanceof ApiError && err.status === 401 && !signal?.aborted) {
      const refreshed = await refreshAccessToken();
      if (refreshed && !signal?.aborted) {
        token = refreshed;
        return await rawRequest<T>(
          path,
          {
            ...init,
            headers: {
              ...init.headers,
              Authorization: `Bearer ${token}`,
            },
          },
          { timeoutMs, retryOnTransientGet: false, signal },
        );
      }
    }
    throw err;
  }
}

export const api = {
  health: (signal?: AbortSignal) =>
    rawRequest<HealthResponse>(
      '/api/v1/health',
      {},
      { timeoutMs: API_TIMEOUTS_MS.defaultGet, retryOnTransientGet: true, signal },
    ),
  summary: (lat: number, lon: number, signal?: AbortSignal) =>
    rawRequest<AirSummary>(
      `/api/v1/air/summary?latitude=${lat}&longitude=${lon}`,
      {},
      { timeoutMs: API_TIMEOUTS_MS.defaultGet, retryOnTransientGet: true, signal },
    ),
  forecast: (lat: number, lon: number, hours: 24 | 48 | 72 = 24, signal?: AbortSignal) =>
    rawRequest<ForecastResponse>(
      `/api/v1/air/forecast?latitude=${lat}&longitude=${lon}&hours=${hours}`,
      {},
      { timeoutMs: API_TIMEOUTS_MS.defaultGet, retryOnTransientGet: true, signal },
    ),
  currentAir: (lat: number, lon: number, signal?: AbortSignal) =>
    rawRequest<CurrentAirQualityResponse>(
      `/api/v1/air-quality/current?latitude=${lat}&longitude=${lon}`,
      {},
      { timeoutMs: API_TIMEOUTS_MS.defaultGet, retryOnTransientGet: true, signal },
    ),
  fires: (bbox: string, signal?: AbortSignal) =>
    rawRequest<FireHotspotsResponse>(
      `/api/v1/context/fires?bbox=${encodeURIComponent(bbox)}&days=1&limit=20`,
      {},
      { timeoutMs: API_TIMEOUTS_MS.defaultGet, retryOnTransientGet: true, signal },
    ),
  plan: (body: unknown, signal?: AbortSignal) =>
    rawRequest<PlanResponse>(
      '/api/v1/plan',
      { method: 'POST', body: JSON.stringify(body) },
      { timeoutMs: API_TIMEOUTS_MS.defaultGet, signal },
    ),
  ask: async (body: unknown, signal?: AbortSignal) => {
    const token = await getAccessToken();
    return rawRequest<AssistantResponse>(
      '/api/v1/assistant/message',
      {
        method: 'POST',
        body: JSON.stringify(body),
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      },
      { timeoutMs: API_TIMEOUTS_MS.assistant, signal },
    );
  },
  sources: (signal?: AbortSignal) =>
    rawRequest<{
      sources: SourceStatusItem[];
    }>('/api/v1/source-status', {}, { timeoutMs: API_TIMEOUTS_MS.defaultGet, retryOnTransientGet: true, signal }),
  mapStations: (options: {
    bbox: string;
    zoom: number;
    limit?: number;
    provider?: 'cpcb_ogd' | 'openaq_v3';
    pollutant?: PollutantCode;
    signal?: AbortSignal;
  }) => {
    const params = new URLSearchParams({
      bbox: options.bbox,
      zoom: String(options.zoom),
      limit: String(options.limit ?? 150),
    });
    if (options.provider) params.set('provider', options.provider);
    if (options.pollutant) params.set('pollutant', options.pollutant);
    return rawRequest<MapStationsResponse>(
      `/api/v1/map/stations?${params.toString()}`,
      {},
      { timeoutMs: API_TIMEOUTS_MS.defaultGet, retryOnTransientGet: true, signal: options.signal },
    );
  },
  coverage: (lat: number, lon: number, signal?: AbortSignal) =>
    rawRequest<CoverageAreaResponse>(
      `/api/v1/coverage?latitude=${lat}&longitude=${lon}`,
      {},
      { timeoutMs: API_TIMEOUTS_MS.defaultGet, retryOnTransientGet: true, signal },
    ),
  searchPlaces: (query: string, signal?: AbortSignal) =>
    rawRequest<PlaceSearchResponse>(
      `/api/v1/places/search?q=${encodeURIComponent(query.trim())}&limit=5`,
      {},
      { timeoutMs: API_TIMEOUTS_MS.defaultGet, retryOnTransientGet: true, signal },
    ),
  reversePlace: (lat: number, lon: number, signal?: AbortSignal) =>
    rawRequest<PlaceSearchResponse>(
      `/api/v1/places/reverse?latitude=${lat}&longitude=${lon}`,
      {},
      { timeoutMs: API_TIMEOUTS_MS.defaultGet, retryOnTransientGet: true, signal },
    ),

  me: {
    getProfile: (signal?: AbortSignal) =>
      authenticatedRequest<CloudProfile>('/api/v1/me/profile', { method: 'GET' }, API_TIMEOUTS_MS.authenticatedWrite, signal),
    createProfile: (body: { display_name?: string | null; locale?: 'en' | 'hi'; onboarding_completed?: boolean }, signal?: AbortSignal) =>
      authenticatedRequest<CloudProfile>('/api/v1/me/profile', {
        method: 'POST',
        body: JSON.stringify(body),
      }, API_TIMEOUTS_MS.authenticatedWrite, signal),
    updateProfile: (body: { display_name?: string | null; locale?: 'en' | 'hi'; onboarding_completed?: boolean }) =>
      authenticatedRequest<CloudProfile>('/api/v1/me/profile', {
        method: 'PATCH',
        body: JSON.stringify(body),
      }),
    getPreferences: (signal?: AbortSignal) =>
      authenticatedRequest<CloudPreferences>('/api/v1/me/preferences', { method: 'GET' }, API_TIMEOUTS_MS.authenticatedWrite, signal),
    updatePreferences: (body: {
      persona: string;
      budget_preference: string;
      routine?: string[];
      goals?: string[];
      history_enabled?: boolean;
    }) =>
      authenticatedRequest<CloudPreferences>('/api/v1/me/preferences', {
        method: 'PUT',
        body: JSON.stringify(body),
      }),
    listAirChecks: (page = 0, pageSize = 20, signal?: AbortSignal) =>
      authenticatedRequest<{ items: CloudAirCheck[]; page: number; page_size: number; has_more: boolean }>(
        `/api/v1/me/air-checks?page=${page}&page_size=${pageSize}`,
        { method: 'GET' },
        API_TIMEOUTS_MS.authenticatedWrite,
        signal,
      ),
    getAirCheck: (id: string, signal?: AbortSignal) =>
      authenticatedRequest<CloudAirCheck>(
        `/api/v1/me/air-checks/${encodeURIComponent(id)}`,
        { method: 'GET' },
        API_TIMEOUTS_MS.authenticatedWrite,
        signal,
      ),
    saveAirCheck: (city: City, summary: AirSummary) =>
      authenticatedRequest<CloudAirCheck>('/api/v1/me/air-checks', {
        method: 'POST',
        body: JSON.stringify({
          location: {
            city: city.city,
            state: city.state,
            latitude_rounded: Number(city.latitude.toFixed(1)),
            longitude_rounded: Number(city.longitude.toFixed(1)),
          },
          summary,
        }),
      }),
    deleteAirCheck: (id: string) =>
      authenticatedRequest<{ deleted: boolean; id: string }>(`/api/v1/me/air-checks/${encodeURIComponent(id)}`, {
        method: 'DELETE',
      }),
    clearAirChecks: () =>
      authenticatedRequest<{ deleted: boolean; deleted_count: number }>('/api/v1/me/air-checks', {
        method: 'DELETE',
      }),
    deleteAccount: (signal?: AbortSignal) =>
      authenticatedRequest<{
        deleted: boolean;
        user_id: string;
        provider: 'clerk' | 'supabase';
        deleted_tables: string[];
        clerk_deleted: boolean;
      }>('/api/v1/me', { method: 'DELETE' }, API_TIMEOUTS_MS.authenticatedWrite, signal),
    importAirChecks: (items: LocalSavedCheck[]) =>
      authenticatedRequest<{ imported_count: number }>('/api/v1/me/air-checks/import', {
        method: 'POST',
        body: JSON.stringify({
          items: items.slice(0, 50).map((item) => ({
            city: item.city,
            saved_at: item.savedAt,
            mode: item.mode,
            actions: item.actions,
          })),
        }),
      }),
    listPlans: (page = 0, pageSize = 20, signal?: AbortSignal) =>
      authenticatedRequest<{ items: CloudPlanItem[]; page: number; page_size: number; has_more: boolean }>(
        `/api/v1/me/plans?page=${page}&page_size=${pageSize}`,
        { method: 'GET' },
        API_TIMEOUTS_MS.authenticatedWrite,
        signal,
      ),
    getPlan: (id: string, signal?: AbortSignal) =>
      authenticatedRequest<CloudPlanItem>(
        `/api/v1/me/plans/${encodeURIComponent(id)}`,
        { method: 'GET' },
        API_TIMEOUTS_MS.authenticatedWrite,
        signal,
      ),
    savePlan: (city: City, plan: PlanResponse) =>
      authenticatedRequest<CloudPlanItem>('/api/v1/me/plans', {
        method: 'POST',
        body: JSON.stringify({
          location: {
            city: city.city,
            state: city.state,
          },
          plan,
        }),
      }),
    deletePlan: (id: string) =>
      authenticatedRequest<{ deleted: boolean; id: string }>(`/api/v1/me/plans/${encodeURIComponent(id)}`, {
        method: 'DELETE',
      }),
    listActions: (page = 0, pageSize = 20, signal?: AbortSignal) =>
      authenticatedRequest<{ items: CloudActionItem[]; page: number; page_size: number; has_more: boolean }>(
        `/api/v1/me/actions?page=${page}&page_size=${pageSize}`,
        { method: 'GET' },
        API_TIMEOUTS_MS.authenticatedWrite,
        signal,
      ),
    recordAction: (
      action: Action,
      ruleVersion: string,
      status: ActionStatus,
      reasonCode?: ActionReasonCode | null,
    ) =>
      authenticatedRequest<CloudActionItem>('/api/v1/me/actions', {
        method: 'POST',
        body: JSON.stringify({
          action_id: action.id.slice(0, 120),
          rule_id: action.id.slice(0, 120),
          rule_version: ruleVersion.slice(0, 40),
          title_snapshot: action.title.slice(0, 180),
          status,
          ...(reasonCode ? { reason_code: reasonCode } : {}),
        }),
      }),
    updateAction: (actionRecordId: string, status: ActionStatus, reasonCode?: ActionReasonCode | null) =>
      authenticatedRequest<CloudActionItem>(`/api/v1/me/actions/${encodeURIComponent(actionRecordId)}`, {
        method: 'PATCH',
        body: JSON.stringify({
          status,
          ...(reasonCode ? { reason_code: reasonCode } : {}),
        }),
      }),
    getSummaryReport: (days = 7, tz = 'Asia/Kolkata', signal?: AbortSignal) =>
      authenticatedRequest<HistoryReport>(
        `/api/v1/me/reports/summary?days=${days}&tz=${encodeURIComponent(tz)}`,
        { method: 'GET' },
        API_TIMEOUTS_MS.authenticatedWrite,
        signal,
      ),
    getWeeklyReport: (tz = 'Asia/Kolkata', signal?: AbortSignal) =>
      authenticatedRequest<HistoryReport>(
        `/api/v1/me/reports/weekly?tz=${encodeURIComponent(tz)}`,
        { method: 'GET' },
        API_TIMEOUTS_MS.authenticatedWrite,
        signal,
      ),
    getMonthlyReport: (tz = 'Asia/Kolkata', signal?: AbortSignal) =>
      authenticatedRequest<HistoryReport>(
        `/api/v1/me/reports/monthly?tz=${encodeURIComponent(tz)}`,
        { method: 'GET' },
        API_TIMEOUTS_MS.authenticatedWrite,
        signal,
      ),
    getTrendsReport: (days = 30, pollutant?: PollutantCode, tz = 'Asia/Kolkata', signal?: AbortSignal) =>
      authenticatedRequest<TrendsReportResponse>(
        `/api/v1/me/reports/trends?days=${days}&tz=${encodeURIComponent(tz)}${
          pollutant ? `&pollutant=${encodeURIComponent(pollutant)}` : ''
        }`,
        { method: 'GET' },
        API_TIMEOUTS_MS.authenticatedWrite,
        signal,
      ),
    getCoverageReport: (days = 30, tz = 'Asia/Kolkata', signal?: AbortSignal) =>
      authenticatedRequest<CoverageReportResponse>(
        `/api/v1/me/reports/coverage?days=${days}&tz=${encodeURIComponent(tz)}`,
        { method: 'GET' },
        API_TIMEOUTS_MS.authenticatedWrite,
        signal,
      ),
    getAiUsage: (signal?: AbortSignal) =>
      authenticatedRequest<AiUsageStatus>(
        '/api/v1/me/ai-usage',
        { method: 'GET' },
        API_TIMEOUTS_MS.authenticatedWrite,
        signal,
      ),
    listSavedPlaces: (signal?: AbortSignal) =>
      authenticatedRequest<{ items: CloudSavedPlace[]; total: number }>(
        '/api/v1/me/saved-places',
        { method: 'GET' },
        API_TIMEOUTS_MS.authenticatedWrite,
        signal,
      ),
    createSavedPlace: (body: {
      label: string;
      latitude: number;
      longitude: number;
      admin_area?: string | null;
      country_code?: string | null;
      notes?: string | null;
    }) =>
      authenticatedRequest<CloudSavedPlace>('/api/v1/me/saved-places', {
        method: 'POST',
        body: JSON.stringify(body),
      }),
    deleteSavedPlace: (id: string) =>
      authenticatedRequest<{ deleted: boolean; id: string }>(
        `/api/v1/me/saved-places/${encodeURIComponent(id)}`,
        { method: 'DELETE' },
      ),
  },
};

/**
 * A truthful client-side placeholder for an unavailable environmental request.
 * It deliberately carries no measurements and is never a demo/data fallback.
 */
export function unavailableSummary(city: string, lat: number, lon: number, reason?: string): AirSummary {
  return {
    location: { latitude: lat, longitude: lon, display_name: city },
    record_type: 'unknown',
    source: {
      provider: 'AIRWISE',
      source_name: 'AIRWISE environmental data availability',
      data_kind: 'unavailable',
      model_name: null,
      grid_resolution_km: null,
      time_step_hours: null,
      licence_note: 'No environmental source response is being displayed.',
    },
    retrieved_at: new Date().toISOString(),
    valid_time: null,
    quality_status: 'unavailable',
    pollutants: [],
    limitations: [
      reason || 'No verified environmental observation or model output is available for this location.',
      'A city-centre selection is approximate and cannot describe street-level conditions.',
    ],
  };
}

/**
 * Deterministic planning remains useful during a provider outage, but it must
 * state that it was not triggered by current local environmental readings.
 */
export function generalPreparednessPlan(
  persona: string = 'resident',
  budget: string = 'no_cost',
  routine: string[] = [],
  indoor: IndoorContextState = {
    cooking_or_combustion_present: false,
    visible_smoke: false,
    ventilation_limited: false,
  },
  options?: { goals?: GoalCode[]; timeOfDay?: TimeOfDay | null },
): PlanResponse {
  const routineLabel = routine.length > 0 ? routine.map((item) => item.replaceAll('_', ' ')).join(', ') : 'home routine';
  const contextLabel = `${persona.replaceAll('_', ' ')} · ${budget.replaceAll('_', ' ')} · ${routineLabel}`;
  const indoorAction = indoor.visible_smoke || indoor.cooking_or_combustion_present
    ? {
        id: 'indoor-source-control',
        title: 'Reduce indoor smoke at its source where practical',
        why: 'You noted indoor combustion or smoke. This is selected from your household context, not from an unmeasured room or outdoor reading.',
        timing: 'During cooking or any active indoor combustion',
        effort: 'low' as const,
        cost_band: 'no_cost' as const,
        evidence_ids: ['E011'],
        limitations: ['Indoor air has not been measured. Ventilation choices depend on indoor smoke, outdoor conditions, and household safety.'],
        relevant_pollutant_or_condition: 'Reported indoor combustion or smoke',
        priority: 'high' as const,
        data_source_ref: 'user_selected_indoor_context',
      }
    : {
        id: 'check-context-before-changing-routine',
        title: 'Check a verified local source before changing an outdoor routine',
        why: 'Current local environmental data is unavailable, so AIRWISE cannot infer a safe timing window for this location.',
        timing: 'Before travel or prolonged outdoor activity',
        effort: 'low' as const,
        cost_band: 'no_cost' as const,
        evidence_ids: ['E003'],
        limitations: ['This is general preparedness guidance, not a current local air-quality recommendation.'],
        relevant_pollutant_or_condition: 'No current environmental reading',
        priority: 'medium' as const,
        data_source_ref: 'unavailable_environmental_data',
      };

  return {
    plan_id: 'general-preparedness',
    rule_version: 'airwise-general-preparedness-1.0.0',
    record_type: 'unknown',
    limitations: [
      `Built from your selected context (${contextLabel})${options?.timeOfDay ? ` and ${options.timeOfDay} activity window` : ''}; not triggered by current local environmental measurements.`,
      'No official CPCB AQI, station observation, or model concentration is implied while data is unavailable.',
    ],
    actions: [
      indoorAction,
    ],
  };
}

export function toPlanBody(
  persona: string,
  budget: string,
  routine: string[],
  summary: AirSummary,
  indoor: IndoorContextState,
  options?: { goals?: GoalCode[]; timeOfDay?: TimeOfDay | null },
) {
  return {
    latitude: summary.location.latitude,
    longitude: summary.location.longitude,
    persona,
    budget_preference: budget,
    routine,
    indoor_context: indoor,
    air_record_type: summary.record_type,
    quality_status: summary.quality_status ?? null,
    source_name: summary.source?.source_name ?? null,
    location_label: summary.location?.display_name ?? null,
    pollutants: summary.pollutants as Pollutant[],
    ...(options?.goals && options.goals.length > 0 ? { goals: options.goals } : {}),
    ...(options?.timeOfDay ? { time_of_day: options.timeOfDay } : {}),
  };
}
