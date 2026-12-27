# SignalGame — De-Spin News Reader & Game-Theory Forecasting Engine

A local-first strategic intelligence prototype that combines:

1. **Full-Text Multilingual "De-Spin" Reader & RSS Auto-Discovery** — Ingests unofficial RSS feeds (auto-discovering XML feeds from plain site domains, supporting UTF-8 & Cyrillic encodings), single article URLs, or pasted posts (e.g., LinkedIn hot takes). Strips clickbait framing, normalizes cross-language sources into English, and separates **costly actions** from **cheap talk**.
2. **Multi-Source Story Clustering & Anti-Echo-Chamber Filter** — Groups coverage of the same event across outlets and languages, compares spin side-by-side (`AI Cross-Compare`), boosts genuinely independent corroborations, and discounts derivative echoes to `0×` weight.
3. **Dynamic Source Credibility & Track-Record Scorecard** — Grades every feed and source automatically across **Headline Honesty**, **Hard Evidence Depth**, and **Originality**.
4. **Game-Theory Bargaining & Signaling Arena** — Spawns custom scenarios and real stakeholders from any article or cluster in one click, running a pure-NumPy **Spatial Bargaining Expected-Utility Model** (6 coalition rounds) plus a **Top-Rival 2×2 Nash Equilibrium** matrix.
5. **Hybrid Forecasting Council** — Synthesizes the deterministic equilibrium and base rate through two competing voices (**Stakeholder Strategist** vs. **Base-Rate Skeptic**) with calibrated probabilities and an **Evidence Audit Log**.

## Quick Start (Local-First)

### 1. Start Ollama (Optional but Recommended for Full NLP)
```bash
ollama serve
# In another terminal, pull a fast structured-JSON model (if you don't have one yet):
ollama pull qwen2.5:7b
```
*(If Ollama is not running, the app automatically falls back to a deterministic heuristic analyzer so you can still test the entire pipeline immediately.)*

### 2. Run the Backend (FastAPI + SQLite)
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

### 3. Run the Frontend (React + Vite)
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173` in your browser.

## Optional Cloud API Mode
Copy `.env.example` to `backend/.env` or switch providers live in the dashboard **Settings** drawer:
- `LLM_PROVIDER=ollama` *(default, local-only)*
- `LLM_PROVIDER=openai_compat` *(works with OpenAI, OpenRouter, Groq, Gemini OpenAI endpoint, etc.)*

## Running Tests
```bash
cd backend
source .venv/bin/activate
pytest -v
```

See [USER_MANUAL.md](./USER_MANUAL.md) for a plain-English guide to every button, badge, and slider, and [ARCHITECTURE.md](./ARCHITECTURE.md) for the full technical design and roadmap.
