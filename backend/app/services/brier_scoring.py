from __future__ import annotations

import sqlite3
from typing import Any, Dict, List

from .provenance import sql_not_rule_based


def brier_score(probability: float, outcome: float) -> float:
    p = max(0.0, min(1.0, float(probability)))
    o = 1.0 if float(outcome) >= 0.5 else 0.0
    return (p - o) ** 2


def brier_verdict(score: float) -> str:
    if score <= 0.09:
        return "Sharp Hit"
    if score <= 0.25:
        return "Calibrated (Beats Coin Flip)"
    return "Miss (Worse than Coin Flip)"


def compute_scenario_brier(conn: sqlite3.Connection, scenario_row: Dict[str, Any]) -> Dict[str, Any] | None:
    if scenario_row.get("resolved_outcome") is None:
        return None

    outcome = float(scenario_row["resolved_outcome"])
    base_rate = float(scenario_row.get("base_rate", 0.5))

    fc_rows = conn.execute(
        f"""
        SELECT probability, equilibrium_position, created_at FROM forecasts
        WHERE scenario_id = ? AND {sql_not_rule_based('provider_used')}
        ORDER BY id ASC
        """,
        (scenario_row["id"],),
    ).fetchall()

    if not fc_rows:
        return None  # Resolved, but no real forecast was ever made: nothing to score.

    probs = [float(r["probability"]) for r in fc_rows]
    initial_prob = probs[0]
    final_prob = probs[-1]
    final_eq = float(fc_rows[-1]["equilibrium_position"])

    final_bs = brier_score(final_prob, outcome)
    initial_bs = brier_score(initial_prob, outcome)
    traj_bs = sum(brier_score(p, outcome) for p in probs) / len(probs)
    base_bs = brier_score(base_rate, outcome)

    # Positive skill % means better (lower) Brier score than 0.25 coin-flip baseline
    skill_vs_coinflip = ((0.25 - final_bs) / 0.25) * 100.0
    directional_hit = (final_prob >= 0.5 and outcome >= 0.5) or (final_prob < 0.5 and outcome < 0.5)

    return {
        "scenario_id": scenario_row["id"],
        "title": scenario_row["title"],
        "question": scenario_row["question"],
        "outcome": 1 if outcome >= 0.5 else 0,
        "outcome_label": "YES (Happened)" if outcome >= 0.5 else "NO (Did Not Happen)",
        "resolution_notes": scenario_row.get("resolution_notes") or "",
        "resolved_at": scenario_row.get("resolved_at"),
        "forecast_runs": len(probs),
        "initial_probability": round(initial_prob, 4),
        "final_probability": round(final_prob, 4),
        "final_equilibrium": round(final_eq, 2),
        "base_rate": round(base_rate, 4),
        "brier_score": round(final_bs, 4),
        "initial_brier_score": round(initial_bs, 4),
        "trajectory_brier_score": round(traj_bs, 4),
        "base_rate_brier_score": round(base_bs, 4),
        "skill_vs_coinflip_pct": round(skill_vs_coinflip, 1),
        "brier_improvement_over_base": round(base_bs - final_bs, 4),
        "directional_hit": directional_hit,
        "verdict": brier_verdict(final_bs),
    }


def compute_global_scoreboard(conn: sqlite3.Connection) -> Dict[str, Any]:
    rows = [dict(r) for r in conn.execute("SELECT * FROM scenarios ORDER BY updated_at DESC, id DESC").fetchall()]
    active_count = sum(1 for r in rows if r.get("resolved_outcome") is None)

    resolved_items: List[Dict[str, Any]] = []
    for r in rows:
        item = compute_scenario_brier(conn, r)
        if item is not None:
            resolved_items.append(item)

    resolved_items.sort(key=lambda x: x["resolved_at"] or "", reverse=True)
    n = len(resolved_items)
    unscored_count = len(rows) - active_count - n

    if n == 0:
        return {
            "resolved_count": 0,
            "active_count": active_count,
            "unscored_count": unscored_count,
            "mean_brier_score": None,
            "mean_trajectory_brier": None,
            "mean_base_rate_brier": None,
            "skill_vs_coinflip_pct": None,
            "skill_vs_baserate_pct": None,
            "hit_rate_pct": None,
            "calibration_buckets": _build_calibration_buckets([]),
            "resolved_scenarios": [],
        }

    mean_bs = sum(x["brier_score"] for x in resolved_items) / n
    mean_traj = sum(x["trajectory_brier_score"] for x in resolved_items) / n
    mean_base = sum(x["base_rate_brier_score"] for x in resolved_items) / n
    hits = sum(1 for x in resolved_items if x["directional_hit"])

    skill_coin = ((0.25 - mean_bs) / 0.25) * 100.0
    skill_base = (((mean_base - mean_bs) / mean_base) * 100.0) if mean_base > 1e-6 else 0.0

    return {
        "resolved_count": n,
        "active_count": active_count,
        "unscored_count": unscored_count,
        "mean_brier_score": round(mean_bs, 4),
        "mean_trajectory_brier": round(mean_traj, 4),
        "mean_base_rate_brier": round(mean_base, 4),
        "skill_vs_coinflip_pct": round(skill_coin, 1),
        "skill_vs_baserate_pct": round(skill_base, 1),
        "hit_rate_pct": round((hits / n) * 100.0, 1),
        "calibration_buckets": _build_calibration_buckets(resolved_items),
        "resolved_scenarios": resolved_items,
    }


def _build_calibration_buckets(resolved_items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    specs = [
        ("Low (0–35%)", 0.0, 0.35),
        ("Toss-Up (35–65%)", 0.35, 0.65),
        ("High (65–100%)", 0.65, 1.01),
    ]
    buckets = []
    for label, lo, hi in specs:
        sub = [x for x in resolved_items if lo <= x["final_probability"] < hi]
        if sub:
            avg_pred = round((sum(x["final_probability"] for x in sub) / len(sub)) * 100.0, 1)
            actual_rate = round((sum(x["outcome"] for x in sub) / len(sub)) * 100.0, 1)
        else:
            avg_pred = round(((lo + min(1.0, hi)) / 2.0) * 100.0, 1)
            actual_rate = None
        buckets.append(
            {
                "label": label,
                "count": len(sub),
                "avg_predicted_pct": avg_pred,
                "actual_yes_pct": actual_rate,
            }
        )
    return buckets
