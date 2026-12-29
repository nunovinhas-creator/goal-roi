/* Página do Black Box. Lê blackbox-dados.json, feito por research/blackbox/relatorios.py: só resumos, nenhuma série de odds. */
(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const num = (x, d = 1, sinal = false) => x == null || !isFinite(x) ? '—' : ((sinal && x > 0 ? '+' : '') + Number(x).toFixed(d)).replace('.', ',').replace('-', '−');
  const pct = (x, d = 1, sinal = false) => x == null || !isFinite(x) ? '—' : num(100 * x, d, sinal) + '\u00a0%';
  const mil = x => x == null ? '—' : Math.round(x).toLocaleString('pt-PT').replace(/\./g, ' ');
  const milhoes = x => x >= 1e6 ? num(x / 1e6, 0) + ' milhões' : mil(x);
  const el = (tag, cls, txt) => { const e = document.createElement(tag); if (cls) e.className = cls; if (txt != null) e.textContent = txt; return e; };
  const CLASSE = {ROBUST: 'Robusto', VALIDATED: 'Validado', PROMISING: 'Prometedor', EXPLORATORY: 'Exploratório', REJECTED: 'Rejeitado'};

  function linhas(id, dados) {
    const tb = $(id).tBodies[0];
    tb.replaceChildren(...dados.map(cs => { const tr = el('tr'); cs.forEach(c => tr.appendChild(el('td', c === '—' ? 'nada' : '', c))); return tr; }));
  }
  function fila(host, rotulo, nota, valor, faz, desc) {
    const f = el('div', 'fila'), r = el('div', 'rot'), a = el('span', '', rotulo + ' ');
    if (nota) a.appendChild(el('small', '', nota));
    r.append(a, el('span', '', valor));
    const v = el('div', 'via');
    v.tabIndex = 0;
    v.setAttribute('role', 'img');
    v.setAttribute('aria-label', desc || rotulo + ': ' + valor);
    faz(v);
    f.append(r, v);
    host.appendChild(f);
  }
  function peca(v, tag, cls, est) { const e = el(tag, cls); Object.assign(e.style, est); v.appendChild(e); }
  function eixo(host, ticks, pos, fmt) {
    const e = el('div', 'eixo');
    ticks.forEach(t => { const s = el('span', '', fmt(t)); s.style.left = pos(t) + '%'; e.appendChild(s); });
    host.appendChild(e);
  }

  function resumo(D) {
    const T = D.experiencias.filter(e => e.estudo === 'resultado'), M = D.experiencias.filter(e => e.estudo === 'movimento');
    const pr = T.reduce((s, e) => s + e.conf, 0), pm = D.classes.ROBUST + D.classes.VALIDATED;
    const vd = $('veredito'), rel = D.relogio.find(r => r.min === 120), cs = D.casas.periodos.find(p => p.nome === 'tudo');
    vd.append(el('h2', '', pr ? pr + ' padrões de resultado confirmados' : 'Os movimentos das odds não dão lucro sozinhos'),
      el('p', '', 'Testei ' + milhoes(D.combinacoes) + ' de combinações em ' + mil(D.jogos) + ' jogos do Goal-ROI e ' + mil(D.europa) + ' jogos europeus. Para prever o resultado, ' + (pr ? pr + ' resistiram.' : 'nenhuma se confirmou nos jogos seguintes.')),
      el('p', '', 'O único caminho com valor medido é outro: comparar casas. Apostar na que paga acima do preço justo da Pinnacle valeu ' + pct(cs.pinnacle[0], 1, true) + ' no fecho, em ' + mil(cs.n) + ' apostas europeias. Falta provar que dá com as casas e as horas a que se consegue mesmo apostar.'));
    const k = (t, v, s) => { const d = el('div', 'kpi'); d.append(el('small', '', t), el('strong', '', v), el('em', '', s)); return d; };
    $('kpis').append(k('Combinações testadas', milhoes(D.combinacoes), 'mais ' + milhoes(D.combinacoes_ensaios) + ' em ensaios'), k('Jogos com resultado', mil(D.com_resultado), 'de ' + mil(D.jogos) + ', mais ' + mil(D.europa) + ' da Europa'),
      k('Padrões que prevêem o resultado', String(pr), 'confirmados em jogos novos'), k('Padrões do movimento', String(pm), 'validados; o ganho não paga a margem, perto de ' + pct(-rel.mais / 100, 0)));
    // persistência
    const h = $('g-persist'), lo = Math.min(-.3, ...D.experiencias.map(e => Math.min(e.persist[0], e.persist[1]))) - .03, hi = Math.max(.8, ...D.experiencias.map(e => e.persist[0])) + .04;
    const pos = x => 100 * (x - lo) / (hi - lo);
    [['Prever o resultado do jogo', T], ['Prever o movimento da odd', M]].forEach(([t, L]) => {
      h.appendChild(el('p', 'grupo', t));
      L.forEach(e => fila(h, NOMES[e.nome] || e.texto, '', num(e.persist[0], 2), v => {
        peca(v, 'u', '', {left: pos(0) + '%'});
        peca(v, 'i', 'faixa', {left: pos(e.persist[1]) + '%', width: pos(e.persist[2]) - pos(e.persist[1]) + '%'});
        peca(v, 'b', '', {left: pos(e.persist[0]) + '%'});
      }, (NOMES[e.nome] || e.texto) + ': ' + num(e.persist[0], 2) + '; acaso entre ' + num(e.persist[1], 2) + ' e ' + num(e.persist[2], 2)));
    });
    eixo(h, [0, .2, .4, .6, .8].filter(t => t < hi), pos, t => num(t, 1));
    linhas('t-exp', D.experiencias.map(e => [NOMES[e.nome] || e.texto, mil(e.comb), num(e.persist[0], 2), num(e.persist[1], 2) + ' a ' + num(e.persist[2], 2), String(e.cand), String(e.passam), String(e.conf)]));
  }
  const NOMES = {'R-T6': 'Goal-ROI, 6 h antes', 'R-T2': 'Goal-ROI, 2 h antes', 'R-T0': 'Goal-ROI, no início', 'S-T0': 'Goal-ROI, ordem dos movimentos', 'R-EU-PRE': 'Europa, odd de sexta ou terça', 'R-EU-FECHO': 'Europa, odd de fecho', 'C-EU-PRE': 'Europa, erro do próprio preço (sexta ou terça)', 'C-EU-FECHO': 'Europa, erro do próprio preço (fecho)',
    'M-T6-T2': 'Goal-ROI, das 6 h às 2 h', 'M-T6-T0': 'Goal-ROI, das 6 h ao início', 'M-T2-T0': 'Goal-ROI, das 2 h ao início', 'S-T2': 'Goal-ROI, ordem até às 2 h', 'M-EU': 'Europa, até ao fecho'};

  function casas(D) {
    const c = D.casas, t = c.periodos.find(p => p.nome === 'tudo'), g = c.goalroi;
    $('casas-sub').textContent = 'A regra: se uma casa paga mais ' + pct(c.limiar, 0) + ' do que o preço justo da Pinnacle, aposta nessa casa. É conhecida, não saiu da pesquisa. Com a melhor odd do mercado, em 18 ligas europeias, deu ' + mil(t.n) + ' apostas, um valor de ' + pct(t.pinnacle[0], 1, true) + ' no fecho e um ROI de ' + pct(t.roi[0], 1, true) + ' (entre ' + pct(t.roi[1], 1, true) + ' e ' + pct(t.roi[2], 1, true) + ').';
    const h = $('g-casas'), E = c.epocas, vs = E.flatMap(e => [...e.pinnacle, ...e.media]), lo = Math.min(0, ...vs) - .003, hi = Math.max(...vs) + .003, pos = x => 100 * (x - lo) / (hi - lo);
    E.forEach(e => fila(h, e.nome, mil(e.n) + ' apostas', pct(e.pinnacle[0], 1, true) + ' / ' + pct(e.media[0], 1, true), v => {
      peca(v, 'u', '', {left: pos(0) + '%'});
      [[e.pinnacle, 'var(--s1)', 6], [e.media, 'var(--s2)', 18]].forEach(([x, cor, y]) => {
        peca(v, 'i', '', {left: pos(x[1]) + '%', width: pos(x[2]) - pos(x[1]) + '%', background: cor, top: y - 1 + 'px'});
        peca(v, 'b', '', {left: pos(x[0]) + '%', background: cor, top: y - 5 + 'px'});
      });
    }, e.nome + ': ' + pct(e.pinnacle[0], 1, true) + ' pelo fecho da Pinnacle, ' + pct(e.media[0], 1, true) + ' pelo fecho da média, ' + e.n + ' apostas'));
    eixo(h, [-.02, 0, .02, .04].filter(x => x > lo && x < hi), pos, x => pct(x, 0, true));
    const iv = x => x ? pct(x[0], 1, true) + ' (' + pct(x[1], 1, true) + ' a ' + pct(x[2], 1, true) + ')' : '—';
    linhas('t-casas', [...E, ...c.periodos.filter(p => p.nome === 'tudo')].map(e => [e.nome === 'tudo' ? 'Todas' : e.nome, mil(e.n), iv(e.pinnacle), iv(e.media), iv(e.roi), num(e.lucro, 0, true)]));
    forest($('g-livros'), c.casas.map(x => ({nome: x.nome === 'melhor odd' ? 'Melhor odd' : x.nome, n: x.n, roi: x.pinnacle[0], lo: x.pinnacle[1], hi: x.pinnacle[2]})), [-.04, -.02, 0, .02, .04, .06], null, 'apostas', .004);
    linhas('t-livros', c.casas.map(x => [x.nome, mil(x.n), iv(x.pinnacle), iv(x.media), iv(x.roi)]));
    const p1 = E[0], p2 = E.find(e => e.nome === '2024/25');
    ['A melhor odd exige conta em dezenas de casas. Numa só, há muito menos oportunidades e o lucro nos resultados não está provado em nenhuma.',
      'As odds das várias casas são da mesma tarde, não do mesmo minuto. Um preço ' + pct(.02, 0) + ' pior do que o publicado apaga o valor.',
      'Está a encolher: de ' + pct(p1.pinnacle[0], 1, true) + ' em ' + p1.nome + ' para ' + pct(p2.pinnacle[0], 1, true) + ' em ' + p2.nome + '. Em 2025/26 a Pinnacle desta fonte ficou em parte parada e a época não serve para julgar. As casas também limitam quem ganha.',
      'Nas ligas do Goal-ROI, a 1xBet paga 2 a 10 % acima do justo da Pinnacle em ' + g.map(x => mil(x.jogos) + ' de ' + mil(x.vistos)).join(' jogos às 6 h e em ') + ' às 2 h. O valor no fecho é ' + g.map(x => pct(x.pinnacle[0], 1, true)).join(' e ') + ': positivo, mas ainda pode ser zero.',
      'Falta guardar, à mesma hora, a odd da Pinnacle e a de uma segunda casa. Com isso, cerca de ' + mil(Math.ceil(c.chega / 10) * 10) + ' apostas chegam para confirmar o valor.'].forEach(x => $('casas-lim').appendChild(el('li', '', x)));
  }

  function pista(D) {
    const p = D.pista, eu = p.onde[0], g6 = p.onde.find(x => /6 h/.test(x.onde)), g2 = p.onde.find(x => /2 h/.test(x.onde));
    $('pista-sub').textContent = 'Quando as odds dão ' + num(p.limiar, 1) + ' golos ou menos ao jogo, o empate sai mais vezes do que o preço diz. Na Europa ' + pct(eu.visto) + ' contra ' + pct(eu.previsto) + ' previstos, em ' + mil(eu.n) + ' jogos e nas oito épocas. No Goal-ROI, noutras ligas, ' +
      pct(g6.visto) + ' contra ' + pct(g6.previsto) + ' às 6 h e ' + pct(g2.visto) + ' contra ' + pct(g2.previsto) + ' às 2 h.';
    const L = [...p.onde.slice(1), ...p.epocas.map(e => ({...e, onde: 'Europa ' + e.onde}))], h = $('g-pista'), vs = L.flatMap(x => [x.visto, x.previsto]);
    const lo = Math.min(...vs) - .008, hi = Math.max(...vs) + .008, pos = x => 100 * (x - lo) / (hi - lo);
    L.forEach((x, i) => {
      if (i === p.onde.length - 1) h.appendChild(el('p', 'grupo', 'Europa, época a época'));
      fila(h, x.onde, mil(x.n) + ' jogos', pct(x.visto), v => {
        const a = pos(Math.min(x.visto, x.previsto)), b = pos(Math.max(x.visto, x.previsto));
        peca(v, 'i', '', {left: a + '%', width: b - a + '%', background: 'var(--faixa)'});
        peca(v, 'b', '', {left: pos(x.previsto) + '%', background: 'var(--faixa)'});
        peca(v, 'b', '', {left: pos(x.visto) + '%'});
      }, x.onde + ': ' + pct(x.visto) + ' de empates, a odd previa ' + pct(x.previsto) + ', em ' + x.n + ' jogos');
    });
    eixo(h, [.3, .32, .34, .36].filter(t => t > lo && t < hi), pos, t => pct(t, 0));
    linhas('t-pista', [eu, ...L].map(x => [x.onde, mil(x.n), pct(x.visto), pct(x.previsto)]));
    forest($('g-pista-roi'), p.roi.map(x => ({nome: x.onde, n: x.roi[3], roi: x.roi[0], lo: x.roi[1], hi: x.roi[2]})), [-.2, -.1, 0, .1, .2]);
    ['Não passou a validação normal: contando com todos os candidatos testados, o p corrigido é ' + num(p.p_corrigido, 2) + '.',
      'Depende do limiar. Com ' + num(p.fragil.limiar, 1) + ' golos em vez de ' + num(p.limiar, 1) + ', o efeito no Goal-ROI às 2 h desce de ' + num(g2.pp, 1) + ' para ' + num(p.fragil.pp, 1) + ' pontos.',
      'Numa só casa, o lucro fica à volta de zero na Europa. No Goal-ROI é positivo, com um intervalo que inclui prejuízo.',
      'Para confirmar uma vantagem de ' + num(p.prova.efeito_pp, 0) + ' pontos são precisos cerca de ' + mil(p.prova.jogos) + ' jogos novos, perto de três meses de recolha.'].forEach(t => $('pista-lim').appendChild(el('li', '', t)));
  }
  function forest(h, L, ticks, grupo, unidade = 'jogos', folga = .03) {
    const lo = Math.min(0, ...L.map(x => x.lo)) - folga, hi = Math.max(0, ...L.map(x => x.hi)) + folga, pos = x => 100 * (x - lo) / (hi - lo);
    L.forEach((x, i) => {
      if (grupo && i === grupo[0]) h.appendChild(el('p', 'grupo', grupo[1]));
      fila(h, x.nome, mil(x.n) + ' ' + unidade, pct(x.roi, 1, true), v => {
        peca(v, 'u', '', {left: pos(0) + '%'});
        peca(v, 'i', '', {left: pos(x.lo) + '%', width: pos(x.hi) - pos(x.lo) + '%'});
        peca(v, 'b', '', {left: pos(x.roi) + '%'});
      }, x.nome + ': ' + pct(x.roi, 1, true) + ', entre ' + pct(x.lo, 1, true) + ' e ' + pct(x.hi, 1, true) + ', ' + x.n + ' ' + unidade);
    });
    eixo(h, ticks.filter(t => t > lo && t < hi), pos, t => pct(t, 0, true));
  }

  function alerta(D) {
    const g = D.alerta, casa = g.find(x => /exacta/.test(x.onde)), eu = g.find(x => x.europa);
    $('alerta-sub').textContent = 'Refiz a regra exacta em todos os jogos da recolha própria: ' + casa.n + ' jogos, ' + pct(casa.acerto, 0) + ' de acerto contra ' + pct(casa.previsto, 0) + ' previstos pela odd. O ROI é de ' + pct(casa.roi, 0, true) + ', mas pode estar entre ' + pct(casa.lo, 0, true) + ' e ' + pct(casa.hi, 0, true) +
      '. A mesma ideia em ' + mil(eu.n) + ' jogos europeus deu ' + pct(eu.roi, 0, true) + '. Na Europa a queda mede-se da odd de sexta ou terça até ao fecho, não em 24 h. O teste de 100 jogos continua a fazer sentido; subir a aposta, não.';
    const L = [...g.map(x => ({...x, nome: NOME_AL[x.onde] || x.onde})), ...eu.epocas.map(x => ({...x, nome: 'Europa ' + x.onde}))];
    forest($('g-alerta'), L, [-.4, -.2, 0, .2, .4], [g.length, 'Europa, época a época']);
    linhas('t-alerta', L.map(x => [x.nome, mil(x.n), pct(x.acerto), pct(x.previsto), pct(x.roi, 1, true), pct(x.lo, 1, true) + ' a ' + pct(x.hi, 1, true)]));
  }
  const NOME_AL = {'goal-roi, regra exacta do alerta': 'Goal-ROI, regra exacta do alerta', 'goal-roi, 2 h antes': 'Goal-ROI, 2 h antes', 'goal-roi, início': 'Goal-ROI, no início', 'Europa, fecho': 'Europa, todas as épocas'};

  function acerto(D) {
    const a = D.acerto.find(x => x.hora === 'T2' && x.odd === '1.7');
    $('acerto-sub').textContent = 'Ordenei ' + mil(a.n) + ' condições e pares pela taxa de acerto no treino, a odds médias de 1,70 ou mais, e fui ver o que os 20 melhores acertaram a seguir.';
    $('acerto-tit').textContent = 'Os 20 melhores: ' + pct(a.tr, 0) + ' no treino, ' + pct(a.dep, 0) + ' depois';
    const h = $('g-acerto');
    [['No treino', a.tr, false], ['Nos jogos seguintes', a.dep, true], ['O que a odd já previa', a.prev, false]].forEach(([t, x, forte]) => fila(h, t, '', pct(x), v => peca(v, 'div', 'bar' + (forte ? '' : ' gris'), {left: 0, width: 100 * x / .8 + '%'})));
    linhas('t-acerto', a.lista.map(x => [x.aposta, x.quando, num(x.odd, 2), pct(x.tr, 0) + ' em ' + x.n_tr, pct(x.dep, 0) + ' em ' + x.n_dep, pct(x.prev, 0)]));
    linhas('t-acerto2', D.acerto.map(x => [HORA[x.hora], x.odd.replace('.', ','), pct(x.tr), pct(x.dep), pct(x.prev), pct(x.roi_tr, 1, true), pct(x.roi_dep, 1, true)]));
    linhas('t-metodo', D.backtest.map(x => [x.hora, mil(x.n), pct(x.acerto), pct(x.previsto), pct(x.roi, 1, true), pct(x.lo, 1, true) + ' a ' + pct(x.hi, 1, true)]));
  }
  const HORA = {T6: '6 h antes', T2: '2 h antes', T0: 'no início'};

  function movimento(D) {
    const rel = D.relogio.find(r => r.min === 120), ref = -rel.mais / 2, G = D.grupos, f = G.find(g => /forte/.test(g.grupo));
    $('mov-sub').textContent = 'Quando o favorito tem mais de 1 golo de vantagem, a probabilidade de Mais golos sobe em média ' + num(f.mais.mov, 1) + ' pontos nas últimas 2 horas. A mesma coisa acontece na Europa. É o padrão mais sólido que encontrei, mas não chega para pagar a margem.';
    const lo = Math.min(-.4, ...G.map(g => g.mais.mov)) - .05, hi = ref + .35, pos = x => 100 * (x - lo) / (hi - lo), h = $('g-grupos');
    G.forEach(g => fila(h, g.grupo[0].toUpperCase() + g.grupo.slice(1), mil(g.mais.n) + ' jogos', num(g.mais.mov, 2, true), v => {
      peca(v, 'u', '', {left: pos(0) + '%'});
      peca(v, 'span', 'ref', {left: pos(ref) + '%'});
      const x = g.mais.mov;
      peca(v, 'div', 'bar' + (x < 0 ? ' neg' : ''), {left: pos(Math.min(0, x)) + '%', width: Math.max(.4, Math.abs(pos(x) - pos(0))) + '%'});
    }, g.grupo + ': ' + num(g.mais.mov, 2, true) + ' pontos em ' + g.mais.n + ' jogos'));
    eixo(h, [0, 1, 2, 3].filter(t => t < hi), pos, t => num(t, 0));
    $('ref-txt').textContent = 'o que é preciso para cobrir a margem às 2 h: ' + num(ref, 1) + ' pontos';
    linhas('t-grupos', G.map(g => [g.grupo, mil(g.mais.n), num(g.mais.mov, 2, true), num(g.mais.t, 1), num(g.ah_fav.mov, 2, true), num(g.ah_fav.t, 1)]));
    linhas('t-relogio', D.relogio.map(r => [tempo(r.min), num(r.mais_forte, 1) + ' %', num(r.mais, 1) + ' %', num(r.margem_golos, 1) + ' %']));
    const s = $('g-relogio');
    const desenha = () => curva(s, D.relogio, [{k: 'mais_forte', nome: 'favorito forte', cor: 'var(--s1)'}, {k: 'mais', nome: 'todos', cor: 'var(--s2)'}]);
    desenha();
    new ResizeObserver(desenha).observe(s);
    const xs = D.xbet.filter(x => x.hora === 'T2'), todos = xs.filter(x => x.grupo === 'todos').map(x => x.valor[0]);
    const ja = xs.filter(x => /^Pinnacle já/.test(x.grupo)).map(x => -x.valor[0]);
    $('xbet-sub').textContent = 'A odd da 1xBet às 2 h contra o preço justo da Pinnacle no início. Em média perde entre ' + num(Math.min(...todos.map(Math.abs)), 0) + ' e ' + num(Math.max(...todos.map(Math.abs)), 0) + ' % por aposta, e numa quádrupla esse custo multiplica-se quatro vezes. Mesmo quando a Pinnacle já subiu 1,5 pontos e a 1xBet ainda não seguiu, perde entre ' + num(Math.min(...ja), 0) + ' e ' + num(Math.max(...ja), 0) + ' %. Só vale a pena nos poucos jogos em que paga acima do preço justo.';
    linhas('t-xbet', xs.filter(x => x.grupo === 'todos' || /^Pinnacle já/.test(x.grupo)).map(x => [x.aposta, x.grupo, mil(x.n), num(x.valor[0], 1, true) + ' % (' + num(x.valor[1], 1, true) + ' a ' + num(x.valor[2], 1, true) + ')', num(x.pinnacle, 1, true) + ' %']));
  }
  const tempo = m => m === 0 ? 'início' : m >= 60 ? Math.floor(m / 60) + ' h' + (m % 60 ? ' ' + m % 60 : '') : m + ' min';

  function curva(host, R, S) {
    const W = host.clientWidth || 340, H = 200, e = 40, d = 14, t = 10, b = 26, ns = 'http://www.w3.org/2000/svg';
    const sv = (n, a) => { const x = document.createElementNS(ns, n); Object.entries(a).forEach(([k, v]) => x.setAttribute(k, v)); return x; };
    const ys = R.flatMap(r => S.map(s => r[s.k])), lo = Math.floor(Math.min(...ys) - .3), hi = Math.min(0, Math.ceil(Math.max(...ys) + .3)), M = Math.max(...R.map(r => r.min));
    const x = m => e + (W - e - d) * (M - m) / M, y = v => t + (H - t - b) * (hi - v) / (hi - lo);
    const g = sv('svg', {viewBox: '0 0 ' + W + ' ' + H, height: H, role: 'img', 'aria-label': 'Valor da odd de Mais golos ao longo das últimas 6 horas'});
    for (let v = lo; v <= hi; v++) { g.appendChild(sv('line', {x1: e, x2: W - d, y1: y(v), y2: y(v), class: 'gr'})); const l = sv('text', {x: e - 6, y: y(v) + 4, 'text-anchor': 'end'}); l.textContent = num(v, 0) + ' %'; g.appendChild(l); }
    [360, 240, 120, 0].filter(m => m <= M).forEach(m => { const l = sv('text', {x: x(m), y: H - 6, 'text-anchor': m === 0 ? 'end' : m === M ? 'start' : 'middle'}); l.textContent = m === 0 ? 'início' : tempo(m) + ' antes'; g.appendChild(l); });
    S.forEach(s => {
      g.appendChild(sv('path', {d: R.map((r, i) => (i ? 'L' : 'M') + x(r.min).toFixed(1) + ' ' + y(r[s.k]).toFixed(1)).join(''), style: 'stroke:' + s.cor}));
      const u = R[R.length - 1];
      g.appendChild(sv('circle', {cx: x(u.min), cy: y(u[s.k]), r: 4.5, style: 'fill:' + s.cor + ';stroke:var(--card);stroke-width:2'}));
    });
    const mira = sv('line', {y1: t, y2: H - b, class: 'mira', visibility: 'hidden'});
    g.appendChild(mira);
    const dica = el('div', 'dica');
    dica.hidden = true;
    const mostra = ev => {
      const q = host.getBoundingClientRect(), m = M - M * (ev.clientX - q.left - e) / (W - e - d), r = R.reduce((a, c) => Math.abs(c.min - m) < Math.abs(a.min - m) ? c : a), px = x(r.min);
      mira.setAttribute('x1', px); mira.setAttribute('x2', px); mira.setAttribute('visibility', 'visible');
      dica.replaceChildren(el('div', '', r.min ? tempo(r.min) + ' antes' : 'início'), ...S.map(s => { const l = el('div'), i = el('i'); i.style.background = s.cor; l.append(i, el('b', '', num(r[s.k], 1) + ' %'), ' ' + s.nome); return l; }));
      dica.hidden = false;
      dica.style.left = Math.max(0, Math.min(W - 180, px - 80)) + 'px';
      dica.style.top = '0px';
    };
    g.addEventListener('pointermove', mostra);
    g.addEventListener('pointerdown', mostra);
    g.addEventListener('pointerleave', () => { dica.hidden = true; mira.setAttribute('visibility', 'hidden'); });
    host.replaceChildren(g, dica);
  }

  function padroes(D) {
    const P = D.padroes;
    $('pad-sub').textContent = 'Dizem para onde a odd vai, não quem ganha. Passaram a validação, o teste e todos os ataques, mas repetem-se uns aos outros: resumem-se a dois ou três factos. O valor à odd da hora é negativo em todos, por isso nenhum dá lucro.';
    let n = 6;
    const desenha = () => {
      $('pads').replaceChildren(...P.slice(0, n).map(p => {
        const c = el('div', 'pad'), t = el('div', 'topo'), s = el('div', 'nums');
        t.append(el('b', 'ap', p.aposta[0].toUpperCase() + p.aposta.slice(1)), el('span', 'classe', CLASSE[p.classe]));
        [['Odd encurta', num(p.mov, 2, true) + ' pp'], ['Valor à odd da hora', num(p.valor, 1, true) + ' %'], ['Acerto / previsto', p.acerto == null ? '—' : pct(p.acerto, 0) + ' / ' + pct(p.previsto, 0)]].forEach(([a, b]) => { const q = el('span', '', a); q.appendChild(el('b', '', b)); s.appendChild(q); });
        c.append(t, el('p', '', p.quando + '.'), el('p', '', (p.estudo === 'M-EU' ? 'Europa' : 'Goal-ROI') + ', ' + mil(p.n) + ' jogos depois do treino.'), s);
        return c;
      }));
      $('mais').hidden = n >= P.length;
    };
    $('mais').addEventListener('click', () => { n += 12; desenha(); });
    desenha();
  }

  function resto(D) {
    linhas('t-hip', D.hipoteses.map(h => [h.id, h.texto, h.melhor || '—', mil(h.n), pct(h.acerto), pct(h.previsto), h.p_corr == null ? (h.p == null ? '—' : 'p ' + num(h.p, 3)) : num(h.p_corr, 2), h.estado]));
    const cego = Math.max(0, ...D.poder.filter(p => p.estudo === 'R-T2' && p.encontrado === 0).map(p => p.efeito_pp));
    ['Só há odds antes do jogo. Não há séries ao vivo nem de ambas marcam, por isso esses mercados ficaram por estudar.',
      'O Goal-ROI tem um mês e meio de jogos, e com eles a pesquisa vê mal: nas simulações, uma vantagem verdadeira de ' + num(cego, 0) + ' pontos num tipo de jogo nunca foi encontrada. Não encontrar não prova que não exista.',
      'A «abertura» é a odd de 24 h antes ou a primeira vista depois disso. A abertura verdadeira não é recolhida.',
      'Os jogos do teste já tinham sido vistos num ensaio. Os padrões do movimento têm de ser confirmados em jogos novos, a partir de 29/12.',
      'Os resultados de taça ficaram de fora: a liquidação não aceita jogos com prolongamento, e isso esconde empates.'].forEach(t => $('lim').appendChild(el('li', '', t)));
    const base = 'https://github.com/nunovinhas-creator/goal-roi/blob/main/research/blackbox/';
    [['TOP_DISCOVERIES.md', 'Descobertas'], ['VALIDATION_REPORT.md', 'Validação'], ['BACKTEST_REPORT.md', 'Backtest'], ['DATA_AUDIT.md', 'Auditoria dos dados'], ['RESEARCH_ARCHITECTURE.md', 'Arquitectura'], ['HYPOTHESIS_REGISTRY.csv', 'Registo das hipóteses']].forEach(([f, t], i) => {
      const a = el('a', '', t);
      a.href = base + f;
      if (i) $('docs').append(' · ');
      $('docs').append(a);
    });
  }

  function separadores() {
    const L = [...document.querySelectorAll('#tabs a')], S = L.map(a => document.querySelector(a.getAttribute('href')));
    const marca = () => { let i = 0; S.forEach((s, k) => { if (s.getBoundingClientRect().top < 140) i = k; }); L.forEach((a, k) => a.classList.toggle('on', k === i)); };
    let espera = false;
    addEventListener('scroll', () => { if (!espera) { espera = true; requestAnimationFrame(() => { espera = false; marca(); }); } }, {passive: true});
  }

  if (window.Fontes) window.Fontes.preencher(document);
  separadores();
  fetch('blackbox-dados.json', {cache: 'no-store'}).then(r => { if (!r.ok) throw new Error(r.status); return r.json(); }).then(D => {
    $('status').textContent = 'Corrida de ' + new Date(D.gerado).toLocaleString('pt-PT', {timeZone: 'Europe/Lisbon', day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit'}) + '. É uma fotografia: não se actualiza sozinha.';
    resumo(D); casas(D); pista(D); alerta(D); acerto(D); movimento(D); padroes(D); resto(D);
  }).catch(e => { $('status').textContent = 'Não consegui ler os dados: ' + e.message; });
})();
