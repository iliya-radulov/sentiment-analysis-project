import { demoApi } from './demoEngine';

const BASE = '/api';
export const IS_DEMO_MODE = import.meta.env.VITE_DEMO_MODE === 'true';

async function request(path, options = {}) {
  const resp = await fetch(`${BASE}${path}`, {
    headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
    ...options,
  });
  if (!resp.ok) {
    let detail = `Request failed (${resp.status})`;
    try {
      const err = await resp.json();
      detail = err.detail || detail;
    } catch {
      // ignore
    }
    throw new Error(detail);
  }
  return resp.json();
}

const liveApi = {
  getHealth: () => request('/health'),
  getLLMSettings: () => request('/settings/llm'),
  updateLLMSettings: (payload) =>
    request('/settings/llm', { method: 'PUT', body: JSON.stringify(payload) }),

  testLLM: () => request('/settings/llm/test', { method: 'POST' }),

  listFeeds: () => request('/feeds'),
  getSourceScorecards: () => request('/sources/scorecard'),
  createFeed: (payload) =>
    request('/feeds', { method: 'POST', body: JSON.stringify(payload) }),
  deleteFeed: (id) => request(`/feeds/${id}`, { method: 'DELETE' }),
  fetchAllFeeds: (limitPerFeed = 3) =>
    request(`/feeds/fetch?limit_per_feed=${limitPerFeed}&auto_analyze=true`, {
      method: 'POST',
    }),
  fetchSingleFeed: (feedId, limitPerFeed = 3) =>
    request(`/feeds/fetch?feed_id=${feedId}&limit_per_feed=${limitPerFeed}&auto_analyze=true`, {
      method: 'POST',
    }),

  listArticles: () => request('/articles'),
  ingestUrl: (payload) =>
    request('/articles/ingest-url', { method: 'POST', body: JSON.stringify(payload) }),
  ingestPaste: (payload) =>
    request('/articles/ingest-paste', { method: 'POST', body: JSON.stringify(payload) }),
  reanalyzeArticle: (id) =>
    request(`/articles/${id}/analyze`, { method: 'POST' }),
  analyzeWithRules: (id) =>
    request(`/articles/${id}/analyze-rules`, { method: 'POST' }),
  deleteArticle: (id) => request(`/articles/${id}`, { method: 'DELETE' }),

  listClusters: () => request('/clusters'),
  rebuildClusters: (threshold = 0.13) =>
    request(`/clusters/rebuild?threshold=${threshold}`, { method: 'POST' }),
  synthesizeCluster: (id) =>
    request(`/clusters/${id}/synthesize`, { method: 'POST' }),
  createScenarioFromCluster: (id) =>
    request(`/scenarios/from-cluster/${id}`, { method: 'POST' }),
  applyClusterToScenario: (scenarioId, clusterId) =>
    request(`/scenarios/${scenarioId}/apply-cluster/${clusterId}`, {
      method: 'POST',
    }),

  proposeQuestion: (articleId) =>
    request(`/articles/${articleId}/propose-question`, { method: 'POST' }),
  listBatches: () => request('/batches'),
  getBatch: (id) => request(`/batches/${id}`),
  startBatch: (payload) =>
    request('/batches', { method: 'POST', body: JSON.stringify(payload) }),
  cancelBatch: (id) => request(`/batches/${id}/cancel`, { method: 'POST' }),
  deleteBatch: (id) => request(`/batches/${id}`, { method: 'DELETE' }),
  createScenarioFromBatch: (id) =>
    request(`/batches/${id}/scenario`, { method: 'POST' }),

  listScenarios: () => request('/scenarios'),
  createScenario: (payload) =>
    request('/scenarios', { method: 'POST', body: JSON.stringify(payload) }),
  createScenarioFromArticle: (articleId) =>
    request(`/scenarios/from-article/${articleId}`, { method: 'POST' }),
  deleteScenario: (id) => request(`/scenarios/${id}`, { method: 'DELETE' }),
  getScenarioDetail: (id) => request(`/scenarios/${id}`),
  updateBaseRate: (scenarioId, payload) =>
    request(`/scenarios/${scenarioId}/base-rate`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  addActor: (scenarioId, payload) =>
    request(`/scenarios/${scenarioId}/actors`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  updateActor: (actorId, payload) =>
    request(`/actors/${actorId}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  deleteActor: (actorId) => request(`/actors/${actorId}`, { method: 'DELETE' }),
  applyArticleToScenario: (scenarioId, payload) =>
    request(`/scenarios/${scenarioId}/apply-article`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  runForecast: (scenarioId) =>
    request(`/scenarios/${scenarioId}/forecast`, { method: 'POST' }),
  exportScenarioReport: (scenarioId, polishWithLlm = false) =>
    request(
      `/scenarios/${scenarioId}/export-report?polish_with_llm=${polishWithLlm}`,
      { method: 'POST' }
    ),
  resolveScenario: (scenarioId, payload) =>
    request(`/scenarios/${scenarioId}/resolve`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  reopenScenario: (scenarioId) =>
    request(`/scenarios/${scenarioId}/reopen`, { method: 'POST' }),
  getScoreboard: () => request('/scoreboard'),
};

export const api = IS_DEMO_MODE ? demoApi : liveApi;
