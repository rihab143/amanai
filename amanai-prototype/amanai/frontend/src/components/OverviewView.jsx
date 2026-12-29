import React, { useState } from 'react';
import { ScanSearch, Compass, ShieldAlert, Database, Clock, Lock, Loader2 } from 'lucide-react';
import { api } from '../api.js';
import { formatCategory, formatModality } from '../format.js';
import { VerdictPanel, VerdictTag } from './VerdictPanel.jsx';

function looksLikeYouTube(value) {
  return /youtube\.com|youtu\.be|^Demo[A-Za-z0-9]+$/i.test(value.trim());
}

function looksLikeDomain(value) {
  const v = value.trim();
  return !v.includes(' ') && /^[a-z0-9.-]+\.[a-z]{2,}(\/.*)?$/i.test(v.replace(/^https?:\/\//i, ''));
}

const STAGES = [
  ['Content detection and hashing', 'Hashes URL, text, image, or video ID without storing raw child media.'],
  ['Cache and DNS guard', 'Checks saved verdicts and domain allow/block lists before running a classifier.'],
  ['Multimodal analysis', 'Runs local AR/EN/FR text scoring, image color heuristic, or optional cloud API.'],
  ['Age-tier classification', 'Applies the 8-category rubric tuned for ages 6–9, 10–12, or 13–16 plus overrides.'],
  ['Pre-exposure action and alternatives', 'Allows safe items, blocks or holds harmful ones, and suggests learning links.'],
];

export function OverviewView({ stats, logs, categories, activeChild, onNavigate, onQuickDemo, onDataChanged }) {
  const [query, setQuery] = useState('');
  const [checking, setChecking] = useState(false);
  const [quickError, setQuickError] = useState('');
  const [quickResult, setQuickResult] = useState(null);

  async function handleQuickCheck(e) {
    e.preventDefault();
    const val = query.trim();
    if (!val) return;
    setChecking(true);
    setQuickError('');
    try {
      let res;
      if (looksLikeYouTube(val)) {
        res = await api.scanVideo({ url_or_id: val, child_id: activeChild?.id, source_surface: 'overview' });
      } else if (looksLikeDomain(val)) {
        res = await api.scanDomain({ domain_or_url: val, child_id: activeChild?.id, source_surface: 'overview' });
      } else {
        res = await api.scanText({ text: val, child_id: activeChild?.id, source_surface: 'overview' });
      }
      setQuickResult(res);
      onDataChanged?.();
    } catch (err) {
      setQuickError(err.message);
    } finally {
      setChecking(false);
    }
  }

  return (
    <div className="page">
      <section className="hero">
        <div className="hero-top">
          <div className="hero-copy">
            <h1 className="hero-title">Smart Digital Protection, Built for Family Values</h1>
            <p className="hero-lead">
              AMANAI pairs <strong>DNS domain guardrails</strong> with <strong>pre-exposure content filtering</strong> across
              Arabic, English, and French text, images, audio, and video — guided by ethical, educational, and Islamic
              principles, with safe alternatives instead of dead ends.
            </p>
          </div>
          <div className="row-md">
            <a
              href="/scanner"
              className="btn btn-hero"
              onClick={(e) => {
                e.preventDefault();
                onNavigate('/scanner');
              }}
            >
              <ScanSearch size={16} aria-hidden="true" /> Open scanner
            </a>
            <a
              href="/child"
              className="btn btn-hero-ghost"
              onClick={(e) => {
                e.preventDefault();
                onNavigate('/child');
              }}
            >
              <Compass size={16} aria-hidden="true" /> Launch child space
            </a>
          </div>
        </div>

        <form className="hero-quick" onSubmit={handleQuickCheck}>
          <label htmlFor="quick-input" className="text-xs" style={{ color: '#cbd5e1', fontWeight: 600 }}>
            Quick check for {activeChild?.name} ({activeChild?.age_tier} yrs, {activeChild?.strictness})
          </label>
          <div className="quick-form">
            <input
              id="quick-input"
              className="hero-input"
              dir="auto"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Paste text (Arabic, English, French), a domain, or a YouTube link"
            />
            <button type="submit" className="btn btn-hero" disabled={checking || !query.trim()}>
              {checking && <Loader2 size={15} className="spin" aria-hidden="true" />}
              Check
            </button>
          </div>
          <div className="row-md text-xs" style={{ color: '#9fb3c8' }}>
            <span>Try:</span>
            <button type="button" className="hero-link" onClick={() => setQuery('example-casino.test')}>
              example-casino.test
            </button>
            <button type="button" className="hero-link" onClick={() => onQuickDemo('text', 4)}>
              Gambling sample
            </button>
            <button type="button" className="hero-link" onClick={() => onQuickDemo('text', 2)}>
              Borderline history
            </button>
            <button type="button" className="hero-link" onClick={() => onQuickDemo('video', 'DemoBullyAr5')}>
              Arabic video sample
            </button>
          </div>
        </form>
      </section>

      {quickError && <div className="callout callout-error" role="alert">{quickError}</div>}

      {quickResult && (
        <VerdictPanel
          result={quickResult}
          categories={categories}
          activeTier={activeChild?.age_tier}
          compact
        />
      )}

      <div className="stack-xs">
        <div className="grid-4">
          <div className="kpi-card">
            <div className="kpi-head">
              <span className="kpi-label">Total inspections</span>
              <span className="kpi-icon" style={{ background: 'var(--info-tint)', color: 'var(--info)' }} aria-hidden="true">
                <ScanSearch size={17} />
              </span>
            </div>
            <div className="kpi-val">{stats?.total_scans ?? 0}</div>
            <div className="kpi-note">{stats?.allowed ?? 0} allowed, {stats?.warned ?? 0} guided</div>
          </div>

          <div className="kpi-card">
            <div className="kpi-head">
              <span className="kpi-label">Items blocked</span>
              <span className="kpi-icon" style={{ background: 'var(--block-tint)', color: 'var(--block)' }} aria-hidden="true">
                <ShieldAlert size={17} />
              </span>
            </div>
            <div className="kpi-val">{stats?.blocked ?? 0}</div>
            <div className="kpi-note">{stats?.parent_feedback_count ?? 0} parent reviews</div>
          </div>

          <div className="kpi-card">
            <div className="kpi-head">
              <span className="kpi-label">Cache hit rate</span>
              <span className="kpi-icon" style={{ background: 'var(--brand-tint)', color: 'var(--brand)' }} aria-hidden="true">
                <Database size={17} />
              </span>
            </div>
            <div className="kpi-val">{stats?.cache_hit_rate ?? 0}%</div>
            <div className="kpi-note">{stats?.cache_hits ?? 0} reused verdicts</div>
          </div>

          <div className="kpi-card">
            <div className="kpi-head">
              <span className="kpi-label">Average latency</span>
              <span className="kpi-icon" style={{ background: 'var(--warn-tint)', color: 'var(--warn)' }} aria-hidden="true">
                <Clock size={17} />
              </span>
            </div>
            <div className="kpi-val">{stats?.avg_latency_ms ?? 0} ms</div>
            <div className="kpi-note">Across local and cached checks</div>
          </div>
        </div>
        <p className="text-xs muted" style={{ paddingInlineStart: 4 }}>
          Counts include 12 starter sample log entries created with the database.
        </p>
      </div>

      <div className="grid-3">
        <div className="feature-card">
          <div className="between">
            <span className="feature-kicker" style={{ color: 'var(--info)' }}>Multilingual NLP</span>
            <span className="text-xs muted">AR / EN / FR</span>
          </div>
          <h2 className="feature-title">Test Arabic, English, and French</h2>
          <p className="feature-body">
            Compare a positive Arabic story against bullying, astrology, or French phishing text using the local TF-IDF baseline and keyword rules.
          </p>
          <div>
            <button type="button" className="btn btn-secondary btn-sm" onClick={() => onQuickDemo('text', 4)}>
              Run gambling sample
            </button>
          </div>
        </div>

        <div className="feature-card">
          <div className="between">
            <span className="feature-kicker" style={{ color: 'var(--warn)' }}>Age-tier policy</span>
            <span className="text-xs muted">6–9, 10–12, 13–16</span>
          </div>
          <h2 className="feature-title">Same content, different verdict</h2>
          <p className="feature-body">
            Switch between Youssef (8), Lina (12), and Adam (15) in the top bar — a borderline history passage shifts from Blocked to Guided to Allowed.
          </p>
          <div>
            <button type="button" className="btn btn-secondary btn-sm" onClick={() => onQuickDemo('text', 2)}>
              Try borderline sample
            </button>
          </div>
        </div>

        <div className="feature-card">
          <div className="between">
            <span className="feature-kicker">Pre-exposure gate</span>
            <span className="text-xs muted">YouTube &amp; samples</span>
          </div>
          <h2 className="feature-title">Screen videos before playback</h2>
          <p className="feature-body">
            Combines title, channel, transcript/captions, and thumbnail score before unlocking playback, then caches by video ID for repeat checks.
          </p>
          <div>
            <button type="button" className="btn btn-secondary btn-sm" onClick={() => onQuickDemo('video', 'DemoBullyAr5')}>
              Scan Arabic video
            </button>
          </div>
        </div>
      </div>

      <div className="grid-split">
        <section className="card stack">
          <div className="between">
            <div>
              <h2 className="card-title">How AMANAI works (5 stages)</h2>
              <p className="card-sub">Fast, local checks run first before any optional cloud API call.</p>
            </div>
            <a
              href="/system"
              className="text-link"
              onClick={(e) => {
                e.preventDefault();
                onNavigate('/system');
              }}
            >
              System details
            </a>
          </div>
          <ol className="stage-list">
            {STAGES.map(([title, desc], i) => (
              <li key={title} className="stage-item">
                <span className="stage-num">{i + 1}</span>
                <div>
                  <strong className="text-sm">{title}</strong>
                  <p className="text-xs muted" style={{ marginTop: 2 }}>{desc}</p>
                </div>
              </li>
            ))}
          </ol>
        </section>

        <section className="card stack">
          <div className="between">
            <div>
              <h2 className="card-title">Recent activity</h2>
              <p className="card-sub">
                Active profile: <strong>{activeChild?.name}</strong> ({activeChild?.age} yrs, {activeChild?.age_tier})
              </p>
            </div>
            <a
              href="/parent"
              className="text-link"
              onClick={(e) => {
                e.preventDefault();
                onNavigate('/parent');
              }}
            >
              View all
            </a>
          </div>

          <div className="stack-sm">
            {(logs || []).slice(0, 6).map((item) => (
              <div key={item.id} className="activity-row">
                <div style={{ minWidth: 0, flex: 1 }}>
                  <div className="truncate text-sm" style={{ fontWeight: 600 }} dir="auto">
                    {item.preview_label}
                  </div>
                  <div className="text-xs muted" style={{ marginTop: 2 }}>
                    {item.child_name}, {formatModality(item.modality)}, {formatCategory(categories, item.top_category)} — {item.latency_ms} ms
                  </div>
                </div>
                <VerdictTag verdict={item.verdict} />
              </div>
            ))}
          </div>

          <div className="text-xs muted row" style={{ marginTop: 'auto', paddingTop: 4, flexWrap: 'nowrap', alignItems: 'flex-start' }}>
            <Lock size={13} style={{ flexShrink: 0, marginTop: 2 }} aria-hidden="true" />
            <span>Parent PIN: <strong>1234</strong> — uploaded files are discarded immediately after hashing.</span>
          </div>
        </section>
      </div>
    </div>
  );
}
