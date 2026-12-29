import React, { useEffect, useState } from 'react';
import { Globe, PlayCircle, BookOpen, Lock, Search, Loader2, X, ExternalLink, Play, Ban, AlertTriangle, ShieldCheck, ShieldAlert } from 'lucide-react';
import { api } from '../api.js';
import { Cover } from './Cover.jsx';
import { VerdictTag } from './VerdictPanel.jsx';

const BOOKMARKS = [
  ['quran.com', 'Safe'],
  ['khanacademy.org', 'Safe'],
  ['scratch.mit.edu', 'Safe'],
  ['teen-debate.org', 'Age-check'],
  ['school-gossip-blog.org', 'Page scan'],
  ['horoscope-daily-demo.test', 'DNS'],
  ['example-casino.test', 'DNS'],
  ['free-robux-scam.test', 'DNS'],
];

export function ChildModeView({ activeChild, demoVideos, safeAlternatives, onDataChanged, onNotify, onRequestParentUnlock }) {
  const [tab, setTab] = useState('browser');
  const [address, setAddress] = useState('khanacademy.org');
  const [browsing, setBrowsing] = useState(false);
  const [browserErr, setBrowserErr] = useState('');
  const [browserRes, setBrowserRes] = useState(null);

  const [videoUrl, setVideoUrl] = useState('');
  const [videoModal, setVideoModal] = useState(null);

  useEffect(() => {
    if (!videoModal) return;
    function onKey(e) {
      if (e.key === 'Escape') setVideoModal(null);
    }
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [videoModal]);

  const used = activeChild?.used_today_minutes ?? 0;
  const limit = activeChild?.daily_limit_minutes ?? 60;
  const pct = Math.min(100, Math.round((used / Math.max(1, limit)) * 100));
  const timeUp = used >= limit;

  async function navigateTo(target) {
    const q = (target ?? address).trim();
    if (!q) return;
    setAddress(q);
    setBrowsing(true);
    setBrowserErr('');
    try {
      const res = await api.scanDomain({ domain_or_url: q, child_id: activeChild?.id, source_surface: 'child_browser' });
      setBrowserRes(res);
      onDataChanged?.();
    } catch (err) {
      setBrowserErr(err.message);
    } finally {
      setBrowsing(false);
    }
  }

  async function openVideo(urlOrId) {
    const v = (urlOrId ?? videoUrl).trim();
    if (!v) return;
    setVideoModal({ loading: true });
    try {
      const res = await api.scanVideo({ url_or_id: v, child_id: activeChild?.id, source_surface: 'child_video' });
      setVideoModal(res);
      onDataChanged?.();
    } catch (err) {
      setVideoModal(null);
      onNotify?.(err.message);
    }
  }

  async function adjustTime(delta) {
    if (!activeChild) return;
    try {
      await api.adjustScreenTime(activeChild.id, delta);
      onDataChanged?.();
    } catch (err) {
      onNotify?.(err.message);
    }
  }

  return (
    <div className="page">
      <section className="child-banner">
        <div className="row-md">
          <div className="avatar avatar-lg" style={{ background: activeChild?.avatar_color || 'var(--brand)' }}>
            {(activeChild?.name || 'C')[0]}
          </div>
          <div className="stack-xs">
            <h1 className="card-title" style={{ fontSize: 20 }}>Assalamu Alaikum, {activeChild?.name}</h1>
            <div className="row text-xs muted">
              <span className="status status-allow">
                <ShieldCheck size={12} aria-hidden="true" /> Protected ({activeChild?.age_tier} yrs)
              </span>
              <span>{activeChild?.safe_search ? 'SafeSearch on' : 'SafeSearch off'}</span>
              <span>Simulated safe surface</span>
            </div>
          </div>
        </div>

        <div className="stack-xs" style={{ minWidth: 250 }}>
          <div className="between text-xs">
            <span style={{ fontWeight: 600 }}>Screen time today</span>
            <strong className="mono" style={{ color: timeUp ? 'var(--block)' : 'var(--brand)' }}>
              {used} / {limit} min
            </strong>
          </div>
          <div className="bar-track" style={{ background: 'rgba(11, 31, 58, 0.1)' }} aria-hidden="true">
            <div
              className="bar-fill"
              style={{ width: `${pct}%`, background: timeUp ? 'var(--block)' : pct >= 80 ? 'var(--warn)' : 'var(--brand)' }}
            />
          </div>
          <div className="row" style={{ justifyContent: 'flex-end', marginTop: 4 }}>
            <button type="button" className="btn btn-secondary btn-sm" onClick={() => adjustTime(15)}>
              +15 min
            </button>
            <button type="button" className="btn btn-quiet btn-sm" onClick={() => adjustTime(-used)}>
              Reset
            </button>
          </div>
        </div>
      </section>

      {timeUp ? (
        <div className="card" style={{ padding: '56px 24px' }}>
          <div className="center-state" style={{ maxWidth: 420 }}>
            <div className="shield-badge"><Lock size={24} aria-hidden="true" /></div>
            <h2 className="card-title" style={{ fontSize: 20 }}>Time for a break, {activeChild?.name}</h2>
            <p className="text-sm muted">
              You reached today’s {limit}-minute screen time limit. Rest your eyes, read, or spend time with family.
            </p>
            <button
              type="button"
              className="btn btn-dark"
              onClick={() => onRequestParentUnlock(() => adjustTime(-30), `Add 30 minutes for ${activeChild?.name}`)}
            >
              <Lock size={14} aria-hidden="true" /> Parent unlock (+30 min)
            </button>
            <span className="text-xs muted">Default PIN: 1234</span>
          </div>
        </div>
      ) : (
        <>
          <div>
            <div className="seg-tabs" role="tablist" aria-label="Child space sections">
              {[
                ['browser', 'Safe browser', Globe],
                ['videos', 'Video hub', PlayCircle],
                ['explore', 'Learn & explore', BookOpen],
              ].map(([id, label, Icon]) => (
                <button
                  key={id}
                  type="button"
                  role="tab"
                  aria-selected={tab === id}
                  className="seg-tab"
                  onClick={() => setTab(id)}
                >
                  <Icon size={15} aria-hidden="true" /> {label}
                </button>
              ))}
            </div>
          </div>

          {tab === 'browser' && (
            <div className="stack">
              <div className="choice-list">
                {BOOKMARKS.map(([b, hint]) => (
                  <button
                    key={b}
                    type="button"
                    className="choice"
                    aria-pressed={browserRes?.domain === b}
                    onClick={() => navigateTo(b)}
                  >
                    {b} <span style={{ opacity: 0.65 }}>({hint})</span>
                  </button>
                ))}
              </div>

              <div className="browser">
                <form
                  className="browser-bar"
                  onSubmit={(e) => {
                    e.preventDefault();
                    navigateTo();
                  }}
                >
                  <label htmlFor="safe-url" className="sr-only">Website address or search</label>
                  <Lock size={15} color="var(--brand)" aria-hidden="true" />
                  <input
                    id="safe-url"
                    className="browser-input"
                    dir="auto"
                    value={address}
                    onChange={(e) => setAddress(e.target.value)}
                    placeholder="Enter a website or search phrase"
                  />
                  <button type="submit" className="btn btn-primary btn-sm" disabled={browsing}>
                    {browsing ? <Loader2 size={14} className="spin" aria-hidden="true" /> : <Search size={14} aria-hidden="true" />}
                    Go
                  </button>
                </form>

                <div className="browser-body">
                  {browserErr && <div className="callout callout-error" role="alert">{browserErr}</div>}

                  {browsing ? (
                    <div className="center-state" style={{ padding: '48px 0' }}>
                      <Loader2 size={24} className="spin" color="var(--brand)" aria-hidden="true" />
                      <span className="text-sm muted">Checking address and page content before display…</span>
                    </div>
                  ) : !browserRes ? (
                    <div className="center-state" style={{ maxWidth: 440, padding: '24px 0' }}>
                      <div className="shield-badge"><ShieldCheck size={26} aria-hidden="true" /></div>
                      <h2 className="card-title" style={{ fontSize: 18 }}>Ready to explore safely</h2>
                      <p className="text-sm muted">
                        Simulated in-app browser with DNS and page-text checks. Pick a bookmark above or type a domain to test.
                      </p>
                      <button type="button" className="btn btn-secondary btn-sm" onClick={() => navigateTo('khanacademy.org')}>
                        Open khanacademy.org
                      </button>
                    </div>
                  ) : browserRes.verdict === 'BLOCK' ? (
                    <div className="center-state">
                      <div className="shield-badge"><ShieldAlert size={26} aria-hidden="true" /></div>
                      <h2 className="card-title" style={{ fontSize: 20 }}>Let’s skip this page and try something better</h2>
                      <p className="text-sm muted" style={{ maxWidth: 520 }}>{browserRes.reasoning}</p>
                      <div className="row">
                        <VerdictTag verdict="BLOCK" />
                        <span className="status status-neutral">{browserRes.latency_ms} ms</span>
                      </div>
                      {browserRes.alternatives?.length > 0 && (
                        <div className="stack-sm" style={{ width: '100%', marginTop: 12, textAlign: 'left' }}>
                          <span className="text-xs muted" style={{ textAlign: 'center', fontWeight: 600 }}>
                            Recommended alternatives for ages {activeChild?.age_tier}
                          </span>
                          <div className="grid-3">
                            {browserRes.alternatives.map((alt) => (
                              <a key={alt.id} href={alt.url} target="_blank" rel="noopener noreferrer" className="alt-card">
                                <span className="status status-allow" style={{ alignSelf: 'flex-start' }}>{alt.category}</span>
                                <strong dir="auto">{alt.title}</strong>
                                <span className="text-xs muted">{alt.subtitle}</span>
                              </a>
                            ))}
                          </div>
                        </div>
                      )}
                    </div>
                  ) : (
                    <div className="stack">
                      <div className="between">
                        <div className="row">
                          <VerdictTag verdict={browserRes.verdict} />
                          <span className="status status-neutral">{browserRes.latency_ms} ms</span>
                        </div>
                        {browserRes.external_url && (
                          <a href={browserRes.external_url} target="_blank" rel="noopener noreferrer" className="text-link">
                            Open real site
                          </a>
                        )}
                      </div>

                      {browserRes.verdict === 'WARN' && (
                        <div className="callout callout-warn">
                          <p className="text-sm body-text">{browserRes.reasoning}</p>
                        </div>
                      )}

                      {browserRes.page ? (
                        <div className="grid-split">
                          <div className="stack-sm">
                            <h2 className="card-title" style={{ fontSize: 19 }} dir="auto">{browserRes.page.title}</h2>
                            <p className="text-sm body-text">{browserRes.page.text}</p>
                            {browserRes.page.highlights?.length > 0 && (
                              <div className="stack-xs" style={{ marginTop: 8 }}>
                                {browserRes.page.highlights.map((h, i) => (
                                  <div key={i} className="activity-row text-sm">{h}</div>
                                ))}
                              </div>
                            )}
                          </div>
                          <div style={{ borderRadius: 12, overflow: 'hidden' }}>
                            <Cover kind={browserRes.page.image_kind} title={browserRes.domain} />
                          </div>
                        </div>
                      ) : (
                        <p className="text-sm muted">{browserRes.reasoning}</p>
                      )}
                    </div>
                  )}
                </div>
              </div>
            </div>
          )}

          {tab === 'videos' && (
            <div className="card stack-md">
              <form
                className="quick-form"
                onSubmit={(e) => {
                  e.preventDefault();
                  openVideo();
                }}
              >
                <label htmlFor="child-video-url" className="sr-only">YouTube link</label>
                <input
                  id="child-video-url"
                  className="input"
                  value={videoUrl}
                  onChange={(e) => setVideoUrl(e.target.value)}
                  placeholder="Paste a YouTube link to check before watching"
                />
                <button type="submit" className="btn btn-primary" disabled={!videoUrl.trim()}>
                  Check and watch
                </button>
              </form>

              <div className="grid-3">
                {demoVideos.map((dv) => (
                  <button key={dv.id} type="button" className="video-card" onClick={() => openVideo(dv.id)}>
                    <Cover kind={dv.thumbnail_kind} title={dv.channel} meta={`${dv.language.toUpperCase()} ${dv.duration}`} />
                    <div className="video-card-body">
                      <div className="video-title" dir="auto">{dv.title}</div>
                      <div className="video-meta" dir="auto">{dv.channel}</div>
                    </div>
                  </button>
                ))}
              </div>
            </div>
          )}

          {tab === 'explore' && (
            <div className="grid-2">
              {safeAlternatives.map((alt) => (
                <a key={alt.id} href={alt.url} target="_blank" rel="noopener noreferrer" className="alt-card">
                  <div className="between">
                    <span className="status status-allow">{alt.category} ({alt.language.toUpperCase()})</span>
                    <ExternalLink size={13} color="var(--brand)" aria-hidden="true" />
                  </div>
                  <strong style={{ fontSize: 15 }} dir="auto">{alt.title}</strong>
                  <span className="text-sm muted">{alt.subtitle}</span>
                  <span className="text-xs" style={{ color: 'var(--brand)', fontWeight: 600, marginTop: 4 }}>
                    Ages {alt.min_age}–{alt.max_age}, {alt.duration_label}
                  </span>
                </a>
              ))}
            </div>
          )}
        </>
      )}

      {videoModal && (
        <div className="backdrop" role="presentation" onClick={() => setVideoModal(null)}>
          <div
            className="dialog stack"
            role="dialog"
            aria-modal="true"
            aria-label="Video check result"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="between">
              <strong className="card-title" style={{ fontSize: 15 }}>Video check</strong>
              <button type="button" className="btn btn-quiet btn-icon" aria-label="Close" onClick={() => setVideoModal(null)}>
                <X size={16} />
              </button>
            </div>

            {videoModal.loading ? (
              <div style={{ padding: '40px 0', textAlign: 'center' }} className="muted text-sm">
                <Loader2 size={22} className="spin" aria-hidden="true" />
                <div style={{ marginTop: 8 }}>Checking video before playback…</div>
              </div>
            ) : videoModal.verdict === 'ALLOW' ? (
              <div className="stack-sm">
                <div className="media-frame">
                  {!videoModal.video?.is_demo ? (
                    <iframe
                      src={`https://www.youtube-nocookie.com/embed/${videoModal.video.video_id}`}
                      title={videoModal.video.title}
                      allowFullScreen
                    />
                  ) : (
                    <>
                      <Cover kind={videoModal.video.thumbnail_kind} title={videoModal.video.title} />
                      <div className="media-overlay" style={{ background: 'rgba(8, 24, 46, 0.36)' }}>
                        <div className="media-overlay-icon"><Play size={22} aria-hidden="true" /></div>
                        <strong className="text-sm">Sample player unlocked</strong>
                      </div>
                    </>
                  )}
                </div>
                <div className="between">
                  <strong className="text-sm" dir="auto">{videoModal.video?.title}</strong>
                  <VerdictTag verdict="ALLOW" />
                </div>
                <p className="text-xs muted">{videoModal.reasoning}</p>
              </div>
            ) : (
              <div className="stack">
                <div className={`callout ${videoModal.verdict === 'BLOCK' ? 'callout-block' : 'callout-warn'}`}>
                  <div className="stack-xs">
                    <h3 className="callout-title">
                      {videoModal.verdict === 'BLOCK' ? <Ban size={18} aria-hidden="true" /> : <AlertTriangle size={18} aria-hidden="true" />}
                      {videoModal.verdict === 'BLOCK' ? 'This video is blocked' : 'Ask a parent first'}
                    </h3>
                    <p className="text-sm body-text">{videoModal.reasoning}</p>
                  </div>
                </div>
                {videoModal.alternatives?.length > 0 && (
                  <div className="stack-xs">
                    <span className="text-xs muted" style={{ fontWeight: 600 }}>Try instead</span>
                    {videoModal.alternatives.map((alt) => (
                      <a key={alt.id} href={alt.url} target="_blank" rel="noopener noreferrer" className="activity-row text-sm">
                        <strong dir="auto">{alt.title}</strong>
                        <span className="text-xs muted">{alt.category}</span>
                      </a>
                    ))}
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
