from typing import Tuple


POSITIVE_KEYWORDS = {
    "will pay", "pay tomorrow", "salary", "credited", "ready to pay", "upi", "promise",
    "next week", "monday", "friday", "clear", "partial", "arranging", "paying",
    # Hindi / Hinglish / Marathi / Tamil
    "पगार", "कल", "भर दूंगा", "दे दूंगा", "पैसे देणार", "उद्या", "वेतन", "நாளை", "சம்பளம்",
    "kal", "bhar dunga", "udya", "pagar", "salary aane", "paise bhej",
}

NEGATIVE_KEYWORDS = {
    "lost job", "no job", "unemployed", "hospital", "medical", "emergency", "no money",
    "cannot pay", "can't pay", "refuse", "dispute", "wrong", "fraud", "harass", "close business",
    "layoff", "crisis", "bankrupt", "never",
    # Hindi / Hinglish / Marathi / Tamil
    "नौकरी", "बेरोजगार", "पैसे नहीं", "अस्पताल", "बीमार", "नहीं भर", "मना", "आजार",
    "काम नाही", "पैसे नाहीत", "வேலை இல்லை", "பணம் இல்லை", "மருத்துவமனை",
    "naukri", "paise nahi", "nahi de sakta", "kaam band", "bimar", "galat",
}


def analyze_sentiment(text: str) -> Tuple[str, float]:
    """Multilingual keyword + polarity scorer returning (POSITIVE|NEUTRAL|NEGATIVE, score in [-1, 1])."""
    if not text or not text.strip():
        return "NEUTRAL", 0.0

    lowered = text.lower()
    pos_hits = sum(1 for kw in POSITIVE_KEYWORDS if kw in lowered)
    neg_hits = sum(1 for kw in NEGATIVE_KEYWORDS if kw in lowered)

    if pos_hits == 0 and neg_hits == 0:
        return "NEUTRAL", 0.0

    raw = (pos_hits - neg_hits) / max(pos_hits + neg_hits, 1)
    score = round(max(-1.0, min(1.0, raw)), 3)

    if score >= 0.2:
        return "POSITIVE", score
    if score <= -0.2:
        return "NEGATIVE", score
    return "NEUTRAL", score
