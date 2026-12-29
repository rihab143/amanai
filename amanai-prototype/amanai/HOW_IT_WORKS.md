# How AMANAI Works (File-by-File Guide)

A short map of the project so you can read, explain, and modify every part easily.

## Backend (`backend/app/`)

1. **`rubric.py`** — Static configuration & sample data:
   - The 8 safety categories (English + Arabic labels, default rules and thresholds for ages `6–9`, `10–12`, and `13–16`).
   - Starter domain rules (`quran.com`, `example-casino.test`, etc.).
   - Safe educational links shown when content is blocked.
   - Sample videos, simulated browser pages, and text/audio test snippets so the app works offline.

2. **`database.py`** — SQLite storage (`amanai.db`):
   - Creates 6 tables (`child_profiles`, `domain_rules`, `verdict_cache`, `scan_logs`, `safe_alternatives`, `app_settings`).
   - Seeds 3 starter child profiles (`Youssef 8`, `Lina 12`, `Adam 15`), default PIN `1234`, and 12 sample log entries.
   - Mirrors `supabase/schema.sql` so moving to PostgreSQL/Supabase later is straightforward.

3. **`classifier.py`** — The scoring engine:
   - **Normalization & language:** Cleans Arabic diacritics/letter variants (`أإآ→ا`, `ة→ه`, `ى→ي`) and detects `ar`, `fr`, `en`, or `mixed`.
   - **Text model:** Trains a lightweight `scikit-learn` TF-IDF + Logistic Regression baseline at startup on ~55 examples, blended with weighted keyword rules.
   - **Age-tier policy:** Compares each category's score against the child's age-tier threshold, strictness (`strict`, `guided`, `balanced`), and any parent override to return `ALLOW`, `WARN`, or `BLOCK`.
   - **Image check:** Hashes uploaded bytes (SHA-256) without saving the file, then computes a simple color-ratio heuristic (crimson & YCbCr skin-band ratios). This is a placeholder to be replaced by a trained ViT/NSFW model.
   - **Video check:** Looks up sample videos directly, or fetches real YouTube title/channel/thumbnail via free oEmbed and tries captions via `youtube-transcript-api`, then combines the scores (title + transcript + thumbnail).
   - **Optional cloud APIs:** If you enter a free Groq or Cloudflare key, `score_text_cloud` / `transcribe_audio_groq` calls those APIs and falls back to the local baseline on error.

4. **`main.py`** — FastAPI HTTP routes:
   - `/api/scan/text`, `/api/scan/domain`, `/api/scan/image`, `/api/scan/video`, `/api/scan/audio-text`, `/api/scan/audio-file`
   - `/api/children` (create, update, adjust screen time)
   - `/api/logs` & `/api/logs/{id}/feedback` (parent Allow/Block overrides, written back to `verdict_cache`)
   - `/api/domains` (add/delete DNS rules)
   - `/api/reports/export.csv` (downloads the log table as CSV)
   - `/api/settings/ai`, `/api/cache/clear`, `/api/auth/verify-pin`
   - Serves the built React frontend from `backend/static/` on all non-API paths.

## Frontend (`frontend/src/`)

- **`App.jsx`** — Layout shell (desktop sidebar, mobile bottom tab bar), URL routing (`/`, `/scanner`, `/child`, `/parent`, `/system`), child profile switcher, and PIN dialog.
- **`api.js`** — Small `fetch` wrapper for all backend `/api/...` calls.
- **`format.js`** — Converts internal codes (e.g. `local_hybrid_v1`) into readable names (`Local text model`).
- **`styles.css`** — All colors, spacing, typography, focus rings, and responsive layout rules (using CSS custom properties at `:root`).
- **`components/OverviewView.jsx`** — Quick check bar, metric strip, recent activity, and 5-step overview.
- **`components/ScannerView.jsx`** — Text, Image, Video, and Audio check tabs with blur-before-reveal previews.
- **`components/ChildModeView.jsx`** — Screen-time bar + PIN lock, simulated Safe Browser, video grid, and Explore links.
- **`components/ParentDashboardView.jsx`** — Activity charts/log with overrides, child profile editor, and DNS rules table.
- **`components/ArchitectureView.jsx`** — System page: two-layer architecture, API key settings, scope list, and 8-category rubric.
- **`components/VerdictPanel.jsx`** & **`components/Cover.jsx`** — Shared result panel and minimal typographic cover tiles.

## How a Request Flows

```
Browser (React)  ──POST /api/scan/text──▶  FastAPI (main.py)
                                              │
                       1. Hash input ─────────┘
                       2. Check verdict_cache (SQLite) ── hit? return immediately
                       3. Run classifier.py (local or Groq/Cloudflare)
                       4. Apply active child's age-tier policy
                       5. Save hash + verdict to cache & scan_logs
                       6. Return JSON verdict + safe alternatives (if blocked)
```
