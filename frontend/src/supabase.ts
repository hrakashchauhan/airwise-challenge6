import { createClient, type Session, type SupabaseClient, type User } from '@supabase/supabase-js';
import type { Action, AirSummary, City, PlanResponse } from './types';

export type { Session, User };

export type CloudAirCheck = {
  id: string;
  saved_at: string;
  location_snapshot: {
    city: string;
    state: string;
    latitude_rounded: number;
    longitude_rounded: number;
  };
  data_snapshot: AirSummary;
};

export type CloudPlanItem = {
  id: string;
  saved_at: string;
  location_snapshot: {
    city: string;
    state: string;
  };
  plan_snapshot: PlanResponse;
};

export type CloudActionItem = {
  id: string;
  action_id: string;
  rule_id: string;
  rule_version: string;
  title_snapshot: string;
  status: 'saved' | 'started' | 'completed' | 'not_feasible' | 'dismissed';
  status_updated_at: string;
};

export type CloudProfileState = {
  displayName: string;
  persona: string;
  budget: string;
  historyEnabled: boolean;
};

export type LocalSavedCheck = {
  id: string;
  city: string;
  savedAt: string;
  mode: 'demo' | 'live';
  actions: string[];
};

const VALID_UI_PERSONAS = new Set([
  'resident',
  'student_commuter',
  'outdoor_worker',
  'caregiver',
  'household_cook',
  'older_adult',
]);

export function toDbPersona(persona: string): string {
  switch (persona) {
    case 'resident':
      return 'home';
    case 'student_commuter':
      return 'commuter';
    case 'outdoor_worker':
      return 'outdoor_worker';
    case 'caregiver':
      return 'caregiver';
    default:
      return 'other';
  }
}

export function fromDbPersona(dbPersona: string | null | undefined, scheduleContext?: string | null): string {
  if (scheduleContext && VALID_UI_PERSONAS.has(scheduleContext)) {
    return scheduleContext;
  }
  switch (dbPersona) {
    case 'home':
    case 'resident':
      return 'resident';
    case 'commuter':
    case 'student':
    case 'student_commuter':
      return 'student_commuter';
    case 'outdoor_worker':
      return 'outdoor_worker';
    case 'caregiver':
      return 'caregiver';
    case 'household_cook':
      return 'household_cook';
    case 'older_adult':
      return 'older_adult';
    default:
      return 'resident';
  }
}

export function toDbBudget(budget: string): string {
  if (budget === 'no_cost') return 'free_only';
  if (budget === 'low_cost' || budget === 'flexible') return budget;
  return 'not_set';
}

export function fromDbBudget(dbBudget: string | null | undefined): string {
  if (dbBudget === 'free_only' || dbBudget === 'no_cost') return 'no_cost';
  if (dbBudget === 'low_cost' || dbBudget === 'flexible') return dbBudget;
  return 'no_cost';
}

function getSupabaseEnv(): { url: string; key: string } {
  const url = (import.meta.env.VITE_SUPABASE_URL ?? '').trim();
  const key = (import.meta.env.VITE_SUPABASE_PUBLISHABLE_KEY ?? '').trim();
  return { url, key };
}

export function isSupabaseConfigured(): boolean {
  const { url, key } = getSupabaseEnv();
  return Boolean(url && key);
}

let cachedClient: SupabaseClient | null = null;

export function getSupabaseClient(): SupabaseClient | null {
  if (!isSupabaseConfigured()) {
    return null;
  }
  if (!cachedClient) {
    const { url, key } = getSupabaseEnv();
    cachedClient = createClient(url, key, {
      auth: {
        flowType: 'pkce',
        persistSession: true,
        autoRefreshToken: true,
        detectSessionInUrl: true,
      },
    });
  }
  return cachedClient;
}

function requireClient(): SupabaseClient {
  const client = getSupabaseClient();
  if (!client) {
    throw new Error('Account sync is not configured in this environment.');
  }
  return client;
}

export async function fetchUserProfileAndPrefs(userId: string): Promise<CloudProfileState> {
  const client = requireClient();
  const [{ data: profileData, error: profileErr }, { data: prefData, error: prefErr }] = await Promise.all([
    client.from('profiles').select('display_name').eq('id', userId).maybeSingle(),
    client
      .from('user_preferences')
      .select('persona, schedule_context, budget_preference, history_enabled')
      .eq('user_id', userId)
      .maybeSingle(),
  ]);

  if (profileErr) throw new Error(profileErr.message);
  if (prefErr) throw new Error(prefErr.message);

  return {
    displayName: profileData?.display_name ?? '',
    persona: fromDbPersona(prefData?.persona, prefData?.schedule_context),
    budget: fromDbBudget(prefData?.budget_preference),
    historyEnabled: Boolean(prefData?.history_enabled),
  };
}

export async function saveUserProfileAndPrefs(userId: string, state: CloudProfileState): Promise<void> {
  const client = requireClient();
  const trimmedName = state.displayName.trim().slice(0, 80);

  const { error: profileErr } = await client
    .from('profiles')
    .update({ display_name: trimmedName || null, onboarding_completed: true })
    .eq('id', userId);
  if (profileErr) throw new Error(profileErr.message);

  const { error: prefErr } = await client
    .from('user_preferences')
    .update({
      persona: toDbPersona(state.persona),
      schedule_context: state.persona,
      budget_preference: toDbBudget(state.budget),
      history_enabled: state.historyEnabled,
    })
    .eq('user_id', userId);
  if (prefErr) throw new Error(prefErr.message);
}

export async function fetchCloudAirChecks(
  userId: string,
  page = 0,
  pageSize = 20,
): Promise<{ items: CloudAirCheck[]; hasMore: boolean }> {
  const client = requireClient();
  const from = page * pageSize;
  const to = from + pageSize;
  const { data, error } = await client
    .from('air_check_history')
    .select('id, saved_at, location_snapshot, data_snapshot')
    .eq('user_id', userId)
    .order('saved_at', { ascending: false })
    .range(from, to);

  if (error) throw new Error(error.message);
  const rows = (data ?? []) as CloudAirCheck[];
  return {
    items: rows.slice(0, pageSize),
    hasMore: rows.length > pageSize,
  };
}

export async function saveCloudAirCheck(userId: string, city: City, summary: AirSummary): Promise<void> {
  const client = requireClient();
  const { error } = await client.from('air_check_history').insert({
    user_id: userId,
    location_snapshot: {
      city: city.city,
      state: city.state,
      latitude_rounded: Number(city.latitude.toFixed(1)),
      longitude_rounded: Number(city.longitude.toFixed(1)),
    },
    data_snapshot: summary,
    snapshot_schema_version: '1',
  });
  if (error) throw new Error(error.message);
}

export async function deleteCloudAirCheck(userId: string, id: string): Promise<void> {
  const client = requireClient();
  const { error } = await client.from('air_check_history').delete().eq('id', id).eq('user_id', userId);
  if (error) throw new Error(error.message);
}

export async function clearCloudAirChecks(userId: string): Promise<void> {
  const client = requireClient();
  const { error } = await client.from('air_check_history').delete().eq('user_id', userId);
  if (error) throw new Error(error.message);
}

export async function fetchCloudPlans(
  userId: string,
  page = 0,
  pageSize = 20,
): Promise<{ items: CloudPlanItem[]; hasMore: boolean }> {
  const client = requireClient();
  const from = page * pageSize;
  const to = from + pageSize;
  const { data, error } = await client
    .from('plan_history')
    .select('id, saved_at, location_snapshot, plan_snapshot')
    .eq('user_id', userId)
    .order('saved_at', { ascending: false })
    .range(from, to);

  if (error) throw new Error(error.message);
  const rows = (data ?? []) as CloudPlanItem[];
  return {
    items: rows.slice(0, pageSize),
    hasMore: rows.length > pageSize,
  };
}

export async function saveCloudPlan(userId: string, city: City, plan: PlanResponse): Promise<void> {
  const client = requireClient();
  const { error } = await client.from('plan_history').insert({
    user_id: userId,
    location_snapshot: {
      city: city.city,
      state: city.state,
    },
    plan_snapshot: plan,
    snapshot_schema_version: '1',
  });
  if (error) throw new Error(error.message);
}

export async function deleteCloudPlan(userId: string, id: string): Promise<void> {
  const client = requireClient();
  const { error } = await client.from('plan_history').delete().eq('id', id).eq('user_id', userId);
  if (error) throw new Error(error.message);
}

export async function fetchCloudActions(
  userId: string,
  page = 0,
  pageSize = 20,
): Promise<{ items: CloudActionItem[]; hasMore: boolean }> {
  const client = requireClient();
  const from = page * pageSize;
  const to = from + pageSize;
  const { data, error } = await client
    .from('action_history')
    .select('id, action_id, rule_id, rule_version, title_snapshot, status, status_updated_at')
    .eq('user_id', userId)
    .order('status_updated_at', { ascending: false })
    .range(from, to);

  if (error) throw new Error(error.message);
  const rows = (data ?? []) as CloudActionItem[];
  return {
    items: rows.slice(0, pageSize),
    hasMore: rows.length > pageSize,
  };
}

export async function recordCloudActionStatus(
  userId: string,
  action: Action,
  ruleVersion: string,
  status: 'saved' | 'started' | 'completed' | 'not_feasible' | 'dismissed',
): Promise<void> {
  const client = requireClient();
  const { error } = await client.from('action_history').insert({
    user_id: userId,
    action_id: action.id.slice(0, 120),
    rule_id: action.id.slice(0, 120),
    rule_version: ruleVersion.slice(0, 40),
    title_snapshot: action.title.slice(0, 180),
    status,
    status_updated_at: new Date().toISOString(),
  });
  if (error) throw new Error(error.message);
}

export async function importGuestChecksToCloud(userId: string, localChecks: LocalSavedCheck[]): Promise<number> {
  if (localChecks.length === 0) return 0;
  const client = requireClient();
  const rows = localChecks.slice(0, 50).map((item) => ({
    user_id: userId,
    location_snapshot: {
      city: item.city,
      state: 'Imported from device',
      latitude_rounded: null,
      longitude_rounded: null,
    },
    data_snapshot: {
      imported_from_device: true,
      mode: item.mode,
      saved_at: item.savedAt,
      actions_completed: item.actions,
    },
    snapshot_schema_version: '1',
    saved_at: item.savedAt,
  }));
  const { error } = await client.from('air_check_history').insert(rows);
  if (error) throw new Error(error.message);
  return rows.length;
}
