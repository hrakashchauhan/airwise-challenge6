import { useEffect, useMemo, useState } from 'react';
import { Icon } from '../components/Icon';
import { EVIDENCE_CATALOG, type EvidenceMetadata } from '../domain/evidence';

export const LEARNING_PROGRESS_STORAGE_KEY = 'airwise-learning-progress-v1';

function readReviewedEvidenceIds(): string[] {
  try {
    const raw = JSON.parse(localStorage.getItem(LEARNING_PROGRESS_STORAGE_KEY) || '[]');
    if (!Array.isArray(raw)) return [];
    return raw.filter(
      (id): id is string =>
        typeof id === 'string' && Object.prototype.hasOwnProperty.call(EVIDENCE_CATALOG, id),
    );
  } catch {
    return [];
  }
}

function writeReviewedEvidenceIds(ids: string[]) {
  try {
    localStorage.setItem(LEARNING_PROGRESS_STORAGE_KEY, JSON.stringify(ids));
  } catch {
    // Device storage is optional; the library still works when it is unavailable.
  }
}

export function LocalLearningPage() {
  const sources = useMemo<EvidenceMetadata[]>(() => Object.values(EVIDENCE_CATALOG), []);
  const [reviewedIds, setReviewedIds] = useState<string[]>(readReviewedEvidenceIds);

  useEffect(() => {
    writeReviewedEvidenceIds(reviewedIds);
  }, [reviewedIds]);

  const toggleReviewed = (evidenceId: string) => {
    setReviewedIds((current) =>
      current.includes(evidenceId)
        ? current.filter((id) => id !== evidenceId)
        : [...current, evidenceId],
    );
  };

  return (
    <div className="page-stack">
      <div className="section-header" style={{ marginBottom: 0 }}>
        <div className="section-header-copy">
          <span className="eyebrow">CURATED SOURCE LIBRARY</span>
          <h1>Local Learning</h1>
          <p>
            Explore the verified public sources AIRWISE uses to explain air-quality data and
            practical guidance. This is a new curated library, not restored historical learning
            content and not a source of current environmental readings.
          </p>
        </div>
        <div className="surface surface--sunken" style={{ padding: 'var(--space-4)', minWidth: '220px' }}>
          <strong>{reviewedIds.length} of {sources.length} reviewed</strong>
          <progress
            value={reviewedIds.length}
            max={sources.length}
            aria-label="Curated sources reviewed"
            style={{ display: 'block', width: '100%', marginTop: 'var(--space-2)' }}
          />
        </div>
      </div>

      <div className="status-banner status-banner--info" role="status">
        <div className="status-banner-main">
          <Icon name="info" size={18} />
          <span>
            Review progress is stored only on this browser. It is not synced to an account and it
            does not affect environmental data or recommendations.
          </span>
        </div>
      </div>

      <section aria-labelledby="learning-sources-heading">
        <div className="section-header" style={{ marginBottom: 'var(--space-4)' }}>
          <div className="section-header-copy">
            <span className="eyebrow">SOURCE-BY-SOURCE</span>
            <h2 id="learning-sources-heading">Read the evidence and its limits</h2>
            <p>
              Each card identifies the publisher, applicability, a key finding, and a limitation so
              a citation is never presented as a blanket guarantee.
            </p>
          </div>
        </div>

        <div className="source-adapter-grid">
          {sources.map((source) => {
            const reviewed = reviewedIds.includes(source.id);
            return (
              <article key={source.id} className="adapter-card">
                <div style={{ display: 'flex', justifyContent: 'space-between', gap: 'var(--space-2)', alignItems: 'start' }}>
                  <span className="meta-pill">{source.id}</span>
                  <label style={{ display: 'inline-flex', gap: '6px', alignItems: 'center', fontSize: 'var(--text-caption)' }}>
                    <input
                      type="checkbox"
                      checked={reviewed}
                      onChange={() => toggleReviewed(source.id)}
                      aria-label={`Mark ${source.id} as reviewed on this device`}
                    />
                    Reviewed
                  </label>
                </div>
                <h3 style={{ fontSize: 'var(--text-h4)' }}>{source.title}</h3>
                <p className="text-tertiary" style={{ fontSize: 'var(--text-caption)' }}>
                  {source.publisher} · {source.jurisdiction} · {source.publicationDate}
                </p>
                <div>
                  <strong>Key finding</strong>
                  <p>{source.keyFinding}</p>
                </div>
                <div>
                  <strong>Limitation</strong>
                  <p>{source.limitations}</p>
                </div>
                <a href={source.url} target="_blank" rel="noopener noreferrer">
                  Open original source <span className="sr-only">for {source.title}</span>
                </a>
              </article>
            );
          })}
        </div>
      </section>
    </div>
  );
}
