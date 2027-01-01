from __future__ import annotations

import json
from typing import Any, Dict, List

from .llm_provider import generate_json, require_text


LINKEDIN_POLISH_SYSTEM_PROMPT = """You write sharp, credible, data-driven LinkedIn posts for an analyst sharing results from a custom NLP + Game-Theory forecasting tool (SignalGame).
Avoid cringey hype, fake guru clichés, or excessive emojis. Write like a thoughtful engineer/researcher sharing a cool quantitative experiment.
Keep EVERY number (probability %, equilibrium score, threshold, spin scores, actor names) 100% faithful to the provided JSON data.
Keep total length between 700 and 1,500 characters, using short readable paragraphs and 3-4 clean bullet points.

Return STRICT JSON:
{
  "linkedin_post": "The complete ready-to-paste LinkedIn post text including 3-4 relevant hashtags at the end."
}
"""


def _clean_clip(text: str, max_len: int = 240) -> str:
    """Truncates cleanly on a sentence or word boundary instead of cutting mid-word."""
    t = text.strip()
    if len(t) <= max_len:
        return t
    cut = t[:max_len].rsplit(" ", 1)[0].rstrip(",;:")
    return f"{cut}…"


def _strip_outer_quotes(text: str) -> str:
    t = text.strip()
    while len(t) >= 2 and ((t[0] == '"' and t[-1] == '"') or (t[0] == "“" and t[-1] == "”")):
        t = t[1:-1].strip()
    return t


def build_scenario_reports(detail: Dict[str, Any], polish_with_llm: bool = False) -> Dict[str, Any]:
    scenario = detail["scenario"]
    actors: List[Dict[str, Any]] = detail.get("actors") or []
    gt: Dict[str, Any] = detail.get("game_theory") or {}
    forecasts: List[Dict[str, Any]] = detail.get("forecasts") or []
    evidence: List[Dict[str, Any]] = detail.get("evidence_log") or []

    latest_fc = next(f for f in forecasts if f["scored"])  # the endpoint checks that one exists
    prob_pct = round(float(latest_fc["probability"]) * 100)
    eq_pos = float(gt.get("equilibrium_position", 50.0))
    threshold = float(scenario.get("threshold", 58.0))
    decider = gt.get("decider")
    decider_line = (
        f"{' and '.join(decider['names'])} can decide this alone, so the forecast rests on the base rate, not on the bargaining equilibrium."
        if decider
        else ""
    )
    stability_pct = round(float(gt.get("stability_score", 0.5)) * 100)
    lean_word = (
        "Likely — leans Yes"
        if prob_pct >= 58
        else "Unlikely — leans No"
        if prob_pct <= 42
        else "Contested / Toss-up"
    )

    top_actors = sorted(
        actors,
        key=lambda a: float(a["leverage"]) * float(a["salience"]),
        reverse=True,
    )[:3]
    actor_lines = [
        f"• {a['name']} — Stance {round(float(a['position']))}/100 (Power {round(float(a['leverage']) * 100)}%, Salience {round(float(a['salience']) * 100)}%)"
        for a in top_actors
    ]

    two_p = gt.get("two_player_game") or {}
    regime = two_p.get("regime_summary", "Multi-actor coalition bargaining")
    triggers = latest_fc.get("invalidation_triggers") or []
    top_trigger = triggers[0] if triggers else "A verifiable costly policy/market commitment shifting a key swing actor."
    raw_ev = evidence[0]["quote_or_reason"] if evidence else ""
    for prefix in ("Scenario seeded from article: ", "Seeded from "):
        if raw_ev.startswith(prefix):
            raw_ev = raw_ev[len(prefix):]
    # Trim any mid-word cut left over from older 380-char DB entries
    if len(raw_ev) >= 375 and not raw_ev.endswith((".", "!", "?", "…")):
        raw_ev = raw_ev.rsplit(" ", 1)[0].rstrip(",;:") + "…"
    recent_ev = _clean_clip(raw_ev, 260) if raw_ev else ""
    clean_title = _strip_outer_quotes(scenario["title"])

    # 1. Clean Data-Driven LinkedIn Post
    linkedin_lines = [
        f"Instead of taking headlines at face value, I ran coverage on \"{clean_title}\" through an NLP de-spin + game-theory bargaining model I've been building.",
        "",
        f"Forecast Question: {scenario['question']}",
        "",
        f"Model Output → {prob_pct}% probability ({lean_word})",
        f"• Bargaining Equilibrium: {eq_pos:.1f}/100 (tipping threshold: {threshold:.0f}, coalition stability: {stability_pct}%)",
        *([f"• {decider_line}"] if decider else []),
        f"• Top Rivals Matrix: {regime}",
    ]
    if recent_ev:
        linkedin_lines.append(f"• Latest De-Spun Evidence: {recent_ev}")
    linkedin_lines.extend(
        [
            "",
            "Key Players Driving the Equilibrium:",
            *actor_lines,
            "",
            f"Bottom Line: {latest_fc.get('synthesis', 'Costly actions—not cheap-talk headlines—will decide the next shift.')}",
            f"What could flip this forecast: {top_trigger}",
            "",
            "#GameTheory #NLP #Forecasting #DataScience #StrategicIntelligence",
        ]
    )
    default_linkedin = "\n".join(linkedin_lines)

    # 2. Short Punchy LinkedIn / Social Version
    short_post = (
        f"Headline hype vs. Game Theory on \"{clean_title}\":\n\n"
        f"Question: {scenario['question']}\n"
        f"• De-Spun Game-Theory Equilibrium: {eq_pos:.1f}/100 (Threshold: {threshold:.0f})\n"
        f"• Calibrated Probability: {prob_pct}% ({lean_word})\n"
        f"• Key Dynamic: {regime}\n\n"
        f"Next signal to watch: {top_trigger}\n\n"
        f"#GameTheory #Forecasting #NLP"
    )

    # 3. Full Markdown Strategic Brief (.md export)
    md_actors_rows = "\n".join(
        f"| {a['name']} | {a.get('role', '')} | {round(float(a['position']), 1)} | {round(float(a['leverage']) * 100)}% | {round(float(a['salience']) * 100)}% | {round(float(a['credibility']) * 100)}% |"
        for a in actors
    )
    md_triggers = "\n".join(f"- {t}" for t in triggers) or "- Watch for binding primary filings or costly actions."
    md_evidence = "\n".join(
        f"- **{ev['actor_name']}** (`{ev['signal_type']}`, pos `{ev['position_delta']:+}`): {ev['quote_or_reason']}"
        for ev in evidence[:8]
    ) or "- Initial baseline stakeholder configuration."

    markdown_report = f"""# Strategic Forecast Report: {scenario['title']}

**Forecast Question:** {scenario['question']}  
**Calibrated Probability:** **{prob_pct}%** ({lean_word})  
**Bargaining Equilibrium:** `{eq_pos:.1f} / 100` *(Threshold: `{threshold:.0f}` · Stability: `{stability_pct}%` · Base Rate: `{round(float(scenario.get('base_rate', 0.5)) * 100)}%`)*  
{f"**Decider:** {decider_line}  " + chr(10) if decider else ""}**Scale:** `{scenario['axis_low_label']}` ↔ `{scenario['axis_high_label']}`

---

## 1. Forecasting Council Synthesis
- **Bottom Line:** {latest_fc.get('synthesis', '—')}
- **Stakeholder Strategist:** {latest_fc.get('strategist_view', '—')}
- **Base-Rate Skeptic:** {latest_fc.get('skeptic_view', '—')}

## 2. Stakeholder Power & Stance Table
| Stakeholder | Role | Position (0–100) | Leverage | Salience | Credibility |
| :--- | :--- | :---: | :---: | :---: | :---: |
{md_actors_rows}

## 3. Top-Rival 2×2 Strategic Regime
- **Matchup:** {(two_p.get('player_1') or {}).get('name', '—')} vs. {(two_p.get('player_2') or {}).get('name', '—')}
- **Diagnosis:** {regime}
{f"- **Cheap-Talk Alert:** {two_p['cheap_talk_alert']}" if two_p.get('cheap_talk_alert') else ""}

## 4. What Would Change This Forecast
{md_triggers}

## 5. De-Spun Evidence Audit Log
{md_evidence}
"""

    provider_used = "deterministic-template"
    if polish_with_llm:
        prompt_data = {
            "title": scenario["title"],
            "question": scenario["question"],
            "probability_pct": prob_pct,
            "verdict": lean_word,
            "equilibrium": round(eq_pos, 1),
            "threshold": threshold,
            "stability_pct": stability_pct,
            "two_player_regime": regime,
            "top_actors": [
                {"name": a["name"], "position": a["position"], "leverage": a["leverage"]}
                for a in top_actors
            ],
            "synthesis": latest_fc.get("synthesis", ""),
            "recent_evidence": recent_ev,
            "watch_trigger": top_trigger,
        }
        default_linkedin, provider_used = generate_json(
            LINKEDIN_POLISH_SYSTEM_PROMPT,
            json.dumps(prompt_data, ensure_ascii=False, indent=2),
            purpose="report",
            validate=lambda raw: require_text(raw, "linkedin_post"),
        )

    return {
        "linkedin_post": default_linkedin,
        "short_post": short_post,
        "markdown_report": markdown_report,
        "provider_used": provider_used,
    }
