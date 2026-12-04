import { useState } from 'react';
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
  { value: 'outdoor_worker', label: 'Outdoor worker' },
  { value: 'caregiver', label: 'Parent / caregiver' },
  { value: 'household_cook', label: 'Household cook' },
  { value: 'older_adult', label: 'Older adult' },
];

const BUDGET_OPTIONS: { value: BudgetCode; label: string }[] = [
  { value: 'no_cost', label: 'Free options only' },
  { value: 'low_cost', label: 'Low-cost options' },
  { value: 'flexible', label: 'Any budget' },
];

const TIME_OPTIONS: { value: TimeOfDay | ''; label: string }[] = [
  { value: '', label: 'Any time today' },
  { value: 'morning', label: 'Morning' },
  { value: 'midday', label: 'Midday' },
  { value: 'evening', label: 'Evening' },
  { value: 'night', label: 'Night' },
];

const ROUTINE_CHIPS: { value: RoutineActivity; label: string }[] = [
  { value: 'home', label: 'At home' },
  { value: 'commute', label: 'Daily commute' },
  { value: 'outdoor_work', label: 'Outdoor work' },
  { value: 'school', label: 'School / campus' },
  { value: 'cooking', label: 'Cooking' },
  { value: 'exercise', label: 'Walk / exercise' },
  { value: 'caregiving', label: 'Caregiving' },
];

const GOAL_CHIPS: { value: GoalCode; label: string }[] = [
  { value: 'general_awareness', label: 'General awareness' },
  { value: 'safe_commute', label: 'Safer commute' },
  { value: 'cleaner_cooking', label: 'Cleaner cooking air' },
  { value: 'protect_children', label: 'Protect children' },
  { value: 'outdoor_fitness', label: 'Outdoor fitness' },
  { value: 'reduce_dust', label: 'Reduce dust' },
];

const INDOOR_QUESTIONS: [keyof IndoorContextState, string, string][] = [
  [
    'cooking_or_combustion_present',
    'Cooking or burning indoors',
    'Cooking flame, stove, incense, mosquito coils, or other indoor burning.',
  ],
  [
    'visible_smoke',
    'Visible smoke indoors',
    'Smoke accumulating indoors indicates an active source that needs priority attention.',
  ],
  [
    'ventilation_limited',
    'Limited ventilation',
    'Windows face heavy traffic, cannot be opened safely, or no kitchen exhaust.',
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

  const [showConfig, setShowConfig] = useState(false);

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

  // Status messages with plain language
  const statusMessages = [
    isUnavailable && {
      type: 'info' as const,
      title: 'No live reading',
      description: 'General guidance — no current air-quality data for this location.',
    },
    isStale && {
      type: 'warning' as const,
      title: 'Data may be outdated',
      description: 'Check the timestamp before relying on this plan.',
    },
    hasConflict && {
      type: 'warning' as const,
      title: 'Sources differ',
      description: 'Station and forecast show different levels. Plan uses the more concerning reading.',
    },
  ].filter(Boolean) as Array<{ type: 'info' | 'warning'; title: string; description: string }>;

  return (
    <div className="page-stack">
      {statusMessages.map((msg, idx) => (
        <div key={idx} className={`status-banner status-banner--${msg.type}`} role="status">
          <div className="status-banner-main">
            <Icon name={msg.type === 'warning' ? 'alert' : 'info'} size={18} />
            <div>
              <strong>{msg.title}</strong>
              <span style={{ marginLeft: '8px' }}>{msg.description}</span>
            </div>
          </div>
        </div>
      ))}

      <div className="section-header" style={{ marginBottom: 0 }}>
        <div className="section-header-copy">
          <span className="eyebrow">DAILY PLAN</span>
          <h1>{t.planHeadingPrefix} {city.city}</h1>
          <p>
            Based on your routine, budget, and current air conditions. Not medical advice.
          </p>
        </div>
        <ProvenanceBadge summary={summary} />
      </div>

      {/* Primary: Recommendations first */}
      <section className="surface" aria-labelledby="recommended-steps-heading">
        <div className="section-header">
          <div className="section-header-copy">
            <span className="eyebrow">YOUR RECOMMENDATIONS</span>
            <h2 id="recommended-steps-heading">Recommended steps for today</h2>
            <p>
              {plan.record_type === 'forecast'
                ? 'Based on 24-hour forecast. Check local readings for current conditions.'
                : isUnavailable
                  ? 'General preparedness — no live reading available.'
                  : 'Based on current local air quality and your profile.'}
            </p>
          </div>

          <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
            <button
              type="button"
              className="btn btn--secondary btn--sm"
              onClick={() => void saveCurrentDailyPlan()}
            >
              <Icon name="check" size={14} />
              <span>{user ? 'Save plan' : 'Save plan (sign in to sync)'}</span>
            </button>
            <button
              type="button"
              className="btn btn--ghost btn--sm"
              onClick={() => setShowConfig(!showConfig)}
              aria-expanded={showConfig}
            >
              <Icon name="sliders" size={14} />
              <span>{showConfig ? 'Hide settings' : 'Customize plan'}</span>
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
            <p className="text-secondary">No recommendations for this configuration.</p>
          )}
        </div>

        {plan.limitations.length > 0 && (
          <details className="limitations-disclosure">
            <summary>Limitations & notes</summary>
            <ul className="disclosure-list">
              {plan.limitations.map((lim, i) => <li key={i}>{lim}</li>)}
            </ul>
          </details>
        )}
      </section>

      {/* Secondary: Configuration - collapsible */}
      <details className="surface" open={showConfig}>
        <summary style={{ cursor: 'pointer', listStyle: 'none', display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '12px' }}>
          <div style={{ display: 'grid', gap: '4px' }}>
            <span className="eyebrow">
              <Icon name="sliders" size={14} /> PLAN SETTINGS
            </span>
            <h2 style={{ fontSize: 'var(--text-h3)' }}>Customize your plan</h2>
          </div>
          <Icon name={showConfig ? 'chevronUp' : 'chevronDown'} size={16} />
        </summary>

        <div style={{ display: 'grid', gap: 'var(--space-5)', marginTop: 'var(--space-4)' }}>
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
                Planned activity time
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
            <span className="field-label">Your routines today</span>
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
      </details>

      {/* Indoor Air Check - collapsible */}
      <details id="indoor" className="surface" open>
        <summary style={{ cursor: 'pointer', listStyle: 'none', display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '12px' }}>
          <div style={{ display: 'grid', gap: '4px' }}>
            <span className="eyebrow">
              <Icon name="home" size={14} /> INDOOR AIR
            </span>
            <h2 style={{ fontSize: 'var(--text-h3)' }}>{t.planIndoorHeading}</h2>
          </div>
          <Icon name="chevronDown" size={16} />
        </summary>

        <div style={{ display: 'grid', gap: 'var(--space-4)', marginTop: 'var(--space-4)' }}>
          <p className="text-secondary" style={{ fontSize: 'var(--text-body-sm)' }}>
            This checklist doesn't measure indoor air. Your answers adjust the plan above.
          </p>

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
              <Icon name="home" size={14} /> GUIDANCE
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
                ? 'If safe, reduce or stop the active smoke source. Keep household members away from the plume. Never seal a smoky room completely.'
                : indoor.cooking_or_combustion_present
                  ? 'Use lids while cooking, avoid unnecessary incense or coil smoke, and vent kitchen fumes briefly even if outdoor air is hazy.'
                  : 'There is no universal open-or-close window rule. Weigh outdoor haze, road dust, heat comfort, and indoor cooking fumes together.'}
            </p>

            <div className="status-banner status-banner--warning" style={{ padding: '10px 12px' }}>
              <div className="status-banner-main">
                <Icon name="info" size={16} />
                <strong>{t.planIndoorUnmeasured}</strong>
              </div>
            </div>

            <span className="text-tertiary" style={{ fontSize: 'var(--text-caption)' }}>
              AIRWISE doesn't recommend specific purifier brands, plants, or DIY fixes as PM2.5 substitutes.{' '}
              {!user && <RouteLink to="/settings">Save preferences in Settings.</RouteLink>}
            </span>
          </aside>
        </div>
      </details>
    </div>
  );
}