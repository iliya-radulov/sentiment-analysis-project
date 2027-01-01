import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from fastapi.testclient import TestClient

MODEL = "fake-model:7b"

ANALYSIS = {
    "detected_language": "en",
    "core_message": "The draft keeps an exemption for small startups.",
    "headline_match": "misleads",
    "spin_explanation": "The headline claims a ban the body does not support.",
    "signal_type": "mixed",
    "hard_facts": ["The draft exempts startups below 10^25 FLOP."],
    "cheap_talk": ["Every startup is destroyed."],
    "primary_evidence": ["EU AI Office draft"],
    "extracted_actors": [
        {"actor": "EU AI Office", "stance_summary": "Keeps exemptions", "position_delta": -4,
         "salience_delta": 0.02, "credibility_delta": 0.01}
    ],
}
QUESTION = {
    "title": "Startup exemption in the AI code",
    "question": "Will the exemption survive within 6 months?",
    "axis_low_label": "0 - Removed",
    "axis_high_label": "100 - Kept",
}
PLAYERS = {
    "base_rate": 0.4,
    "base_rate_reason": "Two of five similar exemptions survived.",
    "actors": [
        {"name": "EU AI Office", "role": "Regulator", "quote": ""},
        {"name": "Large labs", "role": "Lobby", "quote": ""},
    ],
}
RATING = {
    "wish": "It wants the exemption kept.",
    "prefers": "HIGH",
    "strength": "clearly",
    "power": "It writes the rules.",
    "leverage": "strong",
    "salience": "high",
    "credibility": "mostly",
}
FORECAST = {
    "strategist_view": "The regulator leads.",
    "skeptic_view": "Base rates are low.",
    "synthesis": "Slightly more likely than not.",
    "probability_adjustment": 0.05,
    "invalidation_triggers": ["A formal vote"],
}
CLUSTER = {"title": "AI code", "consensus_message": "The draft has exemptions.", "framing_comparison": ["A vs B"]}
REPORT = {"linkedin_post": "A polished post with probability numbers."}


class FakeOllama:
    """A real HTTP server speaking Ollama's API, so the connector itself is under test."""

    def __init__(self):
        self.models = [MODEL]
        self.override = None  # raw reply text for every call
        self.http_status = 200
        self.busy = 0  # answer HTTP 503 this many times first
        self.http_error = "model crashed"
        self.done_reason = "stop"
        self.eval_count = 100
        self.queue = []  # answers to use first, one per call
        self.fail_on = None  # part of a system prompt that gets garbage
        self.requests = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def _send(self, status, body):
                data = json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                self._send(200, {"models": [{"name": m, "digest": f"sha-{m}"} for m in outer.models]})

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                outer.requests.append(body)
                if outer.busy:
                    outer.busy -= 1
                    return self._send(503, {"error": {"message": "high demand"}})
                if outer.http_status != 200:
                    return self._send(outer.http_status, {"error": outer.http_error})
                self._send(
                    200,
                    {
                        "message": {"content": outer.reply_to("\n".join(m["content"] for m in body["messages"]))},
                        "done_reason": outer.done_reason,
                        "prompt_eval_count": 1234,
                        "eval_count": outer.eval_count,
                    },
                )

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def reply_to(self, prompt):
        if self.queue:
            return self.queue.pop(0)
        if self.override is not None:
            return self.override
        if self.fail_on and self.fail_on in prompt:
            return "sorry, no JSON"
        for marker, answer in (
            ("de-spin NLP extractor", ANALYSIS),
            ("Write one forecasting question", QUESTION),
            ("Name every government", PLAYERS),
            ("Judge ONE player only: Large labs", {**RATING, "prefers": "LOW"}),
            ("Judge ONE player only", RATING),
            ("You test a connection", {"ok": True}),
            ("forecasting council", FORECAST),
            ("echo-chamber auditor", CLUSTER),
            ("LinkedIn posts", REPORT),
        ):
            if marker in prompt:
                return json.dumps(answer)
        raise AssertionError(f"unexpected prompt: {prompt[:80]}")


@pytest.fixture
def ollama(monkeypatch):
    from app.services import llm_provider

    monkeypatch.setattr(llm_provider, "BUSY_WAITS", (0, 0))
    from app.config import runtime_llm_config

    fake = FakeOllama()
    monkeypatch.setattr(runtime_llm_config, "llm_provider", "ollama")
    monkeypatch.setattr(runtime_llm_config, "ollama_base_url", fake.url)
    monkeypatch.setattr(runtime_llm_config, "ollama_model", MODEL)
    for key in ("api_key", "api_base_url", "api_model"):  # restored after tests that change them
        monkeypatch.setattr(runtime_llm_config, key, getattr(runtime_llm_config, key))
    yield fake
    fake.server.shutdown()
    fake.server.server_close()


@pytest.fixture
def client(tmp_path, monkeypatch, ollama):
    monkeypatch.setenv("SIGNAL_GAME_DB", str(tmp_path / "test.db"))
    from app.main import app

    with TestClient(app) as c:
        yield c
