import React, { useEffect, useState } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { Play, Pause, RotateCcw, Plus, Users, Swords, AlertTriangle, X, Trash2, CheckCircle2, XCircle, Trophy } from 'lucide-react';
import { api } from '../api';
import ForecastPanel from './ForecastPanel';

// "0 — No sanctions" -> "No sanctions"
const axisText = (label) => (label || '').replace(/^\s*(0|100)\s*[—–:-]\s*/, '');

const ACTOR_COLORS = ['#38bdf8', '#818cf8', '#34d399', '#fbbf24', '#fb7185', '#c084fc'];

function AxisEnds({ scenario }) {
  return (
    <div style={{ display: 'flex', justifyContent: 'space-between', gap: 8, fontSize: 10, lineHeight: 1.3, color: 'var(--text-muted)', marginTop: 3 }}>
      <span>0 = {axisText(scenario.axis_low_label)}</span>
      <span style={{ textAlign: 'right' }}>100 = {axisText(scenario.axis_high_label)}</span>
    </div>
  );
}

export default function ArenaView({
  scenarios,
  detail,
  onSelectScenario,
  onReloadDetail,
  onScenarioCreated,
  onScenarioDeleted,
  onRefreshAll = async () => {},
  onNotify,
}) {
  const [roundIdx, setRoundIdx] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [runningForecast, setRunningForecast] = useState(false);
  const [showNewModal, setShowNewModal] = useState(false);
  const [showAddActor, setShowAddActor] = useState(false);
  const [showResolveBar, setShowResolveBar] = useState(false);
  const [resolveNotes, setResolveNotes] = useState('');
  const [resolvingBusy, setResolvingBusy] = useState(false);
  const [draftValues, setDraftValues] = useState({});

  // New Actor form
  const [actorName, setActorName] = useState('');
  const [actorRole, setActorRole] = useState('');
  const [actorPos, setActorPos] = useState(50);
  const [actorLev, setActorLev] = useState(0.65);
  const [actorSal, setActorSal] = useState(0.7);
  const [actorCred, setActorCred] = useState(0.7);

  // New Scenario form
  const [newTitle, setNewTitle] = useState('');
  const [newQuestion, setNewQuestion] = useState('');
  const [newLow, setNewLow] = useState('0 — De-escalation / Rollback');
  const [newHigh, setNewHigh] = useState('100 — Strict Enforcement / Escalation');
  const [newThreshold, setNewThreshold] = useState(60);

  const rounds = detail?.game_theory?.rounds || [];
  const maxRound = Math.max(0, rounds.length - 1);

  // Default to final equilibrium round when scenario changes
  useEffect(() => {
    setRoundIdx(maxRound);
    setPlaying(false);
    setDraftValues({});
    setShowResolveBar(false);
    setResolveNotes('');
  }, [detail?.scenario?.id, maxRound]);

  // Round-by-round replay timer
  useEffect(() => {
    if (!playing) return;
    const timer = setInterval(() => {
      setRoundIdx((prev) => {
        if (prev >= maxRound) {
          setPlaying(false);
          return maxRound;
        }
        return prev + 1;
      });
    }, 650);
    return () => clearInterval(timer);
  }, [playing, maxRound]);

  const handleReplay = () => {
    if (playing) {
      setPlaying(false);
      return;
    }
    setRoundIdx(0);
    setPlaying(true);
  };

  const handleActorSliderCommit = async (actorId, field, value) => {
    try {
      await api.updateActor(actorId, { [field]: Number(value) });
      await onReloadDetail(detail.scenario.id);
      setDraftValues((prev) => {
        const next = { ...prev };
        delete next[`${actorId}:${field}`];
        return next;
      });
    } catch (err) {
      onNotify(`Error: ${err.message}`);
    }
  };

  const handleAddActorSubmit = async (e) => {
    e.preventDefault();
    if (!actorName.trim() || !detail) return;
    try {
      await api.addActor(detail.scenario.id, {
        name: actorName.trim(),
        role: actorRole.trim() || 'Stakeholder',
        position: Number(actorPos),
        leverage: Number(actorLev),
        salience: Number(actorSal),
        credibility: Number(actorCred),
      });
      setActorName('');
      setActorRole('');
      setActorPos(50);
      setShowAddActor(false);
      onNotify(`Added stakeholder "${actorName.trim()}" to scenario.`);
      await onReloadDetail(detail.scenario.id);
    } catch (err) {
      onNotify(`Error: ${err.message}`);
    }
  };

  const handleDeleteActor = async (actor) => {
    try {
      await api.deleteActor(actor.id);
      onNotify(`Removed "${actor.name}".`);
      await onReloadDetail(detail.scenario.id);
    } catch (err) {
      onNotify(`Error: ${err.message}`);
    }
  };

  const handleDeleteScenario = async () => {
    if (!detail) return;
    try {
      await api.deleteScenario(detail.scenario.id);
      onNotify(`Deleted scenario "${detail.scenario.title}".`);
      await onScenarioDeleted();
    } catch (err) {
      onNotify(`Error: ${err.message}`);
    }
  };

  const handleResolveOutcome = async (outcome) => {
    if (!detail) return;
    setResolvingBusy(true);
    try {
      const updated = await api.resolveScenario(detail.scenario.id, {
        outcome,
        notes: resolveNotes,
      });
      setShowResolveBar(false);
      setResolveNotes('');
      const bs = updated.brier_resolution?.brier_score?.toFixed(3);
      onNotify(
        `Scenario resolved (${outcome.toUpperCase()}) → ${bs ? `Brier Score: ${bs}` : 'not scored: it had no LLM forecast'}`
      );
      await onReloadDetail(detail.scenario.id);
      await onRefreshAll();
    } catch (err) {
      onNotify(`Error: ${err.message}`);
    } finally {
      setResolvingBusy(false);
    }
  };

  const handleReopenScenario = async () => {
    if (!detail) return;
    setResolvingBusy(true);
    try {
      await api.reopenScenario(detail.scenario.id);
      onNotify('Scenario reopened back to active forecasting.');
      await onReloadDetail(detail.scenario.id);
      await onRefreshAll();
    } catch (err) {
      onNotify(`Error: ${err.message}`);
    } finally {
      setResolvingBusy(false);
    }
  };

  const handleRunForecast = async () => {
    if (!detail) return;
    setRunningForecast(true);
    try {
      await api.runForecast(detail.scenario.id);
      await onReloadDetail(detail.scenario.id);
      onNotify('Forecast council updated from latest equilibrium.');
    } catch (err) {
      onNotify(`Error: ${err.message}`);
    } finally {
      setRunningForecast(false);
    }
  };

  const handleCreateScenario = async (e) => {
    e.preventDefault();
    try {
      const created = await api.createScenario({
        title: newTitle,
        question: newQuestion,
        axis_low_label: newLow,
        axis_high_label: newHigh,
        threshold: Number(newThreshold),
        base_rate: 0.5,
        actors: [
          { name: 'Proponent Bloc', role: 'Primary driver for high-axis outcome', position: 76, leverage: 0.8, salience: 0.85, credibility: 0.75 },
          { name: 'Opposition Bloc', role: 'Primary resistance coalition', position: 26, leverage: 0.75, salience: 0.8, credibility: 0.75 },
          { name: 'Swing Brokers', role: 'Undecided institutional swing voters', position: 50, leverage: 0.6, salience: 0.6, credibility: 0.8 },
        ],
      });
      setShowNewModal(false);
      setNewTitle('');
      setNewQuestion('');
      onNotify('New scenario created with starter actors.');
      await onScenarioCreated(created.scenario.id);
    } catch (err) {
      onNotify(`Error: ${err.message}`);
    }
  };

  if (!detail) {
    return <div className="card">Loading scenario arena...</div>;
  }

  const { scenario, actors, game_theory: gt } = detail;
  const currentRound = rounds[roundIdx] || {
    round: 0,
    positions: {},
    weighted_median: 50,
    weighted_mean: 50,
    round_equilibrium: 50,
  };
  const liveEq = currentRound.round_equilibrium ?? currentRound.weighted_median;
  const twoP = gt?.two_player_game;

  return (
    <div style={{ display: 'grid', gap: 20 }}>
      {/* Scenario Selector Header */}
      <div className="card" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 14 }}>
        <div style={{ flex: 1, minWidth: 260 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 6 }}>
            <select
              className="select"
              style={{ maxWidth: 380, fontWeight: 600 }}
              value={scenario.id}
              onChange={(e) => onSelectScenario(Number(e.target.value))}
            >
              {scenarios.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.status === 'resolved' ? '[RESOLVED] ' : ''}
                  {s.title}
                </option>
              ))}
            </select>
            <button className="btn btn-secondary" onClick={() => setShowNewModal(true)}>
              <Plus size={14} /> New Scenario
            </button>
            {scenario.status !== 'resolved' && (
              <button
                className="btn btn-secondary"
                style={{ borderColor: 'rgba(52, 211, 153, 0.45)', color: 'var(--emerald)' }}
                onClick={() => setShowResolveBar((v) => !v)}
              >
                <CheckCircle2 size={14} /> Resolve Outcome
              </button>
            )}
            {scenarios.length > 1 && (
              <button
                className="btn btn-ghost"
                onClick={handleDeleteScenario}
                title="Delete current scenario"
              >
                <Trash2 size={14} />
              </button>
            )}
          </div>
          <p style={{ margin: 0, fontSize: 13.5, color: 'var(--text-secondary)' }}>
            {scenario.question}
          </p>
        </div>

        <div style={{ display: 'flex', gap: 16 }}>
          <div style={{ textAlign: 'right' }}>
            <div style={{ fontSize: 11, color: 'var(--text-muted)' }}>EQUILIBRIUM</div>
            <div className="mono" style={{ fontSize: 22, fontWeight: 700, color: 'var(--accent)' }}>
              {gt.equilibrium_position.toFixed(1)}
            </div>
          </div>
          <div style={{ textAlign: 'right' }}>
            <div style={{ fontSize: 11, color: 'var(--text-muted)' }}>STABILITY</div>
            <div className="mono" style={{ fontSize: 22, fontWeight: 700, color: 'var(--emerald)' }}>
              {Math.round(gt.stability_score * 100)}%
            </div>
          </div>
        </div>
      </div>

      {/* Inline Outcome Resolution Drawer OR Resolved Brier Banner */}
      <AnimatePresence>
        {showResolveBar && scenario.status !== 'resolved' && (
          <motion.div
            initial={{ opacity: 0, height: 0 }}
            animate={{ opacity: 1, height: 'auto' }}
            exit={{ opacity: 0, height: 0 }}
            style={{ overflow: 'hidden' }}
          >
            <div
              className="card"
              style={{
                borderColor: 'rgba(52, 211, 153, 0.45)',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                flexWrap: 'wrap',
                gap: 12,
              }}
            >
              <div style={{ flex: 1, minWidth: 240 }}>
                <div style={{ fontSize: 13.5, fontWeight: 700, marginBottom: 4 }}>
                  Resolve Scenario & Calculate Brier Score
                </div>
                <input
                  className="input"
                  value={resolveNotes}
                  onChange={(e) => setResolveNotes(e.target.value)}
                  placeholder="Optional outcome note (what actually happened / source link)..."
                />
              </div>
              <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                <button
                  className="btn btn-secondary"
                  style={{ borderColor: 'rgba(52, 211, 153, 0.5)', color: 'var(--emerald)' }}
                  disabled={resolvingBusy}
                  onClick={() => handleResolveOutcome('yes')}
                >
                  <CheckCircle2 size={14} /> Happened (YES)
                </button>
                <button
                  className="btn btn-secondary"
                  style={{ borderColor: 'rgba(251, 113, 133, 0.5)', color: 'var(--rose)' }}
                  disabled={resolvingBusy}
                  onClick={() => handleResolveOutcome('no')}
                >
                  <XCircle size={14} /> Did Not Happen (NO)
                </button>
                <button className="btn btn-ghost" onClick={() => setShowResolveBar(false)}>
                  Cancel
                </button>
              </div>
            </div>
          </motion.div>
        )}
      </AnimatePresence>

      {detail.brier_resolution && (
        <div
          className="card"
          style={{
            borderColor: 'rgba(52, 211, 153, 0.4)',
            background: 'linear-gradient(135deg, rgba(52, 211, 153, 0.08), rgba(56, 189, 248, 0.05))',
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            flexWrap: 'wrap',
            gap: 14,
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: 12, flexWrap: 'wrap' }}>
            <Trophy size={20} color="var(--emerald)" />
            <div>
              <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                <span className={`badge ${detail.brier_resolution.outcome === 1 ? 'badge-costly' : 'badge-cheap'}`}>
                  Resolved: {detail.brier_resolution.outcome_label}
                </span>
                <span className="badge badge-neutral mono">
                  Brier Score: {detail.brier_resolution.brier_score.toFixed(3)} ({detail.brier_resolution.verdict})
                </span>
                <span className="badge badge-neutral mono">
                  Edge vs 50/50: {detail.brier_resolution.skill_vs_coinflip_pct >= 0 ? '+' : ''}
                  {detail.brier_resolution.skill_vs_coinflip_pct}%
                </span>
              </div>
              {detail.brier_resolution.resolution_notes && (
                <div style={{ fontSize: 12, color: 'var(--text-secondary)', marginTop: 5 }}>
                  {detail.brier_resolution.resolution_notes}
                </div>
              )}
            </div>
          </div>
          <button
            className="btn btn-secondary"
            style={{ padding: '6px 11px', fontSize: 12 }}
            disabled={resolvingBusy}
            onClick={handleReopenScenario}
          >
            <RotateCcw size={13} /> Reopen Scenario
          </button>
        </div>
      )}

      {scenario.status === 'resolved' && !detail.brier_resolution && (
        <div
          className="card"
          style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 14 }}
        >
          <span style={{ fontSize: 13, color: 'var(--text-secondary)' }}>
            Resolved: {scenario.resolved_outcome >= 0.5 ? 'YES (Happened)' : 'NO (Did Not Happen)'}. Not scored,
            because no LLM forecast was made before the outcome.
          </span>
          <button
            className="btn btn-secondary"
            style={{ padding: '6px 11px', fontSize: 12 }}
            disabled={resolvingBusy}
            onClick={handleReopenScenario}
          >
            <RotateCcw size={13} /> Reopen Scenario
          </button>
        </div>
      )}

      {/* Main Split: Left = Spatial Bargaining + Actors + 2x2 Matrix, Right = Forecast Council */}
      <div className="arena-grid">
        <div style={{ display: 'grid', gap: 20 }}>
          {/* Interactive Spatial Bargaining Stage */}
          <div className="card">
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10, marginBottom: 14 }}>
              <div>
                <h3 style={{ margin: 0, fontSize: 15 }}>Spatial Bargaining Simulation</h3>
                <p style={{ margin: '3px 0 0', fontSize: 12, color: 'var(--text-muted)' }}>
                  Watch stakeholders shift positions across iterative coalition rounds (bubble size = leverage).
                </p>
              </div>
              <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                <button className="btn btn-primary" style={{ padding: '6px 12px', fontSize: 12 }} onClick={handleReplay}>
                  {playing ? <Pause size={13} /> : <Play size={13} />}
                  {playing ? 'Pause' : 'Play Rounds'}
                </button>
                <button
                  className="btn btn-secondary"
                  style={{ padding: '6px 10px', fontSize: 12 }}
                  onClick={() => {
                    setPlaying(false);
                    setRoundIdx(0);
                  }}
                  title="Reset to Round 0"
                >
                  <RotateCcw size={13} />
                </button>
              </div>
            </div>

            {/* Animated Spatial Policy Arena with Legend & Swimlanes */}
            <div
              style={{
                background: 'var(--bg-input)',
                border: '1px solid var(--border)',
                borderRadius: 14,
                padding: '16px 18px 14px',
              }}
            >
              {/* Self-Explanatory Visual Legend */}
              <div
                style={{
                  display: 'flex',
                  flexWrap: 'wrap',
                  gap: '8px 16px',
                  padding: '8px 12px',
                  marginBottom: 12,
                  borderRadius: 10,
                  background: 'rgba(148, 163, 184, 0.06)',
                  border: '1px solid var(--border)',
                  fontSize: 11,
                  color: 'var(--text-secondary)',
                }}
              >
                <span>
                  <strong style={{ color: 'var(--text-primary)' }}>● Number</strong> = Wanted Outcome (0–100)
                </span>
                <span>
                  <strong style={{ color: 'var(--text-primary)' }}>◯ Circle Size</strong> = Power (Leverage)
                </span>
                <span>
                  <strong style={{ color: 'var(--text-primary)' }}>✦ Glow</strong> = Intensity (Salience)
                </span>
                <span>
                  <strong style={{ color: 'var(--text-muted)' }}>○→● Trail</strong> = Shift from Round 0
                </span>
                <span>
                  <strong style={{ color: 'var(--accent)' }}>┃ Blue Line</strong> = Bargaining Equilibrium
                </span>
                <span>
                  <strong style={{ color: 'var(--amber)' }}>┆ Gold Line</strong> = &ldquo;Yes&rdquo; Tipping Threshold
                </span>
              </div>

              <div
                style={{
                  display: 'grid',
                  gridTemplateColumns: '1fr auto 1fr',
                  alignItems: 'center',
                  fontSize: 11.5,
                  color: 'var(--text-secondary)',
                  marginBottom: 10,
                  gap: 8,
                }}
              >
                <span>← {scenario.axis_low_label}</span>
                <span className="mono" style={{ color: 'var(--accent)', fontWeight: 600, textAlign: 'center' }}>
                  Round {currentRound.round} / {maxRound} · Equilibrium: {Number(liveEq).toFixed(1)}
                </span>
                <span style={{ textAlign: 'right' }}>{scenario.axis_high_label} →</span>
              </div>

              <div
                style={{
                  position: 'relative',
                  height: Math.max(190, 58 + actors.length * 48),
                  width: '100%',
                }}
              >
                {/* Shaded Left ("Leans NO") vs Right ("Leans YES") Outcome Zones */}
                <div
                  style={{
                    position: 'absolute',
                    left: 0,
                    width: `${scenario.threshold}%`,
                    top: 0,
                    bottom: 24,
                    background: 'rgba(251, 113, 133, 0.035)',
                    borderRadius: '8px 0 0 8px',
                  }}
                >
                  <span
                    style={{
                      position: 'absolute',
                      bottom: 6,
                      left: 8,
                      fontSize: 10,
                      color: 'rgba(251, 113, 133, 0.7)',
                      fontWeight: 600,
                    }}
                  >
                    Below Threshold (Leans NO)
                  </span>
                </div>
                <div
                  style={{
                    position: 'absolute',
                    left: `${scenario.threshold}%`,
                    right: 0,
                    top: 0,
                    bottom: 24,
                    background: 'rgba(52, 211, 153, 0.04)',
                    borderRadius: '0 8px 8px 0',
                  }}
                >
                  <span
                    style={{
                      position: 'absolute',
                      bottom: 6,
                      right: 8,
                      fontSize: 10,
                      color: 'rgba(52, 211, 153, 0.75)',
                      fontWeight: 600,
                    }}
                  >
                    Above Threshold (Leans YES)
                  </span>
                </div>

                {/* Gridlines */}
                {[0, 25, 50, 75, 100].map((tick) => (
                  <div
                    key={tick}
                    style={{
                      position: 'absolute',
                      left: `${tick}%`,
                      top: 0,
                      bottom: 24,
                      width: 1,
                      background: 'rgba(148, 163, 184, 0.1)',
                    }}
                  >
                    <span
                      className="mono"
                      style={{
                        position: 'absolute',
                        bottom: -20,
                        transform: 'translateX(-50%)',
                        fontSize: 10,
                        color: 'var(--text-muted)',
                      }}
                    >
                      {tick}
                    </span>
                  </div>
                ))}

                {/* Threshold Dashed Line */}
                <div
                  style={{
                    position: 'absolute',
                    left: `${scenario.threshold}%`,
                    top: 0,
                    bottom: 24,
                    borderLeft: '2px dashed rgba(251, 191, 36, 0.7)',
                    zIndex: 2,
                  }}
                >
                  <span
                    className="mono"
                    style={{
                      position: 'absolute',
                      top: 2,
                      left: 6,
                      fontSize: 10,
                      fontWeight: 700,
                      color: 'var(--amber)',
                      background: 'rgba(9, 13, 22, 0.88)',
                      padding: '1px 6px',
                      borderRadius: 5,
                      whiteSpace: 'nowrap',
                    }}
                  >
                    Threshold: {scenario.threshold}
                  </span>
                </div>

                {/* Animated Equilibrium Line + Explicit Label */}
                <motion.div
                  animate={{ left: `${liveEq}%` }}
                  transition={{ type: 'spring', stiffness: 180, damping: 24 }}
                  style={{
                    position: 'absolute',
                    top: 22,
                    bottom: 24,
                    width: 2.5,
                    marginLeft: -1.25,
                    background: 'var(--accent)',
                    boxShadow: '0 0 12px rgba(56, 189, 248, 0.75)',
                    zIndex: 3,
                  }}
                >
                  <span
                    className="mono"
                    style={{
                      position: 'absolute',
                      top: 0,
                      transform: 'translateX(-50%)',
                      fontSize: 10,
                      fontWeight: 700,
                      color: 'var(--accent)',
                      background: 'rgba(9, 13, 22, 0.92)',
                      border: '1px solid rgba(56, 189, 248, 0.4)',
                      padding: '1px 6px',
                      borderRadius: 5,
                      whiteSpace: 'nowrap',
                    }}
                  >
                    Equilibrium: {Number(liveEq).toFixed(1)}
                  </span>
                </motion.div>

                {/* Dedicated Swimlane Row per Stakeholder + Round-0 Movement Trail */}
                {actors.map((ac, idx) => {
                  const startPos = rounds[0]?.positions?.[ac.name] ?? ac.position;
                  const pos = currentRound.positions?.[ac.name] ?? ac.position;
                  const color = ACTOR_COLORS[idx % ACTOR_COLORS.length];
                  const size = 24 + ac.leverage * 22;
                  const laneTop = 52 + idx * 46;
                  const trailLeft = Math.min(startPos, pos);
                  const trailWidth = Math.abs(pos - startPos);
                  return (
                    <React.Fragment key={ac.id}>
                      {/* Subtle Horizontal Swimlane Guide */}
                      <div
                        style={{
                          position: 'absolute',
                          left: 0,
                          right: 0,
                          top: laneTop,
                          height: 1,
                          background: 'rgba(148, 163, 184, 0.07)',
                        }}
                      />

                      {/* Ghost Starting Dot & Movement Trail from Round 0 */}
                      {trailWidth > 0.6 && (
                        <>
                          <div
                            title={`${ac.name} Round 0 start: ${Math.round(startPos)}`}
                            style={{
                              position: 'absolute',
                              left: `${startPos}%`,
                              top: laneTop,
                              width: 9,
                              height: 9,
                              borderRadius: '999px',
                              border: `1.5px dashed ${color}`,
                              transform: 'translate(-50%, -50%)',
                              opacity: 0.6,
                            }}
                          />
                          <div
                            style={{
                              position: 'absolute',
                              left: `${trailLeft}%`,
                              width: `${trailWidth}%`,
                              top: laneTop,
                              borderTop: `2px dashed ${color}66`,
                            }}
                          />
                        </>
                      )}

                      {/* Animated Stakeholder Bubble (zero-width anchor so circle center sits at exact pos%) */}
                      <motion.div
                        animate={{ left: `${pos}%` }}
                        transition={{ type: 'spring', stiffness: 150, damping: 20 }}
                        style={{
                          position: 'absolute',
                          top: laneTop,
                          width: 0,
                          height: 0,
                          zIndex: 4,
                        }}
                        title={`${ac.name}: Wanted outcome ${pos} | Power (Leverage) ${Math.round(ac.leverage * 100)}% | Intensity (Salience) ${Math.round(ac.salience * 100)}% | Credibility ${Math.round(ac.credibility * 100)}%`}
                      >
                        <div
                          className="mono"
                          style={{
                            position: 'absolute',
                            left: -size / 2,
                            top: -size / 2,
                            width: size,
                            height: size,
                            borderRadius: '999px',
                            background: `${color}30`,
                            border: `2px solid ${color}`,
                            boxShadow: `0 0 ${Math.round(ac.salience * 18)}px ${color}66`,
                            display: 'grid',
                            placeItems: 'center',
                            fontSize: 10.5,
                            fontWeight: 700,
                            color: '#fff',
                          }}
                        >
                          {Math.round(pos)}
                        </div>
                        <span
                          style={{
                            position: 'absolute',
                            top: 0,
                            transform: 'translateY(-50%)',
                            ...(pos > 76
                              ? { right: size / 2 + 8 }
                              : { left: size / 2 + 8 }),
                            fontSize: 11,
                            color: 'var(--text-primary)',
                            background: 'rgba(9, 13, 22, 0.9)',
                            border: '1px solid rgba(148,163,184,0.18)',
                            padding: '2px 7px',
                            borderRadius: 6,
                            whiteSpace: 'nowrap',
                          }}
                        >
                          {ac.name}{' '}
                          <span className="mono" style={{ fontSize: 9.5, color: 'var(--text-muted)' }}>
                            (Pwr {Math.round(ac.leverage * 100)}%)
                          </span>
                        </span>
                      </motion.div>
                    </React.Fragment>
                  );
                })}
              </div>

              {/* Round Scrubber */}
              <div style={{ display: 'flex', alignItems: 'center', gap: 12, marginTop: 14 }}>
                <span className="mono" style={{ fontSize: 11, color: 'var(--text-muted)' }}>R0</span>
                <input
                  type="range"
                  min={0}
                  max={maxRound}
                  value={roundIdx}
                  onChange={(e) => {
                    setPlaying(false);
                    setRoundIdx(Number(e.target.value));
                  }}
                />
                <span className="mono" style={{ fontSize: 11, color: 'var(--text-muted)' }}>R{maxRound}</span>
              </div>
            </div>
          </div>

          {/* 2-Actor Strategic Matrix (Nash Equilibrium) */}
          {twoP && (
            <div className="card">
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 8, marginBottom: 12 }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                  <Swords size={16} color="var(--accent-indigo)" />
                  <h3 style={{ margin: 0, fontSize: 15 }}>Top-Rival 2×2 Strategic Matrix (Nash Equilibrium)</h3>
                </div>
                <span className="badge badge-neutral">
                  {twoP.player_1.name} vs {twoP.player_2.name}
                </span>
              </div>

              {twoP.cheap_talk_alert && (
                <div
                  className="card-elevated"
                  style={{
                    borderColor: 'rgba(251, 113, 133, 0.45)',
                    background: 'rgba(251, 113, 133, 0.08)',
                    display: 'flex',
                    alignItems: 'center',
                    gap: 10,
                    marginBottom: 12,
                    fontSize: 12.5,
                    color: 'var(--rose)',
                  }}
                >
                  <AlertTriangle size={16} />
                  {twoP.cheap_talk_alert}
                </div>
              )}

              <p style={{ margin: '0 0 12px', fontSize: 12, color: 'var(--text-muted)', lineHeight: 1.45 }}>
                Compares payoff scores if the two top opposing players choose <strong>Compromise</strong> vs.{' '}
                <strong>Hardline</strong> (higher score = better outcome for that player). A green{' '}
                <strong style={{ color: 'var(--emerald)' }}>PURE NASH</strong> box marks a stable outcome where neither rival gains by switching tactics alone.
              </p>

              <table className="matrix-table">
                <thead>
                  <tr>
                    <th style={{ fontSize: 11, color: 'var(--text-muted)', textAlign: 'left' }}>
                      <span style={{ color: 'var(--accent)' }}>{twoP.player_1.name} ↓</span>
                      {' \\ '}
                      <span style={{ color: 'var(--accent-indigo)' }}>{twoP.player_2.name} →</span>
                    </th>
                    {twoP.actions.map((act) => (
                      <th key={act} style={{ fontSize: 12, color: 'var(--accent-indigo)' }}>
                        {twoP.player_2.name}: {act}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {twoP.matrix.map((row, i) => (
                    <tr key={i}>
                      <td style={{ fontSize: 12, fontWeight: 600, color: 'var(--accent)' }}>
                        {twoP.player_1.name}: {twoP.actions[i]}
                      </td>
                      {row.map((cell, j) => {
                        const isNash = twoP.pure_equilibria.some(
                          (eq) => eq.p1_action === twoP.actions[i] && eq.p2_action === twoP.actions[j]
                        );
                        return (
                          <td key={j} className={`matrix-cell ${isNash ? 'nash' : ''}`}>
                            <div style={{ display: 'grid', gap: 4, fontSize: 12, textAlign: 'left' }}>
                              <div style={{ display: 'flex', justifyContent: 'space-between', gap: 8 }}>
                                <span style={{ color: 'var(--text-secondary)' }}>{twoP.player_1.name}:</span>
                                <strong className="mono" style={{ color: 'var(--accent)' }}>
                                  {cell.p1 >= 0 ? `+${cell.p1}` : cell.p1}
                                </strong>
                              </div>
                              <div style={{ display: 'flex', justifyContent: 'space-between', gap: 8 }}>
                                <span style={{ color: 'var(--text-secondary)' }}>{twoP.player_2.name}:</span>
                                <strong className="mono" style={{ color: 'var(--accent-indigo)' }}>
                                  {cell.p2 >= 0 ? `+${cell.p2}` : cell.p2}
                                </strong>
                              </div>
                            </div>
                            {isNash && (
                              <div style={{ fontSize: 10, color: 'var(--emerald)', fontWeight: 700, marginTop: 6, textAlign: 'center' }}>
                                ★ PURE NASH EQUILIBRIUM
                              </div>
                            )}
                          </td>
                        );
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>

              <div style={{ marginTop: 10, fontSize: 12.5, color: 'var(--text-secondary)' }}>
                <strong>Regime:</strong> {twoP.regime_summary}
                {twoP.mixed_equilibrium && (
                  <span className="mono" style={{ display: 'block', marginTop: 4, fontSize: 11.5, color: 'var(--accent)' }}>
                    Mixed Equilibrium → {twoP.player_1.name} Hardline:{' '}
                    {Math.round(twoP.mixed_equilibrium.p1_hardline_prob * 100)}% · {twoP.player_2.name} Hardline:{' '}
                    {Math.round(twoP.mixed_equilibrium.p2_hardline_prob * 100)}%
                  </span>
                )}
              </div>
            </div>
          )}

          {/* Stakeholder Interactive Parameter Controls */}
          <div className="card">
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 10, marginBottom: 14 }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                <Users size={16} color="var(--accent)" />
                <h3 style={{ margin: 0, fontSize: 15 }}>Stakeholder State Table (Live What-If Sliders)</h3>
              </div>
              <button
                className="btn btn-secondary"
                style={{ padding: '6px 11px', fontSize: 12 }}
                onClick={() => setShowAddActor((v) => !v)}
              >
                <Plus size={13} /> Add Stakeholder
              </button>
            </div>

            <p style={{ margin: '0 0 14px', fontSize: 12, lineHeight: 1.5, color: 'var(--text-muted)' }}>
              <strong>Wanted outcome</strong> is the result a player wants, not how tough it is. To make a player
              tougher, move it towards the end it wants and raise Salience.
            </p>

            <AnimatePresence>
              {showAddActor && (
                <motion.form
                  initial={{ opacity: 0, height: 0 }}
                  animate={{ opacity: 1, height: 'auto' }}
                  exit={{ opacity: 0, height: 0 }}
                  onSubmit={handleAddActorSubmit}
                  className="card-elevated"
                  style={{ overflow: 'hidden', marginBottom: 14, display: 'grid', gap: 10, borderColor: 'rgba(56,189,248,0.35)' }}
                >
                  <div className="grid-2">
                    <div>
                      <label className="label">Stakeholder Name</label>
                      <input
                        className="input"
                        value={actorName}
                        onChange={(e) => setActorName(e.target.value)}
                        placeholder="e.g. China Ministry of Commerce"
                        required
                      />
                    </div>
                    <div>
                      <label className="label">Role</label>
                      <input
                        className="input"
                        value={actorRole}
                        onChange={(e) => setActorRole(e.target.value)}
                        placeholder="e.g. Export controls & raw materials leverage"
                      />
                    </div>
                  </div>
                  <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, minmax(0, 1fr))', gap: 10 }}>
                    <div>
                      <label className="label">Wanted outcome: <span className="mono">{actorPos}</span></label>
                      <input type="range" min="0" max="100" value={actorPos} onChange={(e) => setActorPos(Number(e.target.value))} />
                      <AxisEnds scenario={scenario} />
                    </div>
                    <div>
                      <label className="label">Leverage: <span className="mono">{Math.round(actorLev * 100)}%</span></label>
                      <input type="range" min="0.05" max="1" step="0.05" value={actorLev} onChange={(e) => setActorLev(Number(e.target.value))} />
                    </div>
                    <div>
                      <label className="label">Salience: <span className="mono">{Math.round(actorSal * 100)}%</span></label>
                      <input type="range" min="0.05" max="1" step="0.05" value={actorSal} onChange={(e) => setActorSal(Number(e.target.value))} />
                    </div>
                    <div>
                      <label className="label">Credibility: <span className="mono">{Math.round(actorCred * 100)}%</span></label>
                      <input type="range" min="0.05" max="1" step="0.05" value={actorCred} onChange={(e) => setActorCred(Number(e.target.value))} />
                    </div>
                  </div>
                  <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
                    <button type="button" className="btn btn-ghost" onClick={() => setShowAddActor(false)}>
                      Cancel
                    </button>
                    <button type="submit" className="btn btn-primary">
                      Add to Simulation
                    </button>
                  </div>
                </motion.form>
              )}
            </AnimatePresence>

            <div style={{ display: 'grid', gap: 12 }}>
              {actors.map((ac, idx) => (
                <div key={ac.id} className="card-elevated">
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 6, gap: 8 }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                      <span
                        style={{
                          width: 10,
                          height: 10,
                          borderRadius: '999px',
                          background: ACTOR_COLORS[idx % ACTOR_COLORS.length],
                        }}
                      />
                      <strong style={{ fontSize: 13.5 }}>{ac.name}</strong>
                      <span style={{ fontSize: 12, color: 'var(--text-muted)' }}>{ac.role}</span>
                    </div>
                    <button
                      className="btn btn-ghost"
                      style={{ padding: '4px 6px' }}
                      onClick={() => handleDeleteActor(ac)}
                      title="Remove stakeholder"
                    >
                      <Trash2 size={13} />
                    </button>
                  </div>
                  {ac.notes && (
                    <div style={{ fontSize: 11.5, color: 'var(--text-secondary)', marginBottom: 8 }}>
                      {ac.notes}
                    </div>
                  )}
                  <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, minmax(0, 1fr))', gap: 12, marginTop: 6 }}>
                    {[
                      { key: 'position', label: 'Wanted outcome', min: 0, max: 100, step: 1, fmt: (v) => `${Math.round(v)}` },
                      { key: 'leverage', label: 'Leverage', min: 0.05, max: 1, step: 0.05, fmt: (v) => `${Math.round(v * 100)}%` },
                      { key: 'salience', label: 'Salience', min: 0.05, max: 1, step: 0.05, fmt: (v) => `${Math.round(v * 100)}%` },
                      { key: 'credibility', label: 'Credibility', min: 0.05, max: 1, step: 0.05, fmt: (v) => `${Math.round(v * 100)}%` },
                    ].map((ctrl) => {
                      const draftKey = `${ac.id}:${ctrl.key}`;
                      const val = draftValues[draftKey] ?? ac[ctrl.key];
                      return (
                        <div key={ctrl.key} style={ctrl.key === 'position' ? { gridColumn: '1 / -1' } : undefined}>
                          <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 11, color: 'var(--text-secondary)', marginBottom: 3 }}>
                            <span>{ctrl.label}</span>
                            <span className="mono">{ctrl.fmt(val)}</span>
                          </div>
                          <input
                            type="range"
                            min={ctrl.min}
                            max={ctrl.max}
                            step={ctrl.step}
                            value={val}
                            onChange={(e) =>
                              setDraftValues((prev) => ({ ...prev, [draftKey]: Number(e.target.value) }))
                            }
                            onMouseUp={(e) => handleActorSliderCommit(ac.id, ctrl.key, e.target.value)}
                            onTouchEnd={(e) => handleActorSliderCommit(ac.id, ctrl.key, e.target.value)}
                          />
                          {ctrl.key === 'position' && <AxisEnds scenario={scenario} />}
                        </div>
                      );
                    })}
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>

        {/* Right Column: Forecasting Council & Evidence Log */}
        <ForecastPanel
          detail={detail}
          onRunForecast={handleRunForecast}
          onReload={() => onReloadDetail(scenario.id)}
          running={runningForecast}
          onNotify={onNotify}
        />
      </div>

      {/* Create New Scenario Modal */}
      <AnimatePresence>
        {showNewModal && (
          <motion.div
            className="modal-backdrop"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            onClick={() => setShowNewModal(false)}
          >
            <motion.div
              className="modal-card"
              initial={{ opacity: 0, y: 18 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: 12 }}
              onClick={(e) => e.stopPropagation()}
            >
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 14 }}>
                <h3 style={{ margin: 0 }}>Create Tracked Scenario</h3>
                <button className="btn btn-ghost" onClick={() => setShowNewModal(false)}>
                  <X size={17} />
                </button>
              </div>
              <form onSubmit={handleCreateScenario} style={{ display: 'grid', gap: 12 }}>
                <div>
                  <label className="label">Scenario Title</label>
                  <input
                    className="input"
                    value={newTitle}
                    onChange={(e) => setNewTitle(e.target.value)}
                    placeholder="e.g. EU Semiconductor Tariff Standoff"
                    required
                  />
                </div>
                <div>
                  <label className="label">Forecast Question</label>
                  <textarea
                    className="textarea"
                    style={{ minHeight: 68 }}
                    value={newQuestion}
                    onChange={(e) => setNewQuestion(e.target.value)}
                    placeholder="Will X happen before date Y?"
                    required
                  />
                </div>
                <div className="grid-2">
                  <div>
                    <label className="label">Low End (0)</label>
                    <input className="input" value={newLow} onChange={(e) => setNewLow(e.target.value)} />
                  </div>
                  <div>
                    <label className="label">High End (100)</label>
                    <input className="input" value={newHigh} onChange={(e) => setNewHigh(e.target.value)} />
                  </div>
                </div>
                <div>
                  <label className="label">Outcome Threshold: <span className="mono">{newThreshold}</span></label>
                  <input
                    type="range"
                    min="20"
                    max="85"
                    value={newThreshold}
                    onChange={(e) => setNewThreshold(Number(e.target.value))}
                  />
                </div>
                <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 10 }}>
                  <button type="button" className="btn btn-secondary" onClick={() => setShowNewModal(false)}>
                    Cancel
                  </button>
                  <button type="submit" className="btn btn-primary">
                    Create Scenario
                  </button>
                </div>
              </form>
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
