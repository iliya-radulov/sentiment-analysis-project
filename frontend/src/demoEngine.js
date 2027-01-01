// Self-contained client-side engine for Static Portfolio Demo Mode (VITE_DEMO_MODE=true).
// Runs real 6-round Spatial Bargaining, 2x2 Nash Equilibrium, Brier Scoring,
// Heuristic De-Spin, and LinkedIn Report Export directly in the browser with $0 backend hosting.

function clamp(v, lo, hi) {
  return Math.max(lo, Math.min(hi, Number(v)));
}

function sigmoid(x) {
  const c = clamp(x, -30, 30);
  return 1 / (1 + Math.exp(-c));
}

function weightedMedian(values, weights) {
  const pairs = values.map((v, i) => ({ v, w: weights[i] })).sort((a, b) => a.v - b.v);
  const cutoff = 0.5 * pairs.reduce((s, p) => s + p.w, 0);
  let cum = 0;
  for (const p of pairs) {
    cum += p.w;
    if (cum >= cutoff) return p.v;
  }
  return pairs[pairs.length - 1]?.v ?? 50;
}

export function solveTwoPlayerMatrix(actors, eqPos) {
  if (!actors || actors.length < 2) return null;
  const score = (a) => a.leverage * a.salience * (0.5 + 0.5 * a.credibility);
  const above = actors.filter((a) => a.position >= eqPos).sort((a, b) => score(b) - score(a));
  const below = actors.filter((a) => a.position < eqPos).sort((a, b) => score(b) - score(a));
  let p1, p2;
  if (above.length && below.length) {
    [p1, p2] = [above[0], below[0]];
  } else {
    const ord = [...actors].sort((a, b) => score(b) - score(a));
    [p1, p2] = [ord[0], ord[1]];
  }

  const gap = Math.abs(p1.position - p2.position) / 100;
  const [c1, s1, r1] = [p1.leverage, p1.salience, p1.credibility];
  const [c2, s2, r2] = [p2.leverage, p2.salience, p2.credibility];

  const round2 = (x) => Math.round(x * 100) / 100;
  const a_cc = round2(4.0 - 1.5 * gap + 1.5 * (1 - s1));
  const b_cc = round2(4.0 - 1.5 * gap + 1.5 * (1 - s2));
  const a_ch = round2(1.5 - 2.5 * c2 * r2 - 1.5 * s1);
  const b_ch = round2(5.5 * c2 * r2 + 2.0 * s2);
  const a_hc = round2(5.5 * c1 * r1 + 2.0 * s1);
  const b_hc = round2(1.5 - 2.5 * c1 * r1 - 1.5 * s2);
  const conflictCost = 4.5 * (0.5 + gap);
  const a_hh = round2(2.5 * (c1 - c2) - conflictCost * (1 - 0.3 * c1));
  const b_hh = round2(2.5 * (c2 - c1) - conflictCost * (1 - 0.3 * c2));

  const A = [
    [a_cc, a_ch],
    [a_hc, a_hh],
  ];
  const B = [
    [b_cc, b_ch],
    [b_hc, b_hh],
  ];
  const actions = ['Compromise', 'Hardline'];
  const pure = [];
  for (let i = 0; i < 2; i++) {
    for (let j = 0; j < 2; j++) {
      if (A[i][j] >= A[1 - i][j] - 1e-9 && B[i][j] >= B[i][1 - j] - 1e-9) {
        pure.push({ p1_action: actions[i], p2_action: actions[j], payoffs: [A[i][j], B[i][j]] });
      }
    }
  }

  const denomQ = A[0][0] - A[1][0] - (A[0][1] - A[1][1]);
  const denomP = B[0][0] - B[0][1] - (B[1][0] - B[1][1]);
  let mixed = null;
  if (Math.abs(denomQ) > 1e-6 && Math.abs(denomP) > 1e-6) {
    const qComp = (A[1][1] - A[0][1]) / denomQ;
    const pComp = (B[1][1] - B[1][0]) / denomP;
    if (pComp > 0 && pComp < 1 && qComp > 0 && qComp < 1) {
      mixed = {
        p1_compromise_prob: Math.round(pComp * 1000) / 1000,
        p1_hardline_prob: Math.round((1 - pComp) * 1000) / 1000,
        p2_compromise_prob: Math.round(qComp * 1000) / 1000,
        p2_hardline_prob: Math.round((1 - qComp) * 1000) / 1000,
      };
    }
  }

  const bluffs = [];
  if (r1 < 0.6 && s1 > 0.6) bluffs.push(p1.name);
  if (r2 < 0.6 && s2 > 0.6) bluffs.push(p2.name);

  const regime =
    pure.length === 2
      ? 'Chicken / Brinkmanship Standoff (2 asymmetric pure equilibria + mixed equilibrium)'
      : pure.length === 1
      ? `Dominant Outcome: ${p1.name} → ${pure[0].p1_action}, ${p2.name} → ${pure[0].p2_action}`
      : 'Dynamic Mixed-Strategy Equilibrium (probabilistic bluffing & probing)';

  return {
    player_1: { name: p1.name, position: p1.position, leverage: c1, credibility: r1 },
    player_2: { name: p2.name, position: p2.position, leverage: c2, credibility: r2 },
    actions,
    matrix: [
      [
        { p1: a_cc, p2: b_cc },
        { p1: a_ch, p2: b_ch },
      ],
      [
        { p1: a_hc, p2: b_hc },
        { p1: a_hh, p2: b_hh },
      ],
    ],
    pure_equilibria: pure,
    mixed_equilibrium: mixed,
    regime_summary: regime,
    cheap_talk_alert: bluffs.length
      ? `Low credibility detected for ${bluffs.join(', ')} — hardline threats may be cheap talk.`
      : null,
  };
}

// Same rule as find_decider and model_probability in the backend
function findDecider(actors, threshold) {
  const able = actors.filter((a) => a.leverage >= 0.995);
  if (new Set(able.map((a) => Math.sign(a.position - threshold))).size !== 1) return null;
  const position = able.reduce((s, a) => s + Number(a.position), 0) / able.length;
  return {
    names: able.map((a) => a.name),
    position: Math.round(position * 100) / 100,
    probability: Math.round(sigmoid((position - threshold) / 10) * 10000) / 10000,
  };
}

function modelProbability(scenario, gt) {
  const mixed = gt.decider
    ? 0.75 * scenario.base_rate + 0.25 * gt.decider.probability
    : 0.75 * gt.equilibrium_probability + 0.25 * scenario.base_rate;
  return clamp(mixed, 0.03, 0.97);
}

export function runSpatialBargaining(actors, threshold = 58, rounds = 6) {
  if (!actors || actors.length === 0) {
    return {
      baseline_weighted_mean: 50,
      baseline_weighted_median: 50,
      equilibrium_position: 50,
      equilibrium_probability: 0.5,
      polarization_index: 0,
      stability_score: 1,
      coalitions: [],
      rounds: [],
      two_player_game: null,
      decider: null,
    };
  }
  const n = actors.length;
  const weights = actors.map((a) => Math.max(1e-4, a.leverage * a.salience * (0.5 + 0.5 * a.credibility)));
  const wSum = weights.reduce((s, w) => s + w, 0);
  let current = actors.map((a) => Number(a.position));

  const meanOf = (arr) => arr.reduce((s, v, i) => s + v * weights[i], 0) / wSum;
  const round2 = (v) => Math.round(v * 100) / 100;

  const baseMean = meanOf(current);
  const baseMed = weightedMedian(current, weights);
  const posObj = (arr) => Object.fromEntries(actors.map((a, i) => [a.name, round2(arr[i])]));

  const history = [
    {
      round: 0,
      weighted_mean: round2(baseMean),
      weighted_median: round2(baseMed),
      round_equilibrium: round2(0.65 * baseMed + 0.35 * baseMean),
      positions: posObj(current),
    },
  ];

  for (let r = 1; r <= rounds; r++) {
    const next = [...current];
    for (let i = 0; i < n; i++) {
      let num = 0;
      let den = 0;
      for (let j = 0; j < n; j++) {
        if (i === j) continue;
        const dist = Math.abs(current[i] - current[j]);
        if (dist < 0.25) continue;
        let vJ = 0;
        let vI = 0;
        for (let k = 0; k < n; k++) {
          const margin = (-Math.abs(current[k] - current[j]) + Math.abs(current[k] - current[i])) / 100;
          if (margin > 0) vJ += weights[k] * margin;
          else vI += weights[k] * -margin;
        }
        const pJ = sigmoid((vJ - vI) * 4.0);
        const pull = weights[j] * pJ * (1 - Math.exp(-dist / 25.0));
        num += pull * current[j];
        den += pull;
      }
      if (den > 1e-6) {
        const target = num / den;
        const res = 0.35 + 0.65 * (actors[i].leverage * actors[i].salience);
        const frac = 0.28 * (1 - 0.55 * res);
        next[i] = clamp(current[i] + frac * (target - current[i]), 0, 100);
      }
    }
    current = next;
    const rMean = meanOf(current);
    const rMed = weightedMedian(current, weights);
    history.push({
      round: r,
      weighted_mean: round2(rMean),
      weighted_median: round2(rMed),
      round_equilibrium: round2(0.65 * rMed + 0.35 * rMean),
      positions: posObj(current),
    });
  }

  const fMean = meanOf(current);
  const fMed = weightedMedian(current, weights);
  const eqPos = 0.65 * fMed + 0.35 * fMean;
  const variance = current.reduce((s, v, i) => s + weights[i] * (v - fMean) ** 2, 0) / wSum;
  const pol = Math.min(1, Math.sqrt(Math.max(0, variance)) / 40);
  const stab = Math.max(0, 1 - pol);
  const eqProb = sigmoid((eqPos - threshold) / (10 + 12 * pol));

  return {
    baseline_weighted_mean: round2(baseMean),
    baseline_weighted_median: round2(baseMed),
    equilibrium_position: round2(eqPos),
    equilibrium_probability: Math.round(eqProb * 10000) / 10000,
    polarization_index: Math.round(pol * 1000) / 1000,
    stability_score: Math.round(stab * 1000) / 1000,
    coalitions: [],
    rounds: history,
    two_player_game: solveTwoPlayerMatrix(actors, eqPos),
    decider: findDecider(actors, threshold),
  };
}

function buildForecastObject(id, scenario, actors, gt) {
  const anchored = modelProbability(scenario, gt);
  const top = [...actors].sort((a, b) => b.leverage * b.salience - a.leverage * a.salience);
  const leads = top.slice(0, 2).map((a) => a.name).join(' & ');
  const dir = gt.equilibrium_position >= scenario.threshold ? 'above' : 'below';
  return {
    id,
    scenario_id: scenario.id,
    equilibrium_position: gt.equilibrium_position,
    probability: Math.round(anchored * 10000) / 10000,
    model_probability: Math.round(anchored * 10000) / 10000,
    llm_adjustment: 0,
    strategist_view: `After 6 rounds of spatial bargaining, coalition pressure pulls the equilibrium to ${gt.equilibrium_position.toFixed(1)}/100 (${dir} the ${scenario.threshold} threshold), anchored by ${leads}. ${gt.two_player_game?.regime_summary || ''}`,
    skeptic_view: `Base-rate anchoring (${Math.round(scenario.base_rate * 100)}%) and polarization (${gt.polarization_index.toFixed(2)}) caution against headline overreaction. ${gt.two_player_game?.cheap_talk_alert || 'Discount unverified cheap-talk bluffs until backed by costly commitments.'}`,
    synthesis: gt.decider
      ? `${gt.decider.names.join(' and ')} can decide this alone, so the forecast of ${Math.round(anchored * 100)}% rests mainly on the ${Math.round(scenario.base_rate * 100)}% base rate.`
      : `Blending the game-theory equilibrium (${Math.round(gt.equilibrium_probability * 100)}%) with the ${Math.round(scenario.base_rate * 100)}% base rate yields a calibrated forecast of ${Math.round(anchored * 100)}%.`,
    invalidation_triggers: [
      `A binding costly action shifting ${top[0]?.name || 'the lead player'} by more than 8 points.`,
      'Defection or formal alignment of the swing coalition bloc.',
      'Primary regulatory or market filings replacing informal rhetoric.',
    ],
    provider_used: 'browser-demo-engine',
    created_at: new Date().toISOString(),
  };
}

// Initial seeded state for Portfolio Demo
const state = {
  nextId: 100,
  feeds: [
    { id: 1, name: 'Brussels Tech Dispatch', url: 'https://example.org/brussels-feed', category: 'policy', source_tier: 'context', credibility_score: 0.86, created_at: '2026-12-25T10:00:00Z' },
    { id: 2, name: 'Compute & Policy Blog', url: 'https://example.org/compute-feed', category: 'ai-tech', source_tier: 'context', credibility_score: 0.80, created_at: '2026-12-25T10:00:00Z' },
    { id: 3, name: 'Simon Willison Weblog', url: 'https://simonwillison.net/atom/everything/', category: 'ai-tech', source_tier: 'context', credibility_score: 0.84, created_at: '2026-12-25T10:00:00Z' },
    { id: 4, name: 'Dnevnik.bg (BG Multilingual)', url: 'https://www.dnevnik.bg/rss/', category: 'eu-news', source_tier: 'pulse', credibility_score: 0.77, created_at: '2026-12-26T10:00:00Z' },
  ],
  articles: [
    {
      id: 2,
      source_name: 'Brussels Tech Dispatch',
      url: 'demo://brussels-non-paper',
      original_title: 'Paris and Berlin circulate joint non-paper seeking 12-month safe harbor for European open-weights startups',
      raw_text: 'According to a four-page joint non-paper signed by senior digital ministry officials in Paris and Berlin, both capitals request a 12-month compliance sandbox for European SMEs releasing open-weights models without reopening the core AI Act statute.',
      ingested_at: '2026-12-26T09:00:00Z',
      source_type: 'rss',
      analysis: {
        id: 2,
        article_id: 2,
        provider_used: 'seed-demo',
        detected_language: 'en',
        core_message: 'France and Germany submitted a formal joint non-paper (with preliminary Italian alignment) proposing a 12-month compliance sandbox and narrower audit scope for EU open-weights startups without reopening the AI Act.',
        headline_divergence_score: 12,
        spin_explanation: 'Headline accurately reflects the body text and names the exact diplomatic mechanism.',
        signal_type: 'costly_action',
        hard_facts: [
          'Four-page joint non-paper circulated by French and German digital ministries.',
          'Proposes a 12-month compliance sandbox and standardized model-card disclosures.',
        ],
        cheap_talk: ['Preliminary verbal alignment signaled ahead of Coreper.'],
        primary_evidence: ['Four-page Paris-Berlin joint non-paper'],
        extracted_actors: [
          { actor: 'Member State Tech Ministries', stance_summary: 'Formal push for 12-month open-weights sandbox', position_delta: -7.5, salience_delta: 0.08, credibility_delta: 0.06 },
        ],
        created_at: '2026-12-26T09:00:00Z',
      },
    },
    {
      id: 3,
      source_name: 'Compute & Policy Blog',
      url: 'demo://frontier-filings',
      original_title: 'Why frontier labs suddenly love mandatory third-party compute audits',
      raw_text: 'In public consultation filings published on the European Commission portal this week, two major US frontier labs backed strict third-party red-teaming audits for public open-weights models above the systemic threshold while asking for lighter self-attestation on API services.',
      ingested_at: '2026-12-26T08:30:00Z',
      source_type: 'rss',
      analysis: {
        id: 3,
        article_id: 3,
        provider_used: 'seed-demo',
        detected_language: 'en',
        core_message: 'Two major US frontier labs filed formal EU consultation responses backing strict third-party audits on open-weights releases while requesting lighter self-attestation for their own API-gated models.',
        headline_divergence_score: 28,
        spin_explanation: 'Slightly ironic headline framing, but grounded directly in verifiable public Commission filings.',
        signal_type: 'costly_action',
        hard_facts: [
          'Formal consultation filings published on the European Commission portal.',
          'Endorsed mandatory third-party audits for open-weights above systemic threshold.',
        ],
        cheap_talk: ['Self-interested framing of open weights as uniquely irreversible risk.'],
        primary_evidence: ['European Commission consultation portal filings'],
        extracted_actors: [
          { actor: 'US Frontier Labs', stance_summary: 'Lobbying for stricter open-weights audits', position_delta: 6.0, salience_delta: 0.05, credibility_delta: -0.04 },
        ],
        created_at: '2026-12-26T08:30:00Z',
      },
    },
    {
      id: 1,
      source_name: 'LinkedIn Viral Post (AI Pundit)',
      url: 'demo://linkedin-hot-take',
      original_title: 'BREAKING: Europe just KILLED open-source AI forever — every developer faces €35M fines starting next month!',
      raw_text: 'Everyone in Brussels is panicking! The EU AI Office published its working draft on GPAI codes of practice. While the actual text explicitly exempts non-commercial research and open-source weights below 10^25 FLOP, commercial systemic-risk models need training summaries after member-state ratification.',
      ingested_at: '2026-12-26T08:00:00Z',
      source_type: 'paste',
      analysis: {
        id: 1,
        article_id: 1,
        provider_used: 'seed-demo',
        detected_language: 'en',
        core_message: 'The EU AI Office working draft keeps explicit exemptions for non-commercial and sub-10^25 FLOP open-weights models, requiring documentation only for systemic-risk models after member-state ratification.',
        headline_divergence_score: 89,
        spin_explanation: 'Clickbait claim of an immediate blanket ban directly contradicts the body text exemptions and pending ratification.',
        signal_type: 'cheap_talk',
        hard_facts: ['Working draft keeps exemptions below 10^25 FLOP systemic threshold.'],
        cheap_talk: ['Viral claim that Europe killed open-source AI forever next month.'],
        primary_evidence: [],
        extracted_actors: [
          { actor: 'EU AI Office', stance_summary: 'Maintaining structured threshold rules', position_delta: -2.0, salience_delta: 0.02, credibility_delta: 0.02 },
        ],
        created_at: '2026-12-26T08:00:00Z',
      },
    },
    {
      id: 4,
      source_name: 'Dnevnik.bg (BG Multilingual)',
      url: 'demo://bg-rare-earths',
      original_title: 'Китай затяга износа на магнити и редкоземни елементи за електромобили',
      raw_text: 'Министерството на търговията в Пекин въведе нови лицензионни изисквания за износ на редкоземни магнити, използвани в тяговите електромотори на европейските и американските автопроизводители.',
      ingested_at: '2026-12-25T16:00:00Z',
      source_type: 'rss',
      analysis: {
        id: 4,
        article_id: 4,
        provider_used: 'seed-demo',
        detected_language: 'bg',
        core_message: 'China’s Ministry of Commerce enacted stricter export licensing controls on rare-earth permanent magnets critical for European and US electric vehicle traction motors.',
        headline_divergence_score: 14,
        spin_explanation: 'Bulgarian headline accurately summarizes the official export licensing rule reported in the body.',
        signal_type: 'costly_action',
        hard_facts: ['Beijing enacted new export licensing controls on rare-earth traction motor magnets.'],
        cheap_talk: [],
        primary_evidence: ['Ministry of Commerce export control notice'],
        extracted_actors: [
          { actor: 'China Ministry of Commerce', stance_summary: 'Enacting export licensing leverage', position_delta: 9.0, salience_delta: 0.08, credibility_delta: 0.07 },
        ],
        created_at: '2026-12-25T16:00:00Z',
      },
    },
  ],
  scenarios: [
    {
      id: 1,
      title: 'EU AI Enforcement & Open-Weights Mandate',
      question: 'Will the EU enforce strict systemic-risk compliance rules on open-weights AI models without broad SME exemptions before Q4?',
      axis_low_label: '0 — Broad Exemptions & Delay',
      axis_high_label: '100 — Strict Immediate Enforcement',
      threshold: 58,
      base_rate: 0.48,
      status: 'active',
      resolved_outcome: null,
      resolution_notes: '',
      resolved_at: null,
      updated_at: '2026-12-27T18:00:00Z',
      actors: [
        { id: 1, scenario_id: 1, name: 'EU AI Office', role: 'Primary regulator drafting enforcement codes', position: 78, leverage: 0.85, salience: 0.9, credibility: 0.8, notes: 'Committed to statutory deadlines, sensitive to member-state pushback.' },
        { id: 2, scenario_id: 1, name: 'Member State Tech Ministries', role: 'France, Germany & Italy industrial bloc', position: 36, leverage: 0.82, salience: 0.76, credibility: 0.72, notes: 'Pushing 12-month SME sandbox to protect domestic AI startups.' },
        { id: 3, scenario_id: 1, name: 'European Open-Source Coalition', role: 'Open-weights labs & developer consortia', position: 18, leverage: 0.46, salience: 0.92, credibility: 0.74, notes: 'High technical credibility; aligned with national ministries.' },
        { id: 4, scenario_id: 1, name: 'US Frontier Labs', role: 'Proprietary API model providers', position: 64, leverage: 0.72, salience: 0.68, credibility: 0.55, notes: 'Favors strict weight-release audits while seeking lighter API rules.' },
        { id: 5, scenario_id: 1, name: 'Enterprise Industry Buyers', role: 'European banks, automakers & telecoms', position: 44, leverage: 0.65, salience: 0.58, credibility: 0.78, notes: 'Prioritizes legal certainty and predictable compliance.' },
      ],
      evidence_log: [
        { id: 1, scenario_id: 1, article_id: 2, actor_name: 'Member State Tech Ministries', position_delta: -7.5, salience_delta: 0.08, credibility_delta: 0.06, signal_type: 'costly_action', quote_or_reason: '[3 sources: 2 indep, 1 echo filtered · 1.19x corroboration] Paris-Berlin joint non-paper requests 12-month open-weights sandbox.', applied_at: '2026-12-26T09:10:00Z' },
        { id: 2, scenario_id: 1, article_id: 3, actor_name: 'US Frontier Labs', position_delta: 6.0, salience_delta: 0.05, credibility_delta: -0.04, signal_type: 'costly_action', quote_or_reason: 'Commission portal filings back strict third-party audits for open weights vs. API self-attestation.', applied_at: '2026-12-26T08:40:00Z' },
      ],
      forecasts: [],
    },
    {
      id: 2,
      title: 'China Rare-Earth Magnet Export Licensing',
      question: 'Will China enact binding export licensing controls on EV rare-earth permanent magnets within Q2?',
      axis_low_label: '0 — Unrestricted Export Quota',
      axis_high_label: '100 — Binding Export Licensing',
      threshold: 55,
      base_rate: 0.45,
      status: 'resolved',
      resolved_outcome: 1.0,
      resolution_notes: 'Ministry of Commerce enacted mandatory export licensing on NdFeB permanent magnet shipments.',
      resolved_at: '2026-12-26T18:00:00Z',
      updated_at: '2026-12-26T18:00:00Z',
      actors: [
        { id: 6, scenario_id: 2, name: 'China Ministry of Commerce', role: 'Export control authority', position: 84, leverage: 0.9, salience: 0.88, credibility: 0.85, notes: 'Strategic counter-leverage against EV tariff hikes.' },
        { id: 7, scenario_id: 2, name: 'EU & US Automakers', role: 'Downstream traction motor buyers', position: 22, leverage: 0.55, salience: 0.85, credibility: 0.75, notes: 'Lobbying for supply continuity and alternative sourcing.' },
        { id: 8, scenario_id: 2, name: 'Domestic Rare-Earth Refiners', role: 'State-consolidated refining groups', position: 68, leverage: 0.68, salience: 0.72, credibility: 0.78, notes: 'Supports quota discipline and higher export margins.' },
      ],
      evidence_log: [
        { id: 3, scenario_id: 2, article_id: 4, actor_name: 'China Ministry of Commerce', position_delta: 9.0, salience_delta: 0.08, credibility_delta: 0.07, signal_type: 'costly_action', quote_or_reason: 'Dnevnik.bg (BG): Ministry of Commerce enacted new export licensing rules on EV traction motor magnets.', applied_at: '2026-12-25T16:15:00Z' },
      ],
      forecasts: [],
    },
  ],
};

// Seed initial forecasts for demo scenarios
for (const sc of state.scenarios) {
  const gt = runSpatialBargaining(sc.actors, sc.threshold);
  sc.forecasts.push(buildForecastObject(++state.nextId, sc, sc.actors, gt));
}

function getClusters() {
  const euIds = [2, 3, 1].filter((id) => state.articles.some((a) => a.id === id));
  if (euIds.length < 2) return { clusters: [], clustered_article_ids: [] };
  const members = euIds.map((id) => {
    const a = state.articles.find((x) => x.id === id);
    const role = id === 2 ? 'primary_breaker' : id === 3 ? 'independent_corroboration' : 'derivative_echo';
    return {
      article_id: a.id,
      source_name: a.source_name,
      url: a.url,
      original_title: a.original_title,
      detected_language: a.analysis.detected_language,
      core_message: a.analysis.core_message,
      headline_divergence_score: a.analysis.headline_divergence_score,
      signal_type: a.analysis.signal_type,
      role,
      similarity_score: id === 2 ? 1.0 : 0.34,
      novelty_score: id === 1 ? 0.1 : 0.68,
    };
  });
  return {
    clustered_article_ids: euIds,
    clusters: [
      {
        id: 1,
        title: 'EU AI Act Open-Weights Thresholds & SME Sandbox Battle',
        consensus_message:
          'Independent filings confirm the EU AI Office working draft keeps sub-10^25 FLOP open-weights exemptions while France and Germany push a 12-month SME sandbox and US frontier labs lobby for stricter third-party weight audits.',
        framing_comparison: [
          'Spin gap of 77 pts: Brussels Tech Dispatch stayed grounded (12/100 spin), whereas the LinkedIn Viral Post pushed extreme clickbait (89/100 spin) claiming an immediate blanket ban.',
          'Echo-chamber filter discounted 1 derivative high-spin post (LinkedIn Viral Post) to 0× extra weight so hype cannot skew the Game-Theory Arena.',
        ],
        article_count: members.length,
        independent_count: members.filter((m) => m.role !== 'derivative_echo').length,
        echo_count: members.filter((m) => m.role === 'derivative_echo').length,
        min_spin: 12,
        max_spin: 89,
        dominant_signal_type: 'costly_action',
        effective_weight: 1.19,
        languages: ['en'],
        extracted_actors: [
          { actor: 'Member State Tech Ministries', stance_summary: 'Paris-Berlin 12-month sandbox push', position_delta: -7.5, salience_delta: 0.08, credibility_delta: 0.06 },
          { actor: 'US Frontier Labs', stance_summary: 'Lobbying for stricter open-weights audits', position_delta: 6.0, salience_delta: 0.05, credibility_delta: -0.04 },
        ],
        provider_used: 'hybrid-tfidf-echo-filter',
        updated_at: new Date().toISOString(),
        members,
      },
    ],
  };
}

function computeBrierForScenario(sc) {
  if (sc.resolved_outcome === null || sc.resolved_outcome === undefined) return null;
  const o = sc.resolved_outcome >= 0.5 ? 1 : 0;
  const probs = sc.forecasts.map((f) => f.probability);
  const finalP = probs[0] ?? sc.base_rate;
  const initP = probs[probs.length - 1] ?? sc.base_rate;
  const bs = (finalP - o) ** 2;
  const baseBs = (sc.base_rate - o) ** 2;
  const trajBs = probs.reduce((s, p) => s + (p - o) ** 2, 0) / Math.max(1, probs.length);
  const skill = ((0.25 - bs) / 0.25) * 100;
  return {
    scenario_id: sc.id,
    title: sc.title,
    question: sc.question,
    outcome: o,
    outcome_label: o === 1 ? 'YES (Happened)' : 'NO (Did Not Happen)',
    resolution_notes: sc.resolution_notes || '',
    resolved_at: sc.resolved_at,
    forecast_runs: probs.length,
    initial_probability: initP,
    final_probability: finalP,
    final_equilibrium: sc.forecasts[0]?.equilibrium_position ?? 50,
    base_rate: sc.base_rate,
    brier_score: Math.round(bs * 10000) / 10000,
    initial_brier_score: Math.round((initP - o) ** 2 * 10000) / 10000,
    trajectory_brier_score: Math.round(trajBs * 10000) / 10000,
    base_rate_brier_score: Math.round(baseBs * 10000) / 10000,
    skill_vs_coinflip_pct: Math.round(skill * 10) / 10,
    brier_improvement_over_base: Math.round((baseBs - bs) * 10000) / 10000,
    directional_hit: (finalP >= 0.5 && o === 1) || (finalP < 0.5 && o === 0),
    verdict: bs <= 0.09 ? 'Sharp Hit' : bs <= 0.25 ? 'Calibrated (Beats Coin Flip)' : 'Miss (Worse than Coin Flip)',
  };
}

function getScenarioDetailObj(id) {
  const sc = state.scenarios.find((s) => s.id === Number(id)) || state.scenarios[0];
  const gt = runSpatialBargaining(sc.actors, sc.threshold);
  return {
    scenario: { ...sc, actors: undefined, evidence_log: undefined, forecasts: undefined },
    actors: sc.actors,
    game_theory: gt,
    model_probability: modelProbability(sc, gt),
    evidence_log: sc.evidence_log,
    forecasts: sc.forecasts,
    brier_resolution: computeBrierForScenario(sc),
  };
}

export const demoApi = {
  isDemo: true,
  getHealth: async () => ({
    status: 'ok',
    llm: {
      active_provider: 'demo',
      active_ready: true,
      problem: null,
      ollama: { reachable: false, base_url: 'http://127.0.0.1:11434', models: ['qwen2.5:7b (local mode)'], selected_model: 'browser-demo' },
      api: { base_url: 'https://api.openai.com/v1', model: 'gpt-4o-mini', configured: false },
    },
  }),
  getLLMSettings: async () => (await demoApi.getHealth()).llm,
  updateLLMSettings: async () => (await demoApi.getHealth()).llm,

  testLLM: async () => (await demoApi.getHealth()).llm,

  listFeeds: async () => [...state.feeds],
  createFeed: async (payload) => {
    const f = { id: ++state.nextId, name: payload.name || payload.url, url: payload.url, category: 'custom', source_tier: payload.source_tier || 'context', credibility_score: 0.72, created_at: new Date().toISOString() };
    state.feeds.unshift(f);
    return f;
  },
  deleteFeed: async (id) => {
    state.feeds = state.feeds.filter((f) => f.id !== Number(id));
    return { deleted: true };
  },
  fetchAllFeeds: async () => ({ fetched_feeds: state.feeds.length, new_articles: 0, article_ids: [], errors: [] }),
  fetchSingleFeed: async () => ({ fetched_feeds: 1, new_articles: 0, article_ids: [], errors: [] }),

  listArticles: async () => [...state.articles],
  ingestUrl: async () => {
    throw new Error('Live URL scraping requires running the local FastAPI backend. Try the Paste tab to test live client-side De-Spin right in your browser!');
  },
  ingestPaste: async (payload) => {
    const id = ++state.nextId;
    const low = `${payload.title} ${payload.text}`.toLowerCase();
    const hypeHits = (payload.title.match(/breaking|shocking|killed|destroyed|forever|everyone|!/gi) || []).length;
    const spin = clamp(18 + hypeHits * 20, 8, 95);
    const sents = payload.text.split(/(?<=[.!?])\s+/).filter((s) => s.length > 15);
    const core = sents.slice(0, 2).join(' ') || payload.text.slice(0, 260);
    const signal = spin >= 65 ? 'cheap_talk' : 'mixed';
    const art = {
      id,
      source_name: payload.source_name || 'Pasted Post',
      url: null,
      original_title: payload.title,
      raw_text: payload.text,
      ingested_at: new Date().toISOString(),
      source_type: 'paste',
      analysis: {
        id,
        article_id: id,
        provider_used: 'browser-demo-despin',
        detected_language: /[\u0400-\u04FF]/.test(low) ? 'bg' : 'en',
        core_message: core,
        headline_divergence_score: spin,
        spin_explanation: spin >= 65 ? 'High clickbait markers detected in title relative to body claims.' : 'Headline is reasonably aligned with the pasted body text.',
        signal_type: signal,
        hard_facts: sents.slice(0, 2),
        cheap_talk: spin >= 55 ? [payload.title] : [],
        primary_evidence: [],
        extracted_actors: [],
        created_at: new Date().toISOString(),
      },
    };
    state.articles.unshift(art);
    return art;
  },
  reanalyzeArticle: async (id) => state.articles.find((a) => a.id === Number(id)),
  analyzeWithRules: async (id) => state.articles.find((a) => a.id === Number(id)),
  deleteArticle: async (id) => {
    state.articles = state.articles.filter((a) => a.id !== Number(id));
    return { deleted: true };
  },

  listClusters: async () => getClusters(),
  rebuildClusters: async () => getClusters(),
  synthesizeCluster: async () => getClusters().clusters[0],

  getSourceScorecards: async () => [
    { source_name: 'Brussels Tech Dispatch', source_tier: 'context', article_count: 1, analyzed_count: 1, arena_contributions: 1, forecast_hits: 0, forecast_misses: 0, credibility_pct: 89, headline_honesty_pct: 88, evidence_depth_pct: 94, originality_pct: 100, avg_spin: 12, costly_action_count: 1, cheap_talk_count: 0, echo_count: 0, verdict: 'High-Signal Source' },
    { source_name: 'Dnevnik.bg (BG Multilingual)', source_tier: 'pulse', article_count: 1, analyzed_count: 1, arena_contributions: 1, forecast_hits: 1, forecast_misses: 0, credibility_pct: 88, headline_honesty_pct: 86, evidence_depth_pct: 92, originality_pct: 100, avg_spin: 14, costly_action_count: 1, cheap_talk_count: 0, echo_count: 0, verdict: 'High-Signal Source' },
    { source_name: 'Compute & Policy Blog', source_tier: 'context', article_count: 1, analyzed_count: 1, arena_contributions: 1, forecast_hits: 0, forecast_misses: 0, credibility_pct: 81, headline_honesty_pct: 72, evidence_depth_pct: 94, originality_pct: 100, avg_spin: 28, costly_action_count: 1, cheap_talk_count: 0, echo_count: 0, verdict: 'High-Signal Source' },
    { source_name: 'LinkedIn Viral Post (AI Pundit)', source_tier: 'paste', article_count: 1, analyzed_count: 1, arena_contributions: 0, forecast_hits: 0, forecast_misses: 0, credibility_pct: 23, headline_honesty_pct: 11, evidence_depth_pct: 22, originality_pct: 0, avg_spin: 89, costly_action_count: 0, cheap_talk_count: 1, echo_count: 1, verdict: 'High-Spin / Echo Risk' },
  ],

  listScenarios: async () =>
    state.scenarios.map((s) => ({
      id: s.id,
      title: s.title,
      question: s.question,
      axis_low_label: s.axis_low_label,
      axis_high_label: s.axis_high_label,
      threshold: s.threshold,
      base_rate: s.base_rate,
      status: s.status,
      resolved_outcome: s.resolved_outcome,
      resolved_at: s.resolved_at,
      actor_count: s.actors.length,
      latest_probability: s.forecasts[0]?.probability ?? 0.5,
      latest_equilibrium: s.forecasts[0]?.equilibrium_position ?? 50,
      updated_at: s.updated_at,
    })),

  getScenarioDetail: async (id) => getScenarioDetailObj(id),

  createScenario: async (payload) => {
    const id = ++state.nextId;
    const sc = {
      id,
      title: payload.title,
      question: payload.question,
      axis_low_label: payload.axis_low_label,
      axis_high_label: payload.axis_high_label,
      threshold: payload.threshold,
      base_rate: payload.base_rate ?? 0.5,
      status: 'active',
      resolved_outcome: null,
      resolution_notes: '',
      resolved_at: null,
      updated_at: new Date().toISOString(),
      actors: (payload.actors || []).map((a) => ({ ...a, id: ++state.nextId, scenario_id: id })),
      evidence_log: [],
      forecasts: [],
    };
    const gt = runSpatialBargaining(sc.actors, sc.threshold);
    sc.forecasts.unshift(buildForecastObject(++state.nextId, sc, sc.actors, gt));
    state.scenarios.unshift(sc);
    return getScenarioDetailObj(id);
  },

  createScenarioFromArticle: async (articleId) => {
    const art = state.articles.find((a) => a.id === Number(articleId)) || state.articles[0];
    return demoApi.createScenario({
      title: art.original_title.slice(0, 80),
      question: `Will the strategic shift described in "${art.original_title.slice(0, 65)}" materialize within 6 months?`,
      axis_low_label: '0 — Containment / Status Quo',
      axis_high_label: '100 — Full Shift / Escalation',
      threshold: 58,
      base_rate: 0.5,
      actors: [
        { name: 'Primary Drivers', role: 'Proponents pushing the shift', position: 76, leverage: 0.82, salience: 0.84, credibility: 0.76, notes: art.analysis?.core_message?.slice(0, 140) || '' },
        { name: 'Counter-Coalition', role: 'Opposing stakeholders', position: 26, leverage: 0.76, salience: 0.78, credibility: 0.72, notes: '' },
        { name: 'Institutional Swing Bloc', role: 'Regulators & market brokers', position: 50, leverage: 0.65, salience: 0.62, credibility: 0.8, notes: '' },
      ],
    });
  },

  createScenarioFromCluster: async () => demoApi.getScenarioDetail(1),

  deleteScenario: async (id) => {
    state.scenarios = state.scenarios.filter((s) => s.id !== Number(id));
    return { deleted: true };
  },

  updateBaseRate: async (scenarioId, payload) => {
    const sc = state.scenarios.find((s) => s.id === Number(scenarioId));
    sc.base_rate = payload.base_rate;
    sc.base_rate_reason = payload.reason || 'Set by hand, no reason given.';
    return getScenarioDetailObj(scenarioId);
  },

  addActor: async (scenarioId, payload) => {
    const sc = state.scenarios.find((s) => s.id === Number(scenarioId));
    const ac = { id: ++state.nextId, scenario_id: sc.id, notes: '', ...payload };
    sc.actors.push(ac);
    return ac;
  },

  updateActor: async (actorId, payload) => {
    for (const sc of state.scenarios) {
      const ac = sc.actors.find((a) => a.id === Number(actorId));
      if (ac) {
        Object.assign(ac, payload);
        return ac;
      }
    }
    throw new Error('Actor not found');
  },

  deleteActor: async (actorId) => {
    for (const sc of state.scenarios) {
      sc.actors = sc.actors.filter((a) => a.id !== Number(actorId));
    }
    return { deleted: true };
  },

  applyArticleToScenario: async (scenarioId, payload) => {
    const sc = state.scenarios.find((s) => s.id === Number(scenarioId));
    const art = state.articles.find((a) => a.id === Number(payload.article_id));
    const target = sc.actors.find((a) => a.name === payload.actor_name) || sc.actors[0];
    const mult = art?.analysis?.signal_type === 'cheap_talk' ? 0.25 : 1.0;
    const delta = Math.round((payload.position_delta ?? -4) * mult * 10) / 10;
    target.position = clamp(target.position + delta, 0, 100);
    sc.evidence_log.unshift({
      id: ++state.nextId,
      scenario_id: sc.id,
      article_id: art?.id,
      actor_name: target.name,
      position_delta: delta,
      salience_delta: 0.04,
      credibility_delta: 0,
      signal_type: art?.analysis?.signal_type || 'mixed',
      quote_or_reason: art?.analysis?.core_message || 'Applied from Reader in demo mode.',
      applied_at: new Date().toISOString(),
    });
    return demoApi.runForecast(scenarioId);
  },

  applyClusterToScenario: async (scenarioId) => demoApi.runForecast(scenarioId),

  runForecast: async (scenarioId) => {
    const sc = state.scenarios.find((s) => s.id === Number(scenarioId));
    const gt = runSpatialBargaining(sc.actors, sc.threshold);
    sc.forecasts.unshift(buildForecastObject(++state.nextId, sc, sc.actors, gt));
    return getScenarioDetailObj(scenarioId);
  },

  resolveScenario: async (scenarioId, payload) => {
    const sc = state.scenarios.find((s) => s.id === Number(scenarioId));
    sc.status = 'resolved';
    sc.resolved_outcome = payload.outcome === 'yes' ? 1.0 : 0.0;
    sc.resolution_notes = payload.notes || '';
    sc.resolved_at = new Date().toISOString();
    return getScenarioDetailObj(scenarioId);
  },

  reopenScenario: async (scenarioId) => {
    const sc = state.scenarios.find((s) => s.id === Number(scenarioId));
    sc.status = 'active';
    sc.resolved_outcome = null;
    sc.resolution_notes = '';
    sc.resolved_at = null;
    return getScenarioDetailObj(scenarioId);
  },

  getScoreboard: async () => {
    const resolved = state.scenarios.map(computeBrierForScenario).filter(Boolean);
    const activeCount = state.scenarios.length - resolved.length;
    if (!resolved.length) {
      return { resolved_count: 0, active_count: activeCount, mean_brier_score: null, calibration_buckets: [], resolved_scenarios: [] };
    }
    const n = resolved.length;
    const meanBs = resolved.reduce((s, x) => s + x.brier_score, 0) / n;
    const meanTraj = resolved.reduce((s, x) => s + x.trajectory_brier_score, 0) / n;
    const meanBase = resolved.reduce((s, x) => s + x.base_rate_brier_score, 0) / n;
    const hits = resolved.filter((x) => x.directional_hit).length;
    return {
      resolved_count: n,
      active_count: activeCount,
      mean_brier_score: Math.round(meanBs * 10000) / 10000,
      mean_trajectory_brier: Math.round(meanTraj * 10000) / 10000,
      mean_base_rate_brier: Math.round(meanBase * 10000) / 10000,
      skill_vs_coinflip_pct: Math.round(((0.25 - meanBs) / 0.25) * 1000) / 10,
      skill_vs_baserate_pct: Math.round(((meanBase - meanBs) / Math.max(1e-6, meanBase)) * 1000) / 10,
      hit_rate_pct: Math.round((hits / n) * 1000) / 10,
      calibration_buckets: [
        { label: 'Low (0–35%)', count: 0, avg_predicted_pct: 20, actual_yes_pct: null },
        { label: 'Toss-Up (35–65%)', count: 0, avg_predicted_pct: 50, actual_yes_pct: null },
        { label: 'High (65–100%)', count: n, avg_predicted_pct: Math.round(resolved[0].final_probability * 100), actual_yes_pct: Math.round(resolved[0].outcome * 100) },
      ],
      resolved_scenarios: resolved,
    };
  },

  exportScenarioReport: async (scenarioId) => {
    const d = getScenarioDetailObj(scenarioId);
    const fc = d.forecasts[0];
    const probPct = Math.round((fc?.probability ?? 0.5) * 100);
    const lean = probPct >= 58 ? 'Likely — leans Yes' : probPct <= 42 ? 'Unlikely — leans No' : 'Contested / Toss-up';
    const post = [
      `Instead of taking headlines at face value, I ran coverage on "${d.scenario.title}" through an NLP de-spin + game-theory bargaining model (SignalGame).`,
      '',
      `Forecast Question: ${d.scenario.question}`,
      '',
      `Model Output → ${probPct}% probability (${lean})`,
      `• Bargaining Equilibrium: ${d.game_theory.equilibrium_position.toFixed(1)}/100 (threshold: ${d.scenario.threshold}, stability: ${Math.round(d.game_theory.stability_score * 100)}%)`,
      `• Top Rivals Matrix: ${d.game_theory.two_player_game?.regime_summary || 'Multi-actor bargaining'}`,
      '',
      `Bottom Line: ${fc?.synthesis || ''}`,
      '',
      '#GameTheory #NLP #Forecasting #StrategicIntelligence',
    ].join('\n');
    return {
      linkedin_post: post,
      short_post: post,
      markdown_report: `# Strategic Forecast Report: ${d.scenario.title}\n\n**Question:** ${d.scenario.question}\n**Probability:** **${probPct}%** (${lean})\n**Equilibrium:** \`${d.game_theory.equilibrium_position.toFixed(1)} / 100\`\n`,
      provider_used: 'browser-demo-exporter',
    };
  },
};
