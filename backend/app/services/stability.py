"""What repeated runs of the same question agree on. Pure math, no LLM."""
from __future__ import annotations

from collections import Counter
from statistics import median
from typing import Any, Dict, List, Optional

from .forecaster import model_probability
from .game_theory import run_spatial_bargaining

NUMBERS = ("position", "leverage", "salience", "credibility")


def _spread(values: List[float], digits: int) -> Dict[str, float]:
    return {
        "median": round(median(values), digits),
        "min": round(min(values), digits),
        "max": round(max(values), digits),
    }


def number_pattern(actors: List[Dict[str, Any]]) -> Optional[str]:
    """
    "countdown" or "identical" when a run's ratings follow the list instead of the players:
    at least 70% of the steps from one player to the next are the same. A countdown needs two
    of the three columns. "identical" needs all three: with five words per scale, players
    that were judged one by one often share a word.
    """
    if len(actors) < 4:
        return None
    hits = {"countdown": 0, "identical": 0}
    for key in ("leverage", "salience", "credibility"):
        steps = [round(b[key] - a[key], 2) for a, b in zip(actors, actors[1:])]
        step, count = Counter(steps).most_common(1)[0]
        if count >= 0.7 * len(steps) and step <= 0:
            hits["identical" if step == 0 else "countdown"] += 1
    if hits["identical"] == 3:
        return "identical"
    return "countdown" if hits["countdown"] >= 2 else None


def math_result(actors: List[Dict[str, Any]], threshold: float, base_rate: float) -> Dict[str, Any]:
    game = run_spatial_bargaining(actors, threshold=threshold)
    return {
        "equilibrium_position": game["equilibrium_position"],
        "probability": round(model_probability({"base_rate": base_rate}, game), 4),
        "decider": game["decider"],
    }


def summarize(runs: List[Dict[str, Any]], threshold: float) -> Optional[Dict[str, Any]]:
    """
    `runs` are the successful ones: {"base_rate", "base_rate_reason", "actors", "probability"}.

    The consensus keeps players named in at least half of the runs, with the median of
    each number. It is None when fewer than two players are that stable.
    """
    if not runs:
        return None
    n = len(runs)

    grouped: Dict[str, List[Dict[str, Any]]] = {}
    for run in runs:
        for actor in run["actors"]:
            grouped.setdefault(actor["name"].casefold(), []).append(actor)

    players = []
    for entries in grouped.values():
        wanted = [e["position"] for e in entries]
        # The explanation must come from a run that agrees with the median, not just from the first
        typical = min(entries, key=lambda e: abs(e["position"] - median(wanted)))
        players.append(
            {
                "name": entries[0]["name"],
                "role": typical["role"],
                "notes": typical["notes"],
                "sides": {
                    "low": sum(p < threshold for p in wanted),
                    "undecided": sum(p == threshold for p in wanted),
                    "high": sum(p > threshold for p in wanted),
                },
                "appears": len(entries),
                "in_article": sum(1 for e in entries if e["in_article"]),
                "stable": 2 * len(entries) >= n,
                "switches_side": min(wanted) < threshold < max(wanted),
                **{key: _spread([e[key] for e in entries], 1 if key == "position" else 2) for key in NUMBERS},
            }
        )
    players.sort(key=lambda p: (-p["appears"], -p["leverage"]["median"] * p["salience"]["median"], p["name"]))

    base = _spread([r["base_rate"] for r in runs], 2)
    reason = min(runs, key=lambda r: abs(r["base_rate"] - base["median"]))["base_rate_reason"]

    consensus = None
    stable = [p for p in players if p["stable"]]
    if len(stable) >= 2:
        actors = [
            {
                "name": p["name"],
                "role": p["role"],
                "notes": p["notes"],
                **{key: p[key]["median"] for key in NUMBERS},
            }
            for p in stable
        ]
        consensus = {
            "actors": actors,
            "base_rate": base["median"],
            "base_rate_reason": reason,
            **math_result(actors, threshold, base["median"]),
        }

    return {
        "runs": n,
        "patterns": {
            name: sum(1 for r in runs if number_pattern(r["actors"]) == name) for name in ("countdown", "identical")
        },
        "probability": _spread([r["probability"] for r in runs], 4),
        "base_rate": base,
        "players": players,
        "consensus": consensus,
    }
