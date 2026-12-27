from fastapi.testclient import TestClient

from app.services.clustering import build_multi_source_clusters


def test_clustering_groups_same_event_and_filters_echoes():
    items = [
        {
            "article_id": 1,
            "source_name": "Primary Policy Wire",
            "original_title": "EU Commission publishes draft battery recycling mandate for 2027",
            "raw_text": "Official draft filing sets 65% lithium recovery target for European automakers.",
            "detected_language": "en",
            "core_message": "The EU Commission published a draft battery recycling mandate requiring 65% lithium recovery by 2027.",
            "headline_divergence_score": 10,
            "signal_type": "costly_action",
            "hard_facts": [
                "EU Commission published draft battery recycling mandate.",
                "Sets 65% lithium recovery requirement by 2027.",
            ],
            "cheap_talk": [],
            "primary_evidence": ["EU Commission draft battery regulation text"],
            "extracted_actors": [{"actor": "EU Commission", "stance_summary": "Mandating 65% recovery", "position_delta": 8.0, "salience_delta": 0.05, "credibility_delta": 0.04}],
        },
        {
            "article_id": 2,
            "source_name": "Viral Copycat Blog",
            "original_title": "SHOCKING: Brussels just BANNED electric car batteries FOREVER!!",
            "raw_text": "Everyone is panicking about the EU Commission draft battery recycling mandate setting 65% lithium recovery.",
            "detected_language": "en",
            "core_message": "The EU Commission published a draft battery recycling mandate requiring 65% lithium recovery by 2027.",
            "headline_divergence_score": 91,
            "signal_type": "cheap_talk",
            "hard_facts": ["EU Commission published draft battery recycling mandate."],
            "cheap_talk": ["Claims Brussels banned electric car batteries forever."],
            "primary_evidence": [],
            "extracted_actors": [{"actor": "EU Commission", "stance_summary": "Extreme ban claim", "position_delta": 20.0, "salience_delta": 0.2, "credibility_delta": -0.1}],
        },
        {
            "article_id": 3,
            "source_name": "Automotive Industry Dispatch",
            "original_title": "German automakers file joint response requesting 18-month lithium phase-in",
            "raw_text": "Automakers responded to the EU Commission battery recycling mandate with supply-chain cost data.",
            "detected_language": "de",
            "core_message": "German automakers filed a formal response to the EU Commission battery recycling mandate requesting an 18-month lithium recovery phase-in.",
            "headline_divergence_score": 16,
            "signal_type": "costly_action",
            "hard_facts": [
                "German automakers filed formal consultation response on battery recycling mandate.",
                "Requested 18-month phase-in for 65% lithium recovery rule.",
            ],
            "cheap_talk": [],
            "primary_evidence": ["VDA automaker consultation filing & supply-chain dataset"],
            "extracted_actors": [{"actor": "German Automakers", "stance_summary": "Pushing 18-month phase-in", "position_delta": -6.0, "salience_delta": 0.06, "credibility_delta": 0.05}],
        },
        {
            "article_id": 4,
            "source_name": "Astronomy Weekly",
            "original_title": "James Webb telescope images distant exoplanet atmosphere",
            "raw_text": "Spectroscopy reveals methane and carbon dioxide around K2-18b.",
            "detected_language": "en",
            "core_message": "Astronomers detected methane and carbon dioxide in exoplanet K2-18b using JWST spectroscopy.",
            "headline_divergence_score": 8,
            "signal_type": "costly_action",
            "hard_facts": ["JWST detected methane and CO2 in K2-18b atmosphere."],
            "cheap_talk": [],
            "primary_evidence": ["JWST transmission spectrum paper"],
            "extracted_actors": [],
        },
    ]

    clusters = build_multi_source_clusters(items, threshold=0.18)
    assert len(clusters) == 1
    cl = clusters[0]
    assert cl["article_count"] == 3
    assert cl["independent_count"] == 2
    assert cl["echo_count"] == 1
    assert cl["effective_weight"] > 1.0  # 2 independent sources boost weight
    assert set(cl["languages"]) == {"de", "en"}

    roles_by_id = {m["article_id"]: m["role"] for m in cl["members"]}
    assert roles_by_id[1] == "primary_breaker"
    assert roles_by_id[2] == "derivative_echo"
    assert roles_by_id[3] == "independent_corroboration"

    # Echo's exaggerated +20 shift on EU Commission must be excluded; only Primary Breaker's +8.0 survives
    eu_actor = next(a for a in cl["extracted_actors"] if a["actor"] == "EU Commission")
    assert eu_actor["position_delta"] == 8.0


def test_pure_echo_chamber_gets_zero_extra_weight():
    base = {
        "article_id": 10,
        "source_name": "Original Blog",
        "original_title": "Central bank holds rates at 4.25%",
        "raw_text": "Monetary committee voted 7-2 to hold policy rates at 4.25%.",
        "detected_language": "en",
        "core_message": "The central bank voted 7-2 to hold policy interest rates steady at 4.25%.",
        "headline_divergence_score": 10,
        "signal_type": "costly_action",
        "hard_facts": ["Central bank voted 7-2 to hold rates at 4.25%."],
        "cheap_talk": [],
        "primary_evidence": ["Monetary policy committee minutes"],
        "extracted_actors": [],
    }
    echo_1 = {**base, "article_id": 11, "source_name": "Repost Site A", "primary_evidence": []}
    echo_2 = {**base, "article_id": 12, "source_name": "Repost Site B", "primary_evidence": []}

    clusters = build_multi_source_clusters([base, echo_1, echo_2], threshold=0.18)
    assert len(clusters) == 1
    assert clusters[0]["independent_count"] == 1
    assert clusters[0]["echo_count"] == 2
    assert clusters[0]["effective_weight"] == 1.0  # 2 echoes add 0.0x extra weight


def test_cluster_api_endpoints_end_to_end(tmp_path, monkeypatch):
    db_file = tmp_path / "test_clusters_api.db"
    monkeypatch.setenv("SIGNAL_GAME_DB", str(db_file))

    from app.config import runtime_llm_config
    monkeypatch.setattr(runtime_llm_config, "ollama_base_url", "http://127.0.0.1:1")

    from app.main import app

    with TestClient(app) as client:
        # Demo seed has 3 EU AI articles (2 costly actions + 1 viral LinkedIn hot take) -> auto-clustered on startup!
        c_resp = client.get("/api/clusters")
        assert c_resp.status_code == 200
        cdata = c_resp.json()
        assert len(cdata["clusters"]) >= 1

        cl = cdata["clusters"][0]
        assert cl["article_count"] >= 2
        cid = cl["id"]

        # Apply echo-filtered cluster to existing scenario
        scenarios = client.get("/api/scenarios").json()
        sid = scenarios[0]["id"]
        apply_resp = client.post(f"/api/scenarios/{sid}/apply-cluster/{cid}")
        assert apply_resp.status_code == 200
        updated_detail = apply_resp.json()
        assert "echo filtered" in updated_detail["evidence_log"][0]["quote_or_reason"]

        # Spawn brand-new scenario from the multi-source cluster
        spawn_resp = client.post(f"/api/scenarios/from-cluster/{cid}")
        assert spawn_resp.status_code == 200
        spawned = spawn_resp.json()
        assert spawned["scenario"]["id"] != sid
        assert len(spawned["actors"]) >= 2

        # Verify Source Credibility Scorecard ranks grounded primary newsletter well above viral hot-take post
        sc_resp = client.get("/api/sources/scorecard")
        assert sc_resp.status_code == 200
        cards = {c["source_name"]: c for c in sc_resp.json()}
        assert "Brussels Tech Dispatch (Independent Newsletter)" in cards
        assert "LinkedIn Viral Post (AI Policy Pundit)" in cards
        assert (
            cards["Brussels Tech Dispatch (Independent Newsletter)"]["credibility_pct"]
            > cards["LinkedIn Viral Post (AI Policy Pundit)"]["credibility_pct"] + 25
        )
