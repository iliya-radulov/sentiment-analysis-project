from __future__ import annotations

import json
import math
import re
from collections import Counter
from typing import Any, Dict, List, Set, Tuple

import numpy as np

from .llm_provider import generate_json


STOPWORDS = {
    "the", "and", "for", "that", "with", "this", "from", "just", "will", "have", "has",
    "had", "are", "was", "were", "been", "being", "about", "into", "over", "after",
    "before", "under", "between", "through", "during", "while", "where", "when", "what",
    "which", "their", "there", "these", "those", "they", "them", "then", "than", "also",
    "more", "most", "some", "such", "only", "other", "very", "much", "many", "article",
    "post", "discusses", "reports", "highlights", "according", "author", "text", "body",
    "headline", "notes", "states", "shows", "including", "however", "would", "could",
    "should", "might", "като", "което", "които", "срещу", "това", "след", "според",
}

IMPORTANT_ACRONYMS = {"eu", "ai", "us", "uk", "un", "ev", "ec", "sec", "fed", "ecb", "imf", "nato"}


CLUSTER_SYNTH_SYSTEM_PROMPT = """You are a cross-source media intelligence analyst and echo-chamber auditor.
You receive a cluster of multiple articles/posts covering the SAME underlying story or topic across different sources (and possibly different languages).
Each member includes its source, original headline, spin score, signal type, epistemic role (primary_breaker, independent_corroboration, or derivative_echo), hard facts, and cheap talk.

Synthesize across ALL sources and output STRICT JSON in English:
{
  "title": "Crisp 4-8 word event cluster title",
  "consensus_message": "2-3 sentences stating what the independent evidence actually confirms once spin and echoes are stripped away.",
  "framing_comparison": [
    "Specific contrast showing how Source A framed/spun the story vs Source B",
    "What key caveat or primary fact one source included that another omitted or exaggerated",
    "Note on echo-chamber repetition or cross-language perspective if present"
  ]
}
"""


def _stem_light(word: str) -> str:
    if len(word) >= 6 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) >= 5 and word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


def _tokenize_features(text: str) -> Tuple[List[str], List[str]]:
    low = text.lower()
    raw_words = re.findall(r"[^\W_]+|\d+\^\d+", low, flags=re.UNICODE)
    tokens: List[str] = []
    for w in raw_words:
        if w in STOPWORDS:
            continue
        if len(w) >= 3 or w in IMPORTANT_ACRONYMS or any(ch.isdigit() for ch in w):
            tokens.append(_stem_light(w))

    bigrams = [f"{tokens[i]}_{tokens[i + 1]}" for i in range(len(tokens) - 1)]
    return tokens, bigrams


def _extract_entities(item: Dict[str, Any]) -> Set[str]:
    ents: Set[str] = set()
    for ac in item.get("extracted_actors") or []:
        name = str(ac.get("actor", "")).strip().lower()
        if name:
            ents.add(name)
            for part in re.findall(r"[^\W\d_]{4,}", name, flags=re.UNICODE):
                if part not in STOPWORDS:
                    ents.add(part)

    # Proper nouns, 2+ letter uppercase acronyms (EU, AI, US, EV), hyphenated compounds (open-weights), & numbers
    combined = f"{item.get('original_title', '')} {item.get('core_message', '')}"
    for m in re.findall(r"\b[A-ZА-Я][A-Za-zА-Яа-я0-9\-]{1,}\b", combined):
        low = _stem_light(m.lower())
        if low not in STOPWORDS:
            ents.add(low)
    for comp in re.findall(r"\b[a-zа-я]{3,}-[a-zа-я]{3,}\b", combined.lower()):
        ents.add(_stem_light(comp))
    for num in re.findall(r"\b\d+(?:[\.\^]\d+)?%?\b", combined):
        if len(num) >= 2:
            ents.add(num)
    return ents


def _build_article_representation(item: Dict[str, Any]) -> str:
    # Use distilled de-spun fields (normalized English across languages) so noisy raw prose doesn't dilute L2 norms
    core = (item.get("core_message") or "").strip()
    facts = " ".join(item.get("hard_facts") or [])
    evidence = " ".join(item.get("primary_evidence") or [])
    actors = " ".join(str(a.get("actor", "")) for a in (item.get("extracted_actors") or []))
    title = item.get("original_title") or ""
    if core:
        return f"{core} {core} {facts} {evidence} {actors} {title}"
    raw_head = (item.get("raw_text") or "")[:500]
    return f"{title} {raw_head}"


def compute_similarity_matrix(items: List[Dict[str, Any]]) -> Tuple[np.ndarray, np.ndarray]:
    """
    Returns (hybrid_similarity_matrix, tfidf_cosine_matrix) of shape (N, N).
    Fast, deterministic, pure NumPy (<15ms for hundreds of articles).
    """
    n = len(items)
    if n == 0:
        return np.zeros((0, 0)), np.zeros((0, 0))

    doc_parts = [_tokenize_features(_build_article_representation(it)) for it in items]
    entity_sets = [_extract_entities(it) for it in items]

    df: Counter[str] = Counter()
    for unigrams, bigrams in doc_parts:
        for t in set(unigrams) | set(bigrams):
            df[t] += 1

    vocab = {tok: idx for idx, tok in enumerate(df.keys())}
    v_size = len(vocab)
    if v_size == 0:
        eye = np.eye(n)
        return eye, eye

    mat = np.zeros((n, v_size), dtype=float)
    for i, (unigrams, bigrams) in enumerate(doc_parts):
        tf_uni = Counter(unigrams)
        tf_bi = Counter(bigrams)
        for tok, count in tf_uni.items():
            j = vocab[tok]
            idf = math.log((1.0 + n) / (1.0 + df[tok])) + 1.0
            mat[i, j] = (1.0 + math.log(count)) * idf
        for tok, count in tf_bi.items():
            j = vocab[tok]
            idf = math.log((1.0 + n) / (1.0 + df[tok])) + 1.0
            mat[i, j] = 0.35 * (1.0 + math.log(count)) * idf

    norms = np.linalg.norm(mat, axis=1, keepdims=True)
    norms = np.where(norms < 1e-9, 1.0, norms)
    normed = mat / norms
    cosine = np.clip(normed @ normed.T, 0.0, 1.0)

    hybrid = np.zeros((n, n), dtype=float)
    for i in range(n):
        hybrid[i, i] = 1.0
        for j in range(i + 1, n):
            e_i, e_j = entity_sets[i], entity_sets[j]
            if e_i or e_j:
                inter = len(e_i & e_j)
                union = max(1, len(e_i | e_j))
                # Soft Jaccard + shared-actor bonus
                ent_sim = min(1.0, (inter / union) * 1.6 + (0.12 if inter >= 2 else 0.0))
            else:
                ent_sim = 0.0

            score = 0.70 * float(cosine[i, j]) + 0.30 * ent_sim
            hybrid[i, j] = score
            hybrid[j, i] = score

    return hybrid, cosine


def agglomerative_average_link(sim_matrix: np.ndarray, threshold: float = 0.22) -> List[List[int]]:
    """Average-link agglomerative clustering that prevents transitive chaining."""
    n = sim_matrix.shape[0]
    clusters: List[List[int]] = [[i] for i in range(n)]

    while len(clusters) > 1:
        best_score = -1.0
        best_pair: Tuple[int, int] | None = None

        for a in range(len(clusters)):
            for b in range(a + 1, len(clusters)):
                c_a, c_b = clusters[a], clusters[b]
                sub = sim_matrix[np.ix_(c_a, c_b)]
                avg_sim = float(np.mean(sub))
                if avg_sim > best_score:
                    best_score = avg_sim
                    best_pair = (a, b)

        if best_pair is None or best_score < threshold:
            break

        a, b = best_pair
        clusters[a] = clusters[a] + clusters[b]
        del clusters[b]

    return clusters


def _fact_token_set(item: Dict[str, Any]) -> Set[str]:
    facts_text = " ".join((item.get("hard_facts") or []) + (item.get("primary_evidence") or []))
    if not facts_text.strip():
        facts_text = item.get("core_message") or ""
    return {
        w
        for w in re.findall(r"[^\W_]{4,}|\d+(?:[\.\^]\d+)?", facts_text.lower(), flags=re.UNICODE)
        if w not in STOPWORDS
    }


def _anchor_quality_score(item: Dict[str, Any]) -> float:
    sig_bonus = {"costly_action": 2.5, "mixed": 1.2, "cheap_talk": 0.0}.get(
        item.get("signal_type", "mixed"), 1.0
    )
    ev_count = len(item.get("primary_evidence") or [])
    facts_count = len(item.get("hard_facts") or [])
    spin_penalty = float(item.get("headline_divergence_score", 35)) / 100.0
    return sig_bonus + 0.7 * ev_count + 0.35 * facts_count - 1.4 * spin_penalty


def analyze_cluster_group(
    member_indices: List[int],
    items: List[Dict[str, Any]],
    hybrid_sim: np.ndarray,
    cosine_sim: np.ndarray,
) -> Dict[str, Any]:
    """
    Assigns epistemic roles (primary_breaker, independent_corroboration, derivative_echo),
    computes echo-discounted game-theory weight, deduplicates actor shifts, and drafts framing contrast.
    """
    # Rank members so highest-evidence, lowest-spin source anchors the cluster
    ranked = sorted(
        member_indices,
        key=lambda idx: (_anchor_quality_score(items[idx]), -int(items[idx]["article_id"])),
        reverse=True,
    )

    breaker_idx = ranked[0]
    accepted_independent: List[int] = [breaker_idx]
    known_fact_tokens: Set[str] = set(_fact_token_set(items[breaker_idx]))
    known_evidence: Set[str] = {
        e.strip().lower() for e in (items[breaker_idx].get("primary_evidence") or []) if e.strip()
    }

    member_records: List[Dict[str, Any]] = []
    member_records.append(
        {
            "idx": breaker_idx,
            "article_id": items[breaker_idx]["article_id"],
            "role": "primary_breaker",
            "similarity_score": 1.0,
            "novelty_score": 1.0,
        }
    )

    for idx in ranked[1:]:
        art = items[idx]
        max_cos_to_indep = max(float(cosine_sim[idx, prev]) for prev in accepted_independent)
        avg_sim_to_cluster = float(
            np.mean([hybrid_sim[idx, other] for other in member_indices if other != idx])
        )

        cand_facts = _fact_token_set(art)
        novel_tokens = cand_facts - known_fact_tokens
        novelty_ratio = len(novel_tokens) / max(1, len(cand_facts))

        cand_ev = {e.strip().lower() for e in (art.get("primary_evidence") or []) if e.strip()}
        has_new_primary_ev = bool(cand_ev - known_evidence)

        is_high_spin_cheap_talk = (
            art.get("signal_type") == "cheap_talk"
            and int(art.get("headline_divergence_score", 0)) >= 60
            and not has_new_primary_ev
        )
        is_near_duplicate = max_cos_to_indep >= 0.72 and not has_new_primary_ev

        if is_near_duplicate or is_high_spin_cheap_talk or (novelty_ratio < 0.25 and not has_new_primary_ev):
            role = "derivative_echo"
        else:
            role = "independent_corroboration"
            accepted_independent.append(idx)
            known_fact_tokens |= cand_facts
            known_evidence |= cand_ev

        member_records.append(
            {
                "idx": idx,
                "article_id": art["article_id"],
                "role": role,
                "similarity_score": round(avg_sim_to_cluster, 3),
                "novelty_score": round(novelty_ratio, 3),
            }
        )

    article_count = len(member_records)
    independent_count = sum(1 for m in member_records if m["role"] != "derivative_echo")
    echo_count = article_count - independent_count

    # Diminishing-returns corroboration weight: echoes add 0.0x extra weight!
    effective_weight = round(min(1.65, 1.0 + 0.28 * math.log(max(1, independent_count))), 2)

    spins = [int(items[m["idx"]].get("headline_divergence_score", 0)) for m in member_records]
    min_spin, max_spin = min(spins), max(spins)

    langs = sorted({str(items[m["idx"]].get("detected_language", "en")).lower() for m in member_records})

    # Dominant signal type from independent members (not polluted by cheap-talk echoes)
    indep_signals = [items[m["idx"]].get("signal_type", "mixed") for m in member_records if m["role"] != "derivative_echo"]
    if "costly_action" in indep_signals:
        dominant_signal = "costly_action"
    elif "mixed" in indep_signals:
        dominant_signal = "mixed"
    else:
        dominant_signal = "cheap_talk"

    # Deduplicate & average actor shifts across INDEPENDENT sources only
    actor_buckets: Dict[str, List[Dict[str, Any]]] = {}
    for m in member_records:
        if m["role"] == "derivative_echo":
            continue
        for ac in items[m["idx"]].get("extracted_actors") or []:
            name = str(ac.get("actor", "")).strip()
            if not name:
                continue
            actor_buckets.setdefault(name.lower(), []).append(ac)

    merged_actors: List[Dict[str, Any]] = []
    for _, group in actor_buckets.items():
        display_name = group[0]["actor"]
        avg_pos = sum(float(g.get("position_delta", 0.0)) for g in group) / len(group)
        avg_sal = sum(float(g.get("salience_delta", 0.0)) for g in group) / len(group)
        avg_cred = sum(float(g.get("credibility_delta", 0.0)) for g in group) / len(group)
        merged_actors.append(
            {
                "actor": display_name,
                "stance_summary": group[0].get("stance_summary", ""),
                "position_delta": round(avg_pos, 2),
                "salience_delta": round(avg_sal, 3),
                "credibility_delta": round(avg_cred, 3),
            }
        )

    # Draft clean deterministic title, consensus message & framing comparison
    breaker = items[breaker_idx]
    title = _derive_cluster_title(breaker)

    indep_cores = [
        items[m["idx"]].get("core_message", "")
        for m in member_records
        if m["role"] != "derivative_echo" and items[m["idx"]].get("core_message")
    ]
    consensus_message = indep_cores[0]
    if len(indep_cores) > 1:
        second_first_sent = indep_cores[1].split(". ")[0].strip()
        if second_first_sent and second_first_sent.lower() not in consensus_message.lower():
            consensus_message = f"{consensus_message.rstrip('.')} — corroborated by {items[accepted_independent[1]]['source_name']}: {second_first_sent}."

    framing_comparison: List[str] = []
    lowest_spin_art = min((items[m["idx"]] for m in member_records), key=lambda a: int(a.get("headline_divergence_score", 0)))
    highest_spin_art = max((items[m["idx"]] for m in member_records), key=lambda a: int(a.get("headline_divergence_score", 0)))

    if max_spin - min_spin >= 20:
        framing_comparison.append(
            f"Spin gap of {max_spin - min_spin} pts: {lowest_spin_art['source_name']} stayed grounded "
            f"({min_spin}/100 spin), whereas {highest_spin_art['source_name']} pushed heavier headline framing ({max_spin}/100 spin)."
        )
    else:
        framing_comparison.append(
            f"Consistent framing across {article_count} sources (headline spin range {min_spin}–{max_spin}/100)."
        )

    if echo_count > 0:
        echo_names = ", ".join(
            items[m["idx"]]["source_name"] for m in member_records if m["role"] == "derivative_echo"
        )
        framing_comparison.append(
            f"Echo-chamber filter discounted {echo_count} derivative/high-spin item(s) ({echo_names}) to 0× extra weight so repeated claims don't skew the Arena."
        )
    if len(langs) > 1:
        framing_comparison.append(
            f"Cross-language cluster bridging {', '.join(l.upper() for l in langs)} coverage on the same underlying story."
        )

    return {
        "title": title,
        "consensus_message": consensus_message[:650],
        "framing_comparison": framing_comparison,
        "article_count": article_count,
        "independent_count": independent_count,
        "echo_count": echo_count,
        "min_spin": min_spin,
        "max_spin": max_spin,
        "dominant_signal_type": dominant_signal,
        "effective_weight": effective_weight,
        "languages": langs,
        "extracted_actors": merged_actors,
        "provider_used": "hybrid-tfidf-echo-filter",
        "members": member_records,
    }


def _derive_cluster_title(anchor_item: Dict[str, Any]) -> str:
    # Prefer clean low-spin original title; if anchor had high spin, derive from first clause of core_message
    if int(anchor_item.get("headline_divergence_score", 0)) < 45:
        return str(anchor_item.get("original_title", "Story Cluster"))[:120]
    core = str(anchor_item.get("core_message", "")).split(".")[0].strip()
    return (core[:110] + ("…" if len(core) > 110 else "")) or "Multi-Source Story Cluster"


def build_multi_source_clusters(
    items: List[Dict[str, Any]],
    threshold: float = 0.13,
) -> List[Dict[str, Any]]:
    """
    Clusters analyzed articles and returns only multi-source clusters (size >= 2),
    sorted by article_count desc, then independent_count desc.
    """
    if len(items) < 2:
        return []

    hybrid_sim, cosine_sim = compute_similarity_matrix(items)
    raw_groups = agglomerative_average_link(hybrid_sim, threshold=threshold)

    clusters_out: List[Dict[str, Any]] = []
    for group in raw_groups:
        if len(group) < 2:
            continue
        clusters_out.append(analyze_cluster_group(group, items, hybrid_sim, cosine_sim))

    clusters_out.sort(key=lambda c: (c["article_count"], c["independent_count"]), reverse=True)
    return clusters_out


def synthesize_cluster_with_llm(cluster_payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Runs local Ollama / optional Cloud API over a multi-source cluster to generate
    a deep cross-outlet spin & omission comparison.
    """
    parsed, provider_used = generate_json(
        CLUSTER_SYNTH_SYSTEM_PROMPT,
        json.dumps(cluster_payload, ensure_ascii=False, indent=2),
        timeout=90.0,
    )
    if parsed is None:
        return {
            "updated": False,
            "provider_used": provider_used,
        }

    title = str(parsed.get("title", "")).strip()
    consensus = str(parsed.get("consensus_message", "")).strip()
    comparisons = [str(x).strip() for x in (parsed.get("framing_comparison") or []) if str(x).strip()][:5]

    return {
        "updated": True,
        "title": title[:140] if title else None,
        "consensus_message": consensus[:750] if consensus else None,
        "framing_comparison": comparisons or None,
        "provider_used": provider_used,
    }
