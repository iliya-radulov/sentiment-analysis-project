import json
import time

import pytest

from conftest import MODEL, QUESTION

from app.services.scenario_generator import canonical_name
from app.services.stability import number_pattern, summarize

FRAME = {**QUESTION, "threshold": 50}
TEXT = "The EU AI Office drafted it. " + "Filler sentence. " * 2000 + "At the very end, Russia objects."


def player(name, prefers="HIGH", strength="clearly", leverage="moderate", quote="", role="A role"):
    return {"name": name, "role": role, "quote": quote, "rating": {
        "wish": "It wants that.", "prefers": prefers, "strength": strength, "power": "It can act.",
        "leverage": leverage, "salience": "medium", "credibility": "sometimes"}}


def one_run(base_rate, *players):
    """The model's answers for one run: the list, then one rating per player."""
    actors = [{k: p[k] for k in ("name", "role", "quote")} for p in players]
    listing = {"base_rate": base_rate, "base_rate_reason": f"reason {base_rate}", "actors": actors}
    return [json.dumps(listing)] + [json.dumps(p["rating"]) for p in players]


def article(client):
    return client.post("/api/articles/ingest-paste", json={"title": "Draft", "text": TEXT, "auto_analyze": False}).json()["id"]


def wait(client, batch_id):
    for _ in range(200):
        batch = client.get(f"/api/batches/{batch_id}").json()
        if batch["status"] != "running":
            return batch
        time.sleep(0.05)
    raise AssertionError("batch did not finish")


def start(client, aid, runs):
    resp = client.post("/api/batches", json={"article_id": aid, "runs": runs, **FRAME})
    assert resp.status_code == 200, resp.text
    return resp.json()["id"]


def test_same_question_is_rated_repeatedly_and_summarized(client, ollama):
    aid = article(client)
    ollama.queue = (
        one_run(0.1, player("USA", "HIGH", "completely", "decisive"),
                player("Russia", "LOW", "clearly", "strong", "Russia objects"), player("Cuba", "LOW"))
        + one_run(0.3, player("the United States", "HIGH", "clearly", "strong"),
                  player("Russia", "LOW", "slightly", "moderate", "invented words"))
        + ["garbage"]
        + one_run(0.2, player("United States", "HIGH", "slightly", "strong"),
                  player("Russia", "HIGH", "slightly", "moderate", "russia OBJECTS."), player("EU", "LOW"))
    )
    batch = wait(client, start(client, aid, 4))
    assert batch["status"] == "done"
    assert [r["error"] is None for r in batch["runs"]] == [True, True, False, True]

    summary = batch["summary"]
    players = {p["name"]: p for p in summary["players"]}
    assert summary["runs"] == 3
    assert players["United States"]["appears"] == 3
    assert players["United States"]["position"] == {"median": 82.5, "min": 65, "max": 100}
    assert (players["Russia"]["in_article"], players["Russia"]["switches_side"]) == (2, True)
    assert not players["Cuba"]["stable"] and not players["European Union"]["stable"]
    assert [a["name"] for a in summary["consensus"]["actors"]] == ["United States", "Russia"]
    assert (summary["consensus"]["base_rate"], summary["consensus"]["base_rate_reason"]) == (0.2, "reason 0.2")

    # Every run got the same question and the whole article
    everything = [r["messages"] for r in ollama.requests]
    sent = [m for m in everything if "Name every government" in m[1]["content"]]
    assert len(sent) == 4 and all(m == sent[0] for m in sent)
    # Every player is rated alone, after the same opening text, so Ollama can reuse what it has read
    ratings = [m for m in everything if "Judge ONE player only" in m[1]["content"]]
    assert len(ratings) == 3 + 2 + 3
    opening = sent[0][1]["content"].split("TASK")[0]
    assert all(m[0] == sent[0][0] and m[1]["content"].startswith(opening) for m in ratings)
    assert QUESTION["question"] in sent[0][1]["content"]
    assert "At the very end, Russia objects." in sent[0][1]["content"]

    detail = client.post(f"/api/batches/{batch['id']}/scenario").json()
    assert detail["scenario"]["generated_by"] == f"ollama:{MODEL} (median of 3 runs)"
    assert detail["scenario"]["question"] == QUESTION["question"]
    assert detail["model_probability"] == summary["consensus"]["probability"]
    assert detail["forecasts"][0]["scored"] is True


def test_task_follows_the_article_and_the_schema_is_enforced(client, ollama):
    wait(client, start(client, article(client), 1))
    user = ollama.requests[0]["messages"][1]["content"]
    assert user.index("END OF ARTICLE") < user.index(QUESTION["question"])
    assert ollama.requests[0]["format"]["properties"]["actors"]["items"]["required"] == [
        "name", "role", "quote"]
    assert ollama.requests[1]["format"]["properties"]["leverage"]["enum"] == [
        "none", "weak", "moderate", "strong", "decisive"]


def test_answers_in_another_language_are_refused(client, ollama):
    """qwen2.5vl answered in Chinese on a long Bulgarian article."""
    aid = article(client)
    ollama.queue = (one_run(0.5, player("Cuba"), player("\u7f8e\u56fd"))[:1]
                    + one_run(0.5, player("Russia"), player("Cuba", role="\u0441\u044a\u044e\u0437\u043d\u0438\u043a"))[:1])
    errors = [r["error"] for r in wait(client, start(client, aid, 2))["runs"]]
    assert "Chinese characters" in errors[0] and "Cyrillic" in errors[1]


def test_no_scenario_without_agreement(client, ollama):
    aid = article(client)
    ollama.queue = [a for i in range(3) for a in one_run(0.1, player(f"A{i}"), player(f"B{i}", "LOW"))]
    batch = wait(client, start(client, aid, 3))
    assert batch["summary"]["consensus"] is None
    assert client.post(f"/api/batches/{batch['id']}/scenario").status_code == 409


def test_setup_problem_stops_all_runs(client, ollama):
    aid = article(client)
    ollama.models = []
    batch = wait(client, start(client, aid, 10))
    assert batch["status"] == "stopped" and "not installed" in batch["error"]
    assert len(batch["runs"]) == 1


def test_cancel_and_one_batch_at_a_time(client, ollama, monkeypatch):
    aid = article(client)
    real = ollama.reply_to
    monkeypatch.setattr(ollama, "reply_to", lambda s: (time.sleep(0.3), real(s))[1])
    bid = start(client, aid, 20)
    assert client.post("/api/batches", json={"article_id": aid, "runs": 1, **FRAME}).status_code == 409
    assert client.post(f"/api/batches/{bid}/cancel").json()["status"] == "stopped"
    for _ in range(100):  # the worker frees itself after its current call
        resp = client.post("/api/batches", json={"article_id": aid, "runs": 1, **FRAME})
        if resp.status_code == 200:
            break
        time.sleep(0.05)
    assert wait(client, resp.json()["id"])["status"] == "done"
    assert len(client.get(f"/api/batches/{bid}").json()["runs"]) < 20
    assert client.delete(f"/api/batches/{bid}").json()["deleted"] is True


def test_question_is_proposed_but_not_stored(client, ollama):
    aid = article(client)
    frame = client.post(f"/api/articles/{aid}/propose-question").json()
    assert frame["question"] == QUESTION["question"] and frame["threshold"] == 50
    assert (frame["axis_low_label"], frame["axis_high_label"]) == ("Removed", "Kept")
    assert client.get("/api/batches").json() == []


@pytest.mark.parametrize(
    "raw,expected",
    [("САЩ", "United States"), ("The  U.S.", "United States"), ("European Union (EU)", "European Union"),
     ("Русия", "Russia"), ("Cuba", "Cuba"), ("US Chamber of Commerce", "US Chamber of Commerce")],
)
def test_spellings_of_one_player_are_merged(raw, expected):
    assert canonical_name(raw) == expected


def rated(*rows):
    return [{"leverage": a, "salience": b, "credibility": c} for a, b, c in rows]


def test_countdown_found_in_real_runs_is_flagged():
    """Runs 1 and 10 of the first "Cuba2" batch, where the model counted down the list."""
    run1 = rated((0.7, 0.9, 0.8), (0.6, 0.8, 0.7), (0.5, 0.7, 0.6), (0.4, 0.6, 0.5), (0.3, 0.5, 0.4), (0.2, 0.4, 0.3), (0.1, 0.3, 0.2))
    run10 = rated((0.8, 0.9, 0.7), (0.7, 0.8, 0.8), (0.6, 0.7, 0.6), (0.5, 0.5, 0.5), (0.4, 0.4, 0.4), (0.3, 0.3, 0.3), (0.3, 0.3, 0.3), (0.2, 0.2, 0.2))
    judged = rated((1.0, 0.75, 0.5), (0.25, 1.0, 0.75), (0.5, 0.5, 0.75), (0.5, 0.25, 0.5), (0.25, 0.75, 0.25))
    assert number_pattern(run1) == number_pattern(run10) == "countdown"
    assert number_pattern(rated(*[(0.8, 0.85, 0.75)] * 5)) == "identical"
    assert number_pattern(judged) is None


def test_progress_names_the_player(client, ollama, monkeypatch):
    aid = article(client)
    real = ollama.reply_to
    monkeypatch.setattr(ollama, "reply_to", lambda p: (time.sleep(0.25), real(p))[1])
    bid, seen = start(client, aid, 1), set()
    while (batch := client.get(f"/api/batches/{bid}").json())["status"] == "running":
        seen.add(batch["progress"])
        time.sleep(0.03)
    assert "Run 1: rating player 2 of 2: Large labs" in seen and batch["progress"] is None


def test_lone_decider_reaches_runs_scenario_and_report(client, ollama):
    aid = article(client)
    ollama.queue = one_run(0.9, player("United States", "HIGH", "clearly", "decisive"),
                           player("Cuba", "LOW", "clearly", "strong"), player("China", "LOW", "clearly", "strong"))
    batch = wait(client, start(client, aid, 1))
    assert batch["runs"][0]["decider"]["names"] == ["United States"]
    assert batch["runs"][0]["probability"] == batch["summary"]["consensus"]["probability"] > 0.85

    detail = client.post(f"/api/batches/{batch['id']}/scenario").json()
    assert detail["game_theory"]["decider"]["names"] == ["United States"]
    assert detail["forecasts"][0]["model_probability"] == batch["summary"]["consensus"]["probability"]
    assert '"decider"' in ollama.requests[-1]["messages"][1]["content"]


def _rated(name, position, notes, leverage=0.75, salience=0.75, credibility=0.75):
    return {"name": name, "role": notes, "notes": notes, "in_article": True, "position": position,
            "leverage": leverage, "salience": salience, "credibility": credibility}


def test_explanation_comes_from_a_run_on_the_median_side():
    """Real case: Russia's median was 17.5, but the Arena showed run 1's reason for 82.5."""
    runs = [{"base_rate": 0.85, "base_rate_reason": "r", "probability": 0.8,
             "actors": [_rated("Russia", p, f"wants {p}"), _rated("United States", 82.5, "keep")]}
            for p in (82.5, 17.5, 17.5)]
    summary = summarize(runs, 50)
    russia = next(p for p in summary["players"] if p["name"] == "Russia")
    assert russia["sides"] == {"low": 2, "undecided": 0, "high": 1}
    assert next(a for a in summary["consensus"]["actors"] if a["name"] == "Russia")["notes"] == "wants 17.5"


def test_players_sharing_some_words_are_not_called_identical():
    """Real run 2 of batch 10: rated one by one, with different leverage and salience."""
    levels = [(1, 1, 1), (1, 1, .75), (.75, 1, .75), (.75, 1, .75), (.75, .75, .75), (.75, 1, .75), (.75, .75, .75)]
    assert number_pattern([_rated(str(i), 50, "", *x) for i, x in enumerate(levels)]) is None
    assert number_pattern([_rated(str(i), 50, "") for i in range(5)]) == "identical"
