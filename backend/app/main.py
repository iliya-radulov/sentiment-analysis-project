from __future__ import annotations

import json
from contextlib import asynccontextmanager
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .batches import load_batch, mark_interrupted, router as batches_router
from .config import runtime_llm_config
from .database import get_conn, init_db, utc_now_iso
from .models import (
    ActorCreate,
    ActorOut,
    ActorUpdate,
    ApplyArticleToScenarioRequest,
    ArticleOut,
    BaseRateUpdate,
    ClusterMemberOut,
    ClusterOut,
    DeSpinAnalysisOut,
    EvidenceLogOut,
    FeedCreate,
    FeedOut,
    ForecastOut,
    IngestPasteRequest,
    IngestUrlRequest,
    LLMSettingsUpdate,
    ResolveScenarioRequest,
    ScenarioCreate,
    ScenarioSummaryOut,
    SourceScorecardOut,
)
from .services.brier_scoring import compute_global_scoreboard, compute_scenario_brier
from .services.clustering import build_multi_source_clusters, synthesize_cluster_with_llm
from .services.despin_analyzer import analyze_article_despin, analyze_article_with_rules
from .services.forecaster import generate_scenario_forecast, model_probability
from .services.game_theory import run_spatial_bargaining
from .services.llm_provider import SETUP_ERROR_CODES, LLMError, get_provider_status, test_connection
from .services.provenance import RULE_BASED, is_rule_based, sql_not_rule_based
from .services.rss_ingestor import (
    discover_rss_feed_url,
    extract_full_text_from_url,
    fetch_rss_entries,
    infer_source_name,
)
from .services.scenario_generator import generate_scenario
from .services.source_scoring import compute_source_scorecards
from .services.report_exporter import build_scenario_reports


def _row_to_analysis(row) -> Optional[DeSpinAnalysisOut]:
    if row is None or row["analysis_id"] is None:
        return None
    return DeSpinAnalysisOut(
        id=row["analysis_id"],
        article_id=row["id"],
        provider_used=row["provider_used"],
        rule_based=is_rule_based(row["provider_used"]),
        detected_language=row["detected_language"] or "en",
        core_message=row["core_message"],
        headline_divergence_score=row["headline_divergence_score"],
        spin_explanation=row["spin_explanation"],
        signal_type=row["signal_type"],
        hard_facts=json.loads(row["hard_facts_json"]),
        cheap_talk=json.loads(row["cheap_talk_json"]),
        primary_evidence=json.loads(row["primary_evidence_json"]),
        extracted_actors=json.loads(row["extracted_actors_json"]),
        created_at=row["analysis_created_at"],
    )


def _fetch_article_with_analysis(conn, article_id: int) -> Optional[ArticleOut]:
    row = conn.execute(
        """
        SELECT
            a.*,
            an.id AS analysis_id,
            an.provider_used,
            an.detected_language,
            an.core_message,
            an.headline_divergence_score,
            an.spin_explanation,
            an.signal_type,
            an.hard_facts_json,
            an.cheap_talk_json,
            an.primary_evidence_json,
            an.extracted_actors_json,
            an.created_at AS analysis_created_at
        FROM articles a
        LEFT JOIN analyses an ON an.article_id = a.id
        WHERE a.id = ?
        """,
        (article_id,),
    ).fetchone()
    if not row:
        return None
    return ArticleOut(
        id=row["id"],
        feed_id=row["feed_id"],
        source_name=row["source_name"],
        url=row["url"],
        original_title=row["original_title"],
        raw_text=row["raw_text"],
        published_at=row["published_at"],
        ingested_at=row["ingested_at"],
        source_type=row["source_type"],
        analysis=_row_to_analysis(row),
        analysis_error=row["analysis_error"],
    )


def _save_analysis(conn, article_id: int, result: Dict[str, Any]) -> None:
    now = utc_now_iso()
    conn.execute(
        """
        INSERT INTO analyses (
            article_id, provider_used, detected_language, core_message, headline_divergence_score, spin_explanation,
            signal_type, hard_facts_json, cheap_talk_json, primary_evidence_json, extracted_actors_json, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(article_id) DO UPDATE SET
            provider_used = excluded.provider_used,
            detected_language = excluded.detected_language,
            core_message = excluded.core_message,
            headline_divergence_score = excluded.headline_divergence_score,
            spin_explanation = excluded.spin_explanation,
            signal_type = excluded.signal_type,
            hard_facts_json = excluded.hard_facts_json,
            cheap_talk_json = excluded.cheap_talk_json,
            primary_evidence_json = excluded.primary_evidence_json,
            extracted_actors_json = excluded.extracted_actors_json,
            created_at = excluded.created_at
        """,
        (
            article_id,
            result["provider_used"],
            result.get("detected_language", "en"),
            result["core_message"],
            result["headline_divergence_score"],
            result["spin_explanation"],
            result["signal_type"],
            json.dumps(result["hard_facts"]),
            json.dumps(result["cheap_talk"]),
            json.dumps(result["primary_evidence"]),
            json.dumps(result["extracted_actors"]),
            now,
        ),
    )
    conn.execute("UPDATE articles SET analysis_error = NULL WHERE id = ?", (article_id,))


def _analyze_and_store(article_id: int) -> None:
    """
    De-spin one stored article with the LLM. On failure the article keeps whatever
    analysis it had, records the reason, and LLMError goes to the caller.
    """
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM articles WHERE id = ?", (article_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Article not found")
        known_actors = _get_all_known_actor_names(conn)

    # No connection is open here: the call can take a minute and logs itself.
    try:
        result = analyze_article_despin(
            row["original_title"],
            row["raw_text"],
            source_name=row["source_name"],
            known_actors=known_actors,
        )
    except LLMError as exc:
        with get_conn() as conn:
            conn.execute("UPDATE articles SET analysis_error = ? WHERE id = ?", (exc.message, article_id))
        raise

    with get_conn() as conn:
        _save_analysis(conn, article_id, result)


def _store_and_try_analysis(article_id: int, auto_analyze: bool) -> ArticleOut:
    """For new articles: the text is kept even when the LLM fails; `analysis_error` says why."""
    if auto_analyze:
        try:
            _analyze_and_store(article_id)
        except LLMError:
            pass  # recorded on the article
        else:
            with get_conn() as conn:
                _rebuild_clusters_in_db(conn)
    with get_conn() as conn:
        article = _fetch_article_with_analysis(conn, article_id)
    assert article is not None
    return article


def _llm_analyzed_article(article_id: int) -> ArticleOut:
    """The article with an LLM analysis, making one first if it has none or only a rule-based one."""
    with get_conn() as conn:
        article = _fetch_article_with_analysis(conn, article_id)
    if not article:
        raise HTTPException(status_code=404, detail="Article not found")
    if article.analysis is None or article.analysis.rule_based:
        _analyze_and_store(article_id)
        with get_conn() as conn:
            article = _fetch_article_with_analysis(conn, article_id)
    assert article is not None and article.analysis is not None
    return article


def _get_all_known_actor_names(conn) -> List[str]:
    # Actors invented by v1's rules must not be suggested to the LLM as real stakeholders
    rows = conn.execute(
        """
        SELECT DISTINCT ac.name FROM actors ac
        JOIN scenarios s ON s.id = ac.scenario_id
        WHERE s.generated_by <> ?
        ORDER BY ac.name
        """,
        (RULE_BASED,),
    ).fetchall()
    return [r["name"] for r in rows]


def _rebuild_clusters_in_db(conn, threshold: float = 0.13) -> List[ClusterOut]:
    rows = conn.execute(
        f"""
        SELECT
            a.id AS article_id,
            a.source_name,
            a.url,
            a.original_title,
            a.raw_text,
            an.detected_language,
            an.core_message,
            an.headline_divergence_score,
            an.signal_type,
            an.hard_facts_json,
            an.cheap_talk_json,
            an.primary_evidence_json,
            an.extracted_actors_json
        FROM articles a
        JOIN analyses an ON an.article_id = a.id
        WHERE {sql_not_rule_based('an.provider_used')}
        ORDER BY a.id ASC
        """
    ).fetchall()

    items = [
        {
            "article_id": r["article_id"],
            "source_name": r["source_name"],
            "url": r["url"],
            "original_title": r["original_title"],
            "raw_text": r["raw_text"],
            "detected_language": r["detected_language"] or "en",
            "core_message": r["core_message"],
            "headline_divergence_score": r["headline_divergence_score"],
            "signal_type": r["signal_type"],
            "hard_facts": json.loads(r["hard_facts_json"]),
            "cheap_talk": json.loads(r["cheap_talk_json"]),
            "primary_evidence": json.loads(r["primary_evidence_json"]),
            "extracted_actors": json.loads(r["extracted_actors_json"]),
        }
        for r in rows
    ]

    computed = build_multi_source_clusters(items, threshold=threshold)
    now = utc_now_iso()

    conn.execute("DELETE FROM cluster_members")
    conn.execute("DELETE FROM clusters")

    for cl in computed:
        cur = conn.execute(
            """
            INSERT INTO clusters (
                title, consensus_message, framing_comparison_json, article_count, independent_count,
                echo_count, min_spin, max_spin, dominant_signal_type, effective_weight,
                languages_json, extracted_actors_json, provider_used, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                cl["title"],
                cl["consensus_message"],
                json.dumps(cl["framing_comparison"]),
                cl["article_count"],
                cl["independent_count"],
                cl["echo_count"],
                cl["min_spin"],
                cl["max_spin"],
                cl["dominant_signal_type"],
                cl["effective_weight"],
                json.dumps(cl["languages"]),
                json.dumps(cl["extracted_actors"]),
                cl["provider_used"],
                now,
            ),
        )
        cid = cur.lastrowid
        for m in cl["members"]:
            conn.execute(
                """
                INSERT INTO cluster_members (cluster_id, article_id, role, similarity_score, novelty_score)
                VALUES (?, ?, ?, ?, ?)
                """,
                (cid, m["article_id"], m["role"], m["similarity_score"], m["novelty_score"]),
            )

    return _fetch_clusters_from_db(conn)


def _fetch_clusters_from_db(conn) -> List[ClusterOut]:
    crows = conn.execute(
        "SELECT * FROM clusters ORDER BY article_count DESC, independent_count DESC, id DESC"
    ).fetchall()
    out: List[ClusterOut] = []
    for c in crows:
        mrows = conn.execute(
            """
            SELECT
                cm.article_id,
                cm.role,
                cm.similarity_score,
                cm.novelty_score,
                a.source_name,
                a.url,
                a.original_title,
                an.detected_language,
                an.core_message,
                an.headline_divergence_score,
                an.signal_type
            FROM cluster_members cm
            JOIN articles a ON a.id = cm.article_id
            JOIN analyses an ON an.article_id = a.id
            WHERE cm.cluster_id = ?
            ORDER BY
                CASE cm.role
                    WHEN 'primary_breaker' THEN 0
                    WHEN 'independent_corroboration' THEN 1
                    ELSE 2
                END,
                an.headline_divergence_score ASC
            """,
            (c["id"],),
        ).fetchall()

        members = [
            ClusterMemberOut(
                article_id=m["article_id"],
                source_name=m["source_name"],
                url=m["url"],
                original_title=m["original_title"],
                detected_language=m["detected_language"] or "en",
                core_message=m["core_message"],
                headline_divergence_score=m["headline_divergence_score"],
                signal_type=m["signal_type"],
                role=m["role"],
                similarity_score=m["similarity_score"],
                novelty_score=m["novelty_score"],
            )
            for m in mrows
        ]
        out.append(
            ClusterOut(
                id=c["id"],
                title=c["title"],
                consensus_message=c["consensus_message"],
                framing_comparison=json.loads(c["framing_comparison_json"]),
                article_count=c["article_count"],
                independent_count=c["independent_count"],
                echo_count=c["echo_count"],
                min_spin=c["min_spin"],
                max_spin=c["max_spin"],
                dominant_signal_type=c["dominant_signal_type"],
                effective_weight=c["effective_weight"],
                languages=json.loads(c["languages_json"]),
                extracted_actors=json.loads(c["extracted_actors_json"]),
                provider_used=c["provider_used"],
                updated_at=c["updated_at"],
                members=members,
            )
        )
    return out


def _insert_scenario(conn, generated: Dict[str, Any]) -> int:
    """Store a generated scenario with its players and return its id."""
    now = utc_now_iso()
    sid = conn.execute(
        """
        INSERT INTO scenarios (
            title, question, axis_low_label, axis_high_label, threshold, base_rate, status,
            generated_by, base_rate_reason, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, 'active', ?, ?, ?, ?)
        """,
        (
            generated["title"],
            generated["question"],
            generated["axis_low_label"],
            generated["axis_high_label"],
            generated["threshold"],
            generated["base_rate"],
            generated["provider_used"],
            generated["base_rate_reason"],
            now,
            now,
        ),
    ).lastrowid
    for ac in generated["actors"]:
        conn.execute(
            """
            INSERT INTO actors (scenario_id, name, role, position, leverage, salience, credibility, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                sid,
                ac["name"],
                ac["role"],
                ac["position"],
                ac["leverage"],
                ac["salience"],
                ac["credibility"],
                ac["notes"],
            ),
        )
    return sid


def _run_forecast(scenario_id: int) -> None:
    """Make and store one council forecast. Raises LLMError when the LLM fails; nothing is stored then."""
    with get_conn() as conn:
        srow = conn.execute("SELECT * FROM scenarios WHERE id = ?", (scenario_id,)).fetchone()
        if not srow:
            raise HTTPException(status_code=404, detail="Scenario not found")
        scenario = dict(srow)
        actors = [
            dict(r)
            for r in conn.execute("SELECT * FROM actors WHERE scenario_id = ?", (scenario_id,)).fetchall()
        ]
        evidence = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM evidence_log WHERE scenario_id = ? ORDER BY id DESC LIMIT 6",
                (scenario_id,),
            ).fetchall()
        ]
    if scenario["generated_by"] == RULE_BASED:
        raise HTTPException(
            status_code=409,
            detail=(
                "This v1 scenario's actors were invented by fixed rules after an LLM call failed, "
                "so it can't be forecast. Spawn a new scenario from its article instead."
            ),
        )

    game = run_spatial_bargaining(actors, threshold=scenario["threshold"])
    fc = generate_scenario_forecast(scenario, actors, game, evidence)
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO forecasts (
                scenario_id, equilibrium_position, probability, strategist_view, skeptic_view,
                synthesis, invalidation_triggers_json, provider_used, created_at,
                model_probability, llm_adjustment
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                scenario_id,
                fc["equilibrium_position"],
                fc["probability"],
                fc["strategist_view"],
                fc["skeptic_view"],
                fc["synthesis"],
                json.dumps(fc["invalidation_triggers"]),
                fc["provider_used"],
                utc_now_iso(),
                fc["model_probability"],
                fc["llm_adjustment"],
            ),
        )


def _detail_after_forecast(scenario_id: int) -> Dict[str, Any]:
    """After new evidence or a new scenario, which stay saved even if the forecast itself fails."""
    error = None
    try:
        _run_forecast(scenario_id)
    except LLMError as exc:
        error = exc.message
    except HTTPException as exc:
        if exc.status_code != 409:
            raise
        error = exc.detail
    return {**get_scenario_detail(scenario_id), "forecast_error": error}


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db(seed_demo=True)
    with get_conn() as conn:
        mark_interrupted(conn)
        cluster_count = conn.execute("SELECT COUNT(*) FROM clusters").fetchone()[0]
        if cluster_count == 0:
            _rebuild_clusters_in_db(conn)
    yield


app = FastAPI(
    title="SignalGame API",
    description="Local-first De-Spin RSS Reader & Game-Theory Forecasting Engine",
    version="2.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


app.include_router(batches_router)


@app.exception_handler(LLMError)
async def llm_error_handler(_request: Request, exc: LLMError) -> JSONResponse:
    return JSONResponse(status_code=502, content={"detail": exc.message, "code": exc.code})


@app.get("/api/health")
def health() -> Dict[str, Any]:
    return {"status": "ok", "llm": get_provider_status()}


@app.get("/api/llm-calls")
def list_llm_calls(limit: int = 50, failed_only: bool = False) -> List[Dict[str, Any]]:
    """Every LLM call, newest first: exact messages, raw reply, model version and temperature."""
    with get_conn() as conn:
        rows = conn.execute(
            f"SELECT * FROM llm_calls {'WHERE ok = 0' if failed_only else ''} ORDER BY id DESC LIMIT ?",
            (max(1, min(limit, 1000)),),
        ).fetchall()
    out = []
    for row in rows:
        item = dict(row)
        item["ok"] = bool(item["ok"])
        item["messages"] = json.loads(item.pop("messages_json"))
        out.append(item)
    return out


@app.get("/api/settings/llm")
def get_llm_settings() -> Dict[str, Any]:
    return get_provider_status()


@app.put("/api/settings/llm")
def update_llm_settings(payload: LLMSettingsUpdate) -> Dict[str, Any]:
    runtime_llm_config.llm_provider = payload.llm_provider
    runtime_llm_config.ollama_base_url = payload.ollama_base_url.strip()
    runtime_llm_config.ollama_model = payload.ollama_model.strip()
    runtime_llm_config.api_base_url = payload.api_base_url.strip()
    runtime_llm_config.api_model = payload.api_model.strip()
    if payload.api_key is not None and payload.api_key.strip():
        runtime_llm_config.api_key = payload.api_key.strip()
    return test_connection()


@app.post("/api/settings/llm/test")
def test_llm_settings() -> Dict[str, Any]:
    return test_connection()


# ---------------------- FEEDS ----------------------


@app.get("/api/feeds", response_model=List[FeedOut])
def list_feeds() -> List[FeedOut]:
    with get_conn() as conn:
        compute_source_scorecards(conn)
        rows = conn.execute("SELECT * FROM feeds ORDER BY id DESC").fetchall()
        return [FeedOut(**dict(r)) for r in rows]


@app.get("/api/sources/scorecard", response_model=List[SourceScorecardOut])
def get_sources_scorecard() -> List[SourceScorecardOut]:
    with get_conn() as conn:
        cards = compute_source_scorecards(conn)
        return [SourceScorecardOut(**c) for c in cards]


@app.post("/api/feeds", response_model=FeedOut)
def create_feed(payload: FeedCreate) -> FeedOut:
    try:
        resolved_url, discovered_title = discover_rss_feed_url(payload.url)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    final_name = (
        payload.name.strip()
        or (discovered_title[:110] if discovered_title else "")
        or infer_source_name(resolved_url)
    )
    now = utc_now_iso()
    with get_conn() as conn:
        try:
            cur = conn.execute(
                """
                INSERT INTO feeds (name, url, category, source_tier, credibility_score, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    final_name,
                    resolved_url,
                    payload.category.strip(),
                    payload.source_tier,
                    payload.credibility_score,
                    now,
                ),
            )
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"This RSS feed is already in your list ({resolved_url}). {exc}")
        row = conn.execute("SELECT * FROM feeds WHERE id = ?", (cur.lastrowid,)).fetchone()
        return FeedOut(**dict(row))


@app.delete("/api/feeds/{feed_id}")
def delete_feed(feed_id: int) -> Dict[str, Any]:
    with get_conn() as conn:
        res = conn.execute("DELETE FROM feeds WHERE id = ?", (feed_id,))
        if res.rowcount == 0:
            raise HTTPException(status_code=404, detail="Feed not found")
        return {"deleted": True, "id": feed_id}


@app.post("/api/feeds/fetch")
def fetch_all_feeds(
    limit_per_feed: int = 3,
    auto_analyze: bool = True,
    feed_id: Optional[int] = None,
) -> Dict[str, Any]:
    with get_conn() as conn:
        if feed_id is not None:
            feeds = [dict(r) for r in conn.execute("SELECT * FROM feeds WHERE id = ?", (feed_id,)).fetchall()]
        else:
            feeds = [dict(r) for r in conn.execute("SELECT * FROM feeds").fetchall()]

    added_ids: List[int] = []
    errors: List[str] = []
    now = utc_now_iso()

    for feed in feeds:
        try:
            entries = fetch_rss_entries(feed["url"], limit=limit_per_feed)
        except Exception as exc:
            errors.append(f"{feed['name']}: {exc}")
            continue

        with get_conn() as conn:
            conn.execute("UPDATE feeds SET last_fetched_at = ? WHERE id = ?", (now, feed["id"]))
            for entry in entries:
                existing = None
                if entry["url"]:
                    existing = conn.execute(
                        "SELECT id FROM articles WHERE url = ?", (entry["url"],)
                    ).fetchone()
                if existing:
                    continue
                cur = conn.execute(
                    """
                    INSERT INTO articles (
                        feed_id, source_name, url, original_title, raw_text, published_at, ingested_at, source_type
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, 'rss')
                    """,
                    (
                        feed["id"],
                        feed["name"],
                        entry["url"],
                        entry["original_title"],
                        entry["raw_text"],
                        entry["published_at"],
                        now,
                    ),
                )
                aid = cur.lastrowid
                added_ids.append(aid)

    analyzed = 0
    if auto_analyze:
        blocked: Optional[LLMError] = None
        for aid in added_ids:
            if blocked:  # the setup itself is broken, so further calls would fail the same way
                with get_conn() as conn:
                    conn.execute("UPDATE articles SET analysis_error = ? WHERE id = ?", (blocked.message, aid))
                continue
            try:
                _analyze_and_store(aid)
                analyzed += 1
            except LLMError as exc:
                errors.append(f"Article {aid} not analyzed: {exc.message}")
                if exc.code in SETUP_ERROR_CODES:
                    blocked = exc

    if analyzed:
        with get_conn() as conn:
            _rebuild_clusters_in_db(conn)

    return {
        "fetched_feeds": len(feeds),
        "new_articles": len(added_ids),
        "analyzed_articles": analyzed,
        "article_ids": added_ids,
        "errors": errors,
    }


# ---------------------- ARTICLES & DE-SPIN ----------------------


@app.get("/api/articles", response_model=List[ArticleOut])
def list_articles(limit: int = 50) -> List[ArticleOut]:
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT
                a.*,
                an.id AS analysis_id,
                an.provider_used,
                an.detected_language,
                an.core_message,
                an.headline_divergence_score,
                an.spin_explanation,
                an.signal_type,
                an.hard_facts_json,
                an.cheap_talk_json,
                an.primary_evidence_json,
                an.extracted_actors_json,
                an.created_at AS analysis_created_at
            FROM articles a
            LEFT JOIN analyses an ON an.article_id = a.id
            ORDER BY a.id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
        return [
            ArticleOut(
                id=r["id"],
                feed_id=r["feed_id"],
                source_name=r["source_name"],
                url=r["url"],
                original_title=r["original_title"],
                raw_text=r["raw_text"],
                published_at=r["published_at"],
                ingested_at=r["ingested_at"],
                source_type=r["source_type"],
                analysis=_row_to_analysis(r),
                analysis_error=r["analysis_error"],
            )
            for r in rows
        ]


@app.post("/api/articles/ingest-url", response_model=ArticleOut)
def ingest_url(payload: IngestUrlRequest) -> ArticleOut:
    title, extracted = extract_full_text_from_url(payload.url)
    if not extracted or len(extracted.strip()) < 40:
        raise HTTPException(
            status_code=422,
            detail="Could not extract full text from that URL (it may be paywalled or JS-rendered). Try the Paste Post tab instead.",
        )

    source_name = (payload.source_name or infer_source_name(payload.url)).strip()
    title = (title or payload.url).strip()
    now = utc_now_iso()

    with get_conn() as conn:
        existing = conn.execute("SELECT id FROM articles WHERE url = ?", (payload.url,)).fetchone()
        if existing:
            aid = existing["id"]
        else:
            cur = conn.execute(
                """
                INSERT INTO articles (source_name, url, original_title, raw_text, published_at, ingested_at, source_type)
                VALUES (?, ?, ?, ?, ?, ?, 'url')
                """,
                (source_name, payload.url, title, extracted.strip(), now, now),
            )
            aid = cur.lastrowid

    return _store_and_try_analysis(aid, payload.auto_analyze)


@app.post("/api/articles/ingest-paste", response_model=ArticleOut)
def ingest_paste(payload: IngestPasteRequest) -> ArticleOut:
    now = utc_now_iso()
    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO articles (source_name, url, original_title, raw_text, published_at, ingested_at, source_type)
            VALUES (?, ?, ?, ?, ?, ?, 'paste')
            """,
            (
                payload.source_name.strip(),
                payload.url.strip() if payload.url else None,
                payload.title.strip(),
                payload.text.strip(),
                now,
                now,
            ),
        )
        aid = cur.lastrowid

    return _store_and_try_analysis(aid, payload.auto_analyze)


@app.post("/api/articles/{article_id}/analyze", response_model=ArticleOut)
def reanalyze_article(article_id: int) -> ArticleOut:
    _analyze_and_store(article_id)
    with get_conn() as conn:
        _rebuild_clusters_in_db(conn)
        article = _fetch_article_with_analysis(conn, article_id)
    assert article is not None
    return article


@app.post("/api/articles/{article_id}/analyze-rules", response_model=ArticleOut)
def analyze_article_rules_endpoint(article_id: int) -> ArticleOut:
    """Rule-based reading aid, only on request. Never replaces an LLM analysis or feeds a forecast."""
    with get_conn() as conn:
        article = _fetch_article_with_analysis(conn, article_id)
        if not article:
            raise HTTPException(status_code=404, detail="Article not found")
        if article.analysis and not article.analysis.rule_based:
            raise HTTPException(status_code=409, detail="This article already has an LLM analysis.")
        _save_analysis(conn, article_id, analyze_article_with_rules(article.original_title, article.raw_text))
        article = _fetch_article_with_analysis(conn, article_id)
    assert article is not None
    return article


@app.delete("/api/articles/{article_id}")
def delete_article(article_id: int) -> Dict[str, Any]:
    with get_conn() as conn:
        res = conn.execute("DELETE FROM articles WHERE id = ?", (article_id,))
        if res.rowcount == 0:
            raise HTTPException(status_code=404, detail="Article not found")
        _rebuild_clusters_in_db(conn)
        return {"deleted": True, "id": article_id}


# ---------------------- MULTI-SOURCE CLUSTERS & ECHO FILTER ----------------------


@app.get("/api/clusters")
def list_clusters() -> Dict[str, Any]:
    with get_conn() as conn:
        clusters = _fetch_clusters_from_db(conn)
        clustered_ids = [m.article_id for cl in clusters for m in cl.members]
        return {
            "clusters": [c.model_dump() for c in clusters],
            "clustered_article_ids": clustered_ids,
        }


@app.post("/api/clusters/rebuild")
def rebuild_clusters_endpoint(threshold: float = 0.13) -> Dict[str, Any]:
    threshold = max(0.06, min(0.65, float(threshold)))
    with get_conn() as conn:
        clusters = _rebuild_clusters_in_db(conn, threshold=threshold)
        clustered_ids = [m.article_id for cl in clusters for m in cl.members]
        return {
            "clusters": [c.model_dump() for c in clusters],
            "clustered_article_ids": clustered_ids,
            "threshold": threshold,
        }


@app.post("/api/clusters/{cluster_id}/synthesize", response_model=ClusterOut)
def synthesize_cluster_endpoint(cluster_id: int) -> ClusterOut:
    with get_conn() as conn:
        crow = conn.execute("SELECT * FROM clusters WHERE id = ?", (cluster_id,)).fetchone()
        if not crow:
            raise HTTPException(status_code=404, detail="Cluster not found")

        member_rows = conn.execute(
            """
            SELECT
                cm.role,
                a.source_name,
                a.original_title,
                an.detected_language,
                an.core_message,
                an.headline_divergence_score,
                an.signal_type,
                an.hard_facts_json,
                an.cheap_talk_json,
                an.primary_evidence_json
            FROM cluster_members cm
            JOIN articles a ON a.id = cm.article_id
            JOIN analyses an ON an.article_id = a.id
            WHERE cm.cluster_id = ?
            """,
            (cluster_id,),
        ).fetchall()

    payload = {
        "current_title": crow["title"],
        "sources": [
            {
                "source_name": r["source_name"],
                "language": r["detected_language"],
                "role": r["role"],
                "original_headline": r["original_title"],
                "headline_spin_score": r["headline_divergence_score"],
                "signal_type": r["signal_type"],
                "core_message": r["core_message"],
                "hard_facts": json.loads(r["hard_facts_json"]),
                "cheap_talk": json.loads(r["cheap_talk_json"]),
                "primary_evidence": json.loads(r["primary_evidence_json"]),
            }
            for r in member_rows
        ],
    }

    synth = synthesize_cluster_with_llm(payload)
    with get_conn() as conn:
        conn.execute(
            """
            UPDATE clusters
            SET title = COALESCE(?, title),
                consensus_message = COALESCE(?, consensus_message),
                framing_comparison_json = COALESCE(?, framing_comparison_json),
                provider_used = ?,
                updated_at = ?
            WHERE id = ?
            """,
            (
                synth["title"],
                synth["consensus_message"],
                json.dumps(synth["framing_comparison"]) if synth["framing_comparison"] else None,
                synth["provider_used"],
                utc_now_iso(),
                cluster_id,
            ),
        )
        clusters = _fetch_clusters_from_db(conn)
        target = next((c for c in clusters if c.id == cluster_id), None)
        if not target:
            raise HTTPException(status_code=404, detail="Cluster not found")
        return target


@app.post("/api/scenarios/from-cluster/{cluster_id}")
def create_scenario_from_cluster(cluster_id: int) -> Dict[str, Any]:
    """
    Spawns a Game-Theory Scenario from the deduplicated, echo-filtered consensus
    of an entire multi-source cluster rather than a single potentially biased article.
    """
    with get_conn() as conn:
        clusters = _fetch_clusters_from_db(conn)
        cluster = next((c for c in clusters if c.id == cluster_id), None)
        if not cluster:
            raise HTTPException(status_code=404, detail="Cluster not found")

        indep_ids = [m.article_id for m in cluster.members if m.role != "derivative_echo"]
        if not indep_ids:
            indep_ids = [cluster.members[0].article_id]

        placeholders = ",".join("?" for _ in indep_ids)
        art_rows = conn.execute(
            f"SELECT id, source_name, raw_text FROM articles WHERE id IN ({placeholders})",
            indep_ids,
        ).fetchall()

    combined_text = "\n\n---\n\n".join(
        f"[{r['source_name']}]\n{r['raw_text']}" for r in art_rows
    )
    generated = generate_scenario(
        title=cluster.title,
        raw_text=combined_text,
        source_name=f"Multi-Source Cluster ({cluster.independent_count} independent / {cluster.echo_count} echoes filtered)",
    )

    now = utc_now_iso()
    with get_conn() as conn:
        sid = _insert_scenario(conn, generated)
        lead_actor = generated["actors"][0]["name"] if generated["actors"] else "Multi-Source Consensus"
        anchor_article_id = indep_ids[0] if indep_ids else None
        conn.execute(
            """
            INSERT INTO evidence_log (
                scenario_id, article_id, actor_name, position_delta, salience_delta, credibility_delta,
                signal_type, quote_or_reason, applied_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                sid,
                anchor_article_id,
                lead_actor,
                0.0,
                0.0,
                0.0,
                cluster.dominant_signal_type,
                f"Seeded from {cluster.article_count}-source cluster ({cluster.independent_count} indep, {cluster.echo_count} echo filtered): {cluster.consensus_message[:300]}",
                now,
            ),
        )

    return _detail_after_forecast(sid)


@app.post("/api/scenarios/{scenario_id}/apply-cluster/{cluster_id}")
def apply_cluster_to_scenario(scenario_id: int, cluster_id: int) -> Dict[str, Any]:
    """
    Applies a multi-source cluster's deduplicated actor shifts to an Arena scenario,
    scaling by diminishing-returns corroboration weight while discounting echoes to 0x.
    """
    now = utc_now_iso()
    with get_conn() as conn:
        srow = conn.execute("SELECT * FROM scenarios WHERE id = ?", (scenario_id,)).fetchone()
        if not srow:
            raise HTTPException(status_code=404, detail="Scenario not found")

        clusters = _fetch_clusters_from_db(conn)
        cluster = next((c for c in clusters if c.id == cluster_id), None)
        if not cluster:
            raise HTTPException(status_code=404, detail="Cluster not found")

        actors_rows = {
            r["name"].lower(): dict(r)
            for r in conn.execute("SELECT * FROM actors WHERE scenario_id = ?", (scenario_id,)).fetchall()
        }

        signal_multiplier = {
            "costly_action": 1.0,
            "mixed": 0.65,
            "cheap_talk": 0.25,
        }.get(cluster.dominant_signal_type, 0.65)

        total_multiplier = signal_multiplier * cluster.effective_weight
        anchor_article_id = cluster.members[0].article_id if cluster.members else None

        applied_count = 0
        for ext in cluster.extracted_actors:
            target = actors_rows.get(ext.actor.lower())
            if not target:
                target = next(
                    (a for k, a in actors_rows.items() if ext.actor.lower() in k or k in ext.actor.lower()),
                    None,
                )
            if not target:
                base_pos = max(10.0, min(90.0, 50.0 + ext.position_delta * 2.0))
                conn.execute(
                    """
                    INSERT OR IGNORE INTO actors (scenario_id, name, role, position, leverage, salience, credibility, notes)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        scenario_id,
                        ext.actor,
                        "Extracted from multi-source cluster",
                        round(base_pos, 1),
                        0.58,
                        0.68,
                        0.70,
                        ext.stance_summary or "",
                    ),
                )
                new_row = conn.execute(
                    "SELECT * FROM actors WHERE scenario_id = ? AND name = ?",
                    (scenario_id, ext.actor),
                ).fetchone()
                if new_row:
                    target = dict(new_row)
                    actors_rows[target["name"].lower()] = target

            if not target:
                continue

            p_delta = ext.position_delta * total_multiplier
            s_delta = ext.salience_delta * total_multiplier
            c_delta = ext.credibility_delta

            new_pos = max(0.0, min(100.0, target["position"] + p_delta))
            new_sal = max(0.05, min(1.0, target["salience"] + s_delta))
            new_cred = max(0.05, min(1.0, target["credibility"] + c_delta))

            conn.execute(
                "UPDATE actors SET position = ?, salience = ?, credibility = ? WHERE id = ?",
                (round(new_pos, 2), round(new_sal, 3), round(new_cred, 3), target["id"]),
            )
            audit_note = (
                f"[{cluster.article_count} sources: {cluster.independent_count} indep, {cluster.echo_count} echo filtered · "
                f"{cluster.effective_weight}x corroboration] {ext.stance_summary or cluster.consensus_message}"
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
                    anchor_article_id,
                    target["name"],
                    round(p_delta, 2),
                    round(s_delta, 3),
                    round(c_delta, 3),
                    cluster.dominant_signal_type,
                    audit_note[:400],
                    now,
                ),
            )
            applied_count += 1

        if applied_count == 0:
            raise HTTPException(
                status_code=400,
                detail="No extracted stakeholder shifts found in this cluster yet. Re-analyze its articles with Ollama first.",
            )

        conn.execute("UPDATE scenarios SET updated_at = ? WHERE id = ?", (now, scenario_id))

    return _detail_after_forecast(scenario_id)


# ---------------------- SCENARIOS, GAME THEORY & FORECASTS ----------------------


@app.get("/api/scenarios", response_model=List[ScenarioSummaryOut])
def list_scenarios() -> List[ScenarioSummaryOut]:
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM scenarios ORDER BY id DESC").fetchall()
        out = []
        for r in rows:
            actor_count = conn.execute(
                "SELECT COUNT(*) FROM actors WHERE scenario_id = ?", (r["id"],)
            ).fetchone()[0]
            latest_fc = conn.execute(
                f"""
                SELECT probability, equilibrium_position FROM forecasts
                WHERE scenario_id = ? AND {sql_not_rule_based('provider_used')}
                ORDER BY id DESC LIMIT 1
                """,
                (r["id"],),
            ).fetchone()
            out.append(
                ScenarioSummaryOut(
                    id=r["id"],
                    title=r["title"],
                    question=r["question"],
                    axis_low_label=r["axis_low_label"],
                    axis_high_label=r["axis_high_label"],
                    threshold=r["threshold"],
                    base_rate=r["base_rate"],
                    status=r["status"],
                    resolved_outcome=r["resolved_outcome"],
                    resolved_at=r["resolved_at"],
                    actor_count=actor_count,
                    latest_probability=latest_fc["probability"] if latest_fc else None,
                    latest_equilibrium=latest_fc["equilibrium_position"] if latest_fc else None,
                    updated_at=r["updated_at"],
                )
            )
        return out


@app.post("/api/scenarios")
def create_scenario(payload: ScenarioCreate) -> Dict[str, Any]:
    now = utc_now_iso()
    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO scenarios (
                title, question, axis_low_label, axis_high_label, threshold, base_rate, status,
                generated_by, base_rate_reason, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, 'active', ?, ?, ?, ?)
            """,
            (
                payload.title.strip(),
                payload.question.strip(),
                payload.axis_low_label.strip(),
                payload.axis_high_label.strip(),
                payload.threshold,
                payload.base_rate,
                "manual",
                "",
                now,
                now,
            ),
        )
        sid = cur.lastrowid
        for actor in payload.actors:
            conn.execute(
                """
                INSERT INTO actors (scenario_id, name, role, position, leverage, salience, credibility, notes)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    sid,
                    actor.name.strip(),
                    actor.role.strip(),
                    actor.position,
                    actor.leverage,
                    actor.salience,
                    actor.credibility,
                    actor.notes.strip(),
                ),
            )
    return get_scenario_detail(sid)


@app.post("/api/scenarios/from-article/{article_id}")
def create_scenario_from_article(article_id: int) -> Dict[str, Any]:
    """
    A full scenario and forecast from a single run. The app itself uses /api/batches,
    where the question is fixed first and the players are averaged over several runs.
    """
    article = _llm_analyzed_article(article_id)

    generated = generate_scenario(
        title=article.original_title,
        raw_text=article.raw_text,
        source_name=article.source_name,
    )

    now = utc_now_iso()
    with get_conn() as conn:
        sid = _insert_scenario(conn, generated)
        lead_actor = generated["actors"][0]["name"] if generated["actors"] else "Initial Evidence"
        signal_type = article.analysis.signal_type
        summary_note = article.analysis.core_message[:380]
        conn.execute(
            """
            INSERT INTO evidence_log (
                scenario_id, article_id, actor_name, position_delta, salience_delta, credibility_delta,
                signal_type, quote_or_reason, applied_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (sid, article.id, lead_actor, 0.0, 0.0, 0.0, signal_type, f"Scenario seeded from article: {summary_note}", now),
        )

    return _detail_after_forecast(sid)


@app.post("/api/batches/{batch_id}/scenario")
def create_scenario_from_batch(batch_id: int) -> Dict[str, Any]:
    """Scenario from the players that at least half of the runs agree on, with median numbers."""
    batch = load_batch(batch_id)
    if batch["status"] == "running":
        raise HTTPException(status_code=409, detail="The runs are still going.")
    consensus = (batch["summary"] or {}).get("consensus")
    if not consensus:
        raise HTTPException(
            status_code=409, detail="The runs agree on fewer than two players, so there is no reliable scenario."
        )
    n = batch["summary"]["runs"]
    with get_conn() as conn:
        sid = _insert_scenario(
            conn, {**batch, **consensus, "provider_used": f"{batch['model']} (median of {n} run{'s' if n > 1 else ''})"}
        )
    return _detail_after_forecast(sid)


@app.delete("/api/scenarios/{scenario_id}")
def delete_scenario(scenario_id: int) -> Dict[str, Any]:
    with get_conn() as conn:
        res = conn.execute("DELETE FROM scenarios WHERE id = ?", (scenario_id,))
        if res.rowcount == 0:
            raise HTTPException(status_code=404, detail="Scenario not found")
        return {"deleted": True, "id": scenario_id}


@app.get("/api/scenarios/{scenario_id}")
def get_scenario_detail(scenario_id: int) -> Dict[str, Any]:
    with get_conn() as conn:
        srow = conn.execute("SELECT * FROM scenarios WHERE id = ?", (scenario_id,)).fetchone()
        if not srow:
            raise HTTPException(status_code=404, detail="Scenario not found")
        scenario = dict(srow)
        actors = [
            ActorOut(**dict(r)).model_dump()
            for r in conn.execute(
                "SELECT * FROM actors WHERE scenario_id = ? ORDER BY (leverage * salience) DESC",
                (scenario_id,),
            ).fetchall()
        ]
        evidence = [
            EvidenceLogOut(**dict(r)).model_dump()
            for r in conn.execute(
                "SELECT * FROM evidence_log WHERE scenario_id = ? ORDER BY id DESC LIMIT 30",
                (scenario_id,),
            ).fetchall()
        ]
        forecasts = [
            ForecastOut(
                id=r["id"],
                scenario_id=r["scenario_id"],
                equilibrium_position=r["equilibrium_position"],
                probability=r["probability"],
                model_probability=r["model_probability"],
                llm_adjustment=r["llm_adjustment"],
                strategist_view=r["strategist_view"],
                skeptic_view=r["skeptic_view"],
                synthesis=r["synthesis"],
                invalidation_triggers=json.loads(r["invalidation_triggers_json"]),
                provider_used=r["provider_used"],
                scored=not is_rule_based(r["provider_used"]),
                created_at=r["created_at"],
            ).model_dump()
            for r in conn.execute(
                "SELECT * FROM forecasts WHERE scenario_id = ? ORDER BY id DESC LIMIT 20",
                (scenario_id,),
            ).fetchall()
        ]
        game = run_spatial_bargaining(actors, threshold=scenario["threshold"])
        brier_res = compute_scenario_brier(conn, scenario)

    return {
        "scenario": scenario,
        "actors": actors,
        "game_theory": game,
        "model_probability": round(model_probability(scenario, game), 4),
        "evidence_log": evidence,
        "forecasts": forecasts,
        "brier_resolution": brier_res,
    }


@app.patch("/api/scenarios/{scenario_id}/base-rate")
def update_base_rate(scenario_id: int, payload: BaseRateUpdate) -> Dict[str, Any]:
    with get_conn() as conn:
        row = conn.execute("SELECT status FROM scenarios WHERE id = ?", (scenario_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Scenario not found")
        if row["status"] == "resolved":
            # The scoreboard compares forecasts with this number, so it must not change afterwards
            raise HTTPException(status_code=409, detail="The base rate can't be changed once the outcome is known.")
        conn.execute(
            "UPDATE scenarios SET base_rate = ?, base_rate_reason = ?, updated_at = ? WHERE id = ?",
            (payload.base_rate, payload.reason.strip() or "Set by hand, no reason given.", utc_now_iso(), scenario_id),
        )
    return get_scenario_detail(scenario_id)


@app.post("/api/scenarios/{scenario_id}/resolve")
def resolve_scenario_endpoint(scenario_id: int, payload: ResolveScenarioRequest) -> Dict[str, Any]:
    outcome_val = 1.0 if payload.outcome == "yes" else 0.0
    now = utc_now_iso()
    with get_conn() as conn:
        srow = conn.execute("SELECT * FROM scenarios WHERE id = ?", (scenario_id,)).fetchone()
        if not srow:
            raise HTTPException(status_code=404, detail="Scenario not found")
        conn.execute(
            """
            UPDATE scenarios
            SET status = 'resolved',
                resolved_outcome = ?,
                resolution_notes = ?,
                resolved_at = ?,
                updated_at = ?
            WHERE id = ?
            """,
            (outcome_val, payload.notes.strip(), now, now, scenario_id),
        )
        compute_source_scorecards(conn)
    return get_scenario_detail(scenario_id)


@app.post("/api/scenarios/{scenario_id}/reopen")
def reopen_scenario_endpoint(scenario_id: int) -> Dict[str, Any]:
    now = utc_now_iso()
    with get_conn() as conn:
        srow = conn.execute("SELECT * FROM scenarios WHERE id = ?", (scenario_id,)).fetchone()
        if not srow:
            raise HTTPException(status_code=404, detail="Scenario not found")
        conn.execute(
            """
            UPDATE scenarios
            SET status = 'active',
                resolved_outcome = NULL,
                resolution_notes = '',
                resolved_at = NULL,
                updated_at = ?
            WHERE id = ?
            """,
            (now, scenario_id),
        )
        compute_source_scorecards(conn)
    return get_scenario_detail(scenario_id)


@app.get("/api/scoreboard")
def get_scoreboard_endpoint() -> Dict[str, Any]:
    with get_conn() as conn:
        return compute_global_scoreboard(conn)


@app.post("/api/scenarios/{scenario_id}/actors", response_model=ActorOut)
def add_actor(scenario_id: int, payload: ActorCreate) -> ActorOut:
    with get_conn() as conn:
        if not conn.execute("SELECT 1 FROM scenarios WHERE id = ?", (scenario_id,)).fetchone():
            raise HTTPException(status_code=404, detail="Scenario not found")
        try:
            cur = conn.execute(
                """
                INSERT INTO actors (scenario_id, name, role, position, leverage, salience, credibility, notes)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    scenario_id,
                    payload.name.strip(),
                    payload.role.strip(),
                    payload.position,
                    payload.leverage,
                    payload.salience,
                    payload.credibility,
                    payload.notes.strip(),
                ),
            )
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Could not add actor: {exc}")
        conn.execute("UPDATE scenarios SET updated_at = ? WHERE id = ?", (utc_now_iso(), scenario_id))
        row = conn.execute("SELECT * FROM actors WHERE id = ?", (cur.lastrowid,)).fetchone()
        return ActorOut(**dict(row))


@app.patch("/api/actors/{actor_id}", response_model=ActorOut)
def update_actor(actor_id: int, payload: ActorUpdate) -> ActorOut:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM actors WHERE id = ?", (actor_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Actor not found")
        current = dict(row)
        new_pos = payload.position if payload.position is not None else current["position"]
        new_lev = payload.leverage if payload.leverage is not None else current["leverage"]
        new_sal = payload.salience if payload.salience is not None else current["salience"]
        new_cred = payload.credibility if payload.credibility is not None else current["credibility"]
        new_notes = payload.notes if payload.notes is not None else current["notes"]

        conn.execute(
            """
            UPDATE actors SET position = ?, leverage = ?, salience = ?, credibility = ?, notes = ?
            WHERE id = ?
            """,
            (new_pos, new_lev, new_sal, new_cred, new_notes, actor_id),
        )
        conn.execute(
            "UPDATE scenarios SET updated_at = ? WHERE id = ?",
            (utc_now_iso(), current["scenario_id"]),
        )
        updated = conn.execute("SELECT * FROM actors WHERE id = ?", (actor_id,)).fetchone()
        return ActorOut(**dict(updated))


@app.delete("/api/actors/{actor_id}")
def delete_actor(actor_id: int) -> Dict[str, Any]:
    with get_conn() as conn:
        res = conn.execute("DELETE FROM actors WHERE id = ?", (actor_id,))
        if res.rowcount == 0:
            raise HTTPException(status_code=404, detail="Actor not found")
        return {"deleted": True, "id": actor_id}


@app.post("/api/scenarios/{scenario_id}/apply-article")
def apply_article_to_scenario(scenario_id: int, payload: ApplyArticleToScenarioRequest) -> Dict[str, Any]:
    """
    Applies a de-spun article's extracted stakeholder shifts (or an explicit manual delta)
    to the scenario's actors, logs the audit trail, and recomputes the game-theory forecast.
    """
    with get_conn() as conn:
        if not conn.execute("SELECT 1 FROM scenarios WHERE id = ?", (scenario_id,)).fetchone():
            raise HTTPException(status_code=404, detail="Scenario not found")
    article = _llm_analyzed_article(payload.article_id)

    now = utc_now_iso()
    with get_conn() as conn:
        actors_rows = {
            r["name"].lower(): dict(r)
            for r in conn.execute("SELECT * FROM actors WHERE scenario_id = ?", (scenario_id,)).fetchall()
        }

        # Weight damping: cheap talk moves positions much less than costly actions!
        signal_multiplier = {
            "costly_action": 1.0,
            "mixed": 0.65,
            "cheap_talk": 0.25,
        }.get(article.analysis.signal_type, 0.6)

        applied_updates = []

        if payload.actor_name:
            target = actors_rows.get(payload.actor_name.lower())
            if not target:
                raise HTTPException(status_code=404, detail=f"Actor '{payload.actor_name}' not found in scenario")
            p_delta = (payload.position_delta or 0.0) * signal_multiplier
            s_delta = (payload.salience_delta or 0.0) * signal_multiplier
            c_delta = (payload.credibility_delta or 0.0)
            applied_updates.append(
                (target, p_delta, s_delta, c_delta, payload.reason or article.analysis.core_message)
            )
        else:
            for ext in article.analysis.extracted_actors:
                target = actors_rows.get(ext.actor.lower())
                if not target:
                    # Fuzzy substring fallback against scenario actor names
                    target = next(
                        (a for k, a in actors_rows.items() if ext.actor.lower() in k or k in ext.actor.lower()),
                        None,
                    )
                if not target and payload.auto_add_actors:
                    # Auto-add newly discovered stakeholder into this scenario
                    base_pos = max(10.0, min(90.0, 50.0 + ext.position_delta * 2.0))
                    a_cur = conn.execute(
                        """
                        INSERT OR IGNORE INTO actors (scenario_id, name, role, position, leverage, salience, credibility, notes)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            scenario_id,
                            ext.actor,
                            "Extracted from ingested article",
                            round(base_pos, 1),
                            0.55,
                            0.65,
                            0.65,
                            ext.stance_summary or "",
                        ),
                    )
                    new_row = conn.execute(
                        "SELECT * FROM actors WHERE scenario_id = ? AND name = ?",
                        (scenario_id, ext.actor),
                    ).fetchone()
                    if new_row:
                        target = dict(new_row)
                        actors_rows[target["name"].lower()] = target
                if not target:
                    continue
                applied_updates.append(
                    (
                        target,
                        ext.position_delta * signal_multiplier,
                        ext.salience_delta * signal_multiplier,
                        ext.credibility_delta,
                        ext.stance_summary or article.analysis.core_message,
                    )
                )

        if not applied_updates:
            raise HTTPException(
                status_code=400,
                detail="No matching scenario actors were found in this article's extraction. Select a target actor manually to apply.",
            )

        for target, p_delta, s_delta, c_delta, reason in applied_updates:
            new_pos = max(0.0, min(100.0, target["position"] + p_delta))
            new_sal = max(0.05, min(1.0, target["salience"] + s_delta))
            new_cred = max(0.05, min(1.0, target["credibility"] + c_delta))
            conn.execute(
                "UPDATE actors SET position = ?, salience = ?, credibility = ? WHERE id = ?",
                (round(new_pos, 2), round(new_sal, 3), round(new_cred, 3), target["id"]),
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
                    article.id,
                    target["name"],
                    round(p_delta, 2),
                    round(s_delta, 3),
                    round(c_delta, 3),
                    article.analysis.signal_type,
                    reason[:400],
                    now,
                ),
            )

        conn.execute("UPDATE scenarios SET updated_at = ? WHERE id = ?", (now, scenario_id))

    return _detail_after_forecast(scenario_id)


@app.post("/api/scenarios/{scenario_id}/forecast")
def run_scenario_forecast_endpoint(scenario_id: int) -> Dict[str, Any]:
    _run_forecast(scenario_id)
    return get_scenario_detail(scenario_id)


@app.post("/api/scenarios/{scenario_id}/export-report")
def export_scenario_report(scenario_id: int, polish_with_llm: bool = False) -> Dict[str, Any]:
    detail = get_scenario_detail(scenario_id)
    if not any(f["scored"] for f in detail["forecasts"]):
        raise HTTPException(status_code=409, detail="Run a forecast first: there is no LLM forecast to report yet.")
    return build_scenario_reports(detail, polish_with_llm=polish_with_llm)
