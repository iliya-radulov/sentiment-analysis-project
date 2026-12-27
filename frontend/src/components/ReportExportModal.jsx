import React, { useEffect, useState } from 'react';
import { motion } from 'framer-motion';
import { Share2, Copy, Check, Download, Sparkles, X, FileText } from 'lucide-react';
import { api } from '../api';

export default function ReportExportModal({
  mode = 'scenario', // 'scenario' | 'article' | 'cluster'
  scenarioId,
  initialDrafts,
  title = 'Export LinkedIn Post & Report',
  onClose,
  onNotify,
}) {
  const [formatTab, setFormatTab] = useState('linkedin'); // 'linkedin' | 'short' | 'markdown'
  const [drafts, setDrafts] = useState(
    initialDrafts || {
      linkedin_post: 'Generating report...',
      short_post: '',
      markdown_report: '',
      provider_used: 'template',
    }
  );
  const [text, setText] = useState(initialDrafts?.linkedin_post || '');
  const [loading, setLoading] = useState(mode === 'scenario' && !initialDrafts);
  const [polishing, setPolishing] = useState(false);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    if (mode !== 'scenario' || !scenarioId) return;
    let cancelled = false;
    (async () => {
      setLoading(true);
      try {
        const res = await api.exportScenarioReport(scenarioId, false);
        if (!cancelled) {
          setDrafts(res);
          setText(res.linkedin_post);
        }
      } catch (err) {
        if (!cancelled) onNotify(`Error: ${err.message}`);
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [mode, scenarioId, onNotify]);

  const handleSelectTab = (tab) => {
    setFormatTab(tab);
    if (tab === 'linkedin') setText(drafts.linkedin_post);
    else if (tab === 'short') setText(drafts.short_post);
    else setText(drafts.markdown_report);
  };

  const handlePolishWithAI = async () => {
    if (!scenarioId) return;
    setPolishing(true);
    try {
      const res = await api.exportScenarioReport(scenarioId, true);
      setDrafts(res);
      setFormatTab('linkedin');
      setText(res.linkedin_post);
      onNotify(`Polished LinkedIn draft with ${res.provider_used}.`);
    } catch (err) {
      onNotify(`Error: ${err.message}`);
    } finally {
      setPolishing(false);
    }
  };

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      onNotify('Copied to clipboard — ready to paste on LinkedIn!');
      setTimeout(() => setCopied(false), 2200);
    } catch {
      onNotify('Select the text box and press Cmd+C to copy.');
    }
  };

  const handleDownloadMd = () => {
    const content = formatTab === 'markdown' ? text : drafts.markdown_report || text;
    const blob = new Blob([content], { type: 'text/markdown;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    const slug = title.toLowerCase().replace(/[^a-z0-9]+/g, '-').slice(0, 45);
    a.href = url;
    a.download = `signalgame-${slug || 'report'}.md`;
    a.click();
    URL.revokeObjectURL(url);
    onNotify('Downloaded Markdown report (.md).');
  };

  const charCount = text.length;
  const overLimit = formatTab !== 'markdown' && charCount > 3000;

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
        <div
          style={{
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            marginBottom: 14,
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            <Share2 size={18} color="var(--accent)" />
            <div>
              <h2 style={{ margin: 0, fontSize: 17 }}>{title}</h2>
              <p style={{ margin: '3px 0 0', fontSize: 12, color: 'var(--text-muted)' }}>
                Edit freely below, then copy straight to LinkedIn or download as Markdown.
              </p>
            </div>
          </div>
          <button className="btn btn-ghost" onClick={onClose} aria-label="Close">
            <X size={18} />
          </button>
        </div>

        {/* Format Switcher + Optional AI Polish */}
        <div
          style={{
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            flexWrap: 'wrap',
            gap: 8,
            marginBottom: 12,
          }}
        >
          <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
            <button
              type="button"
              className={formatTab === 'linkedin' ? 'btn btn-primary' : 'btn btn-secondary'}
              style={{ padding: '6px 12px', fontSize: 12 }}
              onClick={() => handleSelectTab('linkedin')}
            >
              LinkedIn Post
            </button>
            {drafts.short_post && (
              <button
                type="button"
                className={formatTab === 'short' ? 'btn btn-primary' : 'btn btn-secondary'}
                style={{ padding: '6px 12px', fontSize: 12 }}
                onClick={() => handleSelectTab('short')}
              >
                Short Post
              </button>
            )}
            {drafts.markdown_report && (
              <button
                type="button"
                className={formatTab === 'markdown' ? 'btn btn-primary' : 'btn btn-secondary'}
                style={{ padding: '6px 12px', fontSize: 12 }}
                onClick={() => handleSelectTab('markdown')}
              >
                <FileText size={13} /> Full Brief (.md)
              </button>
            )}
          </div>

          {mode === 'scenario' && (
            <button
              type="button"
              className="btn btn-secondary"
              style={{ padding: '6px 12px', fontSize: 12 }}
              onClick={handlePolishWithAI}
              disabled={polishing || loading}
              title="Rewrite the LinkedIn narrative with your active Ollama / API model while keeping exact numbers"
            >
              <Sparkles size={13} color="var(--accent)" />
              {polishing ? 'Polishing with AI...' : 'AI Rewrite Hook'}
            </button>
          )}
        </div>

        {/* Editable Text Box */}
        <textarea
          className="textarea"
          style={{
            minHeight: 290,
            fontSize: 13,
            lineHeight: 1.58,
            fontFamily: formatTab === 'markdown' ? "'JetBrains Mono', monospace" : 'inherit',
          }}
          value={loading ? 'Building report from game-theory state...' : text}
          onChange={(e) => setText(e.target.value)}
          disabled={loading}
        />

        {/* Character Counter + Actions */}
        <div
          style={{
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            flexWrap: 'wrap',
            gap: 10,
            marginTop: 12,
          }}
        >
          <span
            className="mono"
            style={{
              fontSize: 11.5,
              color: overLimit ? 'var(--rose)' : 'var(--text-muted)',
            }}
          >
            {charCount} chars {formatTab !== 'markdown' ? '/ 3,000 LinkedIn limit' : ''} ·{' '}
            {drafts.provider_used}
          </span>

          <div style={{ display: 'flex', gap: 8 }}>
            <button type="button" className="btn btn-secondary" onClick={handleDownloadMd}>
              <Download size={14} /> Download .md
            </button>
            <button type="button" className="btn btn-primary" onClick={handleCopy} disabled={loading}>
              {copied ? <Check size={14} /> : <Copy size={14} />}
              {copied ? 'Copied!' : 'Copy for LinkedIn'}
            </button>
          </div>
        </div>
      </motion.div>
    </motion.div>
  );
}
