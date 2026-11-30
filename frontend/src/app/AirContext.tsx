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
import {
  api,
  ApiError,
  generalPreparednessPlan,
  isLiveConfigured,
  toPlanBody,
  unavailableSummary,
} from '../api';
import {
  clearRecentLocations,
  isWelcomeDismissed,
  markWelcomeDismissed,
  pushRecentLocation,
  readDeviceSavedPlaces,
  readRecentLocations,
  readStoredSelectedCity,
  SUPPORTED_CITIES,
  writeDeviceSavedPlaces,
  writeStoredSelectedCity,
} from '../domain/locations';
import type { LocalSavedCheck } from '../supabase';
import type {
  ActionReasonCode,
  AirSummary,
  BudgetCode,
  City,
  DeviceSavedPlace,
  ForecastResponse,
  GoalCode,
  IndoorContextState,
  PersonaCode,
  PlanResponse,
  RoutineActivity,
  SourceStatusItem,
  TimeOfDay,
} from '../types';
import { useAuth } from './AuthContext';

function readLocalChecks(): LocalSavedCheck[] {
  try {
    const parsed = JSON.parse(localStorage.getItem('airwise-history') || '[]');
    return Array.isArray(parsed) ? (parsed as LocalSavedCheck[]) : [];
  } catch {
    return [];
  }
}

export function defaultRoutinesForPersona(persona: PersonaCode): RoutineActivity[] {
  switch (persona) {
    case 'student_commuter':
      return ['commute', 'school'];
    case 'outdoor_worker':
      return ['outdoor_work', 'commute'];
    case 'household_cook':
      return ['cooking', 'home'];
    case 'caregiver':
      return ['caregiving', 'home'];
    case 'older_adult':
      return ['home'];
    default:
      return ['home'];
  }
}

function getInitialCity(): City {
  const savedPlaces = readDeviceSavedPlaces();
  const primary = savedPlaces.find((p) => p.isPrimary);
  if (primary) {
    return {
      city: primary.city,
      state: primary.state,
      latitude: primary.latitude,
      longitude: primary.longitude,
      precision: primary.precision,
    };
  }
  const stored = readStoredSelectedCity();
  if (stored) return stored;
  return SUPPORTED_CITIES.find((c) => c.city === 'Delhi') ?? SUPPORTED_CITIES[0];
}

type AirContextValue = {
  city: City;
  liveConfigured: boolean;
  isOffline: boolean;
  welcomeVisible: boolean;
  summary: AirSummary;
  forecast: ForecastResponse | null;
  forecastHours: 24 | 48 | 72;
  plan: PlanResponse;
  sources: SourceStatusItem[];
  dataRefreshRevision: number;
  sourceNote: string;
  serviceStatus: string;
  busy: boolean;
  error: string;
  announcement: string;
  locationStatus: 'idle' | 'pending' | 'success' | 'denied' | 'timeout' | 'unavailable';
  locationMessage: string;
  persona: PersonaCode;
  budget: BudgetCode;
  routines: RoutineActivity[];
  goals: GoalCode[];
  timeOfDay: TimeOfDay | null;
  indoor: IndoorContextState;
  doneActionIds: string[];
  notFeasibleReasons: Record<string, ActionReasonCode>;
  localSavedChecks: LocalSavedCheck[];
  recentLocations: City[];
  devicePlaces: DeviceSavedPlace[];
  selectCity: (next: City, options?: { announce?: boolean }) => void;
  requestBrowserLocation: () => void;
  dismissWelcome: () => void;
  setForecastHours: (hours: 24 | 48 | 72) => void;
  setPersona: (persona: PersonaCode) => void;
  setBudget: (budget: BudgetCode) => void;
  toggleRoutine: (routine: RoutineActivity) => void;
  toggleGoal: (goal: GoalCode) => void;
  setTimeOfDay: (tod: TimeOfDay | null) => void;
  setIndoor: (next: IndoorContextState) => void;
  toggleActionDone: (actionId: string) => void;
  markActionNotFeasible: (actionId: string, reason: ActionReasonCode) => void;
  saveCurrentAirCheck: (reading?: AirSummary) => Promise<void>;
  saveCurrentDailyPlan: () => Promise<void>;
  removeLocalCheck: (id: string) => void;
  clearLocalChecks: () => void;
  clearRecentLocationHistory: () => void;
  addDevicePlace: (placeCity: City, customLabel?: string) => void;
  setPrimaryDevicePlace: (id: string) => void;
  renameDevicePlace: (id: string, nextLabel: string) => void;
  removeDevicePlace: (id: string) => void;
  refreshAll: () => void;
  announce: (msg: string) => void;
};

const AirContext = createContext<AirContextValue | null>(null);

export function AirProvider({ children }: { children: ReactNode }) {
  const {
    user,
    cloudPreferences,
    saveCloudAirCheck,
    saveCloudPlan,
    recordCloudAction,
  } = useAuth();

  const liveConfigured = isLiveConfigured();
  const [city, setCity] = useState<City>(() => getInitialCity());
  const [isOffline, setIsOffline] = useState<boolean>(() =>
    typeof navigator !== 'undefined' ? navigator.onLine === false : false,
  );
  const [welcomeVisible, setWelcomeVisible] = useState<boolean>(() => !isWelcomeDismissed());

  const [summary, setSummary] = useState<AirSummary>(() =>
    unavailableSummary(city.city, city.latitude, city.longitude),
  );
  const [forecast, setForecast] = useState<ForecastResponse | null>(null);
  const [forecastHours, setForecastHours] = useState<24 | 48 | 72>(24);
  const [plan, setPlan] = useState<PlanResponse>(() => generalPreparednessPlan());
  const [sources, setSources] = useState<SourceStatusItem[]>([]);
  const [dataRefreshRevision, setDataRefreshRevision] = useState(0);
  const [sourceNote, setSourceNote] = useState('');
  const [serviceStatus, setServiceStatus] = useState<string>(() =>
    liveConfigured ? 'Checking AIRWISE API…' : '',
  );
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [announcement, setAnnouncement] = useState('');
  const [locationStatus, setLocationStatus] = useState<
    'idle' | 'pending' | 'success' | 'denied' | 'timeout' | 'unavailable'
  >('idle');
  const [locationMessage, setLocationMessage] = useState('');

  const [persona, setPersonaState] = useState<PersonaCode>('resident');
  const [budget, setBudget] = useState<BudgetCode>('no_cost');
  const [routines, setRoutines] = useState<RoutineActivity[]>(() =>
    defaultRoutinesForPersona('resident'),
  );
  const [goals, setGoals] = useState<GoalCode[]>(['general_awareness']);
  const [timeOfDay, setTimeOfDay] = useState<TimeOfDay | null>(null);
  const [indoor, setIndoor] = useState<IndoorContextState>({
    cooking_or_combustion_present: false,
    visible_smoke: false,
    ventilation_limited: false,
  });

  const [doneActionIds, setDoneActionIds] = useState<string[]>([]);
  const [notFeasibleReasons, setNotFeasibleReasons] = useState<Record<string, ActionReasonCode>>(
    {},
  );
  const [localSavedChecks, setLocalSavedChecks] = useState<LocalSavedCheck[]>(() =>
    readLocalChecks(),
  );
  const [recentLocations, setRecentLocations] = useState<City[]>(() => readRecentLocations());
  const [devicePlaces, setDevicePlaces] = useState<DeviceSavedPlace[]>(() =>
    readDeviceSavedPlaces(),
  );

  const wasSignedInRef = useRef(Boolean(user));
  const locationRequestSequence = useRef(0);

  // Sync preferences when cloudPreferences hydrates, and reset on sign-out
  useEffect(() => {
    if (!user && wasSignedInRef.current) {
      wasSignedInRef.current = false;
      setPersonaState('resident');
      setBudget('no_cost');
      setRoutines(defaultRoutinesForPersona('resident'));
      setGoals(['general_awareness']);
      setDoneActionIds([]);
      setNotFeasibleReasons({});
      return;
    }
    if (user) {
      wasSignedInRef.current = true;
    }
    if (!cloudPreferences) return;
    const validPersonas: PersonaCode[] = [
      'resident',
      'student_commuter',
      'outdoor_worker',
      'caregiver',
      'household_cook',
      'older_adult',
    ];
    const nextPersona = validPersonas.includes(cloudPreferences.persona as PersonaCode)
      ? (cloudPreferences.persona as PersonaCode)
      : 'resident';
    setPersonaState(nextPersona);

    const validBudgets: BudgetCode[] = ['no_cost', 'low_cost', 'flexible'];
    if (validBudgets.includes(cloudPreferences.budget_preference as BudgetCode)) {
      setBudget(cloudPreferences.budget_preference as BudgetCode);
    }
    if (Array.isArray(cloudPreferences.routine) && cloudPreferences.routine.length > 0) {
      setRoutines(cloudPreferences.routine as RoutineActivity[]);
    } else {
      setRoutines(defaultRoutinesForPersona(nextPersona));
    }
    if (Array.isArray(cloudPreferences.goals) && cloudPreferences.goals.length > 0) {
      setGoals(cloudPreferences.goals as GoalCode[]);
    }
  }, [cloudPreferences]);

  useEffect(() => {
    const onOnline = () => setIsOffline(false);
    const onOffline = () => setIsOffline(true);
    window.addEventListener('online', onOnline);
    window.addEventListener('offline', onOffline);
    return () => {
      window.removeEventListener('online', onOnline);
      window.removeEventListener('offline', onOffline);
    };
  }, []);

  const setPersona = useCallback((next: PersonaCode) => {
    setPersonaState(next);
    setRoutines(defaultRoutinesForPersona(next));
  }, []);

  const toggleRoutine = useCallback((item: RoutineActivity) => {
    setRoutines((prev) =>
      prev.includes(item) ? prev.filter((x) => x !== item) : [...prev, item],
    );
  }, []);

  const toggleGoal = useCallback((item: GoalCode) => {
    setGoals((prev) =>
      prev.includes(item) ? prev.filter((x) => x !== item) : [...prev, item],
    );
  }, []);

  // Keep latest planning inputs in a ref so in-flight summary fetches always plan with freshest hydrated preferences
  const planInputsRef = useRef({ persona, budget, routines, goals, timeOfDay, indoor });
  planInputsRef.current = { persona, budget, routines, goals, timeOfDay, indoor };

  // Track active AbortController to prevent out-of-order responses overwriting newer selections
  const activeFetchController = useRef<AbortController | null>(null);
  // Health and source checks run at startup and again after a real provider request.
  // Keep an older startup response from overwriting the newer verified status.
  const healthSourceCheckSequence = useRef(0);

  const checkHealthAndSources = useCallback(() => {
    const sequence = ++healthSourceCheckSequence.current;
    if (!isLiveConfigured()) {
      setServiceStatus('AIRWISE API is not configured.');
      setSourceNote('No environmental data request can be made until an API base URL is configured.');
      return;
    }
    setServiceStatus('Checking AIRWISE API…');
    api
      .health()
      .then((r) => {
        if (sequence !== healthSourceCheckSequence.current) return;
        if (r && r.status === 'ok' && r.api_version) {
          setServiceStatus(
            `API process healthy - daily forecast ${r.readiness === 'ready' ? 'ready' : 'degraded'} (v${r.api_version}). Ground-station status is shown separately.`,
          );
        } else {
          setServiceStatus('AIRWISE API unavailable');
        }
      })
      .catch(() => {
        if (sequence === healthSourceCheckSequence.current) {
          setServiceStatus('AIRWISE API unavailable');
        }
      });

    api
      .sources()
      .then((r) => {
        if (sequence !== healthSourceCheckSequence.current) return;
        setSources(r.sources);
        // Source-status also contains optional geocoding and assistant
        // integrations. Do not count those as environmental evidence in the
        // status copy shown to people making an air-quality decision.
        const environmentalProviders = new Set([
          'cpcb_ogd',
          'openaq_v3',
          'open_meteo_cams',
          'open_meteo_weather',
          'nasa_firms',
        ]);
        const environmentalSources = r.sources.filter((source) =>
          environmentalProviders.has(source.provider),
        );
        const enabled = environmentalSources.filter(
          (s) => s.status === 'available' || s.status === 'stale',
        );
        const awaiting = environmentalSources.filter((s) => s.status === 'loading');
        setSourceNote(
          enabled.length
            ? `${enabled.length} environmental source${enabled.length === 1 ? '' : 's'} have verified responses in this process.`
            : awaiting.length
              ? `${awaiting.length} environmental source${awaiting.length === 1 ? '' : 's'} configured; awaiting a verified response.`
              : 'No verified environmental source is currently available.',
        );
      })
      .catch(() => {
        if (sequence === healthSourceCheckSequence.current) {
          setSourceNote('Source status is unavailable.');
        }
      });
  }, []);

  useEffect(() => {
    checkHealthAndSources();
  }, [checkHealthAndSources]);

  const loadEnvironmentalContext = useCallback(
    async (targetCity: City, hours: 24 | 48 | 72) => {
      activeFetchController.current?.abort();
      const controller = new AbortController();
      activeFetchController.current = controller;
      const latestInputs = planInputsRef.current;

      setBusy(true);
      setError('');
      setForecast(null);
      setPlan(generalPreparednessPlan(
        latestInputs.persona,
        latestInputs.budget,
        latestInputs.routines,
        latestInputs.indoor,
        { goals: latestInputs.goals, timeOfDay: latestInputs.timeOfDay },
      ));
      setSummary(unavailableSummary(
        targetCity.city,
        targetCity.latitude,
        targetCity.longitude,
        'Loading verified environmental context for the selected location.',
      ));

      const localPreparednessPlan = () =>
        generalPreparednessPlan(
          latestInputs.persona,
          latestInputs.budget,
          latestInputs.routines,
          latestInputs.indoor,
          { goals: latestInputs.goals, timeOfDay: latestInputs.timeOfDay },
        );

      if (!isLiveConfigured()) {
        setSummary(
          unavailableSummary(
            targetCity.city,
            targetCity.latitude,
            targetCity.longitude,
            'AIRWISE API base URL is not configured, so no environmental data request was made.',
          ),
        );
        setForecast(null);
        setPlan(localPreparednessPlan());
        setSourceNote('No environmental data request can be made until an API base URL is configured.');
        // The shell already presents this as an explicit configuration notice.
        // Keeping it out of the error channel avoids reporting a known disabled
        // integration as a transient product failure.
        setBusy(false);
        return;
      }

      try {
        const summaryData = await api.summary(
          targetCity.latitude,
          targetCity.longitude,
          controller.signal,
        );
        if (controller.signal.aborted) return;
        setSummary(summaryData);
        // The summary request may be the first verified provider request in
        // this process. Refresh health/source state after it so "loading" is
        // not left visible once an actual observation or forecast arrived.
        checkHealthAndSources();

        const [forecastResult, planResult] = await Promise.allSettled([
          api.forecast(targetCity.latitude, targetCity.longitude, hours, controller.signal),
          api.plan(
            toPlanBody(
              latestInputs.persona,
              latestInputs.budget,
              latestInputs.routines,
              summaryData,
              latestInputs.indoor,
              {
                goals: latestInputs.goals,
                timeOfDay: latestInputs.timeOfDay,
              },
            ),
            controller.signal,
          ),
        ]);

        if (controller.signal.aborted) return;

        if (forecastResult.status === 'fulfilled') {
          setForecast(forecastResult.value);
        } else {
          setForecast(null);
        }

        if (planResult.status === 'fulfilled') {
          setPlan(planResult.value);
        } else {
          setPlan(localPreparednessPlan());
          setError('Air data loaded, but the plan service is unavailable. General preparedness is not based on a current local reading.');
        }
      } catch (err) {
        if (controller.signal.aborted || (err instanceof ApiError && err.isAborted)) {
          return;
        }
        const unavailable = unavailableSummary(
          targetCity.city,
          targetCity.latitude,
          targetCity.longitude,
        );
        setSummary(unavailable);
        setForecast(null);
        const baseMessage =
          err instanceof Error && err.message.trim()
            ? err.message.trim().replace(/\.+$/, '')
            : 'AIRWISE service is unavailable';
        try {
          const deterministicPlan = await api.plan(
            toPlanBody(
              latestInputs.persona,
              latestInputs.budget,
              latestInputs.routines,
              unavailable,
              latestInputs.indoor,
              { goals: latestInputs.goals, timeOfDay: latestInputs.timeOfDay },
            ),
            controller.signal,
          );
          if (!controller.signal.aborted) setPlan(deterministicPlan);
        } catch {
          if (!controller.signal.aborted) setPlan(localPreparednessPlan());
        }
        setError(`${baseMessage}. Environmental data is unavailable; planning guidance is not based on a current local reading.`);
        setSourceNote('Live data could not be loaded.');
      } finally {
        if (activeFetchController.current === controller) {
          setBusy(false);
        }
      }
    },
    [budget, checkHealthAndSources, goals, indoor, persona, routines, timeOfDay],
  );

  // Trigger initial and location/hour changes. A failed environmental request
  // becomes an explicit unavailable state, never a synthetic demo result.
  useEffect(() => {
    void loadEnvironmentalContext(city, forecastHours);
    return () => {
      activeFetchController.current?.abort();
    };
  }, [city, forecastHours]);

  // Recompute deterministic planning inputs (debounced).
  const isFirstPlanRender = useRef(true);
  useEffect(() => {
    if (isFirstPlanRender.current) {
      isFirstPlanRender.current = false;
      return;
    }
    if (!isLiveConfigured()) {
      setPlan(generalPreparednessPlan(persona, budget, routines, indoor, { goals, timeOfDay }));
      return;
    }
    // A location change can arrive before the new summary. Do not carry
    // a previous location's plan or result into the new selection.
    setPlan(generalPreparednessPlan(persona, budget, routines, indoor, { goals, timeOfDay }));
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      api
        .plan(
          toPlanBody(persona, budget, routines, summary, indoor, {
            goals,
            timeOfDay,
          }),
          controller.signal,
        )
        .then((computed) => {
          if (!controller.signal.aborted) {
            setPlan(computed);
          }
        })
        .catch(() => {
          if (!controller.signal.aborted) {
            setPlan(generalPreparednessPlan(persona, budget, routines, indoor, { goals, timeOfDay }));
          }
        });
    }, 220);

    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [persona, budget, routines, goals, timeOfDay, indoor, city.latitude, city.longitude, summary]);

  const dismissWelcome = useCallback(() => {
    markWelcomeDismissed();
    setWelcomeVisible(false);
  }, []);

  const selectCity = useCallback((next: City, options?: { announce?: boolean }) => {
    locationRequestSequence.current += 1;
    setLocationStatus('idle');
    setLocationMessage('');
    setCity(next);
    // Browser-derived coordinates stay in memory until the person explicitly saves a place or check.
    if (next.precision !== 'browser_approximate') {
      writeStoredSelectedCity(next);
      setRecentLocations(pushRecentLocation(next));
    }
    markWelcomeDismissed();
    setWelcomeVisible(false);
    if (options?.announce !== false) {
      setAnnouncement(`Selected ${next.city}, ${next.state}.`);
    }
  }, []);

  const requestBrowserLocation = useCallback(() => {
    if (!navigator.geolocation) {
      const message = 'Browser geolocation is not available. Choose a city manually instead.';
      setLocationStatus('unavailable');
      setLocationMessage(message);
      return;
    }
    const requestId = ++locationRequestSequence.current;
    const waitingMessage = 'Waiting for browser location permission…';
    setLocationStatus('pending');
    setLocationMessage(waitingMessage);
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        if (requestId !== locationRequestSequence.current) return;
        if (!Number.isFinite(pos.coords.latitude) || !Number.isFinite(pos.coords.longitude) ||
            pos.coords.latitude < -90 || pos.coords.latitude > 90 ||
            pos.coords.longitude < -180 || pos.coords.longitude > 180) {
          const message = 'Browser location returned invalid coordinates. Choose a city manually.';
          setLocationStatus('unavailable');
          setLocationMessage(message);
          return;
        }
        const picked: City = {
          city: 'Approximate location',
          state: 'Browser location',
          latitude: Math.round(pos.coords.latitude * 10_000) / 10_000,
          longitude: Math.round(pos.coords.longitude * 10_000) / 10_000,
          precision: 'browser_approximate',
        };
        selectCity(picked, { announce: false });
        const successMessage =
          'Approximate location selected. Coordinates are used to request air context and are not stored unless you save a check.';
        setLocationStatus('success');
        setLocationMessage(successMessage);
        setAnnouncement(successMessage);
      },
      (err) => {
        if (requestId !== locationRequestSequence.current) return;
        const denied = err.code === 1;
        const timedOut = err.code === 3;
        const message = denied
          ? 'Location permission was declined. You can search or select any city manually.'
          : timedOut
            ? 'Location request timed out. You can search or select any city manually.'
            : 'Could not determine browser location. You can search or select a city manually.';
        setLocationStatus(denied ? 'denied' : timedOut ? 'timeout' : 'unavailable');
        setLocationMessage(message);
      },
      { enableHighAccuracy: false, timeout: 10_000, maximumAge: 300_000 },
    );
  }, [selectCity]);

  const toggleActionDone = useCallback(
    (actionId: string) => {
      const nextCompleted = !doneActionIds.includes(actionId);
      setDoneActionIds((prev) =>
        nextCompleted ? [...prev, actionId] : prev.filter((id) => id !== actionId),
      );
      if (nextCompleted) {
        setNotFeasibleReasons((prev) => {
          const copy = { ...prev };
          delete copy[actionId];
          return copy;
        });
      }
      const action = plan.actions.find((a) => a.id === actionId);
      if (action) {
        void recordCloudAction(
          action,
          plan.rule_version,
          nextCompleted ? 'completed' : 'saved',
          null,
        );
      }
    },
    [doneActionIds, plan.actions, plan.rule_version, recordCloudAction],
  );

  const markActionNotFeasible = useCallback(
    (actionId: string, reason: ActionReasonCode) => {
      setDoneActionIds((prev) => prev.filter((id) => id !== actionId));
      setNotFeasibleReasons((prev) => ({ ...prev, [actionId]: reason }));
      const action = plan.actions.find((a) => a.id === actionId);
      if (action) {
        void recordCloudAction(action, plan.rule_version, 'not_feasible', reason);
      }
      setAnnouncement('Recorded action as not feasible for your context.');
    },
    [plan.actions, plan.rule_version, recordCloudAction],
  );

  const saveCurrentAirCheck = useCallback(async (reading: AirSummary = summary) => {
    if (reading.quality_status === 'unavailable' || reading.record_type === 'unknown') {
      setAnnouncement('No verified environmental reading is available to save. You can still save a general daily plan.');
      return;
    }
    if (user) {
      const ok = await saveCloudAirCheck(city, reading);
      if (ok) {
        setAnnouncement(`Air check for ${city.city} saved to your account.`);
      }
      return;
    }
    const item: LocalSavedCheck = {
      id:
        globalThis.crypto?.randomUUID?.() ??
        `${Date.now()}-${Math.random().toString(36).slice(2)}`,
      city: city.city,
      savedAt: new Date().toISOString(),
      mode: 'live',
      actions: [...doneActionIds],
    };
    const next = [item, ...localSavedChecks].slice(0, 50);
    try {
      localStorage.setItem('airwise-history', JSON.stringify(next));
    } catch {
      // Ignore storage quota errors
    }
    setLocalSavedChecks(next);
    setAnnouncement(`Air check for ${city.city} saved on this device.`);
  }, [city, doneActionIds, localSavedChecks, saveCloudAirCheck, summary, user]);

  const saveCurrentDailyPlan = useCallback(async () => {
    if (!user) {
      setAnnouncement(
        'Sign in to save daily plan snapshots across devices, or save an air check on this browser.',
      );
      return;
    }
    const ok = await saveCloudPlan(city, plan);
    if (ok) {
      setAnnouncement(`Daily plan for ${city.city} saved to your account.`);
    }
  }, [city, plan, saveCloudPlan, user]);

  const removeLocalCheck = useCallback(
    (id: string) => {
      const next = localSavedChecks.filter((item) => item.id !== id);
      try {
        localStorage.setItem('airwise-history', JSON.stringify(next));
      } catch {
        // Ignore
      }
      setLocalSavedChecks(next);
      setAnnouncement('Removed saved check from this device.');
    },
    [localSavedChecks],
  );

  const clearLocalChecks = useCallback(() => {
    try {
      localStorage.removeItem('airwise-history');
    } catch {
      // Ignore
    }
    setLocalSavedChecks([]);
    setAnnouncement('Cleared all saved checks from this device.');
  }, []);

  const clearRecentLocationHistory = useCallback(() => {
    clearRecentLocations();
    setRecentLocations([]);
    setAnnouncement('Cleared recent location searches.');
  }, []);

  const addDevicePlace = useCallback(
    (placeCity: City, customLabel?: string) => {
      const existing = devicePlaces.find(
        (p) =>
          p.city.toLowerCase() === placeCity.city.toLowerCase() &&
          Math.abs(p.latitude - placeCity.latitude) < 0.01 &&
          Math.abs(p.longitude - placeCity.longitude) < 0.01,
      );
      if (existing) {
        setAnnouncement(`${existing.label} is already in Saved Places on this browser.`);
        return;
      }
      const nextPlace: DeviceSavedPlace = {
        id:
          globalThis.crypto?.randomUUID?.() ??
          `place-${Date.now()}-${Math.random().toString(36).slice(2)}`,
        label: (customLabel?.trim() || placeCity.city).slice(0, 60),
        city: placeCity.city,
        state: placeCity.state,
        latitude: placeCity.latitude,
        longitude: placeCity.longitude,
        precision: placeCity.precision,
        isPrimary: devicePlaces.length === 0,
        createdAt: new Date().toISOString(),
      };
      const updated = [...devicePlaces, nextPlace].slice(0, 20);
      setDevicePlaces(updated);
      writeDeviceSavedPlaces(updated);
      setAnnouncement(`Pinned ${nextPlace.label} on this browser.`);
    },
    [devicePlaces],
  );

  const setPrimaryDevicePlace = useCallback(
    (id: string) => {
      const updated = devicePlaces.map((p) => ({
        ...p,
        isPrimary: p.id === id,
      }));
      setDevicePlaces(updated);
      writeDeviceSavedPlaces(updated);
      const chosen = updated.find((p) => p.id === id);
      if (chosen) {
        selectCity(
          {
            city: chosen.city,
            state: chosen.state,
            latitude: chosen.latitude,
            longitude: chosen.longitude,
            precision: chosen.precision,
          },
          { announce: false },
        );
        setAnnouncement(`${chosen.label} set as primary place on this browser.`);
      }
    },
    [devicePlaces, selectCity],
  );

  const renameDevicePlace = useCallback(
    (id: string, nextLabel: string) => {
      const trimmed = nextLabel.trim().slice(0, 60);
      if (!trimmed) return;
      const updated = devicePlaces.map((p) =>
        p.id === id ? { ...p, label: trimmed } : p,
      );
      setDevicePlaces(updated);
      writeDeviceSavedPlaces(updated);
      setAnnouncement(`Renamed place to ${trimmed}.`);
    },
    [devicePlaces],
  );

  const removeDevicePlace = useCallback(
    (id: string) => {
      const remaining = devicePlaces.filter((p) => p.id !== id);
      if (remaining.length > 0 && !remaining.some((p) => p.isPrimary)) {
        remaining[0] = { ...remaining[0], isPrimary: true };
      }
      setDevicePlaces(remaining);
      writeDeviceSavedPlaces(remaining);
      setAnnouncement('Removed place from this browser.');
    },
    [devicePlaces],
  );

  const refreshAll = useCallback(() => {
    setAnnouncement(`Refreshing air context for ${city.city}.`);
    setDataRefreshRevision((revision) => revision + 1);
    checkHealthAndSources();
    void loadEnvironmentalContext(city, forecastHours);
  }, [checkHealthAndSources, city, forecastHours, loadEnvironmentalContext]);

  const value = useMemo<AirContextValue>(
    () => ({
      city,
      liveConfigured,
      isOffline,
      welcomeVisible,
      summary,
      forecast,
      forecastHours,
      plan,
      sources,
      dataRefreshRevision,
      sourceNote,
      serviceStatus,
      busy,
      error,
      announcement,
      locationStatus,
      locationMessage,
      persona,
      budget,
      routines,
      goals,
      timeOfDay,
      indoor,
      doneActionIds,
      notFeasibleReasons,
      localSavedChecks,
      recentLocations,
      devicePlaces,
      selectCity,
      requestBrowserLocation,
      dismissWelcome,
      setForecastHours,
      setPersona,
      setBudget,
      toggleRoutine,
      toggleGoal,
      setTimeOfDay,
      setIndoor,
      toggleActionDone,
      markActionNotFeasible,
      saveCurrentAirCheck,
      saveCurrentDailyPlan,
      removeLocalCheck,
      clearLocalChecks,
      clearRecentLocationHistory,
      addDevicePlace,
      setPrimaryDevicePlace,
      renameDevicePlace,
      removeDevicePlace,
      refreshAll,
      announce: setAnnouncement,
    }),
    [
      addDevicePlace,
      announcement,
      budget,
      busy,
      city,
      clearLocalChecks,
      clearRecentLocationHistory,
      dataRefreshRevision,
      devicePlaces,
      dismissWelcome,
      doneActionIds,
      error,
      locationStatus,
      locationMessage,
      forecast,
      forecastHours,
      goals,
      indoor,
      isOffline,
      liveConfigured,
      localSavedChecks,
      markActionNotFeasible,
      notFeasibleReasons,
      persona,
      plan,
      recentLocations,
      refreshAll,
      removeDevicePlace,
      removeLocalCheck,
      renameDevicePlace,
      requestBrowserLocation,
      routines,
      saveCurrentAirCheck,
      saveCurrentDailyPlan,
      selectCity,
      serviceStatus,
      setPersona,
      setPrimaryDevicePlace,
      sourceNote,
      sources,
      summary,
      timeOfDay,
      toggleActionDone,
      toggleGoal,
      toggleRoutine,
      welcomeVisible,
    ],
  );

  return <AirContext.Provider value={value}>{children}</AirContext.Provider>;
}

export function useAir(): AirContextValue {
  const ctx = useContext(AirContext);
  if (!ctx) {
    throw new Error('useAir must be used inside AirProvider.');
  }
  return ctx;
}
