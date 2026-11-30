import { useAir } from '../app/AirContext';
import { useAuth } from '../app/AuthContext';
import { RouteLink } from '../app/router';
import { useTheme } from '../app/ThemeContext';
import { ActionCard, ProvenanceBadge } from '../components/AirDataComponents';
import { Icon } from '../components/Icon';
import type {
  BudgetCode,
  GoalCode,
  IndoorContextState,
  PersonaCode,
  RoutineActivity,
  TimeOfDay,
} from '../types';

const PERSONA_OPTIONS: { value: PersonaCode; label: string }[] = [
  { value: 'resident', label: 'General resident' },
  { value: 'student_commuter', label: 'Student / commuter' },
  { value: 'outdoor_worker', label: 'Outdoor worker / vendor' },
  { value: 'caregiver', label: 'Parent / caregiver' },
  { value: 'household_cook', label: 'Household cook' },
  { value: 'older_adult', label: 'Older adult' },
];

const BUDGET_OPTIONS: { value: BudgetCode; label: string }[] = [
  { value: 'no_cost', label: 'No-cost steps only' },
  { value: 'low_cost', label: 'Low-cost options' },
  { value: 'flexible', label: 'Flexible budget' },
];

const TIME_OPTIONS: { value: TimeOfDay | ''; label: string }[] = [
  { value: '', label: 'Any time today' },
  { value: 'morning', label: 'Morning (rush / inversion)' },
  { value: 'midday', label: 'Midday' },
  { value: 'evening', label: 'Evening commute / cooking' },
  { value: 'night', label: 'Night / sleep' },
];

const ROUTINE_CHIPS: { value: RoutineActivity; label: string }[] = [
  { value: 'home', label: 'At home' },
  { value: 'commute', label: 'Daily commute' },
  { value: 'outdoor_work', label: 'Outdoor shift' },
  { value: 'school', label: 'School / campus' },
  { value: 'cooking', label: 'Kitchen cooking' },
  { value: 'exercise', label: 'Walk / outdoor exercise' },
  { value: 'caregiving', label: 'Family caregiving' },
];

const GOAL_CHIPS: { value: GoalCode; label: string }[] = [
  { value: 'general_awareness', label: 'Practical awareness' },
  { value: 'safe_commute', label: 'Lower-smoke commute' },
  { value: 'cleaner_cooking', label: 'Cleaner kitchen air' },
  { value: 'protect_children', label: 'Caregiving routines' },
  { value: 'outdoor_fitness', label: 'Pace outdoor exertion' },
  { value: 'reduce_dust', label: 'Reduce household dust' },
];

const INDOOR_QUESTIONS: [keyof IndoorContextState, string, string][] = [
  [
    'cooking_or_combustion_present',
    'Cooking or combustion indoors',
    'Cooking flame, biomass stove, incense, mosquito coils, or other indoor burning.',
  ],
  [
    'visible_smoke',
    'Visible smoke is present',
    'Smoke accumulating indoors indicates an active indoor source that needs priority attention.',
  ],
  [
    'ventilation_limited',
    'Ventilation is limited',
    'Windows face heavy road traffic, cannot be opened safely, or there is no kitchen exhaust.',
  ],
];

export function PlanPage() {
  const { user } = useAuth();
  const { t } = useTheme();
  const {
    city,
    summary,
    plan,
    persona,
    budget,
    routines,
    goals,
    timeOfDay,
    indoor,
    doneActionIds,
    notFeasibleReasons,
    setPersona,
    setBudget,
    toggleRoutine,
    toggleGoal,
    setTimeOfDay,
    setIndoor,
    toggleActionDone,
    markActionNotFeasible,
    saveCurrentDailyPlan,
  } = useAir();

  const planHasAirData = ['observation', 'forecast', 'model_estimate'].includes(plan.record_type);
  const isUnavailable =
    (summary.record_type === 'unknown' || summary.quality_status === 'unavailable') && !planHasAirData;
  const isStale = summary.quality_status === 'stale';
  const hasConflict =
    plan.record_type === 'observation' &&
    (summary.record_type === 'forecast' || summary.record_type === 'model_estimate');

  const toggleIndoorKey = (key: keyof IndoorContextState) => {
    setIndoor({ ...indoor, [key]: !indoor[key] });
  };

  return (
    <div className="page-stack">
      {isUnavailable && (
        <div className="status-banner status-banner--warning" role="status">
          <div className="status-banner-main">
            <Icon name="info" size={18} />
            <span><strong>No current environmental reading.</strong> These are general preparedness steps, not location-triggered advice.</span>
          </div>
        </div>
      )}
      {isStale && (
        <div className="status-banner status-banner--warning" role="status">
          <div className="status-banner-main">
            <Icon name="alert" size={18} />
            <span><strong>Stale evidence.</strong> Recheck the source timestamp before relying on this plan for today.</span>
          </div>
        </div>
      )}
      {hasConflict && (
        <div className="status-banner status-banner--warning" role="status">
          <div className="status-banner-main">
            <Icon name="alert" size={18} />
            <span><strong>Sources differ.</strong> Plan steps remain conditional and should not treat a regional model or lower value as current street-level safety.</span>
          </div>
        </div>
      )}
      <div className="section-header" style={{ marginBottom: 0 }}>
        <div className="section-header-copy">
          <span className="eyebrow">DETERMINISTIC DAILY PLANNING</span>
          <h1>
            {t.planHeadingPrefix} {city.city}
          </h1>
          <p>
            Recommendations are selected by reviewed deterministic rules ({plan.rule_version}),
            respecting livelihood constraints, household smoke, and budget—never medical claims.
          </p>
        </div>
        <ProvenanceBadge summary={summary} />
      </div>

      {/* Routine, Goal, Time & Budget Controls */}
      <section className="surface" aria-labelledby="routine-config-heading">
        <div style={{ display: 'grid', gap: 'var(--space-5)' }}>
          <h2 id="routine-config-heading" style={{ fontSize: 'var(--text-h3)' }}>
            1. Your routine &amp; constraints
          </h2>

          <div className="planner-controls-grid">
            <div className="field">
              <label className="field-label" htmlFor="plan-persona-select">
                What best describes your day?
              </label>
              <select
                id="plan-persona-select"
                className="select"
                value={persona}
                onChange={(e) => setPersona(e.target.value as PersonaCode)}
              >
                {PERSONA_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </div>

            <div className="field">
              <label className="field-label" htmlFor="plan-budget-select">
                Budget preference
              </label>
              <select
                id="plan-budget-select"
                className="select"
                value={budget}
                onChange={(e) => setBudget(e.target.value as BudgetCode)}
              >
                {BUDGET_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </div>

            <div className="field">
              <label className="field-label" htmlFor="plan-time-select">
                Planned activity window
              </label>
              <select
                id="plan-time-select"
                className="select"
                value={timeOfDay ?? ''}
                onChange={(e) =>
                  setTimeOfDay(e.target.value ? (e.target.value as TimeOfDay) : null)
                }
              >
                {TIME_OPTIONS.map((opt) => (
                  <option key={opt.label} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div style={{ display: 'grid', gap: 'var(--space-2)' }}>
            <span className="field-label">Active routines today</span>
            <div className="choice-grid" role="group" aria-label="Active routines">
              {ROUTINE_CHIPS.map((chip) => {
                const active = routines.includes(chip.value);
                return (
                  <button
                    key={chip.value}
                    type="button"
                    className={`choice-chip ${active ? 'is-selected' : ''}`}
                    aria-pressed={active}
                    onClick={() => toggleRoutine(chip.value)}
                  >
                    {chip.label}
                  </button>
                );
              })}
            </div>
          </div>

          <div style={{ display: 'grid', gap: 'var(--space-2)' }}>
            <span className="field-label">Focus priorities</span>
            <div className="choice-grid" role="group" aria-label="Focus priorities">
              {GOAL_CHIPS.map((chip) => {
                const active = goals.includes(chip.value);
                return (
                  <button
                    key={chip.value}
                    type="button"
                    className={`choice-chip ${active ? 'is-selected' : ''}`}
                    aria-pressed={active}
                    onClick={() => toggleGoal(chip.value)}
                  >
                    {chip.label}
                  </button>
                );
              })}
            </div>
          </div>
        </div>
      </section>

      {/* Recommended Actions */}
      <section className="surface" aria-labelledby="recommended-steps-heading">
        <div className="section-header">
          <div className="section-header-copy">
            <span className="eyebrow">RECOMMENDED STEPS</span>
            <h2 id="recommended-steps-heading">2. Evidence-backed actions</h2>
            <p>
              {plan.record_type === 'forecast'
                ? 'Precautions use the backend’s next-24-hour CAMS forecast and show the predicted higher-exposure window. It is a regional model, not an official CPCB AQI.'
                : isUnavailable
                  ? 'Showing general preparedness guidance because no verified current reading or forecast is available.'
                  : 'Each card lists its timing, effort, cost band, limitations, and primary-source citations.'}
            </p>
          </div>

          <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
            <button
              type="button"
              className="btn btn--secondary btn--sm"
              onClick={() => void saveCurrentDailyPlan()}
            >
              <Icon name="check" size={14} />
              <span>{user ? 'Save plan snapshot' : 'Save plan (requires sign-in)'}</span>
            </button>
          </div>
        </div>

        <div className="action-list">
          {plan.actions.map((action, idx) => (
            <ActionCard
              key={action.id}
              action={action}
              index={idx}
              completed={doneActionIds.includes(action.id)}
              notFeasibleReason={notFeasibleReasons[action.id]}
              onToggleDone={toggleActionDone}
              onMarkNotFeasible={markActionNotFeasible}
            />
          ))}
          {plan.actions.length === 0 && (
            <p className="text-secondary">No actions returned for this configuration.</p>
          )}
        </div>

        {plan.limitations.length > 0 && (
          <ul className="disclosure-list" style={{ marginTop: 'var(--space-4)' }}>
            {plan.limitations.map((lim, i) => (
              <li key={i}>{lim}</li>
            ))}
          </ul>
        )}
      </section>

      {/* Household Indoor Air Studio (#indoor anchor supported) */}
      <section id="indoor" className="surface" aria-labelledby="indoor-studio-heading">
        <div className="section-header">
          <div className="section-header-copy">
            <span className="eyebrow">HOUSEHOLD CONTEXT</span>
            <h2 id="indoor-studio-heading">{t.planIndoorHeading}</h2>
            <p>
              This checklist does not measure indoor air. Your answers adjust the daily plan above
              and frame conditional ventilation considerations.
            </p>
          </div>
        </div>

        <div className="indoor-studio-grid">
          <div style={{ display: 'grid', gap: 'var(--space-3)' }}>
            {INDOOR_QUESTIONS.map(([key, title, desc]) => (
              <label key={key} className="check-item">
                <input
                  type="checkbox"
                  checked={indoor[key]}
                  onChange={() => toggleIndoorKey(key)}
                />
                <span className="check-item-copy">
                  <strong>{title}</strong>
                  <span>{desc}</span>
                </span>
              </label>
            ))}
          </div>

          <aside className="indoor-outcome-card" aria-live="polite">
            <span className="eyebrow">
              <Icon name="home" size={14} /> CONDITIONAL GUIDANCE
            </span>
            <h3 style={{ fontSize: 'var(--text-h2)' }}>
              {indoor.visible_smoke
                ? 'Address the smoke source first'
                : indoor.cooking_or_combustion_present
                  ? 'Reduce indoor combustion where practical'
                  : 'Consider both indoor sources and outdoor conditions'}
            </h3>
            <p style={{ fontSize: 'var(--text-body-sm)', color: 'var(--color-text-secondary)' }}>
              {indoor.visible_smoke
                ? 'If safe to do so, reduce or stop the active smoke source and keep household members—especially children and older adults—away from the plume. Never seal a smoky room completely.'
                : indoor.cooking_or_combustion_present
                  ? 'Use lids while cooking, avoid unnecessary incense or coil smoke, and vent kitchen fumes briefly away from heavy roadside traffic even if ambient haze is elevated.'
                  : 'There is no universal open-or-close window rule. Weigh outdoor haze peaks, road dust, heat comfort, and indoor cooking fumes together.'}
            </p>

            <div className="status-banner status-banner--warning" style={{ padding: '10px 12px' }}>
              <div className="status-banner-main">
                <Icon name="info" size={16} />
                <strong>{t.planIndoorUnmeasured}</strong>
              </div>
            </div>

            <span className="text-tertiary" style={{ fontSize: 'var(--text-caption)' }}>
              AIRWISE does not recommend unverified air-purifier brands, houseplants, or DIY claims
              as PM2.5 substitutes.{' '}
              {!user && <RouteLink to="/settings">Save default preferences in Settings.</RouteLink>}
            </span>
          </aside>
        </div>
      </section>
    </div>
  );
}
