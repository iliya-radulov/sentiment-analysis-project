from __future__ import annotations

import json
from typing import Any, Dict, List

from .llm_provider import generate_json, require_between, require_text, text_list


FORECAST_SYSTEM_PROMPT = """You are a disciplined two-agent forecasting council synthesizing a deterministic game-theory model.
You receive:
1. A scenario question, its base rate and the reason given for it.
2. Deterministic Spatial Bargaining & 2-Actor Nash Equilibrium results.
3. Recent de-spun evidence applied to stakeholder states.
4. "model_probability": the probability that the answer to the question is YES, from that math and the base rate.
5. "decider": if not null, these players can settle the question without anyone else. model_probability then rests on the base rate and on what they want, and NOT on the bargaining result. Discuss whether they will change course, not the balance between all actors.

Produce STRICT JSON with two distinct voices and a calibrated synthesis:
{
  "strategist_view": "<2-3 sentences interpreting actor leverage, coalition shifts, and equilibrium incentives>",
  "skeptic_view": "<2-3 sentences challenging the model using base rates, cheap-talk risks, or missing actors>",
  "synthesis": "<2 concise sentences reconciling both views into a crisp bottom-line forecast>",
  "probability_adjustment": <number -0.15 to 0.15>,
  "invalidation_triggers": [
    "<observable event that would make YES more likely>",
    "<observable event that would make YES less likely>",
    "<key date, formal vote or filing to watch next>"
  ]
}
Replace every <...> with your own text or number.
probability_adjustment is added to model_probability: positive makes YES more likely, negative less likely. Use 0 when you have no specific reason to move it, and make it agree with your synthesis.
An actor's "position" is the outcome it wants on the axis, not how tough it is.
"""


def _clamp(val: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, float(val)))


def model_probability(scenario: Dict[str, Any], game_result: Dict[str, Any]) -> float:
    """
    The math alone, before any LLM adjustment: 75% bargaining result + 25% base rate.

    When one side can decide alone there is nothing to bargain about: 75% base rate +
    25% what the decider wants. It could have acted before, so history counts more.
    Both weights are judgment calls; only resolved questions can show if they are right.
    """
    base_rate = float(scenario["base_rate"])
    decider = game_result["decider"]
    if decider:
        return _clamp(0.75 * base_rate + 0.25 * decider["probability"], 0.03, 0.97)
    return _clamp(0.75 * float(game_result["equilibrium_probability"]) + 0.25 * base_rate, 0.03, 0.97)


def generate_scenario_forecast(
    scenario: Dict[str, Any],
    actors: List[Dict[str, Any]],
    game_result: Dict[str, Any],
    recent_evidence: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Council forecast from the selected LLM. Raises LLMError when that fails."""
    eq_pos = float(game_result["equilibrium_position"])
    eq_prob = float(game_result["equilibrium_probability"])
    base_rate = float(scenario["base_rate"])
    threshold = float(scenario["threshold"])

    math_prob = model_probability(scenario, game_result)

    payload = {
        "scenario": {
            "title": scenario["title"],
            "question": scenario["question"],
            "axis": f"{scenario['axis_low_label']} <-> {scenario['axis_high_label']}",
            "threshold": threshold,
            "base_rate": base_rate,
            "base_rate_reason": scenario.get("base_rate_reason") or "not given",
        },
        "model_probability": round(math_prob, 4),
        "game_theory": {
            "baseline_weighted_median": game_result["baseline_weighted_median"],
            "equilibrium_position": eq_pos,
            "equilibrium_probability": eq_prob,
            "decider": game_result["decider"],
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

    def validate(raw: Dict[str, Any]) -> Dict[str, Any]:
        adj = require_between(raw, "probability_adjustment", -0.15, 0.15)
        final = _clamp(math_prob + adj, 0.03, 0.97)
        return {
            "equilibrium_position": round(eq_pos, 2),
            "probability": round(final, 4),
            "model_probability": round(math_prob, 4),
            "llm_adjustment": round(final - math_prob, 4),
            "strategist_view": require_text(raw, "strategist_view"),
            "skeptic_view": require_text(raw, "skeptic_view"),
            "synthesis": require_text(raw, "synthesis"),
            "invalidation_triggers": text_list(raw, "invalidation_triggers", 5),
        }

    result, provider_used = generate_json(
        FORECAST_SYSTEM_PROMPT,
        json.dumps(payload, ensure_ascii=False, indent=2),
        purpose="forecast",
        validate=validate,
    )
    return {**result, "provider_used": provider_used}
