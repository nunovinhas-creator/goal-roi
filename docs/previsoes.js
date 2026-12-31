/* Separador «Previsões» de pinnacle.html: os jogos do dia (scripts/previsoes.py) e o «Perfil do jogo», que procura os 800 jogos mais
   parecidos em perfil-jogos.csv. A conta do perfil é a mesma do Python; tests/test_previsoes.py compara as duas em node. */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.Previsoes = factory();
})(typeof self !== 'undefined' ? self : this, function () {
  'use strict';
  // [grupo, nome, condição(golos casa, golos fora, 1.ª parte casa, 1.ª parte fora, cantos casa, cantos fora, cartões casa, cartões fora)]
  const MK = [['g', 'Casa marca', (a, b) => a > 0], ['g', 'Fora marca', (a, b) => b > 0], ['g', 'Casa marca 2+', (a, b) => a > 1], ['g', 'Fora marca 2+', (a, b) => b > 1],
    ['g', 'Mais de 1,5', (a, b) => a + b > 1], ['g', 'Mais de 2,5', (a, b) => a + b > 2], ['g', 'Mais de 3,5', (a, b) => a + b > 3],
    ['g', 'Menos de 1,5', (a, b) => a + b < 2], ['g', 'Menos de 2,5', (a, b) => a + b < 3], ['g', 'Menos de 3,5', (a, b) => a + b < 4],
    ['g', 'Ambas marcam', (a, b) => a > 0 && b > 0], ['g', 'Ambas não marcam', (a, b) => !(a > 0 && b > 0)],
    ['r', 'Casa vence', (a, b) => a > b], ['r', 'Empate', (a, b) => a === b], ['r', 'Fora vence', (a, b) => a < b], ['r', '1X', (a, b) => a >= b], ['r', 'X2', (a, b) => a <= b], ['r', '12', (a, b) => a !== b],
    ['r', 'Casa vence por 2+', (a, b) => a - b > 1], ['r', 'Fora vence por 2+', (a, b) => b - a > 1], ['r', 'Casa vence sem sofrer', (a, b) => a > b && !b], ['r', 'Fora vence sem sofrer', (a, b) => b > a && !a],
    ['r', '1X e Mais de 1,5', (a, b) => a >= b && a + b > 1], ['r', 'X2 e Mais de 1,5', (a, b) => a <= b && a + b > 1],
    ['r', 'Casa vence e Mais de 2,5', (a, b) => a > b && a + b > 2], ['r', 'Fora vence e Mais de 2,5', (a, b) => a < b && a + b > 2],
    ['p', '1.ª parte Mais de 0,5', (a, b, c, d) => c + d > 0], ['p', '1.ª parte Mais de 1,5', (a, b, c, d) => c + d > 1],
    ['p', '2.ª parte Mais de 0,5', (a, b, c, d) => a + b - c - d > 0], ['p', '2.ª parte Mais de 1,5', (a, b, c, d) => a + b - c - d > 1],
    ['p', 'Golo nas duas partes', (a, b, c, d) => c + d > 0 && a + b - c - d > 0],
    ['p', 'Casa vence ao intervalo', (a, b, c, d) => c > d], ['p', 'Empate ao intervalo', (a, b, c, d) => c === d], ['p', 'Fora vence ao intervalo', (a, b, c, d) => c < d],
    ['c', 'Mais de 8,5 cantos', (a, b, c, d, e, f) => e + f > 8], ['c', 'Mais de 9,5 cantos', (a, b, c, d, e, f) => e + f > 9], ['c', 'Mais de 10,5 cantos', (a, b, c, d, e, f) => e + f > 10],
    ['c', 'Menos de 9,5 cantos', (a, b, c, d, e, f) => e + f < 10], ['c', 'Menos de 10,5 cantos', (a, b, c, d, e, f) => e + f < 11],
    ['c', 'Casa com mais cantos', (a, b, c, d, e, f) => e > f], ['c', 'Fora com mais cantos', (a, b, c, d, e, f) => e < f],
    ['k', 'Mais de 2,5 cartões', (a, b, c, d, e, f, g, h) => g + h > 2], ['k', 'Mais de 3,5 cartões', (a, b, c, d, e, f, g, h) => g + h > 3], ['k', 'Mais de 4,5 cartões', (a, b, c, d, e, f, g, h) => g + h > 4],
    ['k', 'Menos de 3,5 cartões', (a, b, c, d, e, f, g, h) => g + h < 4], ['k', 'Menos de 4,5 cartões', (a, b, c, d, e, f, g, h) => g + h < 5],
    ['k', 'Casa com mais cartões', (a, b, c, d, e, f, g, h) => g > h], ['k', 'Fora com mais cartões', (a, b, c, d, e, f, g, h) => g < h]];
  const FALTA = -32768;

  // perfil-jogos.csv -> 17 colunas: 0–4 golos, 5–6 cantos, 7–8 cartões (centésimos de logaritmo); 9–16 o que aconteceu (−1 = não se sabe)
  function lerJogos(texto) {
    const L = texto.trim().split('\n').slice(1), n = L.length, T = Array.from({length: 17}, () => new Int16Array(n));
    for (let i = 0; i < n; i++) { const c = L[i].split(','); for (let j = 0; j < 17; j++) T[j][i] = c[j] === '' || c[j] === undefined ? (j < 9 ? FALTA : -1) : +c[j]; }
    return T;
  }
  function vizinhos(J, q, cols, sd, obrigatoria, K) {
    const n = J[0].length, d = new Float64Array(n).fill(Infinity);
    for (let i = 0; i < n; i++) {
      if (J[obrigatoria][i] < 0) continue;
      let s = 0;
      for (let j = 0; j < cols.length; j++) { const v = J[cols[j]][i]; if (v === FALTA) { s = Infinity; break; } const x = (v - q[j]) / sd[j]; s += x * x; }
      d[i] = s;
    }
    const lim = Float64Array.from(d).sort()[K - 1], o = [];
    for (let i = 0; i < n && o.length < K; i++) if (d[i] <= lim) o.push(i);
    return o;
  }
  // Q: {g: [5 medidas], c: [2] ou null, k: [2] ou null} -> {p: {mercado: probabilidade corrigida}, jogos: os mais parecidos}
  function contas(J, M, Q) {
    const V = {g: vizinhos(J, Q.g, [0, 1, 2, 3, 4], M.dp[0], 9, M.vizinhos)}, p = {};
    V.r = V.g; V.p = V.g.filter(i => J[11][i] >= 0);
    if (Q.c) V.c = vizinhos(J, Q.c, [5, 6], M.dp[1], 13, M.vizinhos);
    if (Q.k) V.k = vizinhos(J, Q.k, [7, 8], M.dp[2], 15, M.vizinhos);
    for (const [g, nome, f] of MK) {
      if (!V[g]) continue;
      let s = 0;
      for (const i of V[g]) s += f(J[9][i], J[10][i], J[11][i], J[12][i], J[13][i], J[14][i], J[15][i], J[16][i]);
      const w = M.cal[nome], x = Math.min(.99, Math.max(.01, s / V[g].length));
      p[nome] = 1 / (1 + Math.exp(-(w[0] + w[1] * Math.log(x / (1 - x)))));
    }
    const t = p['Casa vence'] + p['Empate'] + p['Fora vence'];
    for (const k of ['Casa vence', 'Empate', 'Fora vence']) p[k] /= t;
    p['1X'] = 1 - p['Fora vence']; p['X2'] = 1 - p['Casa vence']; p['12'] = 1 - p['Empate'];
    return {p, jogos: V.g};
  }
  const lg = Math.log, cem = x => 100 * x;
  function medidas(casa, fora, liga) {
    const z = (k, m) => m && casa[k] && casa[k][0] != null && fora[k] && fora[k][0] != null ? [casa[k][0] + fora[k][1] + lg(m[0]), fora[k][0] + casa[k][1] + lg(m[1])].map(cem) : null;
    return {g: [casa.g[0], casa.g[1], fora.g[0], fora.g[1], lg((liga.golos[0] + liga.golos[1]) / 2)].map(cem), c: z('c', liga.cantos), k: z('k', liga.cartoes)};
  }
  const pt = dia => dia.split('-').reverse().join('/');
  // o que se diz por cima dos jogos: ainda sem previsão de hoje, dia sem jogos ou só outras ligas
  function nota(d, dia) {
    if (d.dia !== dia) return 'As previsões de hoje saem a partir das ' + (d.hora || 9) + 'h00.' + (d.dia && (d.jogos || []).length ? ' Estas são as de ' + pt(d.dia) + '.' : '');
    if (!(d.jogos || []).length) return 'Hoje não há jogos com odds que cheguem para uma previsão.';
    return d.outras ? 'Hoje não há previsões das 18 ligas. Estas são de outras ligas, com a mesma conta da Pinnacle e sem perfil.' : '';
  }
  const nucleo = {MK, lerJogos, vizinhos, contas, medidas, nota};
  if (typeof document === 'undefined') return nucleo;

  // ------------------------------------------------------------------------------ página
  const $ = id => document.getElementById(id), num = (x, d) => Number(x).toFixed(d).replace('.', ','), pc = x => Math.round(100 * x) + '\u00a0%';
  const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => '&#' + c.charCodeAt(0) + ';');
  const data = (iso, o) => new Date(iso).toLocaleString('pt-PT', Object.assign({timeZone: 'Europe/Lisbon'}, o)), hora = iso => data(iso, {hour: '2-digit', minute: '2-digit'});
  const LIGAS = {E0: 'Inglaterra, Premier League', E1: 'Inglaterra, Championship', E2: 'Inglaterra, League One', E3: 'Inglaterra, League Two', SC0: 'Escócia, Premiership', P1: 'Portugal, Primeira Liga', SP1: 'Espanha, La Liga', SP2: 'Espanha, Segunda',
    I1: 'Itália, Serie A', I2: 'Itália, Serie B', D1: 'Alemanha, Bundesliga', D2: 'Alemanha, 2. Bundesliga', F1: 'França, Ligue 1', F2: 'França, Ligue 2', N1: 'Países Baixos, Eredivisie', B1: 'Bélgica, Pro League', T1: 'Turquia, Süper Lig', G1: 'Grécia, Super League'};
  const S = {vista: 'jogo', liga: 'P1', casa: null, fora: null, grupo: 't', tudo: false};
  let D = null, J = null, M = null, R = [], pedido = null, aberta = false, passo = 0;

  const kpi = (t, v, sub) => '<div class="kpi"><small>' + t + '</small><strong>' + v + '</strong><small>' + sub + '</small></div>';
  const agora = (g, n) => g.agora && g.agora[n] != null ? g.agora[n] : g.p[n];
  // se a odd entretanto desceu abaixo da mínima, a sugestão deixa de se mostrar até o jogo começar (o registo conta-a na mesma)
  const visiveis = g => g.picks.filter(n => g.deu || Date.parse(g.kickoff) <= Date.now() || agora(g, n) <= 1 / D.odd_min);
  const deu = x => x === true ? '<b class="pos">sim</b>' : x === false ? '<b class="neg">não</b>' : '<span class="muted">devolvida</span>';
  const lado = g => g.ft ? '<b>' + g.ft[0] + '-' + g.ft[1] + '</b>' : Date.parse(g.kickoff) <= Date.now() ? 'já começou' : hora(g.kickoff);
  // a odd mais alta vista entre várias casas, a verde quando chega à mínima deste momento
  function alta(g, n) {
    const o = g.altas && g.altas[n];
    return !o || g.deu ? '' : '<br><span class="' + (o[0] * agora(g, n) >= 1 ? 'pos ha' : 'muted') + '">há a ' + num(o[0], 2) + (o[2] ? ' na ' + esc(o[2]) : '') + '</span>';
  }
  // uma sugestão: nome, Pinnacle, perfil, odd mínima ou o que aconteceu
  function sugestao(g, n, nome) {
    const p = g.deu ? g.p[n] : agora(g, n);
    return '<tr><td>' + nome + alta(g, n) + '</td><td><b>' + pc(p) + '</b></td>' + (D.outras ? '' : '<td>' + (g.h[n] != null ? pc(g.h[n]) : '—') + '</td>') + '<td>' + (g.deu ? deu(g.deu[n]) : num(1 / p, 2)) + '</td></tr>';
  }
  const tabela = (cabeca, corpo, fim) => '<table class="pv-t"><thead><tr><th>' + cabeca + '</th><th>Pinnacle</th>' + (D.outras ? '' : '<th>Perfil</th>') + '<th>' + fim + '</th></tr></thead><tbody>' + corpo + '</tbody></table>';
  function linhaJogo(g) {
    return '<article class="pv"><div class="mi-top"><b>' + esc(g.home) + ' – ' + esc(g.away) + '</b><span>' + lado(g) + '</span></div><p class="muted">' + esc(LIGAS[g.div] || g.league) + '</p>' +
      tabela('Sugestão', visiveis(g).map(n => sugestao(g, n, esc(D.familias[g.familia[n]] === '1X2' || g.familia[n] === 'handicap' ? D.familias[g.familia[n]] + ': ' + g.nomes[n] : g.nomes[n]) + (g.familia[n] === 'ambas' ? ' <span class="muted">estimada</span>' : ''))).join(''), g.deu ? 'Deu?' : 'Odd mín.') +
      (g.eq ? '<button type="button" data-eid="' + esc(g.eid) + '">Ver o perfil do jogo</button>' : '') + '</article>';
  }
  function linhaMercado(f, jogos) {
    const c = []; jogos.forEach(g => visiveis(g).forEach(n => { if (g.familia[n] === f) c.push([g.deu ? g.p[n] : agora(g, n), g, n]); }));
    if (!c.length) return '<p class="empty">Nenhum destes jogos tem sugestão neste mercado.</p>';
    return '<article class="pv">' + tabela('Sugestão', c.sort((a, b) => b[0] - a[0]).map(x => sugestao(x[1], x[2], '<b>' + esc(x[1].nomes[x[2]]) + '</b><br><span class="muted">' + esc(x[1].home) + ' – ' + esc(x[1].away) + ', ' + lado(x[1]) + (D.outras ? '<br>' + esc(x[1].league) : '') + '</span>')).join(''), 'Odd mín.') + '</article>';
  }
  // as odds que pagavam acima da mínima quando foram vistas (scripts/melhores_odds.py), da mais recente para a mais antiga
  function linhasAltas(M) {
    if (!M || !M.jogos || !M.jogos.length) return '<p class="empty">Ainda não saiu nenhuma. As odds das várias casas chegam à terça e à sexta.</p>';
    const quando = iso => data(iso, {weekday: 'short'}).slice(0, 3) + '. ' + data(iso, {day: '2-digit', month: '2-digit'}) + ' às ' + hora(iso), porLote = {};
    M.jogos.forEach(g => (porLote[g.saiu] = porLote[g.saiu] || []).push(g));
    return Object.keys(porLote).map(k => '<article class="pv"><p class="muted">Odds vistas ' + quando(porLote[k][0].vista) + '. Podem já ter mudado.</p><table class="pv-t"><thead><tr><th>Sugestão</th><th>Acerto</th><th>Mín.</th><th>Odd</th></tr></thead><tbody>' +
      porLote[k].sort((a, b) => b.p - a.p).map(g => '<tr><td><b>' + esc(g.nome) + '</b><br><span class="muted">' + esc(g.home) + ' – ' + esc(g.away) + (g.ft ? '' : ', ' + quando(g.kickoff)) + '</span>' + (g.ft ? '<br><b>' + g.ft[0] + '-' + g.ft[1] + '</b> ' + deu(g.deu === 'devolvida' ? null : g.deu) : '') +
        '</td><td>' + pc(g.p) + '</td><td>' + num(1 / g.p, 2) + '</td><td><b>' + num(g.odd, 2) + '</b>' + (g.casa ? '<br><span class="muted">' + esc(g.casa) + '</span>' : '') + '</td></tr>').join('') + '</tbody></table></article>').join('');
  }
  function kpiAltas(M) {
    const r = (M && M.registo) || {n: 0};
    return kpi('Acima da mínima', r.n ? (r.lucro < 0 ? '−' : '+') + num(Math.abs(r.lucro), 2) : '—', r.n ? 'lucro a 1 por aposta; ' + r.certas + ' certas em ' + (r.n - r.devolvidas) : 'ainda sem resultados');
  }
  const hojeLisboa = () => new Date().toLocaleDateString('sv-SE', {timeZone: 'Europe/Lisbon'});
  function hoje() {
    const dia = hojeLisboa(), e = D.dia === dia, o = D.registo_outras || {n: 0}, aviso = nota(D, dia);
    const g = D.jogos || [], r = D.registo || {}, F = D.familias || {};
    const porvir = g.filter(x => Date.parse(x.kickoff) > Date.now()).length, envio = {entregue: 'mensagem enviada', reservado: 'mensagem a sair', falhou: 'mensagem falhou', incerta: 'envio por confirmar'}[D.status] || 'sem mensagem';
    $('n-previsoes').textContent = porvir;
    $('pv-titulo').textContent = 'Previsões de ' + pt(dia);
    $('pv-kpis').innerHTML = kpi('Jogos previstos', e ? g.length : '—', e ? porvir + ' por começar' : 'a partir das ' + (D.hora || 9) + 'h00') + kpi('Telegram', e && D.em ? hora(D.em) : '—', e ? envio : 'ainda por enviar') +
      Object.keys(F).map(k => { const x = r[k] || {n: 0}; return kpi(F[k], x.n ? pc(x.certas / x.n) : '—', x.n ? 'certas em ' + x.n + '; previa ' + pc(x.previsto) : 'ainda sem resultados'); }).join('') + (o.n ? kpi('Outras ligas', pc(o.certas / o.n), 'certas em ' + o.n + '; previa ' + pc(o.previsto)) : '') + kpiAltas(D.melhores);
    $('pv-ordem').innerHTML = [['jogo', 'Por jogo'], ['alta', 'Acima da mínima']].concat(Object.entries(F)).map(x => '<button type="button" data-o="' + x[0] + '" aria-pressed="' + (x[0] === S.vista) + '">' + x[1] + '</button>').join('');
    $('pv-jogos').innerHTML = S.vista === 'alta' ? linhasAltas(D.melhores) : (aviso ? '<p style="margin-bottom:12px" class="' + (g.length ? 'sub' : 'empty') + '">' + esc(aviso) + '</p>' : '') + (!g.length ? '' :
      S.vista === 'jogo' ? g.filter(x => visiveis(x).length).map(linhaJogo).join('') : linhaMercado(S.vista, g));
  }

  const nivel = (x, c) => x < c[0] ? 'pouco' : x < c[1] ? 'normal' : 'muito', opcoes = (id, v, sel) => { $(id).innerHTML = v.map(x => '<option value="' + esc(x[0]) + '">' + esc(x[1]) + '</option>').join(''); $(id).value = sel; };
  function campos() {
    const P = D.perfis, t = P.equipas.filter(x => x.l === S.liga).map(x => x.n).sort((a, b) => a.localeCompare(b, 'pt'));
    if (!t.includes(S.casa)) S.casa = t[0];
    if (!t.includes(S.fora) || S.fora === S.casa) S.fora = t.find(x => x !== S.casa);
    opcoes('pf-liga', P.ligas.map(l => [l.id, LIGAS[l.id] || l.id]), S.liga); opcoes('pf-casa', t.map(x => [x, x]), S.casa); opcoes('pf-fora', t.map(x => [x, x]), S.fora);
  }
  function lista() {
    const L = R.filter(r => S.grupo === 't' || r.g === S.grupo);
    $('pf-lista').innerHTML = L.slice(0, S.tudo ? 99 : 10).map(r => { const d = Math.round(100 * r.p) - Math.round(100 * r.q);
      return '<li><span class="nm">' + r.n + '</span><b>' + pc(r.p) + '</b><span class="br"><i style="width:' + (100 * r.p).toFixed(1) + '%"></i><u style="left:' + (100 * r.q).toFixed(1) + '%"></u></span><span class="muted">' + (d ? (d > 0 ? '+' : '−') + Math.abs(d) + (Math.abs(d) === 1 ? ' ponto' : ' pontos') : 'normal') + '</span></li>'; }).join('') || '<li class="muted">Esta liga não tem estes dados.</li>';
    $('pf-mais').hidden = L.length <= 10; $('pf-mais').textContent = S.tudo ? 'Mostrar só os 10 primeiros' : 'Mostrar os ' + L.length + ' mercados';
    document.querySelectorAll('#pf-grupos button').forEach(b => b.setAttribute('aria-pressed', b.dataset.g === S.grupo));
  }
  function perfil() {
    if (!J || !M || !D.perfis) return;
    const P = D.perfis, l = P.ligas.find(x => x.id === S.liga), h = P.equipas.find(x => x.l === S.liga && x.n === S.casa), a = P.equipas.find(x => x.l === S.liga && x.n === S.fora);
    if (!l || !h || !a) return;
    const zero = {g: [0, 0], c: [0, 0], k: [0, 0]}, c = contas(J, M, medidas(h, a, l)), N = contas(J, M, medidas(zero, zero, l)).p, placar = {};
    c.jogos.forEach(i => { const k = J[9][i] + '-' + J[10][i]; placar[k] = (placar[k] || 0) + 1; });
    $('pf-equipas').innerHTML = [h, a].map(x => '<div class="kpi"><strong>' + esc(x.n) + '</strong><small>marca ' + num(x.g[2], 2) + ' por jogo (' + nivel(x.g[0], M.cortes[0]) + ')</small><small>sofre ' + num(x.g[3], 2) + ' por jogo (' + nivel(x.g[1], M.cortes[1]) + ')</small></div>').join('');
    $('pf-placar').textContent = 'Resultados mais vistos nos ' + M.vizinhos + ' jogos mais parecidos: ' + Object.entries(placar).sort((x, y) => y[1] - x[1]).slice(0, 4).map(x => x[0] + ' (' + pc(x[1] / c.jogos.length) + ')').join(', ') + '.';
    R = MK.filter(m => c.p[m[1]] != null).map(m => ({g: m[0], n: m[1], p: c.p[m[1]], q: N[m[1]]})).sort((x, y) => y.p - x.p); lista();
  }
  async function carrega() {
    if (pedido || !D || !D.perfis) return pedido;
    $('pf-placar').textContent = 'A ler os jogos (2 MB)…';
    const le = f => fetch(f).then(r => { if (!r.ok) throw new Error(r.status); return r; });
    pedido = Promise.all([le('perfil-modelo.json').then(r => r.json()), le('perfil-jogos.csv').then(r => r.text())]).then(x => { M = x[0]; J = lerJogos(x[1]); perfil(); })
      .catch(() => { pedido = null; $('pf-placar').textContent = 'Não consegui ler os jogos. Muda de separador e volta para tentar outra vez.'; });
    return pedido;
  }
  function liga() {
    if (passo) return; passo = 1;
    $('pv-ordem').addEventListener('click', e => { const o = e.target.dataset.o; if (o) { S.vista = o; hoje(); } });
    $('pv-jogos').addEventListener('click', e => {
      const g = e.target.dataset.eid && D.jogos.find(x => String(x.eid) === e.target.dataset.eid);
      if (!g) return;
      S.liga = g.div; S.casa = g.eq[0]; S.fora = g.eq[1]; campos(); perfil(); $('perfil').scrollIntoView();
    });
    $('pf-liga').addEventListener('change', e => { S.liga = e.target.value; campos(); perfil(); });
    $('pf-casa').addEventListener('change', e => { if (e.target.value === S.fora) S.fora = S.casa; S.casa = e.target.value; campos(); perfil(); });
    $('pf-fora').addEventListener('change', e => { if (e.target.value === S.casa) S.casa = S.fora; S.fora = e.target.value; campos(); perfil(); });
    $('pf-grupos').addEventListener('click', e => { const g = e.target.dataset.g; if (g) { S.grupo = g; lista(); } });
    $('pf-mais').addEventListener('click', () => { S.tudo = !S.tudo; lista(); });
  }
  // chamada quando chegam os dados ao vivo
  function mostra(dados) {
    D = dados; liga(); hoje();
    const tem = !!(D.perfis && D.perfis.equipas.length);
    $('pf-corpo').hidden = !tem; $('pf-vazio').hidden = tem;
    if (tem) {
      const g = (D.jogos || []).find(x => x.eq && Date.parse(x.kickoff) > Date.now());
      if (!S.casa && g) { S.liga = g.div; S.casa = g.eq[0]; S.fora = g.eq[1]; }
      if (!D.perfis.ligas.some(l => l.id === S.liga)) S.liga = D.perfis.ligas[0].id;
      $('pf-ate').textContent = D.perfis.ate.split('-').reverse().join('/'); campos();
      if (aberta) carrega();
    }
  }
  // chamada quando o separador abre: só então se descarregam os 2 MB
  function abre() { aberta = true; carrega(); }
  return Object.assign({mostra, abre}, nucleo);
});
