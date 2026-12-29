import React, { useEffect, useState } from 'react';
import { FileText, Image, Video, Mic, Upload, Loader2, Eye, EyeOff, Play, Ban, AlertTriangle, ScanSearch } from 'lucide-react';
import { api } from '../api.js';
import { Cover } from './Cover.jsx';
import { VerdictPanel, VerdictTag } from './VerdictPanel.jsx';

const IMAGE_SAMPLES = [
  { kind: 'safe_science', label: 'solar_system.png', name: 'Science diagram' },
  { kind: 'safe_geometric', label: 'geometry.png', name: 'Geometric pattern' },
  { kind: 'history_map', label: 'history_map.png', name: 'History map' },
  { kind: 'alert_red', label: 'high_risk_sample.png', name: 'High-risk test card' },
];

export function ScannerView({
  activeChild,
  categories,
  textSamples,
  audioSamples,
  demoVideos,
  aiConfig,
  initialIntent,
  onClearIntent,
  onDataChanged,
  onNotify,
}) {
  const [tab, setTab] = useState('text');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [bypassCache, setBypassCache] = useState(false);
  const [result, setResult] = useState(null);

  const [textInput, setTextInput] = useState(textSamples?.[0]?.text || '');

  const [imagePreviewUrl, setImagePreviewUrl] = useState(null);
  const [imageSampleKind, setImageSampleKind] = useState(null);
  const [selectedFile, setSelectedFile] = useState(null);
  const [parentPeek, setParentPeek] = useState(false);

  const [videoInput, setVideoInput] = useState('DemoOptics01');
  const [extraTranscript, setExtraTranscript] = useState('');

  const [audioTranscript, setAudioTranscript] = useState(audioSamples?.[0]?.transcript || '');
  const [audioLabel, setAudioLabel] = useState(audioSamples?.[0]?.label || 'Audio clip');

  useEffect(() => {
    if (!initialIntent) return;
    if (initialIntent.tab === 'text' && typeof initialIntent.payload === 'number') {
      const sample = textSamples[initialIntent.payload];
      if (sample) {
        setTab('text');
        setTextInput(sample.text);
        setResult(null);
        runTextScan(sample.text);
      }
    } else if (initialIntent.tab === 'video' && initialIntent.payload) {
      setTab('video');
      setVideoInput(initialIntent.payload);
      setExtraTranscript('');
      setResult(null);
      runVideoScan(initialIntent.payload, '');
    }
    onClearIntent?.();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [initialIntent]);

  async function run(fn) {
    setLoading(true);
    setError('');
    try {
      const res = await fn();
      setResult(res);
      onDataChanged?.();
      return res;
    } catch (err) {
      setError(err.message);
      return null;
    } finally {
      setLoading(false);
    }
  }

  function runTextScan(override) {
    const val = (override ?? textInput).trim();
    if (!val) return;
    run(() => api.scanText({ text: val, child_id: activeChild?.id, source_surface: 'scanner', bypass_cache: bypassCache }));
  }

  function runImageFileScan(file) {
    if (!file) return;
    setSelectedFile(file);
    setImageSampleKind(null);
    setParentPeek(false);
    setImagePreviewUrl(URL.createObjectURL(file));
    setResult(null);
    run(() => api.scanImageFile(file, activeChild?.id, bypassCache));
  }

  function runImageDemoScan(sample) {
    setSelectedFile(null);
    setImagePreviewUrl(null);
    setImageSampleKind(sample.kind);
    setParentPeek(false);
    setResult(null);
    run(() => api.scanImageDemo({ kind: sample.kind, label: sample.label, child_id: activeChild?.id, bypass_cache: bypassCache }));
  }

  function runVideoScan(overrideUrl, overrideTranscript) {
    const target = (overrideUrl ?? videoInput).trim();
    const tr = (overrideTranscript ?? extraTranscript).trim();
    if (!target) return;
    run(() => api.scanVideo({ url_or_id: target, extra_transcript: tr || null, child_id: activeChild?.id, source_surface: 'scanner', bypass_cache: bypassCache }));
  }

  function runAudioTextScan() {
    const tr = audioTranscript.trim();
    if (!tr) return;
    run(() => api.scanAudioText({ transcript: tr, label: audioLabel, child_id: activeChild?.id, source_surface: 'scanner', bypass_cache: bypassCache }));
  }

  async function runAudioFileScan(file) {
    if (!file) return;
    const res = await run(() => api.scanAudioFile(file, activeChild?.id));
    if (res) {
      setAudioTranscript(res.transcript || '');
      setAudioLabel(file.name);
      onNotify?.('Audio transcribed and checked.');
    }
  }

  async function handleFeedback(logId, action) {
    try {
      const r = await api.sendFeedback(logId, action, 'Updated from scanner');
      setResult((prev) => (prev ? { ...prev, verdict: r.new_verdict, human_override: true } : prev));
      onDataChanged?.();
      onNotify?.(action === 'OVERRIDDEN_ALLOW' ? 'Saved override: Allowed.' : 'Saved override: Blocked.');
    } catch (err) {
      setError(err.message);
    }
  }

  function switchTab(next) {
    setTab(next);
    setResult(null);
    setError('');
  }

  const isBlurred = loading || (result?.modality === 'image' && result.verdict !== 'ALLOW' && !parentPeek);

  return (
    <div className="page">
      <div className="card stack-md">
        <div className="between">
          <div>
            <h1 className="card-title" style={{ fontSize: 18 }}>Multimodal content scanner</h1>
            <p className="card-sub">
              Evaluating for <strong>{activeChild?.name}</strong> (age {activeChild?.age}, {activeChild?.age_tier} yrs, {activeChild?.strictness}).
              Check the same input twice to verify cache reuse.
            </p>
          </div>
          <label className="check-row">
            <input type="checkbox" checked={bypassCache} onChange={(e) => setBypassCache(e.target.checked)} />
            Bypass cache
          </label>
        </div>

        <div>
          <div className="seg-tabs" role="tablist" aria-label="Content type">
            {[
              ['text', 'Text', FileText],
              ['image', 'Image', Image],
              ['video', 'Video', Video],
              ['audio', 'Audio', Mic],
            ].map(([id, label, Icon]) => (
              <button
                key={id}
                type="button"
                role="tab"
                aria-selected={tab === id}
                className="seg-tab"
                onClick={() => switchTab(id)}
              >
                <Icon size={15} aria-hidden="true" /> {label}
              </button>
            ))}
          </div>
        </div>

        {error && <div className="callout callout-error" role="alert">{error}</div>}

        {tab === 'text' && (
          <div className="stack">
            <div className="stack-xs">
              <span className="text-xs muted">Samples (Arabic, English, French)</span>
              <div className="choice-list">
                {textSamples.map((s, idx) => (
                  <button
                    key={idx}
                    type="button"
                    className="choice"
                    aria-pressed={textInput === s.text}
                    onClick={() => {
                      setTextInput(s.text);
                      setResult(null);
                    }}
                  >
                    {s.label}
                  </button>
                ))}
              </div>
            </div>

            <div className="field">
              <label htmlFor="scan-text-input">Text, comment, or search query</label>
              <textarea
                id="scan-text-input"
                className="textarea"
                dir="auto"
                value={textInput}
                onChange={(e) => setTextInput(e.target.value)}
              />
            </div>

            <div className="between">
              <span className="text-xs muted">
                Active engine: <strong>{aiConfig?.active_provider === 'local' ? 'Local TF-IDF baseline + lexicon rules' : aiConfig?.active_provider}</strong>
              </span>
              <button type="button" className="btn btn-primary" disabled={loading || !textInput.trim()} onClick={() => runTextScan()}>
                {loading ? <Loader2 size={15} className="spin" aria-hidden="true" /> : <ScanSearch size={15} aria-hidden="true" />}
                {result?.modality === 'text' ? 'Check again' : 'Check text'}
              </button>
            </div>
          </div>
        )}

        {tab === 'image' && (
          <div className="grid-split">
            <div className="stack">
              <label
                htmlFor="img-upload"
                className="upload-box"
                onDragOver={(e) => e.preventDefault()}
                onDrop={(e) => {
                  e.preventDefault();
                  runImageFileScan(e.dataTransfer.files?.[0]);
                }}
              >
                <Upload size={24} color="var(--brand)" aria-hidden="true" />
                <strong className="text-sm">Choose or drop an image</strong>
                <span className="text-xs muted">PNG, JPG, or WEBP up to 5 MB</span>
                <input
                  id="img-upload"
                  type="file"
                  accept="image/png,image/jpeg,image/webp"
                  className="sr-only"
                  onChange={(e) => runImageFileScan(e.target.files?.[0])}
                />
              </label>

              <div className="stack-xs">
                <span className="text-xs muted">Sample test cards</span>
                <div className="choice-list">
                  {IMAGE_SAMPLES.map((s) => (
                    <button
                      key={s.kind}
                      type="button"
                      className="choice"
                      aria-pressed={imageSampleKind === s.kind}
                      onClick={() => runImageDemoScan(s)}
                    >
                      {s.name}
                    </button>
                  ))}
                </div>
              </div>

              <p className="text-xs muted">
                Image mode uses a local color/hash heuristic (not a trained vision model). Uploaded files are hashed and discarded immediately.
              </p>
            </div>

            <div className="stack-sm">
              <div className="between">
                <span className="text-xs muted" style={{ fontWeight: 600 }}>Pre-exposure preview</span>
                {result?.modality === 'image' && result.verdict !== 'ALLOW' && (
                  <button type="button" className="btn btn-quiet btn-sm" onClick={() => setParentPeek((p) => !p)}>
                    {parentPeek ? <EyeOff size={14} aria-hidden="true" /> : <Eye size={14} aria-hidden="true" />}
                    {parentPeek ? 'Hide' : 'Parent peek'}
                  </button>
                )}
              </div>
              <div className="media-frame">
                {imagePreviewUrl ? (
                  <img src={imagePreviewUrl} alt="Uploaded preview" className={isBlurred ? 'blurred' : ''} />
                ) : imageSampleKind ? (
                  <Cover kind={imageSampleKind} className={isBlurred ? 'blurred' : ''} />
                ) : (
                  <span className="text-sm" style={{ color: '#cbd5e1' }}>No image selected</span>
                )}
                {loading && (
                  <div className="media-overlay">
                    <Loader2 size={24} className="spin" aria-hidden="true" />
                    <span className="text-sm">Checking before display</span>
                  </div>
                )}
                {!loading && result?.modality === 'image' && result.verdict !== 'ALLOW' && !parentPeek && (
                  <div className="media-overlay">
                    <div className="media-overlay-icon"><Ban size={22} aria-hidden="true" /></div>
                    <strong className="text-sm">Held blurred</strong>
                  </div>
                )}
              </div>
              {result?.metrics && (
                <div className="meta-line" style={{ marginTop: 4 }}>
                  <span className="meta-chip">Size: {result.dimensions}</span>
                  <span className="meta-chip">Crimson: {Math.round(result.metrics.crimson_ratio * 100)}%</span>
                  <span className="meta-chip">Skin band: {Math.round(result.metrics.skin_tone_ratio * 100)}%</span>
                  <span className="meta-chip">Edges: {result.metrics.edge_energy}</span>
                </div>
              )}
              {selectedFile && !loading && (
                <div>
                  <button type="button" className="text-link" onClick={() => runImageFileScan(selectedFile)}>
                    Check same file again
                  </button>
                </div>
              )}
            </div>
          </div>
        )}

        {tab === 'video' && (
          <div className="stack-md">
            <form
              className="grid-2"
              onSubmit={(e) => {
                e.preventDefault();
                runVideoScan();
              }}
            >
              <div className="field">
                <label htmlFor="video-url">YouTube URL or sample ID</label>
                <div className="row" style={{ flexWrap: 'nowrap' }}>
                  <input
                    id="video-url"
                    className="input"
                    value={videoInput}
                    onChange={(e) => setVideoInput(e.target.value)}
                    placeholder="https://www.youtube.com/watch?v=..."
                  />
                  <button type="submit" className="btn btn-primary" disabled={loading || !videoInput.trim()}>
                    {loading ? <Loader2 size={15} className="spin" aria-hidden="true" /> : <ScanSearch size={15} aria-hidden="true" />}
                    Check video
                  </button>
                </div>
              </div>
              <div className="field">
                <label htmlFor="video-tr">Optional transcript</label>
                <input
                  id="video-tr"
                  className="input"
                  dir="auto"
                  value={extraTranscript}
                  onChange={(e) => setExtraTranscript(e.target.value)}
                  placeholder="Paste text if captions are unavailable"
                />
              </div>
            </form>

            <div className="stack-sm">
              <span className="text-xs muted">Built-in sample videos (work offline)</span>
              <div className="grid-3">
                {demoVideos.map((dv) => (
                  <button
                    key={dv.id}
                    type="button"
                    className="video-card"
                    onClick={() => {
                      setVideoInput(dv.id);
                      setExtraTranscript('');
                      runVideoScan(dv.id, '');
                    }}
                  >
                    <Cover kind={dv.thumbnail_kind} title={dv.channel} meta={`${dv.language.toUpperCase()} ${dv.duration}`} />
                    <div className="video-card-body">
                      <div className="video-title" dir="auto">{dv.title}</div>
                      <div className="between text-xs muted" style={{ marginTop: 2 }}>
                        <span dir="auto" className="video-meta">{dv.channel}</span>
                        <span>{dv.expected_hint}</span>
                      </div>
                    </div>
                  </button>
                ))}
              </div>
            </div>
          </div>
        )}

        {tab === 'audio' && (
          <div className="stack">
            <div className="stack-xs">
              <span className="text-xs muted">Sample transcripts</span>
              <div className="choice-list">
                {audioSamples.map((s, idx) => (
                  <button
                    key={idx}
                    type="button"
                    className="choice"
                    aria-pressed={audioLabel === s.label}
                    onClick={() => {
                      setAudioTranscript(s.transcript);
                      setAudioLabel(s.label);
                      setResult(null);
                    }}
                  >
                    {s.label} ({s.duration})
                  </button>
                ))}
              </div>
            </div>

            <div className="field">
              <label htmlFor="audio-text">Spoken transcript</label>
              <textarea
                id="audio-text"
                className="textarea"
                dir="auto"
                value={audioTranscript}
                onChange={(e) => setAudioTranscript(e.target.value)}
              />
            </div>

            <div className="between">
              <div className="row">
                <label htmlFor="audio-file" className="btn btn-secondary btn-sm">
                  <Upload size={14} aria-hidden="true" /> Upload audio file
                  <input
                    id="audio-file"
                    type="file"
                    accept="audio/*"
                    className="sr-only"
                    onChange={(e) => runAudioFileScan(e.target.files?.[0])}
                  />
                </label>
                <span className="text-xs muted">
                  {aiConfig?.groq_configured ? 'Groq Whisper enabled' : 'File transcription requires a Groq key in System'}
                </span>
              </div>
              <button type="button" className="btn btn-primary" disabled={loading || !audioTranscript.trim()} onClick={runAudioTextScan}>
                {loading && <Loader2 size={15} className="spin" aria-hidden="true" />}
                Check audio
              </button>
            </div>
          </div>
        )}
      </div>

      {result?.modality === 'video' && result.video && (
        <div className="card grid-split">
          <div className="stack-sm">
            <div className="media-frame">
              {result.verdict === 'ALLOW' && !result.video.is_demo ? (
                <iframe
                  src={`https://www.youtube-nocookie.com/embed/${result.video.video_id}`}
                  title={result.video.title}
                  allowFullScreen
                />
              ) : result.video.thumbnail_url ? (
                <img
                  src={result.video.thumbnail_url}
                  alt={result.video.title}
                  className={result.verdict !== 'ALLOW' ? 'blurred' : ''}
                />
              ) : (
                <Cover
                  kind={result.video.thumbnail_kind || 'safe_science'}
                  title={result.video.title}
                  className={result.verdict !== 'ALLOW' ? 'blurred' : ''}
                />
              )}
              {result.verdict === 'ALLOW' && result.video.is_demo && (
                <div className="media-overlay" style={{ background: 'rgba(8, 24, 46, 0.36)' }}>
                  <div className="media-overlay-icon"><Play size={22} aria-hidden="true" /></div>
                  <strong className="text-sm">Sample player unlocked</strong>
                </div>
              )}
              {result.verdict !== 'ALLOW' && (
                <div className="media-overlay">
                  <div className="media-overlay-icon">
                    {result.verdict === 'BLOCK' ? <Ban size={22} aria-hidden="true" /> : <AlertTriangle size={22} aria-hidden="true" />}
                  </div>
                  <strong className="text-sm">
                    {result.verdict === 'BLOCK' ? 'Playback blocked before load' : 'Requires parent review'}
                  </strong>
                </div>
              )}
            </div>
            <div className="between">
              <div style={{ minWidth: 0 }}>
                <div className="video-title" dir="auto">{result.video.title}</div>
                <div className="video-meta" dir="auto">{result.video.channel}</div>
              </div>
              <VerdictTag verdict={result.verdict} />
            </div>
          </div>

          <div className="stack-sm">
            <h4 className="card-title" style={{ fontSize: 14.5 }}>Multimodal fusion breakdown</h4>
            {result.modalities_breakdown ? (
              <div className="stack-sm">
                {[
                  ['Title & channel', result.modalities_breakdown.title_channel],
                  ['Transcript / audio', result.modalities_breakdown.transcript_audio],
                  ['Thumbnail heuristic', result.modalities_breakdown.thumbnail_vision],
                ].map(([name, info]) => (
                  <div key={name} className="activity-row">
                    <div>
                      <div className="text-sm" style={{ fontWeight: 600 }}>{name}</div>
                      <div className="text-xs muted">Weight {info.weight}</div>
                    </div>
                    <strong className="mono">
                      {info.peak_score !== null && info.peak_score !== undefined
                        ? `${Math.round(info.peak_score * 100)}%`
                        : 'n/a'}
                    </strong>
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-xs muted">Returned from video ID cache. Enable Bypass cache to see individual weights.</p>
            )}
            {result.video.transcript_preview && (
              <div className="card-soft text-xs muted" style={{ marginTop: 4 }}>
                <div style={{ fontWeight: 600, color: 'var(--ink-body)', marginBottom: 4 }}>Transcript excerpt</div>
                <p dir="auto" className="rtl-left">{result.video.transcript_preview}</p>
              </div>
            )}
          </div>
        </div>
      )}

      {result && (
        <VerdictPanel
          result={result}
          categories={categories}
          activeTier={activeChild?.age_tier}
          onFeedback={handleFeedback}
        />
      )}
    </div>
  );
}
