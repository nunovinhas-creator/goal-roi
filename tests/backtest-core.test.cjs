'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const core = require('../docs/backtest-core.js');

const ROOT = path.join(__dirname, '..');
const aliases = fs.readFileSync(path.join(ROOT, 'data/ledger/team_aliases.csv'), 'utf8');
// Extracto dos resultados BSD e Highlightly com as equipas dos cinco jogos de backtest-pinnapi-samples.json.
const resultFeeds = JSON.parse(fs.readFileSync(path.join(__dirname, 'fixtures/backtest-resultados.json'), 'utf8'));

function makeGame(options = {}) {
  const kickoff = options.kickoff || '2026-03-01T20:00:00.000Z';
  const entry = options.entry || new Date(Date.parse(kickoff) - 6 * 60 * 60 * 1000 - 60_000).toISOString();
  const market = Object.assign({
    key: '1x2|home|',
    market_group: '1x2',
    market_label: 'Vitória casa',
    selection: 'home',
    line: null,
    source: 'pinnapi',
    observations: [],
    audit_samples: [],
    drops: [{
      timestamp: entry,
      opening_timestamp: new Date(Date.parse(entry) - 24 * 60 * 60 * 1000).toISOString(),
      odd_open: 2,
      odd_current: 1.8,
      reported_drop_pct: 10,
      source: 'pinnapi',
      is_live: false
    }]
  }, options.market || {});
  return {
    match_id: options.match_id || 'match-1',
    home_team: options.home_team || 'Home FC',
    away_team: options.away_team || 'Away FC',
    competition: options.competition || 'Test League',
    kickoff_utc: kickoff,
    is_live: false,
    status: options.status || 'finished',
    home_goals: options.home_goals === undefined ? 2 : options.home_goals,
    away_goals: options.away_goals === undefined ? 0 : options.away_goals,
    result_available_utc: options.result_available_utc || new Date(Date.parse(kickoff) + 2 * 60 * 60 * 1000).toISOString(),
    markets: [market]
  };
}

function evaluate(game, params = {}) {
  return core.evaluate_signals([game], Object.assign({
    minDropPct: 8,
    minOdds: 1.5,
    maxOdds: 3.5,
    marketTypes: core.MARKET_GROUPS
  }, params));
}

test('normaliza timestamps, aliases e nomes sem criar correspondências vagas', () => {
  assert.equal(core.timestamp(1797534939257), '2026-12-17T19:15:39.257Z');
  assert.equal(core.canonicalTeam('FC København', aliases), 'FC Copenhagen');

  const normalized = core.normalize_feeds({
    pinnapi: {finished: [{
      event_id: 'p1',
      home: 'FC København',
      away: 'Away FC',
      league: 'Test League',
      kickoff: '2026-03-01T20:00:00Z',
      api: []
    }]}
  }, aliases, [{
    results: {
      result1: {
        fixture_id: 'different-id',
        home: 'FC Copenhagen',
        away: 'Away FC',
        league: 'Test League',
        kickoff: '2026-03-01T20:00:00Z',
        ft: [2, 0],
        available_at: '2026-03-01T22:00:00Z'
      },
      result2: {
        fixture_id: 'wrong-competition',
        home: 'FC Copenhagen',
        away: 'Away FC',
        league: 'Other League',
        kickoff: '2026-03-01T20:00:00Z',
        ft: [2, 0]
      }
    }
  }]);

  assert.equal(normalized.games.length, 1);
  assert.equal(normalized.games[0].home_goals, 2);
  assert.equal(normalized.audit.unreconciled_results, 1);
  assert.equal(normalized.audit.unreconciled_result_samples[0].match_id, 'wrong-competition');
});

test('funde o mesmo jogo entre feeds e não duplica o mesmo mercado/sinal', () => {
  const row = {
    event_id: 'same-id',
    home: 'Home FC',
    away: 'Away FC',
    league: 'Test League',
    kickoff: '2026-03-01T20:00:00Z',
    ft: [2, 0],
    api: [{
      market: 'moneyline',
      designation: 'home',
      from: 2,
      to: 1.8,
      drop_pct: 10,
      ts: '2026-03-01T13:59:00Z'
    }]
  };
  const normalized = core.normalize_feeds({pinnacle: {games: [row]}, pinnapi: {games: [row]}}, aliases, []);
  const result = core.evaluate_signals(normalized.games, {minDropPct: 8});

  assert.equal(normalized.games.length, 1);
  assert.equal(normalized.audit.duplicate_records, 1);
  assert.equal(result.signals.length, 1);
  assert.equal(result.signals[0].source, 'pinnacle');
  assert.equal(result.audit.counts.duplicate_signal || 0, 0);
});

test('normaliza e liquida mercados de cantos spread', () => {
  const normalized = core.normalize_feeds({pinnapi: {games: [{
    event_id: 'corners',
    home: 'Home FC',
    away: 'Away FC',
    league: 'Test League',
    kickoff: '2026-03-01T20:00:00Z',
    api: [{
      category: 'cantos',
      market: 'spread',
      designation: 'home',
      points: -2,
      from: 2,
      to: 1.8,
      ts: '2026-03-01T13:59:00Z'
    }]
  }]}}, aliases, []);
  const market = normalized.games[0].markets[0];
  assert.equal(market.market_group, 'corners');
  assert.equal(market.selection, 'home');
  assert.equal(market.line, -2);
});

test('aplica fonte, mercado, queda mínima, odd e consenso', () => {
  const game = makeGame();
  assert.equal(evaluate(game, {source: 'pinnacle'}).signals.length, 0);
  assert.equal(evaluate(game, {minDropPct: 11}).universe.games_without_eligible_signal, 1);
  assert.equal(evaluate(game, {minOdds: 1.9}).signals.length, 0);
  assert.equal(evaluate(game, {marketTypes: ['totals']}).signals.length, 0);

  const totals = [
    {key: 'totals|over|2.5', market_group: 'totals', market_label: 'Over 2.5', selection: 'over', line: 2.5},
    {key: 'totals|over|3.5', market_group: 'totals', market_label: 'Over 3.5', selection: 'over', line: 3.5}
  ].map((identity) => Object.assign({}, makeGame().markets[0], identity));
  const twoLines = Object.assign({}, game, {markets: totals});
  assert.equal(evaluate(twoLines, {consensusGoals: 2}).signals.length, 2);
  assert.equal(evaluate(twoLines, {consensusGoals: 3}).signals.length, 0);

  const sameLineBothSides = Object.assign({}, game, {
    markets: [
      Object.assign({}, totals[0]),
      Object.assign({}, totals[0], {
        key: 'totals|under|2.5',
        market_label: 'Under 2.5',
        selection: 'under'
      })
    ]
  });
  assert.equal(evaluate(sameLineBothSides, {consensusGoals: 2}).signals.length, 0);

  const sameHandicapLine = Object.assign({}, game, {
    markets: [
      Object.assign({}, makeGame().markets[0], {
        key: 'handicaps|home|-1',
        market_group: 'handicaps',
        market_label: 'Handicap casa -1',
        selection: 'home',
        line: -1
      }),
      Object.assign({}, makeGame().markets[0], {
        key: 'handicaps|away|-1',
        market_group: 'handicaps',
        market_label: 'Handicap fora +1',
        selection: 'away',
        line: -1   // linha da casa (ah|h|away é o complemento de ah|h|home)
      })
    ]
  });
  assert.equal(evaluate(sameHandicapLine, {consensusHandicaps: 2}).signals.length, 0);
});

test('resume só sinais liquidados: ROI sem pendentes, acerto contra o implícito e mercados ordenados por acerto', () => {
  const signals = [
    {state: 'WIN', profit_units: 1, stake_units: 1, odd_current: 2, match_id: 'a', market_group: '1x2', real_delta_pct: -10},
    {state: 'LOSS', profit_units: -1, stake_units: 1, odd_current: 2, match_id: 'a', market_group: '1x2', real_delta_pct: -10},
    {state: 'WIN', profit_units: 0.8, stake_units: 1, odd_current: 1.8, match_id: 'b', market_group: 'totals', real_delta_pct: -15},
    {state: 'PENDING', profit_units: null, stake_units: 1, odd_current: 2, match_id: 'c', market_group: 'totals', real_delta_pct: -9},
    {state: 'PUSH', profit_units: 0, stake_units: 1, odd_current: 2, match_id: 'c', market_group: 'handicaps', real_delta_pct: -9}
  ];
  const summary = core.buildQuickProfitSummary(signals, 2);
  assert.equal(summary.resolved, 4);
  assert.equal(summary.profit_units, 0.8);
  assert.equal(summary.roi, 0.8 / 4);            // a pendente não entra no denominador
  assert.equal(summary.hit_rate, 2 / 3);         // o push não é acerto nem falha
  assert.ok(Math.abs(summary.implied - (0.5 + 0.5 + 1 / 1.8) / 3) < 1e-12);
  assert.ok(Math.abs(summary.edge - (2 / 3 - summary.implied)) < 1e-12);
  assert.deepEqual(summary.groups.map((g) => g.label), ['Over/Under golos', '1X2', 'Handicaps']);
  assert.deepEqual(summary.drop_buckets.map((g) => g.label), ['8–12 %', '12–20 %']);
  assert.equal(summary.drop_buckets[0].resolved, 3);
});

test('decisão rápida só diz lucrativo ou prejuízo quando o IC do ROI exclui zero', () => {
  const many = (state, n, odd) => Array.from({length: n}, (_, i) => ({
    state, odd_current: odd, stake_units: 1, match_id: state + i, market_group: '1x2', real_delta_pct: -9,
    profit_units: state === 'WIN' ? odd - 1 : -1
  }));
  assert.equal(core.buildQuickProfitSummary(many('LOSS', 30, 2).concat(many('WIN', 5, 2)), 20).status, 'loss');
  assert.equal(core.buildQuickProfitSummary(many('WIN', 30, 2).concat(many('LOSS', 5, 2)), 20).status, 'profitable');
  assert.equal(core.buildQuickProfitSummary(many('WIN', 15, 2).concat(many('LOSS', 15, 2)), 20).status, 'neutral');
  const short = core.buildQuickProfitSummary(many('WIN', 3, 2), 20);
  assert.equal(short.status, 'neutral');
  assert.equal(short.short_sample, true);
});

test('contadores de sinais acompanham o filtro apenas lucrativos', () => {
  const signals = [
    {state: 'WIN', profit_units: 1, stake_units: 1},
    {state: 'LOSS', profit_units: -1, stake_units: 1},
    {state: 'PENDING', profit_units: null, stake_units: 1}
  ];

  const all = core.filterSignalView(signals, false);
  assert.equal(all.signals.length, 3);
  assert.equal(all.resolved, 2);
  assert.equal(all.pending, 1);

  const profitable = core.filterSignalView(signals, true);
  assert.deepEqual(profitable.signals, [signals[0]]);
  assert.equal(profitable.resolved, 1);
  assert.equal(profitable.pending, 0);
});

test('audita variação real, queda reportada e falta de timestamp', () => {
  const game = makeGame({
    market: {
      drops: [{
        timestamp: '2026-03-01T13:59:00Z',
        odd_open: 2,
        odd_current: 1.8,
        reported_drop_pct: 9.9,
        source: 'pinnapi',
        is_live: false
      }],
      audit_samples: []
    }
  });
  const result = evaluate(game);
  assert.equal(result.signals[0].real_delta_pct, -9.999999999999998);
  assert.ok(result.audit.counts.rounding_difference >= 1);
  assert.equal(evaluate(makeGame({
    market: {audit_samples: [{open: 2, current: 1.8, reported: 10, timestamp: null, source: 'pinnacle'}]}
  })).audit.counts.missing_timestamp, 1);
  const falseDrop = makeGame({
    market: {drops: [{
      timestamp: '2026-03-01T13:59:00Z',
      odd_open: 2,
      odd_current: 2.1,
      reported_drop_pct: 10,
      source: 'pinnapi',
      is_live: false
    }]}
  });
  assert.equal(evaluate(falseDrop).audit.counts.odds_rose, 1);
});

test('liquida 1X2, totais, handicap inteiro, quartos, push, void e pendente', () => {
  const settle = (market, score, status) => core.settle(
    Object.assign({is_live: false}, market),
    {home_goals: score[0], away_goals: score[1], status: status || 'finished'}
  ).state;
  const handicap = (line) => ({market_group: 'handicaps', selection: 'home', line});

  assert.equal(settle({market_group: '1x2', selection: 'home'}, [2, 0]), 'WIN');
  assert.equal(settle({market_group: '1x2', selection: 'home'}, [1, 1]), 'LOSS');
  assert.equal(settle({market_group: '1x2', selection: 'draw'}, [1, 1]), 'WIN');
  assert.equal(settle({market_group: 'totals', selection: 'over', line: 2.5}, [2, 1]), 'WIN');
  assert.equal(settle({market_group: 'totals', selection: 'under', line: 2}, [1, 1]), 'PUSH');
  assert.equal(settle(handicap(-1), [1, 0]), 'PUSH');
  assert.equal(settle(handicap(-1), [2, 0]), 'WIN');
  assert.equal(settle(handicap(-1), [0, 0]), 'LOSS');
  assert.equal(settle(handicap(-0.25), [1, 1]), 'HALF_LOSS');
  assert.equal(settle(handicap(-0.75), [1, 0]), 'HALF_WIN');
  assert.equal(settle(handicap(-1.75), [2, 0]), 'HALF_WIN');
  assert.equal(core.settle({market_group: '1x2', selection: 'home'}, {status: 'cancelled'}).state, 'VOID');
  assert.equal(core.settle({market_group: '1x2', selection: 'home'}, {}).state, 'PENDING');
});

test('handicap ao vivo liquida só a variação desde o resultado no instante da entrada', () => {
  const game = makeGame({
    home_goals: 2,
    away_goals: 0,
    result_available_utc: '2026-03-01T22:00:00Z',
    market: {
      key: 'handicaps|home|-0.5',
      market_group: 'handicaps',
      market_label: 'Handicap casa -0.5',
      selection: 'home',
      line: -0.5,
      drops: [{
        timestamp: '2026-03-01T21:00:00Z',
        odd_open: 2,
        odd_current: 1.8,
        reported_drop_pct: 10,
        source: 'pinnapi',
        is_live: true,
        score_at_signal: [1, 0]
      }]
    }
  });
  const result = evaluate(game, {includeLive: true});
  assert.equal(result.signals.length, 1);
  assert.equal(result.signals[0].state, 'WIN');
  assert.equal(result.signals[0].decision_utc, '2026-03-01T21:00:00Z');
});

test('exclui snapshots posteriores ao corte e reporta o motivo na auditoria', () => {
  const game = makeGame({entry: '2026-03-01T14:01:00Z'});
  const result = evaluate(game);
  assert.equal(result.signals.length, 0);
  assert.equal(result.audit.counts.post_cutoff_snapshot, 1);
});

test('ROI usa a stake liquidada e uma derrota perde uma unidade, não o lucro da vitória', () => {
  const win = makeGame({
    match_id: 'win',
    home_goals: 2,
    away_goals: 0,
    market: {drops: [{
      timestamp: '2026-03-01T13:59:00Z',
      odd_open: 2.4,
      odd_current: 2,
      reported_drop_pct: 16.67,
      source: 'pinnapi',
      is_live: false
    }]}
  });
  const loss = makeGame({
    match_id: 'loss',
    home_goals: 0,
    away_goals: 2,
    market: {drops: [{
      timestamp: '2026-03-01T13:59:00Z',
      odd_open: 3,
      odd_current: 2,
      reported_drop_pct: 33.33,
      source: 'pinnapi',
      is_live: false
    }]}
  });
  const result = core.evaluate_signals([win, loss], {minDropPct: 8});
  assert.equal(result.flat_stake.stake_units, 2);
  assert.equal(result.flat_stake.profit_units, 0);
  assert.equal(result.flat_stake.roi, 0);
  assert.equal(result.flat_stake.max_losing_streak, 1);
  assert.equal(result.flat_stake.max_drawdown, 1);
  const withPending = core.evaluate_signals([
    makeGame({match_id: 'resolved', home_goals: 2, away_goals: 0}),
    makeGame({match_id: 'pending', home_goals: null, away_goals: null, result_available_utc: null})
  ], {minDropPct: 8});
  assert.equal(withPending.flat_stake.stake_units, 2);
  assert.equal(withPending.flat_stake.profit_units, 0.8);
  assert.equal(withPending.flat_stake.roi, 0.8);   // ROI só sobre liquidadas
  assert.equal(withPending.flat_stake.yield, 0.8);
});

test('push interrompe a sequência de perdas e drawdown acompanha o lucro acumulado', () => {
  const lossOne = makeGame({match_id: 'a', home_goals: 0, away_goals: 1});
  const push = makeGame({
    match_id: 'b',
    kickoff: '2026-03-02T20:00:00Z',
    home_goals: 1,
    away_goals: 1,
    market: {
      key: 'totals|under|2',
      market_group: 'totals',
      market_label: 'Under 2',
      selection: 'under',
      line: 2
    }
  });
  const lossTwo = makeGame({
    match_id: 'c',
    kickoff: '2026-03-03T20:00:00Z',
    home_goals: 0,
    away_goals: 1
  });
  const result = core.evaluate_signals([lossOne, push, lossTwo], {minDropPct: 8});
  assert.equal(result.flat_stake.losses, 2);
  assert.equal(result.flat_stake.pushes, 1);
  assert.equal(result.flat_stake.max_losing_streak, 1);
  assert.equal(result.flat_stake.max_drawdown, 2);
});

test('sinais sem resultado são pendentes e não contam como derrotas', () => {
  const pending = makeGame({home_goals: null, away_goals: null, result_available_utc: null});
  const result = evaluate(pending);
  assert.equal(result.signals[0].state, 'PENDING');
  assert.equal(result.flat_stake.pending, 1);
  assert.equal(result.flat_stake.losses, 0);
  assert.equal(result.flat_stake.profit_units, 0);
});

test('Kelly só aposta após a amostra configurada ficar disponível antes da decisão', () => {
  const games = [];
  for (let i = 0; i < 21; i++) {
    const kickoff = new Date(Date.parse('2026-03-01T20:00:00Z') + i * 24 * 60 * 60 * 1000).toISOString();
    const isWin = i < 12;
    games.push(makeGame({
      match_id: 'kelly-' + i,
      kickoff,
      home_goals: isWin ? 2 : 0,
      away_goals: isWin ? 0 : 2
    }));
  }
  const result = core.evaluate_signals(games, {minDropPct: 8, kellyMinSamples: 20, kellyMinProbability: 0.52});
  assert.ok(result.fractional_kelly.rows.slice(0, 20).every((row) => row.stake_units === 0));
  assert.equal(result.fractional_kelly.rows[20].kelly_samples, 20);
  assert.ok(result.fractional_kelly.rows[20].stake_units > 0);
  assert.equal(result.fractional_kelly.yield,
    result.fractional_kelly.profit_units / result.fractional_kelly.settled_stake_units);
});

test('Kelly não usa um resultado antes do timestamp de disponibilidade', () => {
  const games = [
    makeGame({
      match_id: 'early-win',
      kickoff: '2026-03-01T20:00:00Z',
      home_goals: 2,
      away_goals: 0,
      result_available_utc: '2026-03-02T15:00:00Z'
    }),
    makeGame({
      match_id: 'before-availability',
      kickoff: '2026-03-02T20:00:00Z',
      home_goals: 2,
      away_goals: 0,
      result_available_utc: '2026-03-03T15:00:00Z'
    }),
    makeGame({
      match_id: 'after-availability',
      kickoff: '2026-03-03T20:00:00Z',
      home_goals: 2,
      away_goals: 0
    })
  ];
  const result = core.evaluate_signals(games, {minDropPct: 8, kellyMinSamples: 1, kellyMinProbability: 0.52});
  assert.equal(result.fractional_kelly.rows[1].kelly_samples, 0);
  assert.equal(result.fractional_kelly.rows[1].stake_units, 0);
  assert.equal(result.fractional_kelly.rows[2].kelly_samples, 1);
  assert.ok(result.fractional_kelly.rows[2].stake_units > 0);
});

test('amostras dos cinco jogos históricos reconciliam apenas os resultados existentes', () => {
  const fixture = JSON.parse(fs.readFileSync(path.join(__dirname, 'fixtures/backtest-pinnapi-samples.json'), 'utf8'));
  const normalized = core.normalize_feeds({pinnapi: fixture}, aliases, resultFeeds);
  const byFixture = new Map(normalized.games.map((game) => [game.match_id, game]));
  const expected = [
    ['1641985932', [4, 1]],
    ['1641985931', null],
    ['1641978879', null],
    ['1641979881', null],
    ['1641978881', [2, 1]]
  ];

  assert.equal(normalized.games.length, 5);
  for (const [eventId, score] of expected) {
    const game = normalized.games.find((row) => row.match_id === eventId);
    assert.ok(game, eventId);
    assert.deepEqual(score === null ? null : [game.home_goals, game.away_goals], score);
  }
  const cska = normalized.games.find((game) => game.match_id === '1641985932');
  assert.equal(cska.markets[0].drops[0].odd_open, 5.59);
  assert.equal(cska.markets[0].drops[0].odd_current, 5.17);
  const result = core.evaluate_signals(normalized.games, {minDropPct: 0, source: 'pinnapi'});
  assert.equal(result.universe.games_total, 5);
  assert.equal(result.universe.games_with_usable_odds, 5);
  assert.equal(result.universe.signals_triggered, 0);
  assert.ok(result.audit.counts.post_cutoff_snapshot >= 1);
  assert.ok(result.audit.counts.stale_snapshot >= 1);
});


test('upcomingSignals12h filtra janela de 12h, exclui iniciados/sem sinal/sem timestamp e ordena/agrupa por jogo', function () {
  var core = (typeof BacktestCore !== 'undefined') ? BacktestCore : require('../docs/backtest-core.js');
  var nowMs = Date.parse('2026-06-15T12:00:00Z');
  var games = [
    {
      match_id: 'g-later-1',
      home_team: 'FC Porto',
      away_team: 'SL Benfica',
      competition: 'Liga Portugal',
      kickoff_utc: '2026-06-15T22:00:00Z',
      home_goals: null,
      away_goals: null,
      markets: [
        {
          key: 'totals|over|2.5',
          market_group: 'totals',
          market_label: 'Over/Under 2.5',
          selection: 'over',
          line: 2.5,
          source: 'pinnacle',
          sources: ['pinnacle'],
          kickoff_utc: '2026-06-15T22:00:00Z',
          odd_open: 2.0,
          odd_current: 1.75,
          observations: [],
          drops: [
            {source: 'pinnacle', timestamp: '2026-06-15T11:30:00Z', odd_open: 2.0, odd_current: 1.75, reported_drop_pct: 12.5, is_live: false},
            {source: 'pinnacle', timestamp: '2026-06-15T10:30:00Z', odd_open: 2.0, odd_current: 1.80, reported_drop_pct: 10.0, is_live: false}
          ]
        },
        {
          key: '1x2|home|null',
          market_group: '1x2',
          market_label: '1X2',
          selection: 'home',
          line: null,
          source: 'pinnapi',
          sources: ['pinnapi'],
          kickoff_utc: '2026-06-15T22:00:00Z',
          odd_open: 2.2,
          odd_current: 1.9,
          observations: [],
          drops: [
            {source: 'pinnapi', timestamp: '2026-06-15T11:10:00Z', odd_open: 2.2, odd_current: 1.9, reported_drop_pct: 13.6, is_live: false}
          ]
        }
      ]
    },
    {
      match_id: 'g-earlier-1',
      home_team: 'Sporting CP',
      away_team: 'SC Braga',
      competition: 'Liga Portugal',
      kickoff_utc: '2026-06-15T15:30:00Z',
      home_goals: null,
      away_goals: null,
      markets: [
        {
          key: 'totals|over|2.5',
          market_group: 'totals',
          market_label: 'Over/Under 2.5',
          selection: 'over',
          line: 2.5,
          source: 'pinnacle',
          sources: ['pinnacle'],
          kickoff_utc: '2026-06-15T15:30:00Z',
          odd_open: 2.0,
          odd_current: 1.78,
          observations: [],
          drops: [
            {source: 'pinnacle', timestamp: '2026-06-15T11:00:00Z', odd_open: 2.0, odd_current: 1.78, reported_drop_pct: 11.0, is_live: false}
          ]
        }
      ]
    },
    {
      match_id: 'g-outside-13h',
      home_team: 'Real Madrid',
      away_team: 'Barcelona',
      competition: 'La Liga',
      kickoff_utc: '2026-06-16T01:00:00Z',
      markets: [
        {
          key: 'totals|over|2.5',
          market_group: 'totals',
          market_label: 'Over/Under 2.5',
          selection: 'over',
          line: 2.5,
          source: 'pinnacle',
          sources: ['pinnacle'],
          kickoff_utc: '2026-06-16T01:00:00Z',
          odd_open: 2.0,
          odd_current: 1.7,
          observations: [],
          drops: [{source: 'pinnacle', timestamp: '2026-06-15T10:00:00Z', odd_open: 2.0, odd_current: 1.7, is_live: false}]
        }
      ]
    },
    {
      match_id: 'g-started',
      home_team: 'Ajax',
      away_team: 'PSV',
      competition: 'Eredivisie',
      kickoff_utc: '2026-06-15T11:30:00Z',
      markets: [
        {
          key: 'totals|over|2.5',
          market_group: 'totals',
          market_label: 'Over/Under 2.5',
          selection: 'over',
          line: 2.5,
          source: 'pinnacle',
          sources: ['pinnacle'],
          kickoff_utc: '2026-06-15T11:30:00Z',
          odd_open: 2.0,
          odd_current: 1.7,
          observations: [],
          drops: [{source: 'pinnacle', timestamp: '2026-06-15T05:00:00Z', odd_open: 2.0, odd_current: 1.7, is_live: false}]
        }
      ]
    },
    {
      match_id: 'g-future-no-signal',
      home_team: 'Lille',
      away_team: 'Lyon',
      competition: 'Ligue 1',
      kickoff_utc: '2026-06-15T18:00:00Z',
      markets: [
        {
          key: 'totals|over|2.5',
          market_group: 'totals',
          market_label: 'Over/Under 2.5',
          selection: 'over',
          line: 2.5,
          source: 'pinnacle',
          sources: ['pinnacle'],
          kickoff_utc: '2026-06-15T18:00:00Z',
          odd_open: 2.0,
          odd_current: 1.96,
          observations: [],
          drops: [{source: 'pinnacle', timestamp: '2026-06-15T10:00:00Z', odd_open: 2.0, odd_current: 1.96, reported_drop_pct: 2.0, is_live: false}]
        }
      ]
    },
    {
      match_id: 'g-no-timestamp',
      home_team: 'Celtic',
      away_team: 'Rangers',
      competition: 'Premiership',
      kickoff_utc: '2026-06-15T19:00:00Z',
      markets: [
        {
          key: 'totals|over|2.5',
          market_group: 'totals',
          market_label: 'Over/Under 2.5',
          selection: 'over',
          line: 2.5,
          source: 'pinnacle',
          sources: ['pinnacle'],
          kickoff_utc: '2026-06-15T19:00:00Z',
          odd_open: 2.0,
          odd_current: 1.7,
          observations: [],
          drops: [{source: 'pinnacle', timestamp: null, odd_open: 2.0, odd_current: 1.7, is_live: false}]
        }
      ]
    },
    {
      match_id: 'g-bad-timestamp',
      home_team: 'Inter',
      away_team: 'Milan',
      competition: 'Serie A',
      kickoff_utc: '2026-06-15T20:00:00Z',
      markets: [
        {
          key: 'totals|over|2.5',
          market_group: 'totals',
          market_label: 'Over/Under 2.5',
          selection: 'over',
          line: 2.5,
          source: 'pinnacle',
          sources: ['pinnacle'],
          kickoff_utc: '2026-06-15T20:00:00Z',
          odd_open: 2.0,
          odd_current: 1.7,
          observations: [],
          drops: [{source: 'pinnacle', timestamp: 'data-invalida', odd_open: 2.0, odd_current: 1.7, is_live: false}]
        }
      ]
    }
  ];

  var res = core.upcomingSignals12h(games, {minDropPct: 8, minOdds: 1.5, maxOdds: 3.5}, {nowMs: nowMs, windowHours: 12});
  assert.equal(res.games_in_12h, 5);
  assert.equal(res.games_with_signals, 2);
  assert.equal(res.pending_signals_count, 3);
  assert.equal(res.groups[0].match_id, 'g-earlier-1');
  assert.equal(res.groups[1].match_id, 'g-later-1');
  assert.equal(res.groups[1].signals.length, 2);   // os dois mercados do jogo, sem atalho de teste no código
  assert.ok(res.signals.every(function (row) { return row.status_label === 'PRÉ-JOGO / PENDENTE' && row.state === 'PENDING'; }));
});

test('upcomingSignals12h respeita filtros de fonte/mercado/odds/queda, viragem de mês e não altera evaluate_signals', function () {
  var core = (typeof BacktestCore !== 'undefined') ? BacktestCore : require('../docs/backtest-core.js');
  var nowMs = Date.parse('2026-05-31T23:30:00Z');
  var game = {
    match_id: 'g-month-rollover',
    home_team: 'Boavista',
    away_team: 'Vitória SC',
    competition: 'Liga Portugal',
    kickoff_utc: '2026-06-01T01:00:00Z',
    home_goals: 2,
    away_goals: 1,
    markets: [
      {
        key: 'totals|over|2.5',
        market_group: 'totals',
        market_label: 'Over/Under 2.5',
        selection: 'over',
        line: 2.5,
        source: 'pinnapi',
        sources: ['pinnapi'],
        kickoff_utc: '2026-06-01T01:00:00Z',
        odd_open: 2.0,
        odd_current: 1.75,
        observations: [],
        // 18:00 serve o backtest (corte 19:00); 22:45 é o snapshot recente das próximas 12 h (≤ 120 min antes das 23:30).
        drops: [
          {source: 'pinnapi', timestamp: '2026-05-31T18:00:00Z', odd_open: 2.0, odd_current: 1.75, reported_drop_pct: 12.5, is_live: false},
          {source: 'pinnapi', timestamp: '2026-05-31T22:45:00Z', odd_open: 2.0, odd_current: 1.75, reported_drop_pct: 12.5, is_live: false}
        ]
      }
    ]
  };

  var onlyPinnacle = core.upcomingSignals12h([game], {source: 'pinnacle', minDropPct: 8}, {nowMs: nowMs, windowHours: 12});
  assert.equal(onlyPinnacle.games_with_signals, 0);

  var onlyCorners = core.upcomingSignals12h([game], {source: 'pinnapi', marketTypes: ['corners'], minDropPct: 8}, {nowMs: nowMs, windowHours: 12});
  assert.equal(onlyCorners.games_with_signals, 0);

  var highDrop = core.upcomingSignals12h([game], {source: 'pinnapi', minDropPct: 20}, {nowMs: nowMs, windowHours: 12});
  assert.equal(highDrop.games_with_signals, 0);

  var outOfOdds = core.upcomingSignals12h([game], {source: 'pinnapi', marketTypes: ['totals'], minDropPct: 8, minOdds: 1.8, maxOdds: 2.5}, {nowMs: nowMs, windowHours: 12});
  assert.equal(outOfOdds.games_with_signals, 0);

  var matched = core.upcomingSignals12h([game], {source: 'pinnapi', marketTypes: ['totals'], minDropPct: 8, minOdds: 1.5, maxOdds: 2.0}, {nowMs: nowMs, windowHours: 12});
  assert.equal(matched.games_with_signals, 1);
  assert.equal(matched.pending_signals_count, 1);

  var hist = core.evaluate_signals([game], {source: 'pinnapi', marketTypes: ['totals'], minDropPct: 8, minOdds: 1.5, maxOdds: 2.0});
  assert.equal(hist.signals.length, 1);
  assert.equal(hist.signals[0].state, 'WIN');
});


test('usa generated_at_utc como timestamp do snapshot agregado, sem ultrapassar o corte do backtest', () => {
  const feed = {
    generated_at_utc: '2026-06-15T12:50:00Z',
    upcoming: [{
      event_id: 'snapshot-feed',
      home: 'Home FC',
      away: 'Away FC',
      league: 'Test League',
      kickoff: '2026-06-15T18:00:00Z',
      moves: [{k: 'tot|2.5|over', o: 2, c: 1.75, drop: 12.5}]
    }]
  };
  const normalized = core.normalize_feeds({pinnapi: feed}, aliases, []);
  const game = normalized.games[0];
  assert.equal(Date.parse(game.markets[0].drops[0].timestamp), Date.parse(feed.generated_at_utc));

  const future = core.upcomingSignals12h([game], {source: 'pinnapi', minDropPct: 8}, {
    nowMs: Date.parse('2026-06-15T13:00:00Z'),
    windowHours: 12
  });
  assert.equal(future.games_with_signals, 1);
  assert.equal(future.pending_signals_count, 1);
  assert.equal(Date.parse(future.signals[0].decision_utc), Date.parse(feed.generated_at_utc));
  assert.equal(future.signals[0].timestamp_basis, 'feed_generated_at');

  const historical = core.evaluate_signals([game], {source: 'pinnapi', minDropPct: 8});
  assert.equal(historical.signals.length, 0);
  assert.equal(historical.audit.counts.post_cutoff_snapshot, 1);
});

test('audita snapshots agregados antigos e resumos sem timestamp', () => {
  const stale = core.normalize_feeds({pinnapi: {
    generated_at_utc: '2026-06-15T09:00:00Z',
    upcoming: [{
      event_id: 'stale-feed',
      home: 'Home FC',
      away: 'Away FC',
      league: 'Test League',
      kickoff: '2026-06-15T18:00:00Z',
      moves: [{k: 'tot|2.5|over', o: 2, c: 1.7, drop: 15}]
    }]
  }}, aliases, []);
  const staleResult = core.upcomingSignals12h(stale.games, {source: 'pinnapi'}, {
    nowMs: Date.parse('2026-06-15T13:00:00Z'),
    windowHours: 12
  });
  assert.equal(staleResult.games_with_signals, 0);
  assert.equal(staleResult.audit.counts.stale_snapshot, 1);
  assert.equal(staleResult.games_without_signals[0].home_team, 'Home FC');

  const untimed = core.normalize_feeds({pinnapi: {
    upcoming: [{
      event_id: 'untimed-feed',
      home: 'Home FC',
      away: 'Away FC',
      league: 'Test League',
      kickoff: '2026-06-15T18:00:00Z',
      moves: [{k: 'tot|2.5|over', o: 2, c: 1.7, drop: 15}]
    }]
  }}, aliases, []);
  const untimedResult = core.upcomingSignals12h(untimed.games, {source: 'pinnapi'}, {
    nowMs: Date.parse('2026-06-15T13:00:00Z'),
    windowHours: 12
  });
  assert.equal(untimedResult.games_with_signals, 0);
  assert.equal(untimedResult.audit.counts.missing_timestamp, 1);
});

test('handicap: a linha guardada é a da casa e o lado fora liquida com a linha oposta', () => {
  const settle = (selection, line, h, a) => core.settle({market_group: 'handicaps', selection, line, is_live: false},
    {home_goals: h, away_goals: a, status: 'ok'}).state;
  assert.equal(settle('away', -0.5, 1, 1), 'WIN');    // casa −0,5 / fora +0,5, empate
  assert.equal(settle('home', -0.5, 1, 1), 'LOSS');
  assert.equal(settle('away', 1, 3, 1), 'LOSS');      // casa +1 / fora −1, casa ganha
  assert.equal(settle('away', -0.25, 0, 0), 'HALF_WIN');
  assert.equal(settle('home', -0.25, 0, 0), 'HALF_LOSS');
  // drops_api traz a linha do próprio lado: fora −0,25 é guardado como linha da casa +0,25
  const n = core.normalize_feeds({pinnapi: {finished: [{event_id: 'x', home: 'H', away: 'A', league: 'L', kickoff: '2026-03-01T20:00:00Z',
    api: [{market: 'spread', designation: 'away', points: -0.25, from: 2, to: 1.8, ts: '2026-03-01T13:59:00Z'}]}]}}, aliases, []);
  assert.equal(n.games[0].markets[0].line, 0.25);
  assert.equal(n.games[0].markets[0].market_label, 'Handicap fora -0.25');
});

test('golos por equipa liquidam e são um tipo de mercado próprio', () => {
  const g = {home_goals: 2, away_goals: 0, status: 'ok'};
  assert.equal(core.settle({market_group: 'team_totals', selection: {team: 'home', side: 'over'}, line: 1.5}, g).state, 'WIN');
  assert.equal(core.settle({market_group: 'team_totals', selection: {team: 'away', side: 'under'}, line: 0.5}, g).state, 'WIN');
  assert.equal(core.settle({market_group: 'team_totals', selection: {team: 'away', side: 'over'}, line: 0.5}, g).state, 'LOSS');
  assert.ok(core.MARKET_GROUPS.includes('team_totals'));
  assert.ok(!core.MARKET_GROUPS.includes('corners') && !core.MARKET_GROUPS.includes('cards'));
});

test('histórico p6: entrada 6 h antes do início, queda desde a abertura e liquidação pelo resultado', () => {
  const hist = {version: 1, entry_hours: 6, games: [{id: 'h1', ko: '2026-12-01T20:00:00Z', h: 'Home FC', a: 'Away FC', lg: 'L',
    ft: [1, 2], st: '2026-12-01T22:30:00Z', m: {'tot|2.5|over': [2.0, 1.8], 'ml|home': [2.0, 1.95], 'ah|-0.5|away': [2.0, 1.8]}}]};
  const n = core.normalize_feeds({pinnacle_hist: hist}, aliases, []);
  assert.equal(n.games.length, 1);
  const r = core.evaluate_signals(n.games, {minDropPct: 8});
  assert.deepEqual(r.signals.map((s) => [s.market_label, s.state]).sort(), [['Handicap fora 0.5', 'WIN'], ['Over 2.5', 'WIN']]);
  assert.equal(r.signals[0].decision_utc, '2026-12-01T14:00:00.000Z');
  assert.equal(r.audit.counts.post_cutoff_snapshot || 0, 0);
  assert.equal(r.flat_stake.resolved, 2);
});
