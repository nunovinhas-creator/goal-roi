/* Visão do Olimpo: contas, sem página nem rede (testes em tests/test_olimpo.py).
   Recebe os ficheiros que o site já publica e devolve jogos, robôs e acontecimentos com hora. Nada é inventado:
   cada acontecimento vem de um registo com hora (queda, fotografia, decisão, aviso, resultado, execução ou PR). */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.Olimpo = factory();
})(typeof self !== 'undefined' ? self : this, function () {
  'use strict';
  const MIN = 60000,
    H = 60 * MIN,
    DURACAO = 115 * MIN; // um jogo conta como «em curso» 1 h 55 min

  // Nome na Pinnacle: [nome em português, longitude]. A longitude dá a ordem à volta do mapa.
  const PAISES = {
    'AFC': ['Ásia (AFC)', 100], 'ASEAN': ['ASEAN', 107], 'Albania': ['Albânia', 20], 'Algeria': ['Argélia', 3], 'Andorra': ['Andorra', 1.6], 'Angola': ['Angola', 17.9],
    'Antigua and Barbuda': ['Antígua e Barbuda', -61.8], 'Argentina': ['Argentina', -64], 'Armenia': ['Arménia', 45], 'Aruba': ['Aruba', -70], 'Australia': ['Austrália', 134],
    'Austria': ['Áustria', 14.5], 'Azerbaijan': ['Azerbaijão', 48], 'Bahrain': ['Barém', 50.5], 'Bangladesh': ['Bangladesh', 90], 'Barbados': ['Barbados', -59.5], 'Belarus': ['Bielorrússia', 28],
    'Belgium': ['Bélgica', 4], 'Benin': ['Benim', 2.3], 'Bermuda': ['Bermudas', -64.7], 'Bhutan': ['Butão', 90.4], 'Bolivia': ['Bolívia', -64.5], 'Bosnia and Herzegovina': ['Bósnia', 17.7],
    'Botswana': ['Botsuana', 24], 'Brazil': ['Brasil', -51], 'Brunei': ['Brunei', 114.7], 'Bulgaria': ['Bulgária', 25.4], 'Burkina Faso': ['Burkina Faso', -1.6], 'CAF': ['África (CAF)', 20.5],
    'CONCACAF': ['América do Norte (CONCACAF)', -90], 'CONMEBOL': ['América do Sul (CONMEBOL)', -60], 'Cambodia': ['Camboja', 105], 'Cameroon': ['Camarões', 12.5], 'Canada': ['Canadá', -96],
    'Chile': ['Chile', -71], 'China': ['China', 104], 'Chinese Taipei': ['Taiwan', 121], 'Club Friendlies': ['Amigáveis', -30], 'Colombia': ['Colômbia', -74], 'Costa Rica': ['Costa Rica', -84],
    'Croatia': ['Croácia', 16], 'Cuba': ['Cuba', -79], 'Curacao': ['Curaçau', -69], 'Cyprus': ['Chipre', 33], 'Czech Republic': ['Chéquia', 15.4], 'DR Congo': ['RD Congo', 23], 'Denmark': ['Dinamarca', 9.4],
    'Dominican Republic': ['República Dominicana', -70.2], 'Ecuador': ['Equador', -78], 'Egypt': ['Egito', 30], 'El Salvador': ['El Salvador', -89], 'England': ['Inglaterra', -1], 'Estonia': ['Estónia', 25.8],
    'Eswatini': ['Essuatíni', 31.4], 'Ethiopia': ['Etiópia', 40], 'FIFA': ['FIFA', 8.6], 'Faroe Islands': ['Ilhas Faroé', -7], 'Fiji': ['Fiji', 178], 'Finland': ['Finlândia', 26], 'France': ['França', 2],
    'Friendly': ['Amigáveis', -30], 'Gabon': ['Gabão', 11.6], 'Gambia': ['Gâmbia', -15.4], 'Georgia': ['Geórgia', 43.5], 'Germany': ['Alemanha', 10], 'Ghana': ['Gana', -1.2], 'Gibraltar': ['Gibraltar', -5.3],
    'Greece': ['Grécia', 22], 'Guatemala': ['Guatemala', -90.2], 'Guinea': ['Guiné', -10.9], 'Gulf Club Champions League': ['Golfo', 49], 'Haiti': ['Haiti', -72.4], 'Honduras': ['Honduras', -86.2],
    'Hong Kong': ['Hong Kong', 114], 'Hungary': ['Hungria', 19], 'Iceland': ['Islândia', -19], 'India': ['Índia', 78], 'Indonesia': ['Indonésia', 113], 'International': ['Internacional', 0], 'Iran': ['Irão', 53],
    'Iraq': ['Iraque', 44], 'Ireland': ['Irlanda', -8.2], 'Israel': ['Israel', 35], 'Italy': ['Itália', 12], 'Ivory Coast': ['Costa do Marfim', -5.5], 'Jamaica': ['Jamaica', -77], 'Japan': ['Japão', 138],
    'Jordan': ['Jordânia', 36], 'Kazakhstan': ['Cazaquistão', 67], 'Kenya': ['Quénia', 38], 'Korea Republic': ['Coreia do Sul', 128], 'Kosovo': ['Kosovo', 21], 'Kuwait': ['Kuwait', 47.8], 'Laos': ['Laos', 103],
    'Latvia': ['Letónia', 24.9], 'Lebanon': ['Líbano', 35.9], 'Lesotho': ['Lesoto', 28.2], 'Liberia': ['Libéria', -9.5], 'Libya': ['Líbia', 17], 'Lithuania': ['Lituânia', 23.9], 'Luxembourg': ['Luxemburgo', 6.1],
    'Macau': ['Macau', 113.5], 'Madagascar': ['Madagáscar', 46.7], 'Malawi': ['Maláui', 34], 'Malaysia': ['Malásia', 102], 'Maldives': ['Maldivas', 73], 'Mali': ['Mali', -4], 'Malta': ['Malta', 14],
    'Mauritania': ['Mauritânia', -10], 'Mauritius': ['Maurícia', 57.5], 'Mexico': ['México', -102], 'Moldova': ['Moldávia', 28.9], 'Mongolia': ['Mongólia', 103.8], 'Montenegro': ['Montenegro', 19.3],
    'Morocco': ['Marrocos', -6], 'Mozambique': ['Moçambique', 35.6], 'Myanmar': ['Myanmar', 96], 'Namibia': ['Namíbia', 17.2], 'Nepal': ['Nepal', 84], 'Netherlands': ['Países Baixos', 5], 'New Zealand': ['Nova Zelândia', 172],
    'Nicaragua': ['Nicarágua', -85], 'Nigeria': ['Nigéria', 8], 'North Macedonia': ['Macedónia do Norte', 21.7], 'Northern Ireland': ['Irlanda do Norte', -6.5], 'Norway': ['Noruega', 8.5], 'Oman': ['Omã', 57],
    'Pakistan': ['Paquistão', 69], 'Palestine': ['Palestina', 35.2], 'Panama': ['Panamá', -80], 'Paraguay': ['Paraguai', -58], 'Peru': ['Peru', -75], 'Philippines': ['Filipinas', 122], 'Poland': ['Polónia', 19.4],
    'Portugal': ['Portugal', -8], 'Puerto Rico': ['Porto Rico', -66.5], 'Qatar': ['Catar', 51], 'Qatar/UAE': ['Catar e Emirados', 52], 'Romania': ['Roménia', 25], 'Russia': ['Rússia', 60], 'Rwanda': ['Ruanda', 29.9],
    'San Marino': ['San Marino', 12.4], 'Saudi Arabia': ['Arábia Saudita', 45.1], 'Scotland': ['Escócia', -4.2], 'Senegal': ['Senegal', -14], 'Serbia': ['Sérvia', 20.9], 'Sierra Leone': ['Serra Leoa', -12],
    'Singapore': ['Singapura', 103.8], 'Slovakia': ['Eslováquia', 19.6], 'Slovenia': ['Eslovénia', 14.9], 'Soccer': ['Internacional', 0], 'South Africa': ['África do Sul', 25], 'South Korea': ['Coreia do Sul', 128],
    'Spain': ['Espanha', -3.9], 'Sri Lanka': ['Sri Lanka', 80.7], 'Sudan': ['Sudão', 30.2], 'Suriname': ['Suriname', -56], 'Sweden': ['Suécia', 15], 'Switzerland': ['Suíça', 8.2], 'Syria': ['Síria', 38.5],
    'Taiwan': ['Taiwan', 121], 'Tanzania': ['Tanzânia', 34.9], 'Thailand': ['Tailândia', 101], 'Togo': ['Togo', 1], 'Trinidad and Tobago': ['Trindade e Tobago', -61], 'Tunisia': ['Tunísia', 9.5], 'Turkey': ['Turquia', 34.8],
    'UAE': ['Emirados', 54], 'UEFA': ['Europa (UEFA)', 9], 'USA': ['Estados Unidos', -98], 'Uganda': ['Uganda', 32], 'Ukraine': ['Ucrânia', 31], 'Uruguay': ['Uruguai', -55.9], 'Uzbekistan': ['Usbequistão', 64],
    'Venezuela': ['Venezuela', -66], 'Vietnam': ['Vietname', 106], 'Wales': ['País de Gales', -3.6], 'Yemen': ['Iémen', 47.5], 'Zambia': ['Zâmbia', 28.1], 'Zanzibar': ['Zanzibar', 39.3], 'Zimbabwe': ['Zimbabué', 29.8]
  };
  const GRAFIAS = {Uae: 'UAE', 'Antigua And Barbuda': 'Antigua and Barbuda'};

  // A máquina: quem dá os dados, quem os trabalha e quem decide. «wf» é o ficheiro do workflow no GitHub.
  const MAQUINA = [
    {id: 'olimpo', tipo: 'centro', nome: 'Olimpo'},
    {id: 'pensador', tipo: 'cerebro', nome: 'Pensador', ang: 20},
    {id: 'cerebro', tipo: 'cerebro', nome: 'Cérebro de acerto', ang: 92},
    {id: 'lab', tipo: 'cerebro', nome: 'Cross-Market Lab', ang: 164, wf: 'cross-market-lab.yml', ciclo: 29, trabalho: 2},
    {id: 'overs', tipo: 'cerebro', nome: 'Overs altos', ang: 236},
    {id: 'quedas', tipo: 'cerebro', nome: 'Quedas múltiplas', ang: 308},
    {id: 'recolha', tipo: 'robo', nome: 'Recolha ao vivo', ang: 55, wf: 'pinnapi-live.yml', ciclo: 20.5, trabalho: 2.5},
    {id: 'liquidacao', tipo: 'robo', nome: 'Liquidação', ang: 145, wf: 'pinnacle-drops.yml'},
    {id: 'historico', tipo: 'robo', nome: 'Recolha OddsPapi', ang: 200, wf: 'oddspapi-recolha.yml'},
    {id: 'testes', tipo: 'robo', nome: 'Testes', ang: 285, wf: 'tests.yml'},
    {id: 'site', tipo: 'robo', nome: 'Publicação do site', ang: 330, wf: 'pages-build-deployment'},
    {id: 'pinnacle', tipo: 'fonte', nome: 'Pinnacle', ang: 62},
    {id: 'bsd', tipo: 'fonte', nome: 'BSD', ang: 112},
    {id: 'sportscore', tipo: 'fonte', nome: 'SportScore', ang: 136},
    {id: 'espn', tipo: 'fonte', nome: 'ESPN', ang: 160},
    {id: 'highlightly', tipo: 'fonte', nome: 'Highlightly', ang: 184},
    {id: 'oddspapi', tipo: 'fonte', nome: 'OddsPapi', ang: 214},
    {id: 'telegram', tipo: 'fonte', nome: 'Telegram', ang: 250},
    {id: 'codigo', tipo: 'fonte', nome: 'Código (GitHub)', ang: 305}
  ];
  const CIRCUITO = [
    ['pinnacle', 'recolha'],
    ['oddspapi', 'historico'],
    ['historico', 'liquidacao'],
    ['bsd', 'liquidacao'],
    ['espn', 'liquidacao'],
    ['sportscore', 'liquidacao'],
    ['highlightly', 'liquidacao'],
    ['recolha', 'pensador'],
    ['recolha', 'cerebro'],
    ['recolha', 'lab'],
    ['recolha', 'overs'],
    ['recolha', 'quedas'],
    ['liquidacao', 'cerebro'],
    ['liquidacao', 'pensador'],
    ['pensador', 'olimpo'],
    ['cerebro', 'olimpo'],
    ['lab', 'olimpo'],
    ['overs', 'olimpo'],
    ['quedas', 'olimpo'],
    ['pensador', 'telegram'],
    ['codigo', 'testes'],
    ['codigo', 'site'],
    ['testes', 'olimpo'],
    ['site', 'olimpo']
  ];
  const FONTES = {bsd: 'BSD', espn: 'ESPN', sportscore: 'SportScore', highlightly: 'Highlightly', oddspapi: 'OddsPapi'};
  // Filtros da página: cada acontecimento pertence a um
  const GRUPOS = {
    golos: 'Golos',
    resultado: 'Vencedor e handicap',
    decisao: 'Decisões',
    alerta: 'Alertas',
    jogo: 'Inícios e resultados',
    robo: 'Robôs e código'
  };

  // ---------------------------------------------------------------- texto
  const ms = s => {
    const t = Date.parse(s);
    return isNaN(t) ? null : t;
  };
  const num = (x, c) =>
    x == null || !isFinite(x) ? '—' : (x < 0 && Number(Math.abs(x).toFixed(c)) !== 0 ? '−' : '') + Math.abs(x).toFixed(c).replace('.', ',');
  const mais = (x, c) => (x > 0 && Number(x.toFixed(c)) !== 0 ? '+' : '') + num(x, c);
  const lin = x => {
    const n = Number(x);
    return (n < 0 ? '−' : '') + String(Math.abs(n)).replace('.', ',');
  };
  const comSinal = x => (Number(x) > 0 ? '+' : '') + lin(x);
  const plural = (n, um, muitos) => n + ' ' + (n === 1 ? um : muitos);
  // O nome do bot não aparece na página pública (decisão de 12/11/2026)
  const limpo = s =>
    String(s == null ? '' : s)
      .replace(/@?scan[\s_-]*goal(_bot)?/gi, 'bot')
      .replace(/[ \t\r\n]+/g, ' ')
      .trim();
  const horaDe = t => new Date(t).toLocaleTimeString('pt-PT', {timeZone: 'Europe/Lisbon', hour: '2-digit', minute: '2-digit'});
  const diaHora = t =>
    new Date(t)
      .toLocaleString('pt-PT', {timeZone: 'Europe/Lisbon', day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit'})
      .replace(', ', ' às ');
  function tempo(dt) {
    // «35 min», «2 h 10 min», «1 dia 3 h»
    const m = Math.round(Math.abs(dt) / MIN),
      h = Math.floor(m / 60);
    if (m < 60) return m + ' min';
    if (h < 24) return h + ' h' + (m % 60 ? ' ' + (m % 60) + ' min' : '');
    return plural(Math.floor(h / 24), 'dia', 'dias') + (h % 24 ? ' ' + (h % 24) + ' h' : '');
  }

  // ---------------------------------------------------------------- mercados
  // chave do site: ml|home, ah|-0.5|away (a linha é sempre a da casa), tot|2.5|over, tt|away|1.5|under
  function mercado(k) {
    const p = String(k).split('|');
    if (p[0] === 'ml') return {home: 'Vitória da casa', draw: 'Empate', away: 'Vitória de fora'}[p[1]] || 'Vitória da casa';
    if (p[0] === 'ah') return p[2] === 'away' ? 'Handicap fora ' + comSinal(-Number(p[1])) : 'Handicap casa ' + comSinal(p[1]);
    if (p[0] === 'tot') return (p[2] === 'under' ? 'Menos de ' : 'Mais de ') + lin(p[1]);
    if (p[0] === 'tt') return (p[1] === 'home' ? 'Casa ' : 'Fora ') + (p[3] === 'under' ? 'menos de ' : 'mais de ') + lin(p[2]);
    if (p[0] === 'btts') return p[1] === 'no' ? 'Não marcam as duas' : 'Marcam as duas';
    if (p[0] === 'dc') return {'1x': '1X', x2: 'X2', 12: '12'}[p[1]] || 'Dupla hipótese';
    return limpo(k);
  }
  const grupoDe = k => (/^(tot|tt)/.test(String(k)) ? 'golos' : 'resultado');
  // linha da leitura de quedas da pinnapi (aqui o handicap é o do próprio lado)
  function chaveApi(r) {
    if (r.category === 'cantos' || /corners|bookings/i.test(String(r.home) + r.league)) return null;
    if (r.market === 'moneyline') return 'ml|' + r.designation;
    if (r.market === 'spread' && r.points != null) return 'ah|' + (r.designation === 'away' ? -r.points : r.points) + '|' + r.designation;
    if (r.market === 'total') return 'tot|' + r.points + '|' + r.designation;
    if (r.market === 'team_total') return 'tt|' + r.side + '|' + r.points + '|' + r.designation;
    return null;
  }

  // ---------------------------------------------------------------- jogos
  function pais(liga) {
    const bruto = String(liga || '')
        .split(' - ')[0]
        .trim(),
      chave = GRAFIAS[bruto] || bruto,
      d = PAISES[chave];
    let h = 0;
    for (let i = 0; i < chave.length; i++) h = (h * 31 + chave.charCodeAt(i)) >>> 0;
    return {chave: d ? d[0] : chave || 'Outros', nome: d ? d[0] : limpo(chave) || 'Outros', lon: d ? d[1] : (h % 360) - 180};
  }
  const prova = liga =>
    limpo(
      String(liga || '')
        .split(' - ')
        .slice(1)
        .join(' - ')
    );
  function jogos(vivo, lab) {
    const J = new Map(),
      cantos = x => /\((corners|bookings)\)/i.test(String(x.home || x.casa));
    const junta = (id, o) => {
      id = String(id);
      let j = J.get(id);
      if (!j) {
        const p = pais(o.liga);
        j = {
          id: id,
          casa: limpo(o.casa),
          fora: limpo(o.fora),
          liga: prova(o.liga),
          pais: p.chave,
          paisNome: p.nome,
          lon: p.lon,
          ko: ms(o.ko),
          ft: null,
          fonte: null,
          liq: null,
          picks: []
        };
        if (j.ko == null) return null;
        J.set(id, j);
      }
      return j;
    };
    ((lab || {}).jogos || []).forEach(x => {
      const j = junta(x.id, {casa: x.casa, fora: x.fora, liga: x.liga, ko: x.inicio});
      if (j) Object.assign(j, {fam: x.fam, golos: x.golos && x.golos.total, over: x.over, eco: x.eco, lab: true});
    });
    const V = vivo || {};
    (V.upcoming || []).concat(V.live || []).forEach(x => {
      if (cantos(x)) return;
      const j = junta(x.event_id, {casa: x.home, fora: x.away, liga: x.league, ko: x.kickoff});
      if (!j) return;
      if (x.ml) j.ml = x.ml;
      if (x.total) j.total = x.total;
      if (x.moves) j.movs = x.moves;
    });
    (V.finished || []).forEach(x => {
      if (cantos(x)) return;
      const j = junta(x.event_id, {casa: x.home, fora: x.away, liga: x.league, ko: x.kickoff});
      if (!j) return;
      if (x.ft) j.ft = x.ft;
      j.api = x.api;
      if (!j.movs) j.movs = x.moves;
    });
    (V.games || []).forEach(x => {
      const j = J.get(String(x.fixtureId).split('-').pop());
      if (!j) return;
      if (x.ft) {
        j.ft = x.ft;
        j.fonte = x.ft_source || null;
        j.liq = ms(x.settled_at);
      }
    });
    J.forEach(j => {
      if (j.ft && !j.liq) j.liq = j.ko + 3 * H;
    }); // resultado conhecido sem hora: conta 3 h depois do início
    return J;
  }
  function fase(j, t) {
    if (t < j.ko) return 'por começar';
    if (t < j.ko + DURACAO) return 'em curso';
    return j.ft && t >= j.liq ? 'com resultado' : 'à espera de resultado';
  }
  // Distância ao centro conforme o tempo que falta: 1 = 24 h ou mais, 0 = a começar
  const distancia = horas => Math.pow(Math.min(Math.max(horas, 0), 26) / 26, 0.6);

  // ---------------------------------------------------------------- acontecimentos
  // {t, g: grupo, de, para, jogo, forca 0..1, txt, det}
  function acontecimentos(vivo, lab, J, gh, desde, ate) {
    const E = [],
      V = vivo || {},
      dentro = t => t != null && t >= desde && t <= ate;
    const por = e => {
      if (dentro(e.t)) {
        e.txt = limpo(e.txt);
        e.det = limpo(e.det);
        E.push(e);
      }
    };

    // 1. Quedas com a hora exacta em que a Pinnacle mexeu. Por jogo, grupo e minuto fica a maior; as outras contam-se.
    const api = V.drops_api || {},
      linhas = new Map(),
      cobertos = new Set(),
      ateApi = (ms(api.at) || 0) + 25 * MIN;
    let deApi = Infinity;
    const queda = (id, r, recente) => {
      const k = chaveApi(r);
      if (!k || !J.has(String(id)) || !(r.drop_pct > 0)) return;
      const g = grupoDe(k),
        c = id + '|' + g + '|' + Math.round(r.ts / MIN),
        a = linhas.get(c);
      if (recente) {
        deApi = Math.min(deApi, r.ts);
        cobertos.add(id + '|' + g);
      }
      if (!a) linhas.set(c, {id: String(id), g: g, t: r.ts, k: k, r: r, n: 1});
      else {
        if (r.drop_pct > a.r.drop_pct) {
          a.r = r;
          a.k = k;
          a.t = r.ts;
        }
        a.n++;
      }
    };
    (api.rows || []).forEach(r => {
      if (!r.is_live) queda(r.event_id, r, true);
    });
    J.forEach(j =>
      (j.api || []).forEach(r => {
        if (!r.is_live) queda(j.id, r, false);
      })
    );
    linhas.forEach(a =>
      por({
        t: a.t,
        g: a.g,
        de: 'pinnacle',
        jogo: a.id,
        forca: Math.min(1, a.r.drop_pct / 15),
        curto: '−' + num(a.r.drop_pct, 0) + '\u00a0%',
        txt: mercado(a.k) + ': odd de ' + num(a.r.from, 2) + ' para ' + num(a.r.to, 2),
        det: a.n > 1 ? 'e mais ' + plural(a.n - 1, 'linha', 'linhas') + ' no mesmo minuto' : ''
      })
    );

    // 2. Movimentos entre fotografias (séries do Cross-Market Lab): 1 ponto percentual ou mais
    const fotos = new Map();
    J.forEach(j => {
      if (!j.fam) return;
      const melhor = new Map();
      Object.keys(j.fam).forEach(f => {
        const s = j.fam[f].s || [],
          g = grupoDe(j.fam[f].m);
        s.forEach((b, i) => {
          const t = b[0] * MIN;
          fotos.set(t, (fotos.get(t) || 0) + 1);
          if (!i) return;
          const d = (b[1] - s[i - 1][1]) / 10;
          if (Math.abs(d) < 1 || (t >= deApi && t <= ateApi && cobertos.has(j.id + '|' + g))) return;
          const c = t + '|' + g,
            a = melhor.get(c);
          if (!a || Math.abs(d) > Math.abs(a.d)) melhor.set(c, {t: t, g: g, d: d, m: j.fam[f].m});
        });
      });
      melhor.forEach(a =>
        por({
          t: a.t,
          g: a.g,
          de: 'pinnacle',
          jogo: j.id,
          forca: Math.min(1, Math.abs(a.d) / 6),
          curto: mais(a.d, 1) + '\u00a0pp',
          txt: mercado(a.m) + ': prob. ' + mais(a.d, 1) + '\u00a0pp',
          det: ''
        })
      );
    });
    fotos.forEach((n, t) => {
      if (n >= 3)
        por({
          t: t,
          g: 'robo',
          foto: true,
          de: 'pinnacle',
          para: 'recolha',
          forca: 0.5,
          txt: 'Nova fotografia das odds',
          det: plural(n, 'mercado mexeu', 'mercados mexeram')
        });
    });

    // 3. Vida dos jogos
    J.forEach(j => {
      por({t: j.ko, g: 'jogo', inicio: true, jogo: j.id, forca: 0.6, txt: 'Começou', det: ''});
      if (j.ft && j.liq)
        por({
          t: j.liq,
          g: 'jogo',
          final: true,
          de: j.fonte in FONTES ? j.fonte : 'liquidacao',
          jogo: j.id,
          forca: 0.7,
          curto: j.ft[0] + '–' + j.ft[1],
          txt: 'Resultado ' + j.ft[0] + '–' + j.ft[1],
          det: j.fonte in FONTES ? 'por ' + FONTES[j.fonte] : ''
        });
    });

    // 4. Quem decide
    const pick = (de, p, det) => {
      const id = String(p.event_id || p.eid),
        t = ms(p.decided_at || p.at),
        j = J.get(id);
      if (!j || t == null) return;
      const k = p.key || 'tot|' + p.line + '|' + p.side;
      j.picks.push({de: de, t: t, txt: mercado(k), odd: p.odds, nivel: p.level || ''});
      por({
        t: t,
        g: 'decisao',
        de: de,
        jogo: id,
        forca: p.level === 'aposta' || p.level === 'confirmado' ? 0.9 : 0.45,
        txt: mercado(k) + (p.odds ? ' a ' + num(p.odds, 2) : ''),
        det: det
      });
    };
    ((V.thinker || {}).picks || []).forEach(p => pick('pensador', p, p.level === 'aposta' ? 'nível aposta' : 'só indício'));
    const hit = (V.brain || {}).hit || {};
    (hit.picks || []).forEach(p => pick('cerebro', p, p.level || ''));
    const novos = new Map();
    (hit.registry || []).forEach(r => {
      const t = ms(r.registered_at);
      if (t != null) novos.set(t, (novos.get(t) || 0) + 1);
    });
    novos.forEach((n, t) =>
      por({t: t, g: 'decisao', de: 'cerebro', para: 'olimpo', forca: 0.5, txt: plural(n, 'padrão novo em teste', 'padrões novos em teste'), det: ''})
    );
    ((V.quedas_multiplas || {}).rows || []).forEach(r => {
      const j = J.get(String(r.eid)),
        t = ms(r.at);
      if (!j || t == null) return;
      const s = {over: 'para mais golos', under: 'para menos golos', home: 'para a casa', away: 'para fora'}[r.group] || '';
      j.picks.push({de: 'quedas', t: t, txt: 'Quedas ' + s, odd: null, nivel: 'registo'});
      por({
        t: t,
        g: 'decisao',
        de: 'quedas',
        jogo: j.id,
        forca: Math.min(1, (r.max_drop || 10) / 25),
        txt: plural(r.n || 2, 'mercado', 'mercados') + ' a cair ' + s,
        det: 'a maior queda foi de ' + num(r.max_drop, 0) + ' %'
      });
    });
    ((V.overs_altos || {}).rows || []).forEach(r => {
      const j = J.get(String(r.eid)),
        t = ms(r.at);
      if (!j || t == null) return;
      const env = r.telegram !== false; // desde 28/12/2026 só regista
      j.picks.push({de: 'overs', t: t, txt: (env ? 'Alerta ' : '') + 'Overs altos', odd: r.odd, nivel: env ? 'alerta' : 'registo'});
      por({
        t: t,
        g: env ? 'alerta' : 'decisao',
        de: 'overs',
        depois: env ? 'telegram' : undefined,
        jogo: j.id,
        forca: env ? 1 : 0.6,
        txt: (env ? 'Alerta ' : '') + 'Overs altos',
        det: plural((r.lines || []).length, 'linha', 'linhas') + ' Over a cair' + (r.odd ? ', Mais de 2,5 a ' + num(r.odd, 2) : '')
      });
    });

    // O alerta em vigor: padrão em foco do Pensador (28/12/2026)
    const F = V.padrao_foco || {};
    (F.open || []).concat(F.past || []).forEach(r => {
      const j = J.get(String(r.eid)),
        t = ms(r.at);
      if (!j || t == null || r.status !== 'entregue') return;
      j.picks.push({de: 'pensador', t: t, txt: 'Alerta Under 2,5 a cair', odd: r.odd, nivel: 'alerta'});
      por({
        t: t,
        g: 'alerta',
        de: 'pensador',
        depois: 'telegram',
        jogo: j.id,
        forca: 1,
        txt: 'Alerta Under 2,5 a cair',
        det: 'Under 2,5 caiu ' + num(r.drop, 1) + ' %, Mais de 2,5 a ' + num(r.odd, 2)
      });
    });

    // 5. Avarias das fontes: as do mesmo minuto contam-se numa só linha
    const avarias = new Map();
    (V.errors || []).forEach(e => {
      const x = String(e.error || ''),
        t = ms(e.at),
        limite = /429/.test(x),
        f = Object.keys(FONTES).find(k => x.toLowerCase().includes(k)) || (/pinn/i.test(x) ? 'pinnacle' : 'recolha'),
        c = f + '|' + limite + '|' + Math.round(t / MIN),
        a = avarias.get(c);
      if (a) a.n++;
      else avarias.set(c, {t: t, f: f, limite: limite, n: 1});
    });
    avarias.forEach(a =>
      por({
        t: a.t,
        g: 'robo',
        erro: true,
        n: a.n,
        de: a.f,
        forca: 0.6,
        txt: a.limite ? 'Limite de pedidos atingido' : a.n > 1 ? a.n + ' pedidos falhados' : 'Pedido falhado',
        det: ''
      })
    );

    // 6. GitHub: execuções e código
    ((gh || {}).runs || []).forEach(r => {
      const m = MAQUINA.find(x => x.wf && String(r.wf).endsWith(x.wf));
      if (!m) return;
      const mau = r.resultado && !/^(success|skipped|neutral|cancelled)$/.test(r.resultado);
      if (!m.ciclo) por({t: r.ini, g: 'robo', de: m.id, para: 'olimpo', forca: 0.5, txt: 'Começou a trabalhar', det: ''});
      if (mau) por({t: r.fim, g: 'robo', erro: true, n: 1, de: m.id, forca: 0.9, txt: 'Falhou', det: ''});
    });
    ((gh || {}).prs || []).forEach(p =>
      por({t: p.t, g: 'robo', de: 'codigo', para: 'olimpo', forca: 0.8, txt: 'PR #' + p.n + (p.integrada ? ' integrada' : ' aberta'), det: p.titulo})
    );

    return E.sort((a, b) => a.t - b.t);
  }

  // Jogos que começam ao mesmo minuto contam-se numa só linha
  function agrupa(l, J) {
    const m = new Map(),
      r = [];
    l.forEach(e => {
      if (!e.inicio) {
        r.push(e);
        return;
      }
      const k = Math.round(e.t / MIN);
      if (m.has(k)) m.get(k).push(e);
      else {
        const v = [e];
        m.set(k, v);
        r.push(v);
      }
    });
    return r.map(e => {
      if (!Array.isArray(e)) return e;
      if (e.length === 1) return e[0];
      const p = {};
      e.forEach(x => {
        const n = J.get(x.jogo).paisNome;
        p[n] = (p[n] || 0) + 1;
      });
      const c = Object.keys(p).sort((a, b) => p[b] - p[a]);
      return {
        t: e[0].t,
        g: 'jogo',
        inicio: true,
        jogos: e.map(x => x.jogo),
        forca: 0.8,
        txt: e.length + ' jogos começaram',
        det:
          c
            .slice(0, 3)
            .map(n => n + ' ' + p[n])
            .join(', ') + (c.length > 3 ? ' e mais ' + plural(c.length - 3, 'país', 'países') : '')
      };
    });
  }

  // ---------------------------------------------------------------- robôs
  // Respostas da API pública do GitHub, reduzidas ao que a página usa
  function execucoes(r) {
    return ((r || {}).workflow_runs || [])
      .map(x => ({
        wf: String(x.path || '').split('@')[0],
        ini: ms(x.run_started_at || x.created_at),
        fim: x.status === 'completed' ? ms(x.updated_at) : null,
        estado: x.status,
        resultado: x.conclusion || null,
        url: x.html_url
      }))
      .filter(x => x.ini != null);
  }
  const pedidos = r =>
    (Array.isArray(r) ? r : [])
      .map(p => ({n: p.number, titulo: limpo(p.title), t: ms(p.merged_at || p.created_at), integrada: !!p.merged_at}))
      .filter(p => p.t != null);

  function robo(m, vivo, lab, gh, t) {
    const R = ((gh || {}).runs || []).filter(r => m.wf && String(r.wf).endsWith(m.wf) && r.ini <= t).sort((a, b) => b.ini - a.ini),
      u = R[0];
    const dados = m.id === 'recolha' ? ms((vivo || {}).generated_at_utc) : m.id === 'lab' ? ms((lab || {}).gerado) : null;
    const o = {ultimo: u ? u.ini : dados, a_correr: false, trabalha: false, volta: null, proximo: null, mau: false, url: u ? u.url : null, frase: ''};
    if (!o.ultimo || (dados && dados > t && !u)) {
      o.frase = ((gh || {}).runs || []).length ? 'Sem execuções nas últimas horas.' : 'Estado por confirmar no GitHub.';
      return o;
    }
    const corre = u ? u.fim == null || u.fim > t : !!m.ciclo,
      dt = t - o.ultimo;
    o.a_correr = corre;
    if (u && !corre) o.mau = !!u.resultado && !/^(success|skipped|neutral|cancelled)$/.test(u.resultado);
    if (m.ciclo) {
      const c = m.ciclo * MIN;
      o.trabalha = corre && dt < m.trabalho * MIN;
      o.volta = Math.min(1, dt / c);
      o.proximo = o.ultimo + c;
      if (dt > Math.max(45 * MIN, 2 * c)) {
        o.mau = true;
        o.frase = 'Sem sinal há ' + tempo(dt) + '.';
      } else o.frase = o.trabalha ? 'A trabalhar agora.' : 'À espera do próximo ciclo, por volta das ' + horaDe(o.proximo) + '.';
    } else {
      o.trabalha = corre;
      o.frase = corre ? 'A trabalhar há ' + tempo(dt) + '.' : (o.mau ? 'Falhou às ' : 'Última execução às ') + horaDe(o.ultimo) + '.';
    }
    return o;
  }

  return {
    MIN: MIN,
    H: H,
    PAISES: PAISES,
    MAQUINA: MAQUINA,
    CIRCUITO: CIRCUITO,
    GRUPOS: GRUPOS,
    FONTES: FONTES,
    limpo: limpo,
    num: num,
    mais: mais,
    plural: plural,
    tempo: tempo,
    horaDe: horaDe,
    diaHora: diaHora,
    mercado: mercado,
    chaveApi: chaveApi,
    grupoDe: grupoDe,
    pais: pais,
    jogos: jogos,
    fase: fase,
    distancia: distancia,
    acontecimentos: acontecimentos,
    agrupa: agrupa,
    execucoes: execucoes,
    pedidos: pedidos,
    robo: robo
  };
});
