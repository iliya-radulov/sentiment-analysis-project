import React, { useEffect, useState } from 'react';
import { ChevronDown, ChevronRight, Repeat, Trash2, Wand2, XCircle } from 'lucide-react';
import { api } from '../api';

const pct = (p) => `${Math.round(p * 100)}%`;
const same = (v) => v;

function Range({ value, format = same }) {
  return (
    <>
      <strong style={{ color: 'var(--text-primary)' }}>{format(value.median)}</strong>
      {value.min !== value.max && (
        <span style={{ color: 'var(--text-muted)' }}> {format(value.min)}–{format(value.max)}</span>
      )}
    </>
  );
}

function ProbabilityStrip({ runs, consensus }) {
  return (
    <div style={{ marginTop: 14 }}>
      <div style={{ position: 'relative', height: 34, borderRadius: 8, background: 'var(--bg-input)' }}>
        {runs.map((r) => (
          <span
            key={r.idx}
            title={`Run ${r.idx}: ${pct(r.probability)}`}
            style={{
              position: 'absolute',
              left: `calc(${r.probability * 100}% - 6px)`,
              top: 11,
              width: 12,
              height: 12,
              borderRadius: 99,
              background: 'var(--accent)',
              opacity: 0.55,
            }}
          />
        ))}
        {consensus && (
          <span
            title={`Medians combined: ${pct(consensus.probability)}`}
            style={{ position: 'absolute', left: `${consensus.probability * 100}%`, top: 2, width: 2, height: 30, background: 'var(--text-primary)' }}
          />
        )}
      </div>
      <div className="mono" style={{ display: 'flex', justifyContent: 'space-between', fontSize: 10.5, color: 'var(--text-muted)', marginTop: 4 }}>
        <span>0%</span>
        <span>dots = single runs{consensus ? ' · white line = medians combined' : ''}</span>
        <span>100%</span>
      </div>
    </div>
  );
}

function Sides({ player, batch }) {
  const { low, undecided, high } = player.sides;
  const parts = [
    [low, `“${batch.axis_low_label}”`],
    [high, `“${batch.axis_high_label}”`],
    [undecided, 'undecided'],
  ].filter(([n]) => n > 0).sort((a, b) => b[0] - a[0]);
  return (
    <div style={{ fontSize: 11.5, marginTop: 3, color: parts.length > 1 ? 'var(--amber)' : 'var(--text-secondary)' }}>
      {parts.map(([n, text]) => `${n} of ${player.appears} runs: ${text}`).join(' · ')}
    </div>
  );
}

// What the model wrote about one player in every run
function Reasons({ player, batch, runs }) {
  const t = batch.threshold;
  const usual = Math.sign(player.position.median - t);
  return (
    <ul style={{ listStyle: 'none', margin: 0, padding: 0, display: 'grid', gap: 10 }}>
      {runs.map((run) => {
        const a = run.actors.find((x) => x.name.toLowerCase() === player.name.toLowerCase());
        if (!a) return <li key={run.idx} style={{ color: 'var(--text-muted)' }}>Run {run.idx}: not named</li>;
        const side = Math.sign(a.position - t);
        const other = side !== usual;
        return (
          <li key={run.idx} style={{ borderLeft: `3px solid ${other ? 'var(--amber)' : 'var(--border)'}`, paddingLeft: 10, lineHeight: 1.5 }}>
            <strong style={{ color: other ? 'var(--amber)' : 'var(--text-primary)' }}>
              Run {run.idx}: {side === 0 ? 'undecided' : side > 0 ? batch.axis_high_label : batch.axis_low_label} ({a.position}){other && ' · differs'}
            </strong>
            <div style={{ color: 'var(--text-muted)' }}>Described as: {a.role}</div>
            <div style={{ color: 'var(--text-secondary)' }}>{a.notes}</div>
          </li>
        );
      })}
    </ul>
  );
}

const cell = { padding: '9px 10px', textAlign: 'left', verticalAlign: 'top', borderTop: '1px solid var(--border)' };

export default function RunsView({ batchId, onSelectBatch, onScenarioCreated, onNotify }) {
  const [batches, setBatches] = useState(null);
  const [batch, setBatch] = useState(null);
  const [busy, setBusy] = useState(false);
  const [openPlayer, setOpenPlayer] = useState(null);
  const running = batch?.status === 'running';

  // Load the list and the selected batch; keep polling while it runs
  useEffect(() => {
    let stop = false;
    let timer;
    const load = async () => {
      try {
        const list = await api.listBatches();
        const id = list.some((b) => b.id === batchId) ? batchId : list[0]?.id;
        const detail = id ? await api.getBatch(id) : null;
        if (stop) return;
        setBatches(list);
        setBatch(detail);
        if (detail?.status === 'running') timer = setTimeout(load, 2500);
      } catch (err) {
        if (stop) return;
        onNotify(`Error: ${err.message}`);
        timer = setTimeout(load, 8000);
      }
    };
    load();
    return () => {
      stop = true;
      clearTimeout(timer);
    };
  }, [batchId, onNotify]);

  const act = async (fn) => {
    setBusy(true);
    try {
      await fn();
    } catch (err) {
      onNotify(`Error: ${err.message}`);
    } finally {
      setBusy(false);
    }
  };

  const createScenario = () =>
    act(async () => {
      const detail = await api.createScenarioFromBatch(batch.id);
      onNotify(detail.forecast_error ? `Scenario created, but the forecast failed: ${detail.forecast_error}` : 'Scenario created from the medians.');
      await onScenarioCreated(detail.scenario.id);
    });

  const remove = () =>
    act(async () => {
      await api.deleteBatch(batch.id);
      const list = await api.listBatches();
      setBatches(list);
      setBatch(null);
      onSelectBatch(list[0]?.id ?? null);
    });

  if (!batches) return <div className="card">Loading runs...</div>;
  if (!batch) {
    return (
      <div className="card">
        <h2 style={{ margin: 0, fontSize: 18 }}>Repeated Runs</h2>
        <p style={{ fontSize: 13.5, color: 'var(--text-secondary)' }}>
          No runs yet. Open the De-Spin Reader and click <strong>Spawn Scenario</strong> on an article.
        </p>
      </div>
    );
  }

  const s = batch.summary;
  const good = batch.runs.filter((r) => !r.error);
  const failed = batch.runs.filter((r) => r.error);

  return (
    <div style={{ display: 'grid', gap: 20 }}>
      <div className="card">
        <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
          <Repeat size={17} color="var(--accent)" />
          <select className="select" style={{ flex: 1, minWidth: 240, fontWeight: 600 }} aria-label="Choose runs" value={batch.id} onChange={(e) => onSelectBatch(Number(e.target.value))}>
            {batches.map((b) => (
              <option key={b.id} value={b.id}>
                #{b.id} {b.title} · {b.article_title.slice(0, 50)} · {b.model}
              </option>
            ))}
          </select>
          {running ? (
            <button className="btn btn-secondary" disabled={busy} onClick={() => act(async () => setBatch(await api.cancelBatch(batch.id)))}>
              <XCircle size={14} /> Stop
            </button>
          ) : (
            <>
              <button className="btn btn-primary" disabled={busy || !s?.consensus} onClick={createScenario} title="Uses the players named in at least half of the runs, with median numbers">
                <Wand2 size={14} /> {busy ? 'Working...' : 'Create scenario from medians'}
              </button>
              <button className="btn btn-ghost" disabled={busy} onClick={remove} title="Delete these runs">
                <Trash2 size={14} />
              </button>
            </>
          )}
        </div>
        <p style={{ margin: '12px 0 4px', fontSize: 15 }}>{batch.question}</p>
        <div style={{ fontSize: 12, color: 'var(--text-muted)' }}>
          0 = {batch.axis_low_label} · 100 = {batch.axis_high_label} · tipping point {batch.threshold}
        </div>
        <div role="status" style={{ marginTop: 10, fontSize: 12.5, color: batch.status === 'stopped' ? 'var(--amber)' : 'var(--text-secondary)' }}>
          {running ? `${batch.runs.length} of ${batch.requested_runs} finished${batch.progress ? ` · ${batch.progress}` : ''}` : `${good.length} of ${batch.requested_runs} runs usable`}
          {failed.length > 0 && ` · ${failed.length} failed`}
          {batch.error && ` · ${batch.error}`}
        </div>
      </div>

      {s && (
        <div className="card">
          <h3 style={{ margin: 0, fontSize: 15 }}>How stable is the result?</h3>
          <p style={{ margin: '4px 0 0', fontSize: 12.5, lineHeight: 1.5, color: 'var(--text-muted)' }}>
            Maths only, before any LLM adjustment. A narrow range means the model repeats itself, not that it is right.
          </p>
          <div style={{ display: 'flex', gap: 32, flexWrap: 'wrap', marginTop: 14 }}>
            <div>
              <div style={{ fontSize: 11, color: 'var(--text-muted)' }}>PROBABILITY OF YES</div>
              <div className="mono" style={{ fontSize: 22 }}><Range value={s.probability} format={pct} /></div>
            </div>
            <div>
              <div style={{ fontSize: 11, color: 'var(--text-muted)' }}>BASE RATE</div>
              <div className="mono" style={{ fontSize: 22 }}><Range value={s.base_rate} format={pct} /></div>
            </div>
            {s.consensus && (
              <div>
                <div style={{ fontSize: 11, color: 'var(--text-muted)' }}>MEDIANS COMBINED</div>
                <div className="mono" style={{ fontSize: 22, fontWeight: 700 }}>{pct(s.consensus.probability)}</div>
              </div>
            )}
          </div>
          {s.patterns.countdown + s.patterns.identical > 0 && (
            <div role="alert" style={{ marginTop: 14, padding: '10px 12px', borderRadius: 8, border: '1px solid var(--amber)', fontSize: 13, lineHeight: 1.5 }}>
              <strong style={{ color: 'var(--amber)' }}>Don't trust these numbers.</strong>{' '}
              {s.patterns.countdown > 0 && `In ${s.patterns.countdown} of ${s.runs} runs the ratings simply count down the list of players. `}
              {s.patterns.identical > 0 && `In ${s.patterns.identical} of ${s.runs} runs almost all players got the same ratings. `}
              The model did not judge the players one by one, so a narrow range means nothing here.
            </div>
          )}
          {s.consensus?.decider && (
            <div style={{ marginTop: 14, padding: '10px 12px', borderRadius: 8, border: '1px solid var(--accent)', fontSize: 13, lineHeight: 1.5 }}>
              <strong style={{ color: 'var(--accent)' }}>{s.consensus.decider.names.join(' and ')} can decide this alone.</strong>{' '}
              The other players are shown, but not averaged in: the result is 75% base rate + 25% what the decider wants. So check the base rate first.
            </div>
          )}
          <ProbabilityStrip runs={good} consensus={s.consensus} />
          {!s.consensus && (
            <p style={{ margin: '12px 0 0', fontSize: 12.5, color: 'var(--amber)' }}>
              The runs agree on fewer than two players, so no scenario can be built from them.
            </p>
          )}
        </div>
      )}

      {s && (
        <div className="card">
          <h3 style={{ margin: 0, fontSize: 15 }}>Players across the runs</h3>
          <p style={{ margin: '4px 0 12px', fontSize: 12.5, color: 'var(--text-muted)' }}>
            Median, then lowest–highest. Faded players appear in fewer than half of the runs and are left out of the scenario. Click a player to read the model&rsquo;s reasons in every run.
          </p>
          <div style={{ overflowX: 'auto' }}>
            <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 12.5 }}>
              <thead>
                <tr style={{ color: 'var(--text-muted)', fontSize: 11 }}>
                  {['Player', 'Appears', 'Quote found', 'Wanted outcome', 'Leverage', 'Salience', 'Credibility'].map((h) => (
                    <th key={h} style={{ ...cell, borderTop: 'none', fontWeight: 600 }}>{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {s.players.map((p) => (
                  <React.Fragment key={p.name}>
                  <tr style={{ opacity: p.stable ? 1 : 0.5 }}>
                    <td style={cell}>
                      <button
                        aria-expanded={openPlayer === p.name}
                        onClick={() => setOpenPlayer(openPlayer === p.name ? null : p.name)}
                        style={{ display: 'flex', alignItems: 'center', gap: 5, padding: 0, border: 0, background: 'none', color: 'inherit', font: 'inherit', fontWeight: 700, textAlign: 'left', cursor: 'pointer' }}
                      >
                        {openPlayer === p.name ? <ChevronDown size={13} /> : <ChevronRight size={13} />}
                        {p.name}
                      </button>
                      <div style={{ fontSize: 11.5, color: 'var(--text-muted)' }}>{p.role}</div>
                      <Sides player={p} batch={batch} />
                    </td>
                    <td className="mono" style={cell}>{p.appears}/{s.runs}</td>
                    <td className="mono" style={{ ...cell, color: p.in_article ? undefined : 'var(--amber)' }} title="Runs whose quote about this player really is in the article">
                      {p.in_article}/{p.appears}
                    </td>
                    <td className="mono" style={cell}><Range value={p.position} /></td>
                    <td className="mono" style={cell}><Range value={p.leverage} format={pct} /></td>
                    <td className="mono" style={cell}><Range value={p.salience} format={pct} /></td>
                    <td className="mono" style={cell}><Range value={p.credibility} format={pct} /></td>
                  </tr>
                  {openPlayer === p.name && (
                    <tr>
                      <td colSpan={7} style={{ padding: '4px 10px 16px 28px' }}>
                        <Reasons player={p} batch={batch} runs={good} />
                      </td>
                    </tr>
                  )}
                  </React.Fragment>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {failed.length > 0 && (
        <div className="card">
          <h3 style={{ margin: '0 0 8px', fontSize: 15 }}>Failed runs</h3>
          <ul style={{ margin: 0, paddingLeft: 18, fontSize: 12.5, lineHeight: 1.6, color: 'var(--text-secondary)' }}>
            {failed.map((r) => (
              <li key={r.idx}>Run {r.idx}: {r.error}</li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
