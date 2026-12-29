from fastapi.testclient import TestClient

from app.services.brier_scoring import brier_score, brier_verdict


def test_brier_math_and_verdicts():
    assert round(brier_score(0.8, 1.0), 4) == 0.04
    assert brier_verdict(0.04) == "Sharp Hit"
    assert round(brier_score(0.5, 1.0), 4) == 0.25
    assert brier_verdict(0.20) == "Calibrated (Beats Coin Flip)"
    assert round(brier_score(0.9, 0.0), 4) == 0.81
    assert brier_verdict(0.81) == "Miss (Worse than Coin Flip)"


def test_resolve_reopen_and_scoreboard_flow(tmp_path, monkeypatch):
    db_file = tmp_path / "test_brier_scoreboard.db"
    monkeypatch.setenv("SIGNAL_GAME_DB", str(db_file))

    from app.config import runtime_llm_config
    monkeypatch.setattr(runtime_llm_config, "ollama_base_url", "http://127.0.0.1:1")

    from app.main import app

    with TestClient(app) as client:
        # Initially 0 resolved scenarios
        sb_init = client.get("/api/scoreboard").json()
        assert sb_init["resolved_count"] == 0
        assert sb_init["active_count"] >= 1

        scenarios = client.get("/api/scenarios").json()
        sid = scenarios[0]["id"]

        # Resolve scenario as NO (since demo EU AI equilibrium is ~49 < 58 threshold -> ~38% prob -> beats coin flip!)
        res_resp = client.post(
            f"/api/scenarios/{sid}/resolve",
            json={"outcome": "no", "notes": "Member states adopted 12-month SME open-weights sandbox."},
        )
        assert res_resp.status_code == 200
        detail = res_resp.json()
        assert detail["scenario"]["status"] == "resolved"
        assert detail["brier_resolution"] is not None
        assert detail["brier_resolution"]["outcome"] == 0
        assert detail["brier_resolution"]["brier_score"] < 0.25
        assert detail["brier_resolution"]["directional_hit"] is True

        # Global scoreboard reflects the resolved scenario
        sb_after = client.get("/api/scoreboard").json()
        assert sb_after["resolved_count"] == 1
        assert sb_after["mean_brier_score"] == detail["brier_resolution"]["brier_score"]
        assert sb_after["hit_rate_pct"] == 100.0

        # Source scorecard credits Brussels Tech Dispatch (-7.5 shift toward NO) with a forecast hit!
        cards = {c["source_name"]: c for c in client.get("/api/sources/scorecard").json()}
        assert cards["Brussels Tech Dispatch (Independent Newsletter)"]["forecast_hits"] >= 1

        # Reopen scenario restores active status cleanly
        reopen_resp = client.post(f"/api/scenarios/{sid}/reopen")
        assert reopen_resp.status_code == 200
        assert reopen_resp.json()["scenario"]["status"] == "active"
        assert reopen_resp.json()["brier_resolution"] is None
