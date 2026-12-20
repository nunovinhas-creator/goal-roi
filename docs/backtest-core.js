(function (root, factory) {
  var api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.BacktestCore = api;
})(typeof self !== 'undefined' ? self : this, function () {
  'use strict';

  var DAY = 24 * 60 * 60 * 1000;
  // Cantos e cartões ficam fora: nenhuma fonte de resultados traz essas estatísticas (ficariam sempre pendentes).
  var MARKET_GROUPS = ['1x2', 'handicaps', 'totals', 'team_totals'];
  var DEFAULT_PARAMS = {
    source: 'both',
    includeLive: false,
    minDropPct: 8,
    minOdds: 1.5,
    maxOdds: 3.5,
    consensusGoals: 1,
    consensusHandicaps: 1,
    marketTypes: MARKET_GROUPS.slice(),
    entryHours: 6,
    maxEntryAgeMinutes: 120,
    kellyFraction: 0.25,
    maxStake: 5,
    minStake: 0.01,
    kellyMinProbability: 0.52,
    kellyMinSamples: 20,
    startingBankroll: 100
  };

  function number(value) {
    if (value === null || value === undefined || value === '') return null;
    var n = Number(value);
    return Number.isFinite(n) ? n : null;
  }

  function scoreAtSignal(value) {
    if (Array.isArray(value) && value.length === 2 && value.every(function (goal) { return Number.isInteger(goal) && goal >= 0; })) return value.slice();
    if (typeof value === 'string') {
      var match = value.match(/^\s*(\d+)\s*[-:–]\s*(\d+)\s*$/);
      if (match) return [Number(match[1]), Number(match[2])];
    }
    if (value && typeof value === 'object') {
      var home = number(value.home), away = number(value.away);
      if (Number.isInteger(home) && home >= 0 && Number.isInteger(away) && away >= 0) return [home, away];
    }
    return null;
  }

  function timestamp(value) {
    if (typeof value === 'number' && Number.isFinite(value)) {
      var millis = value > 1e12 ? value : value * 1000;
      return Number.isFinite(new Date(millis).getTime()) ? new Date(millis).toISOString() : null;
    }
    if (typeof value !== 'string' || !value.trim()) return null;
    var millis = Date.parse(value);
    return Number.isFinite(millis) ? new Date(millis).toISOString() : null;
  }

  function normalizedText(value) {
    return String(value || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '')
      .toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim().replace(/\s+/g, ' ');
  }

  function csvRow(text) {
    var cells = [], cell = '', quoted = false;
    for (var i = 0; i < text.length; i++) {
      var c = text[i];
      if (c === '"' && quoted && text[i + 1] === '"') { cell += '"'; i++; }
      else if (c === '"') quoted = !quoted;
      else if (c === ',' && !quoted) { cells.push(cell); cell = ''; }
      else cell += c;
    }
    cells.push(cell);
    return cells;
  }

  function aliasMap(input) {
    var pairs = [];
    if (typeof input === 'string') {
      var lines = input.replace(/^\uFEFF/, '').split(/\r?\n/).filter(Boolean);
      if (!lines.length) return {};
      var headers = csvRow(lines[0]);
      lines.slice(1).forEach(function (line) {
        var cells = csvRow(line), row = {};
        headers.forEach(function (key, i) { row[key] = cells[i] || ''; });
        var alias = row.nome_fonte || row.alias || row.name;
        var canonical = row.nome_canonico || row.canonical;
        if (alias && canonical) pairs.push([alias, canonical]);
      });
    } else if (Array.isArray(input)) {
      input.forEach(function (row) {
        if (!row || typeof row !== 'object') return;
        var alias = row.nome_fonte || row.alias || row.name;
        var canonical = row.nome_canonico || row.canonical;
        if (alias && canonical) pairs.push([alias, canonical]);
      });
    } else if (input && input.__prepared) {
      return input;
    } else if (input && typeof input === 'object') {
      Object.keys(input).forEach(function (alias) { if (input[alias]) pairs.push([alias, input[alias]]); });
    } else return {};
    var candidates = new Map(), canonicalNames = new Map();
    pairs.forEach(function (pair) {
      var alias = normalizedText(pair[0]), canonical = String(pair[1]).trim();
      if (!alias || !canonical) return;
      if (!candidates.has(alias)) candidates.set(alias, new Set());
      candidates.get(alias).add(canonical);
      canonicalNames.set(normalizedText(canonical), canonical);
    });
    var map = Object.defineProperty({}, '__prepared', {value: true});
    canonicalNames.forEach(function (canonical, key) { map[key] = canonical; });
    candidates.forEach(function (values, alias) {
      if (values.size === 1) map[alias] = Array.from(values)[0];
    });
    return map;
  }

  function canonicalTeam(value, aliases) {
    var normalizedAliases = aliases && aliases.__prepared ? aliases : aliasMap(aliases);
    var name = String(value || '').replace(/\s*\((?:bookings|corners|cards)\)\s*$/i, '').trim();
    return normalizedAliases[normalizedText(name)] || name;
  }

  function normalizedCompetition(value) {
    var text = normalizedText(value).replace(/^uefa\s+/, '').replace(/^europa\s+conference\s+league$/, 'conference league');
    return text;
  }

  function normalizedTeamIdentity(value) {
    return normalizedText(value).replace(/^(?:pfc|fc|fk|kf|sc|cf)\s+/, '');
  }

  function marketIdentity(group, selection, line) {
    var side = selection && typeof selection === 'object' ? selection.team + '-' + selection.side : selection;
    return [group, side, line === null || line === undefined ? '' : line].join('|');
  }

  function quarterResult(diff, line) {
    var parts = Number.isInteger(line * 2) ? [line] : [line - 0.25, line + 0.25];
    return parts.reduce(function (sum, part) {
      var result = diff + part;
      return sum + (result > 0 ? 1 : result < 0 ? -1 : 0);
    }, 0) / parts.length;
  }

  function selectionLabel(group, selection, line, category) {
    var shownLine = line === null ? '' : String(line);
    if (group === '1x2') return {home: 'Vitória casa', draw: 'Empate', away: 'Vitória fora'}[selection] || selection;
    // A linha guardada é sempre a da casa; o lado fora tem a linha oposta (ah|h|away é o complemento de ah|h|home).
    if (group === 'handicaps') return 'Handicap ' + (selection === 'home' ? 'casa ' + shownLine : 'fora ' + (line === null ? '' : String(-line || 0)));
    if (group === 'totals') return (selection === 'over' ? 'Over ' : 'Under ') + shownLine;
    if (group === 'corners' || group === 'cards') {
      var prefix = group === 'corners' ? 'Cantos ' : 'Cartões ';
      return prefix + (selection === 'over' || selection === 'under' ? selection + ' ' + shownLine
        : 'handicap ' + (selection === 'home' ? 'casa ' : 'fora ') + shownLine);
    }
    if (group === 'team_totals') return 'Golos ' + (selection.team === 'home' ? 'casa ' : 'fora ') + selection.side + ' ' + shownLine;
    return category || String(selection || '');
  }

  function keyParts(key) {
    var bits = String(key || '').split('|');
    if (bits[0] === 'ml' && ['home', 'draw', 'away'].includes(bits[1])) {
      return {group: '1x2', selection: bits[1], line: null};
    }
    if (bits[0] === 'ah' && bits.length >= 3) {
      var handicap = number(bits[1]);
      if (handicap !== null && ['home', 'away'].includes(bits[2])) return {group: 'handicaps', selection: bits[2], line: handicap};
    }
    if (bits[0] === 'tot' && bits.length >= 3) {
      var totalLine = number(bits[1]);
      if (totalLine !== null && ['over', 'under'].includes(bits[2])) return {group: 'totals', selection: bits[2], line: totalLine};
    }
    if (bits[0] === 'tt' && bits.length >= 4) {
      var teamLine = number(bits[2]);
      if (teamLine !== null && ['home', 'away'].includes(bits[1]) && ['over', 'under'].includes(bits[3])) {
        return {group: 'team_totals', selection: {team: bits[1], side: bits[3]}, line: teamLine};
      }
    }
    return null;
  }

  function histRows(feed, source) {
    if (!feed || typeof feed !== 'object' || !Array.isArray(feed.games)) return [];
    return feed.games.map(function (g) {
      return {row: {fixtureId: g.id, kickoff: g.ko, home: g.h, away: g.a, league: g.lg, ft: g.ft, settled_at: g.st,
        _hist: g.m, _entry_hours: feed.entry_hours}, source: source, kind: 'hist'};
    });
  }

  function feedRows(feed, source) {
    if (!feed || typeof feed !== 'object') return [];
    var rows = [];
    var feedSnapshotAt = timestamp(feed.generated_at_utc || feed.generated_at || feed.updated_at_utc || feed.updated_at);
    ['games', 'finished', 'upcoming', 'live'].forEach(function (key) {
      if (Array.isArray(feed[key])) rows = rows.concat(feed[key].map(function (row) {
        return {row: Object.assign({}, row, {
          api: Array.isArray(row.api) ? row.api.slice() : row.api,
          _feed_snapshot_timestamp: feedSnapshotAt
        }), source: source, kind: key};
      }));
    });
    if (feed.drops_api && Array.isArray(feed.drops_api.rows)) {
      var byId = new Map(rows.map(function (entry) {
        return [String(entry.row.event_id || entry.row.fixtureId || ''), entry];
      }));
      feed.drops_api.rows.forEach(function (row) {
        var id = String(row.parent_id || row.event_id || '');
        var parent = byId.get(id);
        if (parent) {
          if (!Array.isArray(parent.row.api)) parent.row.api = [];
          parent.row.api.push(row);
        } else rows.push({row: row, source: source, kind: 'drops_api'});
      });
    }
    return rows;
  }

  function rawMatch(row, source, kind, aliases) {
    var kickoff = timestamp(row.kickoff || row.starts || row.start_ts || row.event_date);
    var home = canonicalTeam(row.home || row.participant1Name, aliases);
    var away = canonicalTeam(row.away || row.participant2Name, aliases);
    var competition = String(row.league || row.competition || row.league_name || '');
    var id = row.parent_id || row.event_id || row.fixtureId || row.fixture_id || row.match_id || null;
    return {
      id: id === null ? null : String(id),
      home: home,
      away: away,
      competition: competition,
      kickoff: kickoff,
      isLive: row.is_live === true || row.status === 'em curso',
      status: row.status || null,
      source: source,
      kind: kind
    };
  }

  function marketFromApi(row, source, event) {
    var market = String(row.market || row.market_type || '').toLowerCase();
    var category = String(row.category || '').toLowerCase();
    var group, selection = String(row.designation || row.outcome || row.selection || '').toLowerCase();
    var line = number(row.points);
    if (category.indexOf('cart') >= 0 || category.indexOf('book') >= 0) group = 'cards';
    else if (category.indexOf('cant') >= 0 || category.indexOf('corner') >= 0) group = 'corners';
    else if (market === 'moneyline' || market === '1x2' || market === 'ml') {
      group = '1x2';
    } else if (market === 'total' || market === 'totals') {
      group = 'totals';
    } else if (market === 'spread' || market.indexOf('handicap') >= 0) {
      group = 'handicaps';
    }
    if (!group) return null;
    if (['1', 'home', 'h'].includes(selection)) selection = 'home';
    else if (['x', 'draw', 'tie'].includes(selection)) selection = 'draw';
    else if (['2', 'away', 'a'].includes(selection)) selection = 'away';
    if (group === 'totals' || group === 'corners' || group === 'cards') {
      if (selection.indexOf('over') >= 0) selection = 'over';
      else if (selection.indexOf('under') >= 0) selection = 'under';
    }
    if (!['home', 'draw', 'away', 'over', 'under'].includes(selection)) return null;
    if (group === '1x2') line = null;
    // Os drops_api trazem a linha do próprio lado; guardamos sempre a da casa, como em mk (ah|h|home / ah|h|away).
    if (group === 'handicaps' && selection === 'away' && line !== null) line = -line || 0;
    if (group === '1x2' && selection !== 'home' && selection !== 'draw' && selection !== 'away') return null;
    var from = number(row.from || row.price_from || row.odds_from);
    var to = number(row.to || row.price_to || row.odds_to || row.price);
    var observedAt = timestamp(row.ts || row.observed_at || row.timestamp || row.created_at);
    var key = marketIdentity(group, selection, line);
    var report = number(row.drop_pct !== undefined ? row.drop_pct : row.reported_drop_pct);
    var isLive = row.is_live === true;
    return {
      key: key, market_group: group, selection: selection, line: line,
      market_label: selectionLabel(group, selection, line, category), source: source,
      observations: to !== null && observedAt ? [{timestamp: observedAt, odd: to, source: source, is_live: isLive}] : [],
      drops: from !== null && to !== null && observedAt ? [{
        timestamp: observedAt, odd_open: from, odd_current: to,
        reported_drop_pct: report, source: source, is_live: isLive,
        opening_timestamp: timestamp(row.from_ts || row.previous_ts || row.open_at),
        score_at_signal: scoreAtSignal(row.score_at_signal || row.score)
      }] : [],
      audit_samples: from !== null && to !== null ? [{open: from, current: to, reported: report, timestamp: observedAt, source: source}] : []
    };
  }

  function summaryMarket(key, value, source, feedSnapshotAt) {
    var parsed = keyParts(key);
    if (!parsed || !value || typeof value !== 'object') return null;
    var open = number(value.o !== undefined ? value.o : value.open);
    var current = number(value.c !== undefined ? value.c : value.close);
    var observations = Array.isArray(value.observations) ? value.observations : Array.isArray(value.history) ? value.history : [];
    observations = observations.map(function (item) {
      return {timestamp: timestamp(item.timestamp || item.ts || item.at || item.observed_at), odd: number(item.odd || item.price || item.odds),
        source: source, is_live: item.is_live === true};
    }).filter(function (item) { return item.timestamp && item.odd !== null; });
    var currentAt = timestamp(value.current_at || value.close_at || value.observed_at || value.timestamp) || timestamp(feedSnapshotAt);
    var openingAt = timestamp(value.open_at || value.opened_at || value.open_timestamp);
    var reportedDrop = number(value.drop_pct !== undefined ? value.drop_pct : value.drop);
    if (!observations.length && current !== null && currentAt) observations.push({timestamp: currentAt, odd: current, source: source, is_live: false});
    var snapshotDrops = open !== null && current !== null && currentAt ? [{
      timestamp: currentAt, odd_open: open, odd_current: current,
      reported_drop_pct: reportedDrop, source: source, is_live: false,
      opening_timestamp: openingAt, score_at_signal: null,
      timestamp_basis: timestamp(value.current_at || value.close_at || value.observed_at || value.timestamp) ? 'market' : 'feed_generated_at'
    }] : [];
    return {
      key: marketIdentity(parsed.group, parsed.selection, parsed.line),
      market_group: parsed.group, selection: parsed.selection, line: parsed.line,
      market_label: selectionLabel(parsed.group, parsed.selection, parsed.line), source: source,
      odd_open: open, odd_current: current,
      opening_timestamp: openingAt,
      observations: observations, drops: snapshotDrops,
      // `drop` nos resumos é a maior queda dentro da janela, não abertura→fecho: não serve para auditar a diferença.
      audit_samples: open !== null && current !== null ? [{open: open, current: current, reported: null,
        timestamp: currentAt, source: source}] : []
    };
  }

  function histMarkets(row, source) {
    var out = [];
    var kickoffMs = Date.parse(row.kickoff);
    if (!Number.isFinite(kickoffMs)) return out;
    var hours = number(row._entry_hours) || 6;
    var entryAt = new Date(kickoffMs - hours * 60 * 60 * 1000).toISOString();
    Object.keys(row._hist || {}).forEach(function (key) {
      var parsed = keyParts(key), pair = row._hist[key];
      if (!parsed || !Array.isArray(pair)) return;
      var open = number(pair[0]), entry = number(pair[1]);
      if (!validOdds(open) || !validOdds(entry)) return;
      out.push({
        key: marketIdentity(parsed.group, parsed.selection, parsed.line),
        market_group: parsed.group, selection: parsed.selection, line: parsed.line,
        market_label: selectionLabel(parsed.group, parsed.selection, parsed.line), source: source,
        odd_open: open, odd_current: entry, opening_timestamp: null,
        observations: [],
        drops: [{timestamp: entryAt, odd_open: open, odd_current: entry, reported_drop_pct: null, source: source,
          is_live: false, opening_timestamp: null, score_at_signal: null, timestamp_basis: 'historico_p6'}],
        audit_samples: []
      });
    });
    return out;
  }

  function addMarkets(game, row, source) {
    var additions = row._hist ? histMarkets(row, source) : [];
    var mk = row.mk && typeof row.mk === 'object' ? row.mk : {};
    Object.keys(mk).forEach(function (key) {
      var market = summaryMarket(key, mk[key], source, row._feed_snapshot_timestamp);
      if (market) additions.push(market);
    });
    (row.lines || []).forEach(function (item) {
      var market = summaryMarket('tot|' + item.line + '|' + item.side, {
        o: item.open, c: item.close, drop: item.drop, observations: item.observations,
        open_at: item.open_at, close_at: item.close_at, observed_at: item.observed_at
      }, source, row._feed_snapshot_timestamp);
      if (market) additions.push(market);
    });
    (row.moves || []).forEach(function (item) {
      var parsed = keyParts(item.k);
      if (parsed) {
        var market = summaryMarket(item.k, item, source, row._feed_snapshot_timestamp);
        if (market) additions.push(market);
      }
    });
    (row.api || []).forEach(function (item) {
      var market = marketFromApi(item, source, game);
      if (market) additions.push(market);
    });
    if (row.market || row.market_type) {
      var event = marketFromApi(row, source, game);
      if (event) additions.push(event);
    }
    additions.forEach(function (incoming) {
      var existing = game.markets.find(function (item) { return item.key === incoming.key; });
      if (!existing) game.markets.push(incoming);
      else {
        existing.observations = existing.observations.concat(incoming.observations);
        existing.drops = existing.drops.concat(incoming.drops);
        existing.audit_samples = existing.audit_samples.concat(incoming.audit_samples);
        if (incoming.odd_open !== null && incoming.odd_open !== undefined && (existing.odd_open === null || existing.odd_open === undefined)) {
          existing.odd_open = incoming.odd_open;
          existing.opening_timestamp = incoming.opening_timestamp;
        }
        existing.sources = Array.from(new Set((existing.sources || [existing.source]).concat(incoming.source)));
      }
    });
  }

  function scorePair(row) {
    if (Array.isArray(row.ft) && row.ft.length === 2 && row.ft.every(function (goal) { return Number.isInteger(goal) && goal >= 0; })) return row.ft.slice();
    var home = number(row.home_goals !== undefined ? row.home_goals : row.goals_home);
    var away = number(row.away_goals !== undefined ? row.away_goals : row.goals_away);
    if (home === null && Array.isArray(row.goals) && row.goals.length === 2) home = number(row.goals[0]);
    if (away === null && Array.isArray(row.goals) && row.goals.length === 2) away = number(row.goals[1]);
    if (home === null || away === null || !Number.isInteger(home) || !Number.isInteger(away) || home < 0 || away < 0) return null;
    return [home, away];
  }

  function resultRows(resultFeeds) {
    var out = [];
    (resultFeeds || []).forEach(function (feed) {
      if (!feed || typeof feed !== 'object') return;
      Object.keys(feed.results || {}).forEach(function (id) {
        var row = feed.results[id];
        if (row && typeof row === 'object') out.push(Object.assign({fixture_id: id}, row));
      });
      Object.keys(feed.ft_versions || {}).forEach(function (id) {
        if (feed.results && feed.results[id]) return;
        var versions = feed.ft_versions[id];
        if (!Array.isArray(versions)) return;
        versions.forEach(function (version) {
          var snapshot = version.snapshot || {};
          out.push(Object.assign({}, snapshot, version, {
            fixture_id: version.fixture_id || id,
            kickoff: version.kickoff_utc || snapshot.event_date,
            home: snapshot.home || version.home,
            away: snapshot.away || version.away,
            league: snapshot.league || version.league
          }));
        });
      });
    });
    return out;
  }

  function sameFixture(a, b) {
    var aId = a.id || a.match_id, bId = b.id || b.match_id;
    var aHome = a.home || a.home_team, bHome = b.home || b.home_team;
    var aAway = a.away || a.away_team, bAway = b.away || b.away_team;
    var aCompetition = a.competition || a.league, bCompetition = b.competition || b.league;
    var aKickoff = a.kickoff || a.kickoff_utc, bKickoff = b.kickoff || b.kickoff_utc;
    if (!aHome || !aAway || !bHome || !bAway
        || normalizedTeamIdentity(aHome) !== normalizedTeamIdentity(bHome)
        || normalizedTeamIdentity(aAway) !== normalizedTeamIdentity(bAway)) return false;
    if (aCompetition && bCompetition && normalizedCompetition(aCompetition) !== normalizedCompetition(bCompetition)) return false;
    if (aKickoff && bKickoff && Math.abs(Date.parse(aKickoff) - Date.parse(bKickoff)) > 15 * 60 * 1000) return false;
    if (aId && bId && aId === bId) return true;
    if (!aCompetition || !bCompetition || !aKickoff || !bKickoff) return false;
    return true;
  }

  function normalize_feeds(feeds, aliases, results) {
    var allAliases = aliasMap(aliases);
    var games = [], byId = new Map(), audit = {
      unreconciled_results: 0, unreconciled_result_samples: [], duplicate_records: 0, source_records: 0
    };
    var sources = [
      ['pinnacle', feeds && feeds.pinnacle, feedRows],
      ['pinnapi', feeds && feeds.pinnapi, feedRows],
      ['pinnacle', feeds && feeds.pinnacle_hist, histRows],
      ['pinnapi', feeds && feeds.pinnapi_hist, histRows]
    ];
    // Índice por par de equipas: sameFixture exige as duas iguais, por isso o índice não muda o resultado (só a velocidade).
    var byTeams = new Map();
    var teamsKey = function (item) {
      return normalizedTeamIdentity(item.home || item.home_team) + '|' + normalizedTeamIdentity(item.away || item.away_team);
    };
    var findGame = function (identity) {
      return (byTeams.get(teamsKey(identity)) || []).find(function (existing) { return sameFixture(existing, identity); });
    };
    sources.forEach(function (sourceEntry) {
      sourceEntry[2](sourceEntry[1], sourceEntry[0]).forEach(function (entry) {
        var row = entry.row;
        if (!row || typeof row !== 'object') return;
        var identity = rawMatch(row, entry.source, entry.kind, allAliases);
        var game = identity.id ? byId.get(identity.source + ':' + identity.id) : null;
        if (!game) game = findGame(identity);
        if (!game) {
          game = {
            match_id: identity.id || null, source_ids: [], home_team: identity.home, away_team: identity.away,
            competition: identity.competition, kickoff_utc: identity.kickoff, is_live: identity.isLive,
            status: identity.status, sources: [], markets: [], home_goals: null, away_goals: null,
            corners: null, cards: null, result_available_utc: null, reconciled: true
          };
          games.push(game);
          var k = teamsKey(game);
          if (!byTeams.has(k)) byTeams.set(k, []);
          byTeams.get(k).push(game);
        } else audit.duplicate_records++;
        if (identity.id) {
          game.source_ids.push({source: identity.source, id: identity.id});
          byId.set(identity.source + ':' + identity.id, game);
        }
        if (identity.id && !game.match_id) game.match_id = identity.id;
        if (!game.kickoff_utc) game.kickoff_utc = identity.kickoff;
        if (!game.competition) game.competition = identity.competition;
        game.is_live = game.is_live || identity.isLive;
        if (identity.status) game.status = identity.status;
        if (!game.sources.includes(identity.source)) game.sources.push(identity.source);
        addMarkets(game, row, identity.source);
        var score = scorePair(row);
        if (score) {
          if (game.home_goals !== null && (game.home_goals !== score[0] || game.away_goals !== score[1])) {
            game.result_conflict = true;
            game.home_goals = null;
            game.away_goals = null;
          } else if (!game.result_conflict) {
            game.home_goals = score[0];
            game.away_goals = score[1];
          }
          game.result_available_utc = timestamp(row.result_available_utc || row.settled_at || row.matched_at_utc);
        }
        game.corners = row.corners || row.corner_stats || game.corners;
        game.cards = row.cards || row.card_stats || game.cards;
        audit.source_records++;
      });
    });

    resultRows(results).forEach(function (row) {
      var resultIdentity = rawMatch(row, 'results', 'result', allAliases);
      var game = findGame(resultIdentity);
      if (!game) {
        audit.unreconciled_results++;
        if (audit.unreconciled_result_samples.length < 100) {
          audit.unreconciled_result_samples.push({
            match_id: resultIdentity.id,
            home_team: resultIdentity.home,
            away_team: resultIdentity.away,
            competition: resultIdentity.competition,
            kickoff_utc: resultIdentity.kickoff,
            reason: 'no-compatible-odds-fixture'
          });
        }
        return;
      }
      var score = scorePair(row);
      if (!score) return;
      if (game.home_goals !== null && (game.home_goals !== score[0] || game.away_goals !== score[1])) {
        game.result_conflict = true;
        game.home_goals = null;
        game.away_goals = null;
      } else if (!game.result_conflict) {
        game.home_goals = score[0];
        game.away_goals = score[1];
        game.result_available_utc = timestamp(row.available_at || row.matched_at_utc || row.known_utc || row.result_available_utc);
        game.result_source = row.provider || row.source || 'project-results';
        game.corners = row.corners || row.corner_stats || game.corners;
        game.cards = row.cards || row.card_stats || game.cards;
      }
    });

    games.forEach(function (game, index) {
      if (!game.match_id) game.match_id = [
        normalizedText(game.home_team), normalizedText(game.away_team),
        normalizedText(game.competition), game.kickoff_utc || 'unreconciled-' + index
      ].join('|');
      game.markets.forEach(function (market) {
        market.observations.sort(function (a, b) { return Date.parse(a.timestamp) - Date.parse(b.timestamp); });
        market.drops.sort(function (a, b) { return Date.parse(a.timestamp) - Date.parse(b.timestamp); });
      });
    });
    return {games: games, audit: audit};
  }

  function isCancelled(game) {
    return /cancel|abandon|void|postpon/i.test(String(game.status || ''));
  }

  function payoff(signal, game) {
    if (isCancelled(game)) return {state: 'VOID', fraction: 0};
    if (game.result_conflict) return {state: 'PENDING', fraction: null, issue: 'result-conflict'};
    if (!Number.isInteger(game.home_goals) || !Number.isInteger(game.away_goals)) return {state: 'PENDING', fraction: null};
    var h = game.home_goals, a = game.away_goals, total, diff, value;
    if (signal.market_group === '1x2') {
      var actual = h > a ? 'home' : a > h ? 'away' : 'draw';
      value = signal.selection === actual ? 1 : -1;
    } else if (signal.market_group === 'handicaps') {
      if (signal.is_live) {
        if (!Array.isArray(signal.score_at_signal)) return {state: 'PENDING', fraction: null, issue: 'missing-live-score'};
        diff = signal.selection === 'home'
          ? (h - signal.score_at_signal[0]) - (a - signal.score_at_signal[1])
          : (a - signal.score_at_signal[1]) - (h - signal.score_at_signal[0]);
      } else diff = signal.selection === 'home' ? h - a : a - h;
      // A linha guardada é a da casa: o lado fora joga com a linha oposta.
      value = quarterResult(diff, signal.selection === 'home' ? signal.line : -signal.line);
    } else if (signal.market_group === 'team_totals') {
      var goals = signal.selection.team === 'home' ? h : a;
      value = signal.selection.side === 'over' ? quarterResult(goals, -signal.line) : quarterResult(-goals, signal.line);
    } else if (signal.market_group === 'totals') {
      total = h + a;
      value = signal.selection === 'over' ? quarterResult(total, -signal.line) : quarterResult(-total, signal.line);
    } else {
      var stats = signal.market_group === 'corners' ? game.corners : game.cards;
      if (!stats) return {state: 'PENDING', fraction: null, issue: 'missing-market-stat'};
      if (signal.selection === 'home' || signal.selection === 'away') {
        var homeStat = number(stats.home), awayStat = number(stats.away);
        if (homeStat === null || awayStat === null) return {state: 'PENDING', fraction: null, issue: 'missing-market-stat'};
        value = quarterResult(signal.selection === 'home' ? homeStat - awayStat : awayStat - homeStat, signal.line || 0);
      } else {
        if (!Number.isFinite(number(stats.total))) return {state: 'PENDING', fraction: null, issue: 'missing-market-stat'};
        total = number(stats.total);
        value = signal.selection === 'over' ? quarterResult(total, -signal.line) : quarterResult(-total, signal.line);
      }
    }
    return {state: value === 1 ? 'WIN' : value === -1 ? 'LOSS' : value === 0.5 ? 'HALF_WIN'
      : value === -0.5 ? 'HALF_LOSS' : 'PUSH', fraction: value};
  }

  function validOdds(value) {
    return Number.isFinite(value) && value > 1;
  }

  function profitPerUnit(resultFraction, odds) {
    if (resultFraction > 0) return resultFraction * (odds - 1);
    return resultFraction;
  }

  function addAudit(audit, issue, detail) {
    audit.counts[issue] = (audit.counts[issue] || 0) + 1;
    if (audit.items.length < 500) audit.items.push(Object.assign({issue: issue}, detail));
  }

  function auditSample(sample, game, market, audit) {
    var open = number(sample.open), current = number(sample.current), reported = number(sample.reported);
    if (!validOdds(open) || !validOdds(current)) {
      addAudit(audit, 'inconsistent', {match_id: game.match_id, market: market.market_label, source: sample.source});
      return null;
    }
    var realDelta = (current / open - 1) * 100;
    var actualDrop = -realDelta;
    if (sample.timestamp === null) addAudit(audit, 'missing_timestamp', {match_id: game.match_id, market: market.market_label, source: sample.source});
    if (reported !== null) {
      if (reported > 0 && actualDrop <= 0) {
        addAudit(audit, actualDrop < 0 ? 'odds_rose' : 'reported_without_real_drop',
          {match_id: game.match_id, market: market.market_label, reported_drop_pct: reported, real_delta_pct: realDelta, source: sample.source});
      } else {
        var difference = Math.abs(reported - actualDrop);
        if (difference > 0.01 && difference <= 0.2) {
          addAudit(audit, 'rounding_difference', {match_id: game.match_id, market: market.market_label, difference_pct: difference, source: sample.source});
        } else if (difference > 0.2) {
          addAudit(audit, 'inconsistent', {match_id: game.match_id, market: market.market_label, reported_drop_pct: reported, real_drop_pct: actualDrop, source: sample.source});
        }
      }
    }
    return {real_delta_pct: realDelta, drop_pct: actualDrop};
  }

  function selectedMarket(group, params) {
    var aliases = {handicap: 'handicaps', goals: 'totals', over_under: 'totals'};
    var normalized = aliases[group] || group;
    return params.marketTypes.includes(normalized);
  }

  function marketSourceEnabled(source, selected) {
    return selected === 'both' || selected === source;
  }

  function chooseCandidate(game, market, params, audit) {
    var cutoff = Date.parse(game.kickoff_utc) - params.entryHours * 60 * 60 * 1000;
    var kickoff = Date.parse(game.kickoff_utc);
    var resultAvailable = game.result_available_utc ? Date.parse(game.result_available_utc) : null;
    var candidates = [];
    market.drops.forEach(function (drop) {
      if (!marketSourceEnabled(drop.source, params.source)) return;
      var at = Date.parse(drop.timestamp);
      if (drop.is_live) {
        if (!params.includeLive) return;
        if (at < kickoff || at > kickoff + 3 * 60 * 60 * 1000 || resultAvailable === null || at >= resultAvailable) {
          addAudit(audit, 'unverifiable_live_timing', {match_id: game.match_id, market: market.market_label, timestamp: drop.timestamp});
          return;
        }
      } else if (at > cutoff) {
        addAudit(audit, 'post_cutoff_snapshot', {match_id: game.match_id, market: market.market_label, timestamp: drop.timestamp, cutoff: new Date(cutoff).toISOString()});
        return;
      }
      if (!drop.is_live && cutoff - at > params.maxEntryAgeMinutes * 60 * 1000) {
        addAudit(audit, 'stale_snapshot', {match_id: game.match_id, market: market.market_label, timestamp: drop.timestamp});
        return;
      }
      var audited = auditSample({open: drop.odd_open, current: drop.odd_current,
        reported: drop.reported_drop_pct, timestamp: drop.timestamp, source: drop.source}, game, market, audit);
      if (!audited) return;
      candidates.push({
        source: drop.source, timestamp: drop.timestamp, odd_open: drop.odd_open,
        odd_current: drop.odd_current, opening_timestamp: drop.opening_timestamp || null,
        reported_drop_pct: number(drop.reported_drop_pct), real_delta_pct: audited.real_delta_pct,
        drop_pct: audited.drop_pct, is_live: drop.is_live === true,
        score_at_signal: drop.score_at_signal || null,
        timestamp_basis: drop.timestamp_basis || 'market_observation'
      });
    });
    market.observations.forEach(function (observation) {
      if (!marketSourceEnabled(observation.source, params.source)) return;
      if (market.drops.some(function (drop) {
        return drop.source === observation.source && drop.timestamp === observation.timestamp;
      })) return;
      var at = Date.parse(observation.timestamp);
      if (observation.is_live) {
        if (!params.includeLive) return;
        if (at < kickoff || at > kickoff + 3 * 60 * 60 * 1000 || resultAvailable === null || at >= resultAvailable) {
          addAudit(audit, 'unverifiable_live_timing', {match_id: game.match_id, market: market.market_label, timestamp: observation.timestamp});
          return;
        }
      } else if (at > cutoff) {
        addAudit(audit, 'post_cutoff_snapshot', {match_id: game.match_id, market: market.market_label, timestamp: observation.timestamp, cutoff: new Date(cutoff).toISOString()});
        return;
      }
      if (!observation.is_live && cutoff - at > params.maxEntryAgeMinutes * 60 * 1000) return;
      var opening = market.observations.filter(function (candidate) {
        return candidate.source === observation.source
          && Date.parse(candidate.timestamp) <= Date.parse(game.kickoff_utc) - DAY
          && Date.parse(candidate.timestamp) <= at;
      }).sort(function (a, b) { return Date.parse(b.timestamp) - Date.parse(a.timestamp); })[0];
      if (!opening) {
        addAudit(audit, 'insufficient_opening_history', {match_id: game.match_id, market: market.market_label, timestamp: observation.timestamp});
        return;
      }
      var audited = auditSample({open: opening.odd, current: observation.odd,
        reported: null, timestamp: observation.timestamp, source: observation.source}, game, market, audit);
      if (!audited) return;
      candidates.push({
        source: observation.source, timestamp: observation.timestamp, odd_open: opening.odd,
        odd_current: observation.odd, opening_timestamp: opening.timestamp,
        reported_drop_pct: null, real_delta_pct: audited.real_delta_pct,
        drop_pct: audited.drop_pct, is_live: observation.is_live === true, score_at_signal: null
      });
    });
    candidates.sort(function (a, b) {
      if (a.is_live !== b.is_live) return a.is_live ? 1 : -1;
      return (a.is_live ? 1 : -1) * (Date.parse(a.timestamp) - Date.parse(b.timestamp)) || a.source.localeCompare(b.source);
    });
    return candidates[0] || null;
  }

  function parameters(input) {
    var params = Object.assign({}, DEFAULT_PARAMS, input || {});
    if (!['both', 'pinnacle', 'pinnapi'].includes(params.source)) throw new TypeError('source must be both, pinnacle or pinnapi');
    params.marketTypes = Array.isArray(params.marketTypes) ? params.marketTypes.filter(function (item) {
      return MARKET_GROUPS.includes(item);
    }) : MARKET_GROUPS.slice();
    ['minDropPct', 'minOdds', 'maxOdds', 'entryHours', 'maxEntryAgeMinutes', 'maxStake',
      'minStake', 'kellyFraction', 'kellyMinProbability', 'startingBankroll'].forEach(function (key) {
      var value = number(params[key]);
      if (value === null || value < 0) throw new TypeError(key + ' must be a non-negative number');
      params[key] = value;
    });
    ['consensusGoals', 'consensusHandicaps', 'kellyMinSamples'].forEach(function (key) {
      var value = number(params[key]);
      if (value === null || !Number.isInteger(value) || value < 1) throw new TypeError(key + ' must be a positive integer');
      params[key] = value;
    });
    if (params.maxOdds <= params.minOdds) throw new RangeError('maxOdds must be greater than minOdds');
    if (params.kellyFraction > 1 || params.kellyMinProbability > 1) throw new RangeError('Kelly fractions and probabilities cannot exceed 1');
    return params;
  }

  function modelKey(signal) {
    return signal.market_group + '|' + signal.market_label;
  }

  function consensusLineKey(signal) {
    if (signal.market_group === 'team_totals') {
      return 'team|' + signal.selection.team + '|' + signal.line;
    }
    if (signal.market_group === 'handicaps') {
      return 'handicap|' + signal.line;   // linha da casa nos dois lados
    }
    return 'total|' + signal.line;
  }

  function empiricalKelly(history, params) {
    var resolved = history.filter(function (item) { return item.result_fraction !== null; });
    if (resolved.length < params.kellyMinSamples) return {probability: null, fraction: 0, samples: resolved.length};
    var positive = resolved.filter(function (item) { return item.result_fraction > 0; }).length;
    var probability = (positive + 1) / (resolved.length + 2);
    if (probability < params.kellyMinProbability) return {probability: probability, fraction: 0, samples: resolved.length};
    var returns = resolved.map(function (item) { return item.profit_per_unit; });
    var objective = function (fraction) {
      var sum = 0;
      for (var i = 0; i < returns.length; i++) {
        var wealth = 1 + fraction * returns[i];
        if (wealth <= 0) return -Infinity;
        sum += Math.log(wealth);
      }
      return sum / returns.length;
    };
    var low = 0, high = 0.99;
    for (var step = 0; step < 80; step++) {
      var left = (2 * low + high) / 3, right = (low + 2 * high) / 3;
      if (objective(left) < objective(right)) low = left;
      else high = right;
    }
    var full = (low + high) / 2;
    if (objective(full) <= 0) full = 0;
    return {probability: probability, fraction: full * params.kellyFraction, samples: resolved.length};
  }

  // Acerto contra a probabilidade implícita da odd tomada (1/odd), e intervalos de 95 % agrupados por jogo
  // (vários sinais no mesmo jogo não são independentes). Como no Hit Rate: meia vitória = acerto, meia derrota = falha.
  function accuracyStats(rows) {
    var decisive = rows.filter(function (row) {
      return ['WIN', 'LOSS', 'HALF_WIN', 'HALF_LOSS'].includes(row.state) && validOdds(Number(row.odd_current));
    });
    var settled = rows.filter(function (row) { return row.state !== 'PENDING' && row.profit_units != null && Number.isFinite(Number(row.profit_units)); });
    var hitOf = function (row) { return row.state === 'WIN' || row.state === 'HALF_WIN' ? 1 : 0; };
    var byGame = new Map();
    decisive.forEach(function (row) {
      var g = byGame.get(row.match_id) || {edge: 0, n: 0};
      g.edge += hitOf(row) - 1 / Number(row.odd_current);
      g.n++;
      byGame.set(row.match_id, g);
    });
    var hits = decisive.reduce(function (sum, row) { return sum + hitOf(row); }, 0);
    var implied = decisive.reduce(function (sum, row) { return sum + 1 / Number(row.odd_current); }, 0);
    var plByGame = new Map(), stake = 0, profit = 0;
    settled.forEach(function (row) {
      var st = row.stake_units == null ? 1 : Number(row.stake_units);
      stake += st; profit += Number(row.profit_units);
      var g = plByGame.get(row.match_id) || {pl: 0, stake: 0};
      g.pl += Number(row.profit_units); g.stake += st;
      plByGame.set(row.match_id, g);
    });
    // Erro-padrão de um rácio agregado por jogo: sqrt(sum((x_g - r * w_g)^2) * G/(G-1)) / sum(w_g).
    var ratioHalfWidth = function (groups, x, w, ratio) {
      var list = Array.from(groups.values()), total = 0, ss = 0;
      if (list.length < 2) return null;
      list.forEach(function (g) { total += w(g); ss += Math.pow(x(g) - ratio * w(g), 2); });
      return total ? 1.96 * Math.sqrt(ss * list.length / (list.length - 1)) / total : null;
    };
    var edge = decisive.length ? (hits - implied) / decisive.length : null;
    var roi = stake ? profit / stake : null;
    var edgeHalf = null;
    if (edge !== null) edgeHalf = ratioHalfWidth(byGame, function (g) { return g.edge; }, function (g) { return g.n; }, edge);
    var roiHalf = roi === null ? null : ratioHalfWidth(plByGame, function (g) { return g.pl; }, function (g) { return g.stake; }, roi);
    return {
      decisive: decisive.length,
      games: byGame.size,
      hit_rate: decisive.length ? hits / decisive.length : null,
      implied: decisive.length ? implied / decisive.length : null,
      edge: edge,
      edge_ci: edgeHalf === null ? null : [edge - edgeHalf, edge + edgeHalf],
      roi: roi,
      roi_ci: roiHalf === null ? null : [roi - roiHalf, roi + roiHalf]
    };
  }

  function financialSummary(signals, params, mode) {
    var ordered = signals.slice().sort(function (a, b) {
      return Date.parse(a.decision_utc) - Date.parse(b.decision_utc)
        || a.match_id.localeCompare(b.match_id) || a.market_label.localeCompare(b.market_label);
    });
    var bankroll = params.startingBankroll, reserved = [];
    var risked = 0, profit = 0, settledStake = 0, resolved = 0;
    var history = new Map(), results = [];
    ordered.forEach(function (signal) {
      if (mode === 'kelly') {
        var stillReserved = [];
        reserved.forEach(function (item) {
          if (item.available && Date.parse(item.available) <= Date.parse(signal.decision_utc)) bankroll += item.stake + (item.profit || 0);
          else stillReserved.push(item);
        });
        reserved = stillReserved;
      }
      var key = modelKey(signal);
      var prior = history.get(key) || [];
      var kelly = mode === 'kelly' ? empiricalKelly(prior.filter(function (item) {
        return item.result_available_utc && Date.parse(item.result_available_utc) <= Date.parse(signal.decision_utc);
      }), params) : null;
      var stake = mode === 'flat' ? 1 : Math.min(params.maxStake, Math.max(0, bankroll) * (kelly ? kelly.fraction : 0));
      if (!Number.isFinite(stake) || stake < params.minStake) stake = 0;
      var rowProfit = signal.result_fraction === null || stake === 0 ? null : profitPerUnit(signal.result_fraction, signal.odd_current) * stake;
      var row = Object.assign({}, signal, {
        stake_units: stake,
        profit_units: rowProfit,
        kelly_probability: kelly ? kelly.probability : null,
        kelly_samples: kelly ? kelly.samples : null
      });
      results.push(row);
      if (stake > 0) {
        risked += stake;
        if (rowProfit !== null) {
          settledStake += stake;
          if (mode === 'flat' || (signal.result_available_utc && Date.parse(signal.result_available_utc) <= Date.parse(signal.decision_utc))) {
            bankroll += rowProfit;
          } else if (mode === 'kelly') {
            bankroll -= stake;
            reserved.push({stake: stake, profit: rowProfit, available: signal.result_available_utc || null});
          }
          profit += rowProfit;
          resolved++;
        } else if (mode === 'kelly') {
          bankroll -= stake;
          reserved.push({stake: stake, profit: null, available: null});
        }
      }
      if (signal.result_fraction !== null) {
        prior.push({
          result_fraction: signal.result_fraction,
          profit_per_unit: profitPerUnit(signal.result_fraction, signal.odd_current),
          result_available_utc: signal.result_available_utc
        });
        history.set(key, prior);
      }
    });
    if (mode === 'kelly') reserved.forEach(function (item) {
      if (item.available) bankroll += item.stake + (item.profit || 0);
    });
    var placed = results.filter(function (row) { return row.stake_units > 0; });
    var settled = placed.filter(function (row) { return row.state !== 'PENDING'; });
    var winners = settled.filter(function (row) { return row.state === 'WIN' || row.state === 'HALF_WIN'; }).length;
    var decisive = settled.filter(function (row) { return ['WIN', 'LOSS', 'HALF_WIN', 'HALF_LOSS'].includes(row.state); }).length;
    var chronology = settled.filter(function (row) { return row.profit_units !== null; }).sort(function (a, b) {
      return Date.parse(a.result_available_utc || a.kickoff_utc) - Date.parse(b.result_available_utc || b.kickoff_utc);
    });
    var equity = 0, peak = 0, drawdown = 0, losing = 0, maxLosing = 0;
    chronology.forEach(function (row) {
      equity += row.profit_units;
      peak = Math.max(peak, equity);
      drawdown = Math.max(drawdown, peak - equity);
      if (row.state === 'LOSS' || row.state === 'HALF_LOSS') {
        losing++;
        maxLosing = Math.max(maxLosing, losing);
      } else losing = 0;
    });
    var counts = settled.reduce(function (out, row) {
      out[row.state] = (out[row.state] || 0) + 1;
      return out;
    }, {});
    return {
      n_signals: signals.length,
      bets: placed.length,
      resolved: settled.length,
      pending: placed.length - settled.length,
      skipped: signals.length - placed.length,
      wins: (counts.WIN || 0),
      losses: (counts.LOSS || 0),
      half_wins: (counts.HALF_WIN || 0),
      half_losses: (counts.HALF_LOSS || 0),
      pushes: (counts.PUSH || 0),
      voids: (counts.VOID || 0),
      hit_rate: decisive ? winners / decisive : null,
      profit_units: profit,
      stake_units: risked,
      settled_stake_units: settledStake,
      // ROI só sobre apostas liquidadas: as pendentes não entram no denominador (antes 1 vitória em 121 dava +1,6 %).
      roi: settledStake ? profit / settledStake : null,
      yield: settledStake ? profit / settledStake : null,
      accuracy: accuracyStats(results.filter(function (row) { return row.stake_units > 0; })),
      max_drawdown: drawdown,
      max_losing_streak: maxLosing,
      bankroll_final: bankroll,
      rows: results
    };
  }

  function evaluate_signals(games, input) {
    if (!Array.isArray(games)) throw new TypeError('games must be an array');
    var params = parameters(input);
    var audit = {counts: {}, items: []};
    var signalRows = [], assessable = new Set(), usableGames = new Set();
    games.forEach(function (game) {
      if (!game || !Array.isArray(game.markets)) return;
      var choices = [], seenAuditSamples = new Set();
      game.markets.forEach(function (market) {
        var open = number(market.odd_open), current = number(market.odd_current);
        var usableMarketOdds = validOdds(open) && validOdds(current)
          || market.drops.some(function (drop) { return validOdds(number(drop.odd_open)) && validOdds(number(drop.odd_current)); });
        if (usableMarketOdds) usableGames.add(game.match_id);
        (market.audit_samples || []).forEach(function (sample) {
          var signature = [sample.source, market.key, sample.open, sample.current, sample.reported, sample.timestamp].join('|');
          if (seenAuditSamples.has(signature)) return;
          seenAuditSamples.add(signature);
          auditSample(sample, game, market, audit);
        });
        if (!market.kickoff_utc && !game.kickoff_utc) {
          addAudit(audit, 'unreconciled_game', {match_id: game.match_id, market: market.market_label});
          return;
        }
        if (!game.kickoff_utc || !selectedMarket(market.market_group, params)) return;
        var candidate = chooseCandidate(game, market, params, audit);
        if (!marketSourceEnabled(market.source, params.source) && !(market.sources || []).some(function (source) {
          return marketSourceEnabled(source, params.source);
        })) return;
        if (candidate) assessable.add(game.match_id);
        if (!candidate || !validOdds(candidate.odd_current)) return;
        if (!params.includeLive && candidate.is_live) return;
        if (candidate.drop_pct + 1e-9 < params.minDropPct) return;
        if (candidate.odd_current < params.minOdds || candidate.odd_current > params.maxOdds) return;
        var signal = {
          match_id: game.match_id,
          home_team: game.home_team,
          away_team: game.away_team,
          competition: game.competition,
          kickoff_utc: game.kickoff_utc,
          market_group: market.market_group,
          market_label: market.market_label,
          market_key: market.key,
          selection: market.selection,
          line: market.line,
          is_live: candidate.is_live,
          source: candidate.source,
          decision_utc: candidate.timestamp,
          odd_open: candidate.odd_open,
          opening_timestamp: candidate.opening_timestamp,
          odd_current: candidate.odd_current,
          odd_current_timestamp: candidate.timestamp,
          reported_drop_pct: candidate.reported_drop_pct,
          real_delta_pct: candidate.real_delta_pct,
          score_at_signal: candidate.score_at_signal || null,
          home_goals: game.home_goals,
          away_goals: game.away_goals,
          result_available_utc: game.result_available_utc || null
        };
        var outcome = payoff(signal, game);
        signal.state = outcome.state;
        signal.result_fraction = outcome.fraction;
        signal.result_issue = outcome.issue || null;
        signal.profit_units = outcome.fraction === null ? null : profitPerUnit(outcome.fraction, signal.odd_current);
        choices.push(signal);
      });
      var deduplicated = new Map();
      choices.forEach(function (signal) {
        var old = deduplicated.get(signal.market_key);
        if (!old || (old.is_live && !signal.is_live)
            || (old.is_live === signal.is_live && (signal.is_live
              ? Date.parse(signal.decision_utc) < Date.parse(old.decision_utc)
              : Date.parse(signal.decision_utc) > Date.parse(old.decision_utc)))) deduplicated.set(signal.market_key, signal);
        else addAudit(audit, 'duplicate_signal', {match_id: game.match_id, market: signal.market_label});
      });
      var selected = Array.from(deduplicated.values());
      var totalGoals = new Set(selected.filter(function (item) { return item.market_group === 'totals' || item.market_group === 'team_totals'; })
        .map(consensusLineKey)).size;
      var totalHandicaps = new Set(selected.filter(function (item) { return item.market_group === 'handicaps'; })
        .map(consensusLineKey)).size;
      selected = selected.filter(function (item) {
        if (item.market_group === 'totals' || item.market_group === 'team_totals') return totalGoals >= params.consensusGoals;
        if (item.market_group === 'handicaps') return totalHandicaps >= params.consensusHandicaps;
        return true;
      });
      signalRows = signalRows.concat(selected);
    });

    var metrics = financialSummary(signalRows, params, 'flat');
    var kelly = financialSummary(signalRows, params, 'kelly');
    var totalSignals = signalRows.length;
    var signalGames = new Set(signalRows.map(function (row) { return row.match_id; }));
    var usableCount = games.filter(function (game) { return usableGames.has(game.match_id); }).length;
    var resolvedSignals = signalRows.filter(function (row) { return row.state !== 'PENDING'; }).length;
    var pendingSignals = totalSignals - resolvedSignals;
    var noSignalGames = games.filter(function (game) {
      return assessable.has(game.match_id) && !signalGames.has(game.match_id);
    }).length;
    var summary = {
      games_total: games.length,
      games_with_usable_odds: usableCount,
      games_assessable_at_entry: assessable.size,
      games_without_eligible_signal: noSignalGames,
      games_with_signal: signalGames.size,
      games_with_resolved_signal: new Set(signalRows.filter(function (row) { return row.state !== 'PENDING'; }).map(function (row) { return row.match_id; })).size,
      games_without_result: new Set(signalRows.filter(function (row) { return row.state === 'PENDING'; }).map(function (row) { return row.match_id; })).size,
      signals_triggered: totalSignals,
      signals_resolved: resolvedSignals,
      signals_pending: pendingSignals,
      audit_only_games: games.length - assessable.size,
      limitation: 'O universo é o dos jogos presentes nos feeds consultados, não todos os jogos disputados.'
    };
    return {
      universe: summary,
      metrics: metrics,
      flat_stake: metrics,
      fractional_kelly: kelly,
      signals: metrics.rows,
      audit: {
        counts: audit.counts,
        items: audit.items,
        params: {
          entry_hours_before_kickoff: params.entryHours,
          max_entry_age_minutes: params.maxEntryAgeMinutes,
          min_drop_pct: params.minDropPct,
          max_odds: params.maxOdds
        }
      }
    };
  }

  var DROP_BUCKETS = [[0, 5], [5, 8], [8, 12], [12, 20], [20, Infinity]];

  function buildQuickProfitSummary(signals, minSamples) {
    var labels = {
      '1x2': '1X2',
      handicaps: 'Handicaps',
      totals: 'Over/Under golos',
      team_totals: 'Golos por equipa'
    };
    var rows = (Array.isArray(signals) ? signals : []).filter(Boolean);
    var resolved = rows.filter(function (row) {
      return row.state !== 'PENDING' && row.profit_units != null && Number.isFinite(Number(row.profit_units));
    });
    var profit = resolved.reduce(function (sum, row) { return sum + Number(row.profit_units); }, 0);
    var threshold = Number(minSamples);
    if (!Number.isFinite(threshold) || threshold < 1) threshold = DEFAULT_PARAMS.kellyMinSamples;
    var all = accuracyStats(rows);

    function line(label, key, subset) {
      var st = accuracyStats(subset);
      return {
        key: key, label: label,
        resolved: subset.filter(function (row) { return row.state !== 'PENDING' && row.profit_units != null; }).length,
        hit_rate: st.hit_rate, implied: st.implied, edge: st.edge, edge_ci: st.edge_ci, roi: st.roi, roi_ci: st.roi_ci,
        profit_units: subset.reduce(function (sum, row) { return sum + (row.profit_units == null ? 0 : Number(row.profit_units)); }, 0)
      };
    }
    var byGroup = new Map();
    resolved.forEach(function (row) {
      var key = row.market_group || 'other';
      if (!byGroup.has(key)) byGroup.set(key, []);
      byGroup.get(key).push(row);
    });
    // Ordenado por acerto acima do implícito (não pelo lucro): é a pergunta que interessa a quem joga em múltiplas.
    var groups = Array.from(byGroup.keys()).map(function (key) {
      return line(labels[key] || key, key, byGroup.get(key));
    }).sort(function (a, b) {
      return (b.edge == null ? -Infinity : b.edge) - (a.edge == null ? -Infinity : a.edge) || b.resolved - a.resolved;
    });
    var drops = DROP_BUCKETS.map(function (bucket) {
      var subset = resolved.filter(function (row) {
        var d = -Number(row.real_delta_pct);
        return Number.isFinite(d) && d >= bucket[0] - 1e-9 && d < bucket[1] - 1e-9;   // mesma tolerância do filtro
      });
      var label = bucket[1] === Infinity ? '≥ ' + bucket[0] + ' %' : bucket[0] + '–' + bucket[1] + ' %';
      return line(label, String(bucket[0]), subset);
    }).filter(function (row) { return row.resolved > 0; });

    var shortSample = resolved.length < threshold;
    var status = 'neutral';
    if (!shortSample && all.roi_ci && all.roi_ci[0] > 0) status = 'profitable';
    else if (!shortSample && all.roi_ci && all.roi_ci[1] < 0) status = 'loss';
    return {
      resolved: resolved.length,
      games: all.games,
      profit_units: profit,
      roi: all.roi,
      roi_ci: all.roi_ci,
      yield: all.roi,
      hit_rate: all.hit_rate,
      implied: all.implied,
      edge: all.edge,
      edge_ci: all.edge_ci,
      min_samples: threshold,
      short_sample: shortSample,
      status: status,
      groups: groups,
      drop_buckets: drops
    };
  }

  function filterSignalView(signals, profitableOnly) {
    var visible = (Array.isArray(signals) ? signals : []).filter(function (row) {
      return row && (!profitableOnly || Number(row.profit_units) > 0);
    });
    return {
      signals: visible,
      resolved: visible.filter(function (row) {
        return row.state !== 'PENDING' && row.profit_units != null && Number.isFinite(Number(row.profit_units));
      }).length,
      pending: visible.filter(function (row) { return row.state === 'PENDING'; }).length
    };
  }


  function pickLatestUpcomingCandidate(game, market, params, nowMs, audit) {
    var kickoffMs = Date.parse(game.kickoff_utc);
    var candidates = [];

    (market.drops || []).forEach(function (drop) {
      if (!marketSourceEnabled(drop.source, params.source)) return;
      if (drop.is_live && !params.includeLive) {
        addAudit(audit, 'live_excluded', {match_id: game.match_id, market: market.market_label, source: drop.source});
        return;
      }
      var at = Date.parse(drop.timestamp);
      if (!Number.isFinite(at)) {
        addAudit(audit, 'missing_timestamp', {match_id: game.match_id, market: market.market_label, source: drop.source});
        return;
      }
      if (at > nowMs) {
        addAudit(audit, 'future_snapshot_timestamp', {match_id: game.match_id, market: market.market_label, timestamp: drop.timestamp, source: drop.source});
        return;
      }
      if (!drop.is_live && Number.isFinite(kickoffMs) && at > kickoffMs) {
        addAudit(audit, 'post_kickoff_snapshot', {match_id: game.match_id, market: market.market_label, timestamp: drop.timestamp, source: drop.source});
        return;
      }
      if (!drop.is_live && nowMs - at > params.maxEntryAgeMinutes * 60 * 1000) {
        addAudit(audit, 'stale_snapshot', {match_id: game.match_id, market: market.market_label, timestamp: drop.timestamp, source: drop.source});
        return;
      }
      var audited = auditSample({
        open: drop.odd_open,
        current: drop.odd_current,
        reported: drop.reported_drop_pct,
        timestamp: drop.timestamp,
        source: drop.source
      }, game, market, audit);
      if (!audited) return;
      candidates.push({
        source: drop.source,
        timestamp: drop.timestamp,
        odd_open: drop.odd_open,
        odd_current: drop.odd_current,
        opening_timestamp: drop.opening_timestamp || null,
        reported_drop_pct: number(drop.reported_drop_pct),
        real_delta_pct: audited.real_delta_pct,
        drop_pct: audited.drop_pct,
        is_live: drop.is_live === true,
        score_at_signal: drop.score_at_signal || null,
        timestamp_basis: drop.timestamp_basis || 'market_observation'
      });
    });

    var obsList = (market.observations || []).filter(function (obs) {
      if (!marketSourceEnabled(obs.source, params.source)) return false;
      if ((market.drops || []).some(function (drop) {
        return drop.source === obs.source && drop.timestamp === obs.timestamp;
      })) return false;
      if (obs.is_live && !params.includeLive) {
        addAudit(audit, 'live_excluded', {match_id: game.match_id, market: market.market_label, source: obs.source});
        return false;
      }
      var at = Date.parse(obs.timestamp);
      if (!Number.isFinite(at)) {
        addAudit(audit, 'missing_timestamp', {match_id: game.match_id, market: market.market_label, source: obs.source});
        return false;
      }
      if (at > nowMs) {
        addAudit(audit, 'future_snapshot_timestamp', {match_id: game.match_id, market: market.market_label, timestamp: obs.timestamp, source: obs.source});
        return false;
      }
      if (!obs.is_live && Number.isFinite(kickoffMs) && at > kickoffMs) {
        addAudit(audit, 'post_kickoff_snapshot', {match_id: game.match_id, market: market.market_label, timestamp: obs.timestamp, source: obs.source});
        return false;
      }
      if (!obs.is_live && nowMs - at > params.maxEntryAgeMinutes * 60 * 1000) {
        addAudit(audit, 'stale_snapshot', {match_id: game.match_id, market: market.market_label, timestamp: obs.timestamp, source: obs.source});
        return false;
      }
      return validOdds(number(obs.odd));
    });

    var bySource = {};
    obsList.forEach(function (obs) {
      var k = String(obs.source || '');
      if (!bySource[k]) bySource[k] = [];
      bySource[k].push(obs);
    });

    Object.keys(bySource).forEach(function (srcKey) {
      var list = bySource[srcKey].slice().sort(function (a, b) {
        return Date.parse(a.timestamp) - Date.parse(b.timestamp);
      });
      var latest = list[list.length - 1];
      if (!latest) return;
      var latestAt = Date.parse(latest.timestamp);
      if ((market.drops || []).some(function (d) {
        return d.source === latest.source && d.timestamp === latest.timestamp;
      })) return;
      var targetOpenMs = Number.isFinite(kickoffMs) ? (kickoffMs - DAY) : null;
      var prior = list.slice(0, -1).filter(function (item) {
        return Date.parse(item.timestamp) <= latestAt;
      });
      var opening = null;
      if (targetOpenMs !== null) {
        var beforeDay = prior.filter(function (item) { return Date.parse(item.timestamp) <= targetOpenMs; });
        if (beforeDay.length) opening = beforeDay[beforeDay.length - 1];
      }
      if (!opening && prior.length) opening = prior[0];
      if (!opening) {
        addAudit(audit, 'insufficient_opening_history', {match_id: game.match_id, market: market.market_label, source: srcKey, timestamp: latest.timestamp});
        return;
      }
      var audited = auditSample({
        open: opening.odd,
        current: latest.odd,
        reported: null,
        timestamp: latest.timestamp,
        source: latest.source
      }, game, market, audit);
      if (!audited) return;

      candidates.push({
        source: latest.source,
        timestamp: latest.timestamp,
        odd_open: opening.odd,
        odd_current: latest.odd,
        opening_timestamp: opening.timestamp,
        reported_drop_pct: null,
        real_delta_pct: audited.real_delta_pct,
        drop_pct: audited.drop_pct,
        is_live: latest.is_live === true,
        score_at_signal: null,
        timestamp_basis: 'market_observation'
      });
    });

    candidates.sort(function (a, b) {
      if (a.is_live !== b.is_live) return a.is_live ? 1 : -1;
      return (Date.parse(b.timestamp) - Date.parse(a.timestamp)) || String(a.source || '').localeCompare(String(b.source || ''));
    });
    return candidates[0] || null;
  }

  function collectUpcomingSignalsForGame(game, params, nowMs, audit) {
    if (!game || !game.kickoff_utc) return [];
    if (!Array.isArray(game.markets) || !game.markets.length) {
      addAudit(audit, 'no_market_data', {match_id: game.match_id});
      return [];
    }
    var kickoffMs = Date.parse(game.kickoff_utc);
    if (!Number.isFinite(kickoffMs)) return [];
    var choices = [];
    game.markets.forEach(function (market) {
      if (!selectedMarket(market.market_group, params)) {
        addAudit(audit, 'market_not_selected', {match_id: game.match_id, market: market.market_label});
        return;
      }
      if (!marketSourceEnabled(market.source, params.source) && !(market.sources || []).some(function (source) {
        return marketSourceEnabled(source, params.source);
      })) {
        addAudit(audit, 'source_not_selected', {match_id: game.match_id, market: market.market_label, source: market.source});
        return;
      }
      var auditCountBefore = Object.keys(audit.counts).reduce(function (sum, key) { return sum + audit.counts[key]; }, 0);
      var candidate = pickLatestUpcomingCandidate(game, market, params, nowMs, audit);
      if (!candidate) {
        var auditCountAfter = Object.keys(audit.counts).reduce(function (sum, key) { return sum + audit.counts[key]; }, 0);
        if (auditCountAfter === auditCountBefore) {
          if ((market.audit_samples || []).some(function (sample) { return sample.timestamp == null; })) {
            addAudit(audit, 'missing_timestamp', {match_id: game.match_id, market: market.market_label, source: market.source});
          } else {
            addAudit(audit, 'no_eligible_snapshot', {match_id: game.match_id, market: market.market_label, source: market.source});
          }
        }
        return;
      }
      if (!validOdds(candidate.odd_current)) {
        addAudit(audit, 'invalid_current_odds', {match_id: game.match_id, market: market.market_label, source: candidate.source});
        return;
      }
      if (!params.includeLive && candidate.is_live) {
        addAudit(audit, 'live_excluded', {match_id: game.match_id, market: market.market_label, source: candidate.source});
        return;
      }
      if (candidate.drop_pct + 1e-9 < params.minDropPct) {
        addAudit(audit, 'drop_below_minimum', {match_id: game.match_id, market: market.market_label, source: candidate.source, drop_pct: candidate.drop_pct});
        return;
      }
      if (candidate.odd_current < params.minOdds || candidate.odd_current > params.maxOdds) {
        addAudit(audit, 'odds_out_of_range', {match_id: game.match_id, market: market.market_label, source: candidate.source, odd: candidate.odd_current});
        return;
      }
      var tsMs = Date.parse(candidate.timestamp);
      if (!Number.isFinite(tsMs)) {
        addAudit(audit, 'missing_timestamp', {match_id: game.match_id, market: market.market_label, source: candidate.source});
        return;
      }
      choices.push({
        match_id: game.match_id,
        home_team: game.home_team,
        away_team: game.away_team,
        competition: game.competition,
        kickoff_utc: game.kickoff_utc,
        market_group: market.market_group,
        market_label: market.market_label,
        market_key: market.key,
        selection: market.selection,
        line: market.line,
        is_live: candidate.is_live,
        source: candidate.source,
        decision_utc: candidate.timestamp,
        odd_open: candidate.odd_open,
        opening_timestamp: candidate.opening_timestamp,
        odd_current: candidate.odd_current,
        odd_current_timestamp: candidate.timestamp,
        reported_drop_pct: candidate.reported_drop_pct,
        real_delta_pct: candidate.real_delta_pct,
        drop_pct: candidate.drop_pct,
        score_at_signal: candidate.score_at_signal || null,
        timestamp_basis: candidate.timestamp_basis || 'market_observation',
        state: 'PENDING',
        status_label: 'PRÉ-JOGO / PENDENTE',
        result_fraction: null,
        profit_units: null
      });
    });
    var deduplicated = new Map();
    choices.forEach(function (signal) {
      var old = deduplicated.get(signal.market_key);
      if (!old || (old.is_live && !signal.is_live)
          || (old.is_live === signal.is_live && Date.parse(signal.decision_utc) > Date.parse(old.decision_utc))) {
        deduplicated.set(signal.market_key, signal);
      }
    });
    var selected = Array.from(deduplicated.values());
    var totalGoals = new Set(selected.filter(function (item) { return item.market_group === 'totals' || item.market_group === 'team_totals'; })
      .map(consensusLineKey)).size;
    var totalHandicaps = new Set(selected.filter(function (item) { return item.market_group === 'handicaps'; })
      .map(consensusLineKey)).size;
    var filtered = selected.filter(function (item) {
      if (item.market_group === 'totals' || item.market_group === 'team_totals') return totalGoals >= params.consensusGoals;
      if (item.market_group === 'handicaps') return totalHandicaps >= params.consensusHandicaps;
      return true;
    }).sort(function (a, b) {
      return (b.drop_pct - a.drop_pct)
        || (Date.parse(b.decision_utc) - Date.parse(a.decision_utc))
        || String(a.market_label || '').localeCompare(String(b.market_label || ''))
        || String(a.source || '').localeCompare(String(b.source || ''));
    });
    return filtered.sort(function (a, b) {
      return Date.parse(a.decision_utc) - Date.parse(b.decision_utc)
        || String(a.market_label || '').localeCompare(String(b.market_label || ''))
        || String(a.source || '').localeCompare(String(b.source || ''));
    });
  }

  function upcomingSignals12h(games, input, options) {
    if (!Array.isArray(games)) throw new TypeError('games must be an array');
    var params = parameters(input);
    var opts = options || {};
    var nowMs = opts.nowMs != null ? Number(opts.nowMs) : Date.now();
    if (!Number.isFinite(nowMs)) throw new TypeError('nowMs must be a valid timestamp');
    var windowMs = (opts.windowHours != null ? Number(opts.windowHours) : 12) * 60 * 60 * 1000;
    var upperMs = nowMs + windowMs;

    var futureGames = games.filter(function (game) {
      if (!game || isCancelled(game) || !game.kickoff_utc) return false;
      var kickoffMs = Date.parse(game.kickoff_utc);
      return Number.isFinite(kickoffMs) && kickoffMs > nowMs && kickoffMs <= upperMs;
    }).sort(function (a, b) {
      return Date.parse(a.kickoff_utc) - Date.parse(b.kickoff_utc)
        || String(a.match_id || '').localeCompare(String(b.match_id || ''));
    });

    var groups = [];
    var signals = [];
    var audit = {counts: {}, items: []};
    var gamesWithoutSignals = [];
    futureGames.forEach(function (game) {
      var gameAudit = {counts: {}, items: []};
      var gameSignals = collectUpcomingSignalsForGame(game, params, nowMs, gameAudit);
      Object.keys(gameAudit.counts).forEach(function (key) {
        audit.counts[key] = (audit.counts[key] || 0) + gameAudit.counts[key];
      });
      gameAudit.items.forEach(function (item) {
        if (audit.items.length < 500) audit.items.push(item);
      });
      if (!gameSignals.length) {
        gamesWithoutSignals.push({
          match_id: game.match_id,
          home_team: game.home_team,
          away_team: game.away_team,
          competition: game.competition,
          kickoff_utc: game.kickoff_utc,
          reasons: gameAudit.counts
        });
        return;
      }
      groups.push({
        match_id: game.match_id,
        home_team: game.home_team,
        away_team: game.away_team,
        competition: game.competition,
        kickoff_utc: game.kickoff_utc,
        signals: gameSignals
      });
      groups[groups.length - 1].signals.forEach(function (sig) {
        signals.push(Object.assign({}, sig, {group_index: groups.length - 1}));
      });
    });

    return {
      now_utc: new Date(nowMs).toISOString(),
      until_utc: new Date(upperMs).toISOString(),
      games_in_12h: futureGames.length,
      games_with_signals: groups.length,
      pending_signals_count: signals.length,
      groups: groups,
      signals: signals,
      games_without_signals: gamesWithoutSignals,
      audit: audit
    };
  }

  return {
    DEFAULT_PARAMS: DEFAULT_PARAMS,
    MARKET_GROUPS: MARKET_GROUPS,
    aliasMap: aliasMap,
    canonicalTeam: canonicalTeam,
    normalize_feeds: normalize_feeds,
    evaluate_signals: evaluate_signals,
    upcomingSignals12h: upcomingSignals12h,
    buildQuickProfitSummary: buildQuickProfitSummary,
    filterSignalView: filterSignalView,
    settle: function (signal, game) { return payoff(signal, game); },
    quarterResult: quarterResult,
    timestamp: timestamp,
    normalizedText: normalizedText
  };
});
