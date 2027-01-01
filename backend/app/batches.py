"""Repeated runs: one fixed question, the player step asked N times in the background."""
from __future__ import annotations

import json
import threading
from typing import Any, Dict, List

from fastapi import APIRouter, HTTPException

from .config import runtime_llm_config
from .database import get_conn, utc_now_iso
from .models import BatchCreate
from .services.llm_provider import SETUP_ERROR_CODES, LLMError
from .services.scenario_generator import propose_question, rate_players
from .services.stability import math_result, summarize

router = APIRouter()

# A local model answers one call at a time, so batches don't run side by side.
_worker_lock = threading.Lock()

# These would fail every further run in the same way.
STOP_CODES = SETUP_ERROR_CODES | {"prompt_too_long", "timeout"}


# What the running batch is doing right now, for the Runs page
_progress: Dict[int, str] = {}


class _Cancelled(Exception):
    pass


class _ModelChanged(Exception):
    pass


def _still_running(batch_id: int) -> bool:
    with get_conn() as conn:
        row = conn.execute("SELECT status FROM batches WHERE id = ?", (batch_id,)).fetchone()
    return row is not None and row["status"] == "running"


def _selected_model() -> str:
    if runtime_llm_config.llm_provider == "ollama":
        return f"ollama:{runtime_llm_config.ollama_model}"
    return f"api:{runtime_llm_config.api_model}"


def _get_batch(conn, batch_id: int) -> Dict[str, Any]:
    row = conn.execute("SELECT * FROM batches WHERE id = ?", (batch_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="These runs no longer exist")
    return dict(row)


def load_batch(batch_id: int) -> Dict[str, Any]:
    with get_conn() as conn:
        batch = _get_batch(conn, batch_id)
        rows = conn.execute("SELECT * FROM batch_runs WHERE batch_id = ? ORDER BY idx", (batch_id,)).fetchall()
    runs = []
    for row in rows:
        run = dict(row)
        run["actors"] = json.loads(run.pop("actors_json"))
        if run["error"] is None:  # older runs were stored with older maths
            run.update(math_result(run["actors"], batch["threshold"], run["base_rate"]))
        runs.append(run)
    batch["runs"] = runs
    batch["progress"] = _progress.get(batch_id)
    batch["summary"] = summarize([r for r in runs if r["error"] is None], batch["threshold"])
    return batch


def _finish(batch_id: int, status: str, error: str | None = None) -> None:
    with get_conn() as conn:
        conn.execute(
            "UPDATE batches SET status = ?, error = ? WHERE id = ? AND status = 'running'",
            (status, error, batch_id),
        )


def _work(batch: Dict[str, Any], raw_text: str, source_name: str) -> None:
    batch_id = batch["id"]
    try:
        for idx in range(1, batch["requested_runs"] + 1):
            def report(text: str, idx: int = idx) -> None:
                if not _still_running(batch_id):
                    raise _Cancelled
                if _selected_model() != batch["model"]:
                    raise _ModelChanged
                _progress[batch_id] = f"Run {idx}: {text}"


            run: Dict[str, Any] = {"base_rate": None, "base_rate_reason": "", "actors": []}
            result: Dict[str, Any] = {"equilibrium_position": None, "probability": None}
            failure: LLMError | None = None
            try:
                run = rate_players(batch, batch["article_title"], raw_text, source_name, report)
                result = math_result(run["actors"], batch["threshold"], run["base_rate"])
            except LLMError as exc:
                failure = exc

            with get_conn() as conn:
                if not conn.execute("SELECT 1 FROM batches WHERE id = ?", (batch_id,)).fetchone():
                    return
                conn.execute(
                    """
                    INSERT INTO batch_runs (
                        batch_id, idx, error, base_rate, base_rate_reason, actors_json,
                        equilibrium_position, probability, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        batch_id,
                        idx,
                        failure.message if failure else None,
                        run["base_rate"],
                        run["base_rate_reason"],
                        json.dumps(run["actors"], ensure_ascii=False),
                        result["equilibrium_position"],
                        result["probability"],
                        utc_now_iso(),
                    ),
                )
            if failure and failure.code in STOP_CODES:
                return _finish(batch_id, "stopped", failure.message)
        _finish(batch_id, "done")
    except _Cancelled:
        pass
    except _ModelChanged:
        _finish(batch_id, "stopped", "The model was changed in Settings, so the runs would not be comparable.")
    except Exception as exc:  # a crash must show up in the app, not only in the terminal
        _finish(batch_id, "stopped", f"Internal error: {exc}")
        raise
    finally:
        _progress.pop(batch_id, None)
        _worker_lock.release()


def mark_interrupted(conn) -> None:
    """At startup: whatever was running died with the last process."""
    conn.execute(
        "UPDATE batches SET status = 'stopped', error = 'The app was restarted during these runs.' WHERE status = 'running'"
    )


@router.post("/api/articles/{article_id}/propose-question")
def propose_question_endpoint(article_id: int) -> Dict[str, Any]:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM articles WHERE id = ?", (article_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Article not found")
    return propose_question(row["original_title"], row["raw_text"], row["source_name"])


@router.post("/api/batches")
def start_batch(payload: BatchCreate) -> Dict[str, Any]:
    with get_conn() as conn:
        article = conn.execute("SELECT * FROM articles WHERE id = ?", (payload.article_id,)).fetchone()
    if not article:
        raise HTTPException(status_code=404, detail="Article not found")
    if not _worker_lock.acquire(blocking=False):
        raise HTTPException(status_code=409, detail="Other runs are still going. Wait for them or stop them first.")
    try:
        with get_conn() as conn:
            batch_id = conn.execute(
                """
                INSERT INTO batches (
                    article_id, article_title, title, question, axis_low_label, axis_high_label,
                    threshold, requested_runs, model, status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'running', ?)
                """,
                (
                    payload.article_id,
                    article["original_title"],
                    payload.title.strip(),
                    payload.question.strip(),
                    payload.axis_low_label.strip(),
                    payload.axis_high_label.strip(),
                    payload.threshold,
                    payload.runs,
                    _selected_model(),
                    utc_now_iso(),
                ),
            ).lastrowid
            batch = _get_batch(conn, batch_id)
        threading.Thread(target=_work, args=(batch, article["raw_text"], article["source_name"]), daemon=True).start()
    except BaseException:
        _worker_lock.release()
        raise
    return load_batch(batch_id)


@router.get("/api/batches")
def list_batches() -> List[Dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT b.*, COUNT(r.idx) AS finished_runs, COUNT(r.error) AS failed_runs
            FROM batches b LEFT JOIN batch_runs r ON r.batch_id = b.id
            GROUP BY b.id ORDER BY b.id DESC
            """
        ).fetchall()
    return [dict(r) for r in rows]


@router.get("/api/batches/{batch_id}")
def get_batch(batch_id: int) -> Dict[str, Any]:
    return load_batch(batch_id)


@router.post("/api/batches/{batch_id}/cancel")
def cancel_batch(batch_id: int) -> Dict[str, Any]:
    """The call in progress still finishes; no further one starts."""
    with get_conn() as conn:
        _get_batch(conn, batch_id)
    _finish(batch_id, "stopped", "Stopped by you.")
    return load_batch(batch_id)


@router.delete("/api/batches/{batch_id}")
def delete_batch(batch_id: int) -> Dict[str, Any]:
    with get_conn() as conn:
        _get_batch(conn, batch_id)
        conn.execute("DELETE FROM batches WHERE id = ?", (batch_id,))
    return {"deleted": True, "id": batch_id}
