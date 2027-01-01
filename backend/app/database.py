from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Iterator

from .config import get_db_path


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


@contextmanager
def get_conn() -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(str(get_db_path()))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS feeds (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    url TEXT NOT NULL UNIQUE,
    category TEXT NOT NULL DEFAULT 'general',
    source_tier TEXT NOT NULL DEFAULT 'context',
    credibility_score REAL NOT NULL DEFAULT 0.65,
    last_fetched_at TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS articles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    feed_id INTEGER REFERENCES feeds(id) ON DELETE SET NULL,
    source_name TEXT NOT NULL,
    url TEXT UNIQUE,
    original_title TEXT NOT NULL,
    raw_text TEXT NOT NULL,
    published_at TEXT,
    ingested_at TEXT NOT NULL,
    source_type TEXT NOT NULL DEFAULT 'rss'
);

CREATE TABLE IF NOT EXISTS analyses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    article_id INTEGER NOT NULL UNIQUE REFERENCES articles(id) ON DELETE CASCADE,
    provider_used TEXT NOT NULL,
    detected_language TEXT NOT NULL DEFAULT 'en',
    core_message TEXT NOT NULL,
    headline_divergence_score INTEGER NOT NULL,
    spin_explanation TEXT NOT NULL,
    signal_type TEXT NOT NULL,
    hard_facts_json TEXT NOT NULL,
    cheap_talk_json TEXT NOT NULL,
    primary_evidence_json TEXT NOT NULL,
    extracted_actors_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS scenarios (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    question TEXT NOT NULL,
    axis_low_label TEXT NOT NULL,
    axis_high_label TEXT NOT NULL,
    threshold REAL NOT NULL DEFAULT 60.0,
    base_rate REAL NOT NULL DEFAULT 0.5,
    status TEXT NOT NULL DEFAULT 'active',
    resolved_outcome REAL,
    resolution_notes TEXT NOT NULL DEFAULT '',
    resolved_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS actors (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    scenario_id INTEGER NOT NULL REFERENCES scenarios(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT '',
    position REAL NOT NULL,
    leverage REAL NOT NULL,
    salience REAL NOT NULL,
    credibility REAL NOT NULL,
    notes TEXT NOT NULL DEFAULT '',
    UNIQUE(scenario_id, name)
);

CREATE TABLE IF NOT EXISTS evidence_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    scenario_id INTEGER NOT NULL REFERENCES scenarios(id) ON DELETE CASCADE,
    article_id INTEGER REFERENCES articles(id) ON DELETE SET NULL,
    actor_name TEXT NOT NULL,
    position_delta REAL NOT NULL,
    salience_delta REAL NOT NULL,
    credibility_delta REAL NOT NULL,
    signal_type TEXT NOT NULL,
    quote_or_reason TEXT NOT NULL,
    applied_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS forecasts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    scenario_id INTEGER NOT NULL REFERENCES scenarios(id) ON DELETE CASCADE,
    equilibrium_position REAL NOT NULL,
    probability REAL NOT NULL,
    strategist_view TEXT NOT NULL,
    skeptic_view TEXT NOT NULL,
    synthesis TEXT NOT NULL,
    invalidation_triggers_json TEXT NOT NULL,
    provider_used TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS llm_calls (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    purpose TEXT NOT NULL,
    provider TEXT NOT NULL,
    model TEXT NOT NULL,
    model_version TEXT NOT NULL DEFAULT '',
    temperature REAL NOT NULL,
    messages_json TEXT NOT NULL,
    raw_response TEXT NOT NULL,
    ok INTEGER NOT NULL,
    error_code TEXT,
    error_message TEXT,
    duration_ms INTEGER NOT NULL,
    num_ctx INTEGER,
    prompt_tokens INTEGER,
    base_url TEXT
);

CREATE TABLE IF NOT EXISTS batches (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    article_id INTEGER REFERENCES articles(id) ON DELETE SET NULL,
    article_title TEXT NOT NULL,
    title TEXT NOT NULL,
    question TEXT NOT NULL,
    axis_low_label TEXT NOT NULL,
    axis_high_label TEXT NOT NULL,
    threshold REAL NOT NULL,
    requested_runs INTEGER NOT NULL,
    model TEXT NOT NULL,
    status TEXT NOT NULL,
    error TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS batch_runs (
    batch_id INTEGER NOT NULL REFERENCES batches(id) ON DELETE CASCADE,
    idx INTEGER NOT NULL,
    error TEXT,
    base_rate REAL,
    base_rate_reason TEXT NOT NULL DEFAULT '',
    actors_json TEXT NOT NULL,
    equilibrium_position REAL,
    probability REAL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (batch_id, idx)
);

CREATE TABLE IF NOT EXISTS clusters (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    consensus_message TEXT NOT NULL,
    framing_comparison_json TEXT NOT NULL,
    article_count INTEGER NOT NULL,
    independent_count INTEGER NOT NULL,
    echo_count INTEGER NOT NULL,
    min_spin INTEGER NOT NULL,
    max_spin INTEGER NOT NULL,
    dominant_signal_type TEXT NOT NULL,
    effective_weight REAL NOT NULL,
    languages_json TEXT NOT NULL,
    extracted_actors_json TEXT NOT NULL,
    provider_used TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS cluster_members (
    cluster_id INTEGER NOT NULL REFERENCES clusters(id) ON DELETE CASCADE,
    article_id INTEGER NOT NULL UNIQUE REFERENCES articles(id) ON DELETE CASCADE,
    role TEXT NOT NULL,
    similarity_score REAL NOT NULL,
    novelty_score REAL NOT NULL,
    PRIMARY KEY (cluster_id, article_id)
);
"""


def _run_migrations(conn: sqlite3.Connection) -> None:
    cols = {r[1] for r in conn.execute("PRAGMA table_info(analyses)").fetchall()}
    if "detected_language" not in cols:
        conn.execute("ALTER TABLE analyses ADD COLUMN detected_language TEXT NOT NULL DEFAULT 'en'")

    sc_cols = {r[1] for r in conn.execute("PRAGMA table_info(scenarios)").fetchall()}
    if "resolved_outcome" not in sc_cols:
        conn.execute("ALTER TABLE scenarios ADD COLUMN resolved_outcome REAL")
    if "resolution_notes" not in sc_cols:
        conn.execute("ALTER TABLE scenarios ADD COLUMN resolution_notes TEXT NOT NULL DEFAULT ''")
    if "resolved_at" not in sc_cols:
        conn.execute("ALTER TABLE scenarios ADD COLUMN resolved_at TEXT")
    if "generated_by" not in sc_cols:
        conn.execute("ALTER TABLE scenarios ADD COLUMN generated_by TEXT NOT NULL DEFAULT ''")
        # v1.x filled scenarios with invented actors when the LLM failed; mark those once.
        conn.execute(
            """
            UPDATE scenarios SET generated_by = 'rule-based'
            WHERE id IN (
                SELECT scenario_id FROM actors
                WHERE role = 'Extracted entity from source text' OR notes LIKE 'Starter stakeholder (%'
            )
            """
        )

    if "base_rate_reason" not in sc_cols:
        conn.execute("ALTER TABLE scenarios ADD COLUMN base_rate_reason TEXT NOT NULL DEFAULT ''")

    fc_cols = {r[1] for r in conn.execute("PRAGMA table_info(forecasts)").fetchall()}
    for col in ("model_probability", "llm_adjustment"):
        if col not in fc_cols:
            conn.execute(f"ALTER TABLE forecasts ADD COLUMN {col} REAL")

    call_cols = {r[1] for r in conn.execute("PRAGMA table_info(llm_calls)").fetchall()}
    for col in ("num_ctx", "prompt_tokens"):
        if col not in call_cols:
            conn.execute(f"ALTER TABLE llm_calls ADD COLUMN {col} INTEGER")
    if "base_url" not in call_cols:
        conn.execute("ALTER TABLE llm_calls ADD COLUMN base_url TEXT")

    art_cols = {r[1] for r in conn.execute("PRAGMA table_info(articles)").fetchall()}
    if "analysis_error" not in art_cols:
        conn.execute("ALTER TABLE articles ADD COLUMN analysis_error TEXT")


def init_db(seed_demo: bool = True) -> None:
    with get_conn() as conn:
        conn.executescript(SCHEMA_SQL)
        _run_migrations(conn)
        if seed_demo:
            _seed_demo_data_if_empty(conn)


def _seed_demo_data_if_empty(conn: sqlite3.Connection) -> None:
    scenario_count = conn.execute("SELECT COUNT(*) FROM scenarios").fetchone()[0]
    if scenario_count > 0:
        return

    now = utc_now_iso()

    # 1. Starter pack of unofficial / independent RSS feeds
    starter_feeds = [
        (
            "Simon Willison's Weblog",
            "https://simonwillison.net/atom/everything/",
            "ai-tech",
            "context",
            0.84,
        ),
        (
            "Marginal Revolution",
            "https://marginalrevolution.com/feed",
            "macro-policy",
            "context",
            0.78,
        ),
        (
            "Astral Codex Ten",
            "https://www.astralcodexten.com/feed",
            "analysis",
            "context",
            0.76,
        ),
        (
            "Hacker News Frontpage",
            "https://hnrss.org/frontpage",
            "tech-pulse",
            "pulse",
            0.55,
        ),
    ]
    for name, url, category, tier, cred in starter_feeds:
        conn.execute(
            """
            INSERT OR IGNORE INTO feeds (name, url, category, source_tier, credibility_score, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (name, url, category, tier, cred, now),
        )

    # 2. Seed one realistic Demo Scenario
    cur = conn.execute(
        """
        INSERT INTO scenarios (
            title, question, axis_low_label, axis_high_label, threshold, base_rate, status,
            generated_by, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, 'active', 'seed-demo', ?, ?)
        """,
        (
            "EU AI Enforcement & Open-Weights Mandate",
            "Will the EU enforce strict systemic-risk compliance rules on open-weights AI models without broad SME exemptions before Q4?",
            "0 — Broad Exemptions & Delay",
            "100 — Strict Immediate Enforcement",
            58.0,
            0.48,
            now,
            now,
        ),
    )
    scenario_id = cur.lastrowid

    demo_actors = [
        (
            "EU AI Office",
            "Primary regulator drafting technical enforcement codes",
            78.0,
            0.85,
            0.90,
            0.80,
            "Institutionally committed to statutory deadlines, but sensitive to member-state competitiveness pushback.",
        ),
        (
            "Member State Tech Ministries",
            "France, Germany & Italy industrial policy bloc",
            36.0,
            0.82,
            0.76,
            0.72,
            "Publicly supports AI safety while privately lobbying for open-weights carve-outs to protect local champions.",
        ),
        (
            "European Open-Source Coalition",
            "Open-weights labs, university consortia & developer groups",
            18.0,
            0.46,
            0.92,
            0.74,
            "High salience and strong technical credibility; relies on aligning with national ministries.",
        ),
        (
            "US Frontier Labs",
            "Large proprietary model providers operating in the EU",
            64.0,
            0.72,
            0.68,
            0.55,
            "Mixed incentives: dislikes compliance overhead on itself, yet prefers strict compute thresholds that raise barriers for open-weights rivals.",
        ),
        (
            "Enterprise Industry Buyers",
            "European banks, automakers & telecoms deploying AI",
            44.0,
            0.65,
            0.58,
            0.78,
            "Wants legal certainty more than ideology; fears fragmented enforcement or sudden liability cliffs.",
        ),
    ]
    for name, role, pos, lev, sal, cred, notes in demo_actors:
        conn.execute(
            """
            INSERT INTO actors (scenario_id, name, role, position, leverage, salience, credibility, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (scenario_id, name, role, pos, lev, sal, cred, notes),
        )

    # 3. Seed 3 realistic de-spun articles (including a LinkedIn hot-take example!)
    demo_articles = [
        (
            "LinkedIn Viral Post (AI Policy Pundit)",
            "demo://linkedin-ai-ban-hot-take",
            "BREAKING: Europe just KILLED open-source AI forever — every developer faces €35M fines starting next month!",
            (
                "Everyone in Brussels is panicking and nobody is talking about this! The EU AI Office just published "
                "its latest working draft on general-purpose AI codes of practice. While the actual text explicitly "
                "exempts non-commercial research and open-source weights below the 10^25 FLOP systemic-risk compute "
                "threshold, compliance lawyers note that commercial fine-tuners distributing models above the threshold "
                "must still maintain training-data summaries and red-team logs. The enforcement guidance does not take "
                "legal effect until the final Commission implementing act is ratified after member-state review."
            ),
            "paste",
            {
                "core_message": (
                    "The EU AI Office released a working draft that keeps exemptions for non-commercial and sub-threshold "
                    "open-weights models, while requiring documentation and red-team logs for commercial systemic-risk models; "
                    "nothing takes effect next month because member-state ratification is still required."
                ),
                "headline_divergence_score": 89,
                "spin_explanation": (
                    "The headline claims an immediate blanket ban with €35M fines next month, directly contradicting the body "
                    "which notes explicit open-source exemptions below 10^25 FLOP and pending ratification."
                ),
                "signal_type": "cheap_talk",
                "hard_facts": [
                    "EU AI Office published a working draft of the GPAI code of practice.",
                    "Draft keeps exemptions for non-commercial research and open-weights models below 10^25 FLOP.",
                    "Final implementing act still requires member-state review before legal effect.",
                ],
                "cheap_talk": [
                    "Viral claim that Europe 'killed open-source AI forever'.",
                    "Sensational framing that every developer faces €35M fines next month.",
                ],
                "primary_evidence": [
                    "EU AI Office working draft text (threshold clause at 10^25 FLOP)."
                ],
                "extracted_actors": [
                    {
                        "actor": "EU AI Office",
                        "stance_summary": "Maintaining structured threshold rules rather than a blanket ban.",
                        "position_delta": -2.0,
                        "salience_delta": 0.02,
                        "credibility_delta": 0.03,
                    }
                ],
            },
        ),
        (
            "Brussels Tech Dispatch (Independent Newsletter)",
            "demo://brussels-tech-ministries-memo",
            "Paris and Berlin circulate joint non-paper seeking 12-month safe harbor for European open-weights startups",
            (
                "According to a four-page joint non-paper reviewed by Brussels Tech Dispatch and signed by senior digital "
                "ministry officials in Paris and Berlin, both capitals are requesting a 12-month compliance sandbox for "
                "European SMEs releasing open-weights models. The document stops short of reopening the core AI Act statute "
                "but proposes narrowing the definition of 'systemic downstream deployment' and allowing standardized "
                "model-card disclosures to satisfy initial audit requirements. Officials from Rome signaled preliminary "
                "alignment ahead of next Tuesday's Coreper working group."
            ),
            "rss",
            {
                "core_message": (
                    "France and Germany submitted a formal joint non-paper (with preliminary Italian backing) proposing a "
                    "12-month compliance sandbox and narrower audit scope for EU open-weights startups without reopening the AI Act."
                ),
                "headline_divergence_score": 12,
                "spin_explanation": (
                    "Headline accurately reflects the substantive body content and specifies the exact mechanism (joint non-paper)."
                ),
                "signal_type": "costly_action",
                "hard_facts": [
                    "Four-page joint non-paper circulated by French and German digital ministries.",
                    "Proposes a 12-month compliance sandbox and standardized model-card audits.",
                    "Does not attempt to reopen the statutory AI Act text.",
                ],
                "cheap_talk": [
                    "Preliminary verbal alignment signaled by Rome ahead of Coreper.",
                ],
                "primary_evidence": [
                    "Four-page Paris-Berlin joint non-paper reviewed by newsletter."
                ],
                "extracted_actors": [
                    {
                        "actor": "Member State Tech Ministries",
                        "stance_summary": "Coordinated formal push for a 12-month open-weights compliance sandbox.",
                        "position_delta": -7.5,
                        "salience_delta": 0.08,
                        "credibility_delta": 0.06,
                    }
                ],
            },
        ),
        (
            "Compute & Policy Blog",
            "demo://frontier-labs-compliance-filing",
            "Why frontier labs suddenly love mandatory third-party compute audits",
            (
                "In public consultation filings published on the Commission portal this week, two major US frontier labs "
                "backed strict third-party red-teaming audits for any model distributed with public weights above the "
                "systemic threshold, arguing that irreversible weight releases pose higher proliferation risk than "
                "API-gated services. At the same time, both firms requested simplified self-attestation for enterprise "
                "API deployments that already enforce server-side safety filters."
            ),
            "rss",
            {
                "core_message": (
                    "Two major US frontier labs filed formal EU consultation responses pushing stricter third-party audits "
                    "on open-weights releases while asking for lighter self-attestation on their own API-hosted models."
                ),
                "headline_divergence_score": 28,
                "spin_explanation": (
                    "Slightly ironic framing in the headline, but directly backed by verifiable public consultation filings "
                    "showing asymmetric regulatory lobbying."
                ),
                "signal_type": "costly_action",
                "hard_facts": [
                    "Public consultation filings submitted on the European Commission portal.",
                    "Labs endorsed mandatory third-party audits for open-weights models above threshold.",
                    "Labs requested lighter self-attestation for API-gated deployments.",
                ],
                "cheap_talk": [
                    "Framing of open weights as uniquely irreversible risk (self-interested regulatory positioning).",
                ],
                "primary_evidence": [
                    "European Commission public consultation portal filings."
                ],
                "extracted_actors": [
                    {
                        "actor": "US Frontier Labs",
                        "stance_summary": "Formally lobbying for stricter open-weights audits to protect API business moat.",
                        "position_delta": 6.0,
                        "salience_delta": 0.05,
                        "credibility_delta": -0.04,
                    }
                ],
            },
        ),
    ]

    article_ids = []
    for source_name, url, title, text, stype, analysis in demo_articles:
        a_cur = conn.execute(
            """
            INSERT INTO articles (source_name, url, original_title, raw_text, published_at, ingested_at, source_type)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (source_name, url, title, text, now, now, stype),
        )
        aid = a_cur.lastrowid
        article_ids.append(aid)
        conn.execute(
            """
            INSERT INTO analyses (
                article_id, provider_used, core_message, headline_divergence_score, spin_explanation,
                signal_type, hard_facts_json, cheap_talk_json, primary_evidence_json, extracted_actors_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                aid,
                "seed-demo",
                analysis["core_message"],
                analysis["headline_divergence_score"],
                analysis["spin_explanation"],
                analysis["signal_type"],
                json.dumps(analysis["hard_facts"]),
                json.dumps(analysis["cheap_talk"]),
                json.dumps(analysis["primary_evidence"]),
                json.dumps(analysis["extracted_actors"]),
                now,
            ),
        )

    # Seed initial evidence audit entries linking articles to scenario shifts
    conn.execute(
        """
        INSERT INTO evidence_log (
            scenario_id, article_id, actor_name, position_delta, salience_delta, credibility_delta,
            signal_type, quote_or_reason, applied_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            scenario_id,
            article_ids[1],
            "Member State Tech Ministries",
            -7.5,
            0.08,
            0.06,
            "costly_action",
            "Paris-Berlin joint non-paper formally requests 12-month open-weights sandbox ahead of Coreper.",
            now,
        ),
    )
    conn.execute(
        """
        INSERT INTO evidence_log (
            scenario_id, article_id, actor_name, position_delta, salience_delta, credibility_delta,
            signal_type, quote_or_reason, applied_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            scenario_id,
            article_ids[2],
            "US Frontier Labs",
            6.0,
            0.05,
            -0.04,
            "costly_action",
            "Commission portal filings back strict third-party audits for open weights vs. API self-attestation.",
            now,
        ),
    )
