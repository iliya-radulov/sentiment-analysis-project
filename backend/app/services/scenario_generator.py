"""Two separate LLM steps, so that runs can be compared:

1. `propose_question` writes the question and its axis, once. The person can edit both.
2. `rate_players` names the players for a question that is already fixed, then rates each one on its own.
"""
from __future__ import annotations

import re
from typing import Any, Callable, Dict, List

from .llm_provider import LLMError, generate_json, require_between, require_english, require_text

TIPPING_POINT = 50.0


# The same for every step, so that Ollama can reuse the article it has already read
SYSTEM_PROMPT = "You analyze an article for a forecasting model. You always answer in English, whatever the article's language."

# The task comes AFTER the article: with 12,000 tokens in between, a 7B model forgot
# instructions given at the start and answered in Chinese.
_ARTICLE = """ARTICLE
Source: {source_name}
Headline: {title}

{raw_text}

END OF ARTICLE

"""

QUESTION_TASK = """TASK
Write one forecasting question about the article's central conflict, negotiation or decision, for a bargaining model. Write in ENGLISH.

- question: concrete, answerable with YES or NO by a fixed date or within a stated time, ending with "?".
- axis_high_label: the outcome that most clearly makes the answer YES, in a few words.
- axis_low_label: the opposite outcome, which most clearly makes the answer NO, in a few words.
- title: 4 to 8 words.

Answer with one JSON object with the keys title, question, axis_low_label, axis_high_label.
"""

PLAYERS_TASK = """TASK
The question is fixed: {question}
There are two opposite outcomes:
  LOW = {low}
  HIGH = {high}
HIGH makes the answer YES, LOW makes it NO.

Name every government, organization, company, group or person with real influence on the answer, from 2 to 8 players. Include those who want LOW as well as those who want HIGH, and always the side that the outcome would hit. Do not add players to fill the list. Use full common English names, without abbreviations. Write everything in ENGLISH, except the quotes.

For each player:
- name
- role: a few words, as the article describes the player today.
- quote: a few consecutive words copied exactly from the article, in the article's own language, that mention the player. Do not translate them. Leave it empty if the article does not mention the player.

Also give the base rate: the probability that the answer is YES, which means HIGH ("{high}"), judged only from history and not from this article. If HIGH describes how things already are and have long been, it is high. If HIGH would be a rare change, it is low.
- base_rate_reason: first say whether today's situation is closer to LOW or HIGH and for how long, then name comparable cases, or say plainly that you know none.
- base_rate, 0 to 1: it must agree with the reason.

Answer with one JSON object with the keys base_rate_reason, base_rate, actors. Answer in ENGLISH.
"""

# One player per call: asked for a whole list, qwen2.5vl counted down (0.7, 0.6, 0.5, ...)
# in list order in 10 of 10 runs instead of judging anyone.
RATING_TASK = """TASK
The question is fixed: {question}
There are two opposite outcomes:
  LOW = {low}
  HIGH = {high}

Judge ONE player only: {name} ({role}).

- wish: one sentence on which of the two outcomes this player wants, and why. Helping or opposing someone else is not the question; only the two outcomes count.
- prefers: "HIGH" if it wants "{high}", "LOW" if it wants "{low}", "UNDECIDED" if neither.
- strength: how far it wants to go: "slightly", "clearly" or "completely".
- power: one sentence on what this player can actually do to bring its outcome about, or to block it.
- leverage: "none" = can only comment; "weak" = can influence others a little; "moderate" = can raise the costs for others; "strong" = can shift the outcome together with others; "decisive" = can bring the outcome about or block it alone.
- salience: how much it cares now: "ignores it", "low", "medium", "high" or "top priority".
- credibility: how far its past threats and promises were kept: "never", "rarely", "sometimes", "mostly" or "always".

Write in ENGLISH. Answer with one JSON object with the keys wish, prefers, strength, power, leverage, salience, credibility.
"""

# The model chooses words; the app turns them into numbers.
STRENGTH = {"slightly": 0.3, "clearly": 0.65, "completely": 1.0}
LEVERAGE = {"none": 0.05, "weak": 0.25, "moderate": 0.5, "strong": 0.75, "decisive": 1.0}
SALIENCE = {"ignores it": 0.05, "low": 0.25, "medium": 0.5, "high": 0.75, "top priority": 1.0}
CREDIBILITY = {"never": 0.05, "rarely": 0.25, "sometimes": 0.5, "mostly": 0.75, "always": 1.0}


def _object(properties: Dict[str, Any]) -> Dict[str, Any]:
    return {"type": "object", "properties": properties, "required": list(properties)}


_TEXT, _NUMBER = {"type": "string"}, {"type": "number"}

QUESTION_SCHEMA = _object(
    {"title": _TEXT, "question": _TEXT, "axis_low_label": _TEXT, "axis_high_label": _TEXT}
)
PLAYERS_SCHEMA = _object(
    {
        "base_rate_reason": _TEXT,
        "base_rate": _NUMBER,
        "actors": {
            "type": "array",
            "minItems": 2,
            "maxItems": 8,
            "items": _object(
                {"name": _TEXT, "role": _TEXT, "quote": _TEXT}
            ),
        },
    }
)


def _choice(options) -> Dict[str, Any]:
    return {"type": "string", "enum": list(options)}


RATING_SCHEMA = _object(
    {
        "wish": _TEXT,
        "prefers": _choice(["LOW", "HIGH", "UNDECIDED"]),
        "strength": _choice(STRENGTH),
        "power": _TEXT,
        "leverage": _choice(LEVERAGE),
        "salience": _choice(SALIENCE),
        "credibility": _choice(CREDIBILITY),
    }
)


# Only spellings of the same player. Anything else stays separate and visible.
_ALIASES = {
    "United States": ("usa", "us", "u.s.", "u.s.a.", "united states of america", "united states government",
                      "us government", "u.s. government", "сащ", "съединени щати"),
    "European Union": ("eu", "e.u.", "ес", "европейски съюз", "europäische union"),
    "United Kingdom": ("uk", "u.k.", "great britain"),
    "Russia": ("russian federation", "русия", "russland"),
    "China": ("people's republic of china", "prc", "китай"),
}
_CANONICAL = {alias: name for name, aliases in _ALIASES.items() for alias in aliases}


def canonical_name(name: str) -> str:
    clean = re.sub(r"\s+", " ", name).strip()
    clean = re.sub(r"^the\s+", "", clean, flags=re.IGNORECASE)
    clean = re.sub(r"\s*\([^)]*\)$", "", clean) or clean  # "European Union (EU)"
    return _CANONICAL.get(clean.casefold(), clean)[:110]


def _squash(text: str) -> str:
    return " ".join(re.findall(r"\w+", text.casefold()))


def _axis_text(raw: Dict[str, Any], key: str) -> str:
    """Without a leading '0 -' or '100:', which the app shows itself."""
    text = require_english(raw, key)
    return (re.sub(r"^(0|100)\s*[—–:=-]\s*", "", text) or text)[:120]


def _validate_question(raw: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "title": require_english(raw, "title")[:150],
        "question": require_english(raw, "question")[:290],
        "axis_low_label": _axis_text(raw, "axis_low_label"),
        "axis_high_label": _axis_text(raw, "axis_high_label"),
        "threshold": TIPPING_POINT,
    }


def _position(prefers: str, strength: float, threshold: float) -> float:
    """
    Place on the 0-100 axis. The side and the distance are asked separately: asked for a
    position and a side, the model contradicted itself in 6 of 10 runs.
    """
    if prefers == "UNDECIDED":
        return round(threshold, 1)
    end = 100.0 if prefers == "HIGH" else 0.0
    return round(threshold + (end - threshold) * strength, 1)


def _level(raw: Dict[str, Any], key: str, scale: Dict[str, float]) -> float:
    word = require_text(raw, key).lower()
    if word not in scale:
        raise ValueError(f"'{key}' has the unknown value '{word[:40]}'")
    return scale[word]


def _validate_rating(raw: Dict[str, Any], threshold: float) -> Dict[str, Any]:
    prefers = require_text(raw, "prefers").upper()
    if prefers not in {"LOW", "HIGH", "UNDECIDED"}:
        raise ValueError(f"'prefers' has the unknown value '{prefers[:40]}'")
    return {
        "position": _position(prefers, _level(raw, "strength", STRENGTH), threshold),
        "leverage": _level(raw, "leverage", LEVERAGE),
        "salience": _level(raw, "salience", SALIENCE),
        "credibility": _level(raw, "credibility", CREDIBILITY),
        "notes": f"{require_english(raw, 'wish')} {require_english(raw, 'power')}"[:500],
    }


def _validate_players(raw: Dict[str, Any], article_text: str) -> Dict[str, Any]:
    actors_raw = raw.get("actors")
    if not isinstance(actors_raw, list):
        raise ValueError("'actors' is missing")

    squashed_article = _squash(article_text)
    seen = set()
    actors: List[Dict[str, Any]] = []
    for item in actors_raw:
        if not isinstance(item, dict):
            raise ValueError("an actor is not an object")
        name = canonical_name(require_text(item, "name"))
        if name not in _ALIASES:
            require_english({"name": name}, "name")
        if name.casefold() in seen:
            continue
        seen.add(name.casefold())
        quote = _squash(str(item.get("quote") or ""))
        actors.append(
            {
                "name": name,
                "role": require_english(item, "role")[:160],
                "in_article": bool(quote) and quote in squashed_article,
            }
        )

    if len(actors) < 2:
        raise ValueError("fewer than two players were found")

    return {
        "base_rate": min(0.99, max(0.01, round(require_between(raw, "base_rate", 0, 1), 2))),
        "base_rate_reason": require_english(raw, "base_rate_reason")[:500],
        "actors": actors[:8],
    }


def propose_question(title: str, raw_text: str, source_name: str) -> Dict[str, Any]:
    """One question with its axis, for the person to check. Raises LLMError."""
    result, provider_used = generate_json(
        SYSTEM_PROMPT,
        _ARTICLE.format(source_name=source_name, title=title, raw_text=raw_text) + QUESTION_TASK,
        purpose="question",
        validate=_validate_question,
        schema=QUESTION_SCHEMA,
    )
    return {**result, "provider_used": provider_used}


def rate_players(
    frame: Dict[str, Any],
    title: str,
    raw_text: str,
    source_name: str,
    on_progress: Callable[[str], None] = lambda text: None,
) -> Dict[str, Any]:
    """
    The players of a fixed question with a base rate (one call), then each player rated in
    a call of its own. Raises LLMError. `on_progress` gets a short text before each call.
    """
    article = _ARTICLE.format(source_name=source_name, title=title, raw_text=raw_text)
    outcome = {"question": frame["question"], "low": frame["axis_low_label"], "high": frame["axis_high_label"]}

    on_progress("naming the players")
    result, provider_used = generate_json(
        SYSTEM_PROMPT,
        article + PLAYERS_TASK.format(**outcome),
        purpose="players",
        validate=lambda raw: _validate_players(raw, f"{title}\n{raw_text}"),
        schema=PLAYERS_SCHEMA,
    )

    actors = []
    for number, player in enumerate(result["actors"], start=1):
        on_progress(f"rating player {number} of {len(result['actors'])}: {player['name']}")
        try:
            rating, _ = generate_json(
                SYSTEM_PROMPT,
                article + RATING_TASK.format(**outcome, name=player["name"], role=player["role"]),
                purpose="rating",
                validate=lambda raw: _validate_rating(raw, float(frame["threshold"])),
                schema=RATING_SCHEMA,
            )
        except LLMError as exc:
            raise LLMError(exc.code, f"{player['name']}: {exc.message}") from exc
        actors.append({**player, **rating})
    return {**result, "actors": actors, "provider_used": provider_used}


def generate_scenario(title: str, raw_text: str, source_name: str) -> Dict[str, Any]:
    """Question and players in one go, from a single run each."""
    frame = propose_question(title, raw_text, source_name)
    return {**frame, **rate_players(frame, title, raw_text, source_name)}
