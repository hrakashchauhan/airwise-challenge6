import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from 'react';
import { api, ApiError } from '../api';
import { useTheme } from './ThemeContext';
import {
  fromDbBudget,
  fromDbPersona,
  getSupabaseClient,
  isSupabaseConfigured,
  type LocalSavedCheck,
  type User,
} from '../supabase';
import type {
  Action,
  ActionReasonCode,
  ActionStatus,
  AirSummary,
  AiUsageStatus,
  BudgetCode,
  City,
  CloudActionItem,
  CloudAirCheck,
  CloudPlanItem,
  CloudPreferences,
  GoalCode,
  HistoryReport,
  PersonaCode,
  PlanResponse,
  RoutineActivity,
} from '../types';

type AuthContextValue = {
  supabaseConfigured: boolean;
  authConfigured: boolean;
  user: User | null;
  authLoading: boolean;
  recoveryMode: boolean;
  sessionExpired: boolean;
  displayName: string;
  locale: 'en' | 'hi';
  historyEnabled: boolean;
  cloudPreferences: CloudPreferences | null;
  cloudChecks: CloudAirCheck[];
  cloudChecksPage: number;
  cloudChecksMore: boolean;
  cloudPlans: CloudPlanItem[];
  cloudActions: CloudActionItem[];
  reportWindow: 'weekly' | 'monthly';
  cloudReport: HistoryReport | null;
  reportError: string;
  aiUsage: AiUsageStatus | null;
  cloudBusy: boolean;
  cloudError: string;
  setDisplayName: (name: string) => void;
  setLocale: (loc: 'en' | 'hi') => void;
  setHistoryEnabled: (enabled: boolean) => void;
  clearRecoveryMode: () => void;
  dismissSessionExpired: () => void;
  loadCloudData: (page?: number, append?: boolean, windowKind?: 'weekly' | 'monthly') => Promise<void>;
  switchReportWindow: (windowKind: 'weekly' | 'monthly') => Promise<void>;
  saveProfileAndPreferences: (params: {
    persona: PersonaCode;
    budget: BudgetCode;
    routine: RoutineActivity[];
    goals: GoalCode[];
    historyEnabled?: boolean;
  }) => Promise<boolean>;
  saveCloudAirCheck: (city: City, summary: AirSummary) => Promise<boolean>;
  deleteCloudAirCheck: (id: string) => Promise<boolean>;
  clearCloudAirChecks: () => Promise<boolean>;
  importLocalChecks: (items: LocalSavedCheck[]) => Promise<number | null>;
  saveCloudPlan: (city: City, plan: PlanResponse) => Promise<boolean>;
  deleteCloudPlan: (id: string) => Promise<boolean>;
  recordCloudAction: (
    action: Action,
    ruleVersion: string,
    status: ActionStatus,
    reasonCode?: ActionReasonCode | null,
  ) => Promise<void>;
  signOut: () => Promise<void>;
};

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const { locale, setLocale } = useTheme();
  const supabaseConfigured = isSupabaseConfigured();
  const authConfigured = supabaseConfigured || Boolean(import.meta.env.VITE_CLERK_PUBLISHABLE_KEY?.trim());
  const [user, setUser] = useState<User | null>(null);
  const [authLoading, setAuthLoading] = useState<boolean>(() => supabaseConfigured);
  const [recoveryMode, setRecoveryMode] = useState(false);
  const [sessionExpired, setSessionExpired] = useState(false);

  const [displayName, setDisplayName] = useState('');
  const [historyEnabled, setHistoryEnabled] = useState(true);
  const [cloudPreferences, setCloudPreferences] = useState<CloudPreferences | null>(null);
  const [cloudChecks, setCloudChecks] = useState<CloudAirCheck[]>([]);
  const [cloudChecksPage, setCloudChecksPage] = useState(0);
  const [cloudChecksMore, setCloudChecksMore] = useState(false);
  const [cloudPlans, setCloudPlans] = useState<CloudPlanItem[]>([]);
  const [cloudActions, setCloudActions] = useState<CloudActionItem[]>([]);
  const [reportWindow, setReportWindow] = useState<'weekly' | 'monthly'>('weekly');
  const [cloudReport, setCloudReport] = useState<HistoryReport | null>(null);
  const [reportError, setReportError] = useState('');
  const [aiUsage, setAiUsage] = useState<AiUsageStatus | null>(null);
  const [cloudBusy, setCloudBusy] = useState(false);
  const [cloudError, setCloudError] = useState('');

  // Deduplicate initial cloud hydration across getSession() and onAuthStateChange
  const hydratedUserIdRef = useRef<string | null>(null);
  const hydratingUserIdRef = useRef<string | null>(null);

  const clearCloudState = useCallback(() => {
    hydratedUserIdRef.current = null;
    hydratingUserIdRef.current = null;
    setDisplayName('');
    setHistoryEnabled(true);
    setCloudPreferences(null);
    setCloudChecks([]);
    setCloudChecksPage(0);
    setCloudChecksMore(false);
    setCloudPlans([]);
    setCloudActions([]);
    setCloudReport(null);
    setReportError('');
    setAiUsage(null);
    setCloudError('');
  }, []);

  const handleAuthApiFailure = useCallback((err: unknown, fallbackMsg: string) => {
    if (err instanceof ApiError && err.isAborted) return;
    if (err instanceof ApiError && err.status === 401) {
      setSessionExpired(true);
    }
    setCloudError(err instanceof Error ? err.message : fallbackMsg);
  }, []);

  const loadReport = useCallback(async (windowKind: 'weekly' | 'monthly') => {
    setReportError('');
    try {
      const report =
        windowKind === 'weekly'
          ? await api.me.getWeeklyReport()
          : await api.me.getMonthlyReport();
      setCloudReport(report);
    } catch (err) {
      setReportError(
        err instanceof Error ? err.message : 'Could not load history report right now.',
      );
    }
  }, []);

  const loadAiQuota = useCallback(async () => {
    try {
      const quota = await api.me.getAiUsage();
      setAiUsage(quota);
    } catch {
      // Optional endpoint; ignore if unavailable
    }
  }, []);

  const loadCloudData = useCallback(
    async (page = 0, append = false, windowKind: 'weekly' | 'monthly' = reportWindow) => {
      setCloudBusy(true);
      setCloudError('');
      try {
        let profile;
        try {
          profile = await api.me.getProfile();
        } catch (err) {
          if (err instanceof ApiError && err.status === 404) {
            profile = await api.me.createProfile({
              display_name: null,
              locale,
              onboarding_completed: false,
            });
          } else {
            throw err;
          }
        }

        const [prefs, checksRes, plansRes, actionsRes] = await Promise.all([
          api.me.getPreferences(),
          api.me.listAirChecks(page, 20),
          api.me.listPlans(0, 20),
          api.me.listActions(0, 20),
        ]);

        setDisplayName(profile.display_name ?? '');
        if (profile.locale === 'hi') {
          setLocale('hi');
        } else if (profile.locale === 'en' && !localStorage.getItem('airwise-locale')) {
          setLocale('en');
        }
        setCloudPreferences({
          ...prefs,
          persona: fromDbPersona(prefs.persona),
          budget_preference: fromDbBudget(prefs.budget_preference),
        });
        setHistoryEnabled(prefs.history_enabled ?? true);
        setCloudChecks((prev) => (append ? [...prev, ...checksRes.items] : checksRes.items));
        setCloudChecksPage(page);
        setCloudChecksMore(checksRes.has_more);
        setCloudPlans(plansRes.items);
        setCloudActions(actionsRes.items);
        void loadReport(windowKind);
        void loadAiQuota();
      } catch (err) {
        if (err instanceof ApiError && err.isAborted) return;
        if (err instanceof ApiError && err.status === 401) {
          setSessionExpired(true);
        }
        setCloudError(
          err instanceof Error
            ? `Account data unavailable: ${err.message}`
            : 'Account data unavailable right now.',
        );
      } finally {
        setCloudBusy(false);
      }
    },
    [loadAiQuota, loadReport, locale, reportWindow, setLocale],
  );

  const hydrateForUserOnce = useCallback(
    (userId: string) => {
      if (hydratedUserIdRef.current === userId || hydratingUserIdRef.current === userId) {
        return;
      }
      hydratingUserIdRef.current = userId;
      void loadCloudData(0, false).finally(() => {
        if (hydratingUserIdRef.current === userId) {
          hydratingUserIdRef.current = null;
          hydratedUserIdRef.current = userId;
        }
      });
    },
    [loadCloudData],
  );

  useEffect(() => {
    const clerkConfigured = Boolean(import.meta.env.VITE_CLERK_PUBLISHABLE_KEY?.trim());
    if (!clerkConfigured) return;

    const handleClerkAuth = (event: Event) => {
      const detail = (event as CustomEvent<{
        id?: string;
        email?: string | null;
        displayName?: string;
      } | null>).detail;
      if (!detail?.id) {
        clearCloudState();
        setUser(null);
        setAuthLoading(false);
        return;
      }
      const clerkUser = {
        id: detail.id,
        email: detail.email ?? undefined,
        user_metadata: { display_name: detail.displayName },
      } as unknown as User;
      setUser(clerkUser);
      setAuthLoading(false);
      setSessionExpired(false);
      hydrateForUserOnce(detail.id);
    };

    window.addEventListener('airwise-clerk-auth', handleClerkAuth);
    return () => window.removeEventListener('airwise-clerk-auth', handleClerkAuth);
  }, [clearCloudState, hydrateForUserOnce]);

  useEffect(() => {
    const client = getSupabaseClient();
    if (!client) {
      setAuthLoading(false);
      return;
    }
    let mounted = true;
    client.auth
      .getSession()
      .then(({ data }) => {
        if (!mounted) return;
        const nextUser = data.session?.user ?? null;
        setUser(nextUser);
        setAuthLoading(false);
        if (nextUser) {
          setSessionExpired(false);
          hydrateForUserOnce(nextUser.id);
        }
      })
      .catch(() => {
        if (mounted) setAuthLoading(false);
      });

    const {
      data: { subscription },
    } = client.auth.onAuthStateChange((event, session) => {
      if (!mounted) return;
      if (event === 'PASSWORD_RECOVERY') {
        setRecoveryMode(true);
      }
      const nextUser = session?.user ?? null;
      setUser((prev) => {
        if (prev?.id && prev.id !== nextUser?.id) {
          clearCloudState();
        }
        return nextUser;
      });
      if (nextUser) {
        setSessionExpired(false);
        hydrateForUserOnce(nextUser.id);
      } else {
        clearCloudState();
        if (event === 'SIGNED_OUT') {
          setRecoveryMode(false);
        }
      }
    });

    return () => {
      mounted = false;
      subscription.unsubscribe();
    };
  }, [clearCloudState, hydrateForUserOnce]);

  const switchReportWindow = useCallback(
    async (windowKind: 'weekly' | 'monthly') => {
      setReportWindow(windowKind);
      await loadReport(windowKind);
    },
    [loadReport],
  );

  const saveProfileAndPreferences = useCallback(
    async (params: {
      persona: PersonaCode;
      budget: BudgetCode;
      routine: RoutineActivity[];
      goals: GoalCode[];
      historyEnabled?: boolean;
    }): Promise<boolean> => {
      if (!user) return false;
      setCloudError('');
      try {
        const trimmed = displayName.trim().slice(0, 80) || null;
        const nextHistoryEnabled = params.historyEnabled ?? historyEnabled;
        const [, updatedPrefs] = await Promise.all([
          api.me.updateProfile({
            display_name: trimmed,
            locale,
            onboarding_completed: true,
          }),
          api.me.updatePreferences({
            persona: params.persona,
            budget_preference: params.budget,
            routine: params.routine,
            goals: params.goals,
            history_enabled: nextHistoryEnabled,
          }),
        ]);
        setCloudPreferences({
          ...updatedPrefs,
          persona: fromDbPersona(updatedPrefs.persona),
          budget_preference: fromDbBudget(updatedPrefs.budget_preference),
        });
        setHistoryEnabled(nextHistoryEnabled);
        return true;
      } catch (err) {
        handleAuthApiFailure(err, 'Could not save profile and preferences.');
        return false;
      }
    },
    [displayName, handleAuthApiFailure, historyEnabled, locale, user],
  );

  const saveCloudAirCheck = useCallback(
    async (city: City, summary: AirSummary): Promise<boolean> => {
      if (!user) return false;
      setCloudError('');
      try {
        await api.me.saveAirCheck(city, summary);
        const res = await api.me.listAirChecks(0, 20);
        setCloudChecks(res.items);
        setCloudChecksPage(0);
        setCloudChecksMore(res.has_more);
        void loadReport(reportWindow);
        return true;
      } catch (err) {
        handleAuthApiFailure(err, 'Could not save air check to your account.');
        return false;
      }
    },
    [handleAuthApiFailure, loadReport, reportWindow, user],
  );

  const deleteCloudAirCheck = useCallback(
    async (id: string): Promise<boolean> => {
      if (!user) return false;
      setCloudError('');
      try {
        await api.me.deleteAirCheck(id);
        setCloudChecks((prev) => prev.filter((item) => item.id !== id));
        void loadReport(reportWindow);
        return true;
      } catch (err) {
        handleAuthApiFailure(err, 'Could not delete saved air check.');
        return false;
      }
    },
    [handleAuthApiFailure, loadReport, reportWindow, user],
  );

  const clearCloudAirChecks = useCallback(async (): Promise<boolean> => {
    if (!user) return false;
    setCloudError('');
    try {
      await api.me.clearAirChecks();
      setCloudChecks([]);
      setCloudChecksPage(0);
      setCloudChecksMore(false);
      void loadReport(reportWindow);
      return true;
    } catch (err) {
      handleAuthApiFailure(err, 'Could not clear saved air checks.');
      return false;
    }
  }, [handleAuthApiFailure, loadReport, reportWindow, user]);

  const importLocalChecks = useCallback(
    async (items: LocalSavedCheck[]): Promise<number | null> => {
      if (!user || items.length === 0) return 0;
      setCloudError('');
      try {
        const { imported_count } = await api.me.importAirChecks(items);
        const res = await api.me.listAirChecks(0, 20);
        setCloudChecks(res.items);
        setCloudChecksPage(0);
        setCloudChecksMore(res.has_more);
        void loadReport(reportWindow);
        return imported_count;
      } catch (err) {
        handleAuthApiFailure(err, 'Could not import device checks.');
        return null;
      }
    },
    [handleAuthApiFailure, loadReport, reportWindow, user],
  );

  const saveCloudPlan = useCallback(
    async (city: City, plan: PlanResponse): Promise<boolean> => {
      if (!user) return false;
      setCloudError('');
      try {
        await api.me.savePlan(city, plan);
        const res = await api.me.listPlans(0, 20);
        setCloudPlans(res.items);
        void loadReport(reportWindow);
        return true;
      } catch (err) {
        handleAuthApiFailure(err, 'Could not save daily plan to your account.');
        return false;
      }
    },
    [handleAuthApiFailure, loadReport, reportWindow, user],
  );

  const deleteCloudPlan = useCallback(
    async (id: string): Promise<boolean> => {
      if (!user) return false;
      setCloudError('');
      try {
        await api.me.deletePlan(id);
        setCloudPlans((prev) => prev.filter((item) => item.id !== id));
        void loadReport(reportWindow);
        return true;
      } catch (err) {
        handleAuthApiFailure(err, 'Could not delete saved plan.');
        return false;
      }
    },
    [handleAuthApiFailure, loadReport, reportWindow, user],
  );

  const recordCloudAction = useCallback(
    async (
      action: Action,
      ruleVersion: string,
      status: ActionStatus,
      reasonCode?: ActionReasonCode | null,
    ) => {
      if (!user) return;
      try {
        await api.me.recordAction(action, ruleVersion, status, reasonCode);
        const res = await api.me.listActions(0, 20);
        setCloudActions(res.items);
        void loadReport(reportWindow);
      } catch {
        // Non-blocking action telemetry
      }
    },
    [loadReport, reportWindow, user],
  );

  const signOut = useCallback(async () => {
    const clerk = (
      window as unknown as {
        Clerk?: { signOut?: (options?: { redirectUrl?: string }) => Promise<unknown> };
      }
    ).Clerk;
    const client = getSupabaseClient();
    clearCloudState();
    setUser(null);
    setRecoveryMode(false);
    setSessionExpired(false);
    if (clerk?.signOut) {
      await clerk.signOut({ redirectUrl: '/' });
      return;
    }
    if (client) {
      await client.auth.signOut();
    }
  }, [clearCloudState]);

  const value = useMemo<AuthContextValue>(
    () => ({
      supabaseConfigured,
      authConfigured,
      user,
      authLoading,
      recoveryMode,
      sessionExpired,
      displayName,
      locale,
      historyEnabled,
      cloudPreferences,
      cloudChecks,
      cloudChecksPage,
      cloudChecksMore,
      cloudPlans,
      cloudActions,
      reportWindow,
      cloudReport,
      reportError,
      aiUsage,
      cloudBusy,
      cloudError,
      setDisplayName,
      setLocale,
      setHistoryEnabled,
      clearRecoveryMode: () => setRecoveryMode(false),
      dismissSessionExpired: () => setSessionExpired(false),
      loadCloudData,
      switchReportWindow,
      saveProfileAndPreferences,
      saveCloudAirCheck,
      deleteCloudAirCheck,
      clearCloudAirChecks,
      importLocalChecks,
      saveCloudPlan,
      deleteCloudPlan,
      recordCloudAction,
      signOut,
    }),
    [
      aiUsage,
      authLoading,
      clearCloudAirChecks,
      cloudActions,
      cloudBusy,
      cloudChecks,
      cloudChecksMore,
      cloudChecksPage,
      cloudError,
      cloudPlans,
      cloudPreferences,
      cloudReport,
      reportError,
      deleteCloudAirCheck,
      deleteCloudPlan,
      displayName,
      historyEnabled,
      importLocalChecks,
      loadCloudData,
      locale,
      recordCloudAction,
      recoveryMode,
      reportWindow,
      saveCloudAirCheck,
      saveCloudPlan,
      saveProfileAndPreferences,
      sessionExpired,
      setLocale,
      signOut,
      supabaseConfigured,
      authConfigured,
      switchReportWindow,
      user,
    ],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error('useAuth must be used inside AuthProvider.');
  }
  return ctx;
}
