"""v2.0 promise: a failed LLM call is a visible failure, never an answer."""
import json
import sqlite3

import pytest

from conftest import ANALYSIS, FORECAST, MODEL, PLAYERS, QUESTION, RATING

PASTE = {
    "title": "Remarks by Commissioner on the package",
    "text": "Commissioner said European Remarks matter. But the European package is signed. Remarks follow.",
    "source_name": "Test source",
}


def paste(client, **extra):
    resp = client.post("/api/articles/ingest-paste", json={**PASTE, **extra})
    assert resp.status_code == 200
    return resp.json()


def seed_id(client):
    return client.get("/api/scenarios").json()[0]["id"]


def test_garbage_reply_keeps_article_but_gives_no_analysis(client, ollama):
    ollama.override = "I would rather not."
    art = paste(client)
    assert art["analysis"] is None
    assert "valid JSON" in art["analysis_error"]

    n = len(client.get("/api/scenarios").json())
    assert client.post(f"/api/scenarios/from-article/{art['id']}").status_code == 502
    assert len(client.get("/api/scenarios").json()) == n

    # A later success clears the error
    ollama.override = None
    fixed = client.post(f"/api/articles/{art['id']}/analyze").json()
    assert fixed["analysis"]["provider_used"] == f"ollama:{MODEL}"
    assert fixed["analysis_error"] is None


@pytest.mark.parametrize(
    "broken",
    [
        {"core_message": ""},
        {"headline_match": None},
        {"headline_match": "95"},
        {"signal_type": "costly_action | mixed | cheap_talk"},
        {"hard_facts": "one string"},
        {"extracted_actors": [{"actor": "X", "position_delta": "a lot"}]},
    ],
)
def test_incomplete_analysis_is_rejected(client, ollama, broken):
    ollama.override = json.dumps({**ANALYSIS, **broken})
    art = paste(client)
    assert art["analysis"] is None
    assert art["analysis_error"]


@pytest.mark.parametrize(
    "broken",
    [
        {"actors": PLAYERS["actors"][:1]},
        {"actors": [PLAYERS["actors"][0], {"name": "No role"}]},
        {"base_rate": None},
        {"base_rate": 50},
        {"base_rate_reason": ""},
    ],
)
def test_incomplete_scenario_is_rejected(client, ollama, broken):
    art = paste(client)
    n = len(client.get("/api/scenarios").json())
    ollama.queue = [json.dumps(QUESTION), json.dumps({**PLAYERS, **broken})]
    assert client.post(f"/api/scenarios/from-article/{art['id']}").status_code == 502
    assert len(client.get("/api/scenarios").json()) == n


@pytest.mark.parametrize("broken", [{"prefers": "YES"}, {"leverage": 0.8}, {"strength": "a bit"}, {"wish": ""}])
def test_incomplete_rating_is_rejected(client, ollama, broken):
    art = paste(client)
    n = len(client.get("/api/scenarios").json())
    ollama.queue = [json.dumps(QUESTION), json.dumps(PLAYERS), json.dumps({**RATING, **broken})]
    resp = client.post(f"/api/scenarios/from-article/{art['id']}")
    assert resp.status_code == 502 and "EU AI Office" in resp.json()["detail"]
    assert len(client.get("/api/scenarios").json()) == n


def test_green_light_needs_a_real_answer(client, ollama):
    status = client.get("/api/settings/llm").json()
    assert (status["active_ready"], status["problem"]) == (False, "Not tested yet")
    assert client.post("/api/settings/llm/test").json()["active_ready"] is True

    # A key alone is not enough: this is what made v1 look as if Gemini was answering
    ollama.http_status, ollama.http_error = 404, {"message": "models/gemini-9 is not found"}
    saved = client.put("/api/settings/llm", json={
        "llm_provider": "openai_compat", "api_base_url": ollama.url, "api_key": "k", "api_model": "gemini-9"}).json()
    assert (saved["active_ready"], saved["problem"]) == (False, "Model not found")
    assert saved["problem_detail"].endswith("models/gemini-9 is not found")


def test_busy_server_is_asked_again(client, ollama):
    ollama.busy = 2
    assert paste(client)["analysis"] is not None
    assert len(ollama.requests) == 3

    ollama.busy = 3
    assert "high demand" in paste(client)["analysis_error"]


def test_model_is_never_swapped(client, ollama):
    ollama.models = ["fake-modelvl:7b", "fake-model:3b"]
    art = paste(client)
    assert art["analysis"] is None
    assert "not installed" in art["analysis_error"]
    assert ollama.requests == []
    status = client.get("/api/settings/llm").json()
    assert status["active_ready"] is False
    assert MODEL in status["problem"]


def test_forecast_failure_stores_nothing(client, ollama):
    sid = seed_id(client)
    ollama.http_status = 500
    resp = client.post(f"/api/scenarios/{sid}/forecast")
    assert resp.status_code == 502
    assert resp.json()["code"] == "http_error"
    detail = client.get(f"/api/scenarios/{sid}").json()
    assert detail["forecasts"] == []
    assert client.get("/api/scenarios").json()[0]["latest_probability"] is None
    assert client.post(f"/api/scenarios/{sid}/export-report").status_code == 409

    ollama.http_status = 200
    ollama.override = json.dumps({k: v for k, v in FORECAST.items() if k != "probability_adjustment"})
    assert client.post(f"/api/scenarios/{sid}/forecast").status_code == 502


def test_math_and_llm_adjustment_are_stored_apart(client, ollama):
    sid = seed_id(client)
    math = client.get(f"/api/scenarios/{sid}").json()["model_probability"]
    fc = client.post(f"/api/scenarios/{sid}/forecast").json()["forecasts"][0]
    assert fc["model_probability"] == math
    assert fc["llm_adjustment"] == 0.05
    assert fc["probability"] == pytest.approx(math + 0.05)

    ollama.override = json.dumps({**FORECAST, "probability_adjustment": 5})
    assert client.post(f"/api/scenarios/{sid}/forecast").status_code == 502


def test_base_rate_is_explained_and_editable(client):
    art = paste(client)
    detail = client.post(f"/api/scenarios/from-article/{art['id']}").json()
    sid, before = detail["scenario"]["id"], detail["model_probability"]
    assert detail["scenario"]["base_rate_reason"] == PLAYERS["base_rate_reason"]

    url = f"/api/scenarios/{sid}/base-rate"
    edited = client.patch(url, json={"base_rate": 0.9, "reason": "My sources"}).json()
    assert edited["scenario"]["base_rate_reason"] == "My sources"
    assert edited["model_probability"] == pytest.approx(before + 0.25 * (0.9 - 0.4), abs=1e-3)
    assert client.patch(url, json={"base_rate": 50}).status_code == 422

    client.post(f"/api/scenarios/{sid}/resolve", json={"outcome": "yes"})
    assert client.patch(url, json={"base_rate": 0.5}).status_code == 409


def test_prompts_hold_no_example_numbers():
    """qwen2.5vl copied 58 / 0.5 / 0.8 / 0.85 / 0.75 and a spin score of 0 straight from our examples."""
    import re

    from app.services.despin_analyzer import DESPIN_SYSTEM_PROMPT
    from app.services.forecaster import FORECAST_SYSTEM_PROMPT
    from app.services.scenario_generator import PLAYERS_TASK, QUESTION_TASK, RATING_TASK

    for prompt in (DESPIN_SYSTEM_PROMPT, FORECAST_SYSTEM_PROMPT, QUESTION_TASK, PLAYERS_TASK, RATING_TASK):
        assert not re.search(r'"\w+":\s*-?\d', prompt)


def test_evidence_survives_a_failed_forecast(client, ollama):
    sid = seed_id(client)
    art = paste(client)
    ollama.fail_on = "forecasting council"
    resp = client.post(f"/api/scenarios/{sid}/apply-article", json={"article_id": art["id"]})
    assert resp.status_code == 200
    assert resp.json()["forecast_error"]
    assert resp.json()["forecasts"] == []
    assert resp.json()["evidence_log"][0]["actor_name"] == "EU AI Office"


def test_rules_run_only_on_request_and_never_feed_forecasts(client, ollama):
    ollama.override = "garbage"
    art = paste(client)
    ruled = client.post(f"/api/articles/{art['id']}/analyze-rules").json()
    assert ruled["analysis"]["rule_based"] is True
    assert ruled["analysis"]["provider_used"] == "rule-based"
    assert ruled["analysis"]["extracted_actors"] == []

    sid = seed_id(client)
    before = client.get(f"/api/scenarios/{sid}").json()
    resp = client.post(f"/api/scenarios/{sid}/apply-article", json={"article_id": art["id"]})
    assert resp.status_code == 502  # needs an LLM analysis first
    after = client.get(f"/api/scenarios/{sid}").json()
    assert after["actors"] == before["actors"] and after["evidence_log"] == before["evidence_log"]

    client.post("/api/clusters/rebuild?threshold=0.06")
    assert art["id"] not in client.get("/api/clusters").json()["clustered_article_ids"]
    card = next(c for c in client.get("/api/sources/scorecard").json() if c["source_name"] == "Test source")
    assert card["analyzed_count"] == 0

    ollama.override = None
    client.post(f"/api/articles/{art['id']}/analyze")
    assert client.post(f"/api/articles/{art['id']}/analyze-rules").status_code == 409


def test_every_call_is_logged(client, ollama):
    paste(client)
    ollama.override = "garbage"
    client.post(f"/api/scenarios/{seed_id(client)}/forecast")
    failed, good = client.get("/api/llm-calls").json()
    assert (good["purpose"], good["ok"], good["model"]) == ("despin", True, MODEL)
    assert good["model_version"] == f"sha-{MODEL}"
    assert good["temperature"] == ollama.requests[0]["options"]["temperature"]
    assert good["messages"] == ollama.requests[0]["messages"]
    assert (good["num_ctx"], good["prompt_tokens"]) == (16384, 1234)
    assert json.loads(json.loads(good["raw_response"])["message"]["content"]) == ANALYSIS
    assert (failed["purpose"], failed["ok"], failed["error_code"]) == ("forecast", False, "invalid_output")
    assert "garbage" in failed["raw_response"]
    assert len(client.get("/api/llm-calls?failed_only=true").json()) == 1


def test_long_prompts_are_never_cut_silently(client, ollama):
    """Found with a real 10,000-character Bulgarian article: Ollama had dropped our instructions."""
    paste(client, text="Куба " * 2500)
    sent = ollama.requests[0]
    assert sent["options"]["num_ctx"] == 16384
    assert sent["truncate"] is False and sent["shift"] is False
    assert sent["think"] is False and sent["options"]["num_predict"] == 4096

    ollama.http_status, ollama.http_error = 400, "the prompt is longer than the context length"
    assert "Nothing was cut" in paste(client)["analysis_error"]
    ollama.http_status = 200

    ollama.done_reason = "length"
    art = paste(client)
    assert art["analysis"] is None
    assert "OLLAMA_NUM_CTX" in art["analysis_error"]

    ollama.eval_count = 4096
    assert "kept writing" in paste(client)["analysis_error"]


def test_api_key_is_not_logged(client, ollama, monkeypatch):
    from app.config import runtime_llm_config

    monkeypatch.setattr(runtime_llm_config, "llm_provider", "openai_compat")
    monkeypatch.setattr(runtime_llm_config, "api_base_url", ollama.url)
    monkeypatch.setattr(runtime_llm_config, "api_key", "sk-secret")
    ollama.http_status = 400
    monkeypatch.setattr(ollama, "reply_to", lambda system: "")
    art = paste(client)
    assert "400" in art["analysis_error"]
    assert "sk-secret" not in json.dumps(client.get("/api/llm-calls").json())


def test_resolving_without_a_forecast_is_not_scored(client):
    sid = seed_id(client)
    detail = client.post(f"/api/scenarios/{sid}/resolve", json={"outcome": "no"}).json()
    assert detail["scenario"]["status"] == "resolved"
    assert detail["brier_resolution"] is None
    board = client.get("/api/scoreboard").json()
    assert (board["resolved_count"], board["unscored_count"]) == (0, 1)


def test_v1_database_migration(tmp_path, monkeypatch, ollama):
    """Old fallback forecasts stay readable but unscored; rule-invented scenarios can't be forecast."""
    from fastapi.testclient import TestClient

    from app.main import app

    path = tmp_path / "v1.db"
    monkeypatch.setenv("SIGNAL_GAME_DB", str(path))
    with TestClient(app) as c:
        sid = seed_id(c)
        c.post(f"/api/scenarios/{sid}/forecast")

    db = sqlite3.connect(path)
    db.execute("ALTER TABLE scenarios DROP COLUMN generated_by")
    db.execute("ALTER TABLE articles DROP COLUMN analysis_error")
    db.execute("ALTER TABLE scenarios DROP COLUMN base_rate_reason")
    db.execute("ALTER TABLE forecasts DROP COLUMN model_probability")
    db.execute("ALTER TABLE forecasts DROP COLUMN llm_adjustment")
    db.execute("DROP TABLE llm_calls")
    db.execute(
        "INSERT INTO forecasts SELECT NULL, scenario_id, 53.13, 0.9, 'a', 'b', 'c', '[]', "
        "'heuristic-fallback (api error)', created_at FROM forecasts"
    )
    db.execute(
        "INSERT INTO scenarios (id, title, question, axis_low_label, axis_high_label, created_at, updated_at) "
        "VALUES (99, 't', 'q?', 'l', 'h', 'x', 'x')"
    )
    db.executemany(
        "INSERT INTO actors (scenario_id, name, role, position, leverage, salience, credibility) "
        "VALUES (99, ?, 'Extracted entity from source text', 50, .5, .5, .5)",
        [("But",), ("Remarks",)],
    )
    db.commit()
    db.close()

    with TestClient(app) as c:
        detail = c.get(f"/api/scenarios/{sid}").json()
        assert [f["scored"] for f in detail["forecasts"]] == [False, True]
        real = detail["forecasts"][1]["probability"]
        brier = c.post(f"/api/scenarios/{sid}/resolve", json={"outcome": "no"}).json()["brier_resolution"]
        assert (brier["forecast_runs"], brier["final_probability"]) == (1, real)

        assert c.get("/api/scenarios/99").json()["scenario"]["generated_by"] == "rule-based"
        calls = len(ollama.requests)
        assert c.post("/api/scenarios/99/forecast").status_code == 409
        assert len(ollama.requests) == calls

        paste(c)  # invented actors are not offered to the LLM as known stakeholders
        known = ollama.requests[-1]["messages"][1]["content"].split("FULL TEXT")[0]
        assert "EU AI Office" in known and "Remarks," not in known and "But" not in known


def test_spin_is_a_word_that_the_app_turns_into_a_number(client, ollama):
    scores = []
    for word in ("matches", "loaded", "exaggerates", "misleads", "contradicts"):
        ollama.override = json.dumps({**ANALYSIS, "headline_match": word})
        scores.append(paste(client)["analysis"]["headline_divergence_score"])
    assert scores == [0, 25, 50, 75, 100]

    fields = list(ollama.requests[-1]["format"]["properties"])
    assert fields.index("spin_explanation") < fields.index("headline_match")
