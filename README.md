# SignalGame — De-Spin News Reader & Game-Theory Forecasting Engine

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25750963.svg)](https://doi.org/10.5281/zenodo.25750963)
[![CI](https://github.com/iliya-radulov/signal-game/actions/workflows/ci.yml/badge.svg)](https://github.com/iliya-radulov/signal-game/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-38bdf8.svg)](./LICENSE)

A local-first strategic intelligence application that strips clickbait spin out of full-text news/posts and runs deterministic **game-theory bargaining & Nash equilibrium models** to forecast real-world outcomes.

![SignalGame Strategic Arena](./docs/signal-game-arena.jpg)

## Core Capabilities

1. **Full-Text Multilingual "De-Spin" Reader & RSS Auto-Discovery** — Ingests unofficial RSS feeds (auto-discovering XML feeds from plain site domains, supporting UTF-8 & Cyrillic encodings), single article URLs, or pasted posts (e.g., LinkedIn hot takes). Strips clickbait framing (`0–100` Spin Score), normalizes cross-language sources into English, and separates **costly actions** from **cheap talk**.
2. **Multi-Source Story Clustering & Anti-Echo-Chamber Filter** — Groups coverage of the same event across outlets and languages, compares spin side-by-side (`AI Cross-Compare`), boosts genuinely independent corroborations, and discounts derivative echoes to `0×` weight.
3. **Dynamic Source Credibility & Track-Record Scorecard** — Grades every feed and source automatically across **Headline Honesty**, **Hard Evidence Depth**, **Originality**, and resolved forecast hits.
4. **Game-Theory Bargaining & Signaling Arena** — Spawns custom scenarios and real stakeholders from any article or cluster in one click, running a pure-NumPy **Spatial Bargaining Expected-Utility Model** (6 coalition rounds) plus a **Top-Rival 2×2 Nash Equilibrium** matrix.
5. **Hybrid Forecasting Council, Brier Scoreboard & LinkedIn Exporter** — Synthesizes the deterministic equilibrium and base rate through two competing voices (**Stakeholder Strategist** vs. **Base-Rate Skeptic**), tracks resolved accuracy via **Brier Scores** (`(p - outcome)²`), and exports ready-to-share **LinkedIn Posts** & **Markdown Reports (`.md`)**.

---

## Quick Start (1-Command Local Launch)

```bash
chmod +x start.sh
./start.sh
```
Open **http://localhost:5173** in your browser.

### LLM Setup: Local Ollama
```bash
ollama serve
ollama pull qwen2.5:7b
```
*(Runs locally at zero API cost by default. You can also switch to any OpenAI-compatible Cloud API live in the top-right **Settings** drawer. To keep another model across restarts, copy `.env.example` to `backend/.env` and set `OLLAMA_MODEL`.)*

Analyses and forecasts need a working LLM. If a call fails, SignalGame says so and makes no forecast; it never switches to another model or to rules. Every call is stored with its raw reply, model version and temperature (`/api/llm-calls`).

### Manual Start (Backend & Frontend Separately)
```bash
# Terminal 1 — Backend (FastAPI + SQLite)
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000

# Terminal 2 — Frontend (React + Vite)
cd frontend
npm install && npm run dev
```

---

## Zero-Server Portfolio Demo Build (`$0` Static Hosting)

Want visitors on your portfolio website to interact with the Spatial Bargaining Arena, drag stakeholder sliders, inspect multi-source de-spin clusters, test Brier score resolution, and export LinkedIn posts **without running a backend server**?

```bash
cd frontend
npm run build:demo
```

This outputs a 100% self-contained static bundle in `frontend/dist/` (powered by the client-side game-theory solver in `src/demoEngine.js` with relative `./` asset paths) that you can host free on:
- **Vercel / Netlify / Cloudflare Pages:** Set root directory to `frontend` and build command to `npm run build:demo` (output: `dist`).
- **GitHub Pages / Portfolio Subfolder:** Copy `frontend/dist/` into any static folder (e.g., `/demos/signal-game/`) or embed via `<iframe>`.

---

## Running Tests

```bash
cd backend
source .venv/bin/activate
pytest -v
```

## Documentation & License
- [USER_MANUAL.md](./USER_MANUAL.md) — Plain-English guide to every badge, button, slider, and chart (also accessible inside the app via the **`? Guide`** button).
- [ARCHITECTURE.md](./ARCHITECTURE.md) — System pipeline and design principles.
- [CITATION.cff](./CITATION.cff) — Citation metadata (GitHub *"Cite this repository"* / Zenodo compatible).
- Licensed under the [MIT License](./LICENSE).

---

## AI Use Disclosure

- **AI-Assisted Development:** The core concept, system requirements, iterative UX feedback, and functional validation of **SignalGame** were directed and tested by the human author (**Iliya A. Radulov**), with software architecture, code implementation (FastAPI, NumPy game-theory solvers, React/Vite UI), automated tests, and documentation co-developed using AI coding assistance (**Google Gemini** via **Antigravity**).
- **Runtime AI & Analytical Disclaimer:** At runtime, SignalGame optionally uses local LLMs (via **Ollama**, e.g., `qwen2.5:7b`) or user-supplied cloud APIs to extract claims, score headline framing, and summarize strategic perspectives, while bargaining equilibria, Nash payoffs, and Brier scores are computed deterministically. Outputs reflect model-extracted interpretations of ingested sources and are intended for research, media literacy, and exploratory analysis—not automated financial, legal, or policy advice.
