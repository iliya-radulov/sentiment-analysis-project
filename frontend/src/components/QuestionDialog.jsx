import React, { useEffect, useState } from 'react';
import { motion } from 'framer-motion';
import { RefreshCw, Wand2, X } from 'lucide-react';
import { api } from '../api';

const EMPTY = { title: '', question: '', axis_low_label: '', axis_high_label: '', threshold: 50 };
const pick = (b) => Object.fromEntries(Object.keys(EMPTY).map((k) => [k, b[k]]));

// Fix the question first, so that every run rates the players for the same thing
export default function QuestionDialog({ article, onClose, onStarted, onNotify }) {
  const [form, setForm] = useState(EMPTY);
  const [runs, setRuns] = useState(10);
  const [earlier, setEarlier] = useState([]);
  const [busy, setBusy] = useState('');
  const [error, setError] = useState('');

  useEffect(() => {
    api
      .listBatches()
      .then((list) => setEarlier(list.filter((b, i) => list.findIndex((x) => x.question === b.question) === i)))
      .catch((err) => setError(err.message));
  }, []);

  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }));

  const suggest = async () => {
    setBusy('suggest');
    setError('');
    try {
      setForm(pick(await api.proposeQuestion(article.id)));
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy('');
    }
  };

  const start = async (e) => {
    e.preventDefault();
    setBusy('start');
    setError('');
    try {
      const batch = await api.startBatch({
        ...form,
        threshold: Number(form.threshold),
        runs: Number(runs),
        article_id: article.id,
      });
      onNotify(`Started ${batch.requested_runs} run(s).`);
      onStarted(batch.id);
    } catch (err) {
      setError(err.message);
      setBusy('');
    }
  };

  return (
    <motion.div className="modal-backdrop" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
      <motion.div
        className="modal-card"
        role="dialog"
        aria-label="Set the forecasting question"
        initial={{ opacity: 0, y: 18 }}
        animate={{ opacity: 1, y: 0 }}
        exit={{ opacity: 0, y: 12 }}
      >
        <div style={{ display: 'flex', justifyContent: 'space-between', gap: 12 }}>
          <div>
            <h2 style={{ margin: 0, fontSize: 18 }}>1. Set the question</h2>
            <p style={{ margin: '4px 0 14px', fontSize: 12.5, lineHeight: 1.5, color: 'var(--text-muted)' }}>
              Every run gets this exact question and the whole article. Check that 100 really means YES.
            </p>
          </div>
          <button className="btn btn-ghost" onClick={onClose} aria-label="Close" style={{ alignSelf: 'start' }}>
            <X size={18} />
          </button>
        </div>

        <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap', marginBottom: 14 }}>
          <button type="button" className="btn btn-secondary" onClick={suggest} disabled={busy !== ''}>
            {busy === 'suggest' ? <RefreshCw size={14} className="spin" /> : <Wand2 size={14} />}
            {busy === 'suggest' ? 'Reading the article…' : 'Suggest with LLM'}
          </button>
          {earlier.length > 0 && (
            <select
              className="select"
              style={{ flex: 1, minWidth: 200 }}
              aria-label="Use an earlier question"
              value=""
              onChange={(e) => setForm(pick(earlier.find((b) => b.id === Number(e.target.value))))}
            >
              <option value="">Use an earlier question…</option>
              {earlier.map((b) => (
                <option key={b.id} value={b.id}>
                  {b.question}
                </option>
              ))}
            </select>
          )}
        </div>

        <form onSubmit={start} style={{ display: 'grid', gap: 12 }}>
          <div>
            <label className="label" htmlFor="q-title">Title</label>
            <input id="q-title" className="input" required minLength={3} maxLength={150} value={form.title} onChange={set('title')} />
          </div>
          <div>
            <label className="label" htmlFor="q-question">Question (YES or NO, with a time limit)</label>
            <textarea id="q-question" className="input" rows={2} required minLength={5} maxLength={290} value={form.question} onChange={set('question')} />
          </div>
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12 }}>
            <div>
              <label className="label" htmlFor="q-low">0 = clearest NO</label>
              <input id="q-low" className="input" required maxLength={120} value={form.axis_low_label} onChange={set('axis_low_label')} />
            </div>
            <div>
              <label className="label" htmlFor="q-high">100 = clearest YES</label>
              <input id="q-high" className="input" required maxLength={120} value={form.axis_high_label} onChange={set('axis_high_label')} />
            </div>
            <div>
              <label className="label" htmlFor="q-threshold">Tipping point to YES</label>
              <input id="q-threshold" className="input mono" type="number" min="5" max="95" required value={form.threshold} onChange={set('threshold')} />
            </div>
            <div>
              <label className="label" htmlFor="q-runs">2. Number of runs</label>
              <input id="q-runs" className="input mono" type="number" min="1" max="30" required value={runs} onChange={(e) => setRuns(e.target.value)} />
            </div>
          </div>
          {error && <div role="alert" style={{ color: 'var(--rose)', fontSize: 12.5 }}>{error}</div>}
          <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 10 }}>
            <button type="button" className="btn btn-secondary" onClick={onClose}>Cancel</button>
            <button type="submit" className="btn btn-primary" disabled={busy !== ''}>Start runs</button>
          </div>
        </form>
      </motion.div>
    </motion.div>
  );
}
