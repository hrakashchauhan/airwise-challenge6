import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react';
import { getStrings, type AppLocale, type I18nStrings } from '../domain/i18n';

export type ThemePreference = 'light' | 'dark' | 'system';
export type ResolvedTheme = 'light' | 'dark';

const THEME_STORAGE_KEY = 'airwise-theme';
const LOCALE_STORAGE_KEY = 'airwise-locale';

function readStoredThemePreference(): ThemePreference {
  try {
    const raw = localStorage.getItem(THEME_STORAGE_KEY);
    if (raw === 'light' || raw === 'dark' || raw === 'system') return raw;
    return 'system';
  } catch {
    return 'system';
  }
}

function readStoredLocale(): AppLocale {
  try {
    return localStorage.getItem(LOCALE_STORAGE_KEY) === 'hi' ? 'hi' : 'en';
  } catch {
    return 'en';
  }
}

function getSystemDark(): boolean {
  if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') {
    return false;
  }
  return window.matchMedia('(prefers-color-scheme: dark)').matches;
}

type ThemeContextValue = {
  preference: ThemePreference;
  resolvedTheme: ResolvedTheme;
  prefersReducedMotion: boolean;
  locale: AppLocale;
  t: I18nStrings;
  setPreference: (next: ThemePreference) => void;
  cycleTheme: () => void;
  setLocale: (next: AppLocale) => void;
};

const ThemeContext = createContext<ThemeContextValue | null>(null);

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [preference, setPreferenceState] = useState<ThemePreference>(() =>
    readStoredThemePreference(),
  );
  const [locale, setLocaleState] = useState<AppLocale>(() => readStoredLocale());
  const [systemDark, setSystemDark] = useState<boolean>(() => getSystemDark());
  const [prefersReducedMotion, setPrefersReducedMotion] = useState<boolean>(() => {
    if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') return false;
    return window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  });

  useEffect(() => {
    if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') return;
    const darkMq = window.matchMedia('(prefers-color-scheme: dark)');
    const motionMq = window.matchMedia('(prefers-reduced-motion: reduce)');
    const onDarkChange = (e: MediaQueryListEvent) => setSystemDark(e.matches);
    const onMotionChange = (e: MediaQueryListEvent) => setPrefersReducedMotion(e.matches);

    darkMq.addEventListener?.('change', onDarkChange);
    motionMq.addEventListener?.('change', onMotionChange);
    return () => {
      darkMq.removeEventListener?.('change', onDarkChange);
      motionMq.removeEventListener?.('change', onMotionChange);
    };
  }, []);

  const resolvedTheme: ResolvedTheme =
    preference === 'system' ? (systemDark ? 'dark' : 'light') : preference;

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', resolvedTheme);
    const meta = document.getElementById('airwise-theme-color');
    if (meta) {
      meta.setAttribute('content', resolvedTheme === 'dark' ? '#0B0F0D' : '#F5F5F2');
    }
  }, [resolvedTheme]);

  useEffect(() => {
    document.documentElement.setAttribute('lang', locale);
  }, [locale]);

  const setPreference = useCallback((next: ThemePreference) => {
    setPreferenceState(next);
    try {
      localStorage.setItem(THEME_STORAGE_KEY, next);
    } catch {
      // Ignore storage failures
    }
  }, []);

  const setLocale = useCallback((next: AppLocale) => {
    const normalized: AppLocale = next === 'hi' ? 'hi' : 'en';
    setLocaleState(normalized);
    try {
      localStorage.setItem(LOCALE_STORAGE_KEY, normalized);
    } catch {
      // Ignore storage failures
    }
  }, []);

  const cycleTheme = useCallback(() => {
    setPreference(resolvedTheme === 'light' ? 'dark' : 'light');
  }, [resolvedTheme, setPreference]);

  const t = useMemo(() => getStrings(locale), [locale]);

  const value = useMemo(
    () => ({
      preference,
      resolvedTheme,
      prefersReducedMotion,
      locale,
      t,
      setPreference,
      cycleTheme,
      setLocale,
    }),
    [preference, resolvedTheme, prefersReducedMotion, locale, t, setPreference, cycleTheme, setLocale],
  );

  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;
}

export function useTheme(): ThemeContextValue {
  const ctx = useContext(ThemeContext);
  if (!ctx) {
    throw new Error('useTheme must be used inside ThemeProvider.');
  }
  return ctx;
}
