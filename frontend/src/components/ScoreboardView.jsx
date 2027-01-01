import React from 'react';
import { motion } from 'framer-motion';
import {
  Trophy,
  CheckCircle2,
  XCircle,
  RotateCcw,
  ArrowUpRight,
  Target,
  BarChart3,
} from 'lucide-react';
import { api } from '../api';

function brierColor(score) {
  if (score === null || score === undefined) return 'var(--text-secondary)';
  if (score <= 0.09) return 'var(--emerald)';
  if (score <= 0.25) return 'var(--accent)';
  return 'var(--rose)';
}

export default function ScoreboardView({
  scoreboard,
  scenarios = [],
  onOpenScenario,
  onRefreshAll,
  onNotify,
}) {
  const resolved = scoreboard?.resolved_scenarios || [];
  const meanBrier = scoreboard?.mean_brier_score;
  const buckets = scoreboard?.calibration_buckets || [];

  const handleReopen = async (sid, title) => {
    try {
      await api.reopenScenario(sid);
      onNotify(`Reopened scenario "${title}" back to active.`);
      await onRefreshAll();
    } catch (err) {
      onNotify(`Error: ${err.message}`);
    }
  };

  return (
    <div style={{ display: 'grid', gap: 20 }}>
      {/* Visual Brier Score Key (Lower = Better) */}
      <div
        className="card"
        style={{
          background:
            'linear-gradient(135deg, rgba(52, 211, 153, 0.06), rgba(56, 189, 248, 0.06))',
          borderColor: 'rgba(56, 189, 248, 0.28)',
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 8 }}>
          <Trophy size={18} color="var(--emerald)" />
          <h2 style={{ margin: 0, fontSize: 17 }}>
            Forecasting Accuracy & Brier Scoreboard
          </h2>
        </div>
        <p style={{ margin: '0 0 14px', fontSize: 12.5, color: 'var(--text-secondary)', lineHeight: 1.5 }}>
          The <strong>Brier Score</strong> <span className="mono">(p − outcome)²</span> grades probability forecasts fairly—
          <strong> lower numbers mean sharper accuracy</strong>:
        </p>

        {/* Visual Accuracy Ruler */}
        <div style={{ position: 'relative', paddingTop: meanBrier !== null && meanBrier !== undefined ? 24 : 4 }}>
          {meanBrier !== null && meanBrier !== undefined && (
            <motion.div
              initial={{ left: '50%' }}
              animate={{ left: `${Math.min(98, Math.max(2, meanBrier * 100))}%` }}
              transition={{ type: 'spring', stiffness: 160, damping: 22 }}
              style={{
                position: 'absolute',
                top: 0,
                transform: 'translateX(-50%)',
                zIndex: 3,
              }}
            >
              <span
                className="mono"
                style={{
                  fontSize: 10.5,
                  fontWeight: 700,
                  background: 'var(--bg-canvas)',
                  border: `1px solid ${brierColor(meanBrier)}`,
                  color: brierColor(meanBrier),
                  padding: '2px 7px',
                  borderRadius: 6,
                  whiteSpace: 'nowrap',
                }}
              >
                Your Avg: {meanBrier.toFixed(3)} ▼
              </span>
            </motion.div>
          )}

          <div
            style={{
              height: 11,
              borderRadius: 999,
              background:
                'linear-gradient(90deg, #34d399 0%, #38bdf8 25%, #fbbf24 45%, #fb7185 100%)',
              position: 'relative',
            }}
          >
            {/* 0.25 Coin-Flip Benchmark Tick */}
            <div
              style={{
                position: 'absolute',
                left: '25%',
                top: -3,
                bottom: -3,
                width: 2,
                background: '#fff',
              }}
            />
          </div>
          <div
            className="mono"
            style={{
              display: 'flex',
              justifyContent: 'space-between',
              fontSize: 10.5,
              color: 'var(--text-muted)',
              marginTop: 6,
              flexWrap: 'wrap',
              gap: 6,
            }}
          >
            <span style={{ color: 'var(--emerald)' }}>0.000 Perfect Crystal Ball</span>
            <span style={{ color: 'var(--accent)' }}>0.090 Sharp Hit</span>
            <span style={{ color: '#fff' }}>0.250 Coin Flip (50/50 Guess)</span>
            <span style={{ color: 'var(--rose)' }}>1.000 Confidently Wrong</span>
          </div>
        </div>
      </div>

      {/* 4 Headline KPI Cards */}
      <div
        style={{
          display: 'grid',
          gridTemplateColumns: 'repeat(auto-fit, minmax(215px, 1fr))',
          gap: 14,
        }}
      >
        <div className="card">
          <div style={{ fontSize: 11, color: 'var(--text-muted)', marginBottom: 4 }}>
            MEAN BRIER SCORE (LOWER = BETTER)
          </div>
          <div
            className="mono"
            style={{ fontSize: 26, fontWeight: 700, color: brierColor(meanBrier) }}
          >
            {meanBrier !== null && meanBrier !== undefined ? meanBrier.toFixed(3) : '—'}
          </div>
          <div style={{ fontSize: 11.5, color: 'var(--text-secondary)', marginTop: 4 }}>
            Trajectory Avg:{' '}
            <span className="mono">
              {scoreboard?.mean_trajectory_brier !== null &&
              scoreboard?.mean_trajectory_brier !== undefined
                ? scoreboard.mean_trajectory_brier.toFixed(3)
                : '—'}
            </span>
          </div>
        </div>

        <div className="card">
          <div style={{ fontSize: 11, color: 'var(--text-muted)', marginBottom: 4 }}>
            EDGE VS. 50/50 COIN FLIP
          </div>
          <div
            className="mono"
            style={{
              fontSize: 26,
              fontWeight: 700,
              color:
                (scoreboard?.skill_vs_coinflip_pct ?? 0) >= 0
                  ? 'var(--emerald)'
                  : 'var(--rose)',
            }}
          >
            {scoreboard?.skill_vs_coinflip_pct !== null &&
            scoreboard?.skill_vs_coinflip_pct !== undefined
              ? `${scoreboard.skill_vs_coinflip_pct >= 0 ? '+' : ''}${scoreboard.skill_vs_coinflip_pct}%`
              : '—'}
          </div>
          <div style={{ fontSize: 11.5, color: 'var(--text-secondary)', marginTop: 4 }}>
            Positive % beats random 0.250 guessing
          </div>
        </div>

        <div className="card">
          <div style={{ fontSize: 11, color: 'var(--text-muted)', marginBottom: 4 }}>
            GAME-THEORY EDGE VS. BASE RATE
          </div>
          <div
            className="mono"
            style={{
              fontSize: 26,
              fontWeight: 700,
              color:
                (scoreboard?.skill_vs_baserate_pct ?? 0) >= 0
                  ? 'var(--accent)'
                  : 'var(--amber)',
            }}
          >
            {scoreboard?.skill_vs_baserate_pct !== null &&
            scoreboard?.skill_vs_baserate_pct !== undefined
              ? `${scoreboard.skill_vs_baserate_pct >= 0 ? '+' : ''}${scoreboard.skill_vs_baserate_pct}%`
              : '—'}
          </div>
          <div style={{ fontSize: 11.5, color: 'var(--text-secondary)', marginTop: 4 }}>
            Base-Rate Brier:{' '}
            <span className="mono">
              {scoreboard?.mean_base_rate_brier !== null &&
              scoreboard?.mean_base_rate_brier !== undefined
                ? scoreboard.mean_base_rate_brier.toFixed(3)
                : '—'}
            </span>
          </div>
        </div>

        <div className="card">
          <div style={{ fontSize: 11, color: 'var(--text-muted)', marginBottom: 4 }}>
            DIRECTIONAL HIT RATE
          </div>
          <div className="mono" style={{ fontSize: 26, fontWeight: 700, color: 'var(--text-primary)' }}>
            {scoreboard?.hit_rate_pct !== null && scoreboard?.hit_rate_pct !== undefined
              ? `${Math.round(scoreboard.hit_rate_pct)}%`
              : '—'}
          </div>
          <div style={{ fontSize: 11.5, color: 'var(--text-secondary)', marginTop: 4 }}>
            {scoreboard?.resolved_count || 0} resolved · {scoreboard?.active_count || 0} active open
            {scoreboard?.unscored_count ? ` · ${scoreboard.unscored_count} without an LLM forecast (not scored)` : ''}
          </div>
        </div>
      </div>

      {/* Calibration Buckets Diagram */}
      {resolved.length > 0 && (
        <div className="card">
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 10 }}>
            <BarChart3 size={16} color="var(--accent)" />
            <h3 style={{ margin: 0, fontSize: 15 }}>
              Calibration Check (Predicted Confidence vs. Actual &ldquo;Yes&rdquo; Rate)
            </h3>
          </div>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: 12 }}>
            {buckets.map((b) => (
              <div key={b.label} className="card-elevated">
                <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 12, fontWeight: 600, marginBottom: 8 }}>
                  <span>{b.label}</span>
                  <span className="mono" style={{ color: 'var(--text-muted)' }}>{b.count} scenario(s)</span>
                </div>
                {b.count === 0 ? (
                  <div style={{ fontSize: 11.5, color: 'var(--text-muted)' }}>No resolved forecasts in this bucket yet.</div>
                ) : (
                  <div style={{ display: 'grid', gap: 7 }}>
                    <div>
                      <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 11, marginBottom: 3 }}>
                        <span style={{ color: 'var(--text-secondary)' }}>Avg Predicted</span>
                        <span className="mono" style={{ color: 'var(--accent)' }}>{b.avg_predicted_pct}%</span>
                      </div>
                      <div className="spin-meter-track" style={{ height: 6 }}>
                        <div className="spin-meter-fill" style={{ width: `${b.avg_predicted_pct}%`, background: 'var(--accent)' }} />
                      </div>
                    </div>
                    <div>
                      <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 11, marginBottom: 3 }}>
                        <span style={{ color: 'var(--text-secondary)' }}>Actual &ldquo;Yes&rdquo; Rate</span>
                        <span className="mono" style={{ color: 'var(--emerald)' }}>{b.actual_yes_pct}%</span>
                      </div>
                      <div className="spin-meter-track" style={{ height: 6 }}>
                        <div className="spin-meter-fill" style={{ width: `${b.actual_yes_pct}%`, background: 'var(--emerald)' }} />
                      </div>
                    </div>
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Resolved Scenarios List or Friendly Empty State */}
      {resolved.length === 0 ? (
        <div className="card" style={{ textAlign: 'center', padding: '32px 24px' }}>
          <Target size={32} color="var(--accent)" style={{ marginBottom: 10 }} />
          <h3 style={{ margin: '0 0 6px', fontSize: 16 }}>No Scenarios Resolved Yet</h3>
          <p style={{ margin: '0 auto 18px', maxWidth: 520, fontSize: 13, color: 'var(--text-secondary)', lineHeight: 1.55 }}>
            When a real-world question finishes (or if you want to test scoring right now!), open any scenario in the{' '}
            <strong>Strategic Arena</strong> and click <strong>Resolve Outcome</strong> (you can reopen it in one click anytime).
          </p>
          <div style={{ display: 'flex', justifyContent: 'center', gap: 10, flexWrap: 'wrap' }}>
            {scenarios.slice(0, 3).map((s) => (
              <button
                key={s.id}
                className="btn btn-secondary"
                onClick={() => onOpenScenario(s.id)}
              >
                Open &ldquo;{s.title.slice(0, 38)}&rdquo; <ArrowUpRight size={14} />
              </button>
            ))}
          </div>
        </div>
      ) : (
        <div style={{ display: 'grid', gap: 12 }}>
          <h3 style={{ margin: 0, fontSize: 15 }}>Resolved Scenario Audit ({resolved.length})</h3>
          {resolved.map((item) => {
            const c = brierColor(item.brier_score);
            const finalPct = Math.round(item.final_probability * 100);
            return (
              <motion.div
                key={item.scenario_id}
                initial={{ opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0 }}
                className="card"
              >
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: 12 }}>
                  <div style={{ flex: 1, minWidth: 240 }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap', marginBottom: 6 }}>
                      <strong style={{ fontSize: 15 }}>{item.title}</strong>
                      <span className={`badge ${item.outcome === 1 ? 'badge-costly' : 'badge-cheap'}`}>
                        {item.outcome === 1 ? <CheckCircle2 size={11} /> : <XCircle size={11} />}
                        {item.outcome_label}
                      </span>
                      <span
                        className="badge"
                        style={{
                          background: `${c}1f`,
                          color: c,
                          border: `1px solid ${c}55`,
                        }}
                      >
                        {item.verdict}
                      </span>
                    </div>
                    <div style={{ fontSize: 13, color: 'var(--text-secondary)', marginBottom: 8 }}>
                      {item.question}
                    </div>
                    {item.resolution_notes && (
                      <div className="card-elevated" style={{ padding: '8px 12px', fontSize: 12, color: 'var(--text-secondary)', marginBottom: 8 }}>
                        <strong>Outcome Note:</strong> {item.resolution_notes}
                      </div>
                    )}
                    <div className="mono" style={{ display: 'flex', flexWrap: 'wrap', gap: '6px 16px', fontSize: 11.5, color: 'var(--text-muted)' }}>
                      <span>Final Forecast: <strong style={{ color: 'var(--text-primary)' }}>{finalPct}%</strong></span>
                      <span>Equilibrium: {item.final_equilibrium}/100</span>
                      <span>Base-Rate Brier: {item.base_rate_brier_score.toFixed(3)}</span>
                      <span>
                        Edge vs Coin Flip:{' '}
                        <strong style={{ color: item.skill_vs_coinflip_pct >= 0 ? 'var(--emerald)' : 'var(--rose)' }}>
                          {item.skill_vs_coinflip_pct >= 0 ? '+' : ''}
                          {item.skill_vs_coinflip_pct}%
                        </strong>
                      </span>
                    </div>
                  </div>

                  <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'flex-end', gap: 8 }}>
                    <div style={{ textAlign: 'right' }}>
                      <div style={{ fontSize: 10.5, color: 'var(--text-muted)' }}>BRIER SCORE</div>
                      <div className="mono" style={{ fontSize: 24, fontWeight: 700, color: c }}>
                        {item.brier_score.toFixed(3)}
                      </div>
                    </div>
                    <div style={{ display: 'flex', gap: 6 }}>
                      <button
                        className="btn btn-secondary"
                        style={{ padding: '5px 10px', fontSize: 12 }}
                        onClick={() => onOpenScenario(item.scenario_id)}
                      >
                        Inspect <ArrowUpRight size={13} />
                      </button>
                      <button
                        className="btn btn-ghost"
                        style={{ padding: '5px 9px', fontSize: 12 }}
                        onClick={() => handleReopen(item.scenario_id, item.title)}
                        title="Undo resolution and reopen scenario"
                      >
                        <RotateCcw size={13} /> Reopen
                      </button>
                    </div>
                  </div>
                </div>
              </motion.div>
            );
          })}
        </div>
      )}
    </div>
  );
}
