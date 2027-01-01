import React, { useState } from 'react';
import { motion } from 'framer-motion';
import { Cpu, Cloud, CheckCircle2, AlertTriangle, X, RefreshCw } from 'lucide-react';
import { api } from '../api';

export default function SettingsModal({ status, onClose, onSaved }) {
  const [provider, setProvider] = useState(status?.active_provider || 'ollama');
  const [ollamaUrl, setOllamaUrl] = useState(
    status?.ollama?.base_url || 'http://127.0.0.1:11434'
  );
  const [ollamaModel, setOllamaModel] = useState(
    status?.ollama?.selected_model || 'qwen2.5:7b'
  );
  const [apiBaseUrl, setApiBaseUrl] = useState(
    status?.api?.base_url || 'https://api.openai.com/v1'
  );
  const [apiModel, setApiModel] = useState(status?.api?.model || 'gpt-4o-mini');
  const [apiKey, setApiKey] = useState('');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  const handleSave = async (e) => {
    e.preventDefault();
    setSaving(true);
    setError('');
    try {
      const updated = await api.updateLLMSettings({
        llm_provider: provider,
        ollama_base_url: ollamaUrl,
        ollama_model: ollamaModel,
        api_base_url: apiBaseUrl,
        api_model: apiModel,
        api_key: apiKey.trim() || undefined,
      });
      onSaved(updated);
      if (updated.problem) setError(updated.problem_detail || updated.problem);
      else onClose();
    } catch (err) {
      setError(err.message);
    } finally {
      setSaving(false);
    }
  };

  const installedModels = status?.ollama?.models || [];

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
        initial={{ opacity: 0, y: 18, scale: 0.97 }}
        animate={{ opacity: 1, y: 0, scale: 1 }}
        exit={{ opacity: 0, y: 12, scale: 0.97 }}
        transition={{ type: 'spring', stiffness: 360, damping: 28 }}
        onClick={(e) => e.stopPropagation()}
      >
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 16 }}>
          <div>
            <h2 style={{ margin: 0, fontSize: 18 }}>LLM & NLP Engine Settings</h2>
            <p style={{ margin: '4px 0 0', fontSize: 12, color: 'var(--text-muted)' }}>
              Local-first via Ollama by default, with optional cloud API override.
            </p>
          </div>
          <button className="btn btn-ghost" onClick={onClose} aria-label="Close">
            <X size={18} />
          </button>
        </div>

        <form onSubmit={handleSave} style={{ display: 'grid', gap: 16 }}>
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10 }}>
            <button
              type="button"
              onClick={() => setProvider('ollama')}
              className="card-elevated"
              style={{
                cursor: 'pointer',
                textAlign: 'left',
                borderColor: provider === 'ollama' ? 'var(--accent)' : 'var(--border)',
              }}
            >
              <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 6 }}>
                <Cpu size={16} color="var(--accent)" />
                <strong style={{ fontSize: 13 }}>Local Ollama</strong>
              </div>
              <div style={{ fontSize: 12, color: 'var(--text-secondary)' }}>
                Zero API cost, runs privately on your Mac.
              </div>
            </button>

            <button
              type="button"
              onClick={() => setProvider('openai_compat')}
              className="card-elevated"
              style={{
                cursor: 'pointer',
                textAlign: 'left',
                borderColor: provider === 'openai_compat' ? 'var(--accent-indigo)' : 'var(--border)',
              }}
            >
              <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 6 }}>
                <Cloud size={16} color="var(--accent-indigo)" />
                <strong style={{ fontSize: 13 }}>Optional Cloud API</strong>
              </div>
              <div style={{ fontSize: 12, color: 'var(--text-secondary)' }}>
                OpenAI-compatible (OpenAI, OpenRouter, Groq, Gemini).
              </div>
            </button>
          </div>

          {provider === 'ollama' ? (
            <div className="card-elevated" style={{ display: 'grid', gap: 12 }}>
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                <span style={{ fontSize: 12, fontWeight: 600, color: 'var(--text-secondary)' }}>
                  Ollama Daemon Status
                </span>
                {status?.ollama?.reachable ? (
                  <span className="badge badge-costly">
                    <CheckCircle2 size={12} /> Connected ({installedModels.length} models)
                  </span>
                ) : (
                  <span className="badge badge-mixed">
                    <AlertTriangle size={12} /> Offline
                  </span>
                )}
              </div>

              {!status?.ollama?.reachable && (
                <div
                  className="mono"
                  style={{
                    fontSize: 11,
                    background: 'var(--bg-input)',
                    padding: '10px 12px',
                    borderRadius: 10,
                    color: 'var(--amber)',
                    lineHeight: 1.5,
                  }}
                >
                  Start Ollama locally in Terminal:
                  <br />
                  ollama serve
                  <br />
                  ollama pull qwen2.5:7b
                </div>
              )}

              <div>
                <label className="label">Ollama Base URL</label>
                <input
                  className="input mono"
                  value={ollamaUrl}
                  onChange={(e) => setOllamaUrl(e.target.value)}
                />
              </div>

              <div>
                <label className="label">Model Name</label>
                <input
                  className="input mono"
                  value={ollamaModel}
                  onChange={(e) => setOllamaModel(e.target.value)}
                  placeholder="qwen2.5:7b"
                />
                {status?.ollama?.reachable && !installedModels.includes(ollamaModel) && !installedModels.includes(`${ollamaModel}:latest`) && (
                  <div style={{ marginTop: 6, fontSize: 11.5, color: 'var(--amber)' }}>
                    Not installed in Ollama. Pick one below; no other model is used in its place.
                  </div>
                )}
                {installedModels.length > 0 && (
                  <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, marginTop: 8 }}>
                    {installedModels.map((m) => (
                      <button
                        type="button"
                        key={m}
                        className="badge badge-neutral"
                        style={{
                          cursor: 'pointer',
                          borderColor: ollamaModel === m ? 'var(--accent)' : undefined,
                          color: ollamaModel === m ? 'var(--accent)' : undefined,
                        }}
                        onClick={() => setOllamaModel(m)}
                      >
                        {m}
                      </button>
                    ))}
                  </div>
                )}
              </div>
            </div>
          ) : (
            <div className="card-elevated" style={{ display: 'grid', gap: 12 }}>
              <div>
                <label className="label">API Base URL (OpenAI-compatible)</label>
                <input
                  className="input mono"
                  value={apiBaseUrl}
                  onChange={(e) => setApiBaseUrl(e.target.value)}
                />
              </div>
              <div>
                <label className="label">Model</label>
                <input
                  className="input mono"
                  value={apiModel}
                  onChange={(e) => setApiModel(e.target.value)}
                />
              </div>
              <div>
                <label className="label">
                  API Key {status?.api?.configured ? '(already configured in memory)' : ''}
                </label>
                <input
                  type="password"
                  className="input mono"
                  value={apiKey}
                  onChange={(e) => setApiKey(e.target.value)}
                  placeholder="sk-..."
                />
              </div>
            </div>
          )}

          {error && (
            <div style={{ color: 'var(--rose)', fontSize: 12 }}>{error}</div>
          )}

          <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 10 }}>
            <button type="button" className="btn btn-secondary" onClick={onClose}>
              Cancel
            </button>
            <button type="submit" className="btn btn-primary" disabled={saving}>
              {saving && <RefreshCw size={14} className="spin" />}
              {saving ? 'Testing with a real call...' : 'Save & Test Connection'}
            </button>
          </div>
        </form>
      </motion.div>
    </motion.div>
  );
}
