const API_BASE = (import.meta.env.VITE_API_BASE || '').replace(/\/$/, '');

async function request(path, options = {}) {
  const res = await fetch(`${API_BASE}${path}`, options);
  const contentType = res.headers.get('content-type') || '';
  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    if (contentType.includes('application/json')) {
      const err = await res.json().catch(() => ({}));
      message = err.detail || err.message || message;
    }
    throw new Error(message);
  }
  if (contentType.includes('application/json')) {
    return res.json();
  }
  return res.text();
}

export const api = {
  bootstrap: () => request('/api/bootstrap'),
  stats: () => request('/api/stats'),
  scanText: (payload) =>
    request('/api/scan/text', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  scanDomain: (payload) =>
    request('/api/scan/domain', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  scanVideo: (payload) =>
    request('/api/scan/video', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  scanAudioText: (payload) =>
    request('/api/scan/audio-text', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  scanImageDemo: (payload) =>
    request('/api/scan/image-demo', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  scanImageFile: (file, childId, bypassCache = false) => {
    const fd = new FormData();
    fd.append('file', file);
    if (childId) fd.append('child_id', childId);
    fd.append('bypass_cache', String(bypassCache));
    return request('/api/scan/image', { method: 'POST', body: fd });
  },
  scanAudioFile: (file, childId) => {
    const fd = new FormData();
    fd.append('file', file);
    if (childId) fd.append('child_id', childId);
    return request('/api/scan/audio-file', { method: 'POST', body: fd });
  },
  listChildren: () => request('/api/children'),
  createChild: (payload) =>
    request('/api/children', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  updateChild: (id, payload) =>
    request(`/api/children/${encodeURIComponent(id)}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  adjustScreenTime: (id, delta_minutes) =>
    request(`/api/children/${encodeURIComponent(id)}/screen-time`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ delta_minutes }),
    }),
  listLogs: (params = {}) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v) qs.set(k, v);
    });
    const suffix = qs.toString() ? `?${qs.toString()}` : '';
    return request(`/api/logs${suffix}`);
  },
  sendFeedback: (logId, action, note = '') =>
    request(`/api/logs/${logId}/feedback`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ action, note }),
    }),
  listDomains: () => request('/api/domains'),
  addDomain: (payload) =>
    request('/api/domains', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  deleteDomain: (id) =>
    request(`/api/domains/${id}`, { method: 'DELETE' }),
  verifyPin: (pin) =>
    request('/api/auth/verify-pin', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ pin }),
    }),
  updateAI: (payload) =>
    request('/api/settings/ai', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  clearCache: () => request('/api/cache/clear', { method: 'POST' }),
  exportCsvUrl: () => `${API_BASE}/api/reports/export.csv`,
};
