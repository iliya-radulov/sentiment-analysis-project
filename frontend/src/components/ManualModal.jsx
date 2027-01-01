import React, { useState } from 'react';
import { motion } from 'framer-motion';
import {
  BookOpen,
  Newspaper,
  Radar,
  Compass,
  ShieldCheck,
  AlertOctagon,
  Scale,
  X,
} from 'lucide-react';

const SECTIONS = [
  {
    id: 'quickstart',
    label: '3-Step Quick Start',
    icon: BookOpen,
  },
  {
    id: 'reader',
    label: 'De-Spin Reader',
    icon: Newspaper,
  },
  {
    id: 'arena',
    label: 'Game-Theory Arena',
    icon: Radar,
  },
  {
    id: 'forecast',
    label: 'Forecast Council',
    icon: Compass,
  },
];

export default function ManualModal({ onClose }) {
  const [section, setSection] = useState('quickstart');

  return (
    <motion.div
      className="modal-backdrop"
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      exit={{ opacity: 0 }}
      onClick={onClose}
    >
      <motion.div
        className="modal-card"
        style={{ maxWidth: 680 }}
        initial={{ opacity: 0, y: 18, scale: 0.97 }}
        animate={{ opacity: 1, y: 0, scale: 1 }}
        exit={{ opacity: 0, y: 12, scale: 0.97 }}
        transition={{ type: 'spring', stiffness: 360, damping: 28 }}
        onClick={(e) => e.stopPropagation()}
      >
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 14 }}>
          <div>
            <h2 style={{ margin: 0, fontSize: 18 }}>SignalGame — Quick User Guide</h2>
            <p style={{ margin: '4px 0 0', fontSize: 12, color: 'var(--text-muted)' }}>
              What every button, badge, and slider means.
            </p>
          </div>
          <button className="btn btn-ghost" onClick={onClose} aria-label="Close">
            <X size={18} />
          </button>
        </div>

        {/* Section Tabs */}
        <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', marginBottom: 16 }}>
          {SECTIONS.map((s) => {
            const Icon = s.icon;
            const active = section === s.id;
            return (
              <button
                key={s.id}
                type="button"
                onClick={() => setSection(s.id)}
                className={active ? 'btn btn-primary' : 'btn btn-secondary'}
                style={{ padding: '7px 12px', fontSize: 12 }}
              >
                <Icon size={13} />
                {s.label}
              </button>
            );
          })}
        </div>

        {section === 'quickstart' && (
          <div style={{ display: 'grid', gap: 12, fontSize: 13, lineHeight: 1.55, color: 'var(--text-secondary)' }}>
            <div className="card-elevated">
              <strong style={{ color: 'var(--text-primary)' }}>1. Bring in an article or post (De-Spin Reader)</strong>
              <p style={{ margin: '6px 0 0' }}>
                Paste text (like a LinkedIn post), enter an article URL, or fetch your RSS feeds. The AI reads the{' '}
                <em>full body text</em>—never trusting the headline alone.
              </p>
            </div>
            <div className="card-elevated">
              <strong style={{ color: 'var(--text-primary)' }}>2. Separate real facts from spin</strong>
              <p style={{ margin: '6px 0 0' }}>
                Check the <strong>De-Spun Core Message</strong>, the <strong>Headline Spin (0–100)</strong> bar, and
                whether the story is a real <strong>Costly Action</strong> or just <strong>Cheap Talk</strong>.
              </p>
            </div>
            <div className="card-elevated">
              <strong style={{ color: 'var(--text-primary)' }}>3. Run the Game-Theory Arena</strong>
              <p style={{ margin: '6px 0 0' }}>
                Click <strong>Spawn Scenario</strong> on any article to set a question and let the LLM rate the players several times, then build a strategic game from the medians
                with real stakeholders, or click <strong>Apply →</strong> to feed new evidence into an existing scenario.
              </p>
            </div>
          </div>
        )}

        {section === 'reader' && (
          <div style={{ display: 'grid', gap: 12, fontSize: 13, lineHeight: 1.55, color: 'var(--text-secondary)' }}>
            <div className="card-elevated">
              <strong style={{ color: 'var(--text-primary)' }}>Signal Badges (How much should you trust it?)</strong>
              <div style={{ display: 'grid', gap: 8, marginTop: 10 }}>
                <div>
                  <span className="badge badge-costly"><ShieldCheck size={11} /> Costly Action</span>{' '}
                  — Laws signed, money spent, products shipped, official filings, or data studies. <em>Moves forecasts strongly.</em>
                </div>
                <div>
                  <span className="badge badge-mixed"><Scale size={11} /> Mixed Signal</span>{' '}
                  — Real facts blended with opinion or speculation. <em>Moves forecasts moderately.</em>
                </div>
                <div>
                  <span className="badge badge-cheap"><AlertOctagon size={11} /> Cheap Talk</span>{' '}
                  — Rumors, hot takes, bluffs, or dramatic claims with weak evidence. <em>Automatically discounted.</em>
                </div>
              </div>
            </div>

            <div className="card-elevated">
              <strong style={{ color: 'var(--text-primary)' }}>Headline Spin Score (0–100) & Languages</strong>
              <ul style={{ margin: '8px 0 0', paddingLeft: 18, display: 'grid', gap: 5 }}>
                <li>The LLM picks a word and the app turns it into the number. It compares the headline with the article only, not with the truth.</li>
                <li><strong>Green:</strong> 0 matches · 25 loaded words (emotional or poetic, but no false claim).</li>
                <li><strong>Amber:</strong> 50 exaggerates or leaves out an important caveat.</li>
                <li><strong>Red, struck-through:</strong> 75 misleads (main claim not supported) · 100 contradicts the article.</li>
                <li><strong>Language Badge (EN, BG, DE...):</strong> Articles in any language are detected and summarized in English so cross-country news can feed the same scenario.</li>
              </ul>
            </div>

            <div className="card-elevated">
              <strong style={{ color: 'var(--text-primary)' }}>Story Clusters & Echo-Chamber Filter</strong>
              <p style={{ margin: '6px 0 0' }}>
                In <strong>Story Clusters</strong> mode, articles covering the same event (even across different languages!) are grouped together:
              </p>
              <ul style={{ margin: '6px 0 0', paddingLeft: 18, display: 'grid', gap: 4 }}>
                <li><strong>Primary Breaker / Independent (+Boost):</strong> Sources bringing real facts or new primary evidence earn a corroboration multiplier (e.g. <span className="mono">1.19×</span>).</li>
                <li><strong>Derivative Echo (0×):</strong> Duplicate posts or clickbait re-blogs repeating existing claims get <strong>0× extra weight</strong> so 5 echoes never fool the Arena.</li>
                <li><strong>AI Cross-Compare:</strong> Asks your LLM to explain how each outlet spun or omitted details differently.</li>
              </ul>
            </div>

            <div className="card-elevated">
              <strong style={{ color: 'var(--text-primary)' }}>RSS Feed Tiers</strong>
              <ul style={{ margin: '8px 0 0', paddingLeft: 18, display: 'grid', gap: 4 }}>
                <li><strong>Context:</strong> Long-form blogs, newsletters, and deep essays.</li>
                <li><strong>Pulse:</strong> Fast social/news wires for early alerts.</li>
                <li><strong>Anchor:</strong> Official documents, primary data, and filings.</li>
              </ul>
            </div>
          </div>
        )}

        {section === 'arena' && (
          <div style={{ display: 'grid', gap: 12, fontSize: 13, lineHeight: 1.55, color: 'var(--text-secondary)' }}>
            <div className="card-elevated">
              <strong style={{ color: 'var(--text-primary)' }}>The 0–100 Spectrum & Bargaining Rounds</strong>
              <p style={{ margin: '6px 0 0' }}>
                Each bubble is a player placed between outcome <strong>0</strong> (left) and outcome <strong>100</strong> (right).
                Press <strong>Play Rounds</strong> (or drag <span className="mono">R0 → R6</span>) to watch 6 rounds of coalition bargaining pull players toward the blue <strong>Equilibrium</strong> line. If Equilibrium passes the yellow <strong>Threshold</strong>, the forecast leans &ldquo;Yes.&rdquo;
              </p>
            </div>

            <div className="card-elevated">
              <strong style={{ color: 'var(--text-primary)' }}>The 4 Stakeholder Sliders (&ldquo;What-If&rdquo; Controls)</strong>
              <ul style={{ margin: '8px 0 0', paddingLeft: 18, display: 'grid', gap: 5 }}>
                <li><strong>Wanted outcome (0–100):</strong> Which result this player wants, not how tough it is. To make a player tougher, move it towards its end and raise Salience.</li>
                <li><strong>Leverage (%):</strong> How powerful they are (larger bubble = stronger pull).</li>
                <li><strong>Salience (%):</strong> How much they care right now (brighter glow = resists giving in).</li>
                <li><strong>Credibility (%):</strong> Track record of keeping promises vs. bluffing.</li>
              </ul>
            </div>

            <div className="card-elevated">
              <strong style={{ color: 'var(--text-primary)' }}>Top-Rival 2×2 Matrix (Nash Equilibrium)</strong>
              <p style={{ margin: '6px 0 0' }}>
                Tests the two strongest opposing players head-to-head on <strong>Compromise</strong> vs. <strong>Hardline</strong>.
                Green <strong>PURE NASH</strong> cells show stable outcomes where neither rival benefits from switching tactics alone.
              </p>
            </div>
          </div>
        )}

        {section === 'forecast' && (
          <div style={{ display: 'grid', gap: 12, fontSize: 13, lineHeight: 1.55, color: 'var(--text-secondary)' }}>
            <div className="card-elevated">
              <strong style={{ color: 'var(--text-primary)' }}>How the Probability % Is Calculated</strong>
              <p style={{ margin: '6px 0 0' }}>
                Anchored to deterministic math (<strong>75%</strong> game-theory equilibrium + <strong>25%</strong> historical base rate) plus an AI adjustment of at most ±15 points. If one side can decide alone (leverage 100%), the others are not averaged in and the weights turn around: <strong>75%</strong> base rate + <strong>25%</strong> what the decider wants. The panel shows both parts separately. The maths is exact, but the players&rsquo; numbers and the base rate are AI judgments unless you set them yourself.
              </p>
            </div>
            <div className="card-elevated">
              <strong style={{ color: 'var(--text-primary)' }}>Two Competing Voices</strong>
              <ul style={{ margin: '8px 0 0', paddingLeft: 18, display: 'grid', gap: 5 }}>
                <li><strong>Stakeholder Strategist:</strong> Explains who holds leverage and where coalitions are pulling.</li>
                <li><strong>Base-Rate Skeptic:</strong> Challenges hype, points out bluffing risks, and keeps expectations realistic.</li>
                <li><strong>Evidence Audit Log:</strong> Tracks every article you applied and exact point shifts per player.</li>
              </ul>
            </div>
            <div className="card-elevated">
              <strong style={{ color: 'var(--text-primary)' }}>Outcome Resolution & Brier Scoreboard</strong>
              <p style={{ margin: '6px 0 0' }}>
                Click <strong>Resolve Outcome</strong> in the Arena when a real-world event concludes (<strong>YES</strong> or <strong>NO</strong>).
                The <strong>Scoreboard</strong> tab tracks your <strong>Brier Score</strong> (<span className="mono">0.000</span> = perfect,{' '}
                <span className="mono">0.250</span> = 50/50 coin flip, lower is better) and shows how much your game-theory updates beat naive base rates.
              </p>
            </div>
          </div>
        )}

        <div style={{ display: 'flex', justifyContent: 'flex-end', marginTop: 18 }}>
          <button className="btn btn-primary" onClick={onClose}>
            Got It
          </button>
        </div>
      </motion.div>
    </motion.div>
  );
}
