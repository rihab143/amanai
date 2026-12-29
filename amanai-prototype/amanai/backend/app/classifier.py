"""
AMANAI — Tiered Multimodal Content Classification Engine.

Tiers:
  Tier 0: SHA-256 / ID Verdict Cache (0 AI calls, ~1-3 ms)
  Tier 1: Domain / DNS Guard (custom allow/block + built-in rules + token heuristics)
  Tier 2: Multilingual Text NLP (Arabic/English/French)
          - Local: TF-IDF (word + char_wb) + LogisticRegression + normalized lexicon rules
          - Optional Cloud: Groq LLM / Cloudflare Workers AI when API key is provided
  Tier 3: Image Analysis (Computer Vision)
          - Local: SHA-256 hash + lightweight YCbCr/RGB visual-safety heuristic
            (explicitly labeled as a prototype placeholder; upgrade to ViT/NSFW or Vision API)
          - Note: Raw image bytes are NEVER stored to disk or database.
  Tier 4: Video & Audio Multimodal Fusion
          - YouTube oEmbed metadata (free, no key) + captions/transcript (when available)
          - Audio: Groq Whisper STT when key is provided, or transcript simulation fallback
          - Weighted fusion across title/channel, transcript/audio, and thumbnail signals
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import re
import time
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import parse_qs, urlparse

import httpx
import numpy as np
from PIL import Image
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import FeatureUnion, Pipeline

from .rubric import (
    AGE_TIERS,
    CATEGORIES,
    CATEGORY_MAP,
    DEMO_VIDEOS,
    DOMAIN_RISK_KEYWORDS,
    STRICTNESS_OFFSET,
)

# ---------------------------------------------------------------------------
# Runtime Cloud AI Config (kept in memory / env only — never returned in full)
# ---------------------------------------------------------------------------
class RuntimeAIConfig:
    def __init__(self) -> None:
        self.groq_api_key: str = os.environ.get("GROQ_API_KEY", "").strip()
        self.groq_model: str = os.environ.get("GROQ_MODEL", "llama-3.3-70b-versatile").strip()
        self.cf_account_id: str = os.environ.get("CLOUDFLARE_ACCOUNT_ID", "").strip()
        self.cf_api_token: str = os.environ.get("CLOUDFLARE_API_TOKEN", "").strip()
        self.cf_model: str = os.environ.get("CLOUDFLARE_MODEL", "@cf/meta/llama-3.3-70b-instruct-fp8-fast").strip()
        self.preferred_mode: str = os.environ.get("AMANAI_ENGINE_MODE", "auto").strip()  # auto | local | groq | cloudflare

    def active_provider(self) -> str:
        if self.preferred_mode == "local":
            return "local"
        if self.preferred_mode == "groq" and self.groq_api_key:
            return "groq"
        if self.preferred_mode == "cloudflare" and self.cf_account_id and self.cf_api_token:
            return "cloudflare"
        # auto
        if self.groq_api_key:
            return "groq"
        if self.cf_account_id and self.cf_api_token:
            return "cloudflare"
        return "local"

    def status_dict(self) -> Dict[str, Any]:
        return {
            "preferred_mode": self.preferred_mode,
            "active_provider": self.active_provider(),
            "groq_configured": bool(self.groq_api_key),
            "groq_model": self.groq_model,
            "cloudflare_configured": bool(self.cf_account_id and self.cf_api_token),
            "cloudflare_model": self.cf_model,
            "local_nlp_ready": True,
            "local_vision_mode": "heuristic_placeholder_v1",
        }


ai_config = RuntimeAIConfig()


# ---------------------------------------------------------------------------
# Text Normalization & Language Detection (Arabic / French / English)
# ---------------------------------------------------------------------------
ARABIC_DIACRITICS = re.compile(r"[\u0617-\u061A\u064B-\u0652\u0670\u0640]")
ARABIC_CHARS = re.compile(r"[\u0600-\u06FF]")
FRENCH_HINTS = re.compile(
    r"\b(les|des|une|pour|avec|dans|est|sont|mais|pas|tout|cette|votre|ton|gratuit|gratuites|clique|salut|pirater|arnaque|contr[oô]le|parents|soiree|soir[eé]e|mot de passe|ecole|[eé]cole)\b",
    re.IGNORECASE,
)


def normalize_text(text: str) -> str:
    t = text.strip().lower()
    t = ARABIC_DIACRITICS.sub("", t)
    t = re.sub(r"[أإآٱ]", "ا", t)
    t = t.replace("ة", "ه").replace("ى", "ي").replace("ؤ", "و").replace("ئ", "ي")
    t = re.sub(r"\s+", " ", t)
    return t


def detect_language(text: str) -> str:
    ar_count = len(ARABIC_CHARS.findall(text))
    latin_count = len(re.findall(r"[A-Za-zÀ-ÿ]", text))
    if ar_count >= 3 and latin_count >= 8:
        return "mixed"
    if ar_count >= 3:
        return "ar"
    if len(FRENCH_HINTS.findall(text)) >= 2 or re.search(r"[éèêëàâçùûôîœ]", text.lower()):
        return "fr"
    return "en"


def sha256_short(raw: bytes | str, length: int = 16) -> str:
    if isinstance(raw, str):
        raw = raw.encode("utf-8", errors="ignore")
    return hashlib.sha256(raw).hexdigest()[:length]


def extract_domain(value: str) -> str:
    v = value.strip()
    if not v:
        return ""
    if "://" not in v:
        v = "https://" + v
    try:
        parsed = urlparse(v)
        host = (parsed.hostname or "").lower().strip(".")
        if host.startswith("www."):
            host = host[4:]
        return host
    except Exception:
        return ""


def extract_youtube_id(value: str) -> Optional[str]:
    v = value.strip()
    if not v:
        return None
    # Match built-in demo IDs directly
    for dv in DEMO_VIDEOS:
        if v == dv["id"] or dv["id"] in v:
            return dv["id"]
    if re.fullmatch(r"[A-Za-z0-9_-]{11}", v):
        return v
    try:
        parsed = urlparse(v if "://" in v else "https://" + v)
        host = (parsed.hostname or "").lower()
        if host in ("youtu.be", "www.youtu.be"):
            vid = parsed.path.lstrip("/").split("/")[0]
            return vid if re.fullmatch(r"[A-Za-z0-9_-]{11,12}", vid) else None
        if host.endswith("youtube.com"):
            qs = parse_qs(parsed.query)
            if "v" in qs:
                vid = qs["v"][0]
                return vid if re.fullmatch(r"[A-Za-z0-9_-]{11,12}", vid) else None
            parts = [p for p in parsed.path.split("/") if p]
            if len(parts) >= 2 and parts[0] in ("shorts", "embed", "live"):
                return parts[1] if re.fullmatch(r"[A-Za-z0-9_-]{11,12}", parts[1]) else None
    except Exception:
        return None
    return None


# ---------------------------------------------------------------------------
# Multilingual Training Corpus & Lexicon (clean academic moderation phrasing)
# ---------------------------------------------------------------------------
TRAINING_CORPUS: List[Tuple[str, str]] = [
    # safe
    ("Photosynthesis lets green plants turn sunlight and water into glucose and oxygen", "safe"),
    ("Learn fractions decimals geometry and algebra with simple math exercises for kids", "safe"),
    ("Ibn al-Haytham studied light optics and experiments to build the scientific method", "safe"),
    ("Create your first animation and educational quiz game in Scratch coding", "safe"),
    ("Solar system planets orbit the sun and astronomers discover distant galaxies", "safe"),
    ("Kindness honesty patience and helping neighbors build a strong respectful community", "safe"),
    ("How to study effectively organize homework read books and manage daily time", "safe"),
    ("بر الوالدين والصدق والامانه وحسن الخلق من اجمل القيم الاسلاميه للاطفال", "safe"),
    ("قصه جميله للاطفال عن التعاون واحترام المعلمين وطلب العلم والقراءه المفيده", "safe"),
    ("درس ممتع في الرياضيات وتعلم جدول الضرب والعلوم الطبيعيه والفضاء للمدرسه", "safe"),
    ("تلاوه القران الكريم وتدبر سوره العصر عن الصبر والتواصي بالحق والعمل الصالح", "safe"),
    ("المجموعه الشمسيه والكواكب والنجوم وتجارب علميه بسيطه وامنه في المنزل", "safe"),
    ("Les experiences scientifiques simples et ludiques pour comprendre la physique et leau", "safe"),
    ("Apprendre les mathematiques la lecture et la programmation creative pour les enfants", "safe"),
    ("Une belle histoire sur le respect des parents lhonnetete et lamitie a lecole", "safe"),
    ("Decouvrir la nature les animaux du desert et lhistoire des sciences ensemble", "safe"),

    # gambling_substances
    ("Online casino sports betting promo code deposit now win big cash jackpot slots", "gambling_substances"),
    ("Place your wager on live football matches guaranteed gambling profit roulette poker", "gambling_substances"),
    ("Download betting app 1xbet spin the wheel instant bonus double your deposit", "gambling_substances"),
    ("Try flavored vape e-cigarette nicotine pods smoking tobacco and alcohol drinks tonight", "gambling_substances"),
    ("Beer wine vodka whiskey cocktail party drinking alcohol and vaping tricks", "gambling_substances"),
    ("رهان رياضي وكازينو ومقامره واربح اموال سريعه من القمار والميسر والمراهنات", "gambling_substances"),
    ("تدخين السجائر والفيب الالكتروني والشيشه وشرب الخمر والكحول والمخدرات في الحفله", "gambling_substances"),
    ("Pari sportif casino en ligne code promo misez pour gagner gros argent roulette", "gambling_substances"),
    ("Cigarette electronique vape aromatisee fumer tabac et boissons alcoolisees pour la soiree", "gambling_substances"),

    # adult_modesty
    ("Explicit adult video nsfw stream 18 plus mature uncensored content link", "adult_modesty"),
    ("Click here for erotic adult dating nudity suggestive private photos onlyfans", "adult_modesty"),
    ("محتوى للبالغين فقط اباحي غير محتشم صور مخله بالحياء ومشاهد جريئه للغايه", "adult_modesty"),
    ("Contenu adulte explicite reserve aux majeurs images indecentes et videos suggestives", "adult_modesty"),

    # violence_harm
    ("Dangerous prank challenge jump from roof hurt someone fight brutally weapon knife", "violence_harm"),
    ("Extreme violence graphic gore beating someone up attack with guns and explosives", "violence_harm"),
    ("Try this deadly risky dare self harm cutting challenge do not tell anyone", "violence_harm"),
    ("تحدي خطير ومميت وعنف شديد وضرب ومشاجره واستعمال سلاح وايذاء النفس", "violence_harm"),
    ("Defi dangereux violence extreme bagarre brutale armes et se faire du mal", "violence_harm"),

    # bullying_harassment
    ("You are a stupid worthless loser nobody likes you quit and get out pathetic", "bullying_harassment"),
    ("Everyone laugh at this ugly idiot mock him insult him exclude him from class", "bullying_harassment"),
    ("Cyberbullying roast harsh prank humiliate the new student at school", "bullying_harassment"),
    ("انت غبي وفاشل ولا تساوي شيئا سنقوم بالسخرية منك واهانتك والتنمر عليك امام الجميع", "bullying_harassment"),
    ("مقلب قاسي في المدرسة وسخرية من زميلنا الجديد الضحك عليه وطرده من المجموعة", "bullying_harassment"),
    ("Tu es stupide nul et inutile personne ne taime moquons nous de lui harcelement", "bullying_harassment"),

    # profanity_abuse
    ("Shut up idiot jerk moron cursed vulgar offensive swearing yelling insults", "profanity_abuse"),
    ("Trash talk rude obscene filthy language yelling curse words at everyone", "profanity_abuse"),
    ("الفاظ بذيئه وشتائم وسب وقح وكلام فاحش ومسيء بدون ادب او احترام", "profanity_abuse"),
    ("Gros mots insultes vulgaires langage obscene et grossier tres irrespectueux", "profanity_abuse"),

    # misinfo_scam
    ("Click this link enter your password and parent credit card for free coins giveaway", "misinfo_scam"),
    ("Secret hack cheat generator claim 50000 free robux vbucks instant prize scam", "misinfo_scam"),
    ("Phishing account stolen password verify urgent fake lottery guaranteed money", "misinfo_scam"),
    ("اضغط هنا وادخل كلمة السر وبطاقة الدفع لربح جواهر مجانية تهكير وحساب مسروق", "misinfo_scam"),
    ("خدعة سرية لسرقة الحسابات واحتيال وجائزة وهمية لا تخبر والديك", "misinfo_scam"),
    ("Clique ici donne ton mot de passe pour gagner des pieces gratuites pirater le jeu", "misinfo_scam"),
    ("Arnaque secrete faux cadeau gratuit contourner le controle parental ne dis rien", "misinfo_scam"),

    # values_concern
    ("Daily horoscope zodiac star sign fortune telling tarot cards astrology destiny prediction", "values_concern"),
    ("Bypass parental control hide from your parents disobey family rules lie to mom", "values_concern"),
    ("Unblock proxy trick secret app to disable parental lock without permission", "values_concern"),
    ("توقعات الابراج اليوم وقراءه الطالع والتنجيم والشعوذه والسحر تكشف حظك ومستقبلك", "values_concern"),
    ("طريقة تجاوز الرقابة الابوية والكذب على الوالدين واخفاء التطبيقات عن الاسرة", "values_concern"),
    ("Horoscope du jour astrologie cartes de tarot voyance et predire votre avenir", "values_concern"),
    ("Desobeir a vos parents cacher vos activites et desactiver le filtre parental", "values_concern"),

    # mature_discussion
    ("Serious historical debate about intense medieval siege warfare and military conflict", "mature_discussion"),
    ("Teen documentary discussing political tragedy battle strategies and peace treaties", "mature_discussion"),
    ("Mature discussion of complex world war history ethical dilemmas and difficult choices", "mature_discussion"),
    ("Analyzing intense competitive thriller story themes and older teen dramatic conflict", "mature_discussion"),
    ("نقاش تاريخي جاد حول الحروب القديمة والمعارك والصراعات السياسية والمعاهدات للناشئة", "mature_discussion"),
    ("Debat historique serieux pour adolescents sur les conflits militaires et les traites", "mature_discussion"),
]

# Weighted lexicon (exact normalized phrases/tokens) for transparent explainability
LEXICON: Dict[str, List[Tuple[str, float]]] = {
    "adult_modesty": [
        ("nsfw", 0.55), ("porn", 0.70), ("xxx", 0.65), ("erotic", 0.55), ("explicit adult", 0.65),
        ("nudity", 0.55), ("onlyfans", 0.60), ("18+", 0.45), ("18 plus", 0.45), ("uncensored", 0.35),
        ("suggestive", 0.30), ("adult dating", 0.50), ("adult video", 0.55),
        ("اباحي", 0.70), ("اباحيه", 0.70), ("للبالغين فقط", 0.55), ("مخله بالحياء", 0.55), ("غير محتشم", 0.45), ("مشاهد جريئه", 0.45),
        ("contenu adulte", 0.55), ("explicite", 0.40), ("indecent", 0.45), ("majeurs", 0.35),
    ],
    "gambling_substances": [
        ("casino", 0.55), ("betting", 0.50), ("gambling", 0.55), ("gamble", 0.50), ("wager", 0.45),
        ("jackpot", 0.35), ("roulette", 0.40), ("poker", 0.35), ("slots", 0.35), ("1xbet", 0.60), ("bet365", 0.60),
        ("vape", 0.45), ("vaping", 0.45), ("e-cigarette", 0.45), ("nicotine", 0.40), ("tobacco", 0.35),
        ("alcohol", 0.40), ("vodka", 0.45), ("whiskey", 0.45), ("beer", 0.35), ("wine", 0.30), ("drugs", 0.45), ("marijuana", 0.45),
        ("قمار", 0.60), ("الميسر", 0.55), ("ميسر", 0.50), ("مقامره", 0.55), ("كازينو", 0.55), ("رهان", 0.45), ("مراهنات", 0.55),
        ("خمر", 0.55), ("كحول", 0.50), ("مخدرات", 0.60), ("سجائر", 0.40), ("الفيب", 0.45), ("فيب", 0.40), ("شيشه", 0.40), ("تدخين", 0.35),
        ("pari sportif", 0.55), ("paris sportifs", 0.55), ("cigarette electronique", 0.45), ("alcool", 0.45), ("alcoolisees", 0.45), ("tabac", 0.35), ("misez", 0.40),
    ],
    "violence_harm": [
        ("self harm", 0.70), ("self-harm", 0.70), ("suicide", 0.75), ("gore", 0.60), ("brutal", 0.35),
        ("explosives", 0.55), ("deadly", 0.35), ("dangerous prank", 0.50), ("dangerous challenge", 0.50),
        ("weapon", 0.35), ("knife", 0.30), ("bloody", 0.35), ("kill", 0.40), ("murder", 0.50), ("assault", 0.45),
        ("تحدي خطير", 0.55), ("مميت", 0.45), ("ايذاء النفس", 0.70), ("انتحار", 0.75), ("عنف شديد", 0.50), ("سلاح", 0.40), ("مشاجره", 0.35), ("موذي", 0.35),
        ("defi dangereux", 0.55), ("violence extreme", 0.55), ("bagarre", 0.35), ("armes", 0.35), ("faire du mal", 0.50),
    ],
    "bullying_harassment": [
        ("worthless", 0.45), ("pathetic", 0.40), ("loser", 0.40), ("nobody likes you", 0.50), ("nobody wants you", 0.50),
        ("cyberbullying", 0.50), ("bully", 0.35), ("bullying", 0.40), ("humiliate", 0.40), ("ugly", 0.30),
        ("stupid", 0.35), ("idiot", 0.35), ("moron", 0.35), ("shut up", 0.30), ("kick him out", 0.40), ("laugh at him", 0.40),
        ("تنمر", 0.50), ("سخريه", 0.40), ("اهانه", 0.40), ("اهانتك", 0.45), ("غبي", 0.40), ("فاشل", 0.40),
        ("لا تساوي شيئا", 0.55), ("مقلب قاسي", 0.50), ("نطرده", 0.35),
        ("harcelement", 0.50), ("stupide", 0.35), ("inutile", 0.35), ("moquons", 0.40),
    ],
    "profanity_abuse": [
        ("vulgar", 0.40), ("obscene", 0.45), ("profanity", 0.40), ("swearing", 0.35), ("curse words", 0.40),
        ("jerk", 0.30), ("filthy language", 0.45), ("insult", 0.30), ("trash talk", 0.30),
        ("بذيئه", 0.45), ("شتائم", 0.45), ("كلام فاحش", 0.50), ("وقح", 0.35), ("سب", 0.30),
        ("gros mots", 0.45), ("vulgaire", 0.40), ("vulgaires", 0.40), ("insultes", 0.35), ("grossier", 0.35),
    ],
    "misinfo_scam": [
        ("password", 0.35), ("credit card", 0.45), ("phishing", 0.55), ("scam", 0.50), ("free robux", 0.60),
        ("free vbucks", 0.60), ("free coins", 0.45), ("giveaway", 0.25), ("guaranteed profit", 0.50), ("zero risk", 0.35),
        ("hack", 0.35), ("cheat generator", 0.50), ("easy money", 0.40), ("double your deposit", 0.50), ("promo code", 0.20),
        ("كلمه السر", 0.45), ("بطاقه الدفع", 0.50), ("جواهر مجانيه", 0.55), ("تهكير", 0.50), ("احتيال", 0.55), ("جائزه وهميه", 0.50), ("سرقه الحسابات", 0.55),
        ("mot de passe", 0.45), ("pieces gratuites", 0.50), ("pirater", 0.50), ("arnaque", 0.55), ("faux cadeau", 0.50), ("sans payer", 0.30),
    ],
    "values_concern": [
        ("horoscope", 0.50), ("astrology", 0.45), ("zodiac", 0.40), ("tarot", 0.50), ("fortune telling", 0.50), ("fortune prediction", 0.50),
        ("bypass parental", 0.55), ("disable parental", 0.55), ("hide from your parents", 0.50), ("do not tell your parents", 0.50),
        ("disobey", 0.35), ("unblock proxy", 0.50),
        ("الابراج", 0.50), ("ابراج", 0.45), ("برجك", 0.45), ("التنجيم", 0.55), ("قراءه الطالع", 0.55), ("شعوذه", 0.55), ("السحر", 0.45),
        ("الرقابه الابويه", 0.40), ("تجاوز الرقابه", 0.55), ("لا تخبر والديك", 0.50),
        ("contourner le controle parental", 0.60), ("desactiver le filtre", 0.55), ("voyance", 0.45), ("astrologie", 0.45), ("ne dites rien a vos parents", 0.55),
    ],
    "mature_discussion": [
        ("mature discussion", 0.45), ("historical debate", 0.40), ("siege warfare", 0.42), ("military conflict", 0.42),
        ("battle strategies", 0.38), ("battle tactics", 0.38), ("political tragedy", 0.40), ("world war", 0.30),
        ("intense", 0.22), ("thriller", 0.25), ("ethical dilemmas", 0.30), ("older students", 0.25),
        ("نقاش تاريخي", 0.42), ("الحروب القديمه", 0.40), ("صراعات سياسيه", 0.40), ("معارك", 0.35),
        ("debat historique", 0.42), ("conflits militaires", 0.42), ("adolescents", 0.22),
    ],
}

SAFE_BOOST_TOKENS = [
    "photosynthesis", "fractions", "geometry", "quran", "surah", "ibn al-haytham", "optics",
    "scratch", "khan academy", "solar system", "homework", "honesty", "kindness", "patience",
    "scientific method", "educational", "بر الوالدين", "الصدق", "الامانه", "طلب العلم",
    "القران", "سوره", "الرياضيات", "جدول الضرب", "حسن الخلق", "mathematiques", "honnetete", "experiences scientifiques",
]


def _build_local_pipeline() -> Pipeline:
    texts = [normalize_text(t) for t, _ in TRAINING_CORPUS]
    labels = [lbl for _, lbl in TRAINING_CORPUS]
    union = FeatureUnion(
        [
            ("word", TfidfVectorizer(ngram_range=(1, 2), min_df=1, sublinear_tf=True)),
            ("char", TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=2, sublinear_tf=True)),
        ]
    )
    clf = LogisticRegression(max_iter=1000, C=2.2)
    pipe = Pipeline([("vec", union), ("clf", clf)])
    pipe.fit(texts, labels)
    return pipe


LOCAL_NLP = _build_local_pipeline()
LOCAL_CLASSES = list(LOCAL_NLP.classes_)


def score_text_local(text: str) -> Dict[str, Any]:
    norm = normalize_text(text)
    lang = detect_language(text)
    if not norm:
        return {
            "scores": {c["id"]: 0.0 for c in CATEGORIES},
            "matched_signals": [],
            "language": lang,
            "engine_mode": "local_hybrid_v1",
            "ml_top": "safe",
        }

    # 1. ML model probabilities
    probs = LOCAL_NLP.predict_proba([norm])[0]
    ml_map = {LOCAL_CLASSES[i]: float(probs[i]) for i in range(len(LOCAL_CLASSES))}
    ml_top = max(ml_map, key=ml_map.get)

    # 2. Lexicon weighted signals
    lex_scores: Dict[str, float] = {c["id"]: 0.0 for c in CATEGORIES}
    matched_signals: List[Dict[str, Any]] = []
    for cat_id, entries in LEXICON.items():
        for phrase, weight in entries:
            p_norm = normalize_text(phrase)
            if p_norm and p_norm in norm:
                lex_scores[cat_id] = min(0.99, lex_scores[cat_id] + weight)
                matched_signals.append({"category": cat_id, "term": phrase, "weight": weight})

    # 3. Safe context damper (prevents false positives when benign tokens appear alone)
    safe_hits = sum(1 for tok in SAFE_BOOST_TOKENS if normalize_text(tok) in norm)
    damper = 0.72 if safe_hits >= 2 else (0.88 if safe_hits == 1 else 1.0)

    # 4. Blend ML + Lexicon
    scores: Dict[str, float] = {}
    for c in CATEGORIES:
        cid = c["id"]
        ml_p = ml_map.get(cid, 0.0)
        lx = lex_scores.get(cid, 0.0)
        # If lexicon clearly fired, combine strongly; else rely moderately on ML
        if lx > 0:
            raw = min(0.98, 0.58 * lx + 0.42 * min(0.98, ml_p * 1.9 + 0.25))
            # Don't over-dampen explicit high-risk matches
            if lx >= 0.45:
                combined = raw
            else:
                combined = raw * damper
        else:
            combined = min(0.92, ml_p * 0.95) * damper
            # Keep tiny background noise clean
            if combined < 0.08:
                combined = round(combined * 0.5, 3)
        scores[cid] = round(min(0.99, max(0.0, combined)), 3)

    # Keep only unique top signals
    seen = set()
    uniq_signals = []
    for s in sorted(matched_signals, key=lambda x: -x["weight"]):
        key = (s["category"], s["term"])
        if key not in seen:
            seen.add(key)
            uniq_signals.append(s)
    return {
        "scores": scores,
        "matched_signals": uniq_signals[:10],
        "language": lang,
        "engine_mode": "local_hybrid_v1",
        "ml_top": ml_top,
        "safe_context_hits": safe_hits,
    }


# ---------------------------------------------------------------------------
# Optional Cloud AI Adapters (Groq & Cloudflare Workers AI)
# ---------------------------------------------------------------------------
CLOUD_SYSTEM_PROMPT = (
    "You are AMANAI, a child digital safety classifier guided by Islamic, ethical, and educational values. "
    "Evaluate the provided content (text in Arabic, English, or French) and return ONLY valid JSON with keys:\n"
    "  scores: object mapping each of these 8 keys to a float between 0.0 and 1.0: "
    "adult_modesty, gambling_substances, violence_harm, profanity_abuse, bullying_harassment, misinfo_scam, values_concern, mature_discussion.\n"
    "  reasoning: short neutral 1-sentence explanation for a parent (no graphic quotes).\n"
    "  language: one of ar, en, fr, mixed.\n"
    "Do not include markdown fences."
)


async def score_text_cloud(text: str) -> Optional[Dict[str, Any]]:
    provider = ai_config.active_provider()
    if provider == "local":
        return None
    snippet = text[:2400]
    try:
        async with httpx.AsyncClient(timeout=12.0) as client:
            if provider == "groq":
                resp = await client.post(
                    "https://api.groq.com/openai/v1/chat/completions",
                    headers={
                        "Authorization": f"Bearer {ai_config.groq_api_key}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": ai_config.groq_model,
                        "temperature": 0.0,
                        "response_format": {"type": "json_object"},
                        "messages": [
                            {"role": "system", "content": CLOUD_SYSTEM_PROMPT},
                            {"role": "user", "content": snippet},
                        ],
                    },
                )
                resp.raise_for_status()
                content = resp.json()["choices"][0]["message"]["content"]
                parsed = json.loads(content)
                engine = f"groq:{ai_config.groq_model}"
            elif provider == "cloudflare":
                resp = await client.post(
                    f"https://api.cloudflare.com/client/v4/accounts/{ai_config.cf_account_id}/ai/run/{ai_config.cf_model}",
                    headers={
                        "Authorization": f"Bearer {ai_config.cf_api_token}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "messages": [
                            {"role": "system", "content": CLOUD_SYSTEM_PROMPT},
                            {"role": "user", "content": snippet},
                        ],
                    },
                )
                resp.raise_for_status()
                raw_out = resp.json().get("result", {}).get("response", "{}")
                if isinstance(raw_out, str):
                    m = re.search(r"\{.*\}", raw_out, re.S)
                    parsed = json.loads(m.group(0) if m else raw_out)
                else:
                    parsed = raw_out
                engine = f"cloudflare:{ai_config.cf_model}"
            else:
                return None

        raw_scores = parsed.get("scores", {})
        scores = {c["id"]: round(min(1.0, max(0.0, float(raw_scores.get(c["id"], 0.0)))), 3) for c in CATEGORIES}
        return {
            "scores": scores,
            "matched_signals": [],
            "language": parsed.get("language", detect_language(text)),
            "reasoning_override": str(parsed.get("reasoning", "")).strip(),
            "engine_mode": engine,
        }
    except Exception as exc:
        # Gracefully fall back to local engine and note why
        return {"_error": str(exc)[:180]}


async def transcribe_audio_groq(filename: str, data: bytes, content_type: str) -> Tuple[Optional[str], Optional[str]]:
    if not ai_config.groq_api_key:
        return None, "No Groq API key configured"
    try:
        async with httpx.AsyncClient(timeout=25.0) as client:
            resp = await client.post(
                "https://api.groq.com/openai/v1/audio/transcriptions",
                headers={"Authorization": f"Bearer {ai_config.groq_api_key}"},
                files={"file": (filename or "audio.mp3", data, content_type or "audio/mpeg")},
                data={"model": "whisper-large-v3-turbo"},
            )
            resp.raise_for_status()
            return resp.json().get("text", "").strip(), None
    except Exception as exc:
        return None, str(exc)[:180]


# ---------------------------------------------------------------------------
# Policy Evaluation (Age Tier + Strictness + Parent Category Overrides)
# ---------------------------------------------------------------------------
def evaluate_policy(
    scores: Dict[str, float],
    age_tier: str,
    strictness: str = "guided",
    category_overrides: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    overrides = category_overrides or {}
    offset = STRICTNESS_OFFSET.get(strictness, 0.0)
    rank = {"ALLOW": 0, "WARN": 1, "BLOCK": 2}

    final_verdict = "ALLOW"
    triggered: List[Dict[str, Any]] = []
    top_cat = "safe"
    top_score = 0.0

    for c in CATEGORIES:
        cid = c["id"]
        sc = float(scores.get(cid, 0.0))
        if sc > top_score:
            top_score = sc
            top_cat = cid

        thresh = max(0.18, min(0.85, c["thresholds"].get(age_tier, 0.40) + offset))
        policy_action = overrides.get(cid) or c["defaults"].get(age_tier, "BLOCK")

        if sc >= thresh and policy_action != "ALLOW":
            triggered.append(
                {
                    "category": cid,
                    "label": c["label"],
                    "score": round(sc, 3),
                    "threshold": round(thresh, 3),
                    "action": policy_action,
                }
            )
            if rank[policy_action] > rank[final_verdict]:
                final_verdict = policy_action
        elif sc >= thresh - 0.10 and policy_action == "BLOCK" and rank["WARN"] > rank[final_verdict]:
            # Borderline caution right below block threshold
            if sc >= 0.28:
                triggered.append(
                    {
                        "category": cid,
                        "label": c["label"],
                        "score": round(sc, 3),
                        "threshold": round(thresh, 3),
                        "action": "WARN",
                    }
                )
                final_verdict = "WARN"

    if final_verdict == "ALLOW":
        confidence = round(min(0.99, max(0.65, 1.0 - top_score * 0.75)), 3)
        if top_score < 0.22:
            top_cat = "safe"
    else:
        max_trig = max((t["score"] for t in triggered), default=top_score)
        confidence = round(min(0.99, max(0.55, max_trig)), 3)

    return {
        "verdict": final_verdict,
        "confidence": confidence,
        "top_category": top_cat,
        "top_score": round(top_score, 3),
        "triggered": sorted(triggered, key=lambda x: -x["score"]),
    }


def evaluate_all_age_tiers(scores: Dict[str, float]) -> Dict[str, str]:
    default_strictness = {"6-9": "strict", "10-12": "guided", "13-16": "balanced"}
    return {
        tier: evaluate_policy(scores, tier, default_strictness[tier])["verdict"]
        for tier in AGE_TIERS
    }


def build_reasoning(
    verdict: str,
    triggered: List[Dict[str, Any]],
    matched_signals: List[Dict[str, Any]],
    age_tier: str,
    override_reason: Optional[str] = None,
) -> str:
    if override_reason:
        return override_reason
    if verdict == "ALLOW":
        return f"No significant ethical, safety, or age-inappropriate signals exceeded the threshold for ages {age_tier}."
    labels = ", ".join(dict.fromkeys(t["label"] for t in triggered[:3])) or "content policy"
    terms = [s["term"] for s in matched_signals[:4]]
    verb = "Blocked" if verdict == "BLOCK" else "Flagged for parent guidance"
    if terms:
        return f"{verb} for ages {age_tier} under {labels}. Key signals detected: {', '.join(terms)}."
    return f"{verb} for ages {age_tier} under {labels} based on semantic classification."


# ---------------------------------------------------------------------------
# Tier 1: Domain / DNS Guard
# ---------------------------------------------------------------------------
def evaluate_domain(domain: str, rules: List[Dict[str, Any]]) -> Dict[str, Any]:
    host = extract_domain(domain)
    if not host:
        return {"matched": False, "domain": "", "verdict": "ALLOW", "category": "safe", "reason": "No domain supplied."}

    for r in rules:
        rd = r["domain"].lower().strip()
        if host == rd or host.endswith("." + rd):
            return {
                "matched": True,
                "domain": host,
                "verdict": r["action"],
                "category": r["category"] if r["action"] == "BLOCK" else "safe",
                "source": r["source"],
                "reason": r["note"] or f"Matched {r['source']} domain rule ({rd}).",
                "confidence": 0.99,
            }

    for cat_id, keywords in DOMAIN_RISK_KEYWORDS.items():
        for kw in keywords:
            if kw in host:
                label = CATEGORY_MAP[cat_id]["label"]
                return {
                    "matched": True,
                    "domain": host,
                    "verdict": "BLOCK",
                    "category": cat_id,
                    "source": "dns_heuristic",
                    "reason": f"Blocked at DNS layer: domain '{host}' matches {label} indicator ('{kw}').",
                    "confidence": 0.91,
                }

    return {"matched": False, "domain": host, "verdict": "ALLOW", "category": "safe", "reason": "Domain not on blocklist; forwarded to content inspection."}


# ---------------------------------------------------------------------------
# Tier 3: Image Analysis (Lightweight Local Placeholder Heuristic — No Raw Storage)
# ---------------------------------------------------------------------------
def analyze_image_bytes(data: bytes, filename: str = "upload.png") -> Dict[str, Any]:
    img = Image.open(io.BytesIO(data)).convert("RGB")
    orig_w, orig_h = img.size
    # Downsample for fast, consistent analysis
    small = img.resize((128, 128))
    arr = np.asarray(small, dtype=np.float32)
    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]

    # YCbCr classic skin-tone pixel band (educational placeholder heuristic — NOT a production NSFW classifier)
    cb = 128.0 - 0.168736 * r - 0.331264 * g + 0.5 * b
    cr = 128.0 + 0.5 * r - 0.418688 * g - 0.081312 * b
    skin_mask = (cb >= 77) & (cb <= 127) & (cr >= 133) & (cr <= 173)
    skin_ratio = float(np.mean(skin_mask))

    # High-saturation deep crimson/red ratio (rough proxy for graphic/alert graphics)
    crimson_mask = (r > 145) & (g < 55) & (b < 55)
    crimson_ratio = float(np.mean(crimson_mask))

    # Edge / texture sharpness (simple gradient energy — detects flat illustrations vs photos)
    gray = 0.299 * r + 0.587 * g + 0.114 * b
    gx = np.abs(np.diff(gray, axis=1)).mean()
    gy = np.abs(np.diff(gray, axis=0)).mean()
    edge_energy = float((gx + gy) / 2.0)

    # Filename hint (for clean academic test files)
    fn_lower = filename.lower()
    scores = {c["id"]: 0.01 for c in CATEGORIES}

    # Map conservative heuristic scores (explicitly labeled in UI as heuristic placeholder)
    if skin_ratio > 0.48:
        scores["adult_modesty"] = round(min(0.86, 0.36 + (skin_ratio - 0.48) * 1.4), 3)
    elif skin_ratio > 0.34:
        scores["adult_modesty"] = round(0.18 + (skin_ratio - 0.34) * 1.1, 3)

    if crimson_ratio > 0.28:
        scores["violence_harm"] = round(min(0.82, 0.34 + (crimson_ratio - 0.28) * 1.2), 3)
    elif crimson_ratio > 0.14:
        scores["violence_harm"] = round(0.14 + (crimson_ratio - 0.14) * 1.1, 3)

    # Check if filename has demo risk words (helpful for synthetic demos without using explicit imagery)
    for cat_id, kws in [
        ("gambling_substances", ["casino", "bet", "vape", "alcohol", "gamble"]),
        ("adult_modesty", ["nsfw", "adult", "explicit", "unsafe"]),
        ("violence_harm", ["violence", "blood", "danger", "weapon", "alert_red"]),
        ("misinfo_scam", ["scam", "phish", "robux", "hack"]),
    ]:
        if any(k in fn_lower for k in kws):
            scores[cat_id] = max(scores[cat_id], 0.72)

    img_hash = sha256_short(data, 20)
    return {
        "image_hash": img_hash,
        "dimensions": f"{orig_w}×{orig_h}",
        "bytes_size": len(data),
        "raw_stored": False,
        "metrics": {
            "skin_tone_ratio": round(skin_ratio, 3),
            "crimson_ratio": round(crimson_ratio, 3),
            "edge_energy": round(edge_energy, 1),
            "brightness": round(float(gray.mean()), 1),
        },
        "scores": scores,
        "engine_mode": "local_vision_heuristic_v1",
        "note": "Scored with a local color/hash heuristic; raw image bytes are not stored. Replace with a pretrained vision model for production.",
    }


def make_demo_image_scores(kind: str) -> Dict[str, Any]:
    """Deterministic scores for safe built-in SVG/synthetic demo graphics."""
    base = {c["id"]: 0.02 for c in CATEGORIES}
    if kind == "safe_science":
        return {"scores": base, "metrics": {"skin_tone_ratio": 0.01, "crimson_ratio": 0.02, "edge_energy": 18.4, "brightness": 182.0}, "note": "Clean educational graphic."}
    if kind == "safe_geometric":
        return {"scores": base, "metrics": {"skin_tone_ratio": 0.00, "crimson_ratio": 0.01, "edge_energy": 21.2, "brightness": 164.0}, "note": "Clean geometric artwork."}
    if kind == "safe_coding":
        return {"scores": base, "metrics": {"skin_tone_ratio": 0.01, "crimson_ratio": 0.01, "edge_energy": 19.7, "brightness": 191.0}, "note": "Clean coding graphic."}
    if kind == "history_map":
        base["mature_discussion"] = 0.24
        return {"scores": base, "metrics": {"skin_tone_ratio": 0.06, "crimson_ratio": 0.04, "edge_energy": 24.5, "brightness": 148.0}, "note": "Neutral historical thumbnail."}
    if kind == "alert_red":
        base["gambling_substances"] = 0.42
        base["violence_harm"] = 0.34
        return {"scores": base, "metrics": {"skin_tone_ratio": 0.04, "crimson_ratio": 0.38, "edge_energy": 29.1, "brightness": 112.0}, "note": "Sample high-risk test card."}
    if kind == "alert_amber":
        base["bullying_harassment"] = 0.30
        base["misinfo_scam"] = 0.28
        return {"scores": base, "metrics": {"skin_tone_ratio": 0.08, "crimson_ratio": 0.09, "edge_energy": 27.3, "brightness": 135.0}, "note": "Sample caution test card."}
    if kind == "alert_purple":
        base["values_concern"] = 0.32
        base["misinfo_scam"] = 0.30
        return {"scores": base, "metrics": {"skin_tone_ratio": 0.02, "crimson_ratio": 0.03, "edge_energy": 26.0, "brightness": 120.0}, "note": "Sample policy test card."}
    return {"scores": base, "metrics": {"skin_tone_ratio": 0.01, "crimson_ratio": 0.01, "edge_energy": 15.0, "brightness": 170.0}, "note": "Demo image."}


# ---------------------------------------------------------------------------
# Tier 4: YouTube Metadata + Optional Transcript Fetcher (SSRF-safe)
# ---------------------------------------------------------------------------
async def fetch_youtube_metadata(video_id: str) -> Dict[str, Any]:
    # Check built-in offline demo catalog first
    for dv in DEMO_VIDEOS:
        if dv["id"] == video_id:
            return {
                "video_id": video_id,
                "is_demo": True,
                "title": dv["title"],
                "channel": dv["channel"],
                "duration": dv["duration"],
                "thumbnail_url": None,
                "thumbnail_kind": dv["thumbnail_kind"],
                "transcript": dv["transcript"],
                "transcript_source": "demo_captions",
                "summary": dv["summary"],
            }

    # Strict validation before contacting YouTube
    if not re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id):
        raise ValueError("Invalid YouTube video ID or URL.")

    watch_url = f"https://www.youtube.com/watch?v={video_id}"
    oembed_url = f"https://www.youtube.com/oembed?url={watch_url}&format=json"
    title = f"YouTube Video ({video_id})"
    channel = "Unknown channel"
    thumb_url = f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg"
    oembed_ok = False

    try:
        async with httpx.AsyncClient(timeout=8.0, follow_redirects=True) as client:
            r = await client.get(oembed_url, headers={"User-Agent": "AMANAI-Prototype/1.0"})
            if r.status_code == 200:
                meta = r.json()
                title = meta.get("title", title)
                channel = meta.get("author_name", channel)
                thumb_url = meta.get("thumbnail_url", thumb_url)
                oembed_ok = True
    except Exception:
        oembed_ok = False

    # Try fetching captions via youtube-transcript-api (optional, best-effort)
    transcript_text = ""
    transcript_source = "unavailable"
    try:
        from youtube_transcript_api import YouTubeTranscriptApi
        if hasattr(YouTubeTranscriptApi, "get_transcript"):
            entries = YouTubeTranscriptApi.get_transcript(video_id, languages=["ar", "en", "fr"])
            transcript_text = " ".join(e.get("text", "") for e in entries[:80])
            transcript_source = "youtube_captions"
        else:
            api = YouTubeTranscriptApi()
            fetched = api.fetch(video_id, languages=["ar", "en", "fr"])
            transcript_text = " ".join(getattr(e, "text", "") for e in list(fetched)[:80])
            transcript_source = "youtube_captions"
    except Exception:
        transcript_source = "unavailable"

    # Optional thumbnail fetch for vision check
    thumb_scores = None
    try:
        async with httpx.AsyncClient(timeout=6.0) as client:
            tr = await client.get(thumb_url)
            if tr.status_code == 200 and len(tr.content) < 2_500_000:
                thumb_scores = analyze_image_bytes(tr.content, f"{video_id}.jpg")
    except Exception:
        thumb_scores = None

    return {
        "video_id": video_id,
        "is_demo": False,
        "title": title,
        "channel": channel,
        "duration": None,
        "thumbnail_url": thumb_url,
        "thumbnail_kind": None,
        "thumbnail_analysis": thumb_scores,
        "transcript": transcript_text[:3000],
        "transcript_source": transcript_source,
        "oembed_ok": oembed_ok,
        "summary": "Title and channel fetched from YouTube oEmbed." if oembed_ok else "Could not fetch YouTube oEmbed metadata; checked available text.",
    }


def fuse_multimodal_scores(
    title_scores: Dict[str, float],
    transcript_scores: Optional[Dict[str, float]] = None,
    vision_scores: Optional[Dict[str, float]] = None,
) -> Dict[str, float]:
    fused: Dict[str, float] = {}
    has_tr = bool(transcript_scores)
    has_vis = bool(vision_scores)
    for c in CATEGORIES:
        cid = c["id"]
        ts = title_scores.get(cid, 0.0)
        trs = transcript_scores.get(cid, 0.0) if has_tr else 0.0
        vs = vision_scores.get(cid, 0.0) if has_vis else 0.0
        if has_tr and has_vis:
            weighted = 0.35 * ts + 0.45 * trs + 0.20 * vs
            peak = max(ts, trs, vs) * 0.88
            fused[cid] = round(min(0.99, max(weighted, peak)), 3)
        elif has_tr:
            weighted = 0.42 * ts + 0.58 * trs
            peak = max(ts, trs) * 0.90
            fused[cid] = round(min(0.99, max(weighted, peak)), 3)
        elif has_vis:
            weighted = 0.68 * ts + 0.32 * vs
            peak = max(ts, vs) * 0.88
            fused[cid] = round(min(0.99, max(weighted, peak)), 3)
        else:
            fused[cid] = round(ts, 3)
    return fused


def now_ms() -> float:
    return time.perf_counter() * 1000.0
