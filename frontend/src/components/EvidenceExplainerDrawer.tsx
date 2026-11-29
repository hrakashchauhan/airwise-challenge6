import { useState, type FormEvent } from 'react';
import { api, ApiError } from '../api';
import { resolveEvidenceList } from '../domain/evidence';
import type { AssistantResponse, BudgetCode, City, PersonaCode } from '../types';
import { Icon } from './Icon';

const SUGGESTED_QUESTIONS = [
  'What does this air information tell me?',
  'Should I ventilate while cooking?',
  'What is uncertain about this data?',
];

export function EvidenceExplainerDrawer({
  city,
  mode,
  liveConfigured,
  persona,
  budget,
  defaultExpanded = false,
}: {
  city: City;
  mode: 'live' | 'demo';
  liveConfigured: boolean;
  persona: PersonaCode;
  budget: BudgetCode;
  defaultExpanded?: boolean;
}) {
  const [question, setQuestion] = useState('');
  const [asking, setAsking] = useState(false);
  const [result, setResult] = useState<AssistantResponse | null>(null);
  const [errorMsg, setErrorMsg] = useState('');

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    const cleaned = question.trim();
    if (!cleaned || asking) return;

    setAsking(true);
    setErrorMsg('');
    setResult(null);

    if (!liveConfigured || mode === 'demo') {
      setResult({
        answer:
          'Demo mode has no verified local readings, so AIRWISE cannot give location-specific concentration guidance. For household ventilation, weigh whether indoor smoke or cooking fumes are present alongside outdoor conditions—there is no universal open-or-close rule.',
        evidence_ids: ['E003', 'E011'],
        limitations: [
          'DEMO — NOT LIVE DATA. Connect Live API mode for location-contextualised source explanations.',
        ],
        ai_enabled: false,
        fallback_reason: 'demo_mode',
      });
      setAsking(false);
      return;
    }

    try {
      const res = await api.ask({
        question: cleaned.slice(0, 1200),
        latitude: city.latitude,
        longitude: city.longitude,
        persona,
        budget_preference: budget,
      });
      setResult(res);
    } catch (err) {
      if (err instanceof ApiError && err.status === 429) {
        setErrorMsg('Rate limit reached for explanations. Please wait briefly before trying again.');
      } else {
        setErrorMsg(
          'The explanation service is temporarily unavailable. Rely on the deterministic recommendations and source metadata shown on this page.',
        );
      }
    } finally {
      setAsking(false);
    }
  };

  const citations = result ? resolveEvidenceList(result.evidence_ids) : [];

  return (
    <section className="surface" aria-labelledby="explainer-heading">
      <details open={defaultExpanded}>
        <summary
          style={{
            cursor: 'pointer',
            listStyle: 'none',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            gap: '12px',
          }}
        >
          <div style={{ display: 'grid', gap: '4px' }}>
            <span className="eyebrow">
              <Icon name="info" size={14} /> GROUNDED EVIDENCE EXPLAINER
            </span>
            <h2 id="explainer-heading" style={{ fontSize: 'var(--text-h3)' }}>
              Questions about this reading or its limitations
            </h2>
          </div>
          <span className="meta-pill">Deterministic rules + citations</span>
        </summary>

        <div style={{ display: 'grid', gap: 'var(--space-4)', marginTop: 'var(--space-4)' }}>
          <p className="text-secondary" style={{ fontSize: 'var(--text-body-sm)' }}>
            Ask what a pollutant metric means, how CAMS forecasts differ from CPCB stations, or
            how household cooking affects ventilation. AIRWISE cannot diagnose conditions or offer
            medical advice.
          </p>

          <div className="choice-grid" role="group" aria-label="Suggested provenance questions">
            {SUGGESTED_QUESTIONS.map((prompt) => (
              <button
                key={prompt}
                type="button"
                className="choice-chip"
                onClick={() => setQuestion(prompt)}
              >
                {prompt}
              </button>
            ))}
          </div>

          <form onSubmit={handleSubmit} style={{ display: 'grid', gap: 'var(--space-3)' }}>
            <div className="field">
              <label className="field-label" htmlFor="grounded-question-input">
                Your question
              </label>
              <textarea
                id="grounded-question-input"
                className="textarea"
                maxLength={1200}
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                placeholder="Ask about sources, averaging windows, uncertainty, or practical household steps…"
              />
            </div>

            <div
              style={{
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                gap: '12px',
                flexWrap: 'wrap',
              }}
            >
              <span className="text-tertiary tabular" style={{ fontSize: 'var(--text-caption)' }}>
                {question.length}/1200 · Do not include personal or medical details.
              </span>
              <button
                type="submit"
                className="btn btn--primary"
                disabled={asking || !question.trim()}
              >
                {asking ? 'Checking sources…' : 'Explain'}
              </button>
            </div>
          </form>

          {errorMsg && (
            <div className="status-banner status-banner--danger" role="alert">
              <span>{errorMsg}</span>
            </div>
          )}

          {result && (
            <article
              className="surface surface--sunken"
              style={{ padding: 'var(--space-4)', display: 'grid', gap: 'var(--space-3)' }}
              aria-live="polite"
            >
              <div style={{ display: 'flex', justifyContent: 'space-between', gap: '8px', flexWrap: 'wrap' }}>
                <span className="eyebrow">EVIDENCE-GROUNDED EXPLANATION</span>
                <span className="meta-pill">
                  {result.ai_enabled
                    ? 'Validated structured explanation'
                    : 'Deterministic fallback explanation'}
                </span>
              </div>

              <p style={{ fontSize: 'var(--text-body-sm)', whiteSpace: 'pre-line' }}>
                {result.answer}
              </p>

              {result.limitations.length > 0 && (
                <p className="text-secondary" style={{ fontSize: 'var(--text-caption)' }}>
                  <strong>Limitations:</strong> {result.limitations.join(' ')}
                </p>
              )}

              {citations.length > 0 && (
                <ul className="citation-list">
                  {citations.map((c) => (
                    <li key={c.id} className="citation-card">
                      <strong>
                        [{c.id}] {c.title} ({c.publisher})
                      </strong>
                      <a href={c.url} target="_blank" rel="noopener noreferrer">
                        Verify primary source
                      </a>
                    </li>
                  ))}
                </ul>
              )}
            </article>
          )}
        </div>
      </details>
    </section>
  );
}
