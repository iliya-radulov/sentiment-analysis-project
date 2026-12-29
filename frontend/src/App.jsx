import React, { useCallback, useEffect, useState } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { Radar, Newspaper, Sliders, Cpu, HelpCircle, Trophy } from 'lucide-react';
import { api, IS_DEMO_MODE } from './api';
import ReaderView from './components/ReaderView';
import ArenaView from './components/ArenaView';
import ScoreboardView from './components/ScoreboardView';
import SettingsModal from './components/SettingsModal';
import ManualModal from './components/ManualModal';

export default function App() {
  const [tab, setTab] = useState('arena'); // 'arena' | 'reader'
  const [llmStatus, setLlmStatus] = useState(null);
  const [feeds, setFeeds] = useState([]);
  const [articles, setArticles] = useState([]);
  const [clustersData, setClustersData] = useState({ clusters: [], clustered_article_ids: [] });
  const [scorecards, setScorecards] = useState([]);
  const [scoreboard, setScoreboard] = useState(null);
  const [scenarios, setScenarios] = useState([]);
  const [activeScenarioId, setActiveScenarioId] = useState(null);
  const [scenarioDetail, setScenarioDetail] = useState(null);
  const [showSettings, setShowSettings] = useState(false);
  const [showManual, setShowManual] = useState(false);
  const [toast, setToast] = useState('');

  const notify = useCallback((msg) => {
    setToast(msg);
    setTimeout(() => setToast((cur) => (cur === msg ? '' : cur)), 4200);
  }, []);

  const loadScenarioDetail = useCallback(async (id) => {
    if (!id) return;
    const detail = await api.getScenarioDetail(id);
    setScenarioDetail(detail);
  }, []);

  const loadAll = useCallback(async () => {
    try {
      const [health, feedList, articleList, clusterResp, scorecardList, scoreboardResp, scenarioList] = await Promise.all([
        api.getHealth(),
        api.listFeeds(),
        api.listArticles(),
        api.listClusters(),
        api.getSourceScorecards(),
        api.getScoreboard(),
        api.listScenarios(),
      ]);
      setLlmStatus(health.llm);
      setFeeds(feedList);
      setArticles(articleList);
      setClustersData(clusterResp);
      setScorecards(scorecardList);
      setScoreboard(scoreboardResp);
      setScenarios(scenarioList);

      const targetId = activeScenarioId || scenarioList[0]?.id;
      if (targetId) {
        setActiveScenarioId(targetId);
        await loadScenarioDetail(targetId);
      }
    } catch (err) {
      notify(`Backend unreachable: ${err.message}`);
    }
  }, [activeScenarioId, loadScenarioDetail, notify]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const handleSelectScenario = async (id) => {
    setActiveScenarioId(id);
    await loadScenarioDetail(id);
  };

  const handleAppliedToScenario = async (sid) => {
    setActiveScenarioId(sid);
    await loadAll();
    await loadScenarioDetail(sid);
    setTab('arena');
  };

  const handleScenarioDeleted = async () => {
    const scenarioList = await api.listScenarios();
    setScenarios(scenarioList);
    const nextId = scenarioList[0]?.id || null;
    setActiveScenarioId(nextId);
    if (nextId) {
      await loadScenarioDetail(nextId);
    } else {
      setScenarioDetail(null);
    }
  };

  const providerLabel = llmStatus
    ? llmStatus.active_provider === 'demo'
      ? 'Interactive Portfolio Demo'
      : llmStatus.active_ready
      ? llmStatus.active_provider === 'ollama'
        ? `Ollama (${llmStatus.ollama.selected_model})`
        : `API (${llmStatus.api.model})`
      : 'Local Fallback (Start Ollama)'
    : 'Connecting...';

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand">
          <div className="brand-icon">
            <Radar size={20} />
          </div>
          <div>
            <div className="brand-title">SignalGame</div>
            <div className="brand-sub">De-Spin Reader · Game-Theory Forecaster</div>
          </div>
        </div>

        <nav className="nav-pills">
          {[
            { id: 'arena', label: 'Strategic Arena', icon: Radar },
            { id: 'reader', label: 'De-Spin Reader', icon: Newspaper },
            {
              id: 'scoreboard',
              label: scoreboard?.resolved_count
                ? `Scoreboard (${scoreboard.resolved_count})`
                : 'Scoreboard',
              icon: Trophy,
            },
          ].map((item) => {
            const Icon = item.icon;
            const active = tab === item.id;
            return (
              <button
                key={item.id}
                className={`nav-pill ${active ? 'active' : ''}`}
                onClick={() => setTab(item.id)}
              >
                {active && (
                  <motion.div
                    layoutId="active-nav-pill"
                    className="nav-pill-bg"
                    transition={{ type: 'spring', stiffness: 420, damping: 32 }}
                  />
                )}
                <Icon size={15} />
                <span>{item.label}</span>
              </button>
            );
          })}
        </nav>

        <div className="topbar-right">
          {IS_DEMO_MODE && (
            <a
              href="../signal-game.html"
              className="status-chip"
              style={{ textDecoration: 'none' }}
              title="Back to SignalGame portfolio write-up"
            >
              <span>← Write-up</span>
            </a>
          )}
          <button
            className="status-chip"
            onClick={() => setShowManual(true)}
            title="Open Quick User Guide"
          >
            <HelpCircle size={14} color="var(--accent)" />
            <span>Guide</span>
          </button>
          <button className="status-chip" onClick={() => setShowSettings(true)}>
            <span className={`dot ${llmStatus?.active_ready ? 'ok' : 'warn'}`} />
            <Cpu size={13} />
            <span className="mono">{providerLabel}</span>
            <Sliders size={13} style={{ opacity: 0.7 }} />
          </button>
        </div>
      </header>

      <AnimatePresence mode="wait">
        {tab === 'arena' ? (
          <motion.main
            key="arena"
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -8 }}
            transition={{ duration: 0.2 }}
          >
            <ArenaView
              scenarios={scenarios}
              detail={scenarioDetail}
              onSelectScenario={handleSelectScenario}
              onReloadDetail={loadScenarioDetail}
              onScenarioCreated={async (sid) => {
                await loadAll();
                await handleSelectScenario(sid);
              }}
              onScenarioDeleted={handleScenarioDeleted}
              onRefreshAll={loadAll}
              onNotify={notify}
            />
          </motion.main>
        ) : tab === 'reader' ? (
          <motion.main
            key="reader"
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -8 }}
            transition={{ duration: 0.2 }}
          >
            <ReaderView
              feeds={feeds}
              articles={articles}
              clustersData={clustersData}
              scorecards={scorecards}
              scenarios={scenarios}
              activeScenarioDetail={scenarioDetail}
              onClustersUpdated={(next) => setClustersData(next)}
              onRefreshAll={loadAll}
              onAppliedToScenario={handleAppliedToScenario}
              onSpawnedScenario={handleAppliedToScenario}
              onNotify={notify}
            />
          </motion.main>
        ) : (
          <motion.main
            key="scoreboard"
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -8 }}
            transition={{ duration: 0.2 }}
          >
            <ScoreboardView
              scoreboard={scoreboard}
              scenarios={scenarios}
              onOpenScenario={async (sid) => {
                await handleSelectScenario(sid);
                setTab('arena');
              }}
              onRefreshAll={loadAll}
              onNotify={notify}
            />
          </motion.main>
        )}
      </AnimatePresence>

      <AnimatePresence>
        {showManual && <ManualModal onClose={() => setShowManual(false)} />}
      </AnimatePresence>

      <AnimatePresence>
        {showSettings && (
          <SettingsModal
            status={llmStatus}
            onClose={() => setShowSettings(false)}
            onSaved={(updated) => {
              setLlmStatus(updated);
              notify('LLM provider settings updated.');
            }}
          />
        )}
      </AnimatePresence>

      <AnimatePresence>
        {toast && (
          <motion.div
            className="toast"
            initial={{ opacity: 0, y: 16 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: 12 }}
          >
            {toast}
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
