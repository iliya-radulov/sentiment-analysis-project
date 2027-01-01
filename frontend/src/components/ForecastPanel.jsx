import React, { useState } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { Brain, ShieldAlert, Sparkles, RefreshCw, Compass, History, Share2 } from 'lucide-react';
import ReportExportModal from './ReportExportModal';
import { api } from '../api';

const pct = (p) => `${(p * 100).toFixed(1)}%`;

// "82.3% maths − 5.0 LLM = 77.3%"
function Breakdown({ forecast }) {
  if (forecast.model_probability == null) return 'Maths and LLM parts were not stored for this older run.';
  const adj = forecast.llm_adjustment * 100;
  return `${pct(forecast.model_probability)} maths ${adj < 0 ? '−' : '+'} ${Math.abs(adj).toFixed(1)} LLM = ${pct(forecast.probability)}`;
}

function BaseRateEditor({ scenario, onReload, onNotify }) {
  const [open, setOpen] = useState(false);
  const [value, setValue] = useState(50);
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState(false);
  const current = Math.round(scenario.base_rate * 100);

  const save = async (e) => {
    e.preventDefault();
    setBusy(true);
    try {
      await api.updateBaseRate(scenario.id, { base_rate: Number(value) / 100, reason });
      await onReload();
      setOpen(false);
      onNotify('Base rate changed. Re-run the forecast to use it.');
    } catch (err) {
      onNotify(`Error: ${err.message}`);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="card-elevated" style={{ marginTop: 14 }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
        <strong style={{ fontSize: 12 }}>
          Base rate: <span className="mono">{current}%</span>
        </strong>
        {scenario.status !== 'resolved' && !open && (
          <button
            className="btn btn-ghost"
            style={{ fontSize: 12, padding: '3px 8px' }}
            onClick={() => {
              setValue(current);
              setReason(scenario.base_rate_reason || '');
              setOpen(true);
            }}
          >
            Edit
          </button>
        )}
      </div>
      {!open && (
        <p style={{ margin: '4px 0 0', fontSize: 12, lineHeight: 1.5, color: scenario.base_rate_reason ? 'var(--text-secondary)' : 'var(--amber)' }}>
          {scenario.base_rate_reason || 'No reason recorded: treat this number as a placeholder and set your own.'}
        </p>
      )}
      {open && (
        <form onSubmit={save} style={{ display: 'grid', gap: 8, marginTop: 8 }}>
          <label className="label" htmlFor="base-rate-input">
            How often does this kind of question end in YES? (1–99%)
          </label>
          <input
            id="base-rate-input"
            className="input mono"
            type="number"
            min="1"
            max="99"
            step="1"
            required
            value={value}
            onChange={(e) => setValue(e.target.value)}
          />
          <input
            className="input"
            maxLength={500}
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            aria-label="Reason for the base rate"
            placeholder="Why? (comparable cases, source)"
          />
          <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
            <button type="button" className="btn btn-ghost" onClick={() => setOpen(false)}>
              Cancel
            </button>
            <button type="submit" className="btn btn-primary" disabled={busy}>
              Save
            </button>
          </div>
        </form>
      )}
    </div>
  );
}

export default function ForecastPanel({ detail, onRunForecast, onReload = async () => {}, running, onNotify = () => {} }) {
  const [showExport, setShowExport] = useState(false);
  const allForecasts = detail?.forecasts || [];
  // Rule-based v1 fallbacks are kept in the database but are not forecasts
  const forecasts = allForecasts.filter((f) => f.scored !== false);
  const hiddenCount = allForecasts.length - forecasts.length;
  const latest = forecasts[0];
  const isRuleScenario = detail?.scenario?.generated_by === 'rule-based';
  const currentEq = detail?.game_theory?.equilibrium_position;
  const mathNow = detail?.model_probability;
  const decider = detail?.game_theory?.decider;
  const isStale =
    latest &&
    (latest.model_probability != null && mathNow !== undefined
      ? Math.abs(mathNow - latest.model_probability) > 0.0005
      : currentEq !== undefined && Math.abs(currentEq - latest.equilibrium_position) > 0.05);
  const evidence = detail?.evidence_log || [];
  const probPct = latest ? Math.round(latest.probability * 100) : 50;
  const radius = 52;
  const circumference = Math.PI * radius; // semi-circle arc
  const dashOffset = circumference * (1 - (latest ? latest.probability : 0));

  const probColor =
    probPct >= 62 ? 'var(--emerald)' : probPct <= 38 ? 'var(--rose)' : 'var(--amber)';

  return (
    <div style={{ display: 'grid', gap: 18 }}>
      {/* Probability Gauge + Synthesis */}
      <div className="card">
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 8, marginBottom: 12 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <Compass size={17} color="var(--accent)" />
            <h3 style={{ margin: 0, fontSize: 15 }}>Forecasting Council</h3>
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
            <button
              className="btn btn-primary"
              style={{ padding: '6px 11px', fontSize: 12 }}
              onClick={() => setShowExport(true)}
              disabled={!latest}
              title="Export LinkedIn post or Markdown strategic report"
            >
              <Share2 size={13} />
              LinkedIn Report
            </button>
            <button
              className="btn btn-secondary"
              style={{ padding: '6px 11px', fontSize: 12 }}
              onClick={onRunForecast}
              disabled={running || isRuleScenario}
            >
              <RefreshCw size={13} />
              {running ? 'Running...' : latest ? 'Re-Run' : 'Run Forecast'}
            </button>
          </div>
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: 20, flexWrap: 'wrap' }}>
          <svg width="136" height="82" viewBox="0 0 136 82">
            <path
              d="M 16 70 A 52 52 0 0 1 120 70"
              fill="none"
              stroke="rgba(148,163,184,0.16)"
              strokeWidth="12"
              strokeLinecap="round"
            />
            <motion.path
              d="M 16 70 A 52 52 0 0 1 120 70"
              fill="none"
              stroke={probColor}
              strokeWidth="12"
              strokeLinecap="round"
              strokeDasharray={circumference}
              initial={{ strokeDashoffset: circumference }}
              animate={{ strokeDashoffset: dashOffset }}
              transition={{ type: 'spring', stiffness: 90, damping: 18 }}
            />
            <text
              x="68"
              y="62"
              textAnchor="middle"
              fill="var(--text-primary)"
              fontSize="24"
              fontWeight="700"
              className="mono"
            >
              {latest ? `${probPct}%` : '—'}
            </text>
            <text
              x="68"
              y="78"
              textAnchor="middle"
              fill="var(--text-muted)"
              fontSize="10"
            >
              PROBABILITY
            </text>
          </svg>

          <div style={{ flex: 1, minWidth: 180 }}>
            <div style={{ fontSize: 12, color: 'var(--text-muted)', marginBottom: 4 }}>
              Equilibrium:{' '}
              <span className="mono" style={{ color: 'var(--accent)', fontWeight: 600 }}>
                {latest ? `${latest.equilibrium_position.toFixed(1)} / 100` : '—'}
              </span>{' '}
              · Threshold:{' '}
              <span className="mono" style={{ color: 'var(--text-secondary)' }}>
                {detail?.scenario?.threshold}
              </span>
            </div>
            <p style={{ margin: '6px 0 0', fontSize: 13, lineHeight: 1.55, color: 'var(--text-primary)' }}>
              {latest?.synthesis ||
                (isRuleScenario
                  ? 'No forecast: v1 invented the actors in this scenario with fixed rules after an LLM call failed. Spawn a new scenario from its article.'
                  : 'No LLM forecast yet. Run one to get the strategist and skeptic views.')}
            </p>
            {decider && !isRuleScenario && (
              <div style={{ marginTop: 8, fontSize: 12, lineHeight: 1.5, color: 'var(--accent)' }}>
                <strong>{decider.names.join(' and ')}</strong> can decide this alone (leverage 100%), so the forecast rests on the
                base rate, not on the bargaining result. If that is wrong, lower the leverage.
              </div>
            )}
            {isStale && (
              <div style={{ marginTop: 8, fontSize: 12, color: 'var(--amber)' }}>
                The scenario has changed since this forecast: the maths now gives {pct(mathNow)}. Re-run it.
              </div>
            )}
            {hiddenCount > 0 && (
              <div style={{ marginTop: 8, fontSize: 11, color: 'var(--text-muted)' }}>
                {hiddenCount} rule-based v1 result{hiddenCount === 1 ? '' : 's'} hidden and not scored.
              </div>
            )}
            {latest && (
              <div style={{ marginTop: 8, fontSize: 11, color: 'var(--text-muted)' }} className="mono">
                <span style={{ color: 'var(--text-primary)', fontSize: 12 }}>
                  <Breakdown forecast={latest} />
                </span>
                <br />
                {!isStale &&
                  (decider
                    ? 'maths = 75% base rate + 25% what the decider wants · '
                    : 'maths = 75% bargaining + 25% base rate · ')}
                {latest.provider_used}
              </div>
            )}
          </div>
        </div>

        {detail?.scenario && !isRuleScenario && (
          <BaseRateEditor key={detail.scenario.id} scenario={detail.scenario} onReload={onReload} onNotify={onNotify} />
        )}

        {latest && (
          <div style={{ display: 'grid', gap: 10, marginTop: 16 }}>
            <div className="card-elevated" style={{ borderLeft: '3px solid var(--accent)' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 7, marginBottom: 5 }}>
                <Brain size={14} color="var(--accent)" />
                <strong style={{ fontSize: 12, color: 'var(--accent)', textTransform: 'uppercase' }}>
                  Stakeholder Strategist
                </strong>
              </div>
              <p style={{ margin: 0, fontSize: 12.5, lineHeight: 1.55, color: 'var(--text-secondary)' }}>
                {latest.strategist_view}
              </p>
            </div>

            <div className="card-elevated" style={{ borderLeft: '3px solid var(--amber)' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 7, marginBottom: 5 }}>
                <ShieldAlert size={14} color="var(--amber)" />
                <strong style={{ fontSize: 12, color: 'var(--amber)', textTransform: 'uppercase' }}>
                  Base-Rate Skeptic
                </strong>
              </div>
              <p style={{ margin: 0, fontSize: 12.5, lineHeight: 1.55, color: 'var(--text-secondary)' }}>
                {latest.skeptic_view}
              </p>
            </div>

            {latest.invalidation_triggers?.length > 0 && (
              <div className="card-elevated">
                <div style={{ display: 'flex', alignItems: 'center', gap: 7, marginBottom: 7 }}>
                  <Sparkles size={14} color="var(--accent-indigo)" />
                  <strong style={{ fontSize: 12, color: 'var(--text-primary)' }}>
                    What Would Change This Forecast
                  </strong>
                </div>
                <ul style={{ margin: 0, paddingLeft: 18, fontSize: 12.5, color: 'var(--text-secondary)', display: 'grid', gap: 5 }}>
                  {latest.invalidation_triggers.map((t, idx) => (
                    <li key={idx}>{t}</li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        )}
      </div>

      {/* Forecast Probability History */}
      {forecasts.length > 1 && (
        <div className="card">
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 10 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
              <History size={15} color="var(--accent-indigo)" />
              <h4 style={{ margin: 0, fontSize: 13 }}>Forecast Probability History</h4>
            </div>
            <span style={{ fontSize: 11, color: 'var(--text-muted)' }}>White line = maths only · Oldest → Latest</span>
          </div>
          <div style={{ position: 'relative', display: 'flex', alignItems: 'flex-end', gap: 8, height: 84, paddingBottom: 18 }}>
            {/* 50% Toss-up Reference Line */}
            <div
              style={{
                position: 'absolute',
                left: 0,
                right: 0,
                bottom: 18 + 28,
                borderTop: '1px dashed rgba(148,163,184,0.22)',
                pointerEvents: 'none',
              }}
            />
            {[...forecasts].reverse().map((f, i, arr) => {
              const h = Math.max(10, Math.round(f.probability * 56));
              const isLatest = i === arr.length - 1;
              return (
                <div
                  key={f.id || i}
                  title={`Run #${i + 1}: ${Breakdown({ forecast: f })} (Equilibrium ${f.equilibrium_position})`}
                  style={{ flex: 1, display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 4, position: 'relative' }}
                >
                  <span className="mono" style={{ fontSize: 10, color: isLatest ? 'var(--accent)' : 'var(--text-muted)', fontWeight: isLatest ? 700 : 400 }}>
                    {Math.round(f.probability * 100)}%
                  </span>
                  <motion.div
                    initial={{ height: 0 }}
                    animate={{ height: h }}
                    transition={{ duration: 0.4, delay: i * 0.05 }}
                    style={{
                      width: '100%',
                      maxWidth: 34,
                      borderRadius: 6,
                      background: isLatest
                        ? 'linear-gradient(180deg, var(--accent), var(--accent-indigo))'
                        : 'rgba(148,163,184,0.22)',
                    }}
                  />
                  {f.model_probability != null && (
                    <span
                      style={{
                        position: 'absolute',
                        bottom: Math.round(f.model_probability * 56),
                        width: '100%',
                        maxWidth: 42,
                        height: 2,
                        background: 'var(--text-primary)',
                      }}
                    />
                  )}
                  <span className="mono" style={{ position: 'absolute', bottom: -16, fontSize: 9.5, color: 'var(--text-muted)' }}>
                    {isLatest ? 'Now' : `#${i + 1}`}
                  </span>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* Evidence Audit Log */}
      <div className="card">
        <h4 style={{ margin: '0 0 12px', fontSize: 14 }}>Evidence Audit Log</h4>
        {evidence.length === 0 ? (
          <p style={{ margin: 0, fontSize: 12.5, color: 'var(--text-muted)' }}>
            No article evidence applied yet. Open the De-Spin Reader and apply an article to shift actor states.
          </p>
        ) : (
          <div style={{ display: 'grid', gap: 10 }}>
            {evidence.map((ev) => {
              const badgeCls =
                ev.signal_type === 'costly_action'
                  ? 'badge-costly'
                  : ev.signal_type === 'cheap_talk'
                  ? 'badge-cheap'
                  : 'badge-mixed';
              return (
                <div key={ev.id} className="card-elevated" style={{ padding: 12 }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8, marginBottom: 6 }}>
                    <strong style={{ fontSize: 12.5 }}>{ev.actor_name}</strong>
                    <span className={`badge ${badgeCls}`}>{ev.signal_type.replace('_', ' ')}</span>
                  </div>
                  <p style={{ margin: '0 0 8px', fontSize: 12, color: 'var(--text-secondary)', lineHeight: 1.45 }}>
                    {ev.quote_or_reason}
                  </p>
                  <div className="mono" style={{ display: 'flex', gap: 12, fontSize: 11, color: 'var(--text-muted)' }}>
                    <span>
                      Pos:{' '}
                      <strong style={{ color: ev.position_delta >= 0 ? 'var(--emerald)' : 'var(--rose)' }}>
                        {ev.position_delta >= 0 ? '+' : ''}
                        {ev.position_delta}
                      </strong>
                    </span>
                    <span>
                      Sal: {ev.salience_delta >= 0 ? '+' : ''}
                      {ev.salience_delta}
                    </span>
                    <span>
                      Cred: {ev.credibility_delta >= 0 ? '+' : ''}
                      {ev.credibility_delta}
                    </span>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>
      <AnimatePresence>
        {showExport && detail?.scenario && (
          <ReportExportModal
            mode="scenario"
            scenarioId={detail.scenario.id}
            title={`LinkedIn Post & Report — ${detail.scenario.title}`}
            onClose={() => setShowExport(false)}
            onNotify={onNotify}
          />
        )}
      </AnimatePresence>
    </div>
  );
}
