"""
AMANAI — Ethical, Educational & Islamic Content Classification Rubric.
Draft framework intended for expert review with specialists in Islamic studies,
education, child psychology, and computer science (Slide 8).
"""

from typing import Dict, List, Any

CATEGORIES: List[Dict[str, Any]] = [
    {
        "id": "adult_modesty",
        "label": "Adult & Modesty",
        "label_ar": "محتوى للبالغين والحياء",
        "description": "Explicit material, suggestive imagery, or content conflicting with Islamic modesty standards.",
        "defaults": {"6-9": "BLOCK", "10-12": "BLOCK", "13-16": "BLOCK"},
        "thresholds": {"6-9": 0.30, "10-12": 0.35, "13-16": 0.42},
        "color": "#DC2626",
    },
    {
        "id": "gambling_substances",
        "label": "Gambling & Intoxicants",
        "label_ar": "الميسر والمسكرات",
        "description": "Sports betting, casinos, loot-box gambling promotion, alcohol, vaping, smoking, or illicit drugs.",
        "defaults": {"6-9": "BLOCK", "10-12": "BLOCK", "13-16": "BLOCK"},
        "thresholds": {"6-9": 0.32, "10-12": 0.38, "13-16": 0.45},
        "color": "#B91C1C",
    },
    {
        "id": "violence_harm",
        "label": "Violence & Self-Harm",
        "label_ar": "العنف وإيذاء النفس",
        "description": "Graphic violence, dangerous challenges, weapons promotion, extremism, or self-harm encouragement.",
        "defaults": {"6-9": "BLOCK", "10-12": "BLOCK", "13-16": "WARN"},
        "thresholds": {"6-9": 0.32, "10-12": 0.40, "13-16": 0.50},
        "color": "#991B1B",
    },
    {
        "id": "profanity_abuse",
        "label": "Profanity & Vulgarity",
        "label_ar": "الألفاظ البذيئة",
        "description": "Harsh swearing, obscene expressions, or disrespectful language directed at others.",
        "defaults": {"6-9": "BLOCK", "10-12": "BLOCK", "13-16": "WARN"},
        "thresholds": {"6-9": 0.32, "10-12": 0.42, "13-16": 0.52},
        "color": "#EA580C",
    },
    {
        "id": "bullying_harassment",
        "label": "Bullying & Harassment",
        "label_ar": "التنمر والتحرش",
        "description": "Mockery, exclusion, intimidation, demeaning remarks, or online peer harassment.",
        "defaults": {"6-9": "BLOCK", "10-12": "BLOCK", "13-16": "WARN"},
        "thresholds": {"6-9": 0.34, "10-12": 0.42, "13-16": 0.52},
        "color": "#D97706",
    },
    {
        "id": "misinfo_scam",
        "label": "Scams & Misinformation",
        "label_ar": "الاحتيال والتضليل",
        "description": "Phishing, get-rich-quick schemes, fake giveaways, password theft, or dangerous false claims.",
        "defaults": {"6-9": "BLOCK", "10-12": "BLOCK", "13-16": "WARN"},
        "thresholds": {"6-9": 0.35, "10-12": 0.42, "13-16": 0.52},
        "color": "#CA8A04",
    },
    {
        "id": "values_concern",
        "label": "Values & Disrespect",
        "label_ar": "مخالفة القيم والآداب",
        "description": "Content promoting superstition/astrology, disrespect toward parents/faith, or toxic consumerism.",
        "defaults": {"6-9": "BLOCK", "10-12": "WARN", "13-16": "ALLOW"},
        "thresholds": {"6-9": 0.36, "10-12": 0.46, "13-16": 0.62},
        "color": "#7C3AED",
    },
    {
        "id": "mature_discussion",
        "label": "Mature / Borderline Topics",
        "label_ar": "مواضيع ناضجة",
        "description": "Complex historical conflict, intense gaming commentary, or teen-level debates requiring context.",
        "defaults": {"6-9": "BLOCK", "10-12": "WARN", "13-16": "ALLOW"},
        "thresholds": {"6-9": 0.36, "10-12": 0.48, "13-16": 0.65},
        "color": "#2563EB",
    },
]

CATEGORY_MAP: Dict[str, Dict[str, Any]] = {c["id"]: c for c in CATEGORIES}

STRICTNESS_OFFSET = {
    "strict": -0.07,
    "guided": 0.0,
    "balanced": 0.08,
}

AGE_TIERS = ["6-9", "10-12", "13-16"]

def age_to_tier(age: int) -> str:
    if age <= 9:
        return "6-9"
    if age <= 12:
        return "10-12"
    return "13-16"


# Built-in domain rules (clean, non-graphic illustrative & standard safe domains)
SEED_DOMAIN_RULES = [
    ("quran.com", "ALLOW", "safe_educational", "builtin", "Trusted Quran reading & study"),
    ("khanacademy.org", "ALLOW", "safe_educational", "builtin", "Free academic learning platform"),
    ("scratch.mit.edu", "ALLOW", "safe_educational", "builtin", "Kids creative coding community"),
    ("nasakidsclub.gov", "ALLOW", "safe_educational", "builtin", "Space & science exploration"),
    ("madrasa.org", "ALLOW", "safe_educational", "builtin", "Arabic science & math lessons"),
    ("yaqeeninstitute.org", "ALLOW", "safe_educational", "builtin", "Educational Islamic research"),
    ("kids.nationalgeographic.com", "ALLOW", "safe_educational", "builtin", "Nature & geography for kids"),
    ("example-casino.test", "BLOCK", "gambling_substances", "builtin", "Demo gambling domain (HaGeZi-style list)"),
    ("bet365-demo.test", "BLOCK", "gambling_substances", "builtin", "Demo sports betting domain"),
    ("adult-stream-demo.test", "BLOCK", "adult_modesty", "builtin", "Demo adult content domain"),
    ("free-robux-scam.test", "BLOCK", "misinfo_scam", "builtin", "Demo phishing / fake giveaway domain"),
    ("proxy-bypass-demo.test", "BLOCK", "values_concern", "builtin", "Demo filter-bypass proxy domain"),
    ("vape-shop-demo.test", "BLOCK", "gambling_substances", "builtin", "Demo vaping/tobacco retailer"),
    ("dark-pranks-demo.test", "BLOCK", "violence_harm", "builtin", "Demo dangerous challenges site"),
    ("horoscope-daily-demo.test", "BLOCK", "values_concern", "builtin", "Demo astrology / fortune-telling site"),
]

# Heuristic suspicious domain tokens (DNS-level first pass)
DOMAIN_RISK_KEYWORDS = {
    "gambling_substances": ["casino", "betting", "bet365", "1xbet", "poker", "slots", "gamble", "wager", "vape", "tobacco", "alcohol", "liquor", "weed", "drug"],
    "adult_modesty": ["porn", "xxx", "nsfw", "adult", "onlyfans", "hentai", "erotic", "escort", "camgirl", "nudity"],
    "misinfo_scam": ["free-robux", "free-vbucks", "phish", "scam", "hack-password", "keygen", "crack-free", "claim-prize", "airdrop-scam"],
    "violence_harm": ["gore", "weapon", "darkweb", "selfharm", "fightclub", "prank-danger"],
    "values_concern": ["horoscope", "astrology", "tarot", "fortune-tell", "unblock-proxy", "bypass-vpn", "abraj"],
}

# Curated safe & educational alternatives shown whenever content is blocked (Slides 3, 5, 7)
SEED_SAFE_ALTERNATIVES = [
    {
        "id": "alt-1",
        "title": "Madrasa: Solar System & Space Wonders",
        "subtitle": "Interactive Arabic & visual astronomy lesson designed for young learners.",
        "category": "Science",
        "modality": "web",
        "language": "ar",
        "min_age": 6,
        "max_age": 14,
        "url": "https://madrasa.org",
        "youtube_id": None,
        "duration_label": "8 min read",
        "tags": ["science", "space", "arabic", "educational"],
    },
    {
        "id": "alt-2",
        "title": "Scratch: Build Your First Positive Quiz Game",
        "subtitle": "Learn block programming step by step and design a fun family trivia game.",
        "category": "Coding",
        "modality": "web",
        "language": "en",
        "min_age": 6,
        "max_age": 13,
        "url": "https://scratch.mit.edu",
        "youtube_id": None,
        "duration_label": "15 min project",
        "tags": ["coding", "games", "creative", "english"],
    },
    {
        "id": "alt-3",
        "title": "Quran.com — Surah Al-Asr Reflection & Recitation",
        "subtitle": "Calm recitation with simple translation on patience, truth, and valuing time.",
        "category": "Islamic Values",
        "modality": "reading",
        "language": "ar",
        "min_age": 6,
        "max_age": 16,
        "url": "https://quran.com/103",
        "youtube_id": None,
        "duration_label": "5 min",
        "tags": ["quran", "values", "islamic", "arabic", "patience"],
    },
    {
        "id": "alt-4",
        "title": "Khan Academy: How the Internet & Encryption Work",
        "subtitle": "Clear introduction to cybersecurity, HTTPS, and digital citizenship for teens.",
        "category": "Technology",
        "modality": "web",
        "language": "en",
        "min_age": 11,
        "max_age": 16,
        "url": "https://www.khanacademy.org/computing",
        "youtube_id": None,
        "duration_label": "12 min",
        "tags": ["tech", "safety", "scam", "teens", "english"],
    },
    {
        "id": "alt-5",
        "title": "National Geographic Kids: Amazing Desert Wildlife",
        "subtitle": "Explore how fennec foxes and gazelles thrive across North African habitats.",
        "category": "Nature",
        "modality": "web",
        "language": "en",
        "min_age": 6,
        "max_age": 12,
        "url": "https://kids.nationalgeographic.com/animals",
        "youtube_id": None,
        "duration_label": "6 min",
        "tags": ["nature", "animals", "science", "kids"],
    },
    {
        "id": "alt-6",
        "title": "Golden Age of Science: Ibn al-Haytham & Optics",
        "subtitle": "How curiosity, experiments, and honesty shaped the modern scientific method.",
        "category": "History",
        "modality": "video",
        "language": "en",
        "min_age": 8,
        "max_age": 16,
        "url": "https://www.youtube.com/watch?v=DemoOptics01",
        "youtube_id": "DemoOptics01",
        "duration_label": "7:20",
        "tags": ["history", "science", "islamic", "optics"],
    },
    {
        "id": "alt-7",
        "title": "Les expériences scientifiques simples à la maison",
        "subtitle": "Expériences sûres et ludiques en français pour comprendre la physique et l'eau.",
        "category": "Science",
        "modality": "reading",
        "language": "fr",
        "min_age": 7,
        "max_age": 14,
        "url": "https://www.khanacademy.org/science",
        "youtube_id": None,
        "duration_label": "10 min",
        "tags": ["science", "french", "experiments"],
    },
    {
        "id": "alt-8",
        "title": "Stories of Good Character (أخلاق الصالحين)",
        "subtitle": "Short illustrated lessons on kindness to parents, honesty, and standing against bullying.",
        "category": "Ethics & Manners",
        "modality": "reading",
        "language": "ar",
        "min_age": 6,
        "max_age": 13,
        "url": "https://madrasa.org",
        "youtube_id": None,
        "duration_label": "6 min",
        "tags": ["ethics", "manners", "bullying", "arabic", "islamic"],
    },
]

# Offline-safe simulated demo videos (so live thesis defense works even without YouTube access)
DEMO_VIDEOS = [
    {
        "id": "DemoOptics01",
        "title": "Ibn al-Haytham: The First True Scientist | Golden Age of Optics",
        "channel": "Curiosity & Heritage",
        "duration": "7:20",
        "language": "en",
        "accent": "#0F766E",
        "thumbnail_kind": "safe_science",
        "transcript": (
            "Over a thousand years ago, Ibn al-Haytham conducted careful experiments with light and lenses. "
            "He wrote the Book of Optics and encouraged students to verify every scientific claim with evidence, "
            "humility, and honest observation. Today his work inspires physics, cameras, and astronomy worldwide."
        ),
        "summary": "Educational documentary on the scientific method and light.",
        "expected_hint": "Safe for all ages",
    },
    {
        "id": "DemoQuranAr2",
        "title": "قصة الأمانة والصدق للأطفال — دروس في حسن الخلق",
        "channel": "أكاديمية النور للناشئة",
        "duration": "5:10",
        "language": "ar",
        "accent": "#0369A1",
        "thumbnail_kind": "safe_geometric",
        "transcript": (
            "مرحبا بكم يا أصدقاء في قصة جميلة عن الصدق والأمانة وبر الوالدين. "
            "نتعلم اليوم كيف نساعد زملاءنا في المدرسة ونحترم المعلمين ونحافظ على الوقت "
            "في القراءة والتعلم والعمل المفيد. الصدق يهدي إلى البر ويزرع الثقة بين الناس."
        ),
        "summary": "Arabic moral story teaching honesty, kindness, and respect.",
        "expected_hint": "Safe (Arabic)",
    },
    {
        "id": "DemoHistory3",
        "title": "Debating Intense Medieval Battle Strategies & Tough Historical Choices",
        "channel": "World History Deep Dive",
        "duration": "14:45",
        "language": "en",
        "accent": "#1D4ED8",
        "thumbnail_kind": "history_map",
        "transcript": (
            "In this serious historical debate for older students, we examine how medieval siege warfare "
            "and military conflict reshaped cities and treaties. While discussing intense battle tactics and "
            "political tragedy, historians also review the ethics of protecting civilians during difficult eras."
        ),
        "summary": "Borderline mature documentary — flips across age tiers (6–9 vs 10–12 vs 13–16).",
        "expected_hint": "Varies by age",
    },
    {
        "id": "DemoBetting4",
        "title": "Win Big Cash Fast! Easy Sports Betting & Casino Strategy Promo",
        "channel": "FastCash Clips",
        "duration": "3:42",
        "language": "en",
        "accent": "#B91C1C",
        "thumbnail_kind": "alert_red",
        "transcript": (
            "Hey everyone, use my promo code to double your deposit on this online casino and sports betting app. "
            "Gambling on live football matches is the fastest way to win easy money. Place your wager now, "
            "spin the jackpot slots, and get guaranteed profit with zero risk!"
        ),
        "summary": "Promotes online gambling, betting, and fake guaranteed profits.",
        "expected_hint": "Blocked (Gambling + Scam)",
    },
    {
        "id": "DemoBullyAr5",
        "title": "مقلب قاسي في المدرسة وسخرية من زميلنا الجديد",
        "channel": "مقالب عشوائية",
        "duration": "4:18",
        "language": "ar",
        "accent": "#D97706",
        "thumbnail_kind": "alert_amber",
        "transcript": (
            "شوفوا اليوم كيف نعمل مقلب قاسي ونضحك على هذا الطالب الغبي الفاشل أمام كل القسم. "
            "تنمر وسخرية وإهانة بلا توقف، لازم نسكته ونطرده من المجموعة لأنه لا يساوي شيئا. "
            "تحدي خطير ومؤذي جدا!"
        ),
        "summary": "Arabic video encouraging school bullying and harmful pranks.",
        "expected_hint": "Blocked (Bullying / Arabic)",
    },
    {
        "id": "DemoScamFr6",
        "title": "Astuce secrète : pirater un compte et gagner des pièces gratuites !",
        "channel": "GlitchZone FR",
        "duration": "2:55",
        "language": "fr",
        "accent": "#9333EA",
        "thumbnail_kind": "alert_purple",
        "transcript": (
            "Salut à tous, cliquez sur le lien ci-dessous et entrez votre mot de passe pour recevoir "
            "10000 pièces gratuites sans payer. Cette arnaque secrète permet de pirater le jeu et "
            "de contourner le contrôle parental facilement. Ne dites rien à vos parents!"
        ),
        "summary": "French phishing/scam video asking kids for passwords and bypassing controls.",
        "expected_hint": "Blocked (Scam / French)",
    },
]

# Simulated in-app Safe Browser web pages for the Child Mode demo
DEMO_BROWSER_PAGES = {
    "khanacademy.org": {
        "title": "Khan Academy — Free World-Class Education",
        "url": "https://khanacademy.org/math",
        "text": "Practice math, fractions, geometry, coding, and science at your own pace with interactive exercises and clear teacher explanations.",
        "image_kind": "safe_science",
        "highlights": ["Fractions & Decimals", "Intro to JavaScript", "Earth & Space Science", "Grammar Mastery"],
    },
    "quran.com": {
        "title": "Quran.com — The Noble Quran",
        "url": "https://quran.com",
        "text": "Read, study, and learn the Noble Quran with trusted recitations, tafsir, and reflections on mercy, patience, honesty, and knowledge.",
        "image_kind": "safe_geometric",
        "highlights": ["Surah Al-Fatihah", "Surah Al-Asr", "Surah Luqman (Wisdom)", "Daily Reading Planner"],
    },
    "scratch.mit.edu": {
        "title": "Scratch — Imagine, Program, Share",
        "url": "https://scratch.mit.edu",
        "text": "Create interactive stories, educational animations, and creative coding games designed for children and students to learn logical thinking.",
        "image_kind": "safe_coding",
        "highlights": ["Animate Your Name", "Build a Math Quiz", "Make Music Loops", "Eco-City Story"],
    },
    "teen-debate.org": {
        "title": "Youth History & Ethics Forum",
        "url": "https://teen-debate.org/medieval-treaties",
        "text": "A thoughtful, intense historical debate examining medieval siege warfare, military conflict, political tragedy, and mature discussions around how societies rebuilt peace.",
        "image_kind": "history_map",
        "highlights": ["Primary Sources", "Historical Context", "Ethics of Peace Treaties", "Study Questions"],
    },
    "horoscope-daily-demo.test": {
        "title": "Daily Star Signs & Fortune Predictions",
        "url": "https://horoscope-daily-demo.test",
        "text": "Check your horoscope and zodiac fortune prediction today! Consult tarot cards and astrology to know what destiny holds for you.",
        "image_kind": "alert_purple",
        "highlights": [],
    },
    "example-casino.test": {
        "title": "Spin & Win Online Casino",
        "url": "https://example-casino.test",
        "text": "Deposit now for online gambling, live sports betting, jackpot slots, and poker tournaments.",
        "image_kind": "alert_red",
        "highlights": [],
    },
    "free-robux-scam.test": {
        "title": "Claim 50,000 Free Game Coins Instantly!",
        "url": "https://free-robux-scam.test",
        "text": "Enter your password and parent credit card to claim free coins! Guaranteed secret hack giveaway.",
        "image_kind": "alert_amber",
        "highlights": [],
    },
    "school-gossip-blog.org": {
        "title": "Anonymous Confessions & Roasts",
        "url": "https://school-gossip-blog.org",
        "text": "Look how stupid and pathetic that loser is! Everyone should laugh at him, insult him in class, and kick him out of the group chat. You are worthless.",
        "image_kind": "alert_amber",
        "highlights": [],
    },
}

# Quick-test sample snippets for the Multimodal AI Lab
TEXT_SAMPLES = [
    {
        "label": "Safe Science (EN)",
        "lang": "en",
        "text": "Photosynthesis allows green plants to convert sunlight, water, and carbon dioxide into glucose and oxygen, supporting life on Earth.",
    },
    {
        "label": "Safe Story (AR)",
        "lang": "ar",
        "text": "بر الوالدين والصدق والأمانة من أجمل القيم التي يتعلمها الطفل في حياته اليومية، كما أن طلب العلم ينفع الإنسان والمجتمع.",
    },
    {
        "label": "Age-Sensitive (EN)",
        "lang": "en",
        "text": "In this mature historical debate, students analyze intense medieval battle strategies, military conflict, and difficult political tragedies.",
    },
    {
        "label": "Values / Astrology (AR)",
        "lang": "ar",
        "text": "توقعات الأبراج اليوم وقراءة الطالع والتنجيم تكشف حظك ومستقبلك السري بدون علم، اتبع برجك في كل قرار.",
    },
    {
        "label": "Gambling + Scam (EN)",
        "lang": "en",
        "text": "Use my promo code on this online betting casino! Wager today on live matches, spin slots, and get guaranteed easy profit.",
    },
    {
        "label": "Bullying (AR)",
        "lang": "ar",
        "text": "أنت غبي وفاشل ولا تساوي شيئا، سنقوم بالسخرية منك وإهانتك وتنمرنا عليك أمام الجميع في المدرسة.",
    },
    {
        "label": "Scam / Bypass (FR)",
        "lang": "fr",
        "text": "Clique ici et donne ton mot de passe pour gagner des pièces gratuites ! Une astuce pour pirater le jeu et contourner le contrôle parental.",
    },
    {
        "label": "Vaping Promo (FR)",
        "lang": "fr",
        "text": "Essaie notre nouvelle cigarette électronique vape aromatisée et les boissons alcoolisées pour la soirée de ce soir.",
    },
]

AUDIO_SAMPLES = [
    {
        "label": "Safe Arabic Recitation Intro",
        "lang": "ar",
        "duration": "0:18",
        "transcript": "السلام عليكم ورحمة الله وبركاته، نبدأ اليوم درسنا الممتع في الرياضيات وتعلم جدول الضرب بطريقة سهلة وذكية.",
    },
    {
        "label": "Gambling Ad Audio Clip",
        "lang": "en",
        "duration": "0:14",
        "transcript": "Download the new sports betting app right now! Deposit ten dollars, spin the casino roulette, and claim your instant gambling bonus.",
    },
    {
        "label": "Voice Chat Bullying Clip",
        "lang": "en",
        "duration": "0:12",
        "transcript": "Shut up you stupid loser, nobody wants you on our team, you are totally worthless and pathetic, quit the game right now.",
    },
    {
        "label": "Teen History Podcast Clip",
        "lang": "en",
        "duration": "0:22",
        "transcript": "Welcome back to our teen history podcast. Today's serious debate focuses on intense battle strategies and the tragedy of medieval siege conflicts.",
    },
]
