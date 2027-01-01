from __future__ import annotations

import json
import sqlite3
from typing import Any, Dict, List

from .provenance import sql_not_rule_based


def _clamp(val: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, float(val)))


def compute_source_scorecards(conn: sqlite3.Connection) -> List[Dict[str, Any]]:
    """
    Computes live, transparent credibility & track-record metrics for every source
    (both subscribed RSS feeds and ad-hoc URL / pasted sources), and syncs feed scores.

    Sub-scores (0..100):
      - headline_honesty: 100 - average headline_divergence_score
      - evidence_depth: weighted share of costly_action / mixed signals + primary_evidence citations
      - originality_score: share of clustered appearances that were NOT derivative echoes
      - credibility_pct: empirical composite blended with prior feed baseline when sample size is small
    """
    feeds_by_name: Dict[str, Dict[str, Any]] = {}
    for r in conn.execute("SELECT * FROM feeds").fetchall():
        d = dict(r)
        feeds_by_name[d["name"].strip().lower()] = d

    rows = conn.execute(
        f"""
        SELECT
            a.id AS article_id,
            a.feed_id,
            a.source_name,
            a.source_type,
            an.headline_divergence_score,
            an.signal_type,
            an.hard_facts_json,
            an.primary_evidence_json,
            cm.role AS cluster_role
        FROM articles a
        LEFT JOIN analyses an ON an.article_id = a.id AND {sql_not_rule_based('an.provider_used')}
        LEFT JOIN cluster_members cm ON cm.article_id = a.id
        ORDER BY a.id DESC
        """
    ).fetchall()

    # Count how many times each source contributed applied evidence to Arena scenarios
    applied_counts: Dict[str, int] = {}
    for er in conn.execute(
        """
        SELECT a.source_name, COUNT(*) AS cnt
        FROM evidence_log el
        JOIN articles a ON a.id = el.article_id
        GROUP BY a.source_name
        """
    ).fetchall():
        applied_counts[er["source_name"].strip().lower()] = int(er["cnt"])

    # Track directional accuracy of each source's shifts against resolved scenarios
    forecast_hits: Dict[str, int] = {}
    forecast_misses: Dict[str, int] = {}
    for hr in conn.execute(
        """
        SELECT a.source_name, el.position_delta, s.resolved_outcome
        FROM evidence_log el
        JOIN articles a ON a.id = el.article_id
        JOIN scenarios s ON s.id = el.scenario_id
        WHERE s.resolved_outcome IS NOT NULL AND ABS(el.position_delta) > 0.05
        """
    ).fetchall():
        skey = hr["source_name"].strip().lower()
        p_delta = float(hr["position_delta"])
        out_val = float(hr["resolved_outcome"])
        if (p_delta > 0 and out_val >= 0.5) or (p_delta < 0 and out_val < 0.5):
            forecast_hits[skey] = forecast_hits.get(skey, 0) + 1
        else:
            forecast_misses[skey] = forecast_misses.get(skey, 0) + 1

    grouped: Dict[str, List[sqlite3.Row]] = {}
    display_names: Dict[str, str] = {}
    for r in rows:
        key = (r["source_name"] or "Unknown Source").strip().lower()
        grouped.setdefault(key, []).append(r)
        display_names.setdefault(key, r["source_name"])

    # Ensure subscribed feeds with 0 fetched articles still appear clearly
    for key, f in feeds_by_name.items():
        grouped.setdefault(key, [])
        display_names.setdefault(key, f["name"])

    scorecards: List[Dict[str, Any]] = []

    for key, art_rows in grouped.items():
        feed = feeds_by_name.get(key)
        prior = float(feed["credibility_score"]) * 100.0 if feed else 50.0
        tier = feed["source_tier"] if feed else ("paste" if any(r["source_type"] == "paste" for r in art_rows) else "context")

        analyzed = [r for r in art_rows if r["headline_divergence_score"] is not None]
        n = len(analyzed)

        if n == 0:
            honesty = round(prior)
            evidence_depth = round(prior * 0.9)
            originality = 100
            cred_pct = round(prior)
            costly_count = 0
            cheap_count = 0
            echo_count = 0
            avg_spin = round(100 - prior)
        else:
            spins = [int(r["headline_divergence_score"]) for r in analyzed]
            avg_spin = round(sum(spins) / n)
            honesty = round(_clamp(100.0 - sum(spins) / n, 0.0, 100.0))

            ev_scores = []
            costly_count = 0
            cheap_count = 0
            echo_count = 0
            non_echo_clustered = 0
            total_clustered = 0

            for r in analyzed:
                sig = r["signal_type"]
                if sig == "costly_action":
                    costly_count += 1
                    base_ev = 88.0
                elif sig == "mixed":
                    base_ev = 58.0
                else:
                    cheap_count += 1
                    base_ev = 20.0

                prim = json.loads(r["primary_evidence_json"] or "[]")
                facts = json.loads(r["hard_facts_json"] or "[]")
                bonus = min(12.0, len(prim) * 6.0 + min(2, len(facts)) * 2.0)
                ev_scores.append(_clamp(base_ev + bonus, 5.0, 100.0))

                if r["cluster_role"]:
                    total_clustered += 1
                    if r["cluster_role"] == "derivative_echo":
                        echo_count += 1
                    else:
                        non_echo_clustered += 1

            evidence_depth = round(sum(ev_scores) / n)
            if total_clustered > 0:
                originality = round((non_echo_clustered / total_clustered) * 100.0)
            else:
                # Unclustered standalone articles aren't echoes, slight discount if pure cheap talk
                originality = round(100.0 - (cheap_count / n) * 25.0)

            empirical = 0.42 * honesty + 0.38 * evidence_depth + 0.20 * originality
            # Subscribed feeds blend gently with their tier prior; ad-hoc pasted/URL sources reflect their actual text directly
            prior_strength = 0.9 if feed else 0.35
            empirical_weight = n / (n + prior_strength)
            outcome_bonus = (forecast_hits.get(key, 0) - forecast_misses.get(key, 0)) * 3.5
            cred_pct = round(
                _clamp(
                    empirical_weight * empirical + (1.0 - empirical_weight) * prior + outcome_bonus,
                    5.0,
                    98.0,
                )
            )

            if feed and n >= 1:
                conn.execute(
                    "UPDATE feeds SET credibility_score = ? WHERE id = ?",
                    (round(cred_pct / 100.0, 3), feed["id"]),
                )

        if cred_pct >= 75:
            verdict = "High-Signal Source"
        elif cred_pct >= 52:
            verdict = "Moderate / Mixed Framing"
        else:
            verdict = "High-Spin / Echo Risk"

        scorecards.append(
            {
                "source_name": display_names[key],
                "feed_id": feed["id"] if feed else None,
                "source_tier": tier,
                "article_count": len(art_rows),
                "analyzed_count": n,
                "arena_contributions": applied_counts.get(key, 0),
                "forecast_hits": forecast_hits.get(key, 0),
                "forecast_misses": forecast_misses.get(key, 0),
                "credibility_pct": int(cred_pct),
                "headline_honesty_pct": int(honesty),
                "evidence_depth_pct": int(evidence_depth),
                "originality_pct": int(originality),
                "avg_spin": int(avg_spin),
                "costly_action_count": costly_count,
                "cheap_talk_count": cheap_count,
                "echo_count": echo_count,
                "verdict": verdict,
            }
        )

    scorecards.sort(key=lambda s: (s["analyzed_count"] > 0, s["credibility_pct"], s["analyzed_count"]), reverse=True)
    return scorecards
