import { useCallback, useEffect, useMemo, useState, type FormEvent } from 'react';
import { api, ApiError, demoPlan, demoSummary, isLiveConfigured, toPlanBody } from '../api';
import {
  getSupabaseClient,
  isSupabaseConfigured,
  type LocalSavedCheck,
  type User,
} from '../supabase';
import type {
  AirSummary,
  City,
  CloudActionItem,
  CloudAirCheck,
  CloudPlanItem,
  ForecastResponse,
  HistoryReport,
  PlanResponse,
} from '../types';
import { AccountSection } from './AccountSection';
import cityData from '../cities.json';

type Tab = 'overview' | 'plan' | 'indoor' | 'ask' | 'history' | 'profile';
const cities = (cityData as { records: City[] }).records;
const labels: Record<Tab, string> = {
  overview: 'Overview',
  plan: 'Daily plan',
  indoor: 'Indoor air',
  ask: 'Ask AIRWISE',
  history: 'History',
  profile: 'Profile & privacy',
};
const pollutantNames: Record<string, string> = {
  pm2_5: 'PM2.5',
  pm10: 'PM10',
  no2: 'NO₂',
  o3: 'O₃',
  so2: 'SO₂',
  co: 'CO',
};
function readSaved(): LocalSavedCheck[] {
  try {
    return JSON.parse(localStorage.getItem('airwise-history') || '[]') as LocalSavedCheck[];
  } catch {
    return [];
  }
}
function formatDate(value: string) {
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? 'Time unavailable'
    : `${new Intl.DateTimeFormat('en-IN', {
        dateStyle: 'medium',
        timeStyle: 'short',
        timeZone: 'Asia/Kolkata',
      }).format(date)} IST`;
}
function Glyph({ name }: { name: string }) {
  const d: Record<string, string> = {
    leaf: 'M20 4c-8 0-14 4-14 11a5 5 0 005 5c7 0 11-6 9-16ZM4 21c3-6 7-9 13-13',
    home: 'M3 10.5 12 3l9 7.5V21h-6v-6H9v6H3z',
    clock: 'M12 8v5l3 2m6-3a9 9 0 11-18 0 9 9 0 0118 0',
    shield: 'M12 22s8-4 8-11V5l-8-3-8 3v6c0 7 8 11 8 11z',
    pin: 'M20 10c0 5-8 12-8 12S4 15 4 10a8 8 0 1116 0Zm-5 0a3 3 0 11-6 0 3 3 0 016 0',
    arrow: 'M5 12h14m-7-7 7 7-7 7',
    check: 'm5 12 4 4L19 6',
    info: 'M12 11v5m0-8h.01M22 12a10 10 0 11-20 0 10 10 0 0120 0',
    spark: 'm12 3 1.9 5.8L20 11l-6.1 2.2L12 19l-1.9-5.8L4 11l6.1-2.2L12 3Z',
  };
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.7"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d={d[name] || d.leaf} />
    </svg>
  );
}

export default function App() {
  const [tab, setTab] = useState<Tab>('overview');
  const [city, setCity] = useState<City>(cities.find((c) => c.city === 'Delhi')!);
  const [query, setQuery] = useState('');
  const [summary, setSummary] = useState<AirSummary>(() =>
    demoSummary(city.city, city.latitude, city.longitude),
  );
  const [plan, setPlan] = useState<PlanResponse>(() => demoPlan());
  const [forecast, setForecast] = useState<ForecastResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [sourceNote, setSourceNote] = useState('');
  const [serviceStatus, setServiceStatus] = useState<string>(() =>
    isLiveConfigured() ? 'Checking AIRWISE API…' : '',
  );
  const [mode, setMode] = useState<'demo' | 'live'>(isLiveConfigured() ? 'live' : 'demo');
  const [persona, setPersona] = useState('resident');
  const [budget, setBudget] = useState('no_cost');
  const [indoor, setIndoor] = useState({
    cooking_or_combustion_present: false,
    visible_smoke: false,
    ventilation_limited: false,
  });
  const [saved, setSaved] = useState<LocalSavedCheck[]>(readSaved);
  const [done, setDone] = useState<string[]>([]);
  const [question, setQuestion] = useState('');
  const [answer, setAnswer] = useState('');
  const [asking, setAsking] = useState(false);
  const [locationMessage, setLocationMessage] = useState('');

  // Supabase Auth session + FastAPI-owned cloud persistence state
  const [user, setUser] = useState<User | null>(null);
  const [authLoading, setAuthLoading] = useState<boolean>(() => isSupabaseConfigured());
  const [recoveryMode, setRecoveryMode] = useState(false);
  const [displayName, setDisplayName] = useState('');
  const [cloudChecks, setCloudChecks] = useState<CloudAirCheck[]>([]);
  const [cloudChecksPage, setCloudChecksPage] = useState(0);
  const [cloudChecksMore, setCloudChecksMore] = useState(false);
  const [cloudPlans, setCloudPlans] = useState<CloudPlanItem[]>([]);
  const [cloudActions, setCloudActions] = useState<CloudActionItem[]>([]);
  const [reportWindow, setReportWindow] = useState<'weekly' | 'monthly'>('weekly');
  const [cloudReport, setCloudReport] = useState<HistoryReport | null>(null);
  const [cloudError, setCloudError] = useState('');
  const [cloudBusy, setCloudBusy] = useState(false);

  const clearCloudState = useCallback(() => {
    setDisplayName('');
    setCloudChecks([]);
    setCloudChecksPage(0);
    setCloudChecksMore(false);
    setCloudPlans([]);
    setCloudActions([]);
    setCloudReport(null);
    setCloudError('');
  }, []);

  const loadReport = useCallback(async (windowKind: 'weekly' | 'monthly') => {
    try {
      const report =
        windowKind === 'weekly'
          ? await api.me.getWeeklyReport()
          : await api.me.getMonthlyReport();
      setCloudReport(report);
    } catch {
      // Keep main history functional if report fetch fails transiently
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
              locale: 'en',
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
        setPersona(prefs.persona || 'resident');
        setBudget(prefs.budget_preference || 'no_cost');
        setCloudChecks((prev) => (append ? [...prev, ...checksRes.items] : checksRes.items));
        setCloudChecksPage(page);
        setCloudChecksMore(checksRes.has_more);
        setCloudPlans(plansRes.items);
        setCloudActions(actionsRes.items);
        void loadReport(windowKind);
      } catch (err) {
        setCloudError(
          err instanceof Error
            ? `Account data unavailable: ${err.message}`
            : 'Account data unavailable right now.',
        );
      } finally {
        setCloudBusy(false);
      }
    },
    [loadReport, reportWindow],
  );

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
        if (nextUser) void loadCloudData(0, false);
      })
      .catch(() => {
        if (mounted) setAuthLoading(false);
      });

    const {
      data: { subscription },
    } = client.auth.onAuthStateChange((event, session) => {
      if (!mounted) return;
      if (event === 'PASSWORD_RECOVERY') setRecoveryMode(true);
      const nextUser = session?.user ?? null;
      setUser((prev) => {
        if (prev?.id && prev.id !== nextUser?.id) clearCloudState();
        return nextUser;
      });
      if (nextUser) {
        void loadCloudData(0, false);
      } else {
        clearCloudState();
        setRecoveryMode(false);
      }
    });
    return () => {
      mounted = false;
      subscription.unsubscribe();
    };
  }, [clearCloudState, loadCloudData]);

  const routines = useMemo(
    () =>
      persona === 'student_commuter'
        ? ['commute', 'school']
        : persona === 'outdoor_worker'
          ? ['outdoor_work', 'commute']
          : persona === 'household_cook'
            ? ['cooking', 'home']
            : persona === 'caregiver'
              ? ['caregiving', 'home']
              : persona === 'older_adult'
                ? ['home']
                : ['home'],
    [persona],
  );

  const load = useCallback(
    async (next: City, preferred = mode) => {
      setBusy(true);
      setError('');
      setLocationMessage('');
      if (preferred === 'demo' || !isLiveConfigured()) {
        const fixture = demoSummary(next.city, next.latitude, next.longitude);
        setSummary(fixture);
        setForecast(null);
        setPlan(demoPlan());
        setSourceNote('Demo mode active. No live source connection is configured.');
        setBusy(false);
        return;
      }
      try {
        const data = await api.summary(next.latitude, next.longitude);
        setSummary(data);
        setSourceNote('');
        try {
          const forecastData = await api.forecast(next.latitude, next.longitude);
          setForecast(forecastData);
        } catch {
          setForecast(null);
        }
        try {
          const computed = await api.plan(toPlanBody(persona, budget, routines, data, indoor));
          setPlan(computed);
        } catch {
          setPlan(demoPlan('unknown'));
          setError('Air data loaded, but the plan service is unavailable. General guidance is shown.');
        }
      } catch (err) {
        setSummary(demoSummary(next.city, next.latitude, next.longitude));
        setForecast(null);
        setPlan(demoPlan());
        setError(
          err instanceof Error
            ? `${err.message}. Showing the labelled demo state.`
            : 'AIRWISE service is unavailable. Showing the labelled demo state.',
        );
        setSourceNote('Live data could not be loaded.');
      } finally {
        setBusy(false);
      }
    },
    [mode, persona, budget, routines, indoor],
  );

  useEffect(() => {
    void load(city);
  }, [city, mode]);

  const checkHealthAndSources = useCallback(() => {
    if (!isLiveConfigured()) return;
    setServiceStatus('Checking AIRWISE API…');
    api
      .health()
      .then((r) => {
        if (r && r.status === 'ok' && r.api_version) {
          setServiceStatus(`API connected · v${r.api_version}`);
        } else {
          setServiceStatus('AIRWISE API unavailable');
        }
      })
      .catch(() => setServiceStatus('AIRWISE API unavailable'));
    api
      .sources()
      .then((r) => {
        const enabled = r.sources.filter((s) => s.status === 'available' || s.status === 'stale');
        setSourceNote(
          enabled.length
            ? `${enabled.length} environmental source${enabled.length === 1 ? '' : 's'} report status.`
            : 'No environmental source is currently available.',
        );
      })
      .catch(() => setSourceNote('Source status is unavailable.'));
  }, []);

  useEffect(() => {
    checkHealthAndSources();
  }, [checkHealthAndSources]);

  const selectCity = (c: City) => {
    setCity(c);
    setQuery('');
    setTab('overview');
  };

  const chooseLocation = () => {
    if (!navigator.geolocation) {
      setLocationMessage('Location is not available in this browser. Choose a city instead.');
      return;
    }
    setLocationMessage('Waiting for your permission…');
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        const picked = {
          city: 'Approximate location',
          state: 'Browser location',
          latitude: pos.coords.latitude,
          longitude: pos.coords.longitude,
          precision: 'browser_approximate',
        };
        setCity(picked);
        setLocationMessage(
          'Approximate location selected. Coordinates are used to request air context and are not saved to history unless you save a check.',
        );
      },
      (e) =>
        setLocationMessage(
          e.code === 1
            ? 'Location permission was not granted. You can still choose a city.'
            : 'Could not retrieve location. You can still choose a city.',
        ),
      { enableHighAccuracy: false, timeout: 10000, maximumAge: 300000 },
    );
  };

  const updatePref = async (key: 'persona' | 'budget', value: string) => {
    if (key === 'persona') setPersona(value);
    else setBudget(value);
  };

  useEffect(() => {
    if (isLiveConfigured() && mode === 'live') {
      const timer = window.setTimeout(() => {
        void load(city, 'live');
      }, 250);
      return () => window.clearTimeout(timer);
    }
  }, [persona, budget, indoor]);

  const toggleDone = (id: string) => {
    const nextCompleted = !done.includes(id);
    setDone((d) => (nextCompleted ? [...d, id] : d.filter((x) => x !== id)));
    if (user) {
      const action = plan.actions.find((a) => a.id === id);
      if (action) {
        void api.me
          .recordAction(action, plan.rule_version, nextCompleted ? 'completed' : 'saved')
          .then(() => api.me.listActions(0, 20))
          .then((res) => {
            setCloudActions(res.items);
            void loadReport(reportWindow);
          })
          .catch(() => undefined);
      }
    }
  };

  const saveCheck = async () => {
    if (user) {
      try {
        await api.me.saveAirCheck(city, summary);
        const res = await api.me.listAirChecks(0, 20);
        setCloudChecks(res.items);
        setCloudChecksPage(0);
        setCloudChecksMore(res.has_more);
        setLocationMessage('Air check saved to your account.');
        void loadReport(reportWindow);
        return;
      } catch (err) {
        setCloudError(err instanceof Error ? err.message : 'Could not save check to your account.');
        return;
      }
    }
    const item: LocalSavedCheck = {
      id: globalThis.crypto?.randomUUID?.() ?? `${Date.now()}-${Math.random().toString(36).slice(2)}`,
      city: city.city,
      savedAt: new Date().toISOString(),
      mode,
      actions: [...done],
    };
    const next = [item, ...saved].slice(0, 50);
    localStorage.setItem('airwise-history', JSON.stringify(next));
    setSaved(next);
    setLocationMessage('Air check saved on this device.');
  };

  const saveCurrentPlan = async () => {
    if (!user) {
      setLocationMessage(
        'Sign in on Profile & privacy to save plans across devices, or save an air check on this device.',
      );
      return;
    }
    try {
      await api.me.savePlan(city, plan);
      const res = await api.me.listPlans(0, 20);
      setCloudPlans(res.items);
      setLocationMessage('Daily plan saved to your account.');
      void loadReport(reportWindow);
    } catch (err) {
      setCloudError(err instanceof Error ? err.message : 'Could not save plan to your account.');
    }
  };

  const removeSaved = (id: string) => {
    const next = saved.filter((x) => x.id !== id);
    localStorage.setItem('airwise-history', JSON.stringify(next));
    setSaved(next);
  };
  const clearSaved = () => {
    localStorage.removeItem('airwise-history');
    setSaved([]);
  };
  const exportSaved = () => {
    const payload = user
      ? { air_checks: cloudChecks, plans: cloudPlans, actions: cloudActions, report: cloudReport }
      : saved;
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = user ? 'airwise-account-history.json' : 'airwise-device-history.json';
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleSaveCloudProfile = async () => {
    if (!user) return;
    setCloudError('');
    try {
      const trimmed = displayName.trim().slice(0, 80) || null;
      await Promise.all([
        api.me.updateProfile({ display_name: trimmed, onboarding_completed: true }),
        api.me.updatePreferences({
          persona,
          budget_preference: budget,
          routine: routines,
          history_enabled: true,
        }),
      ]);
      setLocationMessage('Profile and preferences saved to your account.');
    } catch (err) {
      setCloudError(err instanceof Error ? err.message : 'Could not save profile.');
    }
  };

  const handleSignOut = async () => {
    const client = getSupabaseClient();
    clearCloudState();
    setUser(null);
    if (client) await client.auth.signOut();
    setLocationMessage('Signed out.');
  };

  const handleImportLocalChecks = async () => {
    if (!user || saved.length === 0) return;
    try {
      const { imported_count } = await api.me.importAirChecks(saved);
      const res = await api.me.listAirChecks(0, 20);
      setCloudChecks(res.items);
      setCloudChecksPage(0);
      setCloudChecksMore(res.has_more);
      setLocationMessage(
        `Imported ${imported_count} device check${imported_count === 1 ? '' : 's'} to your account.`,
      );
      void loadReport(reportWindow);
    } catch (err) {
      setCloudError(err instanceof Error ? err.message : 'Could not import device checks.');
    }
  };

  const submitQuestion = async (e: FormEvent) => {
    e.preventDefault();
    if (!question.trim() || asking) return;
    setAsking(true);
    setAnswer('');
    if (!isLiveConfigured() || mode === 'demo') {
      setAnswer(
        'I can’t provide location-specific air guidance from this demo because it has no verified readings. For ventilation, consider whether indoor combustion or smoke is present and whether outdoor conditions are known; there is no universal open-or-close answer.',
      );
      setAsking(false);
      return;
    }
    try {
      const r = await api.ask({
        question: question.trim().slice(0, 1200),
        latitude: city.latitude,
        longitude: city.longitude,
        persona,
        budget_preference: budget,
      });
      setAnswer(
        `${r.answer}${
          r.ai_enabled
            ? ''
            : '\n\nAutomated AI explanations are not enabled; this is the service’s fallback response.'
        }${r.limitations.length ? `\n\nLimitations: ${r.limitations.join(' ')}` : ''}`,
      );
    } catch (err) {
      setAnswer(
        err instanceof ApiError && err.status === 429
          ? 'Assistant rate limit reached. Please wait briefly before asking another question.'
          : 'The grounded explanation service is unavailable right now. I don’t have enough verified information to answer this for your location.',
      );
    } finally {
      setAsking(false);
    }
  };

  const summaryType = summary.record_type;
  const avatarInitial = (user ? displayName || user.email || 'U' : 'G')[0].toUpperCase();

  return (
    <div className="app-shell">
      <a className="skip-link" href="#main">
        Skip to content
      </a>
      <aside className="sidebar">
        <div className="brand">
          <span className="brand-mark">
            <Glyph name="leaf" />
          </span>
          <span>
            AIRWISE<small>Clearer air decisions</small>
          </span>
        </div>
        <p className="nav-label">YOUR SPACE</p>
        <nav aria-label="Main navigation">
          {(['overview', 'plan', 'indoor', 'ask', 'history', 'profile'] as Tab[]).map((item) => (
            <button
              key={item}
              className={`nav-item ${tab === item ? 'active' : ''}`}
              onClick={() => setTab(item)}
              aria-current={tab === item ? 'page' : undefined}
            >
              <Glyph
                name={
                  item === 'overview'
                    ? 'home'
                    : item === 'history'
                      ? 'clock'
                      : item === 'profile'
                        ? 'shield'
                        : item === 'indoor'
                          ? 'leaf'
                          : item === 'plan'
                            ? 'check'
                            : 'spark'
                }
              />
              {labels[item]}
              {item === 'plan' && <span className="nav-count">{plan.actions.length}</span>}
            </button>
          ))}
        </nav>
        <div className="sidebar-foot">
          <span className="presence-dot" />
          {user ? displayName || 'Account active' : 'Guest mode'}{' '}
          <span className="foot-muted">· {user ? 'cloud sync' : 'device only'}</span>
        </div>
      </aside>
      <div className="mobile-brand">
        <span className="brand-mark">
          <Glyph name="leaf" />
        </span>
        <span>AIRWISE</span>
        <button
          className="icon-button"
          aria-label="Refresh air data"
          onClick={() => {
            checkHealthAndSources();
            void load(city);
          }}
        >
          <span aria-hidden="true">↻</span>
        </button>
      </div>
      <main id="main" className="main-content">
        <header className="topbar">
          <div>
            <p className="eyebrow">AIRWISE DECISION ASSISTANT</p>
            <h1>{tab === 'overview' ? 'A clearer view of your day' : labels[tab]}</h1>
          </div>
          <div className="top-actions">
            <label className="select-wrap">
              <Glyph name="pin" />
              <span className="sr-only">Selected city</span>
              <select
                aria-label="Selected city"
                value={cities.some((c) => c.city === city.city) ? city.city : 'Approximate location'}
                onChange={(e) => {
                  const c = cities.find((x) => x.city === e.target.value);
                  if (c) selectCity(c);
                }}
              >
                {cities.map((c) => (
                  <option key={c.city} value={c.city}>
                    {c.city}, {c.state}
                  </option>
                ))}
                {!cities.some((c) => c.city === city.city) && <option>Approximate location</option>}
              </select>
            </label>
            <button
              className="avatar"
              onClick={() => setTab('profile')}
              aria-label="Open profile and privacy"
            >
              {avatarInitial}
            </button>
          </div>
        </header>
        <div className="location-line">
          <span>
            {city.state} ·{' '}
            {city.precision === 'approximate_city_centre'
              ? 'Approximate city-centre point'
              : 'Approximate browser location'}
          </span>
          <label className="city-search">
            <span className="sr-only">Find a supported city</span>
            <input
              list="supported-cities"
              value={query}
              onChange={(e) => {
                setQuery(e.target.value);
                const c = cities.find(
                  (x) =>
                    `${x.city}, ${x.state}`.toLowerCase() === e.target.value.toLowerCase() ||
                    x.city.toLowerCase() === e.target.value.toLowerCase(),
                );
                if (c) selectCity(c);
              }}
              placeholder="Find a city"
            />
            <datalist id="supported-cities">
              {cities.map((c) => (
                <option key={c.city} value={`${c.city}, ${c.state}`} />
              ))}
            </datalist>
          </label>
          <button className="text-button" onClick={chooseLocation}>
            Use my location
          </button>
          <label className="mode-select">
            <span className="sr-only">Data mode</span>
            <select value={mode} onChange={(e) => setMode(e.target.value as 'demo' | 'live')}>
              <option value="demo">Demo data</option>
              <option value="live" disabled={!isLiveConfigured()}>
                Live API {!isLiveConfigured() ? '(not configured)' : ''}
              </option>
            </select>
          </label>
        </div>
        {mode === 'demo' && (
          <div className="demo-banner" role="status">
            <span className="demo-pill">DEMO — NOT LIVE DATA</span>
            <span>Illustrative experience only. No air measurements are shown.</span>
          </div>
        )}
        {error && (
          <div className="alert" role="alert">
            <Glyph name="info" />
            <span>{error}</span>
            <button onClick={() => void load(city)}>Retry</button>
          </div>
        )}
        {cloudError && (
          <div className="alert" role="alert">
            <Glyph name="info" />
            <span>{cloudError}</span>
          </div>
        )}
        {locationMessage && (
          <div className="sr-message" role="status">
            {locationMessage}
          </div>
        )}
        <div className="live-status" aria-live="polite">
          {busy ? 'Loading AIRWISE data…' : serviceStatus}
        </div>
        {serviceStatus && mode === 'live' && (
          <p className="service-status" role="status">
            {serviceStatus}
          </p>
        )}
        {tab === 'overview' && (
          <Overview
            summary={summary}
            plan={plan}
            forecast={forecast}
            busy={busy}
            sourceNote={sourceNote}
            onSave={() => {
              void saveCheck();
            }}
            onTab={setTab}
            done={done}
            onDone={toggleDone}
          />
        )}
        {tab === 'plan' && (
          <section className="screen">
            <SectionHead
              kicker="BUILT AROUND YOUR ROUTINE"
              title="A practical plan for today"
              desc="These suggestions use your chosen routine and available data. Mark what you completed or what wasn’t feasible."
            />
            <Preferences
              persona={persona}
              budget={budget}
              onPersona={(v) => updatePref('persona', v)}
              onBudget={(v) => updatePref('budget', v)}
            />
            <PlanList plan={plan} done={done} onDone={toggleDone} demo={summaryType === 'demo'} />
            <div className="plan-save-row">
              <button
                className="save-button"
                onClick={() => {
                  void saveCurrentPlan();
                }}
              >
                <Glyph name="check" /> Save this plan
              </button>
            </div>
          </section>
        )}
        {tab === 'indoor' && <Indoor indoor={indoor} setIndoor={setIndoor} summary={summary} />}
        {tab === 'ask' && (
          <section className="screen ask-screen">
            <SectionHead
              kicker="GROUNDED EXPLANATIONS"
              title="Ask AIRWISE"
              desc="Ask about the information shown here. AIRWISE cannot diagnose, predict personal health risk, or provide medical advice."
            />
            <div className="question-prompts">
              <button onClick={() => setQuestion('What does this air information tell me?')}>
                What does this air information tell me?
              </button>
              <button onClick={() => setQuestion('Should I ventilate while cooking?')}>
                Should I ventilate while cooking?
              </button>
              <button onClick={() => setQuestion('What is uncertain about this data?')}>
                What is uncertain about this data?
              </button>
            </div>
            <form className="question-form" onSubmit={submitQuestion}>
              <label htmlFor="question">Your question</label>
              <textarea
                id="question"
                maxLength={1200}
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                placeholder="Ask about sources, uncertainty or practical choices…"
              />
              <div className="form-foot">
                <span>{question.length}/1200 · Avoid sharing personal or health details.</span>
                <button className="primary-button" disabled={asking || !question.trim()}>
                  {asking ? 'Thinking…' : 'Ask'} <Glyph name="arrow" />
                </button>
              </div>
            </form>
            {answer && (
              <article className="answer-card" aria-live="polite">
                <span className="eyebrow">AIRWISE RESPONSE</span>
                <p>{answer}</p>
                <small>
                  Explanations do not choose safety-critical actions. Verify important decisions with
                  trusted local sources.
                </small>
              </article>
            )}
            <div className="note-card">
              <Glyph name="shield" />
              <div>
                <strong>Evidence first</strong>
                <p>
                  When the explanation service is unavailable, AIRWISE says what it cannot verify
                  instead of inventing an answer.
                </p>
              </div>
            </div>
          </section>
        )}
        {tab === 'history' && (
          <section className="screen">
            <SectionHead
              kicker={user ? 'YOUR ACCOUNT' : 'YOUR DEVICE'}
              title="Recent air checks"
              desc={
                user
                  ? 'Immutable snapshots and reports served by the AIRWISE backend under your signed-in account.'
                  : 'Only items you choose to save appear here. History stays in this browser on this device.'
              }
            />
            {user ? (
              <div className="cloud-history">
                <div className="history-tools">
                  <span>
                    {cloudChecks.length} saved {cloudChecks.length === 1 ? 'check' : 'checks'} ·{' '}
                    {cloudPlans.length} {cloudPlans.length === 1 ? 'plan' : 'plans'}
                  </span>
                  <div>
                    <button className="text-button" onClick={exportSaved}>
                      Export JSON
                    </button>
                    {cloudChecks.length > 0 && (
                      <button
                        className="text-button danger-text"
                        onClick={() => {
                          void api.me.clearAirChecks().then(() => {
                            setCloudChecks([]);
                            void loadReport(reportWindow);
                          });
                        }}
                      >
                        Clear checks
                      </button>
                    )}
                  </div>
                </div>
                {cloudReport && (
                  <div className="report-card" aria-label="Account air-quality report">
                    <div className="report-head">
                      <div>
                        <span className="eyebrow">HISTORY REPORT</span>
                        <h3>
                          {reportWindow === 'weekly' ? '7-day summary' : '30-day summary'}
                        </h3>
                        <span className="report-meta">
                          {cloudReport.period_start} to {cloudReport.period_end} ({cloudReport.timezone})
                        </span>
                      </div>
                      <div className="auth-tabs" role="tablist" aria-label="Report window">
                        <button
                          type="button"
                          role="tab"
                          aria-selected={reportWindow === 'weekly'}
                          className={reportWindow === 'weekly' ? 'active' : ''}
                          onClick={() => {
                            setReportWindow('weekly');
                            void loadReport('weekly');
                          }}
                        >
                          7 days
                        </button>
                        <button
                          type="button"
                          role="tab"
                          aria-selected={reportWindow === 'monthly'}
                          className={reportWindow === 'monthly' ? 'active' : ''}
                          onClick={() => {
                            setReportWindow('monthly');
                            void loadReport('monthly');
                          }}
                        >
                          30 days
                        </button>
                      </div>
                    </div>
                    <div className="report-metrics">
                      <div className="report-stat">
                        <span>COVERAGE</span>
                        <strong>{cloudReport.coverage.coverage_percent}%</strong>
                        <small>
                          {cloudReport.coverage.days_with_checks}/{cloudReport.coverage.days_requested}{' '}
                          days
                        </small>
                      </div>
                      <div className="report-stat">
                        <span>LIVE CHECKS</span>
                        <strong>{cloudReport.coverage.live_checks}</strong>
                        <small>{cloudReport.coverage.demo_checks} demo excluded</small>
                      </div>
                      <div className="report-stat">
                        <span>SAVED PLANS</span>
                        <strong>{cloudReport.saved_plans_count}</strong>
                        <small>{cloudReport.action_completion.completed} completed actions</small>
                      </div>
                    </div>
                    {cloudReport.coverage.low_data_guidance && (
                      <p className="account-note">{cloudReport.coverage.low_data_guidance}</p>
                    )}
                    {cloudReport.coverage.missing_data_warnings.length > 0 && (
                      <ul className="report-warnings">
                        {cloudReport.coverage.missing_data_warnings.map((w, i) => (
                          <li key={i}>{w}</li>
                        ))}
                      </ul>
                    )}
                    <div className="trend-grid">
                      {cloudReport.pollutant_trends
                        .filter((t) => t.sample_count > 0 || t.pollutant === 'pm2_5')
                        .map((t) => (
                          <div className="trend-item" key={t.pollutant}>
                            <strong>{pollutantNames[t.pollutant] || t.pollutant}</strong>
                            <span>
                              {t.comparable && t.average_value != null
                                ? `Avg ${t.average_value} ${t.unit || ''} (${t.trend_direction.replace('_', ' ')})`
                                : t.status.replace('_', ' ')}
                            </span>
                            <small>{t.note || `${t.sample_count} samples`}</small>
                          </div>
                        ))}
                    </div>
                  </div>
                )}
                {cloudBusy && <p className="account-note">Loading saved account history…</p>}
                {cloudChecks.length === 0 && cloudPlans.length === 0 && !cloudBusy ? (
                  <div className="empty-state">
                    <span className="empty-icon">
                      <Glyph name="clock" />
                    </span>
                    <h3>No cloud checks saved yet</h3>
                    <p>Save an air check from Overview or a plan from Daily plan.</p>
                    <button className="primary-button" onClick={() => setTab('overview')}>
                      Go to overview <Glyph name="arrow" />
                    </button>
                  </div>
                ) : (
                  <>
                    <div className="history-list">
                      {cloudChecks.map((item) => (
                        <article className="history-item" key={item.id}>
                          <div className="history-icon">
                            <Glyph name="pin" />
                          </div>
                          <div className="history-body">
                            <strong>{item.location_snapshot.city}</strong>
                            <span>{formatDate(item.saved_at)}</span>
                            <span className="history-mode">
                              {item.data_snapshot.record_type === 'demo'
                                ? 'DEMO — NOT LIVE DATA'
                                : `Snapshot · ${item.data_snapshot.record_type || 'saved'}`}
                            </span>
                          </div>
                          <button
                            className="text-button danger-text"
                            onClick={() => {
                              void api.me.deleteAirCheck(item.id).then(() => {
                                setCloudChecks((prev) => prev.filter((x) => x.id !== item.id));
                                void loadReport(reportWindow);
                              });
                            }}
                            aria-label={`Delete check for ${item.location_snapshot.city}`}
                          >
                            Delete
                          </button>
                        </article>
                      ))}
                    </div>
                    {cloudChecksMore && (
                      <button
                        className="text-button"
                        onClick={() => {
                          void loadCloudData(cloudChecksPage + 1, true);
                        }}
                      >
                        Load older checks
                      </button>
                    )}
                    {cloudPlans.length > 0 && (
                      <div className="cloud-sublist">
                        <h3>Saved daily plans</h3>
                        <div className="history-list">
                          {cloudPlans.map((p) => (
                            <article className="history-item" key={p.id}>
                              <div className="history-icon">
                                <Glyph name="check" />
                              </div>
                              <div className="history-body">
                                <strong>
                                  {p.location_snapshot.city} · {p.plan_snapshot.actions.length} actions
                                </strong>
                                <span>{formatDate(p.saved_at)}</span>
                                <span className="history-mode">{p.plan_snapshot.rule_version}</span>
                              </div>
                              <button
                                className="text-button danger-text"
                                onClick={() => {
                                  void api.me.deletePlan(p.id).then(() => {
                                    setCloudPlans((prev) => prev.filter((x) => x.id !== p.id));
                                    void loadReport(reportWindow);
                                  });
                                }}
                              >
                                Delete
                              </button>
                            </article>
                          ))}
                        </div>
                      </div>
                    )}
                    {cloudActions.length > 0 && (
                      <div className="cloud-sublist">
                        <h3>Recent action activity</h3>
                        <div className="history-list">
                          {cloudActions.slice(0, 10).map((a) => (
                            <article className="history-item" key={a.id}>
                              <div className="history-icon">
                                <Glyph name="check" />
                              </div>
                              <div className="history-body">
                                <strong>{a.title_snapshot}</strong>
                                <span>{formatDate(a.status_updated_at)}</span>
                                <span className="history-mode">Status: {a.status}</span>
                              </div>
                            </article>
                          ))}
                        </div>
                      </div>
                    )}
                  </>
                )}
              </div>
            ) : saved.length === 0 ? (
              <div className="empty-state">
                <span className="empty-icon">
                  <Glyph name="clock" />
                </span>
                <h3>No saved checks yet</h3>
                <p>Save a check from Overview to keep a local snapshot. It won’t sync to an account.</p>
                <button className="primary-button" onClick={() => setTab('overview')}>
                  Go to overview <Glyph name="arrow" />
                </button>
              </div>
            ) : (
              <>
                <div className="history-tools">
                  <span>
                    {saved.length} saved {saved.length === 1 ? 'check' : 'checks'}
                  </span>
                  <div>
                    <button className="text-button" onClick={exportSaved}>
                      Export JSON
                    </button>
                    <button className="text-button danger-text" onClick={clearSaved}>
                      Clear all
                    </button>
                  </div>
                </div>
                <div className="history-list">
                  {saved.map((item) => (
                    <article className="history-item" key={item.id}>
                      <div className="history-icon">
                        <Glyph name="pin" />
                      </div>
                      <div className="history-body">
                        <strong>{item.city}</strong>
                        <span>{formatDate(item.savedAt)}</span>
                        <span className="history-mode">
                          {item.mode === 'demo' ? 'DEMO — NOT LIVE DATA' : 'Live API snapshot'}
                        </span>
                      </div>
                      <button
                        className="text-button danger-text"
                        onClick={() => removeSaved(item.id)}
                        aria-label={`Delete check for ${item.city}`}
                      >
                        Delete
                      </button>
                    </article>
                  ))}
                </div>
              </>
            )}
          </section>
        )}
        {tab === 'profile' && (
          <section className="screen">
            <SectionHead
              kicker={user ? 'YOUR ACCOUNT' : 'GUEST PROFILE'}
              title="Your preferences, your choice"
              desc={
                user
                  ? 'Your preferences and saved checks stay under your account permissions.'
                  : 'No account is connected. AIRWISE does not ask for health conditions or store passwords.'
              }
            />
            <div className="profile-card">
              <div className="profile-avatar">{avatarInitial}</div>
              <div>
                <strong>{user ? displayName || user.email || 'Signed-in user' : 'Guest on this device'}</strong>
                <span>{user ? 'Signed in with Supabase Auth.' : 'Preferences are kept for this session.'}</span>
              </div>
              <span className="guest-tag">{user ? 'ACCOUNT' : 'GUEST'}</span>
            </div>
            <Preferences
              persona={persona}
              budget={budget}
              onPersona={(v) => updatePref('persona', v)}
              onBudget={(v) => updatePref('budget', v)}
            />
            <AccountSection
              user={user}
              authLoading={authLoading}
              recoveryMode={recoveryMode}
              displayName={displayName}
              onDisplayNameChange={setDisplayName}
              onSaveCloudProfile={handleSaveCloudProfile}
              onSignOut={handleSignOut}
              onClearRecovery={() => setRecoveryMode(false)}
              localSavedCount={saved.length}
              onImportLocalChecks={handleImportLocalChecks}
            />
            <div className="privacy-card">
              <span className="privacy-icon">
                <Glyph name="shield" />
              </span>
              <div>
                <h3>Privacy &amp; data</h3>
                <p>
                  Location is used to request air context. AIRWISE saves no location history unless you
                  choose to save a check. Guest checks stay in this browser’s local storage.
                </p>
                <div className="privacy-actions">
                  <button className="text-button" onClick={exportSaved}>
                    Export {user ? 'account' : 'device'} history
                  </button>
                  {!user && (
                    <button className="text-button danger-text" onClick={clearSaved}>
                      Delete device history
                    </button>
                  )}
                </div>
              </div>
            </div>
          </section>
        )}
        <footer className="footer">
          <span>AIRWISE helps you make informed choices; it does not measure personal exposure.</span>
          <button onClick={() => setTab('profile')}>Privacy &amp; data</button>
        </footer>
      </main>
      <nav className="mobile-nav" aria-label="Mobile navigation">
        {(['overview', 'plan', 'indoor', 'ask', 'history', 'profile'] as Tab[]).map((item) => (
          <button
            key={item}
            className={tab === item ? 'selected' : ''}
            onClick={() => setTab(item)}
            aria-label={labels[item]}
            aria-current={tab === item ? 'page' : undefined}
          >
            <Glyph
              name={
                item === 'overview'
                  ? 'home'
                  : item === 'plan'
                    ? 'check'
                    : item === 'indoor'
                      ? 'leaf'
                      : item === 'ask'
                        ? 'spark'
                        : item === 'history'
                          ? 'clock'
                          : 'shield'
              }
            />
            <span>{labels[item]}</span>
          </button>
        ))}
      </nav>
    </div>
  );
}

function SectionHead({ kicker, title, desc }: { kicker: string; title: string; desc: string }) {
  return (
    <div className="section-head">
      <span className="eyebrow">{kicker}</span>
      <h2>{title}</h2>
      <p>{desc}</p>
    </div>
  );
}
function Overview({
  summary,
  plan,
  forecast,
  busy,
  sourceNote,
  onSave,
  onTab,
  done,
  onDone,
}: {
  summary: AirSummary;
  plan: PlanResponse;
  forecast: ForecastResponse | null;
  busy: boolean;
  sourceNote: string;
  onSave: () => void;
  onTab: (t: Tab) => void;
  done: string[];
  onDone: (id: string) => void;
}) {
  const isDemo = summary.record_type === 'demo';
  const isStale = summary.quality_status === 'stale';
  return (
    <div className="screen overview-screen">
      <section className={`air-hero ${isDemo ? 'demo-hero' : ''}`} aria-labelledby="air-heading">
        <div className="hero-top">
          <div>
            <span className="eyebrow">
              AIR CONTEXT <span className="live-dot" />
            </span>
            <h2 id="air-heading">{summary.location.display_name || 'Selected area'}</h2>
            <p>
              {summary.record_type === 'observation'
                ? 'Source-reported observation'
                : summary.record_type === 'demo'
                  ? 'Illustrative demo state'
                  : 'Modelled air-quality context'}
            </p>
          </div>
          <span
            className={`data-badge ${
              isDemo ? 'badge-demo' : isStale ? 'badge-stale' : 'badge-live'
            }`}
          >
            <span className="badge-dot" />
            {isDemo
              ? 'DEMO — NOT LIVE DATA'
              : isStale
                ? 'STALE DATA'
                : summary.record_type === 'observation'
                  ? 'OBSERVATION'
                  : 'MODEL FORECAST'}
          </span>
        </div>
        {busy ? (
          <div className="reading-placeholder" aria-label="Loading readings">
            <span />
            <span />
            <span />
          </div>
        ) : summary.pollutants.length === 0 ? (
          <div className="no-readings">
            <span className="no-reading-icon">
              <Glyph name="info" />
            </span>
            <div>
              <strong>{isDemo ? 'No measurements in demo mode' : 'No pollutant readings available'}</strong>
              <span>
                {isDemo
                  ? 'Connect the AIRWISE API to display verified readings for this area.'
                  : 'The selected source returned no pollutant values.'}
              </span>
            </div>
          </div>
        ) : (
          <div className="pollutant-grid">
            {summary.pollutants.map((p) => (
              <div className="pollutant" key={p.pollutant}>
                <span>{pollutantNames[p.pollutant] || p.pollutant}</span>
                <strong>
                  {p.value === null
                    ? '—'
                    : p.value.toLocaleString('en-IN', { maximumFractionDigits: 1 })}
                </strong>
                <small>
                  {p.unit || 'Unit unavailable'}
                  {p.averaging_period ? ` · ${p.averaging_period}` : ''}
                </small>
              </div>
            ))}
          </div>
        )}
        <div className="source-meta">
          <div className="source-icon">
            <Glyph name="spark" />
          </div>
          <div className="source-copy">
            <strong>
              {summary.source.source_name} <span>· {summary.source.provider}</span>
            </strong>
            <span>
              {summary.source.model_name || summary.source.data_kind.replaceAll('_', ' ')}
              {summary.source.grid_resolution_km
                ? ` · approx. ${summary.source.grid_resolution_km} km grid`
                : ''}
              {summary.source.time_step_hours ? ` · ${summary.source.time_step_hours}h intervals` : ''}
            </span>
            <span>
              {summary.valid_time
                ? `Valid ${formatDate(summary.valid_time)}`
                : `Retrieved ${formatDate(summary.retrieved_at)}`}
              {summary.quality_status ? ` · Quality: ${summary.quality_status}` : ''}
            </span>
          </div>
          <button
            className="round-info"
            title="Data source and limitations"
            onClick={() => document.getElementById('trust-panel')?.scrollIntoView({ behavior: 'smooth' })}
            aria-label="Read data limitations"
          >
            <Glyph name="info" />
          </button>
        </div>
      </section>
      <div className="dashboard-grid">
        <section className="panel actions-panel">
          <div className="panel-heading">
            <div>
              <span className="eyebrow">SMALL, USEFUL STEPS</span>
              <h2>Your next actions</h2>
            </div>
            <button className="text-button" onClick={() => onTab('plan')}>
              Full plan <Glyph name="arrow" />
            </button>
          </div>
          <p className="panel-intro">
            {isDemo
              ? 'General preparedness, not triggered by local readings.'
              : 'Suggestions selected from your stated routine and available context.'}
          </p>
          <PlanList plan={plan} done={done} onDone={onDone} demo={isDemo} compact />
          <button className="save-button" onClick={onSave}>
            <Glyph name="check" /> Save this air check
          </button>
        </section>
        <aside className="side-stack">
          <section className="indoor-card">
            <div className="mini-card-head">
              <span className="mini-icon">
                <Glyph name="home" />
              </span>
              <span className="eyebrow">AT HOME</span>
              <span className="not-measured">NOT MEASURED</span>
            </div>
            <h3>Indoor air is part of the picture</h3>
            <p>
              Cooking, smoke and outdoor air can affect indoor conditions. Advice depends on what’s
              happening in your home.
            </p>
            <button className="inline-link" onClick={() => onTab('indoor')}>
              Start a quick check <Glyph name="arrow" />
            </button>
          </section>
          <section className="trust-card" id="trust-panel">
            <span className="trust-icon">
              <Glyph name="shield" />
            </span>
            <span className="eyebrow">WHAT WE KNOW</span>
            <h3>Know the limits of the data</h3>
            <ul>
              {summary.limitations.slice(0, 2).map((line, i) => (
                <li key={i}>{line}</li>
              ))}
            </ul>
            <button className="inline-link" onClick={() => onTab('ask')}>
              Ask about uncertainty <Glyph name="arrow" />
            </button>
          </section>
          <div className="source-note">
            <span className="source-note-icon">
              <Glyph name="info" />
            </span>
            <span>
              {sourceNote || 'Every air value should include its source, unit, data type and valid time.'}
            </span>
          </div>
        </aside>
      </div>
      <section className="forecast-panel" aria-label="Air-quality forecast">
        <div className="forecast-strip">
          <div className="forecast-symbol">
            <Glyph name="clock" />
          </div>
          <div>
            <strong>
              {forecast ? `Model forecast · ${forecast.points.length} time points` : 'Forecast view'}
            </strong>
            <span>
              {forecast
                ? `${forecast.source.source_name} · ${
                    forecast.source.model_name || forecast.source.provider
                  }${
                    forecast.source.grid_resolution_km
                      ? ` · approx. ${forecast.source.grid_resolution_km} km grid`
                      : ''
                  } · Retrieved ${formatDate(forecast.retrieved_at)}`
                : 'Model forecasts are estimates over a broad grid, not a station reading or street-level measurement.'}
            </span>
          </div>
          <span className="forecast-chip">
            {forecast?.source.time_step_hours
              ? `${forecast.source.time_step_hours} hour steps`
              : 'Forecast when available'}
          </span>
        </div>
        {forecast && forecast.points.length > 0 && (
          <div className="forecast-points">
            {forecast.points.slice(0, 6).map((point, index) => (
              <article className="forecast-point" key={`${point.valid_time}-${index}`}>
                <time dateTime={point.valid_time}>{formatDate(point.valid_time)}</time>
                {point.pollutants.slice(0, 3).map((pollutant, i) => (
                  <span className="forecast-value" key={`${pollutant.pollutant}-${i}`}>
                    <strong>{pollutantNames[pollutant.pollutant] || pollutant.pollutant}</strong>
                    {pollutant.value === null
                      ? 'Unavailable'
                      : `${pollutant.value.toLocaleString('en-IN', { maximumFractionDigits: 1 })} ${
                          pollutant.unit || 'unit unavailable'
                        }`}
                    {pollutant.averaging_period ? ` · ${pollutant.averaging_period}` : ''}
                  </span>
                ))}
              </article>
            ))}
          </div>
        )}
        {forecast && (
          <p className="forecast-limitation">
            Forecast · not a station observation or CPCB AQI. Broad model grids do not describe
            street-level conditions. {forecast.limitations.join(' ')}
          </p>
        )}
      </section>
      <section className="bottom-cta">
        <div>
          <span className="eyebrow">KEEP IT PRACTICAL</span>
          <h3>Air information should help you decide, not worry.</h3>
          <p>Choose a routine to make the daily plan more relevant.</p>
        </div>
        <button className="primary-button" onClick={() => onTab('plan')}>
          Personalise my plan <Glyph name="arrow" />
        </button>
      </section>
    </div>
  );
}
function Preferences({
  persona,
  budget,
  onPersona,
  onBudget,
}: {
  persona: string;
  budget: string;
  onPersona: (v: string) => void;
  onBudget: (v: string) => void;
}) {
  return (
    <div className="preferences">
      <label>
        What best describes your day?
        <select value={persona} onChange={(e) => onPersona(e.target.value)}>
          <option value="resident">General resident</option>
          <option value="student_commuter">Student / commuter</option>
          <option value="outdoor_worker">Outdoor worker</option>
          <option value="caregiver">Parent / caregiver</option>
          <option value="household_cook">Household cook</option>
          <option value="older_adult">Older adult</option>
        </select>
      </label>
      <label>
        Budget preference
        <select value={budget} onChange={(e) => onBudget(e.target.value)}>
          <option value="no_cost">No-cost options</option>
          <option value="low_cost">Low-cost options</option>
          <option value="flexible">Flexible</option>
        </select>
      </label>
    </div>
  );
}
function PlanList({
  plan,
  done,
  onDone,
  demo,
  compact = false,
}: {
  plan: PlanResponse;
  done: string[];
  onDone: (id: string) => void;
  demo: boolean;
  compact?: boolean;
}) {
  return (
    <div className={`plan-list ${compact ? 'compact' : ''}`}>
      {plan.actions.map((a, i) => (
        <article
          className={`action-card ${done.includes(a.id) ? 'completed' : ''}`}
          key={a.id}
        >
          <div className="action-index">
            {done.includes(a.id) ? <Glyph name="check" /> : `0${i + 1}`}
          </div>
          <div className="action-content">
            <div className="action-title-row">
              <h3>{a.title}</h3>
              <span className={`effort effort-${a.effort}`}>{a.effort} effort</span>
            </div>
            <p>{a.why}</p>
            <div className="action-meta">
              <span>
                <Glyph name="clock" />
                {a.timing}
              </span>
              <span>{a.cost_band.replace('_', ' ')} cost</span>
            </div>
            {!compact && (
              <details className="why-details">
                <summary>Why this action?</summary>
                <p>
                  {a.limitations.join(' ') ||
                    'This suggestion is general and does not guarantee a specific outcome.'}
                  {a.evidence_ids.length ? ` Evidence: ${a.evidence_ids.join(', ')}.` : ''}
                </p>
              </details>
            )}
          </div>
          <button
            className="complete-button"
            onClick={() => onDone(a.id)}
            aria-pressed={done.includes(a.id)}
            aria-label={`${done.includes(a.id) ? 'Mark not completed' : 'Mark completed'}: ${a.title}`}
          >
            <Glyph name="check" />
            <span>{done.includes(a.id) ? 'Done' : 'Mark done'}</span>
          </button>
        </article>
      ))}
      {plan.actions.length === 0 && (
        <div className="empty-inline">
          {demo ? 'No current-condition actions are available in demo mode.' : 'No actions returned for this context.'}
        </div>
      )}
      {plan.limitations.map((l, i) => (
        <p className="plan-limitation" key={i}>
          <Glyph name="info" />
          {l}
        </p>
      ))}
    </div>
  );
}
function Indoor({
  indoor,
  setIndoor,
  summary,
}: {
  indoor: {
    cooking_or_combustion_present: boolean;
    visible_smoke: boolean;
    ventilation_limited: boolean;
  };
  setIndoor: (x: {
    cooking_or_combustion_present: boolean;
    visible_smoke: boolean;
    ventilation_limited: boolean;
  }) => void;
  summary: AirSummary;
}) {
  const options: [keyof typeof indoor, string, string][] = [
    [
      'cooking_or_combustion_present',
      'Cooking or combustion indoors',
      'For example, a cooking flame, incense or another burning source.',
    ],
    ['visible_smoke', 'Visible smoke is present', 'Smoke suggests a source may need attention.'],
    [
      'ventilation_limited',
      'Ventilation is limited',
      'For example, windows cannot be opened or there is no exhaust.',
    ],
  ];
  const update = (key: keyof typeof indoor) => setIndoor({ ...indoor, [key]: !indoor[key] });
  return (
    <section className="screen">
      <SectionHead
        kicker="HOUSEHOLD CONTEXT"
        title="A quick indoor-air check"
        desc="This helper does not measure indoor air. Your answers help frame conditional, practical considerations."
      />
      <div className="indoor-layout">
        <div className="indoor-form">
          <span className="eyebrow">WHAT’S HAPPENING TODAY?</span>
          {options.map(([key, title, desc]) => (
            <label className="check-row" key={key}>
              <input type="checkbox" checked={indoor[key]} onChange={() => update(key)} />
              <span className="custom-check">
                <Glyph name="check" />
              </span>
              <span>
                <strong>{title}</strong>
                <small>{desc}</small>
              </span>
            </label>
          ))}
          <div className="note-card">
            <Glyph name="info" />
            <div>
              <strong>Outdoor context</strong>
              <p>
                {summary.record_type === 'demo'
                  ? 'No verified outdoor context is available. Avoid assuming that opening or closing windows is always best.'
                  : 'Consider source quality and time before ventilating; indoor and outdoor conditions may differ.'}
              </p>
            </div>
          </div>
        </div>
        <aside className="indoor-guidance">
          <span className="indoor-guide-icon">
            <Glyph name="home" />
          </span>
          <span className="eyebrow">CONDITIONAL GUIDANCE</span>
          <h3>
            {indoor.visible_smoke
              ? 'Address the smoke source first'
              : indoor.cooking_or_combustion_present
                ? 'Reduce indoor combustion where practical'
                : 'Consider both indoor sources and outdoor conditions'}
          </h3>
          <p>
            {indoor.visible_smoke
              ? 'If safe to do so, reduce or stop the source of smoke and keep people away from it. Ventilation choices depend on outside air and the home layout.'
              : indoor.cooking_or_combustion_present
                ? 'Use source control where feasible. Ventilation may help disperse indoor pollution when outdoor air conditions and safety permit.'
                : 'There is no universal window setting. Think about cooking, smoke, ventilation options and current outdoor conditions together.'}
          </p>
          <div className="not-measured-banner">
            <Glyph name="info" />
            Indoor air has not been measured
          </div>
          <span className="evidence-limit">
            These are general considerations, not a sensor reading or personalised health advice.
          </span>
        </aside>
      </div>
    </section>
  );
}
