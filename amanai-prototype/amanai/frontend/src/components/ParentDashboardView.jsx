import React, { useEffect, useState } from 'react';
import { BarChart3, Users, Globe, Download, ThumbsUp, ThumbsDown, Trash2 } from 'lucide-react';
import { api } from '../api.js';
import { formatCategory, formatModality, formatTier } from '../format.js';
import { VerdictTag } from './VerdictPanel.jsx';

export function ParentDashboardView({ profiles, categories, domainRules, stats, onDataChanged, onNotify }) {
  const [tab, setTab] = useState('activity');
  const [logs, setLogs] = useState([]);
  const [logsError, setLogsError] = useState('');
  const [actionError, setActionError] = useState('');

  const [filterChild, setFilterChild] = useState('');
  const [filterVerdict, setFilterVerdict] = useState('');
  const [filterModality, setFilterModality] = useState('');

  const [selectedId, setSelectedId] = useState(profiles?.[0]?.id || '');
  const [draft, setDraft] = useState(null);
  const [newName, setNewName] = useState('');
  const [newAge, setNewAge] = useState(10);

  const [newDomain, setNewDomain] = useState('');
  const [newAction, setNewAction] = useState('BLOCK');
  const [newCat, setNewCat] = useState('custom');

  async function fetchLogs() {
    setLogsError('');
    try {
      const data = await api.listLogs({
        child_id: filterChild,
        verdict: filterVerdict,
        modality: filterModality,
        limit: 80,
      });
      setLogs(data);
    } catch (err) {
      setLogsError(err.message);
    }
  }

  useEffect(() => {
    fetchLogs();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [filterChild, filterVerdict, filterModality, stats?.total_scans]);

  useEffect(() => {
    const found = profiles.find((p) => p.id === selectedId) || profiles[0];
    if (found) {
      setSelectedId(found.id);
      setDraft({ ...found, category_overrides: { ...(found.category_overrides || {}) } });
    }
  }, [profiles, selectedId]);

  async function handleFeedback(logId, action) {
    setActionError('');
    try {
      await api.sendFeedback(logId, action, 'Updated in parent dashboard');
      onDataChanged?.();
      fetchLogs();
      onNotify?.(action === 'OVERRIDDEN_ALLOW' ? 'Saved override: Allowed.' : 'Saved override: Blocked.');
    } catch (err) {
      setActionError(err.message);
    }
  }

  async function saveProfile(e) {
    e.preventDefault();
    if (!draft) return;
    setActionError('');
    try {
      await api.updateChild(draft.id, {
        name: draft.name,
        age: Number(draft.age),
        strictness: draft.strictness,
        daily_limit_minutes: Number(draft.daily_limit_minutes),
        safe_search: draft.safe_search,
        category_overrides: draft.category_overrides,
      });
      onDataChanged?.();
      onNotify?.(`Saved policy for ${draft.name}.`);
    } catch (err) {
      setActionError(err.message);
    }
  }

  async function addChild(e) {
    e.preventDefault();
    if (!newName.trim()) return;
    setActionError('');
    try {
      const colors = ['#0f766e', '#1d4ed8', '#0e7490', '#334155', '#b45309'];
      const created = await api.createChild({
        name: newName.trim(),
        age: Number(newAge),
        daily_limit_minutes: 90,
        avatar_color: colors[profiles.length % colors.length],
      });
      setNewName('');
      setSelectedId(created.id);
      onDataChanged?.();
      onNotify?.(`Added profile for ${created.name}.`);
    } catch (err) {
      setActionError(err.message);
    }
  }

  async function addDomain(e) {
    e.preventDefault();
    if (!newDomain.trim()) return;
    setActionError('');
    try {
      await api.addDomain({ domain: newDomain.trim(), action: newAction, category: newCat, note: '' });
      setNewDomain('');
      onDataChanged?.();
      onNotify?.(`Added DNS rule (${newAction}).`);
    } catch (err) {
      setActionError(err.message);
    }
  }

  async function deleteDomain(id) {
    setActionError('');
    try {
      await api.deleteDomain(id);
      onDataChanged?.();
      onNotify?.('Rule removed.');
    } catch (err) {
      setActionError(err.message);
    }
  }

  const total = Math.max(1, stats?.total_scans || 0);
  const allowPct = Math.round(((stats?.allowed || 0) / total) * 100);
  const warnPct = Math.round(((stats?.warned || 0) / total) * 100);
  const blockPct = Math.max(0, 100 - allowPct - warnPct);
  const maxCat = Math.max(1, ...(stats?.by_category || []).map((c) => c.count));

  return (
    <div className="page">
      <div className="between">
        <div className="seg-tabs" role="tablist" aria-label="Parent sections">
          {[
            ['activity', 'Activity reports', BarChart3],
            ['profiles', 'Profiles & policies', Users],
            ['domains', `DNS rules (${domainRules.length})`, Globe],
          ].map(([id, label, Icon]) => (
            <button
              key={id}
              type="button"
              role="tab"
              aria-selected={tab === id}
              className="seg-tab"
              onClick={() => {
                setTab(id);
                setActionError('');
              }}
            >
              <Icon size={15} aria-hidden="true" /> {label}
            </button>
          ))}
        </div>
        <a href={api.exportCsvUrl()} className="btn btn-secondary btn-sm" download>
          <Download size={14} aria-hidden="true" /> Export CSV
        </a>
      </div>

      {actionError && <div className="callout callout-error" role="alert">{actionError}</div>}

      {tab === 'activity' && (
        <div className="stack-md">
          <div className="grid-2">
            <div className="card stack-sm">
              <div>
                <h2 className="card-title">Verdict distribution</h2>
                <p className="card-sub">Across scanner, browser, and video checks.</p>
              </div>
              <div className="seg-bar" style={{ marginTop: 6 }} aria-hidden="true">
                <div style={{ width: `${allowPct}%`, background: 'var(--brand)' }} />
                <div style={{ width: `${warnPct}%`, background: 'var(--warn)' }} />
                <div style={{ width: `${blockPct}%`, background: 'var(--block)' }} />
              </div>
              <div className="between text-xs" style={{ fontWeight: 600, marginTop: 4 }}>
                <span style={{ color: 'var(--brand)' }}>Allowed: {stats?.allowed ?? 0} ({allowPct}%)</span>
                <span style={{ color: 'var(--warn)' }}>Guided: {stats?.warned ?? 0} ({warnPct}%)</span>
                <span style={{ color: 'var(--block)' }}>Blocked: {stats?.blocked ?? 0} ({blockPct}%)</span>
              </div>
              {(stats?.by_modality || []).length > 0 && (
                <div className="row" style={{ marginTop: 6, gap: 6 }}>
                  {stats.by_modality.map((m) => (
                    <span key={m.modality} className="status status-neutral">
                      {formatModality(m.modality)}: {m.count}
                    </span>
                  ))}
                </div>
              )}
            </div>

            <div className="card stack-sm">
              <div>
                <h2 className="card-title">Flagged by category</h2>
                <p className="card-sub">Top policy reasons caught before exposure.</p>
              </div>
              <div className="stack-sm" style={{ marginTop: 4 }}>
                {(stats?.by_category || []).slice(0, 5).map((item) => (
                  <div key={item.category} className="score-row">
                    <span>{formatCategory(categories, item.category)}</span>
                    <div className="bar-track" aria-hidden="true">
                      <div className="bar-fill" style={{ width: `${Math.round((item.count / maxCat) * 100)}%`, background: 'var(--navy)' }} />
                    </div>
                    <span style={{ textAlign: 'end', fontWeight: 700 }}>{item.count}</span>
                  </div>
                ))}
              </div>
            </div>
          </div>

          <div className="card stack">
            <div className="between">
              <div>
                <h2 className="card-title">Moderation log &amp; feedback</h2>
                <p className="card-sub">Allow or confirm blocks — decisions update the verdict cache immediately.</p>
              </div>
              <div className="row">
                <label htmlFor="f-child" className="sr-only">Filter by child</label>
                <select id="f-child" className="select select-compact" value={filterChild} onChange={(e) => setFilterChild(e.target.value)}>
                  <option value="">All children</option>
                  {profiles.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
                </select>
                <label htmlFor="f-verdict" className="sr-only">Filter by verdict</label>
                <select id="f-verdict" className="select select-compact" value={filterVerdict} onChange={(e) => setFilterVerdict(e.target.value)}>
                  <option value="">All verdicts</option>
                  <option value="BLOCK">Blocked</option>
                  <option value="WARN">Guided</option>
                  <option value="ALLOW">Allowed</option>
                </select>
                <label htmlFor="f-mod" className="sr-only">Filter by type</label>
                <select id="f-mod" className="select select-compact" value={filterModality} onChange={(e) => setFilterModality(e.target.value)}>
                  <option value="">All types</option>
                  <option value="text">Text</option>
                  <option value="video">Video</option>
                  <option value="domain">Domain</option>
                  <option value="url">Web page</option>
                  <option value="image">Image</option>
                  <option value="audio">Audio</option>
                </select>
              </div>
            </div>

            {logsError ? (
              <div className="callout callout-error" role="alert">
                Could not load logs: {logsError}
              </div>
            ) : (
              <div className="table-wrap">
                <table className="tbl">
                  <thead>
                    <tr>
                      <th>Child</th>
                      <th>Content</th>
                      <th>Type</th>
                      <th>Category</th>
                      <th>Verdict</th>
                      <th>Stage &amp; time</th>
                      <th>Action</th>
                    </tr>
                  </thead>
                  <tbody>
                    {logs.map((row) => (
                      <tr key={row.id}>
                        <td>
                          <strong>{row.child_name}</strong>
                          <div className="text-xs muted">{row.age_tier}</div>
                        </td>
                        <td style={{ maxWidth: 270 }}>
                          <div className="truncate" style={{ fontWeight: 500 }} dir="auto" title={row.preview_label}>
                            {row.preview_label}
                          </div>
                          <div className="text-xs muted">
                            {row.cache_hit ? 'Cache hit' : 'Fresh check'}
                            {row.parent_feedback ? ` — ${row.parent_feedback.replace(/_/g, ' ').toLowerCase()}` : ''}
                          </div>
                        </td>
                        <td><span className="status status-neutral">{formatModality(row.modality)}</span></td>
                        <td className="text-xs">{formatCategory(categories, row.top_category)}</td>
                        <td><VerdictTag verdict={row.verdict} /></td>
                        <td className="text-xs muted">
                          <div>{row.cache_hit ? 'Cache' : formatTier(row.tier_resolved)}</div>
                          <div className="mono">{row.latency_ms} ms</div>
                        </td>
                        <td>
                          <div className="row" style={{ flexWrap: 'nowrap', gap: 6 }}>
                            <button
                              type="button"
                              className="btn btn-secondary btn-icon"
                              style={{ color: 'var(--brand)', borderColor: 'var(--brand-line)' }}
                              aria-label={`Allow ${row.preview_label}`}
                              onClick={() => handleFeedback(row.id, 'OVERRIDDEN_ALLOW')}
                            >
                              <ThumbsUp size={13} />
                            </button>
                            <button
                              type="button"
                              className="btn btn-secondary btn-icon"
                              style={{ color: 'var(--block)', borderColor: 'var(--block-line)' }}
                              aria-label={`Block ${row.preview_label}`}
                              onClick={() => handleFeedback(row.id, 'CONFIRMED_BLOCK')}
                            >
                              <ThumbsDown size={13} />
                            </button>
                          </div>
                        </td>
                      </tr>
                    ))}
                    {logs.length === 0 && (
                      <tr>
                        <td colSpan={7} style={{ textAlign: 'center', padding: 28 }} className="muted">
                          No entries match these filters.
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      )}

      {tab === 'profiles' && (
        <div className="grid-profiles">
          <div className="card stack" style={{ alignSelf: 'start' }}>
            <h2 className="card-title">Child profiles</h2>
            <div className="stack-xs">
              {profiles.map((p) => (
                <button
                  key={p.id}
                  type="button"
                  className="profile-row"
                  aria-current={p.id === selectedId ? 'true' : undefined}
                  onClick={() => setSelectedId(p.id)}
                >
                  <div className="row">
                    <div className="avatar" style={{ background: p.avatar_color }}>{p.name[0]}</div>
                    <div>
                      <div className="text-sm" style={{ fontWeight: 600 }}>{p.name}</div>
                      <div className="text-xs muted">{p.age} yrs, {p.strictness}</div>
                    </div>
                  </div>
                  <span className="mono muted">{p.used_today_minutes}/{p.daily_limit_minutes}m</span>
                </button>
              ))}
            </div>

            <details style={{ borderTop: '1px solid var(--line)', paddingTop: 10 }}>
              <summary>Add child profile</summary>
              <form className="stack-sm" style={{ marginTop: 10 }} onSubmit={addChild}>
                <div className="field">
                  <label htmlFor="new-child-name">Name</label>
                  <input id="new-child-name" className="input" value={newName} onChange={(e) => setNewName(e.target.value)} required />
                </div>
                <div className="field">
                  <label htmlFor="new-child-age">Age (4–17)</label>
                  <input id="new-child-age" className="input" type="number" min={4} max={17} value={newAge} onChange={(e) => setNewAge(e.target.value)} required />
                </div>
                <button type="submit" className="btn btn-dark btn-sm">Create profile</button>
              </form>
            </details>
          </div>

          {draft && (
            <form className="card stack-md" onSubmit={saveProfile}>
              <div className="between">
                <div>
                  <h2 className="card-title">{draft.name} — policy settings</h2>
                  <p className="card-sub">Age tier: {draft.age_tier} yrs</p>
                </div>
                <button type="submit" className="btn btn-primary btn-sm">Save changes</button>
              </div>

              <div className="grid-3">
                <div className="field">
                  <label htmlFor="ed-name">Name</label>
                  <input id="ed-name" className="input" value={draft.name} onChange={(e) => setDraft({ ...draft, name: e.target.value })} />
                </div>
                <div className="field">
                  <label htmlFor="ed-age">Age</label>
                  <input id="ed-age" className="input" type="number" min={4} max={17} value={draft.age} onChange={(e) => setDraft({ ...draft, age: Number(e.target.value) })} />
                </div>
                <div className="field">
                  <label htmlFor="ed-strict">Strictness</label>
                  <select id="ed-strict" className="select" value={draft.strictness} onChange={(e) => setDraft({ ...draft, strictness: e.target.value })}>
                    <option value="strict">Strict</option>
                    <option value="guided">Guided</option>
                    <option value="balanced">Balanced</option>
                  </select>
                </div>
              </div>

              <div className="grid-2 card-soft">
                <div className="field">
                  <label htmlFor="ed-limit">Daily limit: {draft.daily_limit_minutes} minutes</label>
                  <input
                    id="ed-limit"
                    type="range"
                    min={15}
                    max={240}
                    step={15}
                    value={draft.daily_limit_minutes}
                    onChange={(e) => setDraft({ ...draft, daily_limit_minutes: Number(e.target.value) })}
                  />
                </div>
                <div style={{ display: 'flex', alignItems: 'center' }}>
                  <label className="check-row">
                    <input
                      type="checkbox"
                      checked={draft.safe_search}
                      onChange={(e) => setDraft({ ...draft, safe_search: e.target.checked })}
                    />
                    Enforce SafeSearch
                  </label>
                </div>
              </div>

              <div className="stack-sm">
                <h3 className="card-title" style={{ fontSize: 14.5 }}>Category overrides</h3>
                <div className="table-wrap">
                  <table className="tbl">
                    <thead>
                      <tr>
                        <th>Category</th>
                        <th>Default</th>
                        <th>Action</th>
                      </tr>
                    </thead>
                    <tbody>
                      {categories.map((c) => {
                        const def = c.defaults[draft.age_tier] || 'BLOCK';
                        const cur = draft.category_overrides?.[c.id] || '';
                        return (
                          <tr key={c.id}>
                            <td>
                              <strong>{c.label}</strong>
                              <div className="text-xs muted rtl-left" lang="ar">{c.label_ar}</div>
                            </td>
                            <td><VerdictTag verdict={def} /></td>
                            <td>
                              <label htmlFor={`ov-${c.id}`} className="sr-only">Action for {c.label}</label>
                              <select
                                id={`ov-${c.id}`}
                                className="select select-compact"
                                value={cur}
                                onChange={(e) => {
                                  const next = { ...(draft.category_overrides || {}) };
                                  if (!e.target.value) delete next[c.id];
                                  else next[c.id] = e.target.value;
                                  setDraft({ ...draft, category_overrides: next });
                                }}
                              >
                                <option value="">Default ({def})</option>
                                <option value="BLOCK">Block</option>
                                <option value="WARN">Guided</option>
                                <option value="ALLOW">Allow</option>
                              </select>
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </div>
            </form>
          )}
        </div>
      )}

      {tab === 'domains' && (
        <div className="card stack-md">
          <div>
            <h2 className="card-title">DNS allow &amp; block rules</h2>
            <p className="card-sub">Checked first before scanning page content or running the classifier.</p>
          </div>

          <form className="grid-4" style={{ alignItems: 'end' }} onSubmit={addDomain}>
            <div className="field">
              <label htmlFor="dom-name">Domain</label>
              <input id="dom-name" className="input" value={newDomain} onChange={(e) => setNewDomain(e.target.value)} placeholder="example.com" required />
            </div>
            <div className="field">
              <label htmlFor="dom-act">Action</label>
              <select id="dom-act" className="select" value={newAction} onChange={(e) => setNewAction(e.target.value)}>
                <option value="BLOCK">Block</option>
                <option value="ALLOW">Allow</option>
              </select>
            </div>
            <div className="field">
              <label htmlFor="dom-cat">Category</label>
              <select id="dom-cat" className="select" value={newCat} onChange={(e) => setNewCat(e.target.value)}>
                <option value="custom">Custom</option>
                <option value="safe_educational">Safe</option>
                {categories.map((c) => <option key={c.id} value={c.id}>{c.label}</option>)}
              </select>
            </div>
            <button type="submit" className="btn btn-primary" style={{ height: 40 }}>Add rule</button>
          </form>

          <div className="table-wrap">
            <table className="tbl">
              <thead>
                <tr>
                  <th>Domain</th>
                  <th>Action</th>
                  <th>Category</th>
                  <th>Source</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {domainRules.map((r) => (
                  <tr key={r.id}>
                    <td className="mono">{r.domain}</td>
                    <td><VerdictTag verdict={r.action} /></td>
                    <td className="text-xs">{formatCategory(categories, r.category)}</td>
                    <td className="text-xs muted">{r.source}</td>
                    <td style={{ textAlign: 'end' }}>
                      <button
                        type="button"
                        className="btn btn-quiet btn-icon"
                        aria-label={`Remove ${r.domain}`}
                        onClick={() => deleteDomain(r.id)}
                      >
                        <Trash2 size={14} />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
