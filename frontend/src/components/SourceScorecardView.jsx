import React from 'react';
import { motion } from 'framer-motion';
import { Award, ShieldCheck, AlertTriangle, FileCheck2, Repeat2, Newspaper } from 'lucide-react';

function scoreColor(pct) {
  if (pct >= 75) return 'var(--emerald)';
  if (pct >= 52) return 'var(--amber)';
  return 'var(--rose)';
}

export default function SourceScorecardView({ scorecards = [] }) {
  return (
    <div style={{ display: 'grid', gap: 16 }}>
      {/* Self-Explanatory Visual Legend Card */}
      <div
        className="card"
        style={{
          background:
            'linear-gradient(135deg, rgba(56, 189, 248, 0.07), rgba(129, 140, 248, 0.06))',
          borderColor: 'rgba(56, 189, 248, 0.28)',
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 8 }}>
          <Award size={17} color="var(--accent)" />
          <h3 style={{ margin: 0, fontSize: 15 }}>
            How Source Credibility & Track Record Is Calculated (0% → 100%)
          </h3>
        </div>
        <p style={{ margin: '0 0 12px', fontSize: 12.5, color: 'var(--text-secondary)', lineHeight: 1.5 }}>
          Every RSS feed, website, or pasted source is graded automatically from the full text of its
          articles—higher bars always mean <strong>more trustworthy</strong>:
        </p>

        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: 10 }}>
          <div className="card-elevated" style={{ padding: '10px 12px' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 12, fontWeight: 700, color: 'var(--accent)', marginBottom: 4 }}>
              <Newspaper size={13} /> 1. Headline Honesty (42%)
            </div>
            <div style={{ fontSize: 11.5, color: 'var(--text-secondary)' }}>
              <span className="mono">100 − Avg Spin</span>. Rewards titles that match the article body without clickbait exaggeration.
            </div>
          </div>

          <div className="card-elevated" style={{ padding: '10px 12px' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 12, fontWeight: 700, color: 'var(--emerald)', marginBottom: 4 }}>
              <FileCheck2 size={13} /> 2. Hard Evidence Depth (38%)
            </div>
            <div style={{ fontSize: 11.5, color: 'var(--text-secondary)' }}>
              Rewards concrete <strong>Costly Actions</strong> and cited primary documents over unverified <strong>Cheap Talk</strong>.
            </div>
          </div>

          <div className="card-elevated" style={{ padding: '10px 12px' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 12, fontWeight: 700, color: 'var(--accent-indigo)', marginBottom: 4 }}>
              <Repeat2 size={13} /> 3. Originality vs. Echo (20%)
            </div>
            <div style={{ fontSize: 11.5, color: 'var(--text-secondary)' }}>
              Rewards breaking or independently corroborating news rather than repeating <strong>Derivative Echoes</strong>.
            </div>
          </div>
        </div>
      </div>

      {/* Individual Source Track-Record Cards */}
      {scorecards.map((sc, idx) => {
        const mainColor = scoreColor(sc.credibility_pct);
        return (
          <motion.div
            key={sc.source_name}
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.2, delay: Math.min(idx * 0.04, 0.2) }}
            className="card"
          >
            {/* Header Row */}
            <div
              style={{
                display: 'flex',
                justifyContent: 'space-between',
                alignItems: 'center',
                flexWrap: 'wrap',
                gap: 10,
                marginBottom: 14,
              }}
            >
              <div>
                <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                  <strong style={{ fontSize: 15 }}>{sc.source_name}</strong>
                  <span className="badge badge-neutral">{sc.source_tier}</span>
                  <span
                    className="badge"
                    style={{
                      background: `${mainColor}1f`,
                      color: mainColor,
                      border: `1px solid ${mainColor}55`,
                    }}
                  >
                    {sc.credibility_pct >= 75 ? (
                      <ShieldCheck size={12} />
                    ) : (
                      <AlertTriangle size={12} />
                    )}
                    {sc.verdict}
                  </span>
                </div>
                <div style={{ fontSize: 12, color: 'var(--text-muted)', marginTop: 4 }}>
                  {sc.analyzed_count} analyzed article(s) · {sc.costly_action_count} costly action(s) ·{' '}
                  {sc.cheap_talk_count} cheap talk · {sc.echo_count} echo(es) · {sc.arena_contributions} Arena update(s)
                  {(sc.forecast_hits > 0 || sc.forecast_misses > 0) && (
                    <span style={{ color: 'var(--emerald)', fontWeight: 600 }}>
                      {' '}· Resolved outcomes: {sc.forecast_hits} hit / {sc.forecast_misses} miss
                    </span>
                  )}
                </div>
              </div>

              <div style={{ textAlign: 'right' }}>
                <div style={{ fontSize: 10.5, color: 'var(--text-muted)', letterSpacing: '0.05em' }}>
                  OVERALL CREDIBILITY
                </div>
                <div className="mono" style={{ fontSize: 24, fontWeight: 700, color: mainColor }}>
                  {sc.credibility_pct}%
                </div>
              </div>
            </div>

            {/* Primary Overall Credibility Bar with Scale Markers */}
            <div style={{ marginBottom: 14 }}>
              <div
                style={{
                  position: 'relative',
                  height: 12,
                  background: 'rgba(148, 163, 184, 0.14)',
                  borderRadius: 999,
                  overflow: 'hidden',
                }}
              >
                {/* 50% and 75% reference ticks */}
                <div
                  style={{
                    position: 'absolute',
                    left: '52%',
                    top: 0,
                    bottom: 0,
                    width: 1,
                    background: 'rgba(255,255,255,0.22)',
                    zIndex: 2,
                  }}
                />
                <div
                  style={{
                    position: 'absolute',
                    left: '75%',
                    top: 0,
                    bottom: 0,
                    width: 1,
                    background: 'rgba(255,255,255,0.22)',
                    zIndex: 2,
                  }}
                />
                <motion.div
                  initial={{ width: 0 }}
                  animate={{ width: `${sc.credibility_pct}%` }}
                  transition={{ duration: 0.45 }}
                  style={{
                    height: '100%',
                    borderRadius: 999,
                    background: mainColor,
                  }}
                />
              </div>
              <div
                className="mono"
                style={{
                  display: 'flex',
                  justifyContent: 'space-between',
                  fontSize: 10,
                  color: 'var(--text-muted)',
                  marginTop: 4,
                }}
              >
                <span>0% Low Trust / High Spin</span>
                <span>52% Mixed</span>
                <span>75%+ High-Signal Trust</span>
              </div>
            </div>

            {/* 3 Self-Explanatory Sub-Pillar Bars */}
            <div
              style={{
                display: 'grid',
                gridTemplateColumns: 'repeat(auto-fit, minmax(190px, 1fr))',
                gap: 12,
              }}
            >
              {[
                {
                  label: 'Headline Honesty',
                  hint: `Avg spin ${sc.avg_spin}/100`,
                  pct: sc.headline_honesty_pct,
                  color: 'var(--accent)',
                },
                {
                  label: 'Hard Evidence Depth',
                  hint: `${sc.costly_action_count}/${sc.analyzed_count || 0} costly signals`,
                  pct: sc.evidence_depth_pct,
                  color: 'var(--emerald)',
                },
                {
                  label: 'Originality (Non-Echo)',
                  hint: `${sc.echo_count} echo(es) filtered`,
                  pct: sc.originality_pct,
                  color: 'var(--accent-indigo)',
                },
              ].map((sub) => (
                <div key={sub.label} className="card-elevated" style={{ padding: '10px 12px' }}>
                  <div
                    style={{
                      display: 'flex',
                      justifyContent: 'space-between',
                      alignItems: 'baseline',
                      marginBottom: 5,
                    }}
                  >
                    <span style={{ fontSize: 12, fontWeight: 600 }}>{sub.label}</span>
                    <span className="mono" style={{ fontSize: 12.5, fontWeight: 700, color: sub.color }}>
                      {sub.pct}%
                    </span>
                  </div>
                  <div className="spin-meter-track" style={{ height: 6, marginBottom: 5 }}>
                    <motion.div
                      className="spin-meter-fill"
                      initial={{ width: 0 }}
                      animate={{ width: `${sub.pct}%` }}
                      transition={{ duration: 0.4 }}
                      style={{ background: sub.color }}
                    />
                  </div>
                  <div style={{ fontSize: 11, color: 'var(--text-muted)' }}>{sub.hint}</div>
                </div>
              ))}
            </div>
          </motion.div>
        );
      })}
    </div>
  );
}
