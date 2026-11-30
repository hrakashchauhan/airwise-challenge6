import { createClient, type Session, type SupabaseClient, type User } from '@supabase/supabase-js';
import { sanitizeInternalRedirect } from './domain/validation';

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
let cachedEnvSignature = '';

type ClerkSessionAccess = {
  getToken: (refresh: boolean) => Promise<string | null>;
  signOut: () => Promise<unknown>;
};

let clerkSession: ClerkSessionAccess | null = null;

function usesClerk(): boolean {
  return Boolean(import.meta.env.VITE_CLERK_PUBLISHABLE_KEY?.trim());
}

export function setClerkSessionAccess(access: ClerkSessionAccess | null): () => void {
  clerkSession = access;
  return () => {
    if (clerkSession === access) clerkSession = null;
  };
}

export async function signOutClerkSession(): Promise<boolean> {
  if (!usesClerk()) return false;
  const session = clerkSession;
  clerkSession = null;
  await session?.signOut();
  return true;
}

async function getClerkAccessToken(refresh: boolean): Promise<string | null> {
  const session = clerkSession;
  if (!session) return null;

  try {
    const token = await session.getToken(refresh);
    return session === clerkSession ? token : null;
  } catch {
    return null;
  }
}

export function getSupabaseClient(): SupabaseClient | null {
  if (!isSupabaseConfigured()) {
    return null;
  }
  const { url, key } = getSupabaseEnv();
  const sig = `${url}|${key}`;
  if (!cachedClient || cachedEnvSignature !== sig) {
    cachedEnvSignature = sig;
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
  if (usesClerk()) return getClerkAccessToken(false);
  const client = getSupabaseClient();
  if (!client) return null;
  const { data, error } = await client.auth.getSession();
  if (error || !data.session?.access_token) {
    return null;
  }
  return data.session.access_token;
}

export async function refreshAccessToken(): Promise<string | null> {
  if (usesClerk()) return getClerkAccessToken(true);
  const client = getSupabaseClient();
  if (!client) return null;
  const { data, error } = await client.auth.refreshSession();
  if (error || !data.session?.access_token) {
    return null;
  }
  return data.session.access_token;
}

export async function signInWithGoogleOAuth(returnTo = '/'): Promise<{ errorMessage: string | null }> {
  const client = getSupabaseClient();
  if (!client) {
    return {
      errorMessage:
        'Supabase authentication is not configured in this build. Set VITE_SUPABASE_URL and VITE_SUPABASE_PUBLISHABLE_KEY first.',
    };
  }
  const safeNext = sanitizeInternalRedirect(returnTo, '/');
  const redirectUrl = `${window.location.origin}/auth/callback?next=${encodeURIComponent(safeNext)}`;

  const { error } = await client.auth.signInWithOAuth({
    provider: 'google',
    options: {
      redirectTo: redirectUrl,
    },
  });

  if (error) {
    return { errorMessage: error.message };
  }
  return { errorMessage: null };
}

export function parseAuthCallbackState(search: string, hash: string): {
  errorCode: string | null;
  errorDescription: string | null;
  isExpiredOrInvalidLink: boolean;
  nextPath: string;
  type: string | null;
} {
  const queryParams = new URLSearchParams(search.startsWith('?') ? search.slice(1) : search);
  const hashParams = new URLSearchParams(hash.startsWith('#') ? hash.slice(1) : hash);

  const errorCode =
    queryParams.get('error_code') ||
    hashParams.get('error_code') ||
    queryParams.get('error') ||
    hashParams.get('error');
  const rawDesc =
    queryParams.get('error_description') ||
    hashParams.get('error_description') ||
    null;
  const errorDescription = rawDesc ? rawDesc.replace(/\+/g, ' ') : null;
  const type = queryParams.get('type') || hashParams.get('type') || null;
  const nextPath = sanitizeInternalRedirect(queryParams.get('next'), '/');

  const combined = `${errorCode ?? ''} ${errorDescription ?? ''}`.toLowerCase();
  const isExpiredOrInvalidLink =
    combined.includes('expired') ||
    combined.includes('invalid') ||
    combined.includes('otp_expired') ||
    combined.includes('flow_state_not_found');

  return {
    errorCode,
    errorDescription,
    isExpiredOrInvalidLink,
    nextPath,
    type,
  };
}
