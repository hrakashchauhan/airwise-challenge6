import '@testing-library/jest-dom';
import { vi } from 'vitest';
import React from 'react';

// Mock ClerkProvider for tests
vi.mock('@clerk/react', () => ({
  ClerkProvider: ({ children }: { children: React.ReactNode }) => children,
  SignIn: () => React.createElement('div', { 'data-testid': 'clerk-signin' }, 'Sign In (Mock)'),
  SignUp: () => React.createElement('div', { 'data-testid': 'clerk-signup' }, 'Sign Up (Mock)'),
  useAuth: () => ({ isSignedIn: false, userId: null }),
  useUser: () => ({ user: null, isLoaded: true }),
}));

// Mock Supabase
vi.mock('../supabase', async (importOriginal) => {
  const actual = await importOriginal<typeof import('../supabase')>();
  return {
    ...actual,
    isSupabaseConfigured: () => true,
    signInWithGoogleOAuth: async () => ({ errorMessage: null }),
    getSupabaseClient: () => ({
      auth: {
        getSession: vi.fn().mockResolvedValue({ data: { session: null } }),
        refreshSession: vi.fn().mockResolvedValue({ data: { session: null } }),
        onAuthStateChange: (_cb: (event: string, session: unknown) => void) => {
          return { data: { subscription: { unsubscribe: vi.fn() } } };
        },
        signUp: vi.fn().mockResolvedValue({ data: { user: { id: 'u1' }, session: null }, error: null }),
        signInWithPassword: vi.fn().mockResolvedValue({ data: { user: { id: 'u1' }, session: { user: { id: 'u1' }, access_token: 'test-access-token-123' } }, error: null }),
        signInWithOAuth: vi.fn().mockResolvedValue({ data: { url: 'https://accounts.google.com' }, error: null }),
        resetPasswordForEmail: vi.fn().mockResolvedValue({ data: {}, error: null }),
        signOut: vi.fn().mockResolvedValue({ error: null }),
        updateUser: vi.fn().mockResolvedValue({ data: { user: { id: 'u1' } }, error: null }),
      },
    }),
  };
});

// Mock ResizeObserver
global.ResizeObserver = vi.fn().mockImplementation(() => ({
  observe: vi.fn(),
  unobserve: vi.fn(),
  disconnect: vi.fn(),
}));

// Mock matchMedia
Object.defineProperty(window, 'matchMedia', {
  writable: true,
  value: vi.fn().mockImplementation(query => ({
    matches: false,
    media: query,
    onchange: null,
    addListener: vi.fn(),
    removeListener: vi.fn(),
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
    dispatchEvent: vi.fn(),
  })),
});

// Mock localStorage
const localStorageMock = {
  getItem: vi.fn((key: string) => {
    const store: Record<string, string> = {
      'airwise-theme': 'system',
      'airwise-locale': 'en',
    };
    return store[key] || null;
  }),
  setItem: vi.fn(),
  removeItem: vi.fn(),
  clear: vi.fn(),
};
Object.defineProperty(window, 'localStorage', { value: localStorageMock });

// Mock navigator.geolocation
Object.defineProperty(navigator, 'geolocation', {
  configurable: true,
  writable: true,
  value: {
    getCurrentPosition: vi.fn(),
    watchPosition: vi.fn(),
  },
});

// Mock fetch globally
global.fetch = vi.fn();
