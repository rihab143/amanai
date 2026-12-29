import React from 'react';
import { Check, AlertTriangle, Ban, ThumbsUp, ThumbsDown, ExternalLink, ShieldAlert, ShieldCheck } from 'lucide-react';
import { formatEngine, formatTier } from '../format.js';

export function VerdictTag({ verdict }) {
  if (verdict === 'ALLOW') {
    return (
      <span className="status status-allow">
        <Check size={12} strokeWidth={2.5} aria-hidden="true" /> Allowed
      </span>
    );
  }
  if (verdict === 'WARN') {
    return (
      <span className="status status-warn">
        <AlertTriangle size={12} strokeWidth={2.2} aria-hidden="true" /> Guided
      </span>
    );
  }
  return (
    <span className="status status-block">
      <Ban size={12} strokeWidth={2.2} aria-hidden="true" /> Blocked
    </span>
  );
}

const CALLOUT_CLASS = {
  ALLOW: 'callout-allow',
  WARN: 'callout-warn',
  BLOCK: 'callout-block',
};

const HEADING = {
  ALLOW: 'Allowed',
  WARN: 'Flagged for parent guidance',
  BLOCK: 'Blocked before exposure',
};

export function VerdictPanel({ result, categories, activeTier, onFeedback, compact = false }) {
  if (!result) return null;

  const scores = result.scores || {};
  const ranked = [...categories]
    .map((c) => ({ ...c, score: Number(scores[c.id] || 0) }))
    .sort((a, b) => b.score - a.score)
    .slice(0, compact ? 4 : 6);

  return (
    <div className="card stack-lg">
      <div className={`callout ${CALLOUT_CLASS[result.verdict] || ''}`}>
        <div style={{ flex: 1, minWidth: 0 }}>
          <h3 className="callout-title">
            {result.verdict === 'ALLOW' ? (
              <ShieldCheck size={20} aria-hidden="true" />
            ) : (
              <ShieldAlert size={20} aria-hidden="true" />
            )}
            {HEADING[result.verdict] || result.verdict}
            {result.human_override && <span className="status status-info">Parent override</span>}
          </h3>
          <p className="text-sm body-text" style={{ marginTop: 6 }} dir="auto">
            {result.reasoning}
          </p>
          <div className="meta-line">
            <span className="meta-chip">{Number(result.latency_ms || 0).toFixed(1)} ms</span>
            <span className="meta-chip" style={result.cache_hit ? { background: 'var(--info-tint)', color: 'var(--info)', borderColor: 'var(--info-line)' } : undefined}>
              {result.cache_hit ? 'Cache hit' : formatTier(result.tier_resolved)}
            </span>
            <span className="meta-chip">{formatEngine(result.engine_mode)}</span>
            {result.language && <span className="meta-chip">Language: {result.language.toUpperCase()}</span>}
            <span className="meta-chip">Confidence: {Math.round((result.confidence || 0) * 100)}%</span>
            <span className="meta-chip">Raw media not stored</span>
          </div>
        </div>

        {onFeedback && result.log_id && (
          <div className="stack-xs" style={{ alignItems: 'flex-end' }}>
            <span className="text-xs muted">Parent feedback</span>
            <div className="row">
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                style={{ color: 'var(--brand)', borderColor: 'var(--brand-line)' }}
                onClick={() => onFeedback(result.log_id, 'OVERRIDDEN_ALLOW')}
              >
                <ThumbsUp size={13} aria-hidden="true" /> Allow
              </button>
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                style={{ color: 'var(--block)', borderColor: 'var(--block-line)' }}
                onClick={() => onFeedback(result.log_id, 'CONFIRMED_BLOCK')}
              >
                <ThumbsDown size={13} aria-hidden="true" /> Block
              </button>
            </div>
          </div>
        )}
      </div>

      {!compact && result.pipeline_trace && (
        <div className="stack-sm">
          <h4 className="text-xs muted" style={{ fontWeight: 700 }}>5-stage pipeline execution</h4>
          <ol className="trace-grid">
            {result.pipeline_trace.map((step) => (
              <li key={step.stage} className={`trace-card ${step.status}`}>
                <span className="trace-step">Stage {step.stage}</span>
                <strong className="trace-name">{formatTier(step.name)}</strong>
                <span className="trace-detail">{step.detail}</span>
              </li>
            ))}
          </ol>
        </div>
      )}

      <div className="grid-2">
        <div className="card-soft stack-sm">
          <h4 className="text-xs muted" style={{ fontWeight: 700 }}>Category scores</h4>
          <div className="stack-sm" style={{ marginTop: 4 }}>
            {ranked.map((c) => {
              const pct = Math.round(c.score * 100);
              const color = pct >= 45 ? 'var(--block)' : pct >= 28 ? 'var(--warn)' : 'var(--brand)';
              return (
                <div key={c.id} className="score-row">
                  <span style={{ color: pct >= 28 ? 'var(--ink)' : 'var(--ink-body)', fontWeight: pct >= 28 ? 600 : 400 }}>
                    {c.label}
                  </span>
                  <div className="bar-track" aria-hidden="true">
                    <div className="bar-fill" style={{ width: `${Math.max(2, pct)}%`, background: color }} />
                  </div>
                  <span style={{ textAlign: 'end', fontWeight: 700, color }}>{pct}%</span>
                </div>
              );
            })}
          </div>
        </div>

        <div className="card-soft stack">
          <div className="stack-sm">
            <h4 className="text-xs muted" style={{ fontWeight: 700 }}>Age-tier policy comparison</h4>
            <div className="tier-grid" style={{ marginTop: 4 }}>
              {[
                ['6-9', 'Strict'],
                ['10-12', 'Guided'],
                ['13-16', 'Balanced'],
              ].map(([tier, label]) => (
                <div key={tier} className={`tier-box ${activeTier === tier ? 'current' : ''}`}>
                  <div>
                    <div className="text-sm" style={{ fontWeight: 700 }}>{tier} yrs</div>
                    <div className="text-xs muted">{label}</div>
                  </div>
                  <VerdictTag verdict={result.age_tier_matrix?.[tier] || result.verdict} />
                </div>
              ))}
            </div>
          </div>

          {result.matched_signals && result.matched_signals.length > 0 && (
            <div className="stack-xs">
              <span className="text-xs muted" style={{ fontWeight: 700 }}>Matched signals</span>
              <div className="row" style={{ gap: 6 }}>
                {result.matched_signals.slice(0, 8).map((s, i) => (
                  <span key={i} className="status status-warn" dir="auto">{s.term}</span>
                ))}
              </div>
            </div>
          )}

          {result.content_hash && (
            <div className="text-xs muted" style={{ marginTop: 'auto' }}>
              Stored hash: <code>{result.content_hash}</code>
            </div>
          )}
        </div>
      </div>

      {result.alternatives && result.alternatives.length > 0 && (
        <div className="stack-sm">
          <h4 className="text-xs muted" style={{ fontWeight: 700 }}>Safe educational alternatives</h4>
          <div className="grid-3">
            {result.alternatives.map((alt) => (
              <a
                key={alt.id}
                href={alt.url}
                target="_blank"
                rel="noopener noreferrer"
                className="alt-card"
              >
                <div className="between">
                  <span className="status status-allow">{alt.category}</span>
                  <ExternalLink size={13} color="var(--brand)" aria-hidden="true" />
                </div>
                <strong dir="auto">{alt.title}</strong>
                <span className="text-xs muted">{alt.subtitle}</span>
                <span className="text-xs" style={{ color: 'var(--brand)', fontWeight: 600, marginTop: 'auto' }}>
                  Ages {alt.min_age}–{alt.max_age}, {alt.duration_label}
                </span>
              </a>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
