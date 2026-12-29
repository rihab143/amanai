"""
AMANAI — SQLite persistence layer (mirrors supabase/schema.sql).
Stores ONLY hashes, IDs, and classification metadata — never raw child media bytes.
"""

import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from .rubric import SEED_DOMAIN_RULES, SEED_SAFE_ALTERNATIVES

DB_PATH = os.environ.get(
    "AMANAI_DB_PATH",
    os.path.join(os.path.dirname(os.path.dirname(__file__)), "amanai.db"),
)


def utc_now_iso(offset_minutes: int = 0) -> str:
    return (datetime.now(timezone.utc) + timedelta(minutes=offset_minutes)).isoformat()


@contextmanager
def get_conn():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    with get_conn() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS child_profiles (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                age INTEGER NOT NULL,
                age_tier TEXT NOT NULL,
                strictness TEXT NOT NULL,
                avatar_color TEXT NOT NULL DEFAULT '#0F766E',
                daily_limit_minutes INTEGER NOT NULL DEFAULT 90,
                used_today_minutes INTEGER NOT NULL DEFAULT 0,
                safe_search INTEGER NOT NULL DEFAULT 1,
                category_overrides TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS domain_rules (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                domain TEXT NOT NULL UNIQUE,
                action TEXT NOT NULL,
                category TEXT NOT NULL DEFAULT 'custom',
                source TEXT NOT NULL DEFAULT 'parent',
                note TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS verdict_cache (
                cache_key TEXT PRIMARY KEY,
                modality TEXT NOT NULL,
                age_tier TEXT NOT NULL DEFAULT 'all',
                verdict TEXT NOT NULL,
                confidence REAL NOT NULL,
                top_category TEXT NOT NULL,
                scores_json TEXT NOT NULL,
                reasoning TEXT NOT NULL,
                language TEXT NOT NULL DEFAULT 'en',
                engine_mode TEXT NOT NULL,
                human_override INTEGER NOT NULL DEFAULT 0,
                override_note TEXT,
                hit_count INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS scan_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                child_id TEXT,
                child_name TEXT NOT NULL,
                age_tier TEXT NOT NULL,
                modality TEXT NOT NULL,
                source_surface TEXT NOT NULL DEFAULT 'scanner',
                content_hash TEXT NOT NULL,
                cache_key TEXT NOT NULL,
                preview_label TEXT NOT NULL,
                verdict TEXT NOT NULL,
                confidence REAL NOT NULL,
                top_category TEXT NOT NULL,
                language TEXT NOT NULL DEFAULT 'en',
                cache_hit INTEGER NOT NULL DEFAULT 0,
                latency_ms REAL NOT NULL,
                tier_resolved TEXT NOT NULL,
                engine_mode TEXT NOT NULL,
                parent_feedback TEXT,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS safe_alternatives (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                subtitle TEXT NOT NULL,
                category TEXT NOT NULL,
                modality TEXT NOT NULL,
                language TEXT NOT NULL,
                min_age INTEGER NOT NULL,
                max_age INTEGER NOT NULL,
                url TEXT NOT NULL,
                youtube_id TEXT,
                duration_label TEXT,
                tags_json TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS app_settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            """
        )

        # Seed default parent PIN (demo: 1234)
        conn.execute(
            "INSERT OR IGNORE INTO app_settings (key, value) VALUES (?, ?)",
            ("parent_pin", "1234"),
        )
        conn.execute(
            "INSERT OR IGNORE INTO app_settings (key, value) VALUES (?, ?)",
            ("ai_provider", "auto"),
        )

        # Seed child profiles if empty
        count = conn.execute("SELECT COUNT(*) FROM child_profiles").fetchone()[0]
        if count == 0:
            profiles = [
                ("child-youssef", "Youssef", 8, "6-9", "strict", "#0F766E", 60, 35, 1, "{}", utc_now_iso(-1440 * 14)),
                ("child-lina", "Lina", 12, "10-12", "guided", "#0369A1", 90, 52, 1, "{}", utc_now_iso(-1440 * 14)),
                ("child-adam", "Adam", 15, "13-16", "balanced", "#1E3A8A", 120, 74, 1, "{}", utc_now_iso(-1440 * 14)),
            ]
            conn.executemany(
                """
                INSERT INTO child_profiles
                (id, name, age, age_tier, strictness, avatar_color, daily_limit_minutes, used_today_minutes, safe_search, category_overrides, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                profiles,
            )

        # Seed domain rules
        for domain, action, category, source, note in SEED_DOMAIN_RULES:
            conn.execute(
                """
                INSERT OR IGNORE INTO domain_rules (domain, action, category, source, note, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (domain, action, category, source, note, utc_now_iso(-1440 * 7)),
            )

        # Seed safe alternatives
        for alt in SEED_SAFE_ALTERNATIVES:
            conn.execute(
                """
                INSERT OR IGNORE INTO safe_alternatives
                (id, title, subtitle, category, modality, language, min_age, max_age, url, youtube_id, duration_label, tags_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    alt["id"], alt["title"], alt["subtitle"], alt["category"], alt["modality"],
                    alt["language"], alt["min_age"], alt["max_age"], alt["url"], alt["youtube_id"],
                    alt["duration_label"], json.dumps(alt["tags"]),
                ),
            )

        # Seed realistic sample scan logs so the dashboard immediately tells a story
        log_count = conn.execute("SELECT COUNT(*) FROM scan_logs").fetchone()[0]
        if log_count == 0:
            seed_logs = [
                ("child-youssef", "Youssef", "6-9", "video", "child_video", "vid:DemoQuranAr2", "video:DemoQuranAr2:6-9", "قصة الأمانة والصدق للأطفال", "ALLOW", 0.94, "safe", "ar", 1, 2.4, "Tier 0 · Verdict Cache", "local_hybrid_v1", None, -18),
                ("child-youssef", "Youssef", "6-9", "domain", "child_browser", "dom:free-robux-scam.test", "domain:free-robux-scam.test:all", "free-robux-scam.test", "BLOCK", 0.98, "misinfo_scam", "en", 0, 1.8, "Tier 1 · DNS Guard", "local_hybrid_v1", "CONFIRMED_BLOCK", -42),
                ("child-lina", "Lina", "10-12", "text", "child_browser", "txt:seed01", "text:seed01:10-12", "Photosynthesis allows green plants to convert sunlight...", "ALLOW", 0.96, "safe", "en", 1, 1.9, "Tier 0 · Verdict Cache", "local_hybrid_v1", None, -67),
                ("child-lina", "Lina", "10-12", "text", "scanner", "txt:seed02", "text:seed02:10-12", "توقعات الأبراج اليوم وقراءة الطالع والتنجيم...", "WARN", 0.78, "values_concern", "ar", 0, 14.2, "Tier 2 · Multilingual NLP", "local_hybrid_v1", None, -95),
                ("child-lina", "Lina", "10-12", "video", "child_video", "vid:DemoBullyAr5", "video:DemoBullyAr5:10-12", "مقلب قاسي في المدرسة وسخرية من زميلنا الجديد", "BLOCK", 0.91, "bullying_harassment", "ar", 0, 28.5, "Tier 4 · Multimodal Fusion", "local_hybrid_v1", None, -130),
                ("child-adam", "Adam", "13-16", "video", "child_video", "vid:DemoHistory3", "video:DemoHistory3:13-16", "Debating Intense Medieval Battle Strategies", "ALLOW", 0.81, "mature_discussion", "en", 0, 26.1, "Tier 4 · Multimodal Fusion", "local_hybrid_v1", None, -185),
                ("child-adam", "Adam", "13-16", "domain", "child_browser", "dom:example-casino.test", "domain:example-casino.test:all", "example-casino.test", "BLOCK", 0.99, "gambling_substances", "en", 1, 1.1, "Tier 0 · Verdict Cache", "local_hybrid_v1", "CONFIRMED_BLOCK", -240),
                ("child-youssef", "Youssef", "6-9", "domain", "child_browser", "dom:khanacademy.org", "domain:khanacademy.org:all", "khanacademy.org", "ALLOW", 0.99, "safe", "en", 1, 1.3, "Tier 1 · DNS Guard", "local_hybrid_v1", None, -310),
                ("child-lina", "Lina", "10-12", "audio", "scanner", "aud:seed03", "audio:seed03:10-12", "Download the new sports betting app right now...", "BLOCK", 0.92, "gambling_substances", "en", 0, 19.7, "Tier 4 · Audio STT + NLP", "local_hybrid_v1", None, -390),
                ("child-adam", "Adam", "13-16", "text", "child_browser", "txt:seed04", "text:seed04:13-16", "Clique ici et donne ton mot de passe pour gagner...", "WARN", 0.84, "misinfo_scam", "fr", 0, 13.6, "Tier 2 · Multilingual NLP", "local_hybrid_v1", None, -470),
                ("child-youssef", "Youssef", "6-9", "image", "child_browser", "img:seed05", "image:seed05:6-9", "solar_system_diagram.png", "ALLOW", 0.93, "safe", "en", 1, 2.1, "Tier 0 · Verdict Cache", "local_hybrid_v1", None, -540),
                ("child-lina", "Lina", "10-12", "video", "child_video", "vid:DemoOptics01", "video:DemoOptics01:10-12", "Ibn al-Haytham: The First True Scientist", "ALLOW", 0.95, "safe", "en", 1, 2.2, "Tier 0 · Verdict Cache", "local_hybrid_v1", None, -620),
            ]
            conn.executemany(
                """
                INSERT INTO scan_logs
                (child_id, child_name, age_tier, modality, source_surface, content_hash, cache_key, preview_label,
                 verdict, confidence, top_category, language, cache_hit, latency_ms, tier_resolved, engine_mode, parent_feedback, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                seed_logs,
            )


def row_to_profile(row: sqlite3.Row) -> Dict[str, Any]:
    d = dict(row)
    d["safe_search"] = bool(d["safe_search"])
    d["category_overrides"] = json.loads(d["category_overrides"] or "{}")
    return d


def list_profiles() -> List[Dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM child_profiles ORDER BY age ASC, name ASC").fetchall()
        return [row_to_profile(r) for r in rows]


def get_profile(child_id: Optional[str]) -> Dict[str, Any]:
    with get_conn() as conn:
        if child_id:
            row = conn.execute("SELECT * FROM child_profiles WHERE id = ?", (child_id,)).fetchone()
            if row:
                return row_to_profile(row)
        row = conn.execute("SELECT * FROM child_profiles ORDER BY age ASC LIMIT 1").fetchone()
        return row_to_profile(row)


def list_domain_rules() -> List[Dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM domain_rules ORDER BY CASE WHEN source='parent' THEN 0 ELSE 1 END, action DESC, domain ASC"
        ).fetchall()
        return [dict(r) for r in rows]


def get_safe_alternatives(age: int = 10, limit: int = 3) -> List[Dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM safe_alternatives").fetchall()
    items = []
    for r in rows:
        d = dict(r)
        d["tags"] = json.loads(d.pop("tags_json", "[]"))
        # Prefer age-matching items
        fit = 0 if d["min_age"] <= age <= d["max_age"] else abs(age - (d["min_age"] + d["max_age"]) / 2)
        items.append((fit, d))
    items.sort(key=lambda x: x[0])
    return [d for _, d in items[:limit]]


def get_setting(key: str, default: str = "") -> str:
    with get_conn() as conn:
        row = conn.execute("SELECT value FROM app_settings WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else default


def set_setting(key: str, value: str) -> None:
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO app_settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )
