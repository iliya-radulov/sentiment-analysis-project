from __future__ import annotations

import json
from typing import Any, Dict, List

from .llm_provider import generate_json


FORECAST_SYSTEM_PROMPT = """You are a disciplined two-agent forecasting council synthesizing a deterministic game-theory model.
You receive:
1. A scenario question and its historical base rate.
2. Deterministic Spatial Bargaining & 2-Actor Nash Equilibrium results.
3. Recent de-spun evidence applied to stakeholder states.

Produce STRICT JSON with two distinct voices and a calibrated synthesis:
{
  "strategist_view": "2-3 sentences interpreting actor leverage, coalition shifts, and equilibrium incentives.",
  "skeptic_view": "2-3 sentences challenging the model using base rates, cheap-talk risks, or missing actors.",
  "synthesis": "2 concise sentences reconciling both views into a crisp bottom-line forecast.",
  "probability_adjustment": 0.0,
  "invalidation_triggers": [
    "Concrete observable event that would significantly push probability UP",
    "Concrete observable event that would significantly push probability DOWN",
    "Key date or formal vote/filing to watch next"
  ]
}
Keep probability_adjustment strictly between -0.15 and +0.15 (anchored to the game-theory equilibrium + base rate).
"""


def _clamp(val: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, float(val)))


def generate_scenario_forecast(
    scenario: Dict[str, Any],
    actors: List[Dict[str, Any]],
    game_result: Dict[str, Any],
    recent_evidence: List[Dict[str, Any]],
) -> Dict[str, Any]:
    eq_pos = float(game_result["equilibrium_position"])
    eq_prob = float(game_result["equilibrium_probability"])
    base_rate = float(scenario["base_rate"])
    threshold = float(scenario["threshold"])

    # Anchor probability: 75% deterministic game-theory model + 25% base rate prior
    anchored_prob = 0.75 * eq_prob + 0.25 * base_rate

    payload = {
        "scenario": {
            "title": scenario["title"],
            "question": scenario["question"],
            "axis": f"{scenario['axis_low_label']} <-> {scenario['axis_high_label']}",
            "threshold": threshold,
            "base_rate": base_rate,
        },
        "game_theory": {
            "baseline_weighted_median": game_result["baseline_weighted_median"],
            "equilibrium_position": eq_pos,
            "equilibrium_probability": eq_prob,
            "polarization_index": game_result["polarization_index"],
            "two_player_regime": (game_result.get("two_player_game") or {}).get("regime_summary"),
            "cheap_talk_alert": (game_result.get("two_player_game") or {}).get("cheap_talk_alert"),
        },
        "actors": [
            {
                "name": a["name"],
                "position": a["position"],
                "leverage": a["leverage"],
                "salience": a["salience"],
                "credibility": a["credibility"],
            }
            for a in actors
        ],
        "recent_evidence": recent_evidence[:6],
    }

    parsed, provider_used = generate_json(
        FORECAST_SYSTEM_PROMPT,
        json.dumps(payload, indent=2),
    )

    if parsed is not None:
        adj = _clamp(parsed.get("probability_adjustment", 0.0), -0.15, 0.15)
        final_prob = round(_clamp(anchored_prob + adj, 0.03, 0.97), 4)
        triggers = [str(x).strip() for x in (parsed.get("invalidation_triggers") or []) if str(x).strip()][:5]
        return {
            "equilibrium_position": round(eq_pos, 2),
            "probability": final_prob,
            "strategist_view": str(parsed.get("strategist_view", "")).strip(),
            "skeptic_view": str(parsed.get("skeptic_view", "")).strip(),
            "synthesis": str(parsed.get("synthesis", "")).strip(),
            "invalidation_triggers": triggers,
            "provider_used": provider_used,
        }

    # Deterministic analytical synthesis when LLM is offline
    top_actors = sorted(
        actors,
        key=lambda a: float(a["leverage"]) * float(a["salience"]),
        reverse=True,
    )
    lead_names = ", ".join(a["name"] for a in top_actors[:2]) if top_actors else "key actors"
    delta_from_threshold = eq_pos - threshold
    direction_phrase = "above" if delta_from_threshold >= 0 else "below"
    two_player = game_result.get("two_player_game") or {}
    regime = two_player.get("regime_summary", "Multi-party bargaining convergence")

    strategist_view = (
        f"After 6 rounds of spatial bargaining, coalition gravity pulls the equilibrium to {eq_pos:.1f}/100 "
        f"({abs(delta_from_threshold):.1f} pts {direction_phrase} the {threshold:.0f} threshold), driven chiefly by "
        f"{lead_names}. Bilateral matrix dynamics indicate: {regime}."
    )
    skeptic_view = (
        f"Base-rate anchoring ({base_rate * 100:.0f}%) and a polarization index of "
        f"{game_result['polarization_index']:.2f} caution against overconfidence. "
        f"{two_player.get('cheap_talk_alert') or 'Watch for unverified rhetoric masquerading as costly commitment.'}"
    )
    synthesis = (
        f"Blending the game-theory equilibrium ({eq_prob * 100:.0f}%) with the base rate ({base_rate * 100:.0f}%) "
        f"yields a calibrated forecast of {anchored_prob * 100:.0f}%. Future costly actions—not headlines—will decide "
        f"whether the swing bloc crosses {threshold:.0f}."
    )
    triggers = [
        f"A costly formal action shifting {top_actors[0]['name'] if top_actors else 'the lead actor'} by more than 8 points.",
        "Breakdown or formal alignment of the swing/broker coalition.",
        "Publication of binding primary documents (legislation, filings, or official votes) replacing informal memos.",
    ]

    return {
        "equilibrium_position": round(eq_pos, 2),
        "probability": round(_clamp(anchored_prob, 0.03, 0.97), 4),
        "strategist_view": strategist_view,
        "skeptic_view": skeptic_view,
        "synthesis": synthesis,
        "invalidation_triggers": triggers,
        "provider_used": provider_used,
    }
