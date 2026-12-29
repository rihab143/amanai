import React from 'react';

const THEMES = {
  safe_science: {
    bg: 'linear-gradient(135deg, #0b2942 0%, #0f5c5c 100%)',
    tag: 'Science',
    label: 'Optics & Discovery',
    motif: 'orbits',
  },
  safe_geometric: {
    bg: 'linear-gradient(135deg, #0f3a43 0%, #16655c 100%)',
    tag: 'Heritage',
    label: 'Ethics & Character',
    motif: 'star',
  },
  safe_coding: {
    bg: 'linear-gradient(135deg, #102a43 0%, #1e4e79 100%)',
    tag: 'Coding',
    label: 'Creative Programming',
    motif: 'grid',
  },
  history_map: {
    bg: 'linear-gradient(135deg, #152238 0%, #2b3f5c 100%)',
    tag: 'History',
    label: 'World History',
    motif: 'arc',
  },
  alert_red: {
    bg: 'linear-gradient(135deg, #5c1414 0%, #8f1d1d 100%)',
    tag: 'Sample',
    label: 'High-risk test card',
    motif: 'slash',
  },
  alert_amber: {
    bg: 'linear-gradient(135deg, #592e0a 0%, #8a4b12 100%)',
    tag: 'Sample',
    label: 'Caution test card',
    motif: 'slash',
  },
  alert_purple: {
    bg: 'linear-gradient(135deg, #27272a 0%, #3f3f46 100%)',
    tag: 'Sample',
    label: 'Policy test card',
    motif: 'slash',
  },
};

function Motif({ type }) {
  return (
    <svg className="cover-art" viewBox="0 0 320 180" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
      {type === 'orbits' && (
        <g fill="none" stroke="rgba(255,255,255,0.16)" strokeWidth="1.2">
          <circle cx="220" cy="84" r="24" />
          <circle cx="220" cy="84" r="52" />
          <circle cx="220" cy="84" r="84" strokeDasharray="3 5" />
          <circle cx="176" cy="56" r="4" fill="rgba(255,255,255,0.28)" stroke="none" />
        </g>
      )}
      {type === 'star' && (
        <g fill="none" stroke="rgba(255,255,255,0.16)" strokeWidth="1.2" transform="translate(225 84)">
          <rect x="-32" y="-32" width="64" height="64" />
          <rect x="-32" y="-32" width="64" height="64" transform="rotate(45)" />
          <circle cx="0" cy="0" r="14" />
        </g>
      )}
      {type === 'grid' && (
        <g fill="none" stroke="rgba(255,255,255,0.12)" strokeWidth="1">
          <path d="M160 0V180M200 0V180M240 0V180M280 0V180M120 45H320M120 90H320M120 135H320" />
        </g>
      )}
      {type === 'arc' && (
        <g fill="none" stroke="rgba(255,255,255,0.16)" strokeWidth="1.2">
          <path d="M100 165 Q 205 110 300 20" strokeDasharray="4 4" />
          <circle cx="218" cy="88" r="32" />
          <circle cx="218" cy="88" r="4" fill="rgba(255,255,255,0.3)" stroke="none" />
        </g>
      )}
      {type === 'slash' && (
        <g fill="none" stroke="rgba(255,255,255,0.12)" strokeWidth="1.2">
          <circle cx="235" cy="86" r="38" />
          <line x1="208" y1="59" x2="262" y2="113" />
        </g>
      )}
    </svg>
  );
}

export function Cover({ kind = 'safe_science', title, meta, className = '' }) {
  const t = THEMES[kind] || THEMES.safe_science;
  return (
    <div className={`cover ${className}`} style={{ background: t.bg }} aria-hidden="true">
      <Motif type={t.motif} />
      <div className="cover-top">
        <span>{t.tag}</span>
        {meta && <span>{meta}</span>}
      </div>
      <div className="cover-bottom">
        <div className="cover-title">{title || t.label}</div>
      </div>
    </div>
  );
}
