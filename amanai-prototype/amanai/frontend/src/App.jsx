import React, { useEffect, useState } from 'react';
import { LayoutGrid, ScanSearch, Compass, SlidersHorizontal, Layers, X, Loader2 } from 'lucide-react';
import { api } from './api.js';
import { OverviewView } from './components/OverviewView.jsx';
import { ScannerView } from './components/ScannerView.jsx';
import { ChildModeView } from './components/ChildModeView.jsx';
import { ParentDashboardView } from './components/ParentDashboardView.jsx';
import { ArchitectureView } from './components/ArchitectureView.jsx';

const ROUTES = [
  { path: '/', label: 'Overview', short: 'Home', icon: LayoutGrid },
  { path: '/scanner', label: 'Scanner', short: 'Scanner', icon: ScanSearch },
  { path: '/child', label: 'Child space', short: 'Child', icon: Compass },
  { path: '/parent', label: 'Parent dashboard', short: 'Parent', icon: SlidersHorizontal },
  { path: '/system', label: 'System & rubric', short: 'System', icon: Layers },
];

function normalizePath(p) {
  return ROUTES.some((r) => r.path === p) ? p : '/';
}

function ShieldMark({ size = 18 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path d="M12 2L4 5.5V11c0 5.5 3.6 10.2 8 11 4.4-.8 8-5.5 8-11V5.5L12 2z" fill="currentColor" opacity="0.22" />
      <path d="M12 2L4 5.5V11c0 5.5 3.6 10.2 8 11 4.4-.8 8-5.5 8-11V5.5L12 2z" stroke="currentColor" strokeWidth="1.9" strokeLinejoin="round" />
      <path d="M9 12l2 2 4-4" stroke="currentColor" strokeWidth="2.1" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

export default function App() {
  const [data, setData] = useState(null);
  const [recentLogs, setRecentLogs] = useState([]);
  const [error, setError] = useState('');
  const [path, setPath] = useState(() => normalizePath(window.location.pathname));
  const [activeChildId, setActiveChildId] = useState('child-youssef');
  const [scannerIntent, setScannerIntent] = useState(null);
  const [toast, setToast] = useState('');

  const [pinModal, setPinModal] = useState(null);
  const [pinValue, setPinValue] = useState('');
  const [pinErr, setPinErr] = useState('');

  async function loadAll() {
    try {
      const [boot, logs] = await Promise.all([api.bootstrap(), api.listLogs({ limit: 10 })]);
      setData(boot);
      setRecentLogs(logs);
      if (boot.profiles?.length && !boot.profiles.some((p) => p.id === activeChildId)) {
        setActiveChildId(boot.profiles[0].id);
      }
      setError('');
    } catch (err) {
      setError(err.message);
    }
  }

  useEffect(() => {
    loadAll();
    function onPop() {
      setPath(normalizePath(window.location.pathname));
    }
    window.addEventListener('popstate', onPop);
    return () => window.removeEventListener('popstate', onPop);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (!pinModal) return;
    function onKey(e) {
      if (e.key === 'Escape') setPinModal(null);
    }
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [pinModal]);

  function navigate(next) {
    const target = normalizePath(next);
    if (target !== path) {
      window.history.pushState({}, '', target);
      setPath(target);
      window.scrollTo({ top: 0 });
    }
  }

  function notify(msg) {
    setToast(msg);
    setTimeout(() => setToast((cur) => (cur === msg ? '' : cur)), 3200);
  }

  function handleQuickDemo(tab, payload) {
    setScannerIntent({ tab, payload, ts: Date.now() });
    navigate('/scanner');
  }

  function requestParentUnlock(onSuccess, label = 'Enter parent PIN') {
    setPinValue('');
    setPinErr('');
    setPinModal({ onSuccess, label });
  }

  async function submitPin(e) {
    e.preventDefault();
    try {
      const res = await api.verifyPin(pinValue);
      if (res.valid) {
        const cb = pinModal?.onSuccess;
        setPinModal(null);
        cb?.();
      } else {
        setPinErr('Incorrect PIN (default is 1234).');
      }
    } catch (err) {
      setPinErr(err.message);
    }
  }

  if (error && !data) {
    return (
      <div style={{ minHeight: '100vh', display: 'grid', placeItems: 'center', padding: 24 }}>
        <div className="card stack" style={{ maxWidth: 400 }}>
          <h1 className="card-title">Could not reach AMANAI server</h1>
          <p className="text-sm muted">{error}</p>
          <button type="button" className="btn btn-primary btn-sm" onClick={loadAll}>Retry</button>
        </div>
      </div>
    );
  }

  if (!data) {
    return (
      <div style={{ minHeight: '100vh', display: 'grid', placeItems: 'center' }}>
        <div className="row muted text-sm">
          <Loader2 size={18} className="spin" aria-hidden="true" /> Loading…
        </div>
      </div>
    );
  }

  const activeChild = data.profiles.find((p) => p.id === activeChildId) || data.profiles[0];
  const currentRoute = ROUTES.find((r) => r.path === path) || ROUTES[0];

  return (
    <div className="shell">
      <aside className="rail" aria-label="Primary navigation">
        <div className="rail-inner">
          <a
            href="/"
            className="brand"
            onClick={(e) => {
              if (e.metaKey || e.ctrlKey || e.shiftKey) return;
              e.preventDefault();
              navigate('/');
            }}
          >
            <div className="brand-mark">
              <ShieldMark size={19} />
            </div>
            <div>
              <div className="brand-title">AMANAI</div>
              <div className="brand-sub"><span lang="ar">أمان</span> — Smart Child Safety</div>
            </div>
          </a>

          <div className="rail-label">Workspace</div>
          <nav className="rail-nav">
            {ROUTES.map((r) => {
              const Icon = r.icon;
              return (
                <a
                  key={r.path}
                  href={r.path}
                  className="rail-link"
                  aria-current={path === r.path ? 'page' : undefined}
                  onClick={(e) => {
                    if (e.metaKey || e.ctrlKey || e.shiftKey) return;
                    e.preventDefault();
                    navigate(r.path);
                  }}
                >
                  <Icon size={17} strokeWidth={1.9} aria-hidden="true" />
                  <span>{r.label}</span>
                </a>
              );
            })}
          </nav>

          <a
            href="/system"
            className="rail-card"
            onClick={(e) => {
              if (e.metaKey || e.ctrlKey || e.shiftKey) return;
              e.preventDefault();
              navigate('/system');
            }}
          >
            <div className="rail-card-title">
              <span className="rail-card-dot" aria-hidden="true" />
              {data.ai_config.active_provider === 'local' ? 'Local hybrid engine' : `Engine: ${data.ai_config.active_provider}`}
            </div>
            <div className="rail-card-sub">
              AR / EN / FR — {data.stats.cache_entries} cached
            </div>
          </a>
          <div className="rail-meta">Default parent PIN: 1234</div>
        </div>
      </aside>

      <div className="main-area">
        <header className="topbar">
          <div className="topbar-brand-mobile">
            <div className="brand-mark" style={{ width: 28, height: 28, borderRadius: 8 }}>
              <ShieldMark size={15} />
            </div>
            <span>AMANAI</span>
          </div>
          <span className="topbar-title">{currentRoute.label}</span>

          <div className="profile-pill">
            <div className="avatar" style={{ background: activeChild?.avatar_color || 'var(--brand)' }} aria-hidden="true">
              {(activeChild?.name || 'C')[0]}
            </div>
            <label htmlFor="active-child-select" className="sr-only">Active child profile</label>
            <select
              id="active-child-select"
              className="picker-select"
              value={activeChild?.id || ''}
              onChange={(e) => {
                setActiveChildId(e.target.value);
                const chosen = data.profiles.find((p) => p.id === e.target.value);
                if (chosen) notify(`Switched to ${chosen.name} (${chosen.age_tier} yrs, ${chosen.strictness}).`);
              }}
            >
              {data.profiles.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}, {p.age}y ({p.age_tier})
                </option>
              ))}
            </select>
          </div>
        </header>

        <main>
          {path === '/' && (
            <OverviewView
              stats={data.stats}
              logs={recentLogs}
              categories={data.categories}
              activeChild={activeChild}
              onNavigate={navigate}
              onQuickDemo={handleQuickDemo}
              onDataChanged={loadAll}
            />
          )}
          {path === '/scanner' && (
            <ScannerView
              activeChild={activeChild}
              categories={data.categories}
              textSamples={data.text_samples}
              audioSamples={data.audio_samples}
              demoVideos={data.demo_videos}
              aiConfig={data.ai_config}
              initialIntent={scannerIntent}
              onClearIntent={() => setScannerIntent(null)}
              onDataChanged={loadAll}
              onNotify={notify}
            />
          )}
          {path === '/child' && (
            <ChildModeView
              activeChild={activeChild}
              demoVideos={data.demo_videos}
              safeAlternatives={data.safe_alternatives}
              onDataChanged={loadAll}
              onNotify={notify}
              onRequestParentUnlock={requestParentUnlock}
            />
          )}
          {path === '/parent' && (
            <ParentDashboardView
              profiles={data.profiles}
              categories={data.categories}
              domainRules={data.domain_rules}
              stats={data.stats}
              onDataChanged={loadAll}
              onNotify={notify}
            />
          )}
          {path === '/system' && (
            <ArchitectureView
              categories={data.categories}
              aiConfig={data.ai_config}
              onDataChanged={loadAll}
              onNotify={notify}
            />
          )}
        </main>
      </div>

      <nav className="bottom-bar" aria-label="Mobile navigation">
        {ROUTES.map((r) => {
          const Icon = r.icon;
          return (
            <a
              key={r.path}
              href={r.path}
              className="bottom-link"
              aria-current={path === r.path ? 'page' : undefined}
              onClick={(e) => {
                if (e.metaKey || e.ctrlKey || e.shiftKey) return;
                e.preventDefault();
                navigate(r.path);
              }}
            >
              <Icon size={18} strokeWidth={1.9} aria-hidden="true" />
              <span>{r.short}</span>
            </a>
          );
        })}
      </nav>

      {pinModal && (
        <div className="backdrop" role="presentation" onClick={() => setPinModal(null)}>
          <form
            className="dialog dialog-sm stack"
            role="dialog"
            aria-modal="true"
            aria-label="Parent verification"
            onClick={(e) => e.stopPropagation()}
            onSubmit={submitPin}
          >
            <div className="between">
              <strong className="card-title" style={{ fontSize: 15 }}>Parent verification</strong>
              <button type="button" className="btn btn-quiet btn-icon" aria-label="Close" onClick={() => setPinModal(null)}>
                <X size={16} />
              </button>
            </div>
            <p className="text-sm muted">{pinModal.label}</p>
            <div className="field">
              <label htmlFor="pin-input">PIN</label>
              <input
                id="pin-input"
                className="input"
                type="password"
                inputMode="numeric"
                autoFocus
                value={pinValue}
                onChange={(e) => setPinValue(e.target.value)}
                placeholder="1234"
              />
            </div>
            {pinErr && <p className="text-xs" style={{ color: 'var(--block)' }} role="alert">{pinErr}</p>}
            <button type="submit" className="btn btn-dark">Unlock</button>
          </form>
        </div>
      )}

      {toast && (
        <div className="toast" role="status" aria-live="polite">
          {toast}
        </div>
      )}
    </div>
  );
}
