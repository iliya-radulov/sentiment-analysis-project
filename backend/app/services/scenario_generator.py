from __future__ import annotations

import json
import re
from typing import Any, Dict, List

from .llm_provider import generate_json


SCENARIO_GEN_SYSTEM_PROMPT = """You are a game-theory modeler and geopolitical/market forecasting architect.
Given an article (in ANY language) and its de-spun summary, design a concrete, strategic GAME-THEORY SCENARIO directly around the core conflict, negotiation, market shift, or policy question in that article.

Always output ALL fields in clear English (preserving exact real-world proper nouns).
Make sure:
1. The scenario defines a clear 0-to-100 continuous strategic axis with opposing concrete outcomes (axis_low_label vs axis_high_label).
2. The forecasting question is concrete and falsifiable (e.g., "Will X happen within the next 6–12 months?").
3. You extract 3 to 6 REAL stakeholders directly relevant to the article (governments, companies, regulators, coalitions, supply-chain players, etc.) — spread across BOTH sides of the axis (not all bunched at 50) with realistic positions (0..100), leverage (0.1..1.0), salience (0.1..1.0), and credibility (0.1..1.0).

Return STRICT JSON matching this exact schema:
{
  "title": "Short crisp scenario title (4-8 words)",
  "question": "Clear falsifiable forecast question ending with '?'",
  "axis_low_label": "0 — Concrete low-axis outcome",
  "axis_high_label": "100 — Concrete high-axis outcome",
  "threshold": 58.0,
  "base_rate": 0.5,
  "actors": [
    {
      "name": "Real stakeholder name",
      "role": "Short role description",
      "position": 75.0,
      "leverage": 0.8,
      "salience": 0.85,
      "credibility": 0.75,
      "notes": "1 sentence explaining their strategic incentive from the article"
    }
  ]
}
"""


def _clamp(val: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, float(val)))


def _normalize_generated_scenario(raw: Dict[str, Any], fallback_title: str) -> Dict[str, Any]:
    title = str(raw.get("title", "")).strip() or fallback_title[:120]
    question = str(raw.get("question", "")).strip() or f"Will the primary trend described in '{title}' intensify over the next 6 months?"
    axis_low = str(raw.get("axis_low_label", "")).strip() or "0 — De-escalation / Status Quo"
    axis_high = str(raw.get("axis_high_label", "")).strip() or "100 — Full Escalation / Structural Shift"
    threshold = round(_clamp(raw.get("threshold", 58.0), 20.0, 85.0), 1)
    base_rate = round(_clamp(raw.get("base_rate", 0.5), 0.1, 0.9), 2)

    seen_names = set()
    actors: List[Dict[str, Any]] = []
    for item in raw.get("actors", []) or []:
        if not isinstance(item, dict) or not item.get("name"):
            continue
        name = str(item["name"]).strip()[:110]
        if not name or name.lower() in seen_names:
            continue
        seen_names.add(name.lower())
        actors.append(
            {
                "name": name,
                "role": str(item.get("role", "Key stakeholder")).strip()[:160],
                "position": round(_clamp(item.get("position", 50.0), 0.0, 100.0), 1),
                "leverage": round(_clamp(item.get("leverage", 0.6), 0.1, 1.0), 2),
                "salience": round(_clamp(item.get("salience", 0.65), 0.1, 1.0), 2),
                "credibility": round(_clamp(item.get("credibility", 0.7), 0.1, 1.0), 2),
                "notes": str(item.get("notes", "")).strip()[:300],
            }
        )

    if len(actors) < 2:
        actors = _fallback_actors_from_text(fallback_title, "")

    return {
        "title": title[:150],
        "question": question[:290],
        "axis_low_label": axis_low[:120],
        "axis_high_label": axis_high[:120],
        "threshold": threshold,
        "base_rate": base_rate,
        "actors": actors[:6],
    }


def _fallback_actors_from_text(title: str, raw_text: str) -> List[Dict[str, Any]]:
    """Extract capitalized multi-word or notable entities as fallback stakeholders when LLM is offline."""
    candidates = re.findall(r"\b[A-ZА-Я][a-zа-я]{2,}(?:\s+[A-ZА-Я][a-zа-я]{2,}){0,2}\b", f"{title}. {raw_text[:2500]}")
    stop = {
        "The", "This", "That", "These", "Those", "However", "While", "When", "Where",
        "According", "Everyone", "Breaking", "Shocking", "January", "February", "March",
        "April", "May", "June", "July", "August", "September", "October", "November", "December",
    }
    freq: Dict[str, int] = {}
    for c in candidates:
        c = c.strip()
        if c in stop or len(c) < 3:
            continue
        freq[c] = freq.get(c, 0) + 1

    top_entities = [name for name, _ in sorted(freq.items(), key=lambda kv: kv[1], reverse=True)[:4]]
    defaults = [
        ("Primary Proponents", "Main actors driving the shift", 78.0, 0.80, 0.85, 0.75),
        ("Primary Challengers", "Main actors resisting or countering", 24.0, 0.75, 0.80, 0.72),
        ("Institutional Brokers", "Regulators, markets, or swing players", 50.0, 0.65, 0.62, 0.78),
    ]

    if len(top_entities) >= 3:
        spread = [76.0, 26.0, 52.0, 64.0]
        levs = [0.82, 0.78, 0.65, 0.58]
        return [
            {
                "name": ent,
                "role": "Extracted entity from source text",
                "position": spread[i % len(spread)],
                "leverage": levs[i % len(levs)],
                "salience": 0.72,
                "credibility": 0.70,
                "notes": "Auto-extracted in offline heuristic mode; refine position/leverage in the Arena.",
            }
            for i, ent in enumerate(top_entities)
        ]

    return [
        {
            "name": n,
            "role": r,
            "position": p,
            "leverage": l,
            "salience": s,
            "credibility": c,
            "notes": "Starter stakeholder (connect Ollama for richer entity extraction).",
        }
        for n, r, p, l, s, c in defaults
    ]


def generate_scenario_from_article(
    title: str,
    raw_text: str,
    source_name: str,
    analysis: Dict[str, Any] | None = None,
) -> Dict[str, Any]:
    context = {
        "source_name": source_name,
        "original_title": title,
        "core_message": (analysis or {}).get("core_message", ""),
        "hard_facts": (analysis or {}).get("hard_facts", []),
        "extracted_actors": (analysis or {}).get("extracted_actors", []),
        "full_text_excerpt": raw_text[:8000],
    }

    parsed, provider_used = generate_json(
        SCENARIO_GEN_SYSTEM_PROMPT,
        json.dumps(context, ensure_ascii=False, indent=2),
        timeout=90.0,
    )

    if parsed is not None:
        normalized = _normalize_generated_scenario(parsed, fallback_title=title)
        normalized["provider_used"] = provider_used
        return normalized

    # Offline fallback scenario directly grounded in the article's core message & entities
    clean_headline = title.strip().strip('"“”')
    short_topic = clean_headline if len(clean_headline) <= 85 else clean_headline[:85].rsplit(" ", 1)[0] + "…"
    return {
        "title": clean_headline[:110],
        "question": f"Will the debate or developments around '{short_topic}' produce a decisive shift over the next 6 months?",
        "axis_low_label": "0 — Containment / Status Quo",
        "axis_high_label": "100 — Major Escalation / Full Shift",
        "threshold": 58.0,
        "base_rate": 0.5,
        "actors": _fallback_actors_from_text(title, raw_text),
        "provider_used": provider_used,
    }
