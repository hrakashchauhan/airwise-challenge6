import { useState } from 'react';
import {
  describeRecordType,
  evaluateFreshness,
  formatAveragingPeriod,
  formatIstTimestamp,
  formatPollutantValue,
  POLLUTANT_META,
  selectPrimaryPollutant,
} from '../domain/airQuality';
import { resolveEvidenceList } from '../domain/evidence';
import type { Action, ActionReasonCode, AirSummary, Pollutant } from '../types';
import { Icon } from './Icon';

export function ProvenanceBadge({ summary }: { summary: AirSummary }) {
  const { badgeText, tone } = describeRecordType(summary);
  const iconName =
    tone === 'observation'
      ? 'check'
      : tone === 'demo' || tone === 'stale'
        ? 'alert'
        : tone === 'unavailable'
          ? 'info'
          : 'clock';

  return (
    <span className={`provenance-badge provenance-badge--${tone}`}>
      <Icon name={iconName} size={14} />
      <span>{badgeText}</span>
    </span>
  );
}

export function PollutantStrip({
  pollutants,
  isUnavailable,
}: {
  pollutants: Pollutant[];
  isUnavailable?: boolean;
}) {
  if (pollutants.length === 0) {
    return (
      <div className="surface surface--sunken" style={{ padding: 'var(--space-4)' }}>
        <div style={{ display: 'flex', alignItems: 'flex-start', gap: '12px' }}>
          <Icon name="info" size={18} />
          <div>
            <strong style={{ display: 'block', fontSize: 'var(--text-body-sm)' }}>
              {isUnavailable ? 'No current environmental reading' : 'No pollutant readings returned'}
            </strong>
            <span className="text-secondary" style={{ fontSize: 'var(--text-label)' }}>
              {isUnavailable
                ? 'No verified environmental source returned a usable reading for this location. Missing values are never shown as zero.'
                : 'The active source did not report numeric values for this interval. Missing values are never shown as zero.'}
            </span>
          </div>
        </div>
      </div>
    );
  }

  const primary = selectPrimaryPollutant(pollutants);

  return (
    <div className="pollutant-strip" role="list" aria-label="Reported pollutant concentrations">
      {pollutants.map((p) => {
        const meta = POLLUTANT_META[p.pollutant] || {
          label: p.pollutant.toUpperCase(),
          shortName: 'Pollutant',
          description: '',
        };
        const isMissing = p.value === null || !Number.isFinite(p.value);
        const isPrimary = primary?.pollutant === p.pollutant && !isMissing;

        return (
          <div
            key={p.pollutant}
            role="listitem"
            className={`pollutant-cell ${isPrimary ? 'pollutant-cell--primary' : ''}`}
          >
            <span className="pollutant-name">
              {meta.label}
              {isPrimary ? ' · Primary' : ''}
            </span>
            <strong
              className={`pollutant-value ${isMissing ? 'pollutant-value--missing' : 'tabular'}`}
            >
              {formatPollutantValue(p.value)}
            </strong>
            <span className="pollutant-unit">
              {isMissing ? 'Value unavailable' : p.unit || 'Unit unavailable'} ·{' '}
              {formatAveragingPeriod(p.averaging_period)}
            </span>
          </div>
        );
      })}
    </div>
  );
}

export function SourceDisclosure({ summary }: { summary: AirSummary }) {
  const freshness = evaluateFreshness(summary);

  return (
    <section className="surface" aria-labelledby="provenance-heading">
      <div style={{ display: 'grid', gap: 'var(--space-3)' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
          <span className="eyebrow">
            <Icon name="shield" size={14} /> DATA PROVENANCE &amp; LIMITS
          </span>
          <span className="meta-pill">{freshness.label}</span>
        </div>

        <h2 id="provenance-heading" style={{ fontSize: 'var(--text-h3)' }}>
          {summary.source.source_name}
        </h2>

        <dl
          style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fit, minmax(170px, 1fr))',
            gap: '10px 16px',
            fontSize: 'var(--text-label)',
          }}
        >
          <div>
            <dt className="text-tertiary">Data class</dt>
            <dd style={{ fontWeight: 600 }}>
              {summary.source.data_kind.replaceAll('_', ' ')}
            </dd>
          </div>
          <div>
            <dt className="text-tertiary">Spatial / temporal step</dt>
            <dd style={{ fontWeight: 600 }}>
              {summary.source.grid_resolution_km
                ? `~${summary.source.grid_resolution_km} km model grid`
                : 'Coarse reference area'}
              {summary.source.time_step_hours ? ` · ${summary.source.time_step_hours}h base run` : ''}
            </dd>
          </div>
          <div>
            <dt className="text-tertiary">Valid time</dt>
            <dd className="tabular" style={{ fontWeight: 600 }}>
              {summary.valid_time ? formatIstTimestamp(summary.valid_time) : 'Not applicable'}
            </dd>
          </div>
          <div>
            <dt className="text-tertiary">Retrieved at</dt>
            <dd className="tabular" style={{ fontWeight: 600 }}>
              {formatIstTimestamp(summary.retrieved_at)} ({freshness.ageText})
            </dd>
          </div>
        </dl>

        {summary.limitations.length > 0 && (
          <ul className="disclosure-list">
            {summary.limitations.map((line, idx) => (
              <li key={idx}>{line}</li>
            ))}
          </ul>
        )}

        {summary.source.source_url && (
          <div>
            <a
              href={summary.source.source_url}
              target="_blank"
              rel="noopener noreferrer"
              className="text-action"
              style={{ paddingLeft: 0 }}
            >
              Inspect upstream source documentation
              <Icon name="arrowRight" size={14} />
            </a>
          </div>
        )}
      </div>
    </section>
  );
}

const REASON_OPTIONS: { value: ActionReasonCode; label: string }[] = [
  { value: 'work_constraint', label: 'Work or shift schedule prevents it' },
  { value: 'cost', label: 'Too expensive right now' },
  { value: 'time', label: 'Not enough time today' },
  { value: 'access', label: 'No household exhaust or equipment access' },
  { value: 'not_relevant', label: 'Does not apply to my routine' },
  { value: 'other', label: 'Other constraint' },
];

export function ActionCard({
  action,
  index,
  completed,
  notFeasibleReason,
  onToggleDone,
  onMarkNotFeasible,
  compact = false,
}: {
  action: Action;
  index: number;
  completed: boolean;
  notFeasibleReason?: ActionReasonCode;
  onToggleDone: (id: string) => void;
  onMarkNotFeasible?: (id: string, reason: ActionReasonCode) => void;
  compact?: boolean;
}) {
  const [pickingReason, setPickingReason] = useState(false);
  const citations = resolveEvidenceList(action.evidence_ids);

  return (
    <article className={`action-item ${completed ? 'action-item--completed' : ''}`}>
      <div className="action-item-top">
        <div className="action-item-heading">
          <span className="action-step-num" aria-hidden="true">
            {completed ? <Icon name="check" size={15} /> : `0${index + 1}`}
          </span>
          <div style={{ display: 'grid', gap: '4px' }}>
            <h3 className="action-item-title">{action.title}</h3>
            {action.relevant_pollutant_or_condition && !compact && (
              <span className="text-tertiary" style={{ fontSize: 'var(--text-caption)' }}>
                Trigger: {action.relevant_pollutant_or_condition}
              </span>
            )}
          </div>
        </div>
        {action.priority && (
          <span className="meta-pill" style={{ textTransform: 'capitalize' }}>
            {action.priority} priority
          </span>
        )}
      </div>

      <p className="action-item-why">{action.why}</p>

      <div className="action-tags">
        <span className="meta-pill">
          <Icon name="clock" size={13} />
          {action.timing}
        </span>
        <span className="meta-pill" style={{ textTransform: 'capitalize' }}>
          {action.effort} effort
        </span>
        <span className="meta-pill">
          {action.cost_band === 'no_cost'
            ? 'No cost'
            : action.cost_band === 'low_cost'
              ? 'Low cost'
              : 'Flexible budget'}
        </span>
        {notFeasibleReason && (
          <span className="meta-pill">
            Marked not feasible ({notFeasibleReason.replaceAll('_', ' ')})
          </span>
        )}
      </div>

      <div className="action-controls">
        <details className="evidence-disclosure">
          <summary>
            Evidence &amp; limitations ({citations.length}{' '}
            {citations.length === 1 ? 'source' : 'sources'})
          </summary>
          <div className="evidence-drawer">
            {action.limitations.length > 0 && (
              <div>
                <strong>Important caveats:</strong>{' '}
                {action.limitations.join(' ')}
              </div>
            )}
            {citations.length > 0 && (
              <ul className="citation-list">
                {citations.map((cit) => (
                  <li key={cit.id} className="citation-card">
                    <div style={{ display: 'flex', justifyContent: 'space-between', gap: '8px', flexWrap: 'wrap' }}>
                      <strong>
                        [{cit.id}] {cit.title}
                      </strong>
                      <span>
                        {cit.publisher} ({cit.publicationDate})
                      </span>
                    </div>
                    <span>{cit.keyFinding}</span>
                    <a href={cit.url} target="_blank" rel="noopener noreferrer">
                      Open source reference
                    </a>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </details>

        <div className="action-buttons">
          <button
            type="button"
            className={`btn btn--sm ${completed ? 'btn--primary' : 'btn--secondary'}`}
            aria-pressed={completed}
            aria-label={`${completed ? 'Mark not completed' : 'Mark completed'}: ${action.title}`}
            onClick={() => onToggleDone(action.id)}
          >
            <Icon name="check" size={14} />
            <span>{completed ? 'Completed' : 'Mark done'}</span>
          </button>

          {!compact && onMarkNotFeasible && (
            <button
              type="button"
              className="btn btn--sm btn--ghost"
              aria-expanded={pickingReason}
              onClick={() => setPickingReason((prev) => !prev)}
            >
              Not feasible?
            </button>
          )}
        </div>
      </div>

      {pickingReason && onMarkNotFeasible && (
        <div
          className="surface surface--sunken"
          style={{ padding: 'var(--space-3)', display: 'grid', gap: '8px' }}
        >
          <span style={{ fontSize: 'var(--text-caption)', fontWeight: 650 }}>
            Why is this step impractical today? (Helps keep guidance realistic)
          </span>
          <div className="choice-grid">
            {REASON_OPTIONS.map((opt) => (
              <button
                key={opt.value}
                type="button"
                className="choice-chip"
                onClick={() => {
                  onMarkNotFeasible(action.id, opt.value);
                  setPickingReason(false);
                }}
              >
                {opt.label}
              </button>
            ))}
          </div>
        </div>
      )}
    </article>
  );
}
