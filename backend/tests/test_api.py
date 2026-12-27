import os
from fastapi.testclient import TestClient


def test_end_to_end_vertical_slice(tmp_path, monkeypatch):
    db_file = tmp_path / "test_signal_game.db"
    monkeypatch.setenv("SIGNAL_GAME_DB", str(db_file))

    from app.config import runtime_llm_config
    monkeypatch.setattr(runtime_llm_config, "ollama_base_url", "http://127.0.0.1:1")

    from app.main import app

    with TestClient(app) as client:
        # 1. Health & seeded demo state
        health = client.get("/api/health")
        assert health.status_code == 200
        assert health.json()["status"] == "ok"

        scenarios = client.get("/api/scenarios").json()
        assert len(scenarios) >= 1
        sid = scenarios[0]["id"]

        # 2. Paste a clickbait post -> De-Spin extraction runs automatically
        paste_resp = client.post(
            "/api/articles/ingest-paste",
            json={
                "title": "SHOCKING: EU AI Office DESTROYED every startup FOREVER!!",
                "text": (
                    "Everyone on LinkedIn is panicking! However, according to the official draft filing "
                    "published by the EU AI Office, small startups below 10^25 FLOP are explicitly exempt "
                    "from systemic audits, while Member State Tech Ministries signed a sandbox amendment."
                ),
                "source_name": "LinkedIn Test Post",
                "auto_analyze": True,
            },
        )
        assert paste_resp.status_code == 200
        article = paste_resp.json()
        assert article["analysis"] is not None
        assert article["analysis"]["headline_divergence_score"] >= 50
        assert len(article["analysis"]["hard_facts"]) >= 1

        # 3. Apply article evidence to scenario -> shifts actor & updates game-theory forecast
        apply_resp = client.post(
            f"/api/scenarios/{sid}/apply-article",
            json={
                "article_id": article["id"],
                "actor_name": "EU AI Office",
                "position_delta": -8.0,
                "salience_delta": 0.05,
                "credibility_delta": 0.02,
                "reason": "Official draft confirms SME carve-out below threshold.",
            },
        )
        assert apply_resp.status_code == 200
        detail = apply_resp.json()
        assert len(detail["forecasts"]) >= 2
        assert len(detail["game_theory"]["rounds"]) == 7
        assert detail["evidence_log"][0]["actor_name"] == "EU AI Office"

        # 4. Export LinkedIn post & Markdown strategic brief
        exp_resp = client.post(f"/api/scenarios/{sid}/export-report")
        assert exp_resp.status_code == 200
        report = exp_resp.json()
        assert "probability" in report["linkedin_post"].lower()
        assert "#GameTheory" in report["linkedin_post"]
        assert "## 2. Stakeholder Power & Stance Table" in report["markdown_report"]


def test_multilingual_article_and_spawn_scenario_from_article(tmp_path, monkeypatch):
    db_file = tmp_path / "test_multilingual.db"
    monkeypatch.setenv("SIGNAL_GAME_DB", str(db_file))

    from app.config import runtime_llm_config
    monkeypatch.setattr(runtime_llm_config, "ollama_base_url", "http://127.0.0.1:1")

    from app.main import app

    with TestClient(app) as client:
        # Ingest Bulgarian text (tests Unicode heuristic fallback & language detection)
        bg_resp = client.post(
            "/api/articles/ingest-paste",
            json={
                "title": "Западни разузнавателни служби са съдействали пряко на Киев за операции срещу Русия",
                "text": (
                    "Според публикуван доклад на западни медии, разузнавателни служби са предоставили ключови "
                    "технологии и координация за военни операции срещу Русия. Документът описва съвместни "
                    "решения на политическо ниво в Брюксел и Вашингтон."
                ),
                "source_name": "glasove.com",
                "auto_analyze": True,
            },
        )
        assert bg_resp.status_code == 200
        art = bg_resp.json()
        assert art["analysis"]["detected_language"] in {"bg", "ru"}

        # Spawn a brand-new scenario directly from the article
        spawn_resp = client.post(f"/api/scenarios/from-article/{art['id']}")
        assert spawn_resp.status_code == 200
        spawned = spawn_resp.json()
        assert spawned["scenario"]["id"] is not None
        assert len(spawned["actors"]) >= 2
        assert len(spawned["forecasts"]) >= 1
        assert len(spawned["game_theory"]["rounds"]) == 7

        # Add a custom actor and then delete the spawned scenario cleanly
        new_sid = spawned["scenario"]["id"]
        add_actor_resp = client.post(
            f"/api/scenarios/{new_sid}/actors",
            json={
                "name": "Regional Energy Transit Bloc",
                "role": "Infrastructure stakeholder",
                "position": 42.0,
                "leverage": 0.65,
                "salience": 0.75,
                "credibility": 0.80,
            },
        )
        assert add_actor_resp.status_code == 200
        del_resp = client.delete(f"/api/scenarios/{new_sid}")
        assert del_resp.status_code == 200
        assert del_resp.json()["deleted"] is True


def test_feedspot_directory_url_returns_helpful_422(tmp_path, monkeypatch):
    db_file = tmp_path / "test_rss_discover.db"
    monkeypatch.setenv("SIGNAL_GAME_DB", str(db_file))
    from app.config import runtime_llm_config
    monkeypatch.setattr(runtime_llm_config, "ollama_base_url", "http://127.0.0.1:1")

    from app.main import app

    with TestClient(app) as client:
        resp = client.post(
            "/api/feeds",
            json={"name": "Feedspot BG", "url": "https://rss.feedspot.com/bulgaria_news_rss_feeds/"},
        )
        assert resp.status_code == 422
        assert "Feedspot" in resp.json()["detail"]
