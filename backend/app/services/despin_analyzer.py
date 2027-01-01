from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from .llm_provider import generate_json, require_text, text_list
from .provenance import RULE_BASED


DESPIN_SYSTEM_PROMPT = """You are an adversarial intelligence analyst and multilingual de-spin NLP extractor.
The input article or post may be in ANY language (English, Bulgarian, German, French, Spanish, Russian, Chinese, etc.).
Read the FULL article or post text carefully — NEVER trust the headline at face value.
Always output ALL JSON text fields in clear, concise ENGLISH (so multilingual sources can feed the same strategic scenario), while preserving exact proper nouns/actor names and reporting the original language code in "detected_language" (e.g., "en", "bg", "de", "fr", "es", "ru", "zh").

Classify signal_type carefully using these strict definitions:
- "costly_action": Reports verifiable concrete actions, formal filings, laws, budgets, military/diplomatic operations, shipped product releases, empirical datasets/studies, or binding commitments that actually change real-world incentives or facts.
- "mixed": Contains both substantive documented facts/data AND notable commentary, framing, speculation, or unverified claims.
- "cheap_talk": Primarily hype, clickbait, rumors, personal opinion, vague threats, link roundups, or unsubstantiated rhetoric with little concrete costly evidence.

Return STRICT JSON matching this exact schema:
{
  "detected_language": "<two-letter code of the original text>",
  "core_message": "2-3 clear English sentences stating what the body actually reports without spin.",
  "headline_claim": "One English sentence: what someone who reads only the headline would believe.",
  "spin_explanation": "1-2 English sentences comparing that belief with what the body actually supports.",
  "headline_match": "matches | loaded | exaggerates | misleads | contradicts",
  "signal_type": "costly_action | mixed | cheap_talk",
  "hard_facts": ["Verifiable concrete fact, metric, study, or action 1", "..."],
  "cheap_talk": ["Unverified hype, speculation, or opinion claim 1", "..."],
  "primary_evidence": ["Document, filing, dataset, named study, or primary quote cited", "..."],
  "extracted_actors": [
    {
      "actor": "Concrete stakeholder, country, regulator, company, or coalition",
      "stance_summary": "What this text reveals about their strategic position or incentive",
      "position_delta": <number -20 to 20>,
      "salience_delta": <number -0.2 to 0.2>,
      "credibility_delta": <number -0.2 to 0.2>
    }
  ]
}
Replace every <...> with your own judgment of THIS text.
headline_match compares the headline ONLY with the body of this text, not with the truth or with your own view of the subject. Choose the first word that fits, and make it agree with your spin_explanation:
- "matches": the body supports what the headline says, in neutral words.
- "loaded": the headline is emotional, ironic, poetic or a slogan, but claims no fact that the body does not support.
- "exaggerates": it claims more than the body supports, or leaves out an important caveat.
- "misleads": its main claim is not supported by the body.
- "contradicts": the body says the opposite.
The three deltas say how this text changes what we know about the actor; use 0 only when it changes nothing.
"""


# The model chooses a word; the app turns it into the 0-100 score. Asked for a number,
# the same article got 0, 50, 50 and 30 from one model and 95 from another.
HEADLINE_MATCH = {"matches": 0, "loaded": 25, "exaggerates": 50, "misleads": 75, "contradicts": 100}
SIGNAL_TYPES = ("costly_action", "mixed", "cheap_talk")

_TEXT, _NUMBER = {"type": "string"}, {"type": "number"}


def _list_of(items: Dict[str, Any], most: int) -> Dict[str, Any]:
    return {"type": "array", "maxItems": most, "items": items}


def _object(properties: Dict[str, Any]) -> Dict[str, Any]:
    return {"type": "object", "properties": properties, "required": list(properties)}


# In this order: the model explains the headline before it chooses the word
DESPIN_SCHEMA = _object(
    {
        "detected_language": _TEXT,
        "core_message": _TEXT,
        "headline_claim": _TEXT,
        "spin_explanation": _TEXT,
        "headline_match": {"type": "string", "enum": list(HEADLINE_MATCH)},
        "signal_type": {"type": "string", "enum": list(SIGNAL_TYPES)},
        "hard_facts": _list_of(_TEXT, 8),
        "cheap_talk": _list_of(_TEXT, 8),
        "primary_evidence": _list_of(_TEXT, 6),
        "extracted_actors": _list_of(
            _object(
                {
                    "actor": _TEXT,
                    "stance_summary": _TEXT,
                    "position_delta": _NUMBER,
                    "salience_delta": _NUMBER,
                    "credibility_delta": _NUMBER,
                }
            ),
            8,
        ),
    }
)


CLICKBAIT_PATTERNS = [
    r"\bbreaking\b",
    r"\bshocking\b",
    r"\bkilled\b",
    r"\bdestroyed\b",
    r"\bdead\b",
    r"\bforever\b",
    r"\beveryone\b",
    r"\bnobody is talking\b",
    r"\bpanicking\b",
    r"\bsecret\b",
    r"\bexposed\b",
    r"\bgame[- ]?changer\b",
    r"\b100%\b",
    r"\bсензация\b",
    r"\bшок\b",
    r"\bскандал\b",
    r"\bизвънредно\b",
    r"!",
]

COSTLY_ACTION_PATTERNS = [
    r"\bsigned\b",
    r"\bfiled\b",
    r"\bfiling\b",
    r"\bpassed\b",
    r"\benacted\b",
    r"\binvested\b",
    r"\bacquired\b",
    r"\bsanctioned\b",
    r"\bpublished\b",
    r"\bsubmitted\b",
    r"\bratified\b",
    r"\breleased\b",
    r"\bstudy\b",
    r"\bsurvey\b",
    r"\bdataset\b",
    r"\bnon-paper\b",
    r"\bcontract\b",
    r"\bregulation\b",
    r"\bcourt\b",
    r"\bподписа\b",
    r"\bприе\b",
    r"\bсанкции\b",
    r"\bоперации\b",
    r"\bдоклад\b",
    r"[$€£]\d+",
    r"\b\d+(?:\.\d+)?%\b",
    r"\b\d{4}\b",
]

CHEAP_TALK_PATTERNS = [
    r"\brumor\b",
    r"\ballegedly\b",
    r"\bmight\b",
    r"\bcould\b",
    r"\bpanicking\b",
    r"\bnobody is talking\b",
    r"\bhot take\b",
    r"\bpredict\b",
    r"\bin my opinion\b",
    r"\bunnamed\b",
    r"\bthreatened\b",
    r"\bclaims?\b",
    r"\bслух\b",
    r"\bвероятно\b",
    r"\bтвърди\b",
    r"\bможе би\b",
]

PRIMARY_EVIDENCE_PATTERNS = [
    r"\baccording to\b",
    r"\bfiling\b",
    r"\bnon-paper\b",
    r"\bdraft\b",
    r"\bsec\b",
    r"\breport\b",
    r"\bstudy\b",
    r"\bdata\b",
    r"\btranscript\b",
    r"\bportal\b",
    r"\bcourt\b",
    r"\bспоред\b",
    r"\bдокумент\b",
    r"\bдоклад\b",
    r"https?://",
]


def _clamp(val: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, float(val)))


def detect_language_heuristic(text: str) -> str:
    """Lightweight script & stopword detector."""
    sample = text[:2000]
    cyrillic = len(re.findall(r"[\u0400-\u04FF]", sample))
    cjk = len(re.findall(r"[\u4E00-\u9FFF]", sample))
    greek = len(re.findall(r"[\u0370-\u03FF]", sample))
    arabic = len(re.findall(r"[\u0600-\u06FF]", sample))
    latin = len(re.findall(r"[A-Za-zÀ-ÖØ-öø-ÿ]", sample))

    total = max(1, cyrillic + cjk + greek + arabic + latin)
    if cyrillic / total > 0.25:
        low = sample.lower()
        # Distinguish Bulgarian vs Russian quickly via characteristic markers
        if any(w in low for w in ("също", "като", "срещу", "българия", "който", "защото", "обаче", "са ")):
            return "bg"
        return "ru"
    if cjk / total > 0.2:
        return "zh"
    if greek / total > 0.2:
        return "el"
    if arabic / total > 0.2:
        return "ar"

    low = sample.lower()
    if any(w in low for w in (" und ", " der ", " die ", " nicht ", " für ", " mit ")):
        return "de"
    if any(w in low for w in (" les ", " des ", " dans ", " pour ", " avec ", " est ")):
        return "fr"
    if any(w in low for w in (" los ", " las ", " para ", " pero ", " con ", " que ")):
        return "es"
    return "en"


def _unicode_words(text: str, min_len: int = 4) -> set[str]:
    stop = {
        "the", "and", "for", "that", "with", "this", "from", "just", "will", "have",
        "about", "into", "over", "като", "което", "които", "срещу", "това", "след",
    }
    words = re.findall(r"[^\W\d_]+", text.lower(), flags=re.UNICODE)
    return {w for w in words if len(w) >= min_len and w not in stop}


def _validate_llm_analysis(raw: Dict[str, Any], fallback_lang: str) -> Dict[str, Any]:
    signal_type = require_text(raw, "signal_type").lower()
    if signal_type not in SIGNAL_TYPES:
        raise ValueError(f"'signal_type' has the unknown value '{signal_type[:60]}'")
    match = require_text(raw, "headline_match").lower()
    if match not in HEADLINE_MATCH:
        raise ValueError(f"'headline_match' has the unknown value '{match[:60]}'")

    actors_raw = raw.get("extracted_actors") or []
    if not isinstance(actors_raw, list):
        raise ValueError("'extracted_actors' is not a list")
    actors_out = []
    for item in actors_raw:
        if not isinstance(item, dict) or not item.get("actor"):
            continue
        actors_out.append(
            {
                "actor": str(item["actor"])[:120],
                "stance_summary": str(item.get("stance_summary") or "")[:300],
                "position_delta": round(_clamp(item.get("position_delta") or 0.0, -25.0, 25.0), 2),
                "salience_delta": round(_clamp(item.get("salience_delta") or 0.0, -0.25, 0.25), 3),
                "credibility_delta": round(_clamp(item.get("credibility_delta") or 0.0, -0.25, 0.25), 3),
            }
        )

    return {
        "detected_language": str(raw.get("detected_language") or fallback_lang).lower().strip()[:10] or fallback_lang,
        "core_message": require_text(raw, "core_message"),
        "headline_divergence_score": HEADLINE_MATCH[match],
        "spin_explanation": require_text(raw, "spin_explanation"),
        "signal_type": signal_type,
        "hard_facts": text_list(raw, "hard_facts", 8),
        "cheap_talk": text_list(raw, "cheap_talk", 8),
        "primary_evidence": text_list(raw, "primary_evidence", 6),
        "extracted_actors": actors_out[:8],
    }


def analyze_article_with_rules(title: str, raw_text: str) -> Dict[str, Any]:
    """
    Regex-only reading aid, run only when the user asks for it.
    It names no stakeholders, and its results never feed clusters, source scores or forecasts.
    """
    clean_text = re.sub(r"\s+", " ", raw_text).strip()
    detected_lang = detect_language_heuristic(f"{title} {clean_text}")

    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", clean_text) if len(s.strip()) > 20]
    if not sentences:
        sentences = [clean_text[:300]]

    title_lower = title.lower()
    clickbait_hits = sum(1 for p in CLICKBAIT_PATTERNS if re.search(p, title_lower, flags=re.UNICODE))
    caps_words = sum(1 for w in title.split() if len(w) >= 4 and w.isupper())

    title_tokens = _unicode_words(title)
    body_tokens = _unicode_words(clean_text)
    overlap_ratio = (len(title_tokens & body_tokens) / max(1, len(title_tokens))) if title_tokens else 0.5

    divergence = int(
        _clamp(
            18 + clickbait_hits * 18 + caps_words * 10 + (1.0 - overlap_ratio) * 35,
            5,
            96,
        )
    )

    hard_facts: List[str] = []
    cheap_talk: List[str] = []
    primary_evidence: List[str] = []

    for sent in sentences[:25]:
        low = sent.lower()
        costly_score = sum(1 for p in COSTLY_ACTION_PATTERNS if re.search(p, low, flags=re.UNICODE))
        cheap_score = sum(1 for p in CHEAP_TALK_PATTERNS if re.search(p, low, flags=re.UNICODE))
        ev_score = sum(1 for p in PRIMARY_EVIDENCE_PATTERNS if re.search(p, low, flags=re.UNICODE))

        if costly_score > cheap_score and len(hard_facts) < 5:
            hard_facts.append(sent[:240])
        elif cheap_score > 0 and len(cheap_talk) < 5:
            cheap_talk.append(sent[:240])
        if ev_score > 0 and len(primary_evidence) < 4:
            primary_evidence.append(sent[:200])

    if not hard_facts:
        hard_facts = [sentences[0][:240]]

    if len(hard_facts) >= 2 and len(cheap_talk) == 0 and divergence < 45:
        signal_type = "costly_action"
    elif divergence >= 60 or len(cheap_talk) > len(hard_facts):
        signal_type = "cheap_talk"
    else:
        signal_type = "mixed"

    core_candidates = hard_facts[:2] if hard_facts else sentences[:2]
    core_message = " ".join(core_candidates)[:480]

    if divergence >= 65:
        spin_explanation = (
            f"Headline shows strong clickbait/hyperbole markers ({clickbait_hits} triggers, "
            f"{int(overlap_ratio * 100)}% lexical grounding in body text). Read the extracted facts instead of the title."
        )
    elif divergence >= 35:
        spin_explanation = (
            f"Moderate framing spin detected ({int(overlap_ratio * 100)}% headline-to-body grounding). "
            "Body contains important caveats beyond the headline."
        )
    else:
        spin_explanation = (
            f"Headline is closely grounded in the article body ({int(overlap_ratio * 100)}% lexical alignment) "
            "with minimal sensational framing."
        )

    return {
        "provider_used": RULE_BASED,
        "detected_language": detected_lang,
        "core_message": core_message,
        "headline_divergence_score": divergence,
        "spin_explanation": spin_explanation,
        "signal_type": signal_type,
        "hard_facts": hard_facts,
        "cheap_talk": cheap_talk,
        "primary_evidence": primary_evidence,
        "extracted_actors": [],
    }


def analyze_article_despin(
    title: str,
    raw_text: str,
    source_name: str = "",
    known_actors: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """De-spin an article with the selected LLM. Raises LLMError when that fails."""
    detected_hint = detect_language_heuristic(f"{title} {raw_text}")
    actors_hint = ", ".join(known_actors) if known_actors else "None specified (extract concrete stakeholders mentioned)"

    user_prompt = (
        f"SOURCE: {source_name}\n"
        f"ORIGINAL HEADLINE: {title}\n"
        f"KNOWN TRACKED ACTORS (match these names if relevant, and also include any major new actors in the text): {actors_hint}\n\n"
        f"FULL TEXT:\n{raw_text}\n"
    )

    result, provider_used = generate_json(
        DESPIN_SYSTEM_PROMPT,
        user_prompt,
        purpose="despin",
        validate=lambda raw: _validate_llm_analysis(raw, detected_hint),
        schema=DESPIN_SCHEMA,
    )
    return {**result, "provider_used": provider_used}
