# Architecture & Roadmap

## Pipeline Overview

```text
[RSS Feeds / URLs / Pasted Posts]
              │
              ▼
  1. Ingestion & Full-Text Extraction (feedparser + trafilatura)
              │
              ▼
  2. NLP "De-Spin" Extractor (Local Ollama default | Optional Cloud API; a failed call is shown as failed)
     - Real core message vs. original headline (Clickbait/Spin Score 0-100)
     - Costly Actions (payoff-changing) vs. Cheap Talk (rhetoric/rumor)
     - Primary evidence / citations vs. derivative echo
     - Proposed stakeholder updates (actor, position_delta, salience_delta, credibility_delta)
              │
              ▼
  3. Scenario Builder: fixed question, then N runs of the player step
     - Same question and full article every time; medians of the players named in at least half of the runs
              │
              ▼
  4. Persistent Scenario State (SQLite)
     - Tracked Scenarios with continuous policy axis (0..100)
     - Stakeholder table: Position, Leverage, Salience, Credibility
     - Full evidence audit log (every state shift linked to source quotes)
              │
              ▼
  5. Game-Theory Engine (Pure NumPy)
     - Spatial Bargaining Expected-Utility Model (iterative coalition rounds)
     - 2-Actor Strategic Escalation/Compromise Nash Equilibrium (pure & mixed)
              │
              ▼
  6. Forecasting Agent Layer + Dashboard (React + Vite + Framer Motion)
     - Stakeholder Strategist vs. Base-Rate Skeptic synthesis
     - Calibrated probability timeline & invalidation triggers
```

## Design Principles

1. **Full Text, Never Just Headlines:** Headlines optimize for clicks. Extraction reads the full body and explicitly scores headline-to-body divergence.
2. **Costly Signals vs. Cheap Talk:** In game theory, signed laws, capital commitments, and concrete actions move equilibria far more than anonymous leaks or punditry.
3. **Local-First, Pluggable LLM:** Defaults to local Ollama (`http://127.0.0.1:11434`), with an optional OpenAI-compatible API toggle. The chosen model is used exactly as selected. A failed call stays a failure: no other model, rule or number takes its place. The rule-based reading is a separate button and never feeds clusters, source scores or forecasts.
4. **Every Call on Record:** `llm_calls` stores the exact messages, raw reply, model version and temperature (also at `/api/llm-calls`).
5. **Transparent Math:** The game-theory solver runs deterministic NumPy math on explicit actor parameters—no black-box LLM hallucinating random numbers.

## Next Phases (Post-MVP Slice)

- **Phase 2 (Echo-Chamber & Clustering):** Embed articles locally (`sqlite-vec`) to cluster multi-source coverage of the same event and auto-detect derivative echoes vs. original reporting.
- **Phase 3 (Dynamic Source Calibration):** Track Brier scores per scenario and per RSS source over time so reliable unofficial bloggers automatically earn higher weight.
- **Phase 4 (RSS Bridges & Multi-Scenario Auto-Routing):** Connect RSSHub for social/Telegram pulse feeds and auto-route incoming articles to relevant scenarios.
