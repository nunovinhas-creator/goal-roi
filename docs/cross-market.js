/* Cross-Market Lab: contas do painel, sem página (testes em tests/cross-market.test.cjs).
   Os números oficiais de treino e validação vêm de cross-market-dados.json; aqui recalculam-se os da selecção feita na página. */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.Lab = factory();
})(typeof self !== 'undefined' ? self : this, function () {
  'use strict';
  var PERIODOS = {t: 'Treino', v: 'Validação', f: 'Teste final'};
  var FAMILIAS = {tot: 'Total de golos', tt_home: 'Golos da casa', tt_away: 'Golos de fora', ml: 'Vencedor (1X2)', ah: 'Handicap'};

  function decimal(x, casas) {
    if (x == null || !isFinite(x)) return '—';
    var s = Math.abs(x).toFixed(casas);
    return (x < 0 && Number(s) !== 0 ? '−' : '') + s.replace('.', ',');
  }
  function sinal(x, casas) { return x == null || !isFinite(x) ? '—' : (Number(Math.abs(x).toFixed(casas)) !== 0 && x > 0 ? '+' : '') + decimal(x, casas); }
  function inteiro(x) { return x == null ? '—' : String(Math.round(x)).replace(/\B(?=(\d{3})+(?!\d))/g, '\u00a0'); }
  function linha(x) { return String(x).replace('.', ','); }
  function qualidade(idade) { return idade <= 30 ? 'alta' : idade <= 120 ? 'intermédia' : 'baixa'; }
  function amostra(n) { return n >= 300 ? 'boa' : n >= 100 ? 'média' : n > 0 ? 'pequena' : 'sem dados'; }

  // Nome do mercado, do lado em que se lê a probabilidade (Mais de, casa)
  function mercado(m) {
    var p = String(m).split('|');
    if (p[0] === 'tot') return 'Mais de ' + linha(p[1]) + ' golos';
    if (p[0] === 'tt') return (p[1] === 'home' ? 'Casa' : 'Fora') + ' mais de ' + linha(p[2]);
    if (p[0] === 'ah') return 'Handicap casa ' + (Number(p[1]) > 0 ? '+' : Number(p[1]) < 0 ? '−' : '') + linha(Math.abs(Number(p[1])));
    return 'Vitória da casa';
  }

  // Uma linha por sinal, venha do ficheiro do estudo ou do teste final
  function doEstudo(d) {
    return d.sinais.map(function (r) {
      return {e: r[0], per: r[1], ini: r[2] * 60000, casa: r[3], fora: r[4], liga: r[5], linha: r[6], lado: r[7] ? 'under' : 'over', odd: r[8], p: r[9],
        prev: r[10], idade: r[11], clv: r[12], mov: r[13], pl: r[14], golos: r[15] == null ? null : [r[15], r[16]]};
    });
  }
  function doTeste(ao_vivo) {
    return (((ao_vivo || {}).teste || {}).sinais || []).map(function (s) {
      return {e: s.e, per: 'f', ini: Date.parse(s.inicio), casa: s.casa, fora: s.fora, liga: s.liga, linha: Number(s.mercado.split('|')[1]), lado: s.lado,
        odd: s.odd, p: s.p, prev: s.previsto, idade: s.idade, clv: s.clv == null ? null : s.clv, mov: s.mov == null ? null : s.mov,
        pl: s.pl == null ? null : s.pl, golos: s.golos || null, registado: s.registado, antes: s.antes};
    });
  }

  function bloco(ms) {                                          // hora de Lisboa, em blocos de 6 h
    var h = Number(new Intl.DateTimeFormat('en-GB', {timeZone: 'Europe/Lisbon', hour: '2-digit', hourCycle: 'h23'}).format(new Date(ms)));
    return Math.floor(h / 6);
  }
  function filtrar(rows, f) {
    var fortes = null;
    var r = rows.filter(function (s) {
      return (!f.e || s.e === f.e) && (!f.per || s.per === f.per) && (!f.linha || String(s.linha) === f.linha) && (!f.lado || s.lado === f.lado) &&
        (!f.qual || qualidade(s.idade) === f.qual) && (!f.liga || s.liga === f.liga) && (!f.hora || String(bloco(s.ini)) === f.hora);
    });
    if (f.forca && r.length) {
      fortes = r.map(function (s) { return Math.abs(s.prev); }).sort(function (a, b) { return a - b; })[Math.floor(r.length / 2)];
      r = r.filter(function (s) { return f.forca === 'forte' ? Math.abs(s.prev) >= fortes : Math.abs(s.prev) < fortes; });
    }
    return r.sort(function (a, b) { return a.ini - b.ini || (a.casa < b.casa ? -1 : 1); });
  }

  function media(v) { return v.length ? v.reduce(function (a, b) { return a + b; }, 0) / v.length : null; }
  // Intervalo a 95 % por reamostragem dos jogos (não dos sinais), sempre com a mesma semente
  function intervalo(rows, campo, voltas) {
    var g = {}, m = [];
    rows.forEach(function (s) { var k = s.casa + '|' + s.fora + '|' + s.ini; (g[k] = g[k] || [0, 0])[0] += s[campo]; g[k][1]++; });
    var v = Object.keys(g).map(function (k) { return g[k]; });
    if (v.length < 20) return null;
    var x = 20261223;
    function aleat() { x = (x + 0x6D2B79F5) | 0; var t = Math.imul(x ^ (x >>> 15), 1 | x); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; }
    for (var i = 0; i < (voltas || 1000); i++) {
      var a = 0, n = 0;
      for (var j = 0; j < v.length; j++) { var c = v[Math.floor(aleat() * v.length)]; a += c[0]; n += c[1]; }
      m.push(a / n);
    }
    m.sort(function (a, b) { return a - b; });
    return [m[Math.floor(.025 * m.length)], m[Math.ceil(.975 * m.length) - 1]];
  }
  // Quanto da aposta foi ganho e perdido: 1, 0,5 (linhas de quarto) ou 0 (devolvida)
  function partes(s) {
    if (s.pl > 0) return [Math.abs(s.pl - (s.odd - 1)) < .006 ? 1 : .5, 0];
    return s.pl < 0 ? [0, s.pl < -.75 ? 1 : .5] : [0, 0];
  }

  function medir(rows) {
    var com = rows.filter(function (s) { return s.clv != null; }), res = rows.filter(function (s) { return s.pl != null; });
    var lucro = 0, pico = 0, queda = 0, seq = 0, pior = 0, g = 0, p = 0, curva = [], baixa = [], jogos = {};
    rows.forEach(function (s) { jogos[s.casa + '|' + s.fora + '|' + s.ini] = 1; });
    res.forEach(function (s) {
      var x = partes(s);
      g += x[0]; p += x[1]; lucro += s.pl; pico = Math.max(pico, lucro); queda = Math.max(queda, pico - lucro);
      seq = s.pl < 0 ? seq + 1 : s.pl > 0 ? 0 : seq; pior = Math.max(pior, seq);
      curva.push([curva.length + 1, lucro, s]); baixa.push([baixa.length + 1, lucro - pico]);
    });
    var pr = res.map(function (s) { return {casa: s.casa, fora: s.fora, ini: s.ini, r: 100 * s.pl}; });
    var acerto = g + p ? 100 * g / (g + p) : null, implicita = res.length ? 100 * media(res.map(function (s) { return 1 / s.odd; })) : null;
    return {sinais: rows.length, jogos: Object.keys(jogos).length, medidos: com.length, resultados: res.length, odd: media(rows.map(function (s) { return s.odd; })),
      clv: media(com.map(function (s) { return s.clv; })), clv_ic: intervalo(com, 'clv'), mov: media(com.map(function (s) { return s.mov; })),
      acerto: acerto, implicita: implicita, edge: acerto == null ? null : acerto - implicita, roi: res.length ? 100 * lucro / res.length : null, roi_ic: intervalo(pr, 'r'),
      lucro: lucro, queda: queda, seq: pior, curva: curva, baixa: baixa, amostra: amostra(com.length)};
  }

  function resultado(s) {
    if (s.pl == null) return s.golos ? 'fora das contas' : s.clv == null ? 'por jogar' : 'sem resultado';
    var x = partes(s);
    return x[0] === 1 ? 'ganha' : x[0] ? 'meio ganha' : x[1] === 1 ? 'perdida' : x[1] ? 'meio perdida' : 'devolvida';
  }
  function divisoes(a, b, n) {
    var bruto = (b - a) / (n || 4), base = Math.pow(10, Math.floor(Math.log10(bruto))), passo = [1, 2, 2.5, 5, 10].map(function (k) { return k * base; })
      .filter(function (k) { return k >= bruto - 1e-12; })[0], out = [];
    for (var v = Math.ceil(a / passo - 1e-9) * passo; v <= b + 1e-9; v += passo) out.push(Math.abs(v) < 1e-9 ? 0 : Number(v.toFixed(6)));
    return out;
  }
  function ha(min) {
    if (min == null) return '—';
    min = Math.max(0, Math.round(min));
    return min < 1 ? 'agora' : min < 60 ? 'há ' + min + ' min' : min < 2880 ? 'há ' + Math.floor(min / 60) + ' h' + (min < 600 && min % 60 ? ' ' + min % 60 + ' min' : '') : 'há ' + Math.floor(min / 1440) + ' dias';
  }
  return {PERIODOS: PERIODOS, FAMILIAS: FAMILIAS, decimal: decimal, sinal: sinal, inteiro: inteiro, linha: linha, qualidade: qualidade, amostra: amostra, mercado: mercado,
    doEstudo: doEstudo, doTeste: doTeste, filtrar: filtrar, intervalo: intervalo, partes: partes, medir: medir, resultado: resultado, divisoes: divisoes, bloco: bloco, ha: ha};
});
