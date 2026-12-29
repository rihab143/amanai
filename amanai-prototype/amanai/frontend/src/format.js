export function formatEngine(mode = '') {
  if (!mode) return 'Local';
  if (mode === 'local_hybrid_v1') return 'Local text model';
  if (mode === 'local_vision_heuristic_v1') return 'Color heuristic';
  if (mode === 'local_multimodal_fusion_v1') return 'Local fusion';
  if (mode === 'dns_rules_v1') return 'DNS rules';
  if (mode === 'parent_override') return 'Parent override';
  if (mode.startsWith('groq:')) return 'Groq';
  if (mode.startsWith('cloudflare:')) return 'Cloudflare';
  return mode;
}

export function formatTier(tier = '') {
  if (!tier) return '';
  return tier.replace(/^Tier \d+\s*·\s*/, '');
}

export function formatCategory(categories, id) {
  if (!id || id === 'safe' || id === 'safe_educational') return 'Safe';
  const match = categories.find((c) => c.id === id);
  return match ? match.label : id;
}

export function formatModality(mod = '') {
  const map = {
    text: 'Text',
    image: 'Image',
    video: 'Video',
    audio: 'Audio',
    domain: 'Domain',
    url: 'Web page',
  };
  return map[mod] || mod;
}
