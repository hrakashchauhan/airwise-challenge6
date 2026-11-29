import { createClient, type Session, type SupabaseClient, type User } from '@supabase/supabase-js';

export type { Session, User };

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
    case 'household_cook':
      return 'household_cook';
    case 'older_adult':
      return 'older_adult';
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

export async function getAccessToken(): Promise<string | null> {
  const client = getSupabaseClient();
  if (!client) return null;
  const { data, error } = await client.auth.getSession();
  if (error || !data.session?.access_token) {
    return null;
  }
  return data.session.access_token;
}

export async function refreshAccessToken(): Promise<string | null> {
  const client = getSupabaseClient();
  if (!client) return null;
  const { data, error } = await client.auth.refreshSession();
  if (error || !data.session?.access_token) {
    return null;
  }
  return data.session.access_token;
}
