# AMANAI — Smart Digital Protection for Children

Interactive graduation thesis & startup prototype for **AMANAI** (*AI-Powered System for Protecting Children from Inappropriate Digital Content*).

## What's Inside

```
amanai/
├── backend/
│   ├── app/
│   │   ├── main.py         # FastAPI REST API + SPA static server
│   │   ├── classifier.py   # Tiered multimodal engine (Cache, DNS, AR/EN/FR NLP, Vision, YouTube, Groq/CF)
│   │   ├── database.py     # SQLite persistence (mirrors supabase/schema.sql)
│   │   └── rubric.py       # Draft 8-category Ethical & Islamic classification framework
│   ├── static/             # Built React frontend (served by FastAPI)
│   ├── Dockerfile          # Ready for Render Free Tier
│   ├── requirements.txt
│   └── .env.example
├── frontend/               # React + Vite SPA (ready for Vercel Hobby)
│   ├── src/
│   ├── vercel.json
│   └── vite.config.js
├── supabase/
│   └── schema.sql          # PostgreSQL schema for Supabase Free Tier
├── HOW_IT_WORKS.md         # Plain-English file-by-file guide
├── README.md
└── render.yaml             # Render Free Docker blueprint
```

## Key Features Implemented

- **Tiered Pre-Exposure Pipeline (5 stages)**
  - **Tier 0 · Verdict Cache:** SHA-256 hash & YouTube video ID lookup (reuses saved verdicts without re-running the classifier).
  - **Tier 1 · DNS / Domain Guard:** Simulated `VpnService` DNS allowlist/blocklist + SafeSearch + token heuristics.
  - **Tier 2 · Multilingual Text NLP (AR / EN / FR):** `scikit-learn` TF-IDF (`word` + `char_wb`) + `LogisticRegression` + Arabic diacritic/letter normalization + weighted lexicon signals.
  - **Tier 3 · Image Screening:** Pre-exposure blur-before-reveal, SHA-256 hashing (raw image bytes are **never** stored), lightweight local color/hash placeholder heuristic (swap in ViT/NSFW or Vision API for production).
  - **Tier 4 · Video & Audio Fusion:** YouTube oEmbed metadata + best-effort captions (`youtube-transcript-api`) + 6 offline-safe sample videos + weighted fusion before unlocking playback. Optional Groq Whisper STT for uploaded audio files.
  - **Stage 5 · Safe Alternatives:** Replaces blocked content with age-appropriate educational recommendations.
- **Child Space:** In-app Safe Browser simulation, Video Hub, Learn & Explore catalog, and a live screen-time meter with PIN-locked break screen (default PIN: `1234`).
- **Parent Dashboard:** Child profiles & age tiers (`6–9 Strict`, `10–12 Guided`, `13–16 Balanced`), per-category policy overrides for all 8 ethical/Islamic categories, DNS rule management, filterable Activity Reports, CSV export, and parent Allow/Block overrides that update the verdict cache.
- **System & Rubric:** Two-layer architecture overview, draft 8-category rubric, current scope summary, and optional **Groq** (LLM + Whisper STT) / **Cloudflare Workers AI** key settings (runs 100% locally without keys).

See [`HOW_IT_WORKS.md`](./HOW_IT_WORKS.md) for a plain-English file-by-file map of the project.

## Run Locally ($0)

Requires **Python 3.10+** (Node.js is **not** needed because the frontend is already built inside `backend/static/`).

```bash
cd backend
python3 -m pip install -r requirements.txt
python3 -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

*(On Windows, use `python` instead of `python3`.)*

Open **`http://localhost:8000`**. The SQLite database (`amanai.db`) is created automatically on first run with 3 starter child profiles, 12 sample log entries, and default parent PIN **`1234`**.

To run the frontend in Vite dev mode instead:

```bash
cd frontend
npm install
npm run dev
```

## Optional Free Deployment

1. **Supabase Free:** Run `supabase/schema.sql` in the SQL Editor.
2. **Render Free:** Deploy `backend/` as a Docker Web Service (add optional `GROQ_API_KEY`).
3. **Vercel Hobby:** Deploy `frontend/` and set `VITE_API_BASE` to your Render URL.
