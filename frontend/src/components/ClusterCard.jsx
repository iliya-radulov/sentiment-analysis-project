import React, { useState } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import {
  Layers,
  ShieldCheck,
  AlertOctagon,
  Scale,
  Sparkles,
  Wand2,
  ArrowRight,
  ChevronDown,
  ChevronUp,
  Globe,
  Filter,
} from 'lucide-react';
import { api } from '../api';

function RoleBadge({ role }) {
  if (role === 'primary_breaker') {
    return (
      <span className="badge badge-costly">
        <ShieldCheck size={11} /> Primary Breaker (1×)
      </span>
    );
  }
  if (role === 'independent_corroboration') {
    return (
      <span
        className="badge"
        style={{
          background: 'rgba(56, 189, 248, 0.14)',
          color: 'var(--accent)',
          border: '1px solid rgba(56, 189, 248, 0.35)',
        }}
      >
        <Scale size={11} /> Independent (+Boost)
      </span>
    );
  }
  return (
    <span className="badge badge-cheap">
      <AlertOctagon size={11} /> Derivative Echo (0×)
    </span>
  );
}

export default function ClusterCard({
  cluster,
  credibilityBySource = {},
  scenarios,
  onRefreshAll,
  onAppliedToScenario,
  onSpawnedScenario,
  onNotify,
}) {
  const [expanded, setExpanded] = useState(true);
  const [synthesizing, setSynthesizing] = useState(false);
  const [spawning, setSpawning] = useState(false);
  const [applyingOpen, setApplyingOpen] = useState(false);
  const [applyingBusy, setApplyingBusy] = useState(false);
  const [targetScenarioId, setTargetScenarioId] = useState(scenarios[0]?.id || '');

  const spinGap = cluster.max_spin - cluster.min_spin;
  const gapColor =
    spinGap >= 40 ? 'var(--rose)' : spinGap >= 20 ? 'var(--amber)' : 'var(--emerald)';

  const handleSynthesize = async () => {
    setSynthesizing(true);
    try {
      const updated = await api.synthesizeCluster(cluster.id);
      onNotify(`Cross-source synthesis updated (${updated.provider_used}).`);
      await onRefreshAll();
    } catch (err) {
      onNotify(`Error: ${err.message}`);
    } finally {
      setSynthesizing(false);
    }
  };

  const handleSpawn = async () => {
    setSpawning(true);
    try {
      const detail = await api.createScenarioFromCluster(cluster.id);
      onNotify(
        detail.forecast_error
          ? `Scenario created, but the forecast failed: ${detail.forecast_error}`
          : `Spawned scenario "${detail.scenario.title}" from ${cluster.independent_count} independent source(s)!`
      );
      await onSpawnedScenario(detail.scenario.id);
    } catch (err) {
      onNotify(`Error: ${err.message}`);
    } finally {
      setSpawning(false);
    }
  };

  const handleApplyCluster = async () => {
    const sid = Number(targetScenarioId || scenarios[0]?.id);
    if (!sid) return;
    setApplyingBusy(true);
    try {
      const detail = await api.applyClusterToScenario(sid, cluster.id);
      setApplyingOpen(false);
      onNotify(
        detail.forecast_error
          ? `Evidence saved, but the forecast failed: ${detail.forecast_error}`
          : `Applied echo-filtered cluster (${cluster.effective_weight}× corroboration, ${cluster.echo_count} echo discounted)!`
      );
      await onAppliedToScenario(sid);
    } catch (err) {
      onNotify(`Note: ${err.message}`);
    } finally {
      setApplyingBusy(false);
    }
  };

  return (
    <motion.div
      layout
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      className="card"
      style={{
        borderColor: 'rgba(56, 189, 248, 0.32)',
        background:
          'linear-gradient(180deg, rgba(56, 189, 248, 0.045) 0%, rgba(17, 24, 39, 1) 120px)',
      }}
    >
      {/* Top Cluster Badges + Actions */}
      <div
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          flexWrap: 'wrap',
          gap: 10,
          marginBottom: 12,
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: 7, flexWrap: 'wrap' }}>
          <span
            className="badge"
            style={{
              background: 'rgba(56, 189, 248, 0.16)',
              color: 'var(--accent)',
              border: '1px solid rgba(56, 189, 248, 0.38)',
            }}
          >
            <Layers size={12} /> {cluster.article_count} Sources Clustered
          </span>
          <span className="badge badge-costly">
            {cluster.independent_count} Independent ({cluster.effective_weight}×)
          </span>
          {cluster.echo_count > 0 && (
            <span className="badge badge-cheap" title="Discounted to 0× extra weight in the Arena">
              <Filter size={11} /> {cluster.echo_count} Echo Filtered
            </span>
          )}
          <span
            className="badge badge-neutral mono"
            style={{ color: gapColor, borderColor: `${gapColor}55` }}
          >
            Spin: {cluster.min_spin} → {cluster.max_spin}/100
          </span>
          {cluster.languages?.length > 0 && (
            <span className="badge badge-neutral mono">
              <Globe size={11} /> {cluster.languages.map((l) => l.toUpperCase()).join(' + ')}
            </span>
          )}
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}>
          <button
            className="btn btn-ghost"
            style={{ fontSize: 12 }}
            onClick={handleSynthesize}
            disabled={synthesizing || spawning}
            title="Ask local Ollama / API to write a deep cross-outlet framing comparison"
          >
            <Sparkles size={13} color="var(--accent)" />
            {synthesizing ? 'Comparing...' : 'AI Cross-Compare'}
          </button>
          <button
            className="btn btn-primary"
            style={{ fontSize: 12, padding: '6px 11px' }}
            onClick={handleSpawn}
            disabled={spawning || synthesizing}
            title="Create a Game-Theory Scenario from this cluster's verified multi-source consensus"
          >
            <Wand2 size={13} />
            {spawning ? 'Generating...' : 'Spawn Scenario'}
          </button>
          <button
            className="btn btn-secondary"
            style={{ fontSize: 12, padding: '6px 11px' }}
            onClick={() => {
              setApplyingOpen((v) => !v);
              setTargetScenarioId(scenarios[0]?.id || '');
            }}
          >
            Apply Cluster <ArrowRight size={13} />
          </button>
        </div>
      </div>

      {/* Cluster Title & Consensus Core Truth */}
      <h3 style={{ margin: '0 0 10px', fontSize: 16, letterSpacing: '-0.01em' }}>
        {cluster.title}
      </h3>

      <div
        className="card-elevated"
        style={{ borderLeft: '3px solid var(--emerald)', marginBottom: 12 }}
      >
        <div
          style={{
            display: 'flex',
            justifyContent: 'space-between',
            fontSize: 11,
            fontWeight: 700,
            letterSpacing: '0.06em',
            color: 'var(--emerald)',
            textTransform: 'uppercase',
            marginBottom: 5,
          }}
        >
          <span>Multi-Source Consensus (Echoes Stripped)</span>
          <span className="mono" style={{ color: 'var(--text-muted)', textTransform: 'none' }}>
            {cluster.provider_used}
          </span>
        </div>
        <p style={{ margin: 0, fontSize: 14, lineHeight: 1.55, color: 'var(--text-primary)' }}>
          {cluster.consensus_message}
        </p>
      </div>

      {/* Framing & Spin Contrast */}
      {cluster.framing_comparison?.length > 0 && (
        <div className="card-elevated" style={{ marginBottom: 12 }}>
          <div
            style={{
              fontSize: 11,
              fontWeight: 700,
              color: 'var(--amber)',
              letterSpacing: '0.05em',
              textTransform: 'uppercase',
              marginBottom: 6,
            }}
          >
            Cross-Source Spin & Echo Diagnosis
          </div>
          <ul
            style={{
              margin: 0,
              paddingLeft: 18,
              fontSize: 12.5,
              color: 'var(--text-secondary)',
              display: 'grid',
              gap: 5,
              lineHeight: 1.5,
            }}
          >
            {cluster.framing_comparison.map((line, i) => (
              <li key={i}>{line}</li>
            ))}
          </ul>
        </div>
      )}

      {/* Apply Cluster Drawer */}
      <AnimatePresence>
        {applyingOpen && (
          <motion.div
            initial={{ opacity: 0, height: 0 }}
            animate={{ opacity: 1, height: 'auto' }}
            exit={{ opacity: 0, height: 0 }}
            style={{ overflow: 'hidden', marginBottom: 12 }}
          >
            <div
              className="card-elevated"
              style={{ borderColor: 'rgba(52, 211, 153, 0.4)', display: 'grid', gap: 10 }}
            >
              <div style={{ fontSize: 12.5 }}>
                <strong>Echo-Filtered Arena Update:</strong> Applies deduplicated stakeholder shifts
                with <span className="mono">{cluster.effective_weight}×</span> corroboration weight
                while giving <span className="mono">{cluster.echo_count}</span> derivative echo(es){' '}
                <span className="mono">0×</span> extra influence.
              </div>
              <div style={{ display: 'flex', gap: 10, alignItems: 'center', flexWrap: 'wrap' }}>
                <select
                  className="select"
                  style={{ flex: 1, minWidth: 220 }}
                  value={targetScenarioId}
                  onChange={(e) => setTargetScenarioId(e.target.value)}
                >
                  {scenarios.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.title}
                    </option>
                  ))}
                </select>
                <button className="btn btn-ghost" onClick={() => setApplyingOpen(false)}>
                  Cancel
                </button>
                <button
                  className="btn btn-primary"
                  disabled={applyingBusy}
                  onClick={handleApplyCluster}
                >
                  {applyingBusy ? 'Applying...' : 'Apply Deduplicated Evidence'}
                </button>
              </div>
            </div>
          </motion.div>
        )}
      </AnimatePresence>

      {/* Expandable Side-by-Side Source Comparison */}
      <button
        className="btn btn-ghost"
        style={{ fontSize: 12, padding: '4px 6px' }}
        onClick={() => setExpanded((v) => !v)}
      >
        {expanded ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
        {expanded
          ? 'Hide Source-by-Source Spin Comparison'
          : `Compare All ${cluster.members.length} Sources Side-by-Side`}
      </button>

      <AnimatePresence>
        {expanded && (
          <motion.div
            initial={{ opacity: 0, height: 0 }}
            animate={{ opacity: 1, height: 'auto' }}
            exit={{ opacity: 0, height: 0 }}
            style={{ overflow: 'hidden', marginTop: 10 }}
          >
            <div style={{ display: 'grid', gap: 8 }}>
              {cluster.members.map((m) => {
                const spin = m.headline_divergence_score;
                const sColor =
                  spin >= 65 ? 'var(--rose)' : spin >= 35 ? 'var(--amber)' : 'var(--emerald)';
                const spinLabel =
                  spin >= 65 ? 'Clickbait' : spin >= 35 ? 'Framed' : 'Grounded';
                const trustObj = credibilityBySource[(m.source_name || '').toLowerCase()];
                const trustPct = trustObj ? trustObj.credibility_pct : null;
                const tColor =
                  trustPct !== null
                    ? trustPct >= 75
                      ? 'var(--emerald)'
                      : trustPct >= 52
                      ? 'var(--amber)'
                      : 'var(--rose)'
                    : 'var(--text-secondary)';
                const isEcho = m.role === 'derivative_echo';
                return (
                  <div
                    key={m.article_id}
                    className="card-elevated"
                    style={{
                      padding: '11px 14px',
                      opacity: isEcho ? 0.74 : 1,
                      display: 'grid',
                      gridTemplateColumns: 'minmax(0, 1fr) 220px',
                      gap: 16,
                      alignItems: 'center',
                    }}
                  >
                    <div>
                      <div
                        style={{
                          display: 'flex',
                          alignItems: 'center',
                          gap: 7,
                          flexWrap: 'wrap',
                          marginBottom: 4,
                        }}
                      >
                        <strong style={{ fontSize: 12.5 }}>{m.source_name}</strong>
                        <span className="badge badge-neutral mono" style={{ fontSize: 10 }}>
                          {m.detected_language.toUpperCase()}
                        </span>
                        <RoleBadge role={m.role} />
                      </div>
                      <div
                        style={{
                          fontSize: 12.5,
                          color: 'var(--text-secondary)',
                          textDecoration: isEcho && spin >= 60 ? 'line-through' : 'none',
                        }}
                      >
                        “{m.original_title}”
                      </div>
                    </div>

                    <div style={{ display: 'grid', gap: 7 }}>
                      {trustPct !== null && (
                        <div>
                          <div
                            style={{
                              display: 'flex',
                              justifyContent: 'space-between',
                              fontSize: 10.5,
                              marginBottom: 3,
                            }}
                          >
                            <span style={{ color: 'var(--text-secondary)' }}>Source Trust</span>
                            <span className="mono" style={{ color: tColor, fontWeight: 700 }}>
                              {trustPct}%
                            </span>
                          </div>
                          <div className="spin-meter-track" style={{ height: 5 }}>
                            <div
                              className="spin-meter-fill"
                              style={{ width: `${trustPct}%`, background: tColor }}
                            />
                          </div>
                        </div>
                      )}

                      <div>
                        <div
                          style={{
                            display: 'flex',
                            justifyContent: 'space-between',
                            fontSize: 10.5,
                            marginBottom: 3,
                          }}
                        >
                          <span style={{ color: 'var(--text-muted)' }}>
                            Headline Spin ({spinLabel})
                          </span>
                          <span className="mono" style={{ color: sColor, fontWeight: 700 }}>
                            {spin}/100
                          </span>
                        </div>
                        <div className="spin-meter-track" style={{ height: 5 }}>
                          <div
                            className="spin-meter-fill"
                            style={{ width: `${spin}%`, background: sColor }}
                          />
                        </div>
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </motion.div>
  );
}
