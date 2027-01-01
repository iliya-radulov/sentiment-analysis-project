from __future__ import annotations

import math
from typing import Any, Dict, List

import numpy as np


def _weighted_median(values: np.ndarray, weights: np.ndarray) -> float:
    order = np.argsort(values)
    v = values[order]
    w = weights[order]
    cum = np.cumsum(w)
    cutoff = 0.5 * float(np.sum(w))
    idx = int(np.searchsorted(cum, cutoff))
    idx = min(idx, len(v) - 1)
    return float(v[idx])


def _sigmoid(x: float) -> float:
    x = max(-30.0, min(30.0, x))
    return 1.0 / (1.0 + math.exp(-x))


# The rating "decisive": can bring the outcome about or block it alone
DECISIVE_LEVERAGE = 0.995


def find_decider(actors: List[Dict[str, Any]], threshold: float) -> Dict[str, Any] | None:
    """
    The players who can settle the question without anyone else, when they all want the
    same side. None when nobody can, or when they oppose each other: that is bargaining.

    China's wish does not lift US sanctions, so the others must not be averaged in here.
    """
    able = [a for a in actors if float(a["leverage"]) >= DECISIVE_LEVERAGE]
    sides = {(float(a["position"]) > threshold) - (float(a["position"]) < threshold) for a in able}
    if len(sides) != 1:
        return None
    position = sum(float(a["position"]) for a in able) / len(able)
    return {
        "names": [a["name"] for a in able],
        "position": round(position, 2),
        "probability": round(_sigmoid((position - threshold) / 10.0), 4),
    }


def run_spatial_bargaining(
    actors: List[Dict[str, Any]],
    threshold: float = 58.0,
    rounds: int = 6,
) -> Dict[str, Any]:
    """
    Expected-Utility Spatial Bargaining Engine (Bueno de Mesquita / KTAB-inspired).

    Each actor i has:
      - position x_i in [0, 100]
      - leverage c_i in (0, 1]
      - salience s_i in (0, 1]
      - credibility r_i in (0, 1]  (discounts pure cheap-talk bluffing)

    Effective bargaining power: w_i = c_i * s_i * (0.5 + 0.5 * r_i).
    In each round, actors evaluate expected coalition support for challenging vs compromising
    with every rival and update their strategic positions toward credible pressure equilibria.
    """
    if not actors:
        return {
            "baseline_weighted_mean": 50.0,
            "baseline_weighted_median": 50.0,
            "equilibrium_position": 50.0,
            "equilibrium_probability": 0.5,
            "polarization_index": 0.0,
            "stability_score": 1.0,
            "coalitions": [],
            "rounds": [],
            "two_player_game": None,
            "decider": None,
        }

    names = [a["name"] for a in actors]
    pos = np.array([float(a["position"]) for a in actors], dtype=float)
    lev = np.array([float(a["leverage"]) for a in actors], dtype=float)
    sal = np.array([float(a["salience"]) for a in actors], dtype=float)
    cred = np.array([float(a["credibility"]) for a in actors], dtype=float)

    # Effective strategic weight accounts for capability, salience, and credibility
    weights = lev * sal * (0.5 + 0.5 * cred)
    weights = np.maximum(weights, 1e-4)

    baseline_mean = float(np.sum(pos * weights) / np.sum(weights))
    baseline_median = _weighted_median(pos, weights)

    n = len(actors)
    current = pos.copy()
    history: List[Dict[str, Any]] = [
        {
            "round": 0,
            "weighted_mean": round(baseline_mean, 2),
            "weighted_median": round(baseline_median, 2),
            "round_equilibrium": round(0.65 * baseline_median + 0.35 * baseline_mean, 2),
            "positions": {names[i]: round(float(current[i]), 2) for i in range(n)},
        }
    ]

    # Scale for utility sensitivity on the [0, 100] axis
    scale = 25.0
    step_rate = 0.28

    for r in range(1, rounds + 1):
        next_pos = current.copy()
        for i in range(n):
            pressure_num = 0.0
            pressure_den = 0.0

            for j in range(n):
                if i == j:
                    continue
                dist_ij = abs(current[i] - current[j])
                if dist_ij < 0.25:
                    continue

                # Coalition vote: every actor k sides with i or j by proximity weighted by w_k
                votes_for_j = 0.0
                votes_for_i = 0.0
                for k in range(n):
                    # Utility difference for actor k between j's position and i's position
                    u_j = -abs(current[k] - current[j]) / 100.0
                    u_i = -abs(current[k] - current[i]) / 100.0
                    margin = u_j - u_i
                    if margin > 0:
                        votes_for_j += weights[k] * margin
                    else:
                        votes_for_i += weights[k] * (-margin)

                # Probability j wins a bilateral showdown against i
                prob_j_wins = _sigmoid((votes_for_j - votes_for_i) * 4.0)

                # Expected pressure exerted by j onto i (scaled by j's salience, credibility, and winning odds)
                expected_pull = weights[j] * prob_j_wins * (1.0 - math.exp(-dist_ij / scale))
                pressure_num += expected_pull * current[j]
                pressure_den += expected_pull

            if pressure_den > 1e-6:
                target = pressure_num / pressure_den
                # High-leverage & high-salience actors resist concession more strongly
                resistance = 0.35 + 0.65 * (lev[i] * sal[i])
                move_fraction = step_rate * (1.0 - 0.55 * resistance)
                next_pos[i] = float(np.clip(current[i] + move_fraction * (target - current[i]), 0.0, 100.0))

        current = next_pos
        r_mean = float(np.sum(current * weights) / np.sum(weights))
        r_median = _weighted_median(current, weights)
        history.append(
            {
                "round": r,
                "weighted_mean": round(r_mean, 2),
                "weighted_median": round(r_median, 2),
                "round_equilibrium": round(0.65 * r_median + 0.35 * r_mean, 2),
                "positions": {names[i]: round(float(current[i]), 2) for i in range(n)},
            }
        )

    # Blend final median (Condorcet-like stability) and mean for predicted equilibrium outcome
    final_mean = float(np.sum(current * weights) / np.sum(weights))
    final_median = _weighted_median(current, weights)
    equilibrium_pos = 0.65 * final_median + 0.35 * final_mean

    # Polarization = weighted std dev normalized to [0, 1]
    variance = float(np.sum(weights * (current - final_mean) ** 2) / np.sum(weights))
    std_dev = math.sqrt(max(0.0, variance))
    polarization = min(1.0, std_dev / 40.0)
    stability = max(0.0, 1.0 - polarization)

    # Convert equilibrium position relative to scenario threshold into a smooth probability
    # More polarization flattens certainty (wider logistic temperature)
    temp = 10.0 + 12.0 * polarization
    eq_prob = _sigmoid((equilibrium_pos - threshold) / temp)

    # Group actors into strategic coalitions around the final equilibrium
    high_bloc = []
    low_bloc = []
    swing_bloc = []
    for i in range(n):
        entry = {
            "name": names[i],
            "initial_position": round(float(pos[i]), 1),
            "final_position": round(float(current[i]), 1),
            "effective_weight": round(float(weights[i]), 3),
        }
        if current[i] >= threshold + 8.0:
            high_bloc.append(entry)
        elif current[i] <= threshold - 8.0:
            low_bloc.append(entry)
        else:
            swing_bloc.append(entry)

    coalitions = [
        {"label": "High-Axis Coalition", "members": high_bloc},
        {"label": "Swing / Broker Bloc", "members": swing_bloc},
        {"label": "Low-Axis Coalition", "members": low_bloc},
    ]

    two_player = solve_two_player_matrix(actors, equilibrium_pos)

    return {
        "baseline_weighted_mean": round(baseline_mean, 2),
        "baseline_weighted_median": round(baseline_median, 2),
        "equilibrium_position": round(equilibrium_pos, 2),
        "equilibrium_probability": round(eq_prob, 4),
        "polarization_index": round(polarization, 3),
        "stability_score": round(stability, 3),
        "coalitions": coalitions,
        "rounds": history,
        "two_player_game": two_player,
        "decider": find_decider(actors, threshold),
    }


def solve_two_player_matrix(
    actors: List[Dict[str, Any]],
    equilibrium_pos: float,
) -> Dict[str, Any] | None:
    """
    Constructs and solves a 2x2 Escalation vs. Compromise strategic game
    between the two strongest opposing actors (one above equilibrium, one below).
    """
    if len(actors) < 2:
        return None

    def score(a: Dict[str, Any]) -> float:
        return float(a["leverage"]) * float(a["salience"]) * (0.5 + 0.5 * float(a["credibility"]))

    above = sorted([a for a in actors if float(a["position"]) >= equilibrium_pos], key=score, reverse=True)
    below = sorted([a for a in actors if float(a["position"]) < equilibrium_pos], key=score, reverse=True)

    if above and below:
        p1, p2 = above[0], below[0]
    else:
        ordered = sorted(actors, key=score, reverse=True)
        p1, p2 = ordered[0], ordered[1]

    # Parameterize 2x2 payoffs: Actions = [0: Compromise, 1: Hardline]
    gap = abs(float(p1["position"]) - float(p2["position"])) / 100.0
    c1, s1, r1 = float(p1["leverage"]), float(p1["salience"]), float(p1["credibility"])
    c2, s2, r2 = float(p2["leverage"]), float(p2["salience"]), float(p2["credibility"])

    # Payoff matrices A (for p1) and B (for p2)
    # (Compromise, Compromise): stable negotiated settlement
    a_cc = round(4.0 - 1.5 * gap + 1.5 * (1.0 - s1), 2)
    b_cc = round(4.0 - 1.5 * gap + 1.5 * (1.0 - s2), 2)

    # (Compromise, Hardline): p2 extracts concession proportional to p2's leverage & credibility
    a_ch = round(1.5 - 2.5 * c2 * r2 - 1.5 * s1, 2)
    b_ch = round(5.5 * c2 * r2 + 2.0 * s2, 2)

    # (Hardline, Compromise): p1 extracts concession
    a_hc = round(5.5 * c1 * r1 + 2.0 * s1, 2)
    b_hc = round(1.5 - 2.5 * c1 * r1 - 1.5 * s2, 2)

    # (Hardline, Hardline): costly deadlock / escalation conflict
    conflict_cost = 4.5 * (0.5 + gap)
    a_hh = round(2.5 * (c1 - c2) - conflict_cost * (1.0 - 0.3 * c1), 2)
    b_hh = round(2.5 * (c2 - c1) - conflict_cost * (1.0 - 0.3 * c2), 2)

    A = np.array([[a_cc, a_ch], [a_hc, a_hh]], dtype=float)
    B = np.array([[b_cc, b_ch], [b_hc, b_hh]], dtype=float)

    actions = ["Compromise", "Hardline"]
    pure_equilibria = []
    for i in range(2):
        for j in range(2):
            best_i = A[i, j] >= A[1 - i, j] - 1e-9
            best_j = B[i, j] >= B[i, 1 - j] - 1e-9
            if best_i and best_j:
                pure_equilibria.append(
                    {
                        "p1_action": actions[i],
                        "p2_action": actions[j],
                        "payoffs": [round(float(A[i, j]), 2), round(float(B[i, j]), 2)],
                    }
                )

    # Compute mixed-strategy Nash equilibrium if interior solution exists
    # p1 plays Compromise with prob p making p2 indifferent; p2 plays Compromise with prob q making p1 indifferent
    denom_q = (A[0, 0] - A[1, 0]) - (A[0, 1] - A[1, 1])
    denom_p = (B[0, 0] - B[0, 1]) - (B[1, 0] - B[1, 1])
    mixed = None
    if abs(denom_q) > 1e-6 and abs(denom_p) > 1e-6:
        q_comp = (A[1, 1] - A[0, 1]) / denom_q
        p_comp = (B[1, 1] - B[1, 0]) / denom_p
        if 0.0 < p_comp < 1.0 and 0.0 < q_comp < 1.0:
            mixed = {
                "p1_compromise_prob": round(float(p_comp), 3),
                "p1_hardline_prob": round(float(1.0 - p_comp), 3),
                "p2_compromise_prob": round(float(q_comp), 3),
                "p2_hardline_prob": round(float(1.0 - q_comp), 3),
            }

    # Strategic diagnosis + cheap-talk bluff check
    low_cred_bluff = []
    if r1 < 0.6 and s1 > 0.6:
        low_cred_bluff.append(p1["name"])
    if r2 < 0.6 and s2 > 0.6:
        low_cred_bluff.append(p2["name"])

    if len(pure_equilibria) == 2:
        regime = "Chicken / Brinkmanship Standoff (2 asymmetric pure equilibria + mixed equilibrium)"
    elif len(pure_equilibria) == 1:
        pe = pure_equilibria[0]
        regime = f"Dominant Outcome: {p1['name']} → {pe['p1_action']}, {p2['name']} → {pe['p2_action']}"
    else:
        regime = "Dynamic Mixed-Strategy Equilibrium (probabilistic bluffing & probing)"

    return {
        "player_1": {"name": p1["name"], "position": p1["position"], "leverage": c1, "credibility": r1},
        "player_2": {"name": p2["name"], "position": p2["position"], "leverage": c2, "credibility": r2},
        "actions": actions,
        "matrix": [
            [
                {"p1": a_cc, "p2": b_cc},
                {"p1": a_ch, "p2": b_ch},
            ],
            [
                {"p1": a_hc, "p2": b_hc},
                {"p1": a_hh, "p2": b_hh},
            ],
        ],
        "pure_equilibria": pure_equilibria,
        "mixed_equilibrium": mixed,
        "regime_summary": regime,
        "cheap_talk_alert": (
            f"Low credibility detected for {', '.join(low_cred_bluff)} — hardline threats may be cheap talk."
            if low_cred_bluff
            else None
        ),
    }
