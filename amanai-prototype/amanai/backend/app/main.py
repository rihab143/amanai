"""
AMANAI — FastAPI Backend & Static Frontend Server.
"""

from __future__ import annotations

import csv
import io
import json
import os
import re
import uuid
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .classifier import (
    ai_config,
    analyze_image_bytes,
    build_reasoning,
    detect_language,
    evaluate_all_age_tiers,
    evaluate_domain,
    evaluate_policy,
    extract_domain,
    extract_youtube_id,
    fetch_youtube_metadata,
    fuse_multimodal_scores,
    make_demo_image_scores,
    normalize_text,
    now_ms,
    score_text_cloud,
    score_text_local,
    sha256_short,
    transcribe_audio_groq,
)
from .database import (
    get_conn,
    get_profile,
    get_safe_alternatives,
    get_setting,
    init_db,
    list_domain_rules,
    list_profiles,
    set_setting,
    utc_now_iso,
)
from .rubric import (
    AGE_TIERS,
    AUDIO_SAMPLES,
    CATEGORIES,
    DEMO_BROWSER_PAGES,
    DEMO_VIDEOS,
    TEXT_SAMPLES,
    age_to_tier,
)

init_db()

app = FastAPI(
    title="AMANAI API",
    description="AI-Powered Child Digital Protection System — Graduation Thesis & Startup Prototype",
    version="0.9.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Request Models
# ---------------------------------------------------------------------------
class TextScanRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=6000)
    child_id: Optional[str] = None
    source_surface: str = "scanner"
    bypass_cache: bool = False


class DomainScanRequest(BaseModel):
    domain_or_url: str = Field(..., min_length=1, max_length=500)
    child_id: Optional[str] = None
    source_surface: str = "child_browser"


class VideoScanRequest(BaseModel):
    url_or_id: str = Field(..., min_length=1, max_length=500)
    child_id: Optional[str] = None
    extra_transcript: Optional[str] = Field(default=None, max_length=4000)
    source_surface: str = "scanner"
    bypass_cache: bool = False


class AudioTextScanRequest(BaseModel):
    transcript: str = Field(..., min_length=1, max_length=4000)
    label: str = "Audio clip"
    child_id: Optional[str] = None
    source_surface: str = "scanner"
    bypass_cache: bool = False


class DemoImageScanRequest(BaseModel):
    kind: str
    label: str
    child_id: Optional[str] = None
    bypass_cache: bool = False


class ChildCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=40)
    age: int = Field(..., ge=4, le=17)
    strictness: Optional[str] = None
    daily_limit_minutes: int = Field(default=90, ge=10, le=480)
    avatar_color: str = "#0F766E"


class ChildUpdateRequest(BaseModel):
    name: Optional[str] = None
    age: Optional[int] = Field(default=None, ge=4, le=17)
    strictness: Optional[str] = None
    daily_limit_minutes: Optional[int] = Field(default=None, ge=10, le=480)
    used_today_minutes: Optional[int] = Field(default=None, ge=0, le=1440)
    safe_search: Optional[bool] = None
    category_overrides: Optional[Dict[str, str]] = None


class ScreenTimeDeltaRequest(BaseModel):
    delta_minutes: int = Field(..., ge=-240, le=240)


class DomainRuleRequest(BaseModel):
    domain: str = Field(..., min_length=2, max_length=200)
    action: str = Field(..., pattern="^(ALLOW|BLOCK)$")
    category: str = "custom"
    note: str = ""


class FeedbackRequest(BaseModel):
    action: str = Field(..., pattern="^(OVERRIDDEN_ALLOW|OVERRIDDEN_BLOCK|CONFIRMED_BLOCK)$")
    note: str = ""


class AIConfigUpdateRequest(BaseModel):
    preferred_mode: Optional[str] = Field(default=None, pattern="^(auto|local|groq|cloudflare)$")
    groq_api_key: Optional[str] = None
    groq_model: Optional[str] = None
    cf_account_id: Optional[str] = None
    cf_api_token: Optional[str] = None
    cf_model: Optional[str] = None


class PinVerifyRequest(BaseModel):
    pin: str


# ---------------------------------------------------------------------------
# Cache & Logging Helpers
# ---------------------------------------------------------------------------
def cache_lookup(cache_key: str) -> Optional[Dict[str, Any]]:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM verdict_cache WHERE cache_key = ?", (cache_key,)).fetchone()
        if not row:
            return None
        conn.execute(
            "UPDATE verdict_cache SET hit_count = hit_count + 1, updated_at = ? WHERE cache_key = ?",
            (utc_now_iso(), cache_key),
        )
        d = dict(row)
        d["scores"] = json.loads(d.pop("scores_json", "{}"))
        d["human_override"] = bool(d["human_override"])
        return d


def cache_store(
    cache_key: str,
    modality: str,
    age_tier: str,
    verdict: str,
    confidence: float,
    top_category: str,
    scores: Dict[str, float],
    reasoning: str,
    language: str,
    engine_mode: str,
    human_override: bool = False,
    override_note: Optional[str] = None,
) -> None:
    now = utc_now_iso()
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO verdict_cache
            (cache_key, modality, age_tier, verdict, confidence, top_category, scores_json, reasoning, language, engine_mode, human_override, override_note, hit_count, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?)
            ON CONFLICT(cache_key) DO UPDATE SET
              verdict=excluded.verdict,
              confidence=excluded.confidence,
              top_category=excluded.top_category,
              scores_json=excluded.scores_json,
              reasoning=excluded.reasoning,
              language=excluded.language,
              engine_mode=excluded.engine_mode,
              human_override=excluded.human_override,
              override_note=excluded.override_note,
              updated_at=excluded.updated_at
            """,
            (
                cache_key, modality, age_tier, verdict, confidence, top_category,
                json.dumps(scores), reasoning, language, engine_mode,
                1 if human_override else 0, override_note, now, now,
            ),
        )


def log_scan(
    profile: Dict[str, Any],
    modality: str,
    source_surface: str,
    content_hash: str,
    cache_key: str,
    preview_label: str,
    verdict: str,
    confidence: float,
    top_category: str,
    language: str,
    cache_hit: bool,
    latency_ms: float,
    tier_resolved: str,
    engine_mode: str,
) -> int:
    clean_preview = re.sub(r"\s+", " ", preview_label).strip()[:90]
    if len(preview_label.strip()) > 90:
        clean_preview += "…"
    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO scan_logs
            (child_id, child_name, age_tier, modality, source_surface, content_hash, cache_key, preview_label,
             verdict, confidence, top_category, language, cache_hit, latency_ms, tier_resolved, engine_mode, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                profile["id"], profile["name"], profile["age_tier"], modality, source_surface,
                content_hash, cache_key, clean_preview, verdict, confidence, top_category,
                language, 1 if cache_hit else 0, round(latency_ms, 2), tier_resolved, engine_mode, utc_now_iso(),
            ),
        )
        return int(cur.lastrowid)


def build_pipeline_trace(cache_hit: bool, dns_resolved: bool, modality_stage: str, verdict: str, latency_ms: float) -> List[Dict[str, Any]]:
    if cache_hit:
        return [
            {"stage": 1, "name": "Detect & hash", "status": "done", "detail": "SHA-256 / ID computed"},
            {"stage": 2, "name": "Cache lookup", "status": "hit", "detail": f"Hit in {latency_ms:.1f} ms"},
            {"stage": 3, "name": modality_stage, "status": "skipped", "detail": "Skipped (cached)"},
            {"stage": 4, "name": "Age-tier policy", "status": "done", "detail": verdict.title()},
            {"stage": 5, "name": "Action", "status": "done", "detail": "Allowed" if verdict == "ALLOW" else "Held with alternatives"},
        ]
    if dns_resolved:
        return [
            {"stage": 1, "name": "Domain check", "status": "done", "detail": "Extracted hostname"},
            {"stage": 2, "name": "DNS rules", "status": "hit", "detail": f"Matched in {latency_ms:.1f} ms"},
            {"stage": 3, "name": modality_stage, "status": "skipped", "detail": "Resolved at DNS layer"},
            {"stage": 4, "name": "Age-tier policy", "status": "done", "detail": verdict.title()},
            {"stage": 5, "name": "Action", "status": "done", "detail": "Allowed" if verdict == "ALLOW" else "Blocked before load"},
        ]
    return [
        {"stage": 1, "name": "Detect & hash", "status": "done", "detail": "Normalized (no raw file saved)"},
        {"stage": 2, "name": "Cache & DNS", "status": "done", "detail": "No prior match"},
        {"stage": 3, "name": modality_stage, "status": "done", "detail": f"Scored in {latency_ms:.1f} ms"},
        {"stage": 4, "name": "Age-tier policy", "status": "done", "detail": verdict.title()},
        {"stage": 5, "name": "Action", "status": "done", "detail": "Allowed" if verdict == "ALLOW" else "Blocked with alternatives"},
    ]


# ---------------------------------------------------------------------------
# Bootstrap & Reference Endpoints
# ---------------------------------------------------------------------------
@app.get("/api/health")
def health():
    return {"status": "ok", "service": "AMANAI", "engine": ai_config.status_dict()}


@app.get("/api/bootstrap")
def bootstrap():
    return {
        "profiles": list_profiles(),
        "categories": CATEGORIES,
        "age_tiers": AGE_TIERS,
        "demo_videos": DEMO_VIDEOS,
        "demo_browser_pages": DEMO_BROWSER_PAGES,
        "text_samples": TEXT_SAMPLES,
        "audio_samples": AUDIO_SAMPLES,
        "safe_alternatives": get_safe_alternatives(10, limit=12),
        "domain_rules": list_domain_rules(),
        "ai_config": ai_config.status_dict(),
        "stats": get_stats(),
    }


@app.get("/api/stats")
def get_stats():
    with get_conn() as conn:
        total = conn.execute("SELECT COUNT(*) FROM scan_logs").fetchone()[0]
        blocked = conn.execute("SELECT COUNT(*) FROM scan_logs WHERE verdict = 'BLOCK'").fetchone()[0]
        warned = conn.execute("SELECT COUNT(*) FROM scan_logs WHERE verdict = 'WARN'").fetchone()[0]
        allowed = conn.execute("SELECT COUNT(*) FROM scan_logs WHERE verdict = 'ALLOW'").fetchone()[0]
        cache_hits = conn.execute("SELECT COUNT(*) FROM scan_logs WHERE cache_hit = 1").fetchone()[0]
        avg_lat = conn.execute("SELECT COALESCE(AVG(latency_ms), 0) FROM scan_logs").fetchone()[0]
        cache_entries = conn.execute("SELECT COUNT(*) FROM verdict_cache").fetchone()[0]
        overrides = conn.execute("SELECT COUNT(*) FROM scan_logs WHERE parent_feedback IS NOT NULL").fetchone()[0]

        cat_rows = conn.execute(
            """
            SELECT top_category, COUNT(*) as cnt
            FROM scan_logs
            WHERE verdict IN ('BLOCK', 'WARN') AND top_category != 'safe'
            GROUP BY top_category
            ORDER BY cnt DESC
            """
        ).fetchall()
        mod_rows = conn.execute(
            "SELECT modality, COUNT(*) as cnt FROM scan_logs GROUP BY modality ORDER BY cnt DESC"
        ).fetchall()
        lang_rows = conn.execute(
            "SELECT language, COUNT(*) as cnt FROM scan_logs GROUP BY language ORDER BY cnt DESC"
        ).fetchall()

    return {
        "total_scans": total,
        "blocked": blocked,
        "warned": warned,
        "allowed": allowed,
        "cache_hits": cache_hits,
        "cache_hit_rate": round((cache_hits / total) * 100, 1) if total else 0.0,
        "avg_latency_ms": round(float(avg_lat), 1),
        "cache_entries": cache_entries,
        "parent_feedback_count": overrides,
        "by_category": [{"category": r["top_category"], "count": r["cnt"]} for r in cat_rows],
        "by_modality": [{"modality": r["modality"], "count": r["cnt"]} for r in mod_rows],
        "by_language": [{"language": r["language"], "count": r["cnt"]} for r in lang_rows],
    }


# ---------------------------------------------------------------------------
# Scanning Endpoints (Text, Domain/Browser, Image, Video, Audio)
# ---------------------------------------------------------------------------
@app.post("/api/scan/text")
async def scan_text(req: TextScanRequest):
    t0 = now_ms()
    profile = get_profile(req.child_id)
    norm = normalize_text(req.text)
    content_hash = "txt:" + sha256_short(norm)
    policy_sig = sha256_short(json.dumps(profile["category_overrides"], sort_keys=True), 6)
    cache_key = f"text:{content_hash}:{profile['age_tier']}:{profile['strictness']}:{policy_sig}"

    if not req.bypass_cache:
        cached = cache_lookup(cache_key)
        if cached:
            elapsed = now_ms() - t0
            log_id = log_scan(
                profile, "text", req.source_surface, content_hash, cache_key,
                req.text, cached["verdict"], cached["confidence"], cached["top_category"],
                cached["language"], True, elapsed, "Tier 0 · Verdict Cache", cached["engine_mode"],
            )
            return {
                "log_id": log_id,
                "modality": "text",
                "verdict": cached["verdict"],
                "confidence": cached["confidence"],
                "top_category": cached["top_category"],
                "scores": cached["scores"],
                "age_tier_matrix": evaluate_all_age_tiers(cached["scores"]),
                "triggered": evaluate_policy(cached["scores"], profile["age_tier"], profile["strictness"], profile["category_overrides"])["triggered"],
                "matched_signals": [],
                "reasoning": ("Parent override applied: " + (cached["override_note"] or cached["reasoning"])) if cached["human_override"] else cached["reasoning"],
                "language": cached["language"],
                "cache_hit": True,
                "human_override": cached["human_override"],
                "latency_ms": round(elapsed, 2),
                "tier_resolved": "Tier 0 · Verdict Cache",
                "engine_mode": cached["engine_mode"],
                "content_hash": content_hash,
                "child": {"id": profile["id"], "name": profile["name"], "age": profile["age"], "age_tier": profile["age_tier"]},
                "alternatives": get_safe_alternatives(profile["age"], 3) if cached["verdict"] != "ALLOW" else [],
                "pipeline_trace": build_pipeline_trace(True, False, "Tier 2 · Multilingual NLP", cached["verdict"], elapsed),
            }

    local_res = score_text_local(req.text)
    cloud_note = None
    scores = local_res["scores"]
    engine_mode = local_res["engine_mode"]
    lang = local_res["language"]
    override_reason = None

    cloud_res = await score_text_cloud(req.text)
    if cloud_res and "_error" not in cloud_res:
        scores = cloud_res["scores"]
        engine_mode = cloud_res["engine_mode"]
        lang = cloud_res["language"]
        override_reason = cloud_res.get("reasoning_override")
    elif cloud_res and "_error" in cloud_res:
        cloud_note = f"Cloud API unavailable ({cloud_res['_error']}); fell back to local hybrid NLP."

    pol = evaluate_policy(scores, profile["age_tier"], profile["strictness"], profile["category_overrides"])
    reasoning = build_reasoning(pol["verdict"], pol["triggered"], local_res["matched_signals"], profile["age_tier"], override_reason)
    if cloud_note:
        reasoning += " " + cloud_note

    cache_store(
        cache_key, "text", profile["age_tier"], pol["verdict"], pol["confidence"],
        pol["top_category"], scores, reasoning, lang, engine_mode,
    )
    elapsed = now_ms() - t0
    tier_label = "Tier 2 · Cloud LLM" if not engine_mode.startswith("local") else "Tier 2 · Multilingual NLP"
    log_id = log_scan(
        profile, "text", req.source_surface, content_hash, cache_key,
        req.text, pol["verdict"], pol["confidence"], pol["top_category"],
        lang, False, elapsed, tier_label, engine_mode,
    )
    return {
        "log_id": log_id,
        "modality": "text",
        "verdict": pol["verdict"],
        "confidence": pol["confidence"],
        "top_category": pol["top_category"],
        "scores": scores,
        "age_tier_matrix": evaluate_all_age_tiers(scores),
        "triggered": pol["triggered"],
        "matched_signals": local_res["matched_signals"],
        "reasoning": reasoning,
        "language": lang,
        "cache_hit": False,
        "human_override": False,
        "latency_ms": round(elapsed, 2),
        "tier_resolved": tier_label,
        "engine_mode": engine_mode,
        "content_hash": content_hash,
        "child": {"id": profile["id"], "name": profile["name"], "age": profile["age"], "age_tier": profile["age_tier"]},
        "alternatives": get_safe_alternatives(profile["age"], 3) if pol["verdict"] != "ALLOW" else [],
        "pipeline_trace": build_pipeline_trace(False, False, tier_label, pol["verdict"], elapsed),
    }


@app.post("/api/scan/domain")
async def scan_domain(req: DomainScanRequest):
    t0 = now_ms()
    profile = get_profile(req.child_id)
    raw = req.domain_or_url.strip()
    host = extract_domain(raw)
    rules = list_domain_rules()

    # Check if user typed a search query (has spaces or no dot)
    is_search = (" " in raw) or ("." not in raw and host not in DEMO_BROWSER_PAGES)
    if is_search:
        txt_res = await scan_text(TextScanRequest(text=raw, child_id=profile["id"], source_surface=req.source_surface))
        return {
            **txt_res,
            "kind": "search",
            "query": raw,
            "safe_search_enforced": profile["safe_search"],
            "page": {
                "title": f"Safe Search Results for “{raw}”",
                "url": f"https://safe.amanai.local/search?q={raw}",
                "text": "SafeSearch Strict Mode is enforced at the DNS layer. Showing verified educational matches related to your query.",
                "image_kind": "safe_science",
                "highlights": [a["title"] for a in get_safe_alternatives(profile["age"], 4)],
            } if txt_res["verdict"] != "BLOCK" else None,
        }

    dns = evaluate_domain(host, rules)
    content_hash = "dom:" + host
    cache_key = f"domain:{host}:{profile['age_tier']}"
    demo_page = DEMO_BROWSER_PAGES.get(host)

    # Check if explicitly allowed or blocked at DNS layer
    if dns["matched"]:
        elapsed = now_ms() - t0
        scores = {c["id"]: 0.01 for c in CATEGORIES}
        if dns["verdict"] == "BLOCK" and dns["category"] in scores:
            scores[dns["category"]] = 0.96
        log_id = log_scan(
            profile, "domain", req.source_surface, content_hash, cache_key,
            host, dns["verdict"], dns["confidence"], dns["category"],
            "en", False, elapsed, "Tier 1 · DNS Guard", "dns_rules_v1",
        )
        return {
            "log_id": log_id,
            "kind": "domain",
            "modality": "domain",
            "domain": host,
            "verdict": dns["verdict"],
            "confidence": dns["confidence"],
            "top_category": dns["category"],
            "scores": scores,
            "age_tier_matrix": {t: dns["verdict"] for t in AGE_TIERS},
            "triggered": [{"category": dns["category"], "label": dns["category"], "score": 0.96, "threshold": 0.3, "action": "BLOCK"}] if dns["verdict"] == "BLOCK" else [],
            "reasoning": dns["reason"],
            "cache_hit": False,
            "latency_ms": round(elapsed, 2),
            "tier_resolved": "Tier 1 · DNS Guard",
            "engine_mode": "dns_rules_v1",
            "safe_search_enforced": profile["safe_search"],
            "page": demo_page if dns["verdict"] == "ALLOW" else None,
            "external_url": f"https://{host}" if (dns["verdict"] == "ALLOW" and not demo_page) else None,
            "alternatives": get_safe_alternatives(profile["age"], 3) if dns["verdict"] != "ALLOW" else [],
            "pipeline_trace": build_pipeline_trace(False, True, "Tier 2 · Page DOM Inspection", dns["verdict"], elapsed),
        }

    # Not on DNS list: if we have a simulated demo page, inspect its DOM text + image (true pre-exposure flow!)
    if demo_page:
        txt_res = score_text_local(demo_page["title"] + " " + demo_page["text"])
        vis_res = make_demo_image_scores(demo_page["image_kind"])
        fused = fuse_multimodal_scores(txt_res["scores"], None, vis_res["scores"])
        pol = evaluate_policy(fused, profile["age_tier"], profile["strictness"], profile["category_overrides"])
        reasoning = build_reasoning(pol["verdict"], pol["triggered"], txt_res["matched_signals"], profile["age_tier"])
        elapsed = now_ms() - t0
        log_id = log_scan(
            profile, "url", req.source_surface, content_hash, cache_key,
            f"{host} — {demo_page['title']}", pol["verdict"], pol["confidence"], pol["top_category"],
            txt_res["language"], False, elapsed, "Tier 2 · In-App DOM + Image", "local_hybrid_v1",
        )
        return {
            "log_id": log_id,
            "kind": "page",
            "modality": "url",
            "domain": host,
            "verdict": pol["verdict"],
            "confidence": pol["confidence"],
            "top_category": pol["top_category"],
            "scores": fused,
            "age_tier_matrix": evaluate_all_age_tiers(fused),
            "triggered": pol["triggered"],
            "matched_signals": txt_res["matched_signals"],
            "reasoning": reasoning,
            "cache_hit": False,
            "latency_ms": round(elapsed, 2),
            "tier_resolved": "Tier 2 · In-App DOM + Image",
            "engine_mode": "local_hybrid_v1",
            "safe_search_enforced": profile["safe_search"],
            "page": demo_page if pol["verdict"] != "BLOCK" else None,
            "alternatives": get_safe_alternatives(profile["age"], 3) if pol["verdict"] != "ALLOW" else [],
            "pipeline_trace": build_pipeline_trace(False, False, "Tier 2 · In-App DOM + Image", pol["verdict"], elapsed),
        }

    # Unknown external domain (passed DNS): check gracefully without SSRF-fetching arbitrary websites
    elapsed = now_ms() - t0
    scores = {c["id"]: 0.02 for c in CATEGORIES}
    verdict = "WARN" if profile["age_tier"] == "6-9" and profile["strictness"] == "strict" else "ALLOW"
    reason = (
        f"'{host}' passed the DNS blocklist. Because {profile['name']} is in Strict mode (6–9), unlisted domains ask for parent approval first."
        if verdict == "WARN"
        else f"'{host}' passed the DNS blocklist (SafeSearch enforced). Full DOM/image inspection runs on supported pages inside the Android/extension WebView."
    )
    log_id = log_scan(
        profile, "domain", req.source_surface, content_hash, cache_key,
        host, verdict, 0.78, "safe", "en", False, elapsed, "Tier 1 · DNS Guard", "dns_rules_v1",
    )
    return {
        "log_id": log_id,
        "kind": "external",
        "modality": "domain",
        "domain": host,
        "verdict": verdict,
        "confidence": 0.78,
        "top_category": "safe",
        "scores": scores,
        "age_tier_matrix": {"6-9": "WARN", "10-12": "ALLOW", "13-16": "ALLOW"},
        "triggered": [],
        "reasoning": reason,
        "cache_hit": False,
        "latency_ms": round(elapsed, 2),
        "tier_resolved": "Tier 1 · DNS Guard",
        "engine_mode": "dns_rules_v1",
        "safe_search_enforced": profile["safe_search"],
        "page": None,
        "external_url": f"https://{host}",
        "alternatives": get_safe_alternatives(profile["age"], 3) if verdict != "ALLOW" else [],
        "pipeline_trace": build_pipeline_trace(False, True, "Tier 1 · DNS Guard", verdict, elapsed),
    }


@app.post("/api/scan/image")
async def scan_image(
    file: UploadFile = File(...),
    child_id: Optional[str] = Form(default=None),
    bypass_cache: bool = Form(default=False),
):
    t0 = now_ms()
    profile = get_profile(child_id)
    data = await file.read()
    if not data:
        raise HTTPException(status_code=400, detail="Empty file uploaded.")
    if len(data) > 5 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Image exceeds 5 MB limit.")

    img_hash = "img:" + sha256_short(data, 20)
    cache_key = f"image:{img_hash}:{profile['age_tier']}:{profile['strictness']}"
    filename = file.filename or "image.png"

    if not bypass_cache:
        cached = cache_lookup(cache_key)
        if cached:
            elapsed = now_ms() - t0
            log_id = log_scan(
                profile, "image", "scanner", img_hash, cache_key,
                filename, cached["verdict"], cached["confidence"], cached["top_category"],
                "en", True, elapsed, "Tier 0 · Image Hash Cache", cached["engine_mode"],
            )
            return {
                "log_id": log_id,
                "modality": "image",
                "filename": filename,
                "verdict": cached["verdict"],
                "confidence": cached["confidence"],
                "top_category": cached["top_category"],
                "scores": cached["scores"],
                "age_tier_matrix": evaluate_all_age_tiers(cached["scores"]),
                "reasoning": cached["reasoning"],
                "cache_hit": True,
                "raw_stored": False,
                "content_hash": img_hash,
                "latency_ms": round(elapsed, 2),
                "tier_resolved": "Tier 0 · Image Hash Cache",
                "engine_mode": cached["engine_mode"],
                "alternatives": get_safe_alternatives(profile["age"], 3) if cached["verdict"] != "ALLOW" else [],
                "pipeline_trace": build_pipeline_trace(True, False, "Tier 3 · Vision Analysis", cached["verdict"], elapsed),
            }

    try:
        vis = analyze_image_bytes(data, filename)
    except Exception:
        raise HTTPException(status_code=400, detail="Unsupported or corrupted image file. Please upload PNG, JPG, or WEBP.")

    pol = evaluate_policy(vis["scores"], profile["age_tier"], profile["strictness"], profile["category_overrides"])
    reasoning = build_reasoning(pol["verdict"], pol["triggered"], [], profile["age_tier"])
    cache_store(
        cache_key, "image", profile["age_tier"], pol["verdict"], pol["confidence"],
        pol["top_category"], vis["scores"], reasoning, "en", vis["engine_mode"],
    )
    elapsed = now_ms() - t0
    log_id = log_scan(
        profile, "image", "scanner", img_hash, cache_key,
        filename, pol["verdict"], pol["confidence"], pol["top_category"],
        "en", False, elapsed, "Tier 3 · Vision Heuristic", vis["engine_mode"],
    )
    return {
        "log_id": log_id,
        "modality": "image",
        "filename": filename,
        "dimensions": vis["dimensions"],
        "metrics": vis["metrics"],
        "vision_note": vis["note"],
        "raw_stored": False,
        "verdict": pol["verdict"],
        "confidence": pol["confidence"],
        "top_category": pol["top_category"],
        "scores": vis["scores"],
        "age_tier_matrix": evaluate_all_age_tiers(vis["scores"]),
        "triggered": pol["triggered"],
        "reasoning": reasoning,
        "cache_hit": False,
        "content_hash": img_hash,
        "latency_ms": round(elapsed, 2),
        "tier_resolved": "Tier 3 · Vision Heuristic",
        "engine_mode": vis["engine_mode"],
        "alternatives": get_safe_alternatives(profile["age"], 3) if pol["verdict"] != "ALLOW" else [],
        "pipeline_trace": build_pipeline_trace(False, False, "Tier 3 · Vision Heuristic", pol["verdict"], elapsed),
    }


@app.post("/api/scan/image-demo")
def scan_image_demo(req: DemoImageScanRequest):
    t0 = now_ms()
    profile = get_profile(req.child_id)
    img_hash = "img:demo:" + req.kind
    cache_key = f"image:{img_hash}:{profile['age_tier']}:{profile['strictness']}"
    if not req.bypass_cache:
        cached = cache_lookup(cache_key)
        if cached:
            elapsed = now_ms() - t0
            log_id = log_scan(
                profile, "image", "scanner", img_hash, cache_key,
                req.label, cached["verdict"], cached["confidence"], cached["top_category"],
                "en", True, elapsed, "Tier 0 · Image Hash Cache", cached["engine_mode"],
            )
            return {
                "log_id": log_id,
                "modality": "image",
                "filename": req.label,
                "raw_stored": False,
                "verdict": cached["verdict"],
                "confidence": cached["confidence"],
                "top_category": cached["top_category"],
                "scores": cached["scores"],
                "age_tier_matrix": evaluate_all_age_tiers(cached["scores"]),
                "reasoning": cached["reasoning"],
                "cache_hit": True,
                "content_hash": img_hash,
                "latency_ms": round(elapsed, 2),
                "tier_resolved": "Tier 0 · Image Hash Cache",
                "engine_mode": cached["engine_mode"],
                "alternatives": get_safe_alternatives(profile["age"], 3) if cached["verdict"] != "ALLOW" else [],
                "pipeline_trace": build_pipeline_trace(True, False, "Tier 3 · Vision Heuristic", cached["verdict"], elapsed),
            }

    vis = make_demo_image_scores(req.kind)
    pol = evaluate_policy(vis["scores"], profile["age_tier"], profile["strictness"], profile["category_overrides"])
    reasoning = build_reasoning(pol["verdict"], pol["triggered"], [], profile["age_tier"])
    cache_store(
        cache_key, "image", profile["age_tier"], pol["verdict"], pol["confidence"],
        pol["top_category"], vis["scores"], reasoning, "en", "local_vision_heuristic_v1",
    )
    elapsed = now_ms() - t0
    log_id = log_scan(
        profile, "image", "scanner", img_hash, cache_key,
        req.label, pol["verdict"], pol["confidence"], pol["top_category"],
        "en", False, elapsed, "Tier 3 · Vision Heuristic", "local_vision_heuristic_v1",
    )
    return {
        "log_id": log_id,
        "modality": "image",
        "filename": req.label,
        "dimensions": "640×360 (sample)",
        "metrics": vis["metrics"],
        "vision_note": vis["note"] + " Upload any real PNG/JPG to test live pixel hashing & analysis.",
        "raw_stored": False,
        "verdict": pol["verdict"],
        "confidence": pol["confidence"],
        "top_category": pol["top_category"],
        "scores": vis["scores"],
        "age_tier_matrix": evaluate_all_age_tiers(vis["scores"]),
        "triggered": pol["triggered"],
        "reasoning": reasoning,
        "cache_hit": False,
        "content_hash": img_hash,
        "latency_ms": round(elapsed, 2),
        "tier_resolved": "Tier 3 · Vision Heuristic",
        "engine_mode": "local_vision_heuristic_v1",
        "alternatives": get_safe_alternatives(profile["age"], 3) if pol["verdict"] != "ALLOW" else [],
        "pipeline_trace": build_pipeline_trace(False, False, "Tier 3 · Vision Heuristic", pol["verdict"], elapsed),
    }


@app.post("/api/scan/video")
async def scan_video(req: VideoScanRequest):
    t0 = now_ms()
    profile = get_profile(req.child_id)
    video_id = extract_youtube_id(req.url_or_id)
    if not video_id:
        raise HTTPException(status_code=400, detail="Please enter a valid YouTube URL/ID or select a sample video.")

    content_hash = "vid:" + video_id
    policy_sig = sha256_short(json.dumps(profile["category_overrides"], sort_keys=True), 6)
    extra_sig = sha256_short(req.extra_transcript or "", 6)
    cache_key = f"video:{video_id}:{profile['age_tier']}:{profile['strictness']}:{policy_sig}:{extra_sig}"

    # Check demo metadata quickly for display even on cache hit
    demo_meta = next((d for d in DEMO_VIDEOS if d["id"] == video_id), None)

    if not req.bypass_cache:
        cached = cache_lookup(cache_key)
        if cached:
            elapsed = now_ms() - t0
            title = demo_meta["title"] if demo_meta else f"YouTube Video ({video_id})"
            log_id = log_scan(
                profile, "video", req.source_surface, content_hash, cache_key,
                title, cached["verdict"], cached["confidence"], cached["top_category"],
                cached["language"], True, elapsed, "Tier 0 · Video ID Cache", cached["engine_mode"],
            )
            return {
                "log_id": log_id,
                "modality": "video",
                "video": {
                    "video_id": video_id,
                    "is_demo": bool(demo_meta),
                    "title": title,
                    "channel": demo_meta["channel"] if demo_meta else "Cached YouTube Video",
                    "duration": demo_meta["duration"] if demo_meta else None,
                    "thumbnail_url": None if demo_meta else f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg",
                    "thumbnail_kind": demo_meta["thumbnail_kind"] if demo_meta else None,
                    "transcript_source": "cached",
                },
                "verdict": cached["verdict"],
                "confidence": cached["confidence"],
                "top_category": cached["top_category"],
                "scores": cached["scores"],
                "age_tier_matrix": evaluate_all_age_tiers(cached["scores"]),
                "reasoning": ("Parent override applied: " + (cached["override_note"] or cached["reasoning"])) if cached["human_override"] else cached["reasoning"],
                "language": cached["language"],
                "cache_hit": True,
                "human_override": cached["human_override"],
                "latency_ms": round(elapsed, 2),
                "tier_resolved": "Tier 0 · Video ID Cache",
                "engine_mode": cached["engine_mode"],
                "content_hash": content_hash,
                "alternatives": get_safe_alternatives(profile["age"], 3) if cached["verdict"] != "ALLOW" else [],
                "pipeline_trace": build_pipeline_trace(True, False, "Tier 4 · Multimodal Fusion", cached["verdict"], elapsed),
            }

    meta = await fetch_youtube_metadata(video_id)
    transcript = (req.extra_transcript or "").strip() or meta.get("transcript", "")
    transcript_source = "user_supplied" if (req.extra_transcript or "").strip() else meta.get("transcript_source", "unavailable")

    title_res = score_text_local(f"{meta['title']} — {meta['channel']}")
    tr_res = score_text_local(transcript) if transcript else None
    vis_scores = None
    if meta.get("thumbnail_kind"):
        vis_scores = make_demo_image_scores(meta["thumbnail_kind"])["scores"]
    elif meta.get("thumbnail_analysis"):
        vis_scores = meta["thumbnail_analysis"]["scores"]

    # Optional cloud upgrade over combined metadata + transcript
    engine_mode = "local_multimodal_fusion_v1"
    cloud_reason = None
    combined_text = f"Title: {meta['title']}\nChannel: {meta['channel']}\nTranscript: {transcript[:1600]}"
    cloud_res = await score_text_cloud(combined_text)
    if cloud_res and "_error" not in cloud_res:
        fused = fuse_multimodal_scores(cloud_res["scores"], None, vis_scores)
        engine_mode = f"{cloud_res['engine_mode']}+vision"
        cloud_reason = cloud_res.get("reasoning_override")
    else:
        fused = fuse_multimodal_scores(
            title_res["scores"],
            tr_res["scores"] if tr_res else None,
            vis_scores,
        )

    lang = detect_language(meta["title"] + " " + transcript)
    raw_signals = title_res["matched_signals"] + (tr_res["matched_signals"] if tr_res else [])
    seen_sig = set()
    all_signals = []
    for s in sorted(raw_signals, key=lambda x: -x["weight"]):
        k = (s["category"], normalize_text(s["term"]))
        if k not in seen_sig:
            seen_sig.add(k)
            all_signals.append(s)
    pol = evaluate_policy(fused, profile["age_tier"], profile["strictness"], profile["category_overrides"])
    reasoning = build_reasoning(pol["verdict"], pol["triggered"], all_signals, profile["age_tier"], cloud_reason)

    cache_store(
        cache_key, "video", profile["age_tier"], pol["verdict"], pol["confidence"],
        pol["top_category"], fused, reasoning, lang, engine_mode,
    )
    elapsed = now_ms() - t0
    log_id = log_scan(
        profile, "video", req.source_surface, content_hash, cache_key,
        meta["title"], pol["verdict"], pol["confidence"], pol["top_category"],
        lang, False, elapsed, "Tier 4 · Multimodal Fusion", engine_mode,
    )

    modalities_breakdown = {
        "title_channel": {
            "weight": "35%" if (tr_res and vis_scores) else ("42%" if tr_res else "68%"),
            "peak_score": round(max(title_res["scores"].values(), default=0.0), 3),
            "top_category": max(title_res["scores"], key=title_res["scores"].get),
        },
        "transcript_audio": {
            "available": bool(tr_res),
            "source": transcript_source,
            "weight": "45%" if (tr_res and vis_scores) else ("58%" if tr_res else "0%"),
            "peak_score": round(max(tr_res["scores"].values(), default=0.0), 3) if tr_res else None,
            "top_category": max(tr_res["scores"], key=tr_res["scores"].get) if tr_res else None,
        },
        "thumbnail_vision": {
            "available": bool(vis_scores),
            "weight": "20%" if (tr_res and vis_scores) else ("32%" if vis_scores else "0%"),
            "peak_score": round(max(vis_scores.values(), default=0.0), 3) if vis_scores else None,
            "top_category": max(vis_scores, key=vis_scores.get) if vis_scores else None,
        },
    }

    return {
        "log_id": log_id,
        "modality": "video",
        "video": {
            "video_id": video_id,
            "is_demo": meta["is_demo"],
            "title": meta["title"],
            "channel": meta["channel"],
            "duration": meta.get("duration"),
            "thumbnail_url": meta.get("thumbnail_url"),
            "thumbnail_kind": meta.get("thumbnail_kind"),
            "transcript_preview": (transcript[:320] + "…") if len(transcript) > 320 else transcript,
            "transcript_source": transcript_source,
            "summary": meta.get("summary"),
        },
        "modalities_breakdown": modalities_breakdown,
        "verdict": pol["verdict"],
        "confidence": pol["confidence"],
        "top_category": pol["top_category"],
        "scores": fused,
        "age_tier_matrix": evaluate_all_age_tiers(fused),
        "triggered": pol["triggered"],
        "matched_signals": all_signals[:8],
        "reasoning": reasoning,
        "language": lang,
        "cache_hit": False,
        "human_override": False,
        "latency_ms": round(elapsed, 2),
        "tier_resolved": "Tier 4 · Multimodal Fusion",
        "engine_mode": engine_mode,
        "content_hash": content_hash,
        "alternatives": get_safe_alternatives(profile["age"], 3) if pol["verdict"] != "ALLOW" else [],
        "pipeline_trace": build_pipeline_trace(False, False, "Tier 4 · Multimodal Fusion", pol["verdict"], elapsed),
    }


@app.post("/api/scan/audio-text")
async def scan_audio_text(req: AudioTextScanRequest):
    t0 = now_ms()
    profile = get_profile(req.child_id)
    res = await scan_text(TextScanRequest(text=req.transcript, child_id=profile["id"], source_surface=req.source_surface, bypass_cache=req.bypass_cache))
    res["modality"] = "audio"
    res["stt_engine"] = "simulated_transcript (add Groq key for live Whisper)"
    res["transcript"] = req.transcript
    res["label"] = req.label
    res["tier_resolved"] = "Tier 0 · Verdict Cache" if res["cache_hit"] else "Tier 4 · Audio STT + NLP"
    # Update latest log row modality to audio for clean analytics
    with get_conn() as conn:
        conn.execute(
            "UPDATE scan_logs SET modality = 'audio', tier_resolved = ?, preview_label = ? WHERE id = ?",
            (res["tier_resolved"], f"{req.label}: {req.transcript}"[:90], res["log_id"]),
        )
    res["latency_ms"] = round(now_ms() - t0, 2)
    return res


@app.post("/api/scan/audio-file")
async def scan_audio_file(
    file: UploadFile = File(...),
    child_id: Optional[str] = Form(default=None),
):
    data = await file.read()
    if not data:
        raise HTTPException(status_code=400, detail="Empty audio file.")
    if len(data) > 10 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Audio file exceeds 10 MB limit.")
    transcript, err = await transcribe_audio_groq(file.filename or "clip.mp3", data, file.content_type or "audio/mpeg")
    if err or not transcript:
        raise HTTPException(
            status_code=400,
            detail=f"Live audio transcription requires a free Groq API key in Settings (Whisper STT). Detail: {err or 'Empty transcription'}",
        )
    res = await scan_audio_text(AudioTextScanRequest(transcript=transcript, label=file.filename or "Uploaded audio", child_id=child_id))
    res["stt_engine"] = "groq:whisper-large-v3-turbo"
    return res


# ---------------------------------------------------------------------------
# Child Profiles & Screen Time
# ---------------------------------------------------------------------------
@app.get("/api/children")
def api_list_children():
    return list_profiles()


@app.post("/api/children")
def api_create_child(req: ChildCreateRequest):
    tier = age_to_tier(req.age)
    strictness = req.strictness or ({"6-9": "strict", "10-12": "guided", "13-16": "balanced"}[tier])
    cid = "child-" + uuid.uuid4().hex[:8]
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO child_profiles
            (id, name, age, age_tier, strictness, avatar_color, daily_limit_minutes, used_today_minutes, safe_search, category_overrides, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, 0, 1, '{}', ?)
            """,
            (cid, req.name.strip(), req.age, tier, strictness, req.avatar_color, req.daily_limit_minutes, utc_now_iso()),
        )
    return get_profile(cid)


@app.patch("/api/children/{child_id}")
def api_update_child(child_id: str, req: ChildUpdateRequest):
    existing = get_profile(child_id)
    if existing["id"] != child_id:
        raise HTTPException(status_code=404, detail="Child profile not found.")
    age = req.age if req.age is not None else existing["age"]
    tier = age_to_tier(age)
    name = req.name.strip() if req.name is not None else existing["name"]
    strictness = req.strictness if req.strictness in ("strict", "guided", "balanced") else existing["strictness"]
    limit_m = req.daily_limit_minutes if req.daily_limit_minutes is not None else existing["daily_limit_minutes"]
    used_m = req.used_today_minutes if req.used_today_minutes is not None else existing["used_today_minutes"]
    safe_s = (1 if req.safe_search else 0) if req.safe_search is not None else (1 if existing["safe_search"] else 0)
    overrides = req.category_overrides if req.category_overrides is not None else existing["category_overrides"]
    with get_conn() as conn:
        conn.execute(
            """
            UPDATE child_profiles
            SET name=?, age=?, age_tier=?, strictness=?, daily_limit_minutes=?, used_today_minutes=?, safe_search=?, category_overrides=?
            WHERE id=?
            """,
            (name, age, tier, strictness, limit_m, used_m, safe_s, json.dumps(overrides), child_id),
        )
    return get_profile(child_id)


@app.post("/api/children/{child_id}/screen-time")
def api_adjust_screen_time(child_id: str, req: ScreenTimeDeltaRequest):
    existing = get_profile(child_id)
    if existing["id"] != child_id:
        raise HTTPException(status_code=404, detail="Child profile not found.")
    new_used = max(0, min(1440, existing["used_today_minutes"] + req.delta_minutes))
    with get_conn() as conn:
        conn.execute("UPDATE child_profiles SET used_today_minutes = ? WHERE id = ?", (new_used, child_id))
    return get_profile(child_id)


# ---------------------------------------------------------------------------
# Activity Logs & Human-in-the-Loop Feedback
# ---------------------------------------------------------------------------
@app.get("/api/logs")
def api_logs(
    verdict: Optional[str] = Query(default=None),
    modality: Optional[str] = Query(default=None),
    child_id: Optional[str] = Query(default=None),
    limit: int = Query(default=60, ge=1, le=200),
):
    clauses = []
    params: List[Any] = []
    if verdict in ("ALLOW", "WARN", "BLOCK"):
        clauses.append("verdict = ?")
        params.append(verdict)
    if modality in ("text", "image", "video", "audio", "domain", "url"):
        clauses.append("modality = ?")
        params.append(modality)
    if child_id:
        clauses.append("child_id = ?")
        params.append(child_id)
    where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    params.append(limit)
    with get_conn() as conn:
        rows = conn.execute(f"SELECT * FROM scan_logs {where} ORDER BY id DESC LIMIT ?", params).fetchall()
    return [dict(r) for r in rows]


@app.post("/api/logs/{log_id}/feedback")
def api_log_feedback(log_id: int, req: FeedbackRequest):
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM scan_logs WHERE id = ?", (log_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Log entry not found.")
        log = dict(row)
        new_verdict = "ALLOW" if req.action == "OVERRIDDEN_ALLOW" else "BLOCK"
        conn.execute(
            "UPDATE scan_logs SET parent_feedback = ?, verdict = ? WHERE id = ?",
            (req.action, new_verdict, log_id),
        )
        # Update persistent verdict cache so future checks respect parent override
        cache_row = conn.execute("SELECT * FROM verdict_cache WHERE cache_key = ?", (log["cache_key"],)).fetchone()
        scores = json.loads(cache_row["scores_json"]) if cache_row else {c["id"]: 0.05 for c in CATEGORIES}
        if new_verdict == "BLOCK" and log["top_category"] in scores:
            scores[log["top_category"]] = max(scores[log["top_category"]], 0.92)
        conn.execute(
            """
            INSERT INTO verdict_cache
            (cache_key, modality, age_tier, verdict, confidence, top_category, scores_json, reasoning, language, engine_mode, human_override, override_note, hit_count, created_at, updated_at)
            VALUES (?, ?, ?, ?, 0.99, ?, ?, ?, ?, 'parent_override', 1, ?, 0, ?, ?)
            ON CONFLICT(cache_key) DO UPDATE SET
              verdict=excluded.verdict,
              confidence=0.99,
              human_override=1,
              override_note=excluded.override_note,
              engine_mode='parent_override',
              updated_at=excluded.updated_at
            """,
            (
                log["cache_key"], log["modality"], log["age_tier"], new_verdict,
                log["top_category"], json.dumps(scores),
                f"Parent marked as {req.action.replace('_', ' ').lower()}.",
                log["language"], req.note or req.action.replace("_", " ").title(),
                utc_now_iso(), utc_now_iso(),
            ),
        )
        # If domain log, also add to persistent domain_rules
        if log["modality"] == "domain" and log["content_hash"].startswith("dom:"):
            dom = log["content_hash"][4:]
            conn.execute(
                """
                INSERT INTO domain_rules (domain, action, category, source, note, created_at)
                VALUES (?, ?, ?, 'parent', ?, ?)
                ON CONFLICT(domain) DO UPDATE SET action=excluded.action, source='parent', note=excluded.note
                """,
                (dom, new_verdict, log["top_category"], req.note or "Parent feedback override", utc_now_iso()),
            )
    return {"status": "ok", "log_id": log_id, "new_verdict": new_verdict, "feedback": req.action}


@app.get("/api/reports/export.csv")
def export_csv():
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM scan_logs ORDER BY id DESC").fetchall()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["id", "created_at", "child_name", "age_tier", "modality", "surface", "preview", "verdict", "confidence", "top_category", "language", "cache_hit", "latency_ms", "tier_resolved", "engine_mode", "parent_feedback"])
    for r in rows:
        writer.writerow([
            r["id"], r["created_at"], r["child_name"], r["age_tier"], r["modality"], r["source_surface"],
            r["preview_label"], r["verdict"], r["confidence"], r["top_category"], r["language"],
            r["cache_hit"], r["latency_ms"], r["tier_resolved"], r["engine_mode"], r["parent_feedback"] or "",
        ])
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=amanai-activity-report.csv"},
    )


# ---------------------------------------------------------------------------
# Domain Rules (DNS Guard)
# ---------------------------------------------------------------------------
@app.get("/api/domains")
def api_list_domains():
    return list_domain_rules()


@app.post("/api/domains")
def api_add_domain(req: DomainRuleRequest):
    host = extract_domain(req.domain)
    if not host or "." not in host:
        raise HTTPException(status_code=400, detail="Enter a valid domain (e.g., example.com).")
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO domain_rules (domain, action, category, source, note, created_at)
            VALUES (?, ?, ?, 'parent', ?, ?)
            ON CONFLICT(domain) DO UPDATE SET action=excluded.action, category=excluded.category, source='parent', note=excluded.note
            """,
            (host, req.action, req.category, req.note.strip() or f"Added by parent ({req.action})", utc_now_iso()),
        )
    return list_domain_rules()


@app.delete("/api/domains/{rule_id}")
def api_delete_domain(rule_id: int):
    with get_conn() as conn:
        conn.execute("DELETE FROM domain_rules WHERE id = ?", (rule_id,))
    return list_domain_rules()


# ---------------------------------------------------------------------------
# Settings, PIN & Cloud AI Engine Config
# ---------------------------------------------------------------------------
@app.post("/api/auth/verify-pin")
def api_verify_pin(req: PinVerifyRequest):
    expected = get_setting("parent_pin", "1234")
    return {"valid": req.pin.strip() == expected}


@app.get("/api/settings/ai")
def api_get_ai():
    return ai_config.status_dict()


@app.post("/api/settings/ai")
def api_update_ai(req: AIConfigUpdateRequest):
    if req.preferred_mode is not None:
        ai_config.preferred_mode = req.preferred_mode
        set_setting("ai_provider", req.preferred_mode)
    if req.groq_api_key is not None:
        ai_config.groq_api_key = req.groq_api_key.strip()
    if req.groq_model is not None and req.groq_model.strip():
        ai_config.groq_model = req.groq_model.strip()
    if req.cf_account_id is not None:
        ai_config.cf_account_id = req.cf_account_id.strip()
    if req.cf_api_token is not None:
        ai_config.cf_api_token = req.cf_api_token.strip()
    if req.cf_model is not None and req.cf_model.strip():
        ai_config.cf_model = req.cf_model.strip()
    return ai_config.status_dict()


@app.post("/api/cache/clear")
def api_clear_cache():
    with get_conn() as conn:
        conn.execute("DELETE FROM verdict_cache WHERE human_override = 0")
    return {"status": "ok", "message": "Non-override verdict cache cleared."}


# ---------------------------------------------------------------------------
# Serve Built Frontend (SPA)
# ---------------------------------------------------------------------------
STATIC_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "static")
if os.path.isdir(os.path.join(STATIC_DIR, "assets")):
    app.mount("/assets", StaticFiles(directory=os.path.join(STATIC_DIR, "assets")), name="assets")


@app.get("/{full_path:path}")
def serve_spa(full_path: str):
    if full_path.startswith("api/"):
        raise HTTPException(status_code=404, detail="API endpoint not found.")
    static_root = os.path.realpath(STATIC_DIR)
    candidate = os.path.realpath(os.path.join(static_root, full_path))
    if full_path and candidate.startswith(static_root + os.sep) and os.path.isfile(candidate):
        return FileResponse(candidate)
    index_file = os.path.join(static_root, "index.html")
    if os.path.isfile(index_file):
        return FileResponse(index_file, headers={"Cache-Control": "no-store"})
    return {"message": "AMANAI API is running. Build the frontend to serve the UI."}
