# Architecture & Roadmap

## Pipeline Overview

```text
[RSS Feeds / URLs / Pasted Posts]
              │
              ▼
  1. Ingestion & Full-Text Extraction (feedparser + trafilatura)
              │
              ▼
  2. NLP "De-Spin" Extractor (Local Ollama default | Optional Cloud API | Heuristic fallback)
     - Real core message vs. original headline (Clickbait/Spin Score 0-100)
     - Costly Actions (payoff-changing) vs. Cheap Talk (rhetoric/rumor)
     - Primary evidence / citations vs. derivative echo
     - Proposed stakeholder updates (actor, position_delta, salience_delta, credibility_delta)
              │
              ▼
  3. Persistent Scenario State (SQLite)
     - Tracked Scenarios with continuous policy axis (0..100)
     - Stakeholder table: Position, Leverage, Salience, Credibility
     - Full evidence audit log (every state shift linked to source quotes)
              │
              ▼
  4. Game-Theory Engine (Pure NumPy)
     - Spatial Bargaining Expected-Utility Model (iterative coalition rounds)
     - 2-Actor Strategic Escalation/Compromise Nash Equilibrium (pure & mixed)
              │
              ▼
  5. Forecasting Agent Layer + Dashboard (React + Vite + Framer Motion)
     - Stakeholder Strategist vs. Base-Rate Skeptic synthesis
     - Calibrated probability timeline & invalidation triggers
```

## Design Principles

1. **Full Text, Never Just Headlines:** Headlines optimize for clicks. Extraction reads the full body and explicitly scores headline-to-body divergence.
2. **Costly Signals vs. Cheap Talk:** In game theory, signed laws, capital commitments, and concrete actions move equilibria far more than anonymous leaks or punditry.
3. **Local-First, Pluggable LLM:** Defaults to local Ollama (`http://127.0.0.1:11434`), with an optional OpenAI-compatible API toggle and a deterministic fallback so development and testing never stall.
4. **Transparent Math:** The game-theory solver runs deterministic NumPy math on explicit actor parameters—no black-box LLM hallucinating random numbers.

## Next Phases (Post-MVP Slice)

- **Phase 2 (Echo-Chamber & Clustering):** Embed articles locally (`sqlite-vec`) to cluster multi-source coverage of the same event and auto-detect derivative echoes vs. original reporting.
- **Phase 3 (Dynamic Source Calibration):** Track Brier scores per scenario and per RSS source over time so reliable unofficial bloggers automatically earn higher weight.
- **Phase 4 (RSS Bridges & Multi-Scenario Auto-Routing):** Connect RSSHub for social/Telegram pulse feeds and auto-route incoming articles to relevant scenarios.
