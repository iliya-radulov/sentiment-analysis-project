import React, { useState } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import {
  Rss,
  Link2,
  FileText,
  RefreshCw,
  Plus,
  Trash2,
  ShieldCheck,
  AlertOctagon,
  Scale,
  ArrowRight,
  ChevronDown,
  ChevronUp,
  Sparkles,
  Wand2,
  Globe,
  Layers,
  Award,
  Share2,
} from 'lucide-react';
import { api, IS_DEMO_MODE } from '../api';
import ClusterCard from './ClusterCard';
import SourceScorecardView from './SourceScorecardView';
import QuestionDialog from './QuestionDialog';
import ReportExportModal from './ReportExportModal';

function SignalBadge({ type }) {
  if (type === 'costly_action') {
    return (
      <span className="badge badge-costly">
        <ShieldCheck size={12} /> Costly Action
      </span>
    );
  }
  if (type === 'cheap_talk') {
    return (
      <span className="badge badge-cheap">
        <AlertOctagon size={12} /> Cheap Talk
      </span>
    );
  }
  return (
    <span className="badge badge-mixed">
      <Scale size={12} /> Mixed Signal
    </span>
  );
}

function fetchSummary(res, prefix) {
  const analyzed = res.analyzed_articles ?? res.new_articles;
  const problem = res.errors?.length ? ` ${res.errors[0]}` : '';
  return `${prefix} → ${res.new_articles} new article(s), ${analyzed} de-spun.${problem}`;
}

export default function ReaderView({
  feeds,
  articles,
  clustersData,
  scorecards = [],
  scenarios,
  activeScenarioDetail,
  onClustersUpdated,
  onRefreshAll,
  onAppliedToScenario,
  onSpawnedScenario,
  onRunsStarted,
  onNotify,
}) {
  const [ingestTab, setIngestTab] = useState('paste'); // paste | url | rss
  const [feedViewMode, setFeedViewMode] = useState('clustered'); // 'clustered' | 'all' | 'sources'
  const [clusterSensitivity, setClusterSensitivity] = useState(0.13);

  const credibilityBySource = {};
  for (const sc of scorecards) {
    credibilityBySource[sc.source_name.toLowerCase()] = sc;
  }
  const [pasteTitle, setPasteTitle] = useState('');
  const [pasteSource, setPasteSource] = useState('LinkedIn Post / Independent Blog');
  const [pasteText, setPasteText] = useState('');

  const [urlInput, setUrlInput] = useState('');
  const [urlSource, setUrlSource] = useState('');

  const [feedName, setFeedName] = useState('');
  const [feedUrl, setFeedUrl] = useState('');
  const [feedTier, setFeedTier] = useState('context');

  const [busy, setBusy] = useState(false);
  const [spawningId, setSpawningId] = useState(null);
  const [questionArticle, setQuestionArticle] = useState(null);
  const [expandedId, setExpandedId] = useState(null);
  const [shareDraftModal, setShareDraftModal] = useState(null);
  const [applyTarget, setApplyTarget] = useState(null); // article currently opening quick-apply box
  const [selectedScenarioId, setSelectedScenarioId] = useState(scenarios[0]?.id || '');
  const [selectedActorName, setSelectedActorName] = useState('');
  const [manualDelta, setManualDelta] = useState(0);

  const handlePasteSubmit = async (e) => {
    e.preventDefault();
    if (!pasteTitle.trim() || pasteText.trim().length < 20) return;
    setBusy(true);
    try {
      const added = await api.ingestPaste({
        title: pasteTitle,
        text: pasteText,
        source_name: pasteSource,
        auto_analyze: true,
      });
      setPasteTitle('');
      setPasteText('');
      onNotify(added.analysis ? 'Post de-spun and added to feed.' : `Post saved, but not analyzed: ${added.analysis_error}`);
      await onRefreshAll();
    } catch (err) {
      onNotify(`Error: ${err.message}`);
    } finally {
      setBusy(false);
    }
  };

  const handleUrlSubmit = async (e) => {
    e.preventDefault();
    if (!urlInput.trim()) return;
    setBusy(true);
    try {
      const added = await api.ingestUrl({
        url: urlInput.trim(),
        source_name: urlSource.trim() || undefined,
        auto_analyze: true,
      });
      setUrlInput('');
      setUrlSource('');
      onNotify(added.analysis_error ? `Article saved, but not analyzed: ${added.analysis_error}` : 'Full article extracted & de-spun.');
      await onRefreshAll();
    } catch (err) {
      onNotify(`Error: ${err.message}`);
    } finally {
      setBusy(false);
    }
  };

  const handleAddFeed = async (e) => {
    e.preventDefault();
    if (!feedUrl.trim()) return;
    setBusy(true);
    try {
      const created = await api.createFeed({
        name: feedName.trim(),
        url: feedUrl.trim(),
        source_tier: feedTier,
      });
      setFeedName('');
      setFeedUrl('');
      onNotify(`Added RSS feed "${created.name}" (${created.url}).`);
      await onRefreshAll();
    } catch (err) {
      onNotify(`RSS Error: ${err.message}`);
    } finally {
      setBusy(false);
    }
  };

  const handleFetchSingleFeed = async (feed) => {
    setBusy(true);
    try {
      const res = await api.fetchSingleFeed(feed.id, 3);
      onNotify(fetchSummary(res, `Fetched "${feed.name}"`));
      await onRefreshAll();
    } catch (err) {
      onNotify(`Error: ${err.message}`);
    } finally {
      setBusy(false);
    }
  };

  const handleFetchFeeds = async () => {
    setBusy(true);
    try {
      const res = await api.fetchAllFeeds(2);
      onNotify(fetchSummary(res, `Fetched ${res.fetched_feeds} feeds`));
      await onRefreshAll();
    } catch (err) {
      onNotify(`Error: ${err.message}`);
    } finally {
      setBusy(false);
    }
  };

  const handleReanalyze = async (articleId) => {
    setBusy(true);
    try {
      await api.reanalyzeArticle(articleId);
      onNotify('Article re-analyzed with active LLM engine.');
      await onRefreshAll();
    } catch (err) {
      onNotify(`Error: ${err.message}`);
    } finally {
      setBusy(false);
    }
  };

  const handleAnalyzeWithRules = async (articleId) => {
    setBusy(true);
    try {
      await api.analyzeWithRules(articleId);
      onNotify('Rule-based reading added. It is not used in forecasts.');
      await onRefreshAll();
    } catch (err) {
      onNotify(`Error: ${err.message}`);
    } finally {
      setBusy(false);
    }
  };

  const handleSpawnScenario = async (article) => {
    if (!IS_DEMO_MODE) {
      setQuestionArticle(article);
      return;
    }
    setSpawningId(article.id);
    try {
      const detail = await api.createScenarioFromArticle(article.id);
      onNotify(
        detail.forecast_error
          ? `Scenario created, but the forecast failed: ${detail.forecast_error}`
          : `Spawned new scenario "${detail.scenario.title}" with ${detail.actors.length} stakeholders!`
      );
      await onSpawnedScenario(detail.scenario.id);
    } catch (err) {
      onNotify(`Error: ${err.message}`);
    } finally {
      setSpawningId(null);
    }
  };

  const handleDeleteArticle = async (articleId) => {
    try {
      await api.deleteArticle(articleId);
      onNotify('Article removed from feed.');
      await onRefreshAll();
    } catch (err) {
      onNotify(`Error: ${err.message}`);
    }
  };

  const handleApplyArticle = async (article) => {
    const sid = Number(selectedScenarioId || scenarios[0]?.id);
    if (!sid) return;
    setBusy(true);
    try {
      const payload = { article_id: article.id };
      if (selectedActorName) {
        payload.actor_name = selectedActorName;
        payload.position_delta = Number(manualDelta);
        payload.salience_delta = 0.04;
      }
      const detail = await api.applyArticleToScenario(sid, payload);
      setApplyTarget(null);
      setSelectedActorName('');
      setManualDelta(0);
      onNotify(
        detail.forecast_error
          ? `Evidence saved, but the forecast failed: ${detail.forecast_error}`
          : 'Evidence applied to scenario! Game-theory equilibrium updated.'
      );
      await onAppliedToScenario(sid);
    } catch (err) {
      onNotify(`Note: ${err.message}`);
    } finally {
      setBusy(false);
    }
  };

    const buildArticleShareDrafts = (art) => {
      const an = art.analysis;
      const spin = an?.headline_divergence_score ?? 0;
      const sig = (an?.signal_type || 'mixed').replace('_', ' ');
      const facts = (an?.hard_facts || []).slice(0, 3).map((f) => `• ${f}`).join('\n');
      const linkedin_post = [
        `I ran "${art.original_title}" (${art.source_name}) through an NLP de-spin analyzer to separate the actual body facts from headline framing.`,
        '',
        `• Headline Spin Score: ${spin}/100 (${spin >= 65 ? 'Heavy Clickbait' : spin >= 35 ? 'Framed' : 'Grounded'})`,
        `• Signal Type: ${sig.toUpperCase()}`,
        `• What the full text actually says: ${an ? an.core_message : art.raw_text.slice(0, 260)}`,
        facts ? `\nKey Verifiable Facts:\n${facts}` : '',
        an?.spin_explanation ? `\nFraming Note: ${an.spin_explanation}` : '',
        '',
        'Next step: feeding these stakeholder signals into a game-theory bargaining arena to test outcome probabilities.',
        '',
        '#NLP #GameTheory #MediaLiteracy #StrategicAnalysis',
      ]
        .filter(Boolean)
        .join('\n');

      return {
        title: `De-Spin Post — ${art.source_name}`,
        drafts: {
          linkedin_post,
          short_post: `Headline vs. Full Text (${art.source_name} · Spin ${spin}/100):\n\nHeadline: "${art.original_title}"\nActual core message: ${an ? an.core_message : ''}\n\n#NLP #GameTheory`,
          markdown_report: `# De-Spin Report: ${art.original_title}\n\n- **Source:** ${art.source_name}\n- **Headline Spin:** ${spin}/100\n- **Signal Type:** ${sig}\n\n## Core Message\n${an ? an.core_message : art.raw_text}\n\n## Spin Explanation\n${an?.spin_explanation || '—'}\n`,
          provider_used: an?.provider_used || 'de-spin',
        },
      };
    };
  const scenarioActors = activeScenarioDetail?.actors || [];
  const clusters = clustersData?.clusters || [];
  const clusteredSet = new Set(clustersData?.clustered_article_ids || []);
  const visibleArticles =
    feedViewMode === 'clustered'
      ? articles.filter((a) => !clusteredSet.has(a.id))
      : articles;

  const handleRebuildClusters = async (newThreshold) => {
    const th = newThreshold ?? clusterSensitivity;
    setClusterSensitivity(th);
    setBusy(true);
    try {
      const res = await api.rebuildClusters(th);
      onClustersUpdated(res);
      onNotify(
        `Grouped ${res.clustered_article_ids.length} articles into ${res.clusters.length} multi-source cluster(s).`
      );
    } catch (err) {
      onNotify(`Error: ${err.message}`);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="reader-layout">
      {/* Left Sidebar: Ingestion & Feeds */}
      <div style={{ display: 'grid', gap: 18 }}>
        <div className="card">
          <div style={{ display: 'flex', gap: 6, marginBottom: 14 }}>
            {[
              { id: 'paste', label: 'Paste', icon: FileText },
              { id: 'url', label: 'URL', icon: Link2 },
              { id: 'rss', label: 'RSS', icon: Rss },
            ].map((t) => {
              const Icon = t.icon;
              return (
                <button
                  key={t.id}
                  onClick={() => setIngestTab(t.id)}
                  className={ingestTab === t.id ? 'btn btn-primary' : 'btn btn-secondary'}
                  style={{ flex: 1, padding: '7px 6px', fontSize: 12, whiteSpace: 'nowrap' }}
                >
                  <Icon size={13} />
                  {t.label}
                </button>
              );
            })}
          </div>

          {ingestTab === 'paste' && (
            <form onSubmit={handlePasteSubmit} style={{ display: 'grid', gap: 10 }}>
              <div style={{ fontSize: 12, color: 'var(--text-secondary)', lineHeight: 1.45 }}>
                Paste any LinkedIn hot take, blog post, or newsletter body to test headline-vs-body de-spin.
              </div>
              <div>
                <label className="label">Headline / Hook</label>
                <input
                  className="input"
                  value={pasteTitle}
                  onChange={(e) => setPasteTitle(e.target.value)}
                  placeholder="e.g. BREAKING: AI regulation just killed startups..."
                  required
                />
              </div>
              <div>
                <label className="label">Source Label</label>
                <input
                  className="input"
                  value={pasteSource}
                  onChange={(e) => setPasteSource(e.target.value)}
                />
              </div>
              <div>
                <label className="label">Full Body Text</label>
                <textarea
                  className="textarea"
                  value={pasteText}
                  onChange={(e) => setPasteText(e.target.value)}
                  placeholder="Paste the complete text here so NLP reads past the headline..."
                  required
                />
              </div>
              <button className="btn btn-primary" disabled={busy}>
                <Sparkles size={14} />
                {busy ? 'Analyzing...' : 'De-Spin & Extract Signals'}
              </button>
            </form>
          )}

          {ingestTab === 'url' && (
            <form onSubmit={handleUrlSubmit} style={{ display: 'grid', gap: 10 }}>
              <div style={{ fontSize: 12, color: 'var(--text-secondary)', lineHeight: 1.45 }}>
                Extracts the full article body via <span className="mono">trafilatura</span> (works best on blogs, Substacks, and open sites).
              </div>
              <div>
                <label className="label">Article URL</label>
                <input
                  className="input mono"
                  value={urlInput}
                  onChange={(e) => setUrlInput(e.target.value)}
                  placeholder="https://..."
                  required
                />
              </div>
              <div>
                <label className="label">Source Name (optional)</label>
                <input
                  className="input"
                  value={urlSource}
                  onChange={(e) => setUrlSource(e.target.value)}
                  placeholder="Auto-detected from domain"
                />
              </div>
              <button className="btn btn-primary" disabled={busy}>
                <Link2 size={14} />
                {busy ? 'Fetching...' : 'Fetch Full Text & De-Spin'}
              </button>
            </form>
          )}

          {ingestTab === 'rss' && (
            <div style={{ display: 'grid', gap: 12 }}>
              <button
                className="btn btn-primary"
                style={{ width: '100%' }}
                onClick={handleFetchFeeds}
                disabled={busy || feeds.length === 0}
              >
                <RefreshCw size={14} />
                {busy ? 'Fetching Full Text...' : `Fetch & De-Spin All (${feeds.length} feeds)`}
              </button>

              <div className="divider" />

              <form onSubmit={handleAddFeed} style={{ display: 'grid', gap: 8 }}>
                <label className="label" style={{ marginBottom: 0 }}>
                  Add RSS Feed or Site URL (Auto-Discovers RSS)
                </label>
                <input
                  className="input mono"
                  value={feedUrl}
                  onChange={(e) => setFeedUrl(e.target.value)}
                  placeholder="dnevnik.bg or https://offnews.bg/rss/all"
                  required
                />
                <input
                  className="input"
                  value={feedName}
                  onChange={(e) => setFeedName(e.target.value)}
                  placeholder="Optional name (auto-detected if blank)"
                />
                <div style={{ display: 'flex', gap: 8 }}>
                  <select
                    className="select"
                    value={feedTier}
                    onChange={(e) => setFeedTier(e.target.value)}
                  >
                    <option value="context">Context (Long-form Blog)</option>
                    <option value="pulse">Pulse (Social / Fast)</option>
                    <option value="anchor">Anchor (Primary Docs)</option>
                  </select>
                  <button className="btn btn-secondary" disabled={busy}>
                    <Plus size={14} /> Add
                  </button>
                </div>
              </form>

              <div style={{ display: 'grid', gap: 8, marginTop: 4 }}>
                {feeds.map((f) => {
                  const pct = Math.round(f.credibility_score * 100);
                  const cColor =
                    pct >= 75 ? 'var(--emerald)' : pct >= 52 ? 'var(--amber)' : 'var(--rose)';
                  const cLabel =
                    pct >= 75 ? 'High-Signal' : pct >= 52 ? 'Mixed' : 'High-Spin Risk';
                  return (
                    <div
                      key={f.id}
                      className="card-elevated"
                      style={{ padding: '10px 12px', display: 'grid', gap: 7 }}
                    >
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
                        <div style={{ minWidth: 0 }}>
                          <div style={{ fontSize: 12.5, fontWeight: 600, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
                            {f.name}
                          </div>
                          <div style={{ fontSize: 11, color: 'var(--text-muted)' }}>
                            Tier: {f.source_tier}
                          </div>
                        </div>
                        <div style={{ display: 'flex', alignItems: 'center', gap: 2 }}>
                          <button
                            className="btn btn-ghost"
                            disabled={busy}
                            onClick={() => handleFetchSingleFeed(f)}
                            title="Fetch latest articles from this feed now"
                          >
                            <RefreshCw size={13} />
                          </button>
                          <button
                            className="btn btn-ghost"
                            onClick={async () => {
                              await api.deleteFeed(f.id);
                              onRefreshAll();
                            }}
                            title="Remove feed"
                          >
                            <Trash2 size={13} />
                          </button>
                        </div>
                      </div>
                      <div>
                        <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 10.5, marginBottom: 3 }}>
                          <span style={{ color: 'var(--text-secondary)' }}>Source Trust ({cLabel})</span>
                          <span className="mono" style={{ color: cColor, fontWeight: 700 }}>{pct}%</span>
                        </div>
                        <div className="spin-meter-track" style={{ height: 5 }}>
                          <div className="spin-meter-fill" style={{ width: `${pct}%`, background: cColor }} />
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Main Column: De-Spun Article Stream */}
      <div style={{ display: 'grid', gap: 16 }}>
        <div
          style={{
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            flexWrap: 'wrap',
            gap: 12,
          }}
        >
          <div>
            <h2 style={{ margin: 0, fontSize: 18 }}>De-Spun Intelligence Feed</h2>
            <p style={{ margin: '3px 0 0', fontSize: 12.5, color: 'var(--text-muted)' }}>
              Multi-source story clustering, cross-outlet spin contrast & echo-chamber filtering.
            </p>
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
            <div className="nav-pills" style={{ padding: 3 }}>
              <button
                type="button"
                className={`nav-pill ${feedViewMode === 'clustered' ? 'active' : ''}`}
                style={{ padding: '6px 12px', fontSize: 12 }}
                onClick={() => setFeedViewMode('clustered')}
              >
                <Layers size={13} />
                <span>Story Clusters ({clusters.length})</span>
              </button>
              <button
                type="button"
                className={`nav-pill ${feedViewMode === 'all' ? 'active' : ''}`}
                style={{ padding: '6px 12px', fontSize: 12 }}
                onClick={() => setFeedViewMode('all')}
              >
                <span>All Items ({articles.length})</span>
              </button>
              <button
                type="button"
                className={`nav-pill ${feedViewMode === 'sources' ? 'active' : ''}`}
                style={{ padding: '6px 12px', fontSize: 12 }}
                onClick={() => setFeedViewMode('sources')}
              >
                <Award size={13} />
                <span>Source Track Record ({scorecards.length})</span>
              </button>
            </div>

            {feedViewMode === 'clustered' && (
              <select
                className="select"
                style={{ width: 'auto', padding: '6px 10px', fontSize: 12 }}
                value={clusterSensitivity}
                onChange={(e) => handleRebuildClusters(Number(e.target.value))}
                title="Clustering similarity threshold"
              >
                <option value={0.09}>Broad Topic Grouping</option>
                <option value={0.13}>Balanced Event Match</option>
                <option value={0.24}>Strict Near-Exact Match</option>
              </select>
            )}
          </div>
        </div>

        {feedViewMode === 'sources' && <SourceScorecardView scorecards={scorecards} />}

        {feedViewMode === 'clustered' && clusters.length > 0 && (
          <div style={{ display: 'grid', gap: 16 }}>
            {clusters.map((cl) => (
              <ClusterCard
                key={cl.id}
                cluster={cl}
                credibilityBySource={credibilityBySource}
                scenarios={scenarios}
                onRefreshAll={onRefreshAll}
                onAppliedToScenario={onAppliedToScenario}
                onSpawnedScenario={onSpawnedScenario}
                onNotify={onNotify}
              />
            ))}
          </div>
        )}

        {feedViewMode === 'clustered' && clusters.length > 0 && visibleArticles.length > 0 && (
          <div
            style={{
              fontSize: 12,
              fontWeight: 600,
              color: 'var(--text-muted)',
              letterSpacing: '0.05em',
              textTransform: 'uppercase',
              marginTop: 6,
            }}
          >
            Standalone Single-Source Items ({visibleArticles.length})
          </div>
        )}

        {feedViewMode !== 'sources' && (
        <AnimatePresence>
          {visibleArticles.map((art, idx) => {
            const an = art.analysis;
            const divScore = an?.headline_divergence_score ?? 0;
            const spinColor =
              divScore >= 65 ? 'var(--rose)' : divScore >= 35 ? 'var(--amber)' : 'var(--emerald)';
            const spinWord =
              divScore >= 65 ? 'Clickbait' : divScore >= 35 ? 'Framed' : 'Grounded';
            const srcTrust = credibilityBySource[(art.source_name || '').toLowerCase()];
            const trustColor = srcTrust
              ? srcTrust.credibility_pct >= 75
                ? 'var(--emerald)'
                : srcTrust.credibility_pct >= 52
                ? 'var(--amber)'
                : 'var(--rose)'
              : null;
            const isExpanded = expandedId === art.id;
            const isApplying = applyTarget === art.id;

            return (
              <motion.article
                key={art.id}
                layout
                initial={{ opacity: 0, y: 14 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -10 }}
                transition={{ duration: 0.25, delay: Math.min(idx * 0.04, 0.2) }}
                className="card"
              >
                {/* Header Metadata */}
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10, marginBottom: 12 }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap', maxWidth: '100%' }}>
                    <span
                      className="badge badge-neutral"
                      style={{ maxWidth: 260, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}
                      title={art.source_name}
                    >
                      {art.source_name}
                    </span>
                    {srcTrust?.analyzed_count > 0 && (
                      <button
                        type="button"
                        onClick={() => setFeedViewMode('sources')}
                        className="badge mono"
                        style={{
                          cursor: 'pointer',
                          background: `${trustColor}1a`,
                          color: trustColor,
                          border: `1px solid ${trustColor}55`,
                        }}
                        title="Click to inspect full Source Credibility Track Record"
                      >
                        Trust {srcTrust.credibility_pct}%
                      </button>
                    )}
                    {an?.detected_language && (
                      <span className="badge badge-neutral mono" title="Detected source language">
                        <Globe size={11} /> {an.detected_language.toUpperCase()}
                      </span>
                    )}
                    {an && <SignalBadge type={an.signal_type} />}
                    {an && !an.rule_based && (
                      <span className="mono" style={{ fontSize: 11, color: 'var(--text-muted)' }}>
                        {an.provider_used}
                      </span>
                    )}
                    {an?.rule_based && (
                      <span className="badge badge-mixed" title="Made by fixed text rules, not by an LLM">
                        Rule-based · not used in forecasts
                      </span>
                    )}
                  </div>

                  <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}>
                    <button
                      className="btn btn-ghost"
                      style={{ fontSize: 12 }}
                      onClick={() => handleReanalyze(art.id)}
                      disabled={busy || spawningId !== null}
                      title="Re-run De-Spin NLP with current LLM"
                    >
                      <RefreshCw size={13} /> {an && !an.rule_based ? 'Re-analyze' : 'Analyze with LLM'}
                    </button>
                    {!an && (
                      <button
                        className="btn btn-ghost"
                        style={{ fontSize: 12 }}
                        onClick={() => handleAnalyzeWithRules(art.id)}
                        disabled={busy || spawningId !== null}
                        title="Quick reading aid made by fixed text rules. Never used in forecasts."
                      >
                        Rule-based reading
                      </button>
                    )}
                    <button
                      className="btn btn-primary"
                      style={{ fontSize: 12, padding: '6px 11px' }}
                      onClick={() => handleSpawnScenario(art)}
                      disabled={busy || spawningId !== null}
                      title="Set a question, then let the LLM rate the players several times"
                    >
                      <Wand2 size={13} />
                      {spawningId === art.id ? 'Generating Arena...' : 'Spawn Scenario'}
                    </button>
                    <button
                      className="btn btn-secondary"
                      style={{ fontSize: 12, padding: '6px 11px' }}
                      onClick={() => {
                        setApplyTarget(isApplying ? null : art.id);
                        setSelectedScenarioId(scenarios[0]?.id || '');
                        setSelectedActorName('');
                        setManualDelta(0);
                      }}
                      disabled={!an || an.rule_based}
                      title={!an || an.rule_based ? 'Needs an LLM analysis first' : undefined}
                    >
                      Apply <ArrowRight size={13} />
                    </button>
                    <button
                      className="btn btn-ghost"
                      style={{ fontSize: 12 }}
                      onClick={() => setShareDraftModal(buildArticleShareDrafts(art))}
                      disabled={!an || an.rule_based}
                      title="Export De-Spin analysis as a LinkedIn post"
                    >
                      <Share2 size={13} /> Post
                    </button>
                    <button
                      className="btn btn-ghost"
                      style={{ padding: '6px 7px' }}
                      onClick={() => handleDeleteArticle(art.id)}
                      title="Delete article"
                    >
                      <Trash2 size={13} />
                    </button>
                  </div>
                </div>

                {art.analysis_error && (
                  <div style={{ marginBottom: 12, fontSize: 12.5, color: 'var(--rose)' }}>
                    LLM analysis failed: {art.analysis_error}
                  </div>
                )}

                {/* Extracted Core Message (De-Spun Primary Content) */}
                <div
                  className="card-elevated"
                  style={{
                    borderLeft: `3px solid ${an ? spinColor : 'var(--border)'}`,
                    marginBottom: 12,
                  }}
                >
                  <div style={{ fontSize: 11, fontWeight: 700, letterSpacing: '0.06em', color: 'var(--accent)', textTransform: 'uppercase', marginBottom: 6 }}>
                    {an ? (an.rule_based ? 'Rule-Based Excerpt' : 'De-Spun Core Message (from full body)') : 'Original Text (not analyzed)'}
                  </div>
                  <p style={{ margin: 0, fontSize: 14.5, lineHeight: 1.55, color: 'var(--text-primary)', fontWeight: 500 }}>
                    {an ? an.core_message : art.raw_text.slice(0, 260)}
                  </p>
                </div>

                {/* Original Headline vs Spin Meter */}
                <div style={{ display: 'grid', gridTemplateColumns: 'minmax(0, 1fr) 170px', gap: 14, alignItems: 'center', marginBottom: 12 }}>
                  <div>
                    <div style={{ fontSize: 11, color: 'var(--text-muted)', marginBottom: 3 }}>
                      ORIGINAL HEADLINE
                    </div>
                    <div
                      style={{
                        fontSize: 13,
                        color: 'var(--text-secondary)',
                        textDecoration: divScore >= 65 ? 'line-through' : 'none',
                        opacity: divScore >= 65 ? 0.78 : 0.95,
                      }}
                    >
                      “{art.original_title}”
                    </div>
                    {an && (
                      <div style={{ fontSize: 12, color: 'var(--text-muted)', marginTop: 4 }}>
                        {an.spin_explanation}
                      </div>
                    )}
                  </div>

                  {an && (
                  <div style={{ minWidth: 185 }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 11, marginBottom: 5 }}>
                      <span style={{ color: 'var(--text-muted)' }}>Headline Spin ({spinWord})</span>
                      <span className="mono" style={{ color: spinColor, fontWeight: 700 }}>
                        {divScore}/100
                      </span>
                    </div>
                    <div className="spin-meter-track">
                      <motion.div
                        className="spin-meter-fill"
                        initial={{ width: 0 }}
                        animate={{ width: `${divScore}%` }}
                        transition={{ duration: 0.5 }}
                        style={{ background: spinColor }}
                      />
                    </div>
                    <div className="mono" style={{ display: 'flex', justifyContent: 'space-between', fontSize: 9.5, color: 'var(--text-muted)', marginTop: 3 }}>
                      <span>0 Honest</span>
                      <span>100 Clickbait</span>
                    </div>
                  </div>
                  )}
                </div>

                {/* Apply to Scenario Drawer */}
                <AnimatePresence>
                  {isApplying && (
                    <motion.div
                      initial={{ opacity: 0, height: 0 }}
                      animate={{ opacity: 1, height: 'auto' }}
                      exit={{ opacity: 0, height: 0 }}
                      style={{ overflow: 'hidden', marginBottom: 12 }}
                    >
                      <div
                        className="card-elevated"
                        style={{ borderColor: 'rgba(56, 189, 248, 0.4)', display: 'grid', gap: 10 }}
                      >
                        <div style={{ fontSize: 12.5, fontWeight: 600 }}>
                          Push Evidence into Game-Theory Scenario
                        </div>
                        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10 }}>
                          <div>
                            <label className="label">Target Scenario</label>
                            <select
                              className="select"
                              value={selectedScenarioId}
                              onChange={(e) => setSelectedScenarioId(e.target.value)}
                            >
                              {scenarios.map((s) => (
                                <option key={s.id} value={s.id}>
                                  {s.title}
                                </option>
                              ))}
                            </select>
                          </div>
                          <div>
                            <label className="label">Target Actor (auto-match or override)</label>
                            <select
                              className="select"
                              value={selectedActorName}
                              onChange={(e) => setSelectedActorName(e.target.value)}
                            >
                              <option value="">Auto-match from NLP extraction</option>
                              {scenarioActors.map((ac) => (
                                <option key={ac.id} value={ac.name}>
                                  {ac.name} (pos {ac.position})
                                </option>
                              ))}
                            </select>
                          </div>
                        </div>

                        {selectedActorName && (
                          <div>
                            <label className="label">
                              Manual Position Shift: <span className="mono">{manualDelta >= 0 ? `+${manualDelta}` : manualDelta}</span> pts
                              <span style={{ color: 'var(--text-muted)', fontWeight: 400 }}>
                                {' '}
                                (automatically damped if signal is cheap talk)
                              </span>
                            </label>
                            <input
                              type="range"
                              min="-20"
                              max="20"
                              step="1"
                              value={manualDelta}
                              onChange={(e) => setManualDelta(Number(e.target.value))}
                            />
                          </div>
                        )}

                        <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
                          <button className="btn btn-ghost" onClick={() => setApplyTarget(null)}>
                            Cancel
                          </button>
                          <button
                            className="btn btn-primary"
                            disabled={busy}
                            onClick={() => handleApplyArticle(art)}
                          >
                            Apply & Re-Solve Equilibrium
                          </button>
                        </div>
                      </div>
                    </motion.div>
                  )}
                </AnimatePresence>

                {/* Expandable Deep Evidence Breakdown */}
                {an && (
                <button
                  className="btn btn-ghost"
                  style={{ fontSize: 12, padding: '4px 6px' }}
                  onClick={() => setExpandedId(isExpanded ? null : art.id)}
                >
                  {isExpanded ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
                  {isExpanded ? 'Hide Hard Facts, Cheap Talk & Raw Body' : 'Inspect Hard Facts, Cheap Talk & Extracted Actors'}
                </button>
                )}

                <AnimatePresence>
                  {isExpanded && an && (
                    <motion.div
                      initial={{ opacity: 0, height: 0 }}
                      animate={{ opacity: 1, height: 'auto' }}
                      exit={{ opacity: 0, height: 0 }}
                      style={{ overflow: 'hidden', marginTop: 12 }}
                    >
                      <div className="grid-2" style={{ marginBottom: 12 }}>
                        <div className="card-elevated">
                          <div style={{ fontSize: 11.5, fontWeight: 700, color: 'var(--emerald)', marginBottom: 6 }}>
                            HARD FACTS / COSTLY ACTIONS
                          </div>
                          <ul style={{ margin: 0, paddingLeft: 16, fontSize: 12.5, color: 'var(--text-secondary)', display: 'grid', gap: 5 }}>
                            {(an.hard_facts.length ? an.hard_facts : ['None identified']).map((f, i) => (
                              <li key={i}>{f}</li>
                            ))}
                          </ul>
                        </div>

                        <div className="card-elevated">
                          <div style={{ fontSize: 11.5, fontWeight: 700, color: 'var(--rose)', marginBottom: 6 }}>
                            CHEAP TALK / HYPE / FRAMING
                          </div>
                          <ul style={{ margin: 0, paddingLeft: 16, fontSize: 12.5, color: 'var(--text-secondary)', display: 'grid', gap: 5 }}>
                            {(an.cheap_talk.length ? an.cheap_talk : ['Minimal rhetoric detected']).map((c, i) => (
                              <li key={i}>{c}</li>
                            ))}
                          </ul>
                        </div>
                      </div>

                      {an.extracted_actors?.length > 0 && (
                        <div className="card-elevated" style={{ marginBottom: 12 }}>
                          <div style={{ fontSize: 11.5, fontWeight: 700, color: 'var(--accent)', marginBottom: 6 }}>
                            EXTRACTED STAKEHOLDER SHIFTS
                          </div>
                          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
                            {an.extracted_actors.map((ea, i) => (
                              <div key={i} className="badge badge-neutral" style={{ textTransform: 'none', padding: '6px 10px' }}>
                                <strong>{ea.actor}</strong>: {ea.position_delta >= 0 ? `+${ea.position_delta}` : ea.position_delta} pos · {ea.stance_summary}
                              </div>
                            ))}
                          </div>
                        </div>
                      )}

                      <div className="card-elevated">
                        <div style={{ fontSize: 11, fontWeight: 700, color: 'var(--text-muted)', marginBottom: 6 }}>
                          EXTRACTED FULL TEXT
                        </div>
                        <p style={{ margin: 0, fontSize: 12, lineHeight: 1.6, color: 'var(--text-secondary)', maxHeight: 180, overflowY: 'auto' }}>
                          {art.raw_text}
                        </p>
                      </div>
                    </motion.div>
                  )}
                </AnimatePresence>
              </motion.article>
            );
          })}
        </AnimatePresence>
        )}
      </div>
      <AnimatePresence>
        {questionArticle && (
          <QuestionDialog
            article={questionArticle}
            onClose={() => setQuestionArticle(null)}
            onStarted={(id) => {
              setQuestionArticle(null);
              onRunsStarted(id);
            }}
            onNotify={onNotify}
          />
        )}
      </AnimatePresence>
      <AnimatePresence>
        {shareDraftModal && (
          <ReportExportModal
            mode="article"
            title={shareDraftModal.title}
            initialDrafts={shareDraftModal.drafts}
            onClose={() => setShareDraftModal(null)}
            onNotify={onNotify}
          />
        )}
      </AnimatePresence>
    </div>
  );
}
