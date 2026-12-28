/* Visão do Olimpo: desenho e interacção. As contas estão em olimpo-core.js e a cena em WebGL2 em olimpo-cena.js; sem
   WebGL2 desenha-se tudo aqui, em 2D.
   Cada cometa, onda ou legenda é um acontecimento com hora; a luz que varre a montanha de baixo a cima é uma fotografia
   nova das odds; o anel dos robôs é o tempo até ao próximo ciclo; os jogos aproximam-se do centro à medida que falta
   menos para começarem. O céu, a poeira e a câmara são cenário, e a página diz isso.
   Só lê ficheiros públicos: não escreve, não pede odds e não envia nada. No navegador guarda só o nível de detalhe a que o
   aparelho chegou, para começar logo por aí na visita seguinte. */
(function () {
  'use strict';
  const O = window.Olimpo,
    MIN = O.MIN,
    H = O.H,
    RAW = 'https://raw.githubusercontent.com/nunovinhas-creator/goal-roi/';
  const CFG = Object.assign(
    {
      vivo: RAW + 'pinnapi-dados/pinnapi.json',
      lab: RAW + 'cross-market-painel-dados/cross_market.json',
      gh: 'https://api.github.com/repos/nunovinhas-creator/goal-roi/',
      base: '',
      demo: null,
      nivel: null // detalhe fixo (0 a 4), para testes; sem ele, adapta-se ao aparelho
    },
    window.OLIMPO || {}
  );
  const $ = id => document.getElementById(id),
    tela = $('tela'),
    fita = $('fita'),
    q = fita.getContext('2d');
  const calmo = window.matchMedia('(prefers-reduced-motion: reduce)'),
    TAU = Math.PI * 2;
  const COR = {
    golos: [255, 132, 56],
    resultado: [54, 182, 255],
    decisao: [186, 116, 255],
    alerta: [255, 214, 90],
    jogo: [64, 240, 160],
    robo: [196, 224, 255],
    erro: [255, 84, 96],
    marmore: [237, 240, 234],
    egeu: [60, 210, 255],
    ouro: [255, 214, 120]
  };
  // Cada máquina tem a sua cor; as ligações e as decisões levam-na com elas
  const COR_MAQ = {
    olimpo: [255, 230, 176],
    pensador: [178, 120, 255],
    cerebro: [255, 92, 172],
    lab: [64, 220, 255],
    overs: [255, 205, 84],
    quedas: [255, 128, 80],
    recolha: [40, 200, 255],
    liquidacao: [40, 240, 176],
    historico: [104, 132, 255],
    testes: [255, 214, 90],
    site: [255, 112, 184],
    pinnacle: [255, 120, 56],
    bsd: [64, 226, 160],
    sportscore: [46, 214, 200],
    espn: [128, 232, 120],
    highlightly: [204, 236, 92],
    oddspapi: [84, 146, 255],
    telegram: [64, 190, 255],
    codigo: [208, 172, 255]
  };
  // As cores do mundo: a direção de cada país, de oeste para leste, dá a cor aos seus jogos
  const MUNDO = [
    [255, 92, 64],
    [255, 61, 139],
    [186, 84, 255],
    [92, 120, 255],
    [38, 196, 255],
    [31, 240, 176],
    [255, 198, 88],
    [255, 142, 54]
  ];
  const css = (c, a) => 'rgba(' + c[0] + ',' + c[1] + ',' + c[2] + ',' + a + ')',
    corEv = e => (e.erro ? COR.erro : COR[e.g]);
  const prende = (x, a, b) => (x < a ? a : x > b ? b : x),
    mistura = (a, b, k) => a + (b - a) * k,
    suave = k => k * k * (3 - 2 * k);
  const entre = (a, b, k) => [0, 1, 2].map(i => Math.round(mistura(a[i], b[i], k)));
  function corMundo(a) {
    const t = ((((a + 2.2) / TAU) % 1) + 1) % 1,
      i = Math.floor(t * 8) % 8;
    return entre(MUNDO[i], MUNDO[(i + 1) % 8], suave(t * 8 - Math.floor(t * 8)));
  }
  const semAcento = s =>
    String(s)
      .normalize('NFD')
      .replace(/[\u0300-\u036f]/g, '')
      .toLowerCase();
  const sorte = (s, n) => {
    let h = 2166136261 ^ n;
    for (let i = 0; i < s.length; i++) h = Math.imul(h ^ s.charCodeAt(i), 16777619);
    h ^= h >>> 13;
    h = Math.imul(h, 1540483477);
    return ((h ^ (h >>> 15)) >>> 0) / 4294967296;
  };

  // ---------------------------------------------------------------- estado
  const ALT = 250,
    HORAS_ATRAS = 24,
    HORAS_FRENTE = 12;
  const S = {
    V: null,
    L: null,
    gh: {runs: [], prs: []},
    ghErro: '',
    J: new Map(),
    E: [],
    nos: [],
    por: new Map(),
    circuito: [],
    fios: [],
    din: [],
    paises: [],
    modo: 'direto',
    t: 0,
    tAnt: 0,
    vel: 900,
    fila: [],
    iFila: 0,
    prox: 0,
    dadosAte: 0,
    contadoAte: 0, // até que hora já se deu por contado o que chegou
    plano: 0,
    planoAlvo: 0,
    sel: null,
    sobre: null,
    foco: null,
    cometas: [],
    ondas: [],
    frases: [],
    bandas: [],
    choques: [], // ondas de choque no disco
    chamada: null, // legenda de cinema junto a um jogo
    filme: !calmo.matches, // câmara automática
    grupos: {},
    W: 0,
    H: 0,
    dpr: 1, // píxeis do ecrã por ponto, tal e qual: o desenho nunca é ampliado
    gl: false, // a cena está a ser desenhada em WebGL2
    semGL: false, // a placa gráfica não chega: fica tudo em 2D
    nivel: CFG.nivel || 0, // 0 é o detalhe todo; sobe quando o aparelho não acompanha
    quadros: 0, // imagens já desenhadas
    pronto: false,
    demoT0: 0,
    abriu: performance.now(),
    estrutura: 0,
    ultLista: 0,
    ultRato: 0,
    ultFicha: 0,
    toqueFicha: 0,
    ultToque: 0,
    entrada: 0,
    arranque: 0,
    aberta: false, // painel do telemóvel aberto
    novidade: false, // a mostrar o que acabou de chegar
    marca: 0,
    ref: 0,
    filaDe: 0,
    compasso: 1000,
    cheio: 1,
    resto: 0,
    ultDados: 0,
    ultGh: 0,
    ghPr: 0,
    ghEspera: 0
  };
  Object.keys(O.GRUPOS).forEach(k => {
    S.grupos[k] = true;
  });
  const cam = {yaw: -0.55, pitch: 0.37, dist: 950, x: 0, y: 66, z: 0, voo: null, parado: -1e9};
  const relogio = () => (CFG.demo ? S.demoT0 + (performance.now() - S.abriu) : Date.now());
  const agora = () => (S.modo === 'direto' ? relogio() : S.t);

  // ---------------------------------------------------------------- serra: raio à altura y e curvas de nível
  const serra = y => 180 * Math.pow(1 - prende(y, 0, ALT - 1) / ALT, 1.24) + 2.5;
  const rugas = (y, a) =>
    1 +
    0.16 * Math.sin(3 * a + y * 0.012 + 0.6) * (1 - y / 300) +
    0.1 * Math.sin(5 * a - y * 0.021 + 2.1) +
    0.055 * Math.sin(9 * a + y * 0.035) +
    0.03 * Math.sin(14 * a - y * 0.05 + 1);
  // A cor da encosta, do sopé ao cume (a mesma escala em olimpo-cena.js)
  const ENCOSTA = [
    [0, [26, 72, 255]],
    [0.22, [10, 210, 255]],
    [0.46, [133, 76, 255]],
    [0.68, [255, 56, 158]],
    [0.86, [255, 133, 46]],
    [1, [255, 230, 158]]
  ];
  function corAltura(h) {
    let i = 0;
    while (i < ENCOSTA.length - 2 && h > ENCOSTA[i + 1][0]) i++;
    return entre(ENCOSTA[i][1], ENCOSTA[i + 1][1], suave(prende((h - ENCOSTA[i][0]) / (ENCOSTA[i + 1][0] - ENCOSTA[i][0]), 0, 1)));
  }
  const CURVAS = [],
    PTS = 64;
  for (let i = 0; i < 18; i++) {
    const y = 3 + Math.pow(i / 17, 0.94) * (ALT - 14),
      p = new Float32Array((PTS + 1) * 2),
      k = i / 17;
    for (let n = 0; n <= PTS; n++) {
      const a = (n / PTS) * TAU,
        r = serra(y) * rugas(y, a);
      p[n * 2] = Math.cos(a) * r;
      p[n * 2 + 1] = Math.sin(a) * r;
    }
    CURVAS.push({y: y, p: p, cor: corAltura(k)});
  }
  const ESTRELAS = [];
  for (let i = 0; i < 260; i++) {
    const u = sorte('e', i) * 2 - 1,
      a = sorte('f', i) * TAU,
      r = Math.sqrt(1 - u * u);
    ESTRELAS.push([Math.cos(a) * r, u, Math.sin(a) * r, 0.5 + sorte('g', i) * 1.1, 0.18 + sorte('h', i) * 0.5]);
  }
  const raio = h => 236 + 296 * O.distancia(h);

  // ---------------------------------------------------------------- cena em WebGL2, se o aparelho a tiver
  const C = window.OlimpoCena;
  let cena = null;
  try {
    cena =
      C && CFG.gl !== false
        ? C.cria($('cena'), {alt: ALT, raio: (y, a) => serra(y) * rugas(y, a), pal: new Float32Array(MUNDO.flat().map(x => x / 255))})
        : null;
  } catch {
    cena = null;
  }
  const emGL = () => S.gl,
    g = tela.getContext('2d', {alpha: !!cena}); // sem cena por baixo, a tela é opaca: menos trabalho para o navegador
  document.documentElement.dataset.cena = '2d';

  // ---------------------------------------------------------------- nós
  function no(o) {
    const n = Object.assign(
      {
        x: 0,
        y: 0,
        z: 0,
        vx: 0,
        vy: 0,
        vz: 0,
        ax: 0,
        ay: 0,
        az: 0,
        vida: 0,
        alvo: 1,
        calor: 0,
        cor: null,
        foc: 1,
        rot: 0,
        tapa: 0, // 1 quando a montanha o esconde
        giro: 0,
        tom: COR.marmore,
        fase: sorte(o.id, 11),
        sx: 0,
        sy: 0,
        s: 1,
        d: 0,
        liga: []
      },
      o
    );
    S.nos.push(n);
    S.por.set(n.id, n);
    return n;
  }
  const ANEL = {cerebro: {y: 184, f: 40}, robo: {y: 110, f: 34}, fonte: {y: 40, f: 34}};
  O.MAQUINA.forEach(m => {
    const n = no({id: m.id, tipo: m.tipo, nome: m.nome, def: m, vida: 1, tom: COR_MAQ[m.id]}),
      a = ANEL[m.tipo];
    if (!a) {
      n.ay = ALT + 8;
    } else {
      const r = serra(a.y) + a.f,
        w = (m.ang / 360) * TAU;
      n.ax = Math.cos(w) * r;
      n.az = Math.sin(w) * r;
      n.ay = a.y;
    }
    n.x = n.ax;
    n.y = n.ay;
    n.z = n.az;
  });
  S.circuito = O.CIRCUITO.map(c => ({a: S.por.get(c[0]), b: S.por.get(c[1])}));
  S.circuito.forEach(l => {
    l.a.liga.push(l.b);
    l.b.liga.push(l.a);
  });

  // Jogos à vista à hora t, para onde vão e o lugar de cada país (ordem do mapa, de oeste para leste)
  function arruma(t, ja) {
    const max = S.W < 820 ? 210 : 360,
      lista = [];
    S.J.forEach(j => {
      const f = O.fase(j, t),
        h = (j.ko - t) / H;
      let ver = false;
      if (f === 'por começar') ver = h <= 26;
      else if (f === 'em curso') ver = true;
      else if (f === 'à espera de resultado') ver = -h < 12;
      else ver = t - j.liq < 6 * H && -h < 26;
      if (ver) lista.push({j: j, f: f, h: h, p: f === 'em curso' ? 1e6 : f === 'por começar' ? 1e4 + j.n * 60 - h * 40 : j.n * 10 + h * 30});
    });
    if (lista.length > max) {
      lista.sort((a, b) => b.p - a.p);
      lista.length = max;
    }
    const vistos = new Set(),
      P = new Map();
    lista.forEach(o => {
      vistos.add('j:' + o.j.id);
      let n = S.por.get('j:' + o.j.id);
      if (!n) {
        n = no({id: 'j:' + o.j.id, tipo: 'jogo', j: o.j, nome: o.j.casa + ' – ' + o.j.fora});
        n.novo = true;
      }
      n.j = o.j;
      n.f = o.f;
      n.h = o.h;
      n.alvo = 1;
      let p = P.get(o.j.pais);
      if (!p) P.set(o.j.pais, (p = {n: 0, r: 0, nr: 0, lon: o.j.lon, nome: o.j.paisNome, js: []}));
      p.n++;
      p.js.push(n);
      if (o.f === 'por começar' || o.f === 'em curso') {
        p.r += raio(o.h);
        p.nr++;
      }
    });
    S.nos.forEach(n => {
      if (n.tipo === 'jogo' && !vistos.has(n.id)) n.alvo = 0;
      if (n.tipo === 'pais') {
        n.quer = P.has(n.chave) ? 0.5 + Math.pow(P.get(n.chave).n, 0.62) : 0;
        n.alvo = n.quer ? 1 : 0;
      }
    });
    P.forEach((p, chave) => {
      let n = S.por.get('p:' + chave);
      if (!n) {
        n = no({id: 'p:' + chave, tipo: 'pais', chave: chave, nome: p.nome, lon: p.lon, peso: 0, quer: 0.5 + Math.pow(p.n, 0.62)});
        n.novo = true;
      }
      n.p = p;
    });
    S.paises = S.nos.filter(n => n.tipo === 'pais').sort((a, b) => a.lon - b.lon);
    let soma = 0;
    S.paises.forEach(n => {
      n.peso = ja ? n.quer : mistura(n.peso, n.quer, 0.12);
      soma += n.peso;
    });
    let c = 0;
    const vazio = S.plano;
    S.paises.forEach(n => {
      const larg = (n.peso / (soma || 1)) * TAU;
      n.ang = -2.2 + (c / (soma || 1)) * TAU + larg / 2;
      c += n.peso;
      n.tom = corMundo(n.ang);
      const r = (n.p && n.p.nr ? n.p.r / n.p.nr : 470) + (n.p && n.p.n === 1 ? 26 : 0);
      n.ax = Math.cos(n.ang) * r;
      n.az = Math.sin(n.ang) * r;
      n.ay = mistura((sorte(n.chave, 3) - 0.5) * 26, 0, vazio);
      if (n.novo) {
        n.x = n.ax * 1.25;
        n.y = n.ay;
        n.z = n.az * 1.25;
        n.novo = false;
      }
      (n.p ? n.p.js : []).forEach(o => {
        const id = o.j.id,
          a = n.ang + (sorte(id, 1) - 0.5) * larg * 0.62;
        let x, y, z;
        if (o.f === 'por começar') {
          const r2 = raio(o.h);
          x = Math.cos(a) * r2;
          z = Math.sin(a) * r2;
          y = (sorte(id, 2) - 0.5) * 40 * (1 - vazio);
        } else if (o.f === 'em curso') {
          x = Math.cos(a) * 208;
          z = Math.sin(a) * 208;
          y = 5 * (1 - vazio);
        } else {
          const b = sorte(id, 4) * TAU,
            dado = o.f === 'com resultado',
            r3 = dado ? 34 + sorte(id, 5) * 86 : 70 + sorte(id, 5) * 105,
            r4 = 566 + sorte(id, 6) * 54;
          x = mistura(Math.cos(b) * r3, Math.cos(a) * r4, vazio);
          z = mistura(Math.sin(b) * r3, Math.sin(a) * r4, vazio);
          y = mistura(dado ? -112 - sorte(id, 7) * 46 : -48 - sorte(id, 7) * 44, 0, vazio);
        }
        o.ax = x;
        o.ay = y;
        o.az = z;
        o.hub = n;
        o.tom = n.tom;
        if (o.novo) {
          o.x = x * (o.h > 20 ? 1.3 : 1);
          o.y = y;
          o.z = z * (o.h > 20 ? 1.3 : 1);
          o.novo = false;
        }
      });
    });
    S.cheio = prende(Math.sqrt(170 / Math.max(1, lista.length)), 0.5, 1);
    S.din = S.nos.filter(n => (n.tipo === 'jogo' || n.tipo === 'pais') && (n.alvo || n.vida > 0.02));
    if (S.nos.length > 1400) {
      S.nos = S.nos.filter(n => n.tipo !== 'jogo' || n.alvo || n.vida > 0.02 || n === S.sel || (S.por.delete(n.id), false));
    }
    // fios entre quem decidiu e os jogos por começar
    S.fios = [];
    S.din.forEach(n => {
      if (n.tipo !== 'jogo') return;
      const v = n.liga;
      v.length = 0;
      if (n.hub) v.push(n.hub);
      if (n.f !== 'por começar' && n.f !== 'em curso') return;
      const feitos = {};
      n.j.picks.forEach(p => {
        if (p.t > t || feitos[p.de]) return;
        feitos[p.de] = 1;
        const b = S.por.get(p.de);
        S.fios.push({a: b, b: n, forte: p.nivel === 'alerta' || p.nivel === 'aposta' || p.nivel === 'confirmado'});
        v.push(b);
      });
    });
  }

  // Molas para o lugar certo e repulsão entre vizinhos: o movimento orgânico do Obsidian com um sentido por trás
  function passo() {
    const N = S.din,
      G = new Map(),
      L = 40;
    for (let i = 0; i < N.length; i++) {
      const n = N[i],
        k = (Math.floor(n.x / L) + 512) * 1024 + Math.floor(n.z / L) + 512;
      n.k = k;
      let b = G.get(k);
      if (!b) G.set(k, (b = []));
      b.push(n);
    }
    for (let i = 0; i < N.length; i++) {
      const n = N[i];
      for (let dx = -1; dx <= 1; dx++)
        for (let dz = -1; dz <= 1; dz++) {
          const b = G.get(n.k + dx * 1024 + dz);
          if (!b) continue;
          for (let m = 0; m < b.length; m++) {
            const o = b[m];
            if (o === n || Math.abs(o.y - n.y) > 34) continue;
            const R = n.tipo === 'pais' || o.tipo === 'pais' ? 34 : 21,
              x = n.x - o.x,
              z = n.z - o.z,
              d = Math.sqrt(x * x + z * z) + 0.01;
            if (d > R) continue;
            const f = (1 - d / R) * 0.9;
            n.vx += (x / d) * f;
            n.vz += (z / d) * f;
          }
        }
      const k = n.tipo === 'pais' ? 0.02 : 0.012;
      n.vx += (n.ax - n.x) * k;
      n.vy += (n.ay - n.y) * 0.03;
      n.vz += (n.az - n.z) * k;
    }
    const P = S.paises;
    for (let i = 0; i < P.length; i++)
      for (let m = i + 1; m < P.length; m++) {
        const a = P[i],
          b = P[m],
          x = a.x - b.x,
          z = a.z - b.z,
          d = Math.sqrt(x * x + z * z) + 0.01;
        if (d < 74 && a.alvo && b.alvo) {
          const f = (1 - d / 74) * 0.8;
          a.vx += (x / d) * f;
          a.vz += (z / d) * f;
          b.vx -= (x / d) * f;
          b.vz -= (z / d) * f;
        }
      }
    for (let i = 0; i < N.length; i++) {
      const n = N[i];
      if (n.mao) {
        n.vx = n.vy = n.vz = 0;
        continue;
      }
      n.vx *= 0.86;
      n.vy *= 0.84;
      n.vz *= 0.86;
      n.x += n.vx;
      n.y += n.vy;
      n.z += n.vz;
    }
    S.nos.forEach(n => {
      if (n.def && !n.mao) {
        const p = S.plano,
          r = n.tipo === 'centro' ? 0 : 1 + p * (n.tipo === 'cerebro' ? 0.1 : 0),
          ay = mistura(n.ay, 0, p);
        n.vx = (n.vx + (n.ax * r - n.x) * 0.05) * 0.8;
        n.vy = (n.vy + (ay - n.y) * 0.05) * 0.8;
        n.vz = (n.vz + (n.az * r - n.z) * 0.05) * 0.8;
        n.x += n.vx;
        n.y += n.vy;
        n.z += n.vz;
      }
    });
  }

  // ---------------------------------------------------------------- câmara
  let cY = 1,
    sY = 0,
    cP = 1,
    sP = 0,
    F = 900,
    D = 950,
    cx = 0,
    cy = 0,
    eixo = 0; // a que distância fica o eixo da montanha, para lá do ponto para onde a câmara olha
  function lente() {
    const tele = 1 + S.plano * 3,
      p = mistura(cam.pitch, Math.PI / 2, suave(S.plano));
    cY = Math.cos(cam.yaw);
    sY = Math.sin(cam.yaw);
    cP = Math.cos(p);
    sP = Math.sin(p);
    F = 900 * tele;
    D = cam.dist * tele;
    eixo = -cam.x * sY - cam.z * cY;
    const R = palco(),
      k = cx ? 0.16 : 1;
    cx += (R.x - cx) * k;
    cy += (R.y - cy) * k;
  }
  function palco() {
    if (S.W < 820 && S.aberta) {
      const alto = 142 + S.H * 0.48;
      return {x: S.W / 2, y: 58 + (S.H - alto - 58) / 2, w: S.W, h: S.H - alto - 58};
    }
    const lado = S.W >= 820 ? 316 : 0,
      pe = S.W >= 820 ? 118 : 244,
      topo = S.W >= 820 ? 0 : 104;
    return {x: (S.W - lado) / 2, y: topo + (S.H - pe - topo) * mistura(S.W >= 820 ? 0.55 : 0.46, 0.5, S.plano), w: S.W - lado, h: S.H - pe - topo};
  }
  function projecta(n, x, y, z) {
    x -= cam.x;
    y -= mistura(cam.y, 0, S.plano);
    z -= cam.z;
    const X = x * cY - z * sY,
      Z = x * sY + z * cY,
      d = y * sP + Z * cP,
      s = F / Math.max(60, D - d);
    n.sx = cx + X * s;
    n.sy = cy - (y * cP - Z * sP) * s;
    n.s = s;
    n.posto = true;
    n.d = d;
    n.Z = Z - eixo; // à frente (positivo) ou atrás da montanha, olhe a câmara para onde olhar
    n.fundo = d - eixo * cP;
    return n;
  }
  const distBase = () => {
    const a = S.aberta;
    S.aberta = false;
    const p = palco();
    S.aberta = a;
    return prende((900 * 1120) / Math.max(Math.min(p.w * (S.W < 820 ? 1.75 : 1), p.h * 1.86), 300), 560, 1750);
  };
  // Quem mexe na câmara manda: pára o voo, a entrada e a rotação lenta
  function pega() {
    cam.voo = null;
    cam.parado = performance.now() + (S.filme ? 9000 : 7000);
    S.entrada = -1e9;
    S.ultToque = performance.now();
  }
  function voa(o, dist, pitch) {
    S.entrada = -1e9;
    cam.voo = {
      t0: performance.now(),
      dur: 1100,
      de: {x: cam.x, y: cam.y, z: cam.z, d: cam.dist, p: cam.pitch},
      para: o,
      d: dist,
      p: pitch == null ? cam.pitch : pitch
    };
    cam.parado = performance.now() + 4000;
  }
  function centra() {
    escolhe(null);
    voa({x: 0, y: 66, z: 0}, distBase(), 0.37);
  }

  // ---------------------------------------------------------------- câmara de cinema
  // Planos em sequência; no plano «jogo» a câmara voa até ao próximo acontecimento forte e chega mesmo a tempo
  const PLANOS = {
    geral: {dur: 8500, dist: 1, pitch: 0.36, giro: 0.06, y: 66},
    rasante: {dur: 7500, dist: 0.62, pitch: 0.13, giro: 0.13, y: 84},
    zenite: {dur: 7000, dist: 0.86, pitch: 1.12, giro: -0.16, y: 10},
    cume: {dur: 8000, dist: 0.44, pitch: 0.17, giro: -0.15, y: 208},
    jogo: {dur: 7400, dist: 0.4, pitch: 0.3, giro: 0.05, y: 0}
  };
  const GUIAO = ['geral', 'jogo', 'jogo', 'cume', 'jogo', 'rasante', 'jogo', 'zenite', 'jogo', 'cume'],
    cine = {i: -1, nome: '', fim: 0, alvo: null, ev: null, tiro: 0, rumo: 0, giro: 0.05, ultimo: '', v: {}};
  // Mola criticamente amortecida: arranca e pára sem solavancos
  function amortece(k, alvo, tempo, dt) {
    const w = 2 / tempo,
      x = w * dt,
      e = 1 / (1 + x + 0.48 * x * x + 0.235 * x * x * x),
      d = cam[k] - alvo,
      m = ((cine.v[k] || 0) + w * d) * dt;
    cine.v[k] = ((cine.v[k] || 0) - w * m) * e;
    cam[k] = alvo + (d + m) * e;
  }
  function destaque() {
    const serve = e => {
      const n = e.jogo && !e.inicio && S.grupos[e.g] && e.jogo !== cine.ultimo ? noDe(e) : null;
      return n && n.alvo && n.vida > 0.5 && n.f !== 'à espera de resultado' && n.f !== 'com resultado';
    };
    let m = -1;
    for (let i = S.iFila; i < Math.min(S.fila.length, S.iFila + 34); i++) if (serve(S.fila[i]) && (m < 0 || S.fila[i].forca > S.fila[m].forca)) m = i;
    return m < 0 ? null : S.fila.splice(m, 1)[0];
  }
  function corta(tm) {
    let nome = '',
      ev = null;
    for (let k = 0; k < GUIAO.length && !nome; k++) {
      cine.i = (cine.i + 1) % GUIAO.length;
      if (GUIAO[cine.i] !== 'jogo') nome = GUIAO[cine.i];
      else if (S.modo === 'direto' && (ev = destaque())) nome = 'jogo';
    }
    cine.nome = nome;
    cine.fim = tm + PLANOS[nome].dur;
    cine.ev = ev;
    if (!ev) return;
    const n = (cine.alvo = noDe(ev)),
      a = Math.PI / 2 - Math.atan2(n.z, n.x) + (sorte(ev.jogo, cine.i) > 0.5 ? 0.5 : -0.5);
    cine.ultimo = ev.jogo;
    cine.tiro = tm + 2100;
    cine.rumo = a + Math.round((cam.yaw - a) / TAU) * TAU; // pelo caminho mais curto, com o jogo à frente da montanha
  }
  function realiza(tm, ms_) {
    const dt = Math.min(0.05, ms_ / 1000);
    if (tm > cine.fim || (cine.nome === 'jogo' && !cine.alvo.alvo)) corta(tm);
    const P = PLANOS[cine.nome],
      n = cine.nome === 'jogo' ? cine.alvo : null,
      base = distBase();
    amortece('x', n ? n.x * 0.93 : 0, 1.2, dt);
    amortece('y', n ? n.y + 24 : P.y, 1.2, dt);
    amortece('z', n ? n.z * 0.93 : 0, 1.2, dt);
    amortece('dist', n ? prende(base * P.dist, 370, 480) : base * P.dist, 1.3, dt); // de perto vê-se o jogo em qualquer ecrã
    amortece('pitch', P.pitch + 0.045 * Math.sin(tm / 2700), 1.4, dt);
    if (n) {
      cine.rumo += P.giro * dt;
      amortece('yaw', cine.rumo, 1.6, dt);
      cine.giro = cine.v.yaw || 0;
    } else {
      cine.giro += (P.giro - cine.giro) * (1 - Math.exp(-dt / 0.9));
      cam.yaw += cine.giro * dt;
      cine.v.yaw = cine.giro;
    }
    if (cine.ev && tm > cine.tiro) {
      const e = cine.ev;
      cine.ev = null;
      acontece(e);
      chama(cine.alvo, e);
      S.marca = e.t;
    }
  }
  function descansa() {
    cine.nome = '';
    cine.fim = 0;
    cine.v = {};
    if (cine.ev) {
      S.fila.splice(S.iFila, 0, cine.ev); // o acontecimento que ia ter câmara volta à fila
      cine.ev = null;
    }
  }

  // ---------------------------------------------------------------- acontecimentos em cena
  const noDe = e => (e.jogo ? S.por.get('j:' + e.jogo) : null);
  function cometa(a, b, cor, forca, o) {
    if (!a || !b || a === b || calmo.matches || S.cometas.length > 110) return null;
    const dx = b.x - a.x,
      dy = b.y - a.y,
      dz = b.z - a.z,
      d = Math.sqrt(dx * dx + dy * dy + dz * dz),
      c = Object.assign({a: a, b: b, cor: cor, forca: forca, t0: performance.now(), dur: 620 + d * 1.5, sobe: 26 + d * 0.24}, o);
    S.cometas.push(c);
    return c;
  }
  function onda(n, cor, forca, txt) {
    if (!n) return;
    if (S.chamada && S.chamada.n === n) txt = ''; // a legenda já o diz
    n.calor = Math.min(1.4, n.calor + 0.5 + forca * 0.6);
    n.cor = cor;
    if (!calmo.matches && S.ondas.length < 90) S.ondas.push({n: n, cor: cor, t0: performance.now(), f: forca});
    if (txt && S.frases.length < 9) S.frases.push({n: n, txt: txt, cor: cor, t0: performance.now()});
  }
  function banda(cor) {
    if (!calmo.matches) S.bandas.push({t0: performance.now(), cor: cor});
  }
  // Onda de choque no disco do mundo, a partir de um jogo ou da montanha
  function choque(n, cor, forca) {
    if (calmo.matches) return;
    S.choques.push({x: n ? n.x : 0, z: n ? n.z : 0, t0: performance.now(), cor: cor, f: forca});
    if (S.choques.length > 8) S.choques.shift();
  }
  // A cor de um acontecimento em cena: as decisões levam a de quem decidiu
  const corDe = e => (e.g === 'decisao' && COR_MAQ[e.de] ? COR_MAQ[e.de] : corEv(e));
  function naCena(n) {
    const p = palco();
    return n.sx > 30 && n.sx < p.w - 30 && n.sy > 110 && n.sy < S.H - 150 && n.tapa < 0.4;
  }
  // Legenda de cinema: o jogo, o que mexeu e os números
  function chama(n, e) {
    const j = e.jogo && S.J.get(e.jogo);
    if (!n || !j) return;
    const p = e.txt.indexOf(': '),
      quem = e.de && e.de !== 'pinnacle' && S.por.get(e.de);
    S.chamada = {
      n: n,
      t0: performance.now(),
      dur: 5200,
      cor: corDe(e),
      tit: nomeJogo(j),
      sub: e.final ? 'Resultado final' : p > 0 ? e.txt.slice(0, p) : quem ? quem.nome : O.horaDe(e.t),
      num: e.final
        ? e.curto
        : p > 0
          ? e.txt
              .slice(p + 2)
              .replace('odd de ', '')
              .replace(' para ', ' → ')
          : e.txt
    };
  }
  function acontece(e) {
    if (!S.grupos[e.g]) return;
    const cor = corDe(e),
      j = noDe(e),
      de = e.de ? S.por.get(e.de) : null,
      para = e.para ? S.por.get(e.para) : null,
      visto = j && j.vida > 0.1;
    if (e.foto) {
      banda(COR.egeu);
      choque(null, COR.egeu, 0.9);
      cometa(de, para, COR.egeu, 0.8, {
        fim: () => ['pensador', 'cerebro', 'lab', 'overs', 'quedas'].forEach(x => cometa(S.por.get('recolha'), S.por.get(x), COR_MAQ[x], 0.5))
      });
      onda(de, COR.egeu, 0.4);
    } else if (e.erro) onda(de, COR.erro, 0.9, e.txt);
    else if (e.jogos) {
      const h = new Map();
      e.jogos.forEach(id => {
        const n = S.por.get('j:' + id);
        if (n && n.vida > 0.1) {
          onda(n, COR.jogo, 0.7);
          if (n.hub) h.set(n.hub, (h.get(n.hub) || 0) + 1);
        }
      });
      h.forEach((n, p) => {
        onda(p, COR.jogo, 0.5, O.plural(n, 'começou', 'começaram'));
        choque(p, COR.jogo, 0.5);
      });
    } else if (e.inicio) {
      if (visto) onda(j, COR.jogo, 0.8, 'Começou');
    } else if (e.depois) {
      onda(de, cor, 0.8);
      cometa(de, visto ? j : null, cor, 1, {
        fim: () => {
          onda(j, cor, 1, 'Overs altos');
          choque(j, cor, 1);
          cometa(de, S.por.get(e.depois), cor, 0.8, {fim: c => onda(c.b, cor, 0.6)});
        }
      });
      banda(COR.ouro);
    } else {
      const b = j ? (visto ? j : null) : para;
      if (de) onda(de, cor, 0.12 + e.forca * 0.2);
      const chega = () => {
        onda(b, cor, e.forca, e.curto);
        if (e.forca > 0.55) choque(b, cor, e.forca * 0.8);
        if (b === j && !S.chamada && e.forca > (S.modo === 'rever' ? 0.95 : 0.66) && naCena(b)) chama(b, e);
      };
      if (!cometa(de, b, cor, e.forca, {fim: chega})) onda(b, cor, e.forca * 0.8, calmo.matches ? '' : e.curto);
    }
    regista(e);
  }

  // Em direto, repete a última hora com dados a um ritmo que se consegue seguir
  function enche() {
    const fim = S.dadosAte,
      serve = e => e.t <= fim && S.grupos[e.g];
    let de = fim - H,
      l = S.E.filter(e => serve(e) && e.t > de);
    for (let h = 2; l.length < 24 && h <= 12; h++) {
      de = fim - h * H;
      l = S.E.filter(e => serve(e) && e.t > de);
    }
    l = O.agrupa(l, S.J);
    if (l.length > 140)
      l = l
        .slice()
        .sort((a, b) => b.forca - a.forca)
        .slice(0, 140)
        .sort((a, b) => a.t - b.t);
    S.fila = l;
    S.iFila = 0;
    S.filaDe = l.length ? l[0].t : de;
    S.compasso = prende(62000 / Math.max(1, l.length), 380, 1500);
  }
  function anda(tm, dt) {
    if (S.modo === 'direto') {
      S.t = relogio();
      if (S.tAnt)
        O.agrupa(
          S.E.filter(e => e.inicio && e.t > S.tAnt && e.t <= S.t),
          S.J
        ).forEach(e => acontece(e));
      if (tm > S.prox && S.fila.length && !document.hidden) {
        if (S.iFila >= S.fila.length) {
          S.novidade = false;
          enche();
          textos();
          S.prox = tm + 4200;
        } else {
          const e = S.fila[S.iFila++];
          acontece(e);
          S.marca = e.t;
          S.prox = tm + S.compasso;
        }
      }
    } else if (S.modo === 'rever' && !S.pausa) {
      S.t = Math.min(relogio(), S.t + dt * S.vel);
      const novos = O.agrupa(
        S.E.filter(e => e.t > S.tAnt && e.t <= S.t && S.grupos[e.g]),
        S.J
      );
      if (novos.length > 6) novos.sort((a, b) => (b.foto ? 2 : b.forca) - (a.foto ? 2 : a.forca)).splice(6);
      novos.forEach(e => acontece(e));
      if (S.t >= relogio() - 1000) vaiDireto();
    }
    S.tAnt = S.t;
  }

  // ---------------------------------------------------------------- pintura
  // Desenhos pequenos que se repetem ficam guardados como imagem, ao tamanho exacto, e assentam em píxeis inteiros
  const selos = new Map(),
    grosso = cor => cor.map(x => Math.min(255, Math.round(x / 16) * 16)), // poucas cores diferentes, para poucas imagens
    meio = r => Math.round(r * 2) / 2;
  function selo(k, R, faz) {
    let c = selos.get(k);
    if (c) return c;
    if (selos.size > 1500) selos.clear();
    c = document.createElement('canvas');
    c.width = c.height = 2 * Math.ceil(R * S.dpr) + 1;
    const x = c.getContext('2d');
    x.setTransform(S.dpr, 0, 0, S.dpr, c.width / 2, c.height / 2);
    x.lineCap = 'round';
    faz(x);
    selos.set(k, c);
    return c;
  }
  function carimba(c, x, y) {
    const e = S.dpr;
    g.setTransform(1, 0, 0, 1, 0, 0);
    g.drawImage(c, Math.round(x * e - c.width / 2), Math.round(y * e - c.height / 2));
    g.setTransform(e, 0, 0, e, 0, 0);
  }
  function brilho(cor, r) {
    const p = r < 14 ? 1 : r < 40 ? 2 : 8;
    r = Math.max(1, Math.round(r / p)) * p;
    cor = grosso(cor);
    return selo('b' + cor + '|' + r, r, x => {
      const f = x.createRadialGradient(0, 0, 0, 0, 0, r),
        w = cor.map(v => Math.min(255, v + 90));
      f.addColorStop(0, css(w, 1));
      f.addColorStop(0.13, css(w, 0.95));
      f.addColorStop(0.2, css(cor, 0.55));
      f.addColorStop(0.42, css(cor, 0.16));
      f.addColorStop(1, css(cor, 0));
      x.fillStyle = f;
      x.fillRect(-r, -r, 2 * r, 2 * r);
    });
  }
  const bola = (x, r, cor) => {
      x.fillStyle = cor;
      x.beginPath();
      x.arc(0, 0, r, 0, TAU);
      x.fill();
    },
    roda_ = (x, r, cor, w, de, ate) => {
      x.strokeStyle = cor;
      x.lineWidth = w;
      x.beginPath();
      x.arc(0, 0, r, de || 0, ate == null ? TAU : ate);
      x.stroke();
    };
  const LETRA = 'px Jura, "Segoe UI", system-ui, sans-serif',
    letras = new Map();
  // Cada texto é uma imagem guardada, feita ao tamanho exacto do ecrã. «modo»: contorno escuro (nomes), nada, ou luz à volta.
  function letreiro(txt, tam, peso, cor, modo) {
    const k = txt + '|' + tam + '|' + peso + '|' + cor + '|' + (modo || '');
    let c = letras.get(k);
    if (c) return c;
    if (letras.size > 700) letras.clear();
    const f = peso + ' ' + tam + LETRA,
      e = S.dpr,
      m = modo === 'luz' ? 14 : 5;
    c = document.createElement('canvas');
    let x = c.getContext('2d');
    x.font = f;
    c.width = Math.ceil((x.measureText(txt).width + 2 * m) * e);
    c.height = Math.ceil((tam * 1.5 + 2 * m - 4) * e);
    c.w = c.width / e;
    c.h = c.height / e;
    c.m = m;
    x = c.getContext('2d');
    x.scale(e, e);
    x.font = f;
    x.lineJoin = 'round';
    const y = Math.round((c.h / 2 + tam * 0.34) * e) / e; // a linha de base também assenta num píxel inteiro
    if (!modo) {
      x.lineWidth = 4;
      x.strokeStyle = 'rgba(4,6,20,.86)';
      x.strokeText(txt, m, y);
    } else if (modo === 'luz') {
      x.shadowColor = cor;
      x.shadowBlur = 11 * e;
    }
    x.fillStyle = cor;
    x.fillText(txt, m, y);
    letras.set(k, c);
    return c;
  }
  // Põe um texto no ecrã sem o ampliar nem o deixar a meio de um píxel; «parte» mostra só o início (o texto a ser escrito)
  function poe(c, x, y, parte) {
    const e = S.dpr,
      w = parte == null ? c.width : Math.round(c.width * prende(parte, 0, 1));
    if (w < 1) return;
    g.setTransform(1, 0, 0, 1, 0, 0);
    g.drawImage(c, 0, 0, w, c.height, Math.round(x * e), Math.round(y * e), w, c.height);
    g.setTransform(e, 0, 0, e, 0, 0);
  }
  let fundo = null;
  function pintaFundo() {
    if (emGL()) {
      fundo = null;
      return;
    }
    fundo = document.createElement('canvas');
    fundo.width = tela.width;
    fundo.height = tela.height;
    // nebulosas: manchas de cor, feitas em ponto pequeno porque são difusas
    const c = document.createElement('canvas'),
      w = (c.width = Math.max(1, (S.W / 4) | 0)),
      h = (c.height = Math.max(1, (S.H / 4) | 0)),
      x = c.getContext('2d'),
      p = palco();
    let r = x.createLinearGradient(0, 0, 0, h);
    r.addColorStop(0, '#05031a');
    r.addColorStop(0.5, '#080822');
    r.addColorStop(1, '#04030d');
    x.fillStyle = r;
    x.fillRect(0, 0, w, h);
    x.globalCompositeOperation = 'lighter';
    [
      [0.14, 0.22, 0.2, '150,34,200'],
      [0.8, 0.16, 0.2, '22,104,200'],
      [0.6, 0.66, 0.24, '10,120,140'],
      [0.1, 0.8, 0.2, '200,44,104'],
      [0.42, 0.1, 0.16, '80,40,200'],
      [p.x / S.W, p.y / S.H - 0.2, 0.1, '255,170,80']
    ].forEach((m, k) => {
      for (let i = 0; i < 12; i++) {
        const a = sorte('n' + k, i) * TAU,
          d = Math.sqrt(sorte('d' + k, i)) * m[2] * 1.3,
          X = (m[0] + Math.cos(a) * d) * w,
          Y = m[1] * h + Math.sin(a) * d * w * 0.55,
          R = m[2] * w * (0.25 + 0.75 * sorte('r' + k, i));
        r = x.createRadialGradient(X, Y, 0, X, Y, R);
        r.addColorStop(0, 'rgba(' + m[3] + ',.11)');
        r.addColorStop(0.5, 'rgba(' + m[3] + ',.04)');
        r.addColorStop(1, 'rgba(' + m[3] + ',0)');
        x.fillStyle = r;
        x.fillRect(X - R, Y - R, 2 * R, 2 * R);
      }
    });
    // passar por metade do tamanho apaga o tracejado que o navegador põe nos degradês
    const m = document.createElement('canvas'),
      f = fundo.getContext('2d', {alpha: false});
    m.width = Math.max(1, w >> 1);
    m.height = Math.max(1, h >> 1);
    m.getContext('2d').drawImage(c, 0, 0, m.width, m.height);
    f.imageSmoothingQuality = 'high';
    f.drawImage(m, 0, 0, fundo.width, fundo.height);
  }
  const T = {},
    B1 = {},
    B2 = {},
    fino = w => (S.dpr < 1.5 ? 1 / S.dpr : w); // num ecrã normal, os traços têm um píxel certo: mais nítidos e mais rápidos
  function anelDisco(r, y, a) {
    g.globalAlpha = a;
    g.beginPath();
    for (let i = 0; i <= 72; i++) {
      const w = (i / 72) * TAU;
      projecta(T, Math.cos(w) * r, y, Math.sin(w) * r);
      if (i) g.lineTo(T.sx, T.sy);
      else g.moveTo(T.sx, T.sy);
    }
    g.stroke();
  }
  function curva(a, b, sobe, u, o) {
    const v = 1 - u,
      mx = (a.x + b.x) / 2,
      mz = (a.z + b.z) / 2,
      k = 1.12,
      my = (a.y + b.y) / 2 + sobe * (1 - S.plano);
    return projecta(
      o,
      v * v * a.x + 2 * u * v * mx * k + u * u * b.x,
      v * v * a.y + 2 * u * v * my + u * u * b.y,
      v * v * a.z + 2 * u * v * mz * k + u * u * b.z
    );
  }
  const some = n => n.vida * (0.2 + 0.8 * n.foc);
  // «n» arcos iguais à volta de um ponto, num só traço
  function arcos(x, y, r, de, n, l) {
    g.beginPath();
    for (let k = 0; k < n; k++) {
      const w = de + (k * TAU) / n;
      g.moveTo(x + Math.cos(w) * r, y + Math.sin(w) * r);
      g.arc(x, y, r, w, w + l);
    }
    g.stroke();
  }

  function pinta(tm) {
    S.quadros++;
    if (emGL()) pintaGL(tm);
    else pinta2D(tm);
  }

  // ---------------------------------------------------------------- detalhe
  // A imagem tem sempre a resolução do ecrã. Para aliviar um aparelho lento tiram-se efeitos e imagens por segundo, nunca
  // nitidez. Só há duas excepções, e só na cena, nunca nos textos: ecrãs muito densos, onde «denso» é o máximo de píxeis
  // por ponto, e ecrãs enormes, onde «teto» é o máximo de píxeis ao todo (um ecrã de 1920 × 1080 cabe em todos).
  // «alvo» é o tempo por imagem, em ms, a partir do qual se desce um degrau.
  const NIVEIS = [
      {denso: 2, teto: 9e6, poeira: 6200, estrelas: 1500, brilho: 6, simples: 0, nomes: 60, alvo: 23},
      {denso: 1.75, teto: 6e6, poeira: 3400, estrelas: 1000, brilho: 6, simples: 0, nomes: 60, alvo: 27},
      {denso: 1.5, teto: 4e6, poeira: 1800, estrelas: 700, brilho: 5, simples: 1, nomes: 48, alvo: 36},
      {denso: 1.5, teto: 3e6, poeira: 900, estrelas: 450, brilho: 4, simples: 1, nomes: 40, alvo: 44, calma: true},
      {denso: 1.25, teto: 2.2e6, poeira: 300, estrelas: 250, brilho: 3, simples: 2, nomes: 32, alvo: 70, calma: true}
    ],
    NIVEIS_2D = [
      {estrelas: 260, curvas: 1, decisoes: true, cauda: 12, nomes: 60, alvo: 27},
      {estrelas: 180, curvas: 1, decisoes: true, cauda: 8, nomes: 48, alvo: 36},
      {estrelas: 90, curvas: 2, decisoes: false, cauda: 6, nomes: 40, alvo: 48, calma: true},
      {estrelas: 0, curvas: 3, decisoes: false, cauda: 4, nomes: 32, alvo: 1e9, calma: true}
    ];
  const niveis = () => (emGL() ? NIVEIS : NIVEIS_2D),
    nivel = () => niveis()[Math.min(S.nivel, niveis().length - 1)];

  // ---------------------------------------------------------------- com WebGL2: a cena por baixo, máquinas e nomes por cima
  const MAX_FITAS = 1500,
    MAX_ORBES = 900;
  const FITAS = C ? new Float32Array(C.FITA * MAX_FITAS) : null,
    ORBES = C ? new Float32Array(C.ORBE * MAX_ORBES) : null,
    ONDAS = C ? new Float32Array(C.ONDAS * 4) : null,
    ONDA_COR = C ? new Float32Array(C.ONDAS * 3) : null,
    BANDAS = C ? new Float32Array(C.BANDAS * 4) : null;
  let nFitas = 0,
    nOrbes = 0,
    nIcones = 0;
  // modo 0: ligação com energia a correr; 1: cometa; 2: coluna de luz
  function feixe(a, b, cor, alfa, o) {
    if (nFitas >= MAX_FITAS || alfa < 0.008) return;
    FITAS.set(
      [
        a.x,
        a.y,
        a.z,
        b.x,
        b.y,
        b.z,
        cor[0] / 255,
        cor[1] / 255,
        cor[2] / 255,
        alfa,
        o.sobe == null ? -1 : o.sobe,
        o.larg || 1,
        o.modo || 0,
        o.fase || 0,
        o.x0 || 1,
        o.x1 || 0,
        o.vel || 0,
        0
      ],
      nFitas++ * C.FITA
    );
  }
  function orbe(n, y, tam, cor, tipo, vida, tempo) {
    if (nOrbes >= MAX_ORBES - 60 || vida < 0.008) return;
    const h = n.cor || cor;
    ORBES.set(
      [
        n.x,
        y,
        n.z,
        tam,
        cor[0] / 255,
        cor[1] / 255,
        cor[2] / 255,
        tipo,
        h[0] / 255,
        h[1] / 255,
        h[2] / 255,
        Math.min(1.1, n.calor),
        vida,
        n.fase,
        tempo || 0
      ],
      nOrbes++ * C.ORBE
    );
  }
  // Máquinas e ondas de acontecimentos: vão a seguir aos orbes, na mesma lista
  const ICONE = {fonte: 0, robo: 1, cerebro: 2, centro: 3, onda: 4};
  function icone(n, tipo, cor, vida, giro, volta, marcas) {
    if (nOrbes + nIcones >= MAX_ORBES || vida < 0.02) return;
    ORBES.set(
      [n.x, n.y, n.z, 0, cor[0] / 255, cor[1] / 255, cor[2] / 255, ICONE[tipo], giro, 0, 0, 0, vida, volta, marcas],
      (nOrbes + nIcones++) * C.ORBE
    );
  }
  function icones(tm) {
    nIcones = 0;
    S.nos
      .filter(n => n.def)
      .sort((a, b) => a.d - b.d)
      .forEach(n => {
        const e = n.est || {},
          cor = n.calor > 0.08 && n.cor ? n.cor : e.mau && n.tipo === 'robo' ? COR.erro : n.tom,
          volta = (n.tipo === 'robo' || n.tipo === 'cerebro') && e.volta != null ? e.volta : -1;
        icone(
          n,
          n.tipo,
          cor,
          some(n) * (1 - 0.86 * n.tapa),
          n.giro,
          volta,
          volta >= 0 || n.tipo === 'robo' ? (e.trabalha ? 1 : 0) + (e.mau ? 2 : 0) : 0
        );
      });
    S.ondas.forEach(o => icone(o.n, 'onda', o.cor, o.n.vida, prende((tm - o.t0) / 900, 0, 1), o.f, 0));
  }
  const TOPO = {x: 0, y: 0, z: 0};
  function luzes(tm) {
    nFitas = nOrbes = 0;
    const aceso = l => (S.foco ? (S.sel === l.a || S.sel === l.b || S.sobre === l.a || S.sobre === l.b ? 2.4 : 0.16) : 1);
    S.din.forEach(n => {
      if (n.tipo !== 'jogo' || !n.hub) return;
      const v = Math.min(n.vida, n.hub.vida),
        perto = n.f === 'por começar' || n.f === 'em curso';
      if (perto || S.plano > 0.5)
        feixe(n.hub, n, n.tom, v * (n.f === 'por começar' ? 0.5 : 0.22) * aceso({a: n, b: n.hub}), {
          larg: 1,
          x0: 1,
          vel: 0.2 + n.fase * 0.16 + n.calor * 0.7,
          fase: n.fase
        });
      if (n.f === 'em curso') {
        const f = prende((-n.h * 60) / 115, 0, 1);
        TOPO.x = n.x;
        TOPO.z = n.z;
        TOPO.y = n.y + (34 + 70 * f) * (1 - S.plano);
        feixe(n, TOPO, entre(COR.jogo, n.tom, 0.35), n.vida * 0.62 * (0.25 + 0.75 * n.foc), {modo: 2, larg: 4.6, fase: n.fase});
      }
    });
    S.fios.forEach(l =>
      feixe(l.a, l.b, l.a.tom, (l.forte ? 0.5 : 0.17) * Math.min(l.a.vida, l.b.vida) * aceso(l), {
        sobe: 20,
        larg: l.forte ? 1.5 : 0.9,
        x0: 1.3,
        vel: l.forte ? 0.32 : 0.15,
        fase: l.b.fase
      })
    );
    S.circuito.forEach((l, i) => {
      const est = l.a.est || l.b.est || {},
        viva = Math.max(l.a.calor, l.b.calor);
      feixe(l.a, l.b, entre(l.a.tom, l.b.tom, 0.35), (0.62 + viva * 0.5) * aceso(l), {
        sobe: 12,
        larg: 1.5,
        x0: 1.6,
        vel: est.trabalha ? 1.1 : 0.34 + viva * 0.5,
        fase: i * 0.37
      });
    });
    S.cometas.forEach(c => {
      if (tm < c.t0) return;
      const foc = S.foco && !S.foco.has(c.b) && !S.foco.has(c.a) ? 0.25 : 1;
      feixe(c.a, c.b, c.cor, foc * (0.75 + c.forca * 0.6), {modo: 1, sobe: c.sobe, larg: 2.4 + c.forca * 3.6, x0: cabeca(c, tm), x1: 0.34});
    });
    S.nos.forEach(n => {
      if (n.vida < 0.01) return;
      const v = some(n);
      if (n.tipo === 'jogo') {
        const base = 3.4 + Math.sqrt(Math.min(n.j.n, 16)) * 0.95;
        if (n.f === 'por começar') orbe(n, n.y, base * 10.5, n.tom, 0, v * mistura(1.05, 0.75, prende(n.h / 24, 0, 1)) * S.cheio);
        else if (n.f === 'em curso') orbe(n, n.y, base * 11, n.tom, 1, v, prende((-n.h * 60) / 115, 0, 1));
        else orbe(n, n.y, base * 5.4, n.f === 'com resultado' ? COR.jogo : n.tom, n.f === 'com resultado' ? 3 : 2, v);
      } else if (n.tipo === 'pais') orbe(n, n.y, (3.6 + Math.sqrt(n.p ? n.p.n : 1) * 1.5) * 7, n.tom, 4, v);
      else if (n.tipo === 'centro') orbe(n, n.y, 330, n.tom, 6, v * (0.9 + n.calor * 0.3));
      else orbe(n, n.y, n.tipo === 'cerebro' ? 78 : 62, n.est && n.est.mau ? COR.erro : n.tom, 5, v * (n.tipo === 'cerebro' ? 1.15 : 0.85));
    });
  }
  // A montanha fica entre este nó e a câmara?
  function tapado(n) {
    const tx = sY * cP * D + cam.x - n.x,
      ty = sP * D + mistura(cam.y, 0, S.plano) - n.y,
      tz = cY * cP * D + cam.z - n.z,
      l = Math.sqrt(tx * tx + ty * ty + tz * tz);
    for (let k = 1; k <= 14; k++) {
      const u = (k * 26) / l,
        y = n.y + ty * u;
      if (y > ALT) return false;
      if (y >= 0 && Math.hypot(n.x + tx * u, n.z + tz * u) < serra(y) * 0.92) return true;
    }
    return false;
  }
  function pintaGL(tm) {
    const p = palco(),
      pl = suave(S.plano),
      t = tm / 1000;
    lente();
    S.nos.forEach(n => {
      if (n.vida < 0.01) return;
      projecta(n, n.x, n.y, n.z);
      if (n.tipo !== 'centro') n.tapa += ((pl < 0.6 && n.y > -1 && n.sx > -40 && n.sx < p.w + 40 && tapado(n) ? 1 : 0) - n.tapa) * 0.14;
    });
    luzes(tm);
    icones(tm);
    ONDAS.fill(0);
    S.choques.forEach((c, i) => {
      ONDAS.set([c.x, c.z, c.t0 / 1000, c.f], i * 4);
      ONDA_COR.set([c.cor[0] / 255, c.cor[1] / 255, c.cor[2] / 255], i * 3);
    });
    BANDAS.fill(-99);
    S.bandas.slice(-C.BANDAS).forEach((b, i) => BANDAS.set([b.t0 / 1000, b.cor[0] / 255, b.cor[1] / 255, b.cor[2] / 255], i * 4));
    cena.quadro({
      rot: [cY, sY, cP, sP],
      len: [F, D, cx, cy],
      cam: [cam.x, mistura(cam.y, 0, S.plano), cam.z],
      t: calmo.matches ? 40 : t,
      pl: pl,
      foco: S.foco ? 0.6 : 1,
      aneis: [0, 1, 3, 6, 12, 24].map(raio),
      ondas: ONDAS,
      ondaCor: ONDA_COR,
      bandas: BANDAS,
      fitas: FITAS,
      nFitas: nFitas,
      orbes: ORBES,
      nOrbes: nOrbes,
      nIcones: nIcones,
      poeira: nivel().poeira,
      estrelas: nivel().estrelas,
      brilho: nivel().brilho,
      simples: nivel().simples
    });
    const e = S.dpr;
    g.setTransform(e, 0, 0, e, 0, 0);
    g.globalCompositeOperation = 'source-over';
    g.globalAlpha = 1;
    g.clearRect(0, 0, S.W, S.H);
    g.lineCap = 'round';
    g.lineJoin = 'round';
    if (S.sel) mira(S.sel, tm);
    rotulos(tm);
    legendaDeCinema(tm);
  }

  // Legenda de cinema: uma linha sai do jogo e escreve o que mexeu
  function legendaDeCinema(tm) {
    const c = S.chamada;
    S.caixa = null;
    if (!c) return;
    const u = Math.max(0, tm - c.t0),
      n = c.n,
      p = palco(),
      tel = S.W < 820;
    if (u > c.dur || n.vida < 0.2 || (S.sel && S.sel !== n)) {
      S.chamada = null;
      return;
    }
    const quieto = calmo.matches,
      a = Math.min(1, u / 200) * prende((c.dur - u) / 500, 0, 1),
      abre = suave(prende(u / 380, 0, 1)),
      escreve = (de, t) => (quieto ? 1 : prende((u - de) / (120 + t.w * 1.9), 0, 1)),
      tt = tel ? 14 : 17,
      tn = tel ? 20 : 25,
      cor = css(c.cor, 1),
      T1 = letreiro(c.tit.length > 34 && tel ? c.tit.slice(0, 33) + '…' : c.tit, tt, 700, '#ffffff', 'liso'),
      T2 = letreiro(c.sub, tel ? 12 : 14, S.dpr < 1.5 ? 700 : 500, '#d3d5f2', 'liso'),
      T3 = letreiro(c.num, tn, 700, css(entre(c.cor, [255, 255, 255], 0.22), 1), 'luz'),
      w = Math.max(T1.w, T2.w, T3.w - 18, 120) + 10,
      topo = tel ? 128 : 172,
      base = tel ? p.y + p.h / 2 - 40 : S.H - 190,
      lado = n.sx + 40 + w < p.w - 8 ? 1 : n.sx - 40 - w > 8 ? -1 : n.sx < p.w / 2 ? 1 : -1,
      ex = n.sx + lado * 36,
      px = v => Math.round(v * S.dpr) / S.dpr,
      ey = px(prende(n.sy - 62, topo, base)),
      x0 = px(prende(lado > 0 ? ex : ex - w, 8, Math.max(8, p.w - w - 8))),
      sobra = lado > 0 ? x0 : x0 + w,
      alto = tt + tn + 42;
    S.caixa = [x0 - 6, ey - tt - 16, w + 12, alto + 6];
    g.globalCompositeOperation = 'source-over';
    // fundo suave, para se ler por cima do brilho
    const f = g.createLinearGradient(x0, 0, x0 + w, 0);
    f.addColorStop(lado > 0 ? 0 : 1, 'rgba(6,5,22,.90)');
    f.addColorStop(lado > 0 ? 1 : 0, 'rgba(6,5,22,.44)');
    g.globalAlpha = a * abre;
    g.fillStyle = f;
    g.fillRect(lado > 0 ? x0 : x0 + w * (1 - abre), ey - tt - 12, w * abre, alto);
    // linha do jogo até ao texto
    g.globalAlpha = a;
    g.strokeStyle = cor;
    g.lineWidth = 1.5;
    g.beginPath();
    g.moveTo(n.sx + lado * 11, n.sy - 11);
    g.lineTo(mistura(n.sx + lado * 11, sobra, abre), mistura(n.sy - 11, ey, abre));
    g.stroke();
    if (abre > 0.6) {
      const l = w * suave((abre - 0.6) / 0.4);
      g.fillStyle = cor;
      g.fillRect(lado > 0 ? x0 : x0 + w - l, ey, l, Math.max(1, Math.round(1.5 * S.dpr)) / S.dpr);
    }
    // mira no jogo
    const v = quieto ? 0 : tm / 420;
    arcos(n.sx, n.sy, 15 + 9 * (1 - abre), v, 3, 1.25);
    poe(T1, x0 + 3, ey - 3 - T1.h / 2 - tt / 2, escreve(260, T1));
    poe(T2, x0 + 3, ey + 13 - T2.h / 2, escreve(620, T2));
    poe(T3, x0 + 8 - T3.m, ey + 21 + tn / 2 - T3.h / 2, escreve(900, T3));
    g.globalAlpha = 1;
  }

  // ---------------------------------------------------------------- sem WebGL2: tudo em 2D
  function pinta2D(tm) {
    const e = S.dpr,
      p = palco(),
      pl = suave(S.plano),
      N = nivel();
    g.setTransform(1, 0, 0, 1, 0, 0);
    g.globalCompositeOperation = 'copy';
    g.globalAlpha = 1;
    g.drawImage(fundo, 0, 0);
    g.globalCompositeOperation = 'source-over';
    g.setTransform(e, 0, 0, e, 0, 0);
    g.lineCap = 'round';
    g.lineJoin = 'round';
    lente();
    // estrelas
    g.fillStyle = '#dfe9f5';
    for (let i = 0; i < N.estrelas; i++) {
      const s = ESTRELAS[i],
        X = s[0] * cY - s[2] * sY,
        Z = s[0] * sY + s[2] * cY,
        f = -(s[1] * sP + Z * cP);
      if (f < 0.15) continue;
      const x = p.x + (640 * X) / f,
        y = p.y - (640 * (s[1] * cP - Z * sP)) / f;
      if (x < 0 || y < 0 || x > S.W || y > S.H) continue;
      g.globalAlpha = s[4] * (1 - pl * 0.4);
      g.fillRect(x, y, s[3], s[3]);
    }
    S.nos.forEach(n => {
      if (n.vida > 0.01) projecta(n, n.x, n.y, n.z);
    });
    // o mundo: anéis do tempo que falta, quentes junto ao centro e frios ao longe
    g.lineWidth = fino(1.2);
    [1, 3, 6, 12, 24].forEach((h, i) => {
      g.strokeStyle = css(entre([255, 107, 140], [77, 148, 255], i / 4), 1);
      anelDisco(raio(h), 0, 0.5);
    });
    g.strokeStyle = '#ffbd4d';
    g.lineWidth = 1.6;
    anelDisco(raio(0), 0, 0.7);
    if (pl < 0.98) {
      g.strokeStyle = '#8fa3bd';
      g.lineWidth = fino(1);
      anelDisco(176, -40, 0.1 * (1 - pl));
      anelDisco(122, -104, 0.12 * (1 - pl));
      anelDisco(60, -158, 0.12 * (1 - pl));
    }
    const ord = S.nos.filter(n => n.vida > 0.01).sort((a, b) => a.d - b.d),
      tras = n => n.Z < 0;
    fios(tm, true);
    ord.forEach(n => {
      if (tras(n) && n.tipo !== 'centro') desenhaNo(n, tm);
    });
    montanha(tm, pl);
    fios(tm, false);
    ord.forEach(n => {
      if (!tras(n) || n.tipo === 'centro') desenhaNo(n, tm);
    });
    cometas(tm);
    ondas(tm);
    rotulos(tm);
    legendaDeCinema(tm);
  }

  function montanha(tm, pl) {
    const X = [],
      salto = nivel().curvas,
      curvas = salto > 1 ? CURVAS.filter((c, i) => (CURVAS.length - 1 - i) % salto === 0 || !i) : CURVAS,
      N = curvas.length;
    curvas.forEach((c, i) => {
      const o = {l: 1e9, r: -1e9, ly: 0, ry: 0, q: new Float32Array((PTS + 1) * 3)};
      const y = c.y * (1 - pl * 0.999);
      for (let k = 0; k <= PTS; k++) {
        projecta(T, c.p[k * 2], y, c.p[k * 2 + 1]);
        o.q[k * 3] = T.sx;
        o.q[k * 3 + 1] = T.sy;
        o.q[k * 3 + 2] = T.Z;
        if (k < PTS && T.sx < o.l) {
          o.l = T.sx;
          o.ly = T.sy;
          o.kl = k;
        }
        if (k < PTS && T.sx > o.r) {
          o.r = T.sx;
          o.ry = T.sy;
          o.kr = k;
        }
      }
      X[i] = o;
    });
    if (pl < 0.9) {
      g.beginPath();
      for (let i = N - 1; i >= 0; i--) {
        if (i === N - 1) g.moveTo(X[i].l, X[i].ly);
        else g.lineTo(X[i].l, X[i].ly);
      }
      const pe = X[0],
        lado = pe.q[((pe.kl + 1) % PTS) * 3 + 2] > pe.q[((pe.kl + PTS - 1) % PTS) * 3 + 2] ? 1 : PTS - 1;
      for (let k = pe.kl, n = 0; k !== pe.kr && n < PTS; k = (k + lado) % PTS, n++) g.lineTo(pe.q[k * 3], pe.q[k * 3 + 1]);
      for (let i = 0; i < N; i++) g.lineTo(X[i].r, X[i].ry);
      g.closePath();
      const a = X[N - 1].ly,
        b = Math.max(X[0].ly, X[0].ry) + (60 * X[0].r) / 900;
      let f = 'rgba(9,14,38,.84)';
      if (salto < 2) {
        f = g.createLinearGradient(0, a, 0, b);
        f.addColorStop(0, 'rgba(54,44,78,.96)');
        f.addColorStop(0.3, 'rgba(18,24,58,.93)');
        f.addColorStop(0.72, 'rgba(8,16,40,.76)');
        f.addColorStop(1, 'rgba(6,10,28,0)');
      }
      g.globalAlpha = 1 - pl;
      g.fillStyle = f;
      g.fill();
    }
    const foco = S.foco ? 0.55 : 1;
    curvas.forEach((c, i) => {
      let luz = 0,
        lc = null;
      S.bandas.forEach(b => {
        const y = ((tm - b.t0) / 1700) * (ALT + 40) - 20,
          v = Math.exp(-Math.pow((c.y - y) / 17, 2));
        if (v > luz) {
          luz = v;
          lc = b.cor;
        }
      });
      const o = X[i].q;
      for (let lado = salto > 1 && pl < 0.5 ? 1 : 0; lado < 2; lado++) {
        g.beginPath();
        let pena = false;
        for (let k = 0; k < PTS; k++) {
          const fr = (o[k * 3 + 2] + o[k * 3 + 5]) / 2 >= 0;
          if (fr === !!lado) {
            if (!pena) g.moveTo(o[k * 3], o[k * 3 + 1]);
            g.lineTo(o[k * 3 + 3], o[k * 3 + 4]);
            pena = true;
          } else pena = false;
        }
        const mestra = i % 4 === 0, // uma curva em cada quatro é mais forte, como num mapa
          base = (lado ? (mestra ? 1 : 0.74) : mistura(0.16, 0.7, pl)) * (0.72 + (0.28 * i) / N) * foco;
        g.globalAlpha = Math.min(1, base + luz * (lado ? 0.8 : 0.4));
        g.strokeStyle = luz > 0.25 ? css(lc, 1) : css(c.cor, 1);
        g.lineWidth = luz > 0.25 ? 1 + luz * 1.2 : mestra && lado ? 1.7 : fino(1);
        g.stroke();
      }
    });
  }

  function fios(tm, atras) {
    const foco = l => (S.foco ? (S.sel === l.a || S.sel === l.b || S.sobre === l.a || S.sobre === l.b ? 3.2 : 0.16) : 1),
      m = {}, // linhas com a mesma cor e a mesma força fazem-se de uma vez: poupa centenas de traços
      junta = (l, cor, a, w, sobe) => {
        if ((l.a.Z + l.b.Z) / 2 < 0 !== atras) return;
        const al = Math.min(0.85, a * Math.min(l.a.vida, l.b.vida) * foco(l));
        if (al < 0.012) return;
        const f = Math.max(1, Math.round(al * 16)),
          k = cor + w + '|' + f;
        (m[k] || (m[k] = {cor: cor, a: f / 16, w: w, l: []})).l.push([l, sobe]);
      };
    S.din.forEach(n => {
      if (n.tipo === 'jogo' && n.hub && (n.f === 'por começar' || n.f === 'em curso' || S.plano > 0.5))
        junta({a: n, b: n.hub}, css(n.tom, 1), n.f === 'por começar' ? 0.42 : 0.2, 1);
    });
    if (nivel().decisoes || S.foco) S.fios.forEach(l => junta(l, css(l.a.tom, 1), l.forte ? 0.34 : 0.12, 0.9, 20));
    S.circuito.forEach(l => junta(l, css(l.a.tom, 1), 0.5, 1.2, 12));
    Object.keys(m).forEach(k => {
      const o = m[k];
      g.globalAlpha = o.a;
      g.strokeStyle = o.cor;
      g.lineWidth = fino(o.w);
      g.beginPath();
      o.l.forEach(x => {
        const l = x[0];
        g.moveTo(l.a.sx, l.a.sy);
        if (x[1] == null) g.lineTo(l.b.sx, l.b.sy);
        else
          for (let i = 1; i <= 12; i++) {
            curva(l.a, l.b, x[1], i / 12, T);
            g.lineTo(T.sx, T.sy);
          }
      });
      g.stroke();
    });
  }

  function desenhaNo(n, tm) {
    const a = some(n) * prende(0.62 + (n.fundo + 420) / 1500, 0.5, 1),
      s = n.s,
      x = n.sx,
      y = n.sy,
      q_ = prende(n.calor, 0, 1.2);
    if (a < 0.02 || x < -80 || y < -80 || x > S.W + 80 || y > S.H + 80) return;
    if (n.tipo === 'jogo') {
      const base = (3.4 + Math.sqrt(Math.min(n.j.n, 16)) * 0.95) * prende(s, 0.45, 2.4),
        corre = n.f === 'em curso';
      g.globalCompositeOperation = 'lighter';
      if (n.f === 'por começar' || corre) {
        g.globalAlpha = a * (corre ? 1 : mistura(1, 0.72, prende(n.h / 24, 0, 1)) * S.cheio);
        carimba(brilho(n.tom, base * 2.9), x, y);
        g.globalCompositeOperation = 'source-over';
        if (corre) {
          // o arco verde é o tempo jogado
          const f = Math.round(prende((-n.h * 60) / 115, 0, 1) * 40),
            r = meio(base * 1.55 + 2);
          g.globalAlpha = a;
          carimba(
            selo('c' + r + '|' + f, r + 2, c => {
              roda_(c, r, 'rgba(64,240,160,.3)', 1.5);
              if (f) roda_(c, r, '#40f0a0', 1.5, -Math.PI / 2, -Math.PI / 2 + (f / 40) * TAU);
            }),
            x,
            y
          );
        }
      } else {
        const dado = n.f === 'com resultado',
          r = meio(Math.max(1.7, base * 0.52)),
          cor = dado ? '#40f0a0' : css(grosso(entre(n.tom, [159, 176, 196], 0.5)), 1);
        g.globalCompositeOperation = 'source-over';
        g.globalAlpha = a * (dado ? 0.8 : 0.55);
        carimba(
          selo('r' + cor + r, r + 2, c => {
            if (dado) bola(c, r, 'rgba(64,240,160,.5)');
            roda_(c, r, cor, 1.1);
          }),
          x,
          y
        );
      }
      if (q_ > 0.03 && n.cor) {
        g.globalCompositeOperation = 'lighter';
        g.globalAlpha = Math.min(1, a * q_);
        carimba(brilho(n.cor, base * (2.6 + q_ * 2.8)), x, y);
      }
    } else if (n.tipo === 'pais') {
      const r = meio((3.6 + Math.sqrt(n.p ? n.p.n : 1) * 1.5) * prende(s, 0.55, 1.8)),
        cor = css(grosso(n.tom), 1);
      g.globalCompositeOperation = 'source-over';
      g.globalAlpha = a;
      carimba(
        selo('p' + cor + r, r + 2, c => {
          bola(c, r, 'rgba(8,8,30,.7)');
          roda_(c, r, cor, 1.4);
        }),
        x,
        y
      );
      if (nivel().curvas < 2) {
        // três arcos a rodar, um planeta por país
        g.globalAlpha = a * 0.55;
        g.strokeStyle = cor;
        g.lineWidth = 1;
        arcos(x, y, r + 3.6 * prende(s, 0.7, 1.5), calmo.matches ? 0 : (tm / 1000) * (n.fase > 0.5 ? 0.7 : -0.7) + n.fase * TAU, 3, 1.2);
      }
      if (q_ > 0.03 && n.cor) {
        g.globalAlpha = a * q_ * 0.8;
        g.strokeStyle = css(n.cor, 1);
        g.lineWidth = 1;
        arcos(x, y, r + 7, 0, 1, TAU);
      }
    } else maquina(n, tm, a, prende(s, 0.74, 1.7), q_);
    g.globalCompositeOperation = 'source-over';
    if (n === S.sel) mira(n, tm);
  }
  // Marca do que está escolhido
  function mira(n, tm) {
    if (n.vida < 0.05) return;
    const s = prende(n.s, 0.8, 1.6),
      r = (n.tipo === 'centro' ? 30 : n.def ? 21 : 13) * s,
      v = calmo.matches ? 0 : tm / 1000;
    g.globalAlpha = 1;
    g.strokeStyle = '#ffd98a';
    g.lineWidth = 1.6;
    arcos(n.sx, n.sy, r, 0.35 + v * 0.6, 4, 0.86);
    g.lineWidth = 1;
    g.globalAlpha = 0.7;
    arcos(n.sx, n.sy, r + 7, -v * 1.1, 3, 0.7);
  }

  function maquina(n, tm, a, s, q_) {
    const x = n.sx,
      y = n.sy,
      t = tm / 1000,
      cor = grosso(q_ > 0.08 && n.cor ? n.cor : n.tom),
      roda = calmo.matches ? 0 : t,
      passo_ = (v, lados, n) => ((Math.floor((v / (TAU / lados)) * n) % n) + n) % n, // volta em «n» passos entre dois vértices
      luz = (r, c, f) => {
        g.globalCompositeOperation = 'lighter';
        g.globalAlpha = Math.min(1, a * f);
        carimba(brilho(c, r), x, y);
        g.globalCompositeOperation = 'source-over';
      };
    if (n.tipo === 'centro') {
      const r = Math.round((58 * s * (1 + q_ * 0.35)) / 6) * 6;
      giroscopio(tm, n, a);
      g.globalCompositeOperation = 'lighter';
      g.globalAlpha = a;
      carimba(
        selo('cume' + r, r * 1.5, c => {
          const halo = (R, k, f) => {
            const l = c.createRadialGradient(0, 0, 0, 0, 0, R),
              w = k.map(v => Math.min(255, v + 90));
            l.addColorStop(0, css(w, f));
            l.addColorStop(0.13, css(w, 0.95 * f));
            l.addColorStop(0.2, css(k, 0.55 * f));
            l.addColorStop(0.42, css(k, 0.16 * f));
            l.addColorStop(1, css(k, 0));
            bola(c, R, l);
          };
          c.globalCompositeOperation = 'lighter';
          halo(r * 1.5, COR.ouro, 0.6);
          halo(r * 0.62, COR.marmore, 1);
          for (let k = 0; k < 8; k++) {
            const w = (k * Math.PI) / 4,
              l = r * (k % 2 ? 0.5 : 0.98),
              f = c.createLinearGradient(0, 0, Math.cos(w) * l, Math.sin(w) * l);
            f.addColorStop(0, 'rgba(255,233,184,.85)');
            f.addColorStop(1, 'rgba(255,233,184,0)');
            c.strokeStyle = f;
            c.lineWidth = k % 2 ? 1 : 1.6;
            c.beginPath();
            c.moveTo(0, 0);
            c.lineTo(Math.cos(w) * l, Math.sin(w) * l);
            c.stroke();
          }
        }),
        x,
        y
      );
      g.globalCompositeOperation = 'source-over';
      return;
    }
    const e = n.est || {};
    if (n.tipo === 'fonte') {
      const r = meio(9 * s),
        k = passo_(n.giro, 6, 12);
      luz(r * (1.4 + q_), cor, 0.8);
      g.globalAlpha = a;
      carimba(
        selo('f' + cor + r + '|' + k, r + 2, c => {
          c.beginPath();
          for (let i = 0; i < 6; i++) {
            const w = (i * TAU) / 6 + Math.PI / 6 + (k * TAU) / 72;
            c.lineTo(Math.cos(w) * r, Math.sin(w) * r);
          }
          c.closePath();
          c.fillStyle = 'rgba(8,8,30,.8)';
          c.fill();
          c.strokeStyle = css(cor, 1);
          c.lineWidth = 1.6;
          c.lineJoin = 'round';
          c.stroke();
        }),
        x,
        y
      );
    } else if (n.tipo === 'robo') {
      const r = meio(9.5 * s),
        tom = e.mau ? COR.erro : grosso(n.tom),
        k = passo_(roda * (e.trabalha ? 3 : 0.5), 4, 12);
      if (q_ > 0.08 && n.cor) luz(r * (1.4 + q_), cor, q_);
      g.globalAlpha = a;
      carimba(
        selo('o' + tom + r + '|' + k, r + 2, c => {
          bola(c, r, 'rgba(8,8,30,.8)');
          roda_(c, r, css(tom, 0.8), 1.4);
          // o núcleo roda; depressa, se estiver a trabalhar
          c.beginPath();
          for (let i = 0; i < 4; i++) {
            const w = (i * TAU) / 4 + (k * TAU) / 48;
            c.lineTo(Math.cos(w) * r * 0.46, Math.sin(w) * r * 0.46);
          }
          c.fillStyle = css(entre(tom, [255, 255, 255], 0.45), 1);
          c.fill();
        }),
        x,
        y
      );
      volta(x, y, r, e, a, t);
    } else {
      const r = meio(6.5 * s),
        k = passo_(n.giro * 0.6, 6, 12);
      luz(r * (2.5 + q_), cor, 0.95);
      // átomo: as órbitas rodam e cada eletrão corre na sua
      g.globalAlpha = a;
      carimba(
        selo('a' + cor + r + '|' + k, r * 2.15 + 2, c => {
          c.strokeStyle = css(entre(cor, [255, 255, 255], 0.25), 0.8);
          c.lineWidth = 1.2;
          for (let i = 0; i < 3; i++) {
            c.beginPath();
            c.ellipse(0, 0, r * 2.15, r * 0.82, (i * Math.PI) / 3 + (k * TAU) / 72, 0, TAU);
            c.stroke();
          }
          bola(c, r * 0.42, css(entre(cor, [255, 255, 255], 0.75), 1));
        }),
        x,
        y
      );
      const ponto = selo('e', 3, c => bola(c, 1.6, '#fff'));
      for (let i = 0; i < 3; i++) {
        const w = (i * Math.PI) / 3 + n.giro * 0.6,
          u = roda * (1.6 + i * 0.45) + i * 2.1,
          ex = Math.cos(u) * r * 2.15,
          ey = Math.sin(u) * r * 0.82;
        carimba(ponto, x + ex * Math.cos(w) - ey * Math.sin(w), y + ex * Math.sin(w) + ey * Math.cos(w));
      }
      if (e.volta != null) volta(x, y, r * 2.5, e, a, t);
    }
  }
  // Três aros a rodar à volta do cume, como uma esfera armilar
  const AROS = [
    {r: 31, cor: [84, 220, 255], inc: 0.5, v: 0.55},
    {r: 41, cor: [255, 92, 172], inc: 1.12, v: -0.42},
    {r: 52, cor: [255, 205, 84], inc: 1.75, v: 0.31}
  ];
  function giroscopio(tm, n, a) {
    const t = calmo.matches ? 0 : tm / 1000;
    g.globalCompositeOperation = 'lighter';
    AROS.forEach((o, i) => {
      const w = t * o.v + i * 2,
        inc = o.inc + 0.22 * Math.sin(t * 0.37 + i * 2.1),
        cw = Math.cos(w),
        sw = Math.sin(w),
        ci = Math.cos(inc),
        si = Math.sin(inc),
        u0 = t * (1.1 + i * 0.3) * (i % 2 ? -1 : 1);
      g.beginPath();
      for (let k = 0; k <= 56; k++) {
        const u = u0 + (k / 56) * 5.35,
          c = Math.cos(u) * o.r,
          q = Math.sin(u) * o.r;
        projecta(T, n.x + c * cw - q * sw * ci, n.y + q * si * (1 - S.plano), n.z + c * sw + q * cw * ci);
        if (k) g.lineTo(T.sx, T.sy);
        else g.moveTo(T.sx, T.sy);
      }
      g.strokeStyle = css(o.cor, 1);
      g.globalAlpha = a * 0.95;
      g.lineWidth = 1.5;
      g.stroke();
      g.globalAlpha = a;
      g.fillStyle = '#fff';
      g.beginPath();
      g.arc(T.sx, T.sy, 2.1, 0, TAU);
      g.fill();
    });
    g.globalCompositeOperation = 'source-over';
  }
  // Anel de um robô: a volta completa é o tempo entre dois ciclos; os três arcos só rodam enquanto trabalha
  function volta(x, y, r, e, a, t) {
    if (e.volta != null) {
      g.globalAlpha = a;
      g.strokeStyle = e.mau ? '#ff5460' : '#ffd678';
      g.lineWidth = 2;
      g.beginPath();
      g.arc(x, y, r + 3.5, -Math.PI / 2, -Math.PI / 2 + e.volta * TAU);
      g.stroke();
    }
    if (e.trabalha) {
      g.globalAlpha = a;
      g.strokeStyle = '#40f0a0';
      g.lineWidth = 1.8;
      arcos(x, y, r + 7.5, calmo.matches ? 0 : t * 2.4, 3, 1.1);
    }
  }

  // Onde vai a cabeça de um cometa: arranca devagar, acelera e trava ao chegar
  const cabeca = (c, tm) => {
    const u = prende((tm - c.t0) / c.dur, 0, 1);
    return u < 0.5 ? 2 * u * u : 1 - Math.pow(-2 * u + 2, 2) / 2;
  };
  function chegadas(tm) {
    const fim = [];
    S.cometas = S.cometas.filter(c => tm - c.t0 < c.dur || (fim.push(c), false));
    fim.forEach(c => c.fim && c.fim(c));
    S.choques = S.choques.filter(c => tm - c.t0 < 3400);
    S.bandas = S.bandas.filter(b => tm - b.t0 < 2400);
    S.ondas = S.ondas.filter(o => tm - o.t0 < 900);
  }
  function cometas(tm) {
    g.globalCompositeOperation = 'lighter';
    S.cometas.forEach(c => {
      const h = cabeca(c, tm),
        n = nivel().cauda,
        l = 0.26,
        foc = S.foco && !S.foco.has(c.b) && !S.foco.has(c.a) ? 0.2 : 1;
      let ant = curva(c.a, c.b, c.sobe, h, B1),
        out = B2;
      const px = ant.sx,
        py = ant.sy,
        ps = prende(ant.s, 0.6, 2);
      g.strokeStyle = css(c.cor, 1);
      for (let k = 1; k <= n; k++) {
        const v = h - (l * k) / n;
        if (v <= 0) break;
        const p = curva(c.a, c.b, c.sobe, v, out),
          f = 1 - k / n;
        g.globalAlpha = foc * f * f * (0.45 + c.forca * 0.55);
        g.lineWidth = (1 + c.forca * 2.2) * f * ps + 0.4;
        g.beginPath();
        g.moveTo(ant.sx, ant.sy);
        g.lineTo(p.sx, p.sy);
        g.stroke();
        out = ant;
        ant = p;
      }
      g.globalAlpha = foc;
      carimba(brilho(c.cor, (5 + c.forca * 8) * ps), px, py);
    });
    g.globalCompositeOperation = 'source-over';
  }
  function ondas(tm) {
    S.ondas.forEach(o => {
      const u = prende((tm - o.t0) / 900, 0, 1), // pode ter nascido depois da hora deste quadro
        r = (5 + u * (15 + o.f * 20)) * prende(o.n.s, 0.6, 1.8);
      g.globalAlpha = Math.pow(1 - u, 1.6) * o.n.vida;
      g.strokeStyle = css(o.cor, 1);
      g.lineWidth = 1.7 * (1 - u) + 0.4;
      g.beginPath();
      g.arc(o.n.sx, o.n.sy, r, 0, TAU);
      g.stroke();
    });
  }

  let zonasDe = -1e9,
    zonasR = []; // os nomes nunca ficam por baixo do título, dos botões ou do rodapé
  function zonas(tm) {
    if (tm - zonasDe > 700) {
      zonasDe = tm;
      zonasR = ['.topo h1', '#estado', '.cmd', '.pe', S.W < 820 ? '.painel' : '']
        .map(q => q && document.querySelector(q))
        .filter(Boolean)
        .map(e => e.getBoundingClientRect())
        .filter(r => r.width)
        .map(r => [r.left - 6, r.top - 4, r.width + 12, r.height + 8]);
    }
    return zonasR;
  }
  function rotulos(tm) {
    const L = [],
      perto = cam.dist < 520,
      tel = S.W < 820,
      p = palco();
    S.nos.forEach(n => {
      n.quero = false;
      if (n.vida < 0.3 || n.sx < 0 || n.sx > p.w || n.sy < 0 || n.sy > S.H - 60) return;
      const em = S.foco && S.foco.has(n);
      let pr = 0;
      if (n === S.sel || n === S.sobre) pr = 1000;
      else if (S.foco && !em) pr = 0;
      else if (n.def) pr = 300 + (n.tipo === 'cerebro' ? 30 : n.tipo === 'robo' ? 20 : 0) + n.d * 0.05;
      else if (n.tipo === 'pais') pr = 100 + (n.p ? n.p.n * 9 : 0) + n.d * 0.12 + n.calor * 60;
      else if (em) pr = 160 + n.d * 0.05;
      else if (n.calor > 0.4) pr = 90 + n.calor * 40;
      else if (perto && n.s > 1.6) pr = 20 + n.d * 0.1;
      if (pr > 0) L.push([pr, n]);
    });
    L.sort((a, b) => b[0] - a[0]);
    const R = zonas(tm).slice();
    if (S.caixa) R.push(S.caixa);
    S.nos.forEach(n => {
      if (n.def && n.vida > 0.3 && n !== S.sel) {
        const m = (n.tipo === 'centro' ? 13 : 8) * prende(n.s, 0.8, 1.5);
        R.push([n.sx - m, n.sy - m, 2 * m, 2 * m]);
      }
    });
    const livre = (x, y, w, h) => {
      for (let i = 0; i < R.length; i++) {
        const r = R[i];
        if (x < r[0] + r[2] && x + w > r[0] && y < r[1] + r[3] && y + h > r[1]) return false;
      }
      return true;
    };
    const max = tel ? 26 : nivel().nomes,
      largo = S.dpr < 1.5; // com um só píxel por ponto, letras maiores e cheias: as finas desaparecem
    let k = 0;
    L.forEach(o => {
      const n = o[1];
      if (k >= max && o[0] < 300) return;
      const grande = n === S.sel || n === S.sobre;
      let tam = n.def ? (tel ? 12 : 14) : n.tipo === 'pais' ? (tel ? 11.5 : 13) : tel ? 12 : 13,
        txt = n.nome,
        cor =
          n.tipo === 'pais'
            ? css(
                entre(n.tom, [235, 240, 255], 0.45).map(x => x & 0xf0),
                1
              )
            : '#f4f3ff';
      if (n.tipo === 'pais' && n.p && n.p.n > 1) txt += ' ' + n.p.n;
      if (n.tipo === 'centro') {
        cor = '#ffe6b0';
        tam += 2;
      }
      if (grande) tam += 1;
      const cabe = tel ? 24 : 34;
      if (txt.length > cabe && !grande) txt = txt.slice(0, cabe - 1) + '…';
      const c = letreiro(txt, tam, n.def || grande || largo ? 700 : 500, cor),
        dy = (n.tipo === 'centro' ? -46 : n.def ? 15 : 9) * prende(n.s, 0.8, 1.5),
        x0 = n.sx - c.w / 2;
      const lado = l =>
        n.tipo === 'centro'
          ? [x0, n.sy + dy - c.h / 2]
          : l === 1
            ? [x0, n.sy - dy - c.h + 5]
            : l === 2
              ? [n.sx + dy - 5, n.sy - c.h / 2]
              : l === 3
                ? [n.sx - dy + 5 - c.w, n.sy - c.h / 2]
                : [x0, n.sy + dy - 4]; // por baixo, por cima, à direita, à esquerda
      const serve = q => q[0] > -4 && q[0] + c.w < p.w + 4 && livre(q[0] + 4, q[1] + 5, c.w - 8, c.h - 10); // nem cortado, nem por cima de outro
      let l = n.lado || 0,
        q = lado(l);
      if (!grande && !serve(q)) {
        if (!n.def || n.tipo === 'centro') return;
        l = [0, 1, 2, 3].find(i => i !== l && serve(lado(i)));
        if (l === undefined) return;
        n.lado = l;
        n.rot = 0;
        q = lado(l);
      }
      const x = q[0],
        y = q[1];
      R.push([x + 4, y + 5, c.w - 8, c.h - 10]);
      n.quero = true;
      n.lx = x;
      n.ly = y;
      n.ox = x - n.sx;
      n.oy = y - n.sy;
      n.lc = c;
      k++;
    });
    S.nos.forEach(n => {
      n.rot += ((n.quero ? 1 : 0) - n.rot) * (S.kr || 0.2);
      if (n.rot < 0.04 || !n.lc) return;
      if (!n.quero) {
        n.lx = n.sx + n.ox;
        n.ly = n.sy + n.oy;
      }
      g.globalAlpha =
        n.rot *
        n.vida *
        (n === S.sel || n === S.sobre
          ? 1
          : emGL()
            ? 1 - 0.72 * n.tapa
            : n.def
              ? S.plano > 0.5 || S.sel
                ? 1
                : prende(1 + n.fundo / 150, 0.42, 1)
              : prende(0.8 + n.fundo / 900, 0.5, 1));
      poe(n.lc, n.lx, n.ly);
    });
    // horas nos anéis, do lado de quem olha
    if (!S.foco)
      [1, 3, 6, 12, 24].forEach(h => {
        const w = Math.PI / 2 - 0.62,
          r = raio(h),
          wx = Math.cos(w) * r,
          wz = Math.sin(w) * r;
        projecta(T, wx * cY + wz * sY, 0, -wx * sY + wz * cY);
        T.x = 0;
        if (T.sx > p.w - 10 || T.sy > S.H - 120) return;
        const c = letreiro(h + ' h', tel ? 11.5 : 13, 700, '#c8c4ff'),
          x = T.sx - c.w / 2,
          y = T.sy - c.h / 2;
        if (!livre(x, y, c.w, c.h)) return;
        g.globalAlpha = 0.95;
        poe(c, x, y);
      });
    S.frases = S.frases.filter(f => tm - f.t0 < 1700);
    S.frases.forEach(f => {
      const u = prende((tm - f.t0) / 1700, 0, 1),
        k = S.frases.filter(o => o.n === f.n && o.t0 > f.t0).length;
      f.sobe = (f.sobe || 0) + (k * 16 - (f.sobe || 0)) * 0.25;
      const c = letreiro(f.txt, tel ? 13 : 14, 700, css(entre(f.cor, [255, 255, 255], 0.2), 1));
      const x = f.n.sx - c.w / 2,
        y = f.n.sy - 30 - f.sobe - u * 14 - c.h / 2;
      if (f.desvio == null) {
        // nasce acima do primeiro nome que lhe calhar no caminho
        f.desvio = 0;
        while (f.desvio < 60 && !livre(x, y - f.desvio, c.w, c.h)) f.desvio += 12;
      }
      g.globalAlpha = Math.min(1, (1 - u) * 2) * f.n.vida;
      poe(c, x, y - f.desvio);
    });
    g.globalAlpha = 1;
  }

  // ---------------------------------------------------------------- linha do tempo
  let barras = null;
  const largFita = {w: 0, h: 0},
    exacto = new Map(); // tamanho de cada tela em píxeis do ecrã, dito pelo navegador
  const xDe = t => {
    const a = S.ref - HORAS_ATRAS * H;
    return ((t - a) / ((HORAS_ATRAS + HORAS_FRENTE) * H)) * largFita.w;
  };
  function fazFita() {
    const r = fita.getBoundingClientRect(),
      e = S.dpr,
      t0 = exacto.get(fita);
    fita.width = t0 ? t0[0] : Math.round(r.width * e);
    fita.height = t0 ? t0[1] : Math.round(r.height * e);
    largFita.w = fita.width / e;
    largFita.h = fita.height / e;
    S.ref = relogio();
    fitaDe = '';
    barras = document.createElement('canvas');
    barras.width = fita.width;
    barras.height = fita.height;
    const x = barras.getContext('2d');
    x.scale(e, e);
    const w = largFita.w,
      px = v => Math.round(v * e) / e, // barras e riscos começam e acabam em píxeis inteiros
      h = px(largFita.h - 16),
      passo_ = 15 * MIN,
      n = (HORAS_ATRAS + HORAS_FRENTE) * 4,
      ini = S.ref - HORAS_ATRAS * H,
      C = [],
      ord = ['golos', 'resultado', 'decisao', 'alerta', 'jogo', 'robo'];
    for (let i = 0; i < n; i++) C.push({});
    let max = 1;
    S.E.forEach(v => {
      if (!S.grupos[v.g]) return;
      const i = Math.floor((v.t - ini) / passo_);
      if (i < 0 || i >= n) return;
      const c = C[i];
      c[v.g] = (c[v.g] || 0) + 1;
      c.s = (c.s || 0) + 1;
      if (c.s > max) max = c.s;
    });
    const lw = w / n;
    C.forEach((c, i) => {
      if (!c.s) return;
      const alto = Math.sqrt(c.s / max) * (h - 4),
        fut = ini + i * passo_ > S.ref;
      let y = h;
      ord.forEach(k => {
        if (!c[k]) return;
        const a = (alto * c[k]) / c.s,
          x0 = px(i * lw),
          y1 = px(y);
        y -= a;
        x.globalAlpha = fut ? 0.38 : 0.92;
        x.fillStyle = css(COR[k], 1);
        x.fillRect(
          x0,
          Math.min(px(y), y1 - 1 / e),
          Math.max(1 / e, px((i + 1) * lw) - x0 - Math.max(1, Math.round(e * 0.8)) / e),
          Math.max(1 / e, y1 - px(y))
        );
      });
    });
    x.globalAlpha = 1;
    x.fillStyle = 'rgba(160,196,228,.3)';
    x.fillRect(0, h, w, 1);
    x.font = (e < 1.5 ? '700 12px' : '500 11px') + ' Jura, system-ui';
    x.fillStyle = '#b4b2dc';
    x.textBaseline = 'alphabetic';
    const cada = w < 520 ? 6 : 3;
    for (let t = Math.ceil(ini / H) * H; t < ini + (HORAS_ATRAS + HORAS_FRENTE) * H; t += H) {
      const hh = O.horaDe(t),
        z = Number(hh.slice(0, 2));
      if (z % cada) continue;
      const xh = px(((t - ini) / passo_) * lw);
      if (xh < 16 || xh > w - 16) continue;
      x.fillRect(xh, h, 1, 3);
      x.fillText(z + ' h', px(xh - x.measureText(z + ' h').width / 2), px(largFita.h - 2));
    }
  }
  let fitaDe = '';
  function pintaFita() {
    if (!barras) return;
    const e = S.dpr,
      px = v => Math.round(v * e) / e,
      h = px(largFita.h - 16),
      chave = [
        fita.width,
        S.ref,
        S.modo,
        px(xDe(relogio())),
        S.modo === 'rever' ? px(xDe(S.t)) : [S.fila.length > 0, S.filaDe, S.dadosAte, S.marca]
      ].join();
    if (chave === fitaDe) return; // nada mudou de sítio
    fitaDe = chave;
    q.setTransform(1, 0, 0, 1, 0, 0);
    q.clearRect(0, 0, fita.width, fita.height);
    q.drawImage(barras, 0, 0);
    q.scale(e, e);
    const xa = xDe(relogio());
    q.fillStyle = '#ffd98a';
    q.fillRect(px(xa) - 1, 0, 2, h + 2);
    if (S.modo === 'rever') {
      const x = xDe(S.t);
      q.fillStyle = 'rgba(237,240,234,.1)';
      q.fillRect(0, 0, x, h);
      q.fillStyle = '#edf0ea';
      q.fillRect(px(x) - 1, 0, 2, h + 2);
      q.beginPath();
      q.arc(x, 4, 4.5, 0, TAU);
      q.fill();
    } else if (S.fila.length) {
      const a = xDe(S.filaDe),
        b = xDe(S.dadosAte);
      q.fillStyle = 'rgba(237,240,234,.13)';
      q.fillRect(a, 0, Math.max(3, b - a), h);
      if (S.marca) {
        q.fillStyle = '#edf0ea';
        q.fillRect(px(xDe(S.marca)) - 1, 0, 2, h);
      }
    }
  }

  // ---------------------------------------------------------------- texto ao lado
  const el = (tag, o, ...f) => {
    const n = document.createElement(tag);
    Object.keys(o || {}).forEach(k => {
      if (k === 'cls') n.className = o[k];
      else if (k === 'on') n.addEventListener('click', o[k]);
      else if (k === 'cor') n.style.setProperty('--c', o[k]);
      else n.setAttribute(k, o[k]);
    });
    f.forEach(x => {
      if (x != null) n.append(x);
    });
    return n;
  };
  const nomeJogo = j => j.casa + ' – ' + j.fora;
  function linhaEv(e, curto) {
    const j = e.jogo && S.J.get(e.jogo),
      quem = !j && e.de && S.por.get(e.de),
      tit = curto || e.jogos ? e.txt : j ? nomeJogo(j) : e.foto || e.erro || !quem ? (quem ? quem.nome : e.txt) : quem.nome,
      corpo = curto ? e.det : (j || tit !== e.txt ? e.txt : '') + (e.det ? (j || tit !== e.txt ? ', ' : '') + e.det : '');
    const alvo = j ? 'j:' + j.id : e.de;
    return el(
      alvo ? 'button' : 'div',
      Object.assign({cls: 'ev', cor: css(corEv(e), 1)}, alvo ? {type: 'button', on: () => abre(alvo)} : {}),
      el('time', {}, O.horaDe(e.t)),
      el('div', {}, el('b', {}, tit), corpo ? el('span', {}, el('br'), corpo) : null)
    );
  }
  let porMostrar = [];
  function regista(e) {
    porMostrar.push(e);
    if (porMostrar.length > 24) porMostrar.splice(0, porMostrar.length - 24);
  }
  function despeja(tm) {
    if (!porMostrar.length || tm - S.ultLista < (S.modo === 'rever' ? 420 : 200)) return;
    S.ultLista = tm;
    const l = $('lista'),
      novos =
        S.modo === 'rever'
          ? porMostrar
              .sort((a, b) => a.forca - b.forca)
              .slice(-2)
              .sort((a, b) => a.t - b.t)
          : porMostrar;
    porMostrar = [];
    novos.forEach(e => l.prepend(el('li', {cls: 'novo'}, linhaEv(e))));
    while (l.children.length > 40) l.lastChild.remove();
    const e = novos[novos.length - 1],
      j = e.jogo && S.J.get(e.jogo),
      a = $('agora');
    const q2 = !j && !e.jogos && e.de && S.por.get(e.de);
    a.textContent = O.horaDe(e.t) + '  ' + (j ? nomeJogo(j) + ': ' : q2 ? q2.nome + ': ' : '') + e.txt;
    a.style.color = '';
  }
  function comeca() {
    const l = $('lista');
    l.textContent = '';
    porMostrar = [];
    O.agrupa(S.E.filter(e => e.t <= agora() && S.grupos[e.g]).slice(-40), S.J)
      .slice(-14)
      .reverse()
      .forEach(e => l.append(el('li', {}, linhaEv(e))));
  }
  const dl = (...r) => {
    const d = el('dl', {cls: 'par2'});
    r.forEach(x => {
      if (x) d.append(el('dt', {}, x[0]), el('dd', {}, x[1]));
    });
    return d;
  };
  const ligacao = (h, t) =>
    el(
      'a',
      Object.assign(
        {cls: 'liga', href: /^https/.test(h) ? h : CFG.base + h},
        CFG.base || /^https/.test(h) ? {target: '_blank', rel: 'noopener'} : {}
      ),
      t
    );
  const minus = s => s.charAt(0).toLowerCase() + s.slice(1),
    dia = t => new Date(t).toLocaleDateString('pt-PT', {timeZone: 'Europe/Lisbon'}),
    outroDia = (t, ref) => (dia(t) === dia(ref) ? '' : t > ref ? ', amanhã' : ', ontem');
  const roi = x => (x == null ? '—' : O.mais(x * 100, 1) + ' %');
  function risca(j) {
    const f = j.fam && j.fam.tot;
    if (!f || !f.s || f.s.length < 3) return null;
    const s = f.s,
      a = s[0][0],
      b = Math.max(s[s.length - 1][0], agora() / MIN),
      v = s.map(x => x[1]),
      lo = Math.min(...v) - 6,
      hi = Math.max(...v) + 6,
      X = t => (((t - a) / (b - a)) * 280).toFixed(1),
      Y = p => (50 - ((p - lo) / (hi - lo)) * 46).toFixed(1);
    let d = 'M' + X(s[0][0]) + ' ' + Y(s[0][1]);
    for (let i = 1; i < s.length; i++) d += 'H' + X(s[i][0]) + 'V' + Y(s[i][1]);
    d += 'H280';
    const n = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    n.setAttribute('viewBox', '0 0 280 54');
    n.setAttribute('class', 'risca');
    n.setAttribute('preserveAspectRatio', 'none');
    n.setAttribute('role', 'img');
    n.setAttribute('aria-label', 'Probabilidade de ' + O.mercado(f.m) + ' desde a primeira fotografia');
    const p = document.createElementNS('http://www.w3.org/2000/svg', 'path');
    p.setAttribute('d', d);
    p.setAttribute('fill', 'none');
    p.setAttribute('stroke', '#ff9a4f');
    p.setAttribute('stroke-width', '2');
    p.setAttribute('vector-effect', 'non-scaling-stroke');
    n.append(p);
    return n;
  }
  function fichaJogo(n, t) {
    const j = n.j,
      f = O.fase(j, t),
      r = [],
      ev = S.E.filter(e => e.jogo === j.id && e.t <= t).reverse(),
      frase =
        f === 'por começar'
          ? 'Começa às ' + O.horaDe(j.ko) + ', daqui a ' + O.tempo(j.ko - t) + '.'
          : f === 'em curso'
            ? 'Em curso há ' + O.tempo(t - j.ko) + '.'
            : f === 'com resultado'
              ? 'Resultado ' + j.ft[0] + '–' + j.ft[1] + (O.FONTES[j.fonte] ? ', por ' + O.FONTES[j.fonte] : '') + '.'
              : 'Já terminou. À espera de resultado há ' + O.tempo(t - j.ko - 115 * MIN) + '.';
    r.push(el('p', {cls: 'mudo'}, j.paisNome + (j.liga ? ', ' + j.liga : '')), el('p', {cls: 'frase'}, frase));
    if (f === 'com resultado') return r.concat(ev.length ? [el('h3', {}, 'O que aconteceu'), lista(ev.slice(0, 8))] : []);
    const m = [];
    if (j.fam)
      ['tot', 'ml', 'ah', 'tt_home', 'tt_away'].forEach(k => {
        const x = j.fam[k];
        if (!x || !x.odds) return;
        m.push([O.mercado(x.m), O.num(x.odds[0], 2)]);
      });
    else {
      if (j.total) m.push(['Mais de ' + String(j.total.line).replace('.', ','), O.num(j.total.over, 2)]);
      if (j.ml) m.push(['Vitória da casa', O.num(j.ml.home, 2)], ['Empate', O.num(j.ml.draw, 2)], ['Vitória de fora', O.num(j.ml.away, 2)]);
    }
    if (m.length) r.push(el('h3', {}, 'Odds da Pinnacle'), dl(...m, j.golos ? ['Golos esperados', O.num(j.golos, 2)] : null));
    const s = risca(j);
    if (s) r.push(el('p', {cls: 'mudo'}, O.mercado(j.fam.tot.m) + ', probabilidade desde a 1.ª fotografia'), s);
    const k = j.picks.filter(x => x.t <= t);
    if (k.length) {
      const u = el('ul', {cls: 'itens'});
      k.sort((a, b) => b.t - a.t)
        .slice(0, 6)
        .forEach(x =>
          u.append(
            el(
              'li',
              {},
              el(
                'button',
                {type: 'button', on: () => abre(x.de)},
                el('time', {}, O.horaDe(x.t)),
                el('span', {}, S.por.get(x.de).nome + ': ' + x.txt + (x.odd ? ' a ' + O.num(x.odd, 2) : ''))
              )
            )
          )
        );
      r.push(el('h3', {}, 'Quem está de olho'), u);
    }
    if (ev.length) r.push(el('h3', {}, 'O que mexeu'), lista(ev.filter(e => e.g !== 'decisao').slice(0, 7)));
    if (j.lab) r.push(ligacao('cross-market.html#jogos', 'Ver no Cross-Market Lab'));
    return r;
  }
  const lista = l => {
    const u = el('ol', {cls: 'itens'});
    l.forEach(e => u.append(el('li', {}, linhaEv(e, true))));
    return u;
  };
  const conta = f => {
    let n = 0;
    S.J.forEach(j => {
      if (f(j)) n++;
    });
    return n;
  };
  const FAZ = {
    recolha: 'Lê as odds da Pinnacle de 20 em 20 minutos e corre o Pensador, o Cérebro e os alertas.',
    liquidacao: 'Procura os resultados dos jogos que acabaram.',
    historico: 'Pede à OddsPapi o histórico da Pinnacle e da 1xBet.',
    testes: 'Verifica o código sempre que alguma coisa muda.',
    site: 'Põe no ar a versão nova do site.',
    pinnacle: 'As odds de todos os jogos vêm daqui.',
    oddspapi: 'Histórico de odds da Pinnacle e da 1xBet.',
    bsd: 'Dá resultados finais.',
    espn: 'Dá resultados finais.',
    sportscore: 'Dá resultados finais, sobretudo de ligas pequenas.',
    highlightly: 'Dá resultados finais, com um limite diário de pedidos.',
    telegram: 'Recebe o alerta «Under 2,5 a cair → Mais de 2,5».',
    codigo: 'Alterações ao código do projeto.',
    pensador: 'Procura quedas que costumam acertar e segue o que escolhe.',
    cerebro: 'Procura padrões que levam a acerto e confirma-os com jogos novos.',
    lab: 'Mede se um mercado antecipa os outros e corre o teste final das seis estratégias.',
    overs: 'Regista quando três ou mais linhas Over caem 10 % no mesmo jogo.',
    quedas: 'Regista jogos com várias quedas no mesmo sentido.'
  };
  function fichaMaquina(n, t) {
    const V = S.V || {},
      r = [el('p', {cls: 'frase'}, FAZ[n.id] || '')],
      ultimo = S.E.filter(e => e.t > t - 24 * H && e.t <= t),
      meus = ultimo.filter(e => e.de === n.id || e.depois === n.id).reverse();
    if (n.id === 'olimpo') {
      const f = {};
      S.J.forEach(j => {
        const x = O.fase(j, t);
        if ((x === 'à espera de resultado' && t - j.ko > 12 * H) || (x === 'com resultado' && t - j.liq > 24 * H)) return;
        f[x] = (f[x] || 0) + 1;
      });
      r[0].textContent = 'Tudo o que o goal-roi está a fazer, visto do cume.';
      r.push(
        dl(
          ['Jogos por começar', String(f['por começar'] || 0)],
          ['Em curso', String(f['em curso'] || 0)],
          ['À espera de resultado (12 h)', String(f['à espera de resultado'] || 0)],
          ['Com resultado (24 h)', String(f['com resultado'] || 0)],
          [
            'Movimentos de odds (1 h)',
            String(S.E.filter(e => (e.g === 'golos' || e.g === 'resultado') && e.t > S.dadosAte - H && e.t <= S.dadosAte).length)
          ]
        )
      );
      const u = el('ul', {cls: 'itens'});
      O.MAQUINA.filter(m => m.wf).forEach(m =>
        u.append(
          el(
            'li',
            {},
            el(
              'button',
              {type: 'button', on: () => abre(m.id)},
              el('time', {}, S.por.get(m.id).est && S.por.get(m.id).est.ultimo ? O.horaDe(S.por.get(m.id).est.ultimo) : '—'),
              el('span', {}, m.nome + ': ' + minus((S.por.get(m.id).est || {frase: ''}).frase))
            )
          )
        )
      );
      r.push(el('h3', {}, 'Robôs'), u, el('p', {cls: 'mudo'}, 'Nenhuma estratégia está validada.'), ligacao('veredito.html', 'Ver o Veredito'));
      return r;
    }
    if (n.est) {
      r.push(el('p', {cls: 'frase'}, n.est.frase));
      if (n.def.ciclo && n.est.ultimo)
        r.push(
          dl(
            ['Último arranque', O.diaHora(n.est.ultimo)],
            n.id === 'recolha' && V.counts ? ['Jogos acompanhados agora', String(V.counts.tracking)] : null,
            n.id === 'recolha' && V.counts ? ['Jogos já fechados', String(V.counts.closed)] : null
          )
        );
      if (S.ghErro) r.push(el('p', {cls: 'mudo'}, S.ghErro));
    }
    if (n.id === 'pensador' && V.thinker) {
      const a = V.thinker.follow.aposta,
        b = V.thinker.follow.indicio;
      r.push(
        dl(
          ['Nível aposta, acertos', a.wins + ' em ' + a.settled],
          ['Nível aposta, ROI', roi(a.roi)],
          ['Só indício, acertos', b.wins + ' em ' + b.settled],
          ['Só indício, ROI', roi(b.roi)]
        )
      );
    }
    if (n.id === 'cerebro' && V.brain && V.brain.hit) {
      const s = V.brain.hit.summary;
      r.push(dl(['Padrões em teste', String(s.em_teste)], ['Já avaliados', String(s.avaliados)], ['Confirmados', String(s.confirmados)]));
    }
    if (n.id === 'overs' && V.overs_altos) {
      const s = V.overs_altos.summary;
      r.push(dl(['Alertas', String(s.alerts)], ['Acertos', s.hits + ' em ' + s.settled], ['ROI', roi(s.roi)]));
    }
    if (n.id === 'lab' && S.L && S.L.teste) {
      const k = Object.values(S.L.teste.estrategias || {}),
        s = k.reduce((a, b) => a + (b.sinais || 0), 0);
      r.push(dl(['Teste final desde', O.diaHora(Date.parse(S.L.teste.desde))], ['Sinais registados', String(s)]));
    }
    if (n.id === 'quedas' && V.quedas_multiplas) {
      const p = V.quedas_multiplas.prereg || {},
        m = (p.multiples || []).filter(x => x.pl != null);
      r.push(dl(['Registos em 24 h', String(meus.length)], ['Quádruplas ganhas', m.filter(x => x.state === 'ganha').length + ' em ' + m.length]));
    }
    if (n.id === 'pinnacle')
      r.push(
        dl(['Movimentos em 24 h', String(meus.filter(e => !e.foto).length)], ['Fotografias em 24 h', String(meus.filter(e => e.foto).length)]),
        V.quota ? el('p', {cls: 'mudo'}, 'Pedidos de hoje: ' + V.quota.used + ' de ' + V.quota.cap + '.') : ''
      );
    if (n.id === 'telegram') r.push(dl(['Alertas em 24 h', String(meus.length)]));
    if (n.id === 'oddspapi') r.push(el('p', {cls: 'frase'}, (S.por.get('historico').est || {frase: ''}).frase));
    if (O.FONTES[n.id] && n.id !== 'oddspapi')
      r.push(
        dl(
          ['Resultados dados em 24 h', String(meus.filter(e => e.final).length)],
          ['Pedidos falhados em 24 h', String(meus.reduce((a, e) => a + (e.erro ? e.n : 0), 0))]
        )
      );
    const av = conta(j => t < j.ko && j.picks.some(p => p.de === n.id && p.t <= t));
    if (n.tipo === 'cerebro' && n.id !== 'lab')
      r.push(
        el(
          'p',
          {cls: 'mudo'},
          (av ? O.plural(av, 'jogo por começar', 'jogos por começar') + ' com decisão sua. ' : '') + 'São medições: nenhuma estratégia está validada.'
        )
      );
    if (meus.length) {
      const u = el('ol', {cls: 'itens'});
      meus
        .filter(e => n.id !== 'pinnacle' || !e.foto)
        .slice(0, 10)
        .forEach(e => u.append(el('li', {}, linhaEv(e, !e.jogo))));
      r.push(el('h3', {}, 'Últimas 24 horas'), u);
    }
    const url = {
      pensador: ['pinnacle.html#pensador', 'Abrir o Pensador'],
      cerebro: ['pinnacle.html#pensador', 'Abrir o Pensador'],
      overs: ['pinnacle.html#overs', 'Abrir Overs altos'],
      quedas: ['pinnacle.html#quedas', 'Abrir Quedas múltiplas'],
      lab: ['cross-market.html', 'Abrir o Cross-Market Lab'],
      liquidacao: ['pinnacle.html#liquidacao', 'Abrir a Liquidação']
    }[n.id];
    if (url) r.push(ligacao(url[0], url[1]));
    if (n.est && n.est.url) r.push(el('br'), ligacao(n.est.url, 'Ver a execução no GitHub'));
    return r;
  }
  function fichaPais(n, t) {
    const js = (n.p ? n.p.js.map(x => x.j) : []).sort((a, b) => a.ko - b.ko),
      grupo = (tit, f) => {
        const l = js.filter(j => f.includes(O.fase(j, t)));
        if (!l.length) return [];
        const u = el('ul', {cls: 'itens'});
        l.slice(0, 40).forEach(j =>
          u.append(
            el(
              'li',
              {},
              el(
                'button',
                {type: 'button', on: () => abre('j:' + j.id)},
                el('time', {}, O.horaDe(j.ko)),
                el('span', {}, nomeJogo(j) + (j.ft && t >= j.liq ? ' ' + j.ft[0] + '–' + j.ft[1] : '') + outroDia(j.ko, t))
              )
            )
          )
        );
        return [el('h3', {}, tit), u];
      };
    return [el('p', {cls: 'mudo'}, O.plural(js.length, 'jogo à vista', 'jogos à vista'))].concat(
      grupo('Em curso', ['em curso']),
      grupo('Por começar', ['por começar']),
      grupo('Já jogados', ['à espera de resultado', 'com resultado'])
    );
  }
  function ficha() {
    const n = S.sel,
      f = $('ficha');
    if (!n) return;
    const t = agora(),
      c = $('corpo'),
      y = c.scrollTop;
    S.ultFicha = performance.now();
    f.textContent = '';
    f.append(
      el('button', {type: 'button', cls: 'fechar', 'aria-label': 'Fechar', on: centra}, '×'),
      el('h2', {}, n.tipo === 'jogo' ? nomeJogo(n.j) : n.nome),
      ...(n.tipo === 'jogo' ? fichaJogo(n, t) : n.tipo === 'pais' ? fichaPais(n, t) : fichaMaquina(n, t))
    );
    c.scrollTop = y;
  }
  function mostra(qual) {
    ['lista-area', 'ficha', 'legenda'].forEach(k => {
      $(k).hidden = k !== qual;
    });
    $('ler').setAttribute('aria-expanded', String(qual === 'legenda'));
    $('corpo').scrollTop = 0;
  }
  function foca() {
    const n = S.sel || S.sobre;
    S.foco = n ? new Set([n].concat(n.liga, n.tipo === 'pais' && n.p ? n.p.js : [], n.def ? S.fios.filter(l => l.a === n).map(l => l.b) : [])) : null;
  }
  function gaveta(sim) {
    S.aberta = sim;
    document.body.classList.toggle('aberta', sim);
    $('painel').classList.toggle('aberto', sim);
    $('pega').setAttribute('aria-expanded', String(sim));
  }
  function escolhe(n) {
    S.sel = n;
    foca();
    if (n) {
      mostra('ficha');
      ficha();
    } else {
      mostra('lista-area');
      if (S.W < 820) gaveta(false);
    }
  }
  function abre(id) {
    const n = S.por.get(id);
    if (!n) return;
    if (n.vida < 0.05 && n.tipo === 'jogo') {
      n.j && ((n.x = n.ax), (n.y = n.ay), (n.z = n.az));
    }
    escolhe(n);
    if (S.W < 820) gaveta(true);
    voa(n, Math.min(cam.dist, n.tipo === 'centro' ? 760 : S.W < 820 ? 560 : 470));
  }
  function legenda() {
    const s = d => {
        const n = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
        n.setAttribute('viewBox', '0 0 22 22');
        n.setAttribute('aria-hidden', 'true');
        d.forEach(x => {
          const c = document.createElementNS('http://www.w3.org/2000/svg', x[0]);
          Object.keys(x[1]).forEach(k => c.setAttribute(k, x[1][k]));
          n.append(c);
        });
        return n;
      },
      c = (r, f, st, o) => ['circle', Object.assign({cx: 11, cy: 11, r: r, fill: f || 'none', stroke: st || 'none', 'stroke-width': 1.6}, o || {})];
    const it = (d, t) => el('li', {}, s(d), el('span', {}, t)),
      ul = (...x) => {
        const u = el('ul', {cls: 'leg'});
        u.append(...x);
        return u;
      };
    $('legenda').append(
      el(
        'button',
        {
          type: 'button',
          cls: 'fechar',
          'aria-label': 'Fechar',
          on: () => {
            mostra(S.sel ? 'ficha' : 'lista-area');
            if (S.W < 820) gaveta(false);
          }
        },
        '×'
      ),
      el('h2', {}, 'Como ler'),
      el(
        'p',
        {cls: 'frase'},
        'Cada cometa, onda ou legenda é um acontecimento com hora, tirado dos registos do projeto. O céu, a poeira, os varrimentos e a câmara são cenário.'
      ),
      el('h3', {}, 'A montanha'),
      ul(
        it(
          [c(4, '#ffe9b8')],
          'O cume é o goal-roi. Quando chega uma fotografia nova das odds, de 20 em 20 minutos, uma onda azul varre a montanha e o mundo.'
        ),
        it(
          [c(4, '#b79dff'), ['ellipse', {cx: 11, cy: 11, rx: 9, ry: 3.6, fill: 'none', stroke: '#cdbcff'}]],
          'Junto ao cume, quem decide: Pensador, Cérebro, Lab e alertas. Cada um tem a sua cor, e as suas decisões levam-na.'
        ),
        it(
          [c(6, 'none', '#5fd3ff'), ['path', {d: 'M11 2a9 9 0 0 1 9 9', fill: 'none', stroke: '#ffd678', 'stroke-width': 2}]],
          'A meio, os robôs. O arco dourado dá a volta até ao próximo ciclo; os arcos verdes só aparecem enquanto trabalham.'
        ),
        it(
          [['path', {d: 'M11 3l7 4v8l-7 4-7-4V7z', fill: 'none', stroke: '#40e2a0', 'stroke-width': 1.5}]],
          'Na base, as fontes de dados e o Telegram.'
        )
      ),
      el('h3', {}, 'O mundo'),
      ul(
        it(
          [c(4, '#ff5cac')],
          'Um ponto é um jogo por começar, com a cor da sua zona do mapa. Quanto mais perto da montanha, menos falta: os anéis marcam 1, 3, 6, 12 e 24 horas. Os maiores são os que mais mexeram.'
        ),
        it([c(3.5, '#26c4ff'), c(8, 'none', '#40f0a0')], 'No sopé, os jogos em curso, com uma coluna de luz; o arco verde é o tempo jogado.'),
        it([c(4, 'none', '#9fb0c4')], 'Por baixo do mundo, os que acabaram e esperam resultado. A verde, os que já o têm.'),
        it([c(6, '#0c0926', '#ba54ff')], 'Os países seguem a ordem do mapa, de oeste para leste, e a cor muda com eles.')
      ),
      el('h3', {}, 'As luzes'),
      ul(
        ...Object.keys(O.GRUPOS).map(k =>
          it(
            [c(5, css(COR[k], 1))],
            {
              golos: 'Odds de golos a mexer.',
              resultado: 'Odds do vencedor ou do handicap a mexer.',
              decisao: 'Uma decisão do Pensador, do Cérebro ou das Quedas múltiplas, com a cor de quem decidiu.',
              alerta: 'Um alerta enviado para o Telegram.',
              jogo: 'Um jogo que começou ou recebeu resultado.',
              robo: 'Trabalho dos robôs, erros das fontes e código novo.'
            }[k]
          )
        )
      ),
      el('h3', {}, 'A câmara'),
      el(
        'p',
        {cls: 'mudo'},
        'Em «Filme», voa sozinha até aos jogos que mais mexeram. Pára quando lhe tocas e volta passados uns segundos. Em «3D» e «Plano», quem manda és tu.'
      ),
      el(
        'p',
        {cls: 'mudo'},
        '«Em direto» repete a última hora com dados, porque as odds só chegam de 20 em 20 minutos. O estado dos robôs é o do momento. Arrasta a linha do tempo para ver outra hora.'
      )
    );
  }

  const horaCerta = t => new Date(t).toLocaleTimeString('pt-PT', {timeZone: 'Europe/Lisbon', hour: '2-digit', minute: '2-digit', second: '2-digit'}),
    falta = dt => String(Math.floor(dt / MIN)).padStart(2, '0') + ':' + String(Math.floor((dt % MIN) / 1000)).padStart(2, '0');
  function textos() {
    const t = agora(),
      e = $('estado'),
      m = S.V ? Date.parse(S.V.generated_at_utc) : 0,
      r = S.por.get('recolha').est || {};
    e.textContent = '';
    e.className = S.modo === 'rever' ? 'rev' : '';
    if (S.modo === 'rever') e.append(t > relogio() ? 'Previsto para ' : 'A rever ', el('b', {}, O.diaHora(t)));
    else {
      if (CFG.demo) e.append(el('b', {}, 'Demonstração'), ' com os dados reais de ' + O.diaHora(m) + '. No site, atualiza-se sozinha.');
      else
        e.append(
          el('b', {cls: 'vivo'}, 'Em direto, ' + horaCerta(t)),
          ' Odds lidas às ' +
            O.horaDe(m) +
            (r.mau
              ? '; a recolha está atrasada.'
              : r.proximo && r.proximo > t
                ? '. Novas dentro de ' + falta(r.proximo - t) + '.'
                : '. Há novas a chegar.')
        );
    }
    $('lista-s').textContent =
      S.modo === 'rever'
        ? 'O que aconteceu a essa hora.'
        : S.novidade
          ? 'Acabou de chegar, das ' + O.horaDe(S.filaDe) + ' às ' + O.horaDe(S.dadosAte) + '.'
          : S.fila.length
            ? 'A repetir das ' + O.horaDe(S.filaDe) + ' às ' + O.horaDe(S.dadosAte) + '.'
            : 'Sem acontecimentos nas últimas horas.';
    $('rever-t').textContent = S.modo === 'rever' ? (S.pausa ? 'Continuar' : 'Pausa') : 'Rever 24 h';
    $('rever-i').setAttribute('d', S.modo === 'rever' && !S.pausa ? 'M4 3h3v10H4zM9 3h3v10H9z' : 'M4 2.5v11l9-5.5z');
    $('direto').setAttribute('aria-pressed', String(S.modo === 'direto'));
    fita.setAttribute('aria-valuenow', ((t - relogio()) / H).toFixed(1));
    fita.setAttribute('aria-valuetext', O.diaHora(t));
  }
  function filtros() {
    const f = $('filtros'),
      t = relogio();
    f.textContent = '';
    Object.keys(O.GRUPOS).forEach(k => {
      const n = S.E.filter(e => e.g === k && e.t > t - 24 * H && e.t <= t).length;
      f.append(
        el(
          'button',
          {
            type: 'button',
            'aria-pressed': String(S.grupos[k]),
            cor: css(COR[k], 1),
            title: O.GRUPOS[k] + ': ' + n + ' nas últimas 24 horas',
            on: ev => {
              S.grupos[k] = !S.grupos[k];
              ev.currentTarget.setAttribute('aria-pressed', String(S.grupos[k]));
              enche();
              comeca();
              fazFita();
            }
          },
          O.GRUPOS[k],
          el('span', {}, String(n))
        )
      );
    });
  }

  // ---------------------------------------------------------------- dados
  const ler = u =>
    fetch(u, {cache: 'no-cache'}).then(r => {
      if (!r.ok) {
        const e = new Error(String(r.status));
        e.r = r;
        throw e;
      }
      return r.json();
    });
  // Junta os ficheiros em jogos e acontecimentos
  function junta() {
    const t = relogio();
    S.J = O.jogos(S.V, S.L);
    S.J.forEach(j => {
      j.n = 0;
    });
    S.E = O.acontecimentos(S.V, S.L, S.J, S.gh, t - (HORAS_ATRAS + 1) * H, t + HORAS_FRENTE * H);
    S.E.forEach(e => {
      if (e.jogo && (e.g === 'golos' || e.g === 'resultado')) S.J.get(e.jogo).n++;
    });
    S.dadosAte = Math.max(Date.parse((S.V || {}).generated_at_utc) || 0, Date.parse((S.L || {}).odds_ate) || 0) || t;
    S.nos.forEach(n => {
      if (n.tipo === 'jogo' && S.J.has(n.j.id)) n.j = S.J.get(n.j.id);
    });
    estados();
  }
  function refaz(primeira) {
    const antes = S.contadoAte;
    junta();
    S.contadoAte = S.dadosAte;
    arruma(agora(), primeira);
    enche();
    filtros();
    fazFita();
    if (primeira) {
      for (let i = 0; i < 160; i++) passo();
      comeca();
    } else if (S.dadosAte > antes && S.modo === 'direto') {
      // o que acabou de chegar passa à frente da repetição
      const l = O.agrupa(
        S.E.filter(e => e.t > antes && e.t <= S.dadosAte && S.grupos[e.g]),
        S.J
      );
      if (l.length) {
        S.fila = l;
        S.iFila = 0;
        S.filaDe = l[0].t;
        S.compasso = prende(40000 / l.length, 300, 1200);
        S.novidade = true;
        S.prox = 0;
      }
    }
    foca();
    textos();
    if (S.sel) ficha();
  }
  const estados = () =>
    O.MAQUINA.forEach(m => {
      if (m.wf) S.por.get(m.id).est = O.robo(m, S.V, S.L, S.gh, Math.min(agora(), relogio()));
    });
  // Execuções e PR que o GitHub acabou de dar: mostram-se logo, sem interromper a repetição da última hora
  function noticias() {
    const chave = e => e.t + '|' + e.de + '|' + e.txt,
      antes = new Set(S.E.filter(e => e.g === 'robo').map(chave));
    junta();
    if (S.modo === 'direto')
      S.E.filter(e => e.g === 'robo' && !antes.has(chave(e)) && e.t > relogio() - 10 * MIN && e.t <= relogio()).forEach(acontece);
    fazFita();
    if (S.sel) ficha();
  }
  function github() {
    if (CFG.demo) return Promise.resolve();
    S.ultGh = Date.now();
    const pr = Date.now() - S.ghPr > 14 * MIN;
    return Promise.all([
      ler(CFG.gh + 'actions/runs?per_page=30').then(r => {
        const m = new Map(S.gh.runs.map(x => [x.url, x]));
        O.execucoes(r).forEach(x => m.set(x.url, x));
        S.gh.runs = [...m.values()];
        S.ghErro = '';
      }),
      pr
        ? ler(CFG.gh + 'pulls?state=all&sort=updated&direction=desc&per_page=15').then(r => {
            S.gh.prs = O.pedidos(r);
            S.ghPr = Date.now();
          })
        : null
    ]).catch(e => {
      const v = e.r && Number(e.r.headers.get('x-ratelimit-reset'));
      S.ghErro = v
        ? 'O GitHub limita os pedidos por hora; o estado ao minuto volta às ' + O.horaDe(v * 1000) + '.'
        : 'O GitHub não respondeu; o estado é o da última fotografia.';
      S.ghEspera = v ? v * 1000 : Date.now() + 5 * MIN;
    });
  }
  // As duas leituras entram juntas: se o GitHub respondesse a meio, dava-se por contado o que ainda não apareceu
  function dados() {
    return Promise.all([ler(CFG.vivo), ler(CFG.lab).catch(() => null)]).then(r => {
      S.V = r[0];
      S.L = r[1] || S.L;
    });
  }
  function falhou(e) {
    const p = $('estado');
    p.textContent = '';
    p.append(
      e.r ? 'Os dados não chegaram (erro ' + e.r.status + '). ' : 'Os dados não chegaram. Verifica a ligação. ',
      el(
        'button',
        {type: 'button', cls: 'fechar', style: 'float:none;font-size:.88rem;text-decoration:underline;pointer-events:auto', on: () => arranca()},
        'Tentar outra vez'
      )
    );
  }
  function arranca() {
    $('estado').textContent = 'A ler os dados…';
    const p = CFG.demo
      ? ler(CFG.demo).then(x => {
          S.V = x.vivo;
          S.L = x.lab;
          S.gh = {runs: x.runs || [], prs: x.prs || []};
          S.demoT0 = x.agora;
          S.abriu = performance.now();
        })
      : dados();
    return p
      .then(() => {
        S.t = S.tAnt = relogio();
        S.pronto = true;
        S.entrada = S.arranque = S.ultToque = performance.now();
        refaz(true);
        S.prox = S.entrada + 2300;
        document.documentElement.dataset.pronto = '1';
        return github().then(() => {
          if (CFG.demo) return;
          junta();
          fazFita();
          filtros();
        });
      })
      .catch(falhou);
  }
  setInterval(() => {
    if (document.hidden || !S.pronto || CFG.demo) return;
    const t = Date.now();
    if (t > S.ghEspera && t - S.ultGh > 150000) {
      github().then(noticias);
    }
    if (t - (S.ultDados || t) > 5 * MIN || !S.ultDados) {
      const antes = S.V && S.V.generated_at_utc,
        lab = S.L && S.L.gerado,
        primeira = !S.ultDados;
      S.ultDados = t;
      if (!primeira)
        dados()
          .then(() => {
            if (S.V.generated_at_utc !== antes || (S.L && S.L.gerado !== lab)) refaz(false);
          })
          .catch(() => {});
    }
  }, 5000);

  // ---------------------------------------------------------------- comandos
  function vaiDireto() {
    if (!S.pronto) return;
    S.modo = 'direto';
    S.pausa = false;
    S.t = S.tAnt = relogio();
    S.marca = 0;
    enche();
    comeca();
    textos();
    if (S.sel) ficha();
  }
  function salta(t, pausa) {
    S.modo = 'rever';
    S.pausa = pausa;
    S.t = S.tAnt = prende(t, S.ref - HORAS_ATRAS * H, S.ref + HORAS_FRENTE * H);
    S.estrutura = 0;
  }
  $('rever').onclick = () => {
    if (!S.pronto) return;
    if (S.modo === 'direto') {
      salta(relogio() - HORAS_ATRAS * H, false);
      $('lista').textContent = '';
      arruma(S.t, true);
      for (let i = 0; i < 40; i++) passo();
    } else {
      if (S.t >= relogio()) salta(relogio() - HORAS_ATRAS * H, false);
      else S.pausa = !S.pausa;
    }
    textos();
  };
  $('direto').onclick = vaiDireto;
  $('centrar').onclick = centra;
  $('volta').href = CFG.base + 'index.html';
  if (CFG.base) {
    $('volta').target = '_blank';
    $('volta').rel = 'noopener';
  }
  function vista(p, filme) {
    S.planoAlvo = p;
    S.filme = filme;
    $('vfilme').setAttribute('aria-pressed', String(filme));
    $('v3d').setAttribute('aria-pressed', String(!filme && !p));
    $('vplano').setAttribute('aria-pressed', String(!!p));
  }
  $('vfilme').onclick = () => {
    vista(0, true);
    if (S.sel) escolhe(null);
    cam.voo = null;
    cam.parado = 0;
  };
  $('v3d').onclick = () => {
    vista(0, false);
    if (!S.sel) voa({x: 0, y: 66, z: 0}, distBase(), 0.37);
  };
  $('vplano').onclick = () => {
    vista(1, false);
    if (!S.sel) voa({x: 0, y: 66, z: 0}, distBase());
  };
  vista(0, S.filme);
  $('ler').onclick = () => {
    const ab = !$('legenda').hidden;
    mostra(ab ? (S.sel ? 'ficha' : 'lista-area') : 'legenda');
    if (S.W < 820) gaveta(!ab);
  };
  $('pega').onclick = () => {
    const ab = $('painel').classList.contains('aberto');
    if (!ab && !S.sel) mostra('lista-area');
    gaveta(!ab);
  };
  $('ficha').addEventListener('pointerdown', () => {
    S.toqueFicha = performance.now();
  });
  let naFita = false;
  const daFita = e => {
    const r = fita.getBoundingClientRect();
    return S.ref - HORAS_ATRAS * H + prende((e.clientX - r.left) / r.width, 0, 1) * (HORAS_ATRAS + HORAS_FRENTE) * H;
  };
  fita.addEventListener('pointerdown', e => {
    if (!S.pronto) return;
    naFita = true;
    fita.setPointerCapture(e.pointerId);
    salta(daFita(e), true);
    comeca();
    textos();
  });
  fita.addEventListener('pointermove', e => {
    if (naFita) {
      salta(daFita(e), true);
      textos();
    }
  });
  ['pointerup', 'pointercancel'].forEach(k =>
    fita.addEventListener(k, () => {
      if (naFita) {
        naFita = false;
        comeca();
        textos();
        if (S.sel) ficha();
      }
    })
  );
  fita.addEventListener('keydown', e => {
    if (!S.pronto) return;
    const d = {ArrowLeft: -0.25, ArrowRight: 0.25, PageDown: -3, PageUp: 3}[e.key];
    if (d) {
      e.preventDefault();
      salta(agora() + d * H, true);
      comeca();
      textos();
    }
    if (e.key === 'Home') {
      e.preventDefault();
      vaiDireto();
    }
  });
  const campo = $('procura'),
    achados = $('achados');
  function acha() {
    const s = semAcento(campo.value.trim());
    achados.textContent = '';
    if (s.length < 2) {
      achados.hidden = true;
      return [];
    }
    const t = agora(),
      r = S.nos
        .filter(n => n.alvo && semAcento(n.nome + (n.j ? ' ' + n.j.paisNome + ' ' + n.j.liga : '')).includes(s))
        .sort(
          (a, b) =>
            semAcento(b.nome).startsWith(s) - semAcento(a.nome).startsWith(s) ||
            (a.tipo === 'jogo') - (b.tipo === 'jogo') ||
            (a.j ? Math.abs(a.j.ko - t) : 0) - (b.j ? Math.abs(b.j.ko - t) : 0)
        )
        .slice(0, 9);
    r.forEach(n =>
      achados.append(
        el(
          'li',
          {},
          el(
            'button',
            {
              type: 'button',
              on: () => {
                campo.value = '';
                achados.hidden = true;
                campo.blur();
                abre(n.id);
              }
            },
            n.nome,
            el(
              'small',
              {},
              n.j
                ? O.horaDe(n.j.ko) + ', ' + n.j.paisNome + ', ' + O.fase(n.j, t)
                : n.tipo === 'pais'
                  ? O.plural(n.p ? n.p.n : 0, 'jogo', 'jogos')
                  : {cerebro: 'Decide', robo: 'Robô', fonte: 'Fonte', centro: 'Centro'}[n.tipo]
            )
          )
        )
      )
    );
    if (!r.length) achados.append(el('li', {cls: 'mudo', style: 'padding:9px 10px'}, 'Nada à vista com esse nome.'));
    achados.hidden = false;
    return r;
  }
  campo.addEventListener('input', acha);
  campo.addEventListener('keydown', e => {
    if (e.key === 'Enter') {
      const r = acha();
      if (r.length) achados.querySelector('button').click();
    }
  });
  document.addEventListener('keydown', e => {
    if (e.key !== 'Escape') return;
    if (campo.value) {
      campo.value = '';
      achados.hidden = true;
    } else if (!$('legenda').hidden) $('ler').click();
    else centra();
  });
  document.addEventListener('pointerdown', e => {
    if (!e.target.closest('.procura')) achados.hidden = true;
  });

  const dedos = new Map();
  let mao = null,
    toque = null,
    pinca = 0,
    rato = null;
  function passaPor() {
    const n = S.pronto && rato && !dedos.size && performance.now() - rato.t < 2500 ? sob(rato.x, rato.y) : null;
    if (n !== S.sobre) {
      S.sobre = n;
      foca();
      tela.classList.toggle('toca', !!n);
    }
  }
  function sob(x, y) {
    let m = null,
      md = 1e9;
    S.nos.forEach(n => {
      if (n.vida < 0.3 || !n.alvo || !n.posto) return;
      const r = Math.max(dedos.size ? 22 : 12, (n.tipo === 'centro' ? 30 : n.def ? 18 : n.tipo === 'pais' ? 11 : 8) * n.s),
        d = Math.hypot(n.sx - x, n.sy - y) - (n.def ? 4 : 0) - (n.d > 0 ? 1 : 0);
      if (d < r && d < md) {
        md = d;
        m = n;
      }
    });
    return m;
  }
  tela.addEventListener('pointerdown', e => {
    tela.setPointerCapture(e.pointerId);
    dedos.set(e.pointerId, {x: e.clientX, y: e.clientY});
    pega();
    if (dedos.size === 1) {
      mao = sob(e.clientX, e.clientY);
      toque = {x: e.clientX, y: e.clientY, mexeu: false};
    } else {
      mao = null;
      toque = null;
      const v = [...dedos.values()];
      pinca = Math.hypot(v[0].x - v[1].x, v[0].y - v[1].y);
    }
  });
  tela.addEventListener('pointermove', e => {
    const d = dedos.get(e.pointerId);
    if (!d) {
      if (e.pointerType === 'mouse') {
        rato = {x: e.clientX, y: e.clientY, t: performance.now()};
        passaPor();
      }
      return;
    }
    const dx = e.clientX - d.x,
      dy = e.clientY - d.y;
    d.x = e.clientX;
    d.y = e.clientY;
    cam.parado = performance.now() + 7000;
    if (dedos.size > 1) {
      const v = [...dedos.values()],
        n = Math.hypot(v[0].x - v[1].x, v[0].y - v[1].y);
      if (pinca) cam.dist = prende((cam.dist * pinca) / n, 190, 2200);
      pinca = n;
      return;
    }
    if (toque && !toque.mexeu && Math.hypot(e.clientX - toque.x, e.clientY - toque.y) < 5) return;
    if (toque) toque.mexeu = true;
    tela.classList.add('pega');
    if (mao) {
      mao.mao = true;
      const s = mao.s,
        vx = dx / s,
        vv = -dy / s;
      mao.x += vx * cY - vv * sP * sY;
      mao.z += -vx * sY - vv * sP * cY;
      mao.y += vv * cP * (1 - S.plano);
    } else if (S.plano > 0.5) {
      const s = F / D;
      cam.x -= (dx * cY + dy * sY) / s;
      cam.z -= (-dx * sY + dy * cY) / s;
    } else {
      cam.yaw -= dx * 0.0052;
      cam.pitch = prende(cam.pitch + dy * 0.0042, 0.06, 1.5);
    }
  });
  const larga = e => {
    if (!dedos.has(e.pointerId)) return;
    dedos.delete(e.pointerId);
    tela.classList.remove('pega');
    if (mao) mao.mao = false;
    if (e.type === 'pointerup' && toque && !toque.mexeu) {
      const n = sob(e.clientX, e.clientY) || mao;
      if (n) abre(n.id);
      else if (S.sel) escolhe(null);
    }
    if (!dedos.size) {
      mao = null;
      toque = null;
    }
    pinca = 0;
  };
  tela.addEventListener('pointerup', larga);
  tela.addEventListener('pointercancel', larga);
  tela.addEventListener('pointerleave', () => {
    rato = null;
    passaPor();
  });
  tela.addEventListener(
    'wheel',
    e => {
      e.preventDefault();
      pega();
      cam.dist = prende(cam.dist * Math.exp(prende(e.deltaY, -120, 120) * 0.0012), 190, 2200);
    },
    {passive: false}
  );
  tela.addEventListener('dblclick', centra);
  tela.addEventListener('keydown', e => {
    const k = {
      ArrowLeft: () => {
        cam.yaw += 0.12;
      },
      ArrowRight: () => {
        cam.yaw -= 0.12;
      },
      ArrowUp: () => {
        cam.pitch = prende(cam.pitch + 0.08, 0.06, 1.5);
      },
      ArrowDown: () => {
        cam.pitch = prende(cam.pitch - 0.08, 0.06, 1.5);
      },
      '+': () => {
        cam.dist = prende(cam.dist * 0.88, 190, 2200);
      },
      '-': () => {
        cam.dist = prende(cam.dist * 1.14, 190, 2200);
      },
      ' ': () => $('rever').click()
    }[e.key];
    if (k) {
      e.preventDefault();
      pega();
      k();
    }
  });

  // ---------------------------------------------------------------- ciclo
  function mede(manter) {
    const t = exacto.get(tela);
    S.W = window.innerWidth;
    S.H = window.innerHeight;
    const dpr = Math.min(window.devicePixelRatio || 1, S.nivel > 2 ? 2 : 3);
    if (t && dpr === window.devicePixelRatio) {
      tela.width = t[0];
      tela.height = t[1];
    } else {
      tela.width = Math.round(S.W * dpr);
      tela.height = Math.round(S.H * dpr);
    }
    S.dpr = tela.width / S.W;
    document.documentElement.toggleAttribute('data-leve', !!nivel().calma);
    if (emGL()) {
      const n = nivel(),
        f = Math.min(1, S.dpr > 1.6 ? n.denso / S.dpr : 1, Math.sqrt(n.teto / (tela.width * tela.height)));
      cena.mede(S.W, S.H, Math.round(tela.width * f), Math.round(tela.height * f));
    }
    letras.clear();
    selos.clear();
    pintaFundo();
    if (!manter && !S.sel) cam.dist = distBase();
    if (S.pronto) fazFita();
  }
  // Com o Windows a 125 % ou o navegador com zoom, largura × píxeis por ponto pode falhar por um píxel e a imagem sai
  // esticada: onde o navegador diz o tamanho exacto, usa-se esse.
  if (window.ResizeObserver) {
    let espera = 0;
    const v = new ResizeObserver(l => {
      let mudou = false;
      l.forEach(o => {
        const b = o.devicePixelContentBoxSize && o.devicePixelContentBoxSize[0],
          conta = o.contentRect.width * window.devicePixelRatio;
        exacto.delete(o.target);
        if (!b || Math.abs(b.inlineSize - conta) > 2) return; // um aparelho simulado responde como se fosse outro ecrã
        exacto.set(o.target, [b.inlineSize, b.blockSize]);
        if (o.target.width !== b.inlineSize || o.target.height !== b.blockSize) mudou = true;
      });
      clearTimeout(espera);
      if (mudou) espera = setTimeout(() => mede(true), 120);
    });
    [tela, fita].forEach(o => {
      try {
        v.observe(o, {box: 'device-pixel-content-box'});
      } catch {
        // navegador sem esta medida: fica a conta normal
      }
    });
  }
  function entra(u) {
    cam.pitch = mistura(1.25, 0.37, u);
    cam.dist = distBase() * mistura(1.9, 1, u);
    cam.yaw = mistura(-2.1, -0.55, u);
  }
  // Quem desenha: a cena em WebGL2 assim que estiver compilada, se a placa gráfica chegar; senão, 2D
  function modoDeDesenho() {
    const gl = !!cena && !S.semGL && !cena.perdida() && cena.pronta();
    if (gl === S.gl) return;
    S.gl = gl;
    document.documentElement.dataset.cena = gl ? 'webgl' : '2d';
    mede(true);
  }
  // O aparelho não acompanha: menos efeitos, a mesma nitidez. Se baixar não ajudar e o ritmo for o de um navegador a meio
  // gás (30 imagens por segundo certas, para poupar bateria), o limite é outro e volta-se ao detalhe anterior.
  const ajuste = {espera: 0, antes: 0, fixo: CFG.nivel != null, gl: 0},
    MEMORIA = 'olimpo-detalhe';
  function degrau(n) {
    S.nivel = n;
    lento = 0;
    modoDeDesenho();
    mede(true);
    try {
      window.localStorage.setItem(MEMORIA, [S.semGL ? '2d' : 'gl', n, Date.now()].join(' '));
    } catch {
      // sem memória no navegador: começa sempre pelo detalhe todo
    }
  }
  function adapta(tm) {
    if (ajuste.fixo || document.hidden || tm - S.arranque < 1500 || tm < ajuste.espera) return;
    const n = nivel(),
      ultimo = niveis().length - 1,
      antes = ajuste.antes;
    ajuste.antes = 0;
    if (antes && S.nivel && !n.calma && lento > antes * 0.88 && lento < 37) {
      ajuste.fixo = true;
      degrau(S.nivel - 1);
    } else if (ajuste.gl && lento > ajuste.gl) {
      // em 2D ainda é mais lento: volta à cena, no mínimo
      ajuste.fixo = true;
      S.semGL = false;
      degrau(NIVEIS.length - 1);
    } else if (lento > n.alvo) {
      ajuste.espera = tm + 1800;
      if (S.nivel < ultimo) {
        ajuste.antes = lento;
        degrau(Math.min(ultimo, S.nivel + (lento > n.alvo * 1.9 ? 2 : 1)));
      } else if (S.gl) {
        ajuste.gl = lento;
        S.semGL = true;
        degrau(1);
      }
    }
  }
  // Na visita seguinte começa um degrau acima daquele em que ficou, para poder voltar a subir; ao fim de três dias esquece
  try {
    const m = ((CFG.nivel == null && window.localStorage.getItem(MEMORIA)) || '').split(' ');
    if (m.length === 3 && Date.now() - m[2] < 72 * H) {
      S.semGL = m[0] === '2d';
      S.nivel = prende(Number(m[1]) - 1 || 0, 0, 4);
    }
  } catch {
    // idem
  }
  let ult = 0,
    lento = 0,
    seg = 0,
    larguraAnt = 0;
  function quadro(tm) {
    requestAnimationFrame(quadro);
    // 30 imagens por segundo: num aparelho lento e, para poupar bateria, no telemóvel ao fim de dois minutos sem lhe tocarem
    const poupa = S.W < 820 && tm - S.ultToque > 120000;
    if (tm - ult < (poupa || nivel().calma ? 25 : 13)) return;
    modoDeDesenho();
    if (S.gl && cena.ocupada()) return; // a placa ainda vai nos quadros anteriores: não se empilha mais trabalho
    if (!S.pronto) {
      // sem dados ainda: a montanha vista de cima, de onde parte a entrada
      ult = tm;
      if (!calmo.matches) entra(0);
      pinta(tm);
      return;
    }
    const dt = Math.min(400, tm - ult || 16);
    ult = tm;
    lento = lento ? lento + (Math.min(dt, 250) - lento) * (1 - Math.exp(-dt / 700)) : dt;
    if (!poupa) adapta(tm);
    anda(tm, dt);
    if (tm - S.estrutura > (S.modo === 'rever' ? 90 : 900)) {
      S.estrutura = tm;
      estados();
      arruma(agora(), S.modo === 'rever' && naFita);
    }
    S.plano += (S.planoAlvo - S.plano) * Math.min(1, dt * 0.0042);
    if (Math.abs(S.planoAlvo - S.plano) < 0.002) S.plano = S.planoAlvo;
    S.resto = Math.min(5, S.resto + dt / 16.7);
    while (S.resto >= 1) {
      passo();
      S.resto--;
    }
    const kv = 1 - Math.exp(-dt / 230),
      kf = 1 - Math.exp(-dt / 110);
    S.kr = 1 - Math.exp(-dt / 75);
    S.nos.forEach(n => {
      n.vida += (n.alvo - n.vida) * kv;
      n.calor *= Math.exp(-dt / 1900);
      if (n.def && !calmo.matches) n.giro += (dt / 1000) * ((n.tipo === 'fonte' ? 0.22 : 0.35) + Math.min(n.calor, 1.2) * 1.2);
      n.foc += ((S.foco && !S.foco.has(n) ? (S.sel ? 0 : 0.3) : 1) - n.foc) * kf;
    });
    const v = cam.voo;
    if (v) {
      const u = suave(prende((tm - v.t0) / v.dur, 0, 1));
      cam.x = mistura(v.de.x, v.para.x, u);
      cam.y = mistura(v.de.y, v.para.y, u);
      cam.z = mistura(v.de.z, v.para.z, u);
      cam.dist = mistura(v.de.d, v.d, u);
      cam.pitch = mistura(v.de.p, v.p, u);
      if (tm - v.t0 > v.dur && !S.sel) cam.voo = null;
      else if (tm - v.t0 > v.dur) {
        v.de = {x: v.para.x, y: v.para.y, z: v.para.z, d: v.d, p: v.p};
      }
    }
    if (S.sel && !v && !dedos.size) {
      cam.x += (S.sel.x - cam.x) * 0.04;
      cam.y += (S.sel.y - cam.y) * 0.04;
      cam.z += (S.sel.z - cam.z) * 0.04;
    }
    const en = tm - S.entrada,
      livre = !S.sel && !S.sobre && !dedos.size && !cam.voo && tm > cam.parado;
    if (en < 2600 && !calmo.matches) entra(1 - Math.pow(1 - en / 2600, 3));
    else if (S.filme && livre && S.planoAlvo === 0 && S.plano < 0.4) realiza(tm, dt);
    else {
      if (cine.nome) descansa();
      if (!calmo.matches && livre) cam.yaw += dt * 0.00006;
    }
    chegadas(tm);
    pinta(tm);
    pintaFita();
    despeja(tm);
    if (rato && tm - S.ultRato > 130) {
      S.ultRato = tm;
      passaPor();
    }
    if (tm - seg > 1000) {
      seg = tm;
      if (S.modo === 'direto' || !S.pausa) textos();
      if (S.sel && tm - S.ultFicha > (S.modo === 'rever' ? 5000 : 30000) && tm - S.toqueFicha > 1500 && !document.querySelector('#ficha :focus'))
        ficha();
    } else if (S.modo === 'rever' && !S.pausa && tm % 120 < 17) textos();
  }
  window.addEventListener('resize', () => {
    if (window.innerWidth !== larguraAnt || Math.abs(window.innerHeight - S.H) > 120) {
      larguraAnt = window.innerWidth;
      mede();
    }
  });
  document.addEventListener('visibilitychange', () => {
    ult = performance.now();
    if (!document.hidden && S.pronto && S.modo === 'direto') S.tAnt = relogio();
  });
  legenda();
  if (window.Fontes) window.Fontes.preencher(document);
  mede();
  larguraAnt = S.W;
  requestAnimationFrame(quadro);
  arranca();
  if (document.fonts && document.fonts.load)
    Promise.all([document.fonts.load('500 13px Jura'), document.fonts.load('700 13px Jura')])
      .then(() => {
        letras.clear();
        if (S.pronto) fazFita();
      })
      .catch(() => {});
  window.VisaoOlimpo = {estado: S, camara: cam, cena: cena, abre: abre};
})();
