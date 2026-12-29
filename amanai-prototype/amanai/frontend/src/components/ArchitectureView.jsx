import React, { useState } from 'react';
import { Layers, Settings2, Info, ShieldCheck, Check } from 'lucide-react';
import { api } from '../api.js';
import { VerdictTag } from './VerdictPanel.jsx';

export function ArchitectureView({ categories, aiConfig, onDataChanged, onNotify }) {
  const [preferredMode, setPreferredMode] = useState(aiConfig?.preferred_mode || 'auto');
  const [groqKey, setGroqKey] = useState('');
  const [groqModel, setGroqModel] = useState(aiConfig?.groq_model || 'llama-3.3-70b-versatile');
  const [cfAccount, setCfAccount] = useState('');
  const [cfToken, setCfToken] = useState('');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  async function saveAI(e) {
    e.preventDefault();
    setSaving(true);
    setError('');
    try {
      const payload = { preferred_mode: preferredMode, groq_model: groqModel };
      if (groqKey.trim()) payload.groq_api_key = groqKey.trim();
      if (cfAccount.trim()) payload.cf_account_id = cfAccount.trim();
      if (cfToken.trim()) payload.cf_api_token = cfToken.trim();
      await api.updateAI(payload);
      setGroqKey('');
      setCfToken('');
      onDataChanged?.();
      onNotify?.('Engine settings saved.');
    } catch (err) {
      setError(err.message);
    } finally {
      setSaving(false);
    }
  }

  async function clearCache() {
    setError('');
    try {
      await api.clearCache();
      onDataChanged?.();
      onNotify?.('Cache cleared. Parent overrides kept.');
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <div className="page">
      <section className="card stack">
        <div>
          <h1 className="card-title row" style={{ fontSize: 17 }}>
            <Layers size={18} color="var(--brand)" aria-hidden="true" /> Two-layer architecture
          </h1>
          <p className="card-sub">
            Because modern Android apps encrypt traffic with HTTPS/TLS and certificate pinning, DNS filtering handles
            device-wide guardrails while content inspection runs inside controlled surfaces without rooting the device.
          </p>
        </div>

        <div className="layer-band">
          <div className="layer-head">Layer 1 — Device guardrails (Android Kotlin / Jetpack Compose)</div>
          <div className="layer-cols">
            <div>
              <strong className="text-sm">Local VpnService &amp; DNS</strong>
              <p className="text-xs muted" style={{ marginTop: 3 }}>
                Blocks unsafe domains using allow/block lists and enforces SafeSearch via DNS/SNI — no HTTPS decryption.
              </p>
            </div>
            <div>
              <strong className="text-sm">UsageStatsManager</strong>
              <p className="text-xs muted" style={{ marginTop: 3 }}>
                Tracks daily app usage, enforces screen-time limits, and triggers the PIN-locked break screen.
              </p>
            </div>
            <div>
              <strong className="text-sm">DevicePolicyManager</strong>
              <p className="text-xs muted" style={{ marginTop: 3 }}>
                Restricts unmanaged browsers for younger tiers and helps prevent unauthorized uninstalls.
              </p>
            </div>
          </div>
        </div>

        <div className="layer-band layer-band-brand">
          <div className="layer-head">Layer 2 — Controlled surfaces (pre-exposure content filtering)</div>
          <div className="layer-cols">
            <div>
              <strong className="text-sm">In-app Safe Browser</strong>
              <p className="text-xs muted" style={{ marginTop: 3 }}>
                Checks page text and holds images blurred until cleared.
              </p>
            </div>
            <div>
              <strong className="text-sm">Safe Video Viewer</strong>
              <p className="text-xs muted" style={{ marginTop: 3 }}>
                Screens YouTube title, channel, captions, and thumbnail before unlocking playback.
              </p>
            </div>
            <div>
              <strong className="text-sm">Learning Hub</strong>
              <p className="text-xs muted" style={{ marginTop: 3 }}>
                Replaces blocked items with age-matched educational alternatives.
              </p>
            </div>
          </div>
        </div>

        <div className="layer-band">
          <div className="layer-head">Layer 3 — Backend &amp; cache (FastAPI + SQLite / PostgreSQL)</div>
          <div className="layer-cols">
            <div>
              <strong className="text-sm">Verdict cache &amp; DNS rules</strong>
              <p className="text-xs muted" style={{ marginTop: 3 }}>
                SHA-256 hash and video ID lookup plus parent domain lists. Raw child media is not stored.
              </p>
            </div>
            <div>
              <strong className="text-sm">Pluggable classifier</strong>
              <p className="text-xs muted" style={{ marginTop: 3 }}>
                Local TF-IDF baseline by default; optional free-tier Groq (LLM + Whisper) or Cloudflare Workers AI.
              </p>
            </div>
            <div>
              <strong className="text-sm">Parent feedback</strong>
              <p className="text-xs muted" style={{ marginTop: 3 }}>
                Allow/block overrides persist directly to the cache and log for future evaluation.
              </p>
            </div>
          </div>
        </div>
      </section>

      <div className="grid-2">
        <form className="card stack" onSubmit={saveAI}>
          <div className="between">
            <div>
              <h2 className="card-title row">
                <Settings2 size={17} color="var(--brand)" aria-hidden="true" /> Classification engine &amp; keys
              </h2>
              <p className="card-sub">Optional — leave blank to keep running locally without external keys.</p>
            </div>
            <span className="status status-allow">Active: {aiConfig?.active_provider}</span>
          </div>

          {error && <div className="callout callout-error" role="alert">{error}</div>}

          <div className="field">
            <label htmlFor="ai-mode">Routing mode</label>
            <select id="ai-mode" className="select" value={preferredMode} onChange={(e) => setPreferredMode(e.target.value)}>
              <option value="auto">Auto (use key if configured, otherwise local)</option>
              <option value="local">Local only</option>
              <option value="groq">Groq</option>
              <option value="cloudflare">Cloudflare Workers AI</option>
            </select>
          </div>

          <div className="field">
            <label htmlFor="groq-key">
              Groq API key {aiConfig?.groq_configured ? '(configured)' : '(optional)'}
            </label>
            <input
              id="groq-key"
              className="input"
              type="password"
              autoComplete="off"
              value={groqKey}
              onChange={(e) => setGroqKey(e.target.value)}
              placeholder="gsk_..."
            />
          </div>

          <div className="field">
            <label htmlFor="groq-model">Groq model</label>
            <input id="groq-model" className="input" value={groqModel} onChange={(e) => setGroqModel(e.target.value)} />
          </div>

          <div className="grid-2" style={{ gap: 12 }}>
            <div className="field">
              <label htmlFor="cf-id">Cloudflare account ID</label>
              <input id="cf-id" className="input" value={cfAccount} onChange={(e) => setCfAccount(e.target.value)} placeholder={aiConfig?.cloudflare_configured ? 'Configured' : 'Optional'} />
            </div>
            <div className="field">
              <label htmlFor="cf-tok">Cloudflare token</label>
              <input id="cf-tok" className="input" type="password" autoComplete="off" value={cfToken} onChange={(e) => setCfToken(e.target.value)} placeholder="Optional" />
            </div>
          </div>

          <div className="between">
            <button type="button" className="btn btn-secondary btn-sm" onClick={clearCache}>Clear cache</button>
            <button type="submit" className="btn btn-primary btn-sm" disabled={saving}>
              <Check size={14} aria-hidden="true" /> Save settings
            </button>
          </div>
          <p className="text-xs muted">Keys stay in server memory for this session only and are never sent back to the browser.</p>
        </form>

        <div className="card stack">
          <h2 className="card-title row">
            <Info size={17} color="var(--brand)" aria-hidden="true" /> Current scope
          </h2>

          <div className="card-soft stack-xs text-sm" style={{ background: 'var(--brand-tint)', borderColor: 'var(--brand-line)' }}>
            <strong style={{ color: 'var(--brand)' }}>Implemented right now</strong>
            <ul style={{ paddingInlineStart: 18, color: 'var(--ink-body)' }} className="stack-xs text-xs">
              <li>FastAPI backend, SQLite database, and Supabase-compatible <code>schema.sql</code></li>
              <li>Arabic, English, and French TF-IDF baseline with keyword rules and age-tier policies</li>
              <li>SHA-256 and video ID verdict cache, plus DNS allow/block rule list</li>
              <li>YouTube oEmbed metadata lookup, best-effort captions, and 6 offline sample videos</li>
              <li>Child browser simulation, pre-exposure blur, screen-time lock (PIN <code>1234</code>), and CSV export</li>
              <li>Optional Groq (text and Whisper audio) and Cloudflare Workers AI adapters</li>
            </ul>
          </div>

          <div className="card-soft stack-xs text-sm">
            <strong>Planned next</strong>
            <ul style={{ paddingInlineStart: 18, color: 'var(--ink-body)' }} className="stack-xs text-xs">
              <li>Replace the local image color/hash heuristic with a pretrained ViT or NSFW model</li>
              <li>Benchmark pretrained multilingual models (e.g., AraBERT, XLM-RoBERTa) on an expert-reviewed dataset</li>
              <li>Build the companion Android Kotlin/Compose client against this API</li>
            </ul>
          </div>
        </div>
      </div>

      <section className="card stack">
        <div>
          <h2 className="card-title row">
            <ShieldCheck size={17} color="var(--brand)" aria-hidden="true" /> Draft classification rubric
          </h2>
          <p className="card-sub">Eight categories for review with Islamic studies, education, and psychology advisors.</p>
        </div>
        <div className="table-wrap">
          <table className="tbl">
            <thead>
              <tr>
                <th>Category</th>
                <th>Arabic</th>
                <th>Definition</th>
                <th>6–9 yrs</th>
                <th>10–12 yrs</th>
                <th>13–16 yrs</th>
              </tr>
            </thead>
            <tbody>
              {categories.map((c) => (
                <tr key={c.id}>
                  <td><strong>{c.label}</strong></td>
                  <td className="rtl-left" lang="ar" style={{ whiteSpace: 'nowrap' }}>{c.label_ar}</td>
                  <td className="text-xs muted" style={{ maxWidth: 340 }}>{c.description}</td>
                  <td><VerdictTag verdict={c.defaults['6-9']} /></td>
                  <td><VerdictTag verdict={c.defaults['10-12']} /></td>
                  <td><VerdictTag verdict={c.defaults['13-16']} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
