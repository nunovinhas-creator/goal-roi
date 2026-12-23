/* Visão do Olimpo: desenho e interacção. As contas estão em olimpo-core.js.
   Regra da página: nada se mexe sem motivo. Cada cometa é um acontecimento com hora; a luz que sobe a montanha é uma
   fotografia nova das odds; o anel dos robôs é o tempo até ao próximo ciclo; os jogos aproximam-se do centro à medida
   que falta menos para começarem. Só lê ficheiros públicos: não escreve, não pede odds e não envia nada. */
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
      demo: null
    },
    window.OLIMPO || {}
  );
  const $ = id => document.getElementById(id),
    tela = $('tela'),
    g = tela.getContext('2d', {alpha: false}),
    fita = $('fita'),
    q = fita.getContext('2d');
  const calmo = window.matchMedia('(prefers-reduced-motion: reduce)'),
    TAU = Math.PI * 2;
  const COR = {
    golos: [255, 154, 79],
    resultado: [84, 196, 255],
    decisao: [183, 157, 255],
    alerta: [255, 217, 138],
    jogo: [88, 224, 162],
    robo: [213, 226, 238],
    erro: [255, 107, 107],
    marmore: [237, 240, 234],
    egeu: [112, 168, 214],
    ouro: [255, 217, 138]
  };
  const css = (c, a) => 'rgba(' + c[0] + ',' + c[1] + ',' + c[2] + ',' + a + ')',
    corEv = e => (e.erro ? COR.erro : COR[e.g]);
  const prende = (x, a, b) => (x < a ? a : x > b ? b : x),
    mistura = (a, b, k) => a + (b - a) * k,
    suave = k => k * k * (3 - 2 * k);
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
    plano: 0,
    planoAlvo: 0,
    sel: null,
    sobre: null,
    foco: null,
    cometas: [],
    ondas: [],
    frases: [],
    bandas: [],
    grupos: {},
    W: 0,
    H: 0,
    dpr: 1,
    qual: 1,
    pronto: false,
    demoT0: 0,
    abriu: performance.now(),
    estrutura: 0,
    ultLista: 0,
    ultRato: 0,
    ultFicha: 0,
    toqueFicha: 0,
    entrada: 0,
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
    CURVAS.push({y: y, p: p, cor: [Math.round(mistura(78, 255, k * k)), Math.round(mistura(140, 222, k * k)), Math.round(mistura(190, 160, k * k))]});
  }
  const ESTRELAS = [];
  for (let i = 0; i < 260; i++) {
    const u = sorte('e', i) * 2 - 1,
      a = sorte('f', i) * TAU,
      r = Math.sqrt(1 - u * u);
    ESTRELAS.push([Math.cos(a) * r, u, Math.sin(a) * r, 0.5 + sorte('g', i) * 1.1, 0.18 + sorte('h', i) * 0.5]);
  }
  const raio = h => 236 + 296 * O.distancia(h);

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
    const n = no({id: m.id, tipo: m.tipo, nome: m.nome, def: m, vida: 1}),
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
    cy = 0;
  function lente() {
    const tele = 1 + S.plano * 3,
      p = mistura(cam.pitch, Math.PI / 2, suave(S.plano));
    cY = Math.cos(cam.yaw);
    sY = Math.sin(cam.yaw);
    cP = Math.cos(p);
    sP = Math.sin(p);
    F = 900 * tele;
    D = cam.dist * tele;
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
    n.Z = Z;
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
    cam.parado = performance.now() + 7000;
    S.entrada = -1e9;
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
    n.calor = Math.min(1.4, n.calor + 0.5 + forca * 0.6);
    n.cor = cor;
    if (!calmo.matches && S.ondas.length < 90) S.ondas.push({n: n, cor: cor, t0: performance.now(), f: forca});
    if (txt && S.frases.length < 9) S.frases.push({n: n, txt: txt, cor: cor, t0: performance.now()});
  }
  function banda(cor) {
    if (!calmo.matches) S.bandas.push({t0: performance.now(), cor: cor});
  }
  function acontece(e) {
    if (!S.grupos[e.g]) return;
    const cor = corEv(e),
      j = noDe(e),
      de = e.de ? S.por.get(e.de) : null,
      para = e.para ? S.por.get(e.para) : null,
      visto = j && j.vida > 0.1;
    if (e.foto) {
      banda(COR.egeu);
      cometa(de, para, COR.robo, 0.6, {
        fim: () => ['pensador', 'cerebro', 'lab', 'overs', 'quedas'].forEach(x => cometa(S.por.get('recolha'), S.por.get(x), COR.robo, 0.3))
      });
      onda(de, COR.robo, 0.4);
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
      h.forEach((n, p) => onda(p, COR.jogo, 0.5, O.plural(n, 'começou', 'começaram')));
    } else if (e.inicio) {
      if (visto) onda(j, COR.jogo, 0.8, 'Começou');
    } else if (e.depois) {
      onda(de, cor, 0.8);
      cometa(de, visto ? j : null, cor, 1, {
        fim: () => {
          onda(j, cor, 1, 'Overs altos');
          cometa(de, S.por.get(e.depois), cor, 0.8, {fim: c => onda(c.b, cor, 0.6)});
        }
      });
      banda(COR.ouro);
    } else {
      const b = j ? (visto ? j : null) : para;
      if (de) onda(de, cor, 0.12 + e.forca * 0.2);
      if (!cometa(de, b, cor, e.forca, {fim: () => onda(b, cor, e.forca, e.curto)}))
        onda(b, cor, e.forca * 0.8, calmo.matches ? '' : e.curto);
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
  const sprites = new Map();
  function brilho(cor) {
    const k = cor.join();
    let c = sprites.get(k);
    if (c) return c;
    c = document.createElement('canvas');
    c.width = c.height = 96;
    const x = c.getContext('2d'),
      r = x.createRadialGradient(48, 48, 0, 48, 48, 48),
      w = [Math.min(255, cor[0] + 90), Math.min(255, cor[1] + 90), Math.min(255, cor[2] + 90)];
    r.addColorStop(0, css(w, 1));
    r.addColorStop(0.13, css(w, 0.95));
    r.addColorStop(0.2, css(cor, 0.55));
    r.addColorStop(0.42, css(cor, 0.16));
    r.addColorStop(1, css(cor, 0));
    x.fillStyle = r;
    x.fillRect(0, 0, 96, 96);
    sprites.set(k, c);
    return c;
  }
  const letras = new Map();
  function letreiro(txt, tam, peso, cor) {
    const k = txt + '|' + tam + '|' + peso + '|' + cor;
    let c = letras.get(k);
    if (c) return c;
    if (letras.size > 700) letras.clear();
    const f = peso + ' ' + tam + 'px Jura, "Segoe UI", system-ui, sans-serif',
      e = S.dpr;
    c = document.createElement('canvas');
    let x = c.getContext('2d');
    x.font = f;
    const w = Math.ceil(x.measureText(txt).width) + 10,
      h = Math.ceil(tam * 1.5) + 6;
    c.width = w * e;
    c.height = h * e;
    x = c.getContext('2d');
    x.scale(e, e);
    x.font = f;
    x.textBaseline = 'middle';
    x.lineJoin = 'round';
    x.lineWidth = 4;
    x.strokeStyle = 'rgba(4,9,20,.82)';
    x.strokeText(txt, 5, h / 2);
    x.fillStyle = cor;
    x.fillText(txt, 5, h / 2);
    c.w = w;
    c.h = h;
    letras.set(k, c);
    return c;
  }
  let fundo = null;
  function pintaFundo() {
    fundo = document.createElement('canvas');
    fundo.width = Math.max(1, (S.W / 2) | 0);
    fundo.height = Math.max(1, (S.H / 2) | 0);
    const x = fundo.getContext('2d'),
      w = fundo.width,
      h = fundo.height,
      p = palco();
    let r = x.createLinearGradient(0, 0, 0, h);
    r.addColorStop(0, '#040814');
    r.addColorStop(0.5, '#08162a');
    r.addColorStop(1, '#040914');
    x.fillStyle = r;
    x.fillRect(0, 0, w, h);
    r = x.createRadialGradient(p.x / 2, p.y / 2, 0, p.x / 2, p.y / 2, Math.max(w, h) * 0.55);
    r.addColorStop(0, 'rgba(38,92,134,.42)');
    r.addColorStop(0.45, 'rgba(18,52,88,.2)');
    r.addColorStop(1, 'rgba(4,8,20,0)');
    x.fillStyle = r;
    x.fillRect(0, 0, w, h);
    r = x.createRadialGradient(p.x / 2, p.y / 2 - h * 0.16, 0, p.x / 2, p.y / 2 - h * 0.16, h * 0.34);
    r.addColorStop(0, 'rgba(255,214,140,.13)');
    r.addColorStop(1, 'rgba(255,214,140,0)');
    x.fillStyle = r;
    x.fillRect(0, 0, w, h);
  }
  const T = {},
    T2 = {},
    B1 = {},
    B2 = {};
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

  function pinta(tm) {
    const e = S.dpr * S.qual,
      p = palco(),
      pl = suave(S.plano);
    g.setTransform(e, 0, 0, e, 0, 0);
    g.globalCompositeOperation = 'source-over';
    g.globalAlpha = 1;
    g.drawImage(fundo, 0, 0, S.W, S.H);
    g.lineCap = 'round';
    g.lineJoin = 'round';
    lente();
    // estrelas
    g.fillStyle = '#dfe9f5';
    for (let i = 0; i < ESTRELAS.length; i++) {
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
    // o mundo: anéis do tempo que falta
    g.strokeStyle = '#8fc0ea';
    g.lineWidth = 1;
    [1, 3, 6, 12, 24].forEach(h => anelDisco(raio(h), 0, h === 24 ? 0.26 : 0.15));
    g.strokeStyle = '#ffd98a';
    g.lineWidth = 1.2;
    anelDisco(raio(0), 0, 0.42);
    if (pl < 0.98) {
      g.strokeStyle = '#8fa3bd';
      g.lineWidth = 1;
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
    rotulos(tm, pl);
  }

  function montanha(tm, pl) {
    S.bandas = S.bandas.filter(b => tm - b.t0 < 2100);
    const X = [],
      N = CURVAS.length;
    CURVAS.forEach((c, i) => {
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
        b = Math.max(X[0].ly, X[0].ry) + (60 * X[0].r) / 900,
        f = g.createLinearGradient(0, a, 0, b);
      f.addColorStop(0, 'rgba(44,62,78,.96)');
      f.addColorStop(0.3, 'rgba(14,32,54,.93)');
      f.addColorStop(0.72, 'rgba(8,20,38,.72)');
      f.addColorStop(1, 'rgba(6,14,28,0)');
      g.globalAlpha = 1 - pl;
      g.fillStyle = f;
      g.fill();
    }
    const foco = S.foco ? 0.55 : 1;
    CURVAS.forEach((c, i) => {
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
      for (let lado = 0; lado < 2; lado++) {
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
        const base = (lado ? 0.64 : mistura(0.14, 0.64, pl)) * (0.6 + (0.4 * i) / N) * foco;
        g.globalAlpha = Math.min(1, base + luz * (lado ? 0.8 : 0.4));
        g.strokeStyle = luz > 0.25 ? css(lc, 1) : css(c.cor, 1);
        g.lineWidth = (lado ? 1.05 : 0.8) + luz * 1.2;
        g.stroke();
      }
    });
  }

  function fios(tm, atras) {
    const faz = (l, cor, a, w, sobe) => {
      const m = (l.a.Z + l.b.Z) / 2 < 0;
      if (m !== atras) return;
      const v = Math.min(l.a.vida, l.b.vida),
        foc = S.foco ? (S.sel === l.a || S.sel === l.b || S.sobre === l.a || S.sobre === l.b ? 3.2 : 0.16) : 1,
        al = a * v * foc;
      if (al < 0.012) return;
      g.globalAlpha = Math.min(0.85, al);
      g.strokeStyle = cor;
      g.lineWidth = w;
      g.beginPath();
      if (sobe == null) {
        g.moveTo(l.a.sx, l.a.sy);
        g.lineTo(l.b.sx, l.b.sy);
      } else
        for (let k = 0; k <= 12; k++) {
          curva(l.a, l.b, sobe, k / 12, T);
          if (k) g.lineTo(T.sx, T.sy);
          else g.moveTo(T.sx, T.sy);
        }
      g.stroke();
    };
    S.din.forEach(n => {
      if (n.tipo === 'jogo' && n.hub && (n.f === 'por começar' || n.f === 'em curso' || S.plano > 0.5))
        faz({a: n, b: n.hub}, '#86b4dc', n.f === 'por começar' ? 0.3 : 0.14, 0.9);
    });
    S.fios.forEach(l => faz(l, l.forte ? '#ffd98a' : '#b79dff', l.forte ? 0.24 : 0.075, 0.8, 20));
    S.circuito.forEach(l => faz(l, '#bcd3e8', 0.3, 1, 12));
  }

  function desenhaNo(n, tm) {
    const a = some(n) * prende(0.62 + (n.d + 420) / 1500, 0.5, 1),
      s = n.s,
      x = n.sx,
      y = n.sy;
    if (a < 0.02 || x < -80 || y < -80 || x > S.W + 80 || y > S.H + 80) return;
    const q_ = prende(n.calor, 0, 1.2);
    if (n.tipo === 'jogo') {
      const base = (3.4 + Math.sqrt(Math.min(n.j.n, 16)) * 0.95) * prende(s, 0.45, 2.4);
      g.globalCompositeOperation = 'lighter';
      if (n.f === 'por começar' || n.f === 'em curso') {
        const r = base * 2.5;
        g.globalAlpha = a * (n.f === 'em curso' ? 1 : mistura(0.92, 0.6, prende(n.h / 24, 0, 1)) * S.cheio);
        g.drawImage(brilho(COR.marmore), x - r, y - r, r * 2, r * 2);
        if (n.f === 'em curso') {
          const f = prende((-n.h * 60) / 115, 0, 1),
            rr = base * 1.55 + 2;
          g.globalCompositeOperation = 'source-over';
          g.lineWidth = 1.5;
          g.globalAlpha = a * 0.3;
          g.strokeStyle = '#58e0a2';
          g.beginPath();
          g.arc(x, y, rr, 0, TAU);
          g.stroke();
          g.globalAlpha = a;
          g.beginPath();
          g.arc(x, y, rr, -Math.PI / 2, -Math.PI / 2 + f * TAU);
          g.stroke();
        }
      } else {
        g.globalCompositeOperation = 'source-over';
        const dado = n.f === 'com resultado',
          r = Math.max(1.7, base * 0.52);
        g.globalAlpha = a * (dado ? 0.8 : 0.55);
        g.strokeStyle = dado ? '#58e0a2' : '#9fb0c4';
        g.lineWidth = 1.1;
        g.beginPath();
        g.arc(x, y, r, 0, TAU);
        g.stroke();
        if (dado) {
          g.fillStyle = '#58e0a2';
          g.globalAlpha = a * 0.5;
          g.fill();
        }
      }
      if (q_ > 0.03 && n.cor) {
        g.globalCompositeOperation = 'lighter';
        const r = base * (2.6 + q_ * 2.8);
        g.globalAlpha = Math.min(1, a * q_);
        g.drawImage(brilho(n.cor), x - r, y - r, r * 2, r * 2);
      }
    } else if (n.tipo === 'pais') {
      const r = (3.6 + Math.sqrt(n.p ? n.p.n : 1) * 1.5) * prende(s, 0.55, 1.8);
      g.globalCompositeOperation = 'source-over';
      g.globalAlpha = a * 0.9;
      g.fillStyle = '#0a1a30';
      g.beginPath();
      g.arc(x, y, r, 0, TAU);
      g.fill();
      g.lineWidth = 1.3;
      g.strokeStyle = '#86b4dc';
      g.stroke();
      if (q_ > 0.03 && n.cor) {
        g.globalAlpha = a * q_ * 0.8;
        g.strokeStyle = css(n.cor, 1);
        g.beginPath();
        g.arc(x, y, r + 3, 0, TAU);
        g.stroke();
      }
    } else maquina(n, tm, a, prende(s, 0.74, 1.7), q_);
    g.globalCompositeOperation = 'source-over';
    if (n === S.sel) {
      g.globalAlpha = 1;
      g.strokeStyle = '#ffd98a';
      g.lineWidth = 1.6;
      const r = (n.tipo === 'centro' ? 30 : n.def ? 21 : 13) * prende(s, 0.8, 1.6);
      for (let k = 0; k < 4; k++) {
        const w = (k * Math.PI) / 2 + 0.35;
        g.beginPath();
        g.arc(x, y, r, w, w + 0.86);
        g.stroke();
      }
    }
  }

  function maquina(n, tm, a, s, q_) {
    const x = n.sx,
      y = n.sy,
      t = tm / 1000,
      cor = q_ > 0.08 && n.cor ? n.cor : null,
      luz = (r, c, f) => {
        g.globalCompositeOperation = 'lighter';
        g.globalAlpha = Math.min(1, a * f);
        g.drawImage(brilho(c), x - r, y - r, r * 2, r * 2);
        g.globalCompositeOperation = 'source-over';
      };
    if (n.tipo === 'centro') {
      const r = 58 * s * (1 + q_ * 0.35);
      luz(r * 1.5, COR.ouro, 0.5 + q_ * 0.4);
      luz(r * 0.62, COR.marmore, 1);
      g.globalCompositeOperation = 'lighter';
      g.strokeStyle = '#ffe9b8';
      for (let k = 0; k < 8; k++) {
        const w = (k * Math.PI) / 4,
          l = r * (k % 2 ? 0.5 : 0.98),
          f = g.createLinearGradient(x, y, x + Math.cos(w) * l, y + Math.sin(w) * l);
        f.addColorStop(0, 'rgba(255,233,184,.95)');
        f.addColorStop(1, 'rgba(255,233,184,0)');
        g.strokeStyle = f;
        g.globalAlpha = a * 0.85;
        g.lineWidth = k % 2 ? 1 : 1.6;
        g.beginPath();
        g.moveTo(x, y);
        g.lineTo(x + Math.cos(w) * l, y + Math.sin(w) * l);
        g.stroke();
      }
      g.globalCompositeOperation = 'source-over';
      return;
    }
    if (n.tipo === 'fonte') {
      const r = 9 * s;
      g.globalAlpha = a;
      g.fillStyle = '#081528';
      g.strokeStyle = cor ? css(cor, 1) : '#dfe7ea';
      g.lineWidth = 1.5;
      g.beginPath();
      for (let k = 0; k < 6; k++) {
        const w = (k * TAU) / 6 + Math.PI / 6;
        if (k) g.lineTo(x + Math.cos(w) * r, y + Math.sin(w) * r);
        else g.moveTo(x + Math.cos(w) * r, y + Math.sin(w) * r);
      }
      g.closePath();
      g.fill();
      g.stroke();
      luz(r * (1.1 + q_), cor || COR.marmore, 0.75);
    } else if (n.tipo === 'robo') {
      const r = 9.5 * s,
        e = n.est || {};
      g.globalAlpha = a;
      g.fillStyle = '#081528';
      g.beginPath();
      g.arc(x, y, r, 0, TAU);
      g.fill();
      g.lineWidth = 1.2;
      g.strokeStyle = 'rgba(213,226,238,.42)';
      g.stroke();
      g.fillStyle = e.mau ? '#ff6b6b' : '#d5e2ee';
      g.fillRect(x - r * 0.3, y - r * 0.3, r * 0.6, r * 0.6);
      volta(x, y, r, e, a, t);
      if (cor) luz(r * (1.4 + q_), cor, q_);
    } else {
      const r = 6.5 * s;
      luz(r * (2.5 + q_), cor || COR.decisao, 0.95);
      g.globalAlpha = a * 0.8;
      g.strokeStyle = cor ? css(cor, 1) : '#cdbcff';
      g.lineWidth = 1.1;
      const v = q_ > 0.05 ? t * 1.6 : 0;
      [0, 1, 2].forEach(k => {
        g.beginPath();
        g.ellipse(x, y, r * 2.05, r * 0.8, (k * Math.PI) / 3 + v * 0.4, 0, TAU);
        g.stroke();
      });
      if (n.est && n.est.volta != null) volta(x, y, r * 2.5, n.est, a, t);
    }
  }
  // Anel de um robô: a volta completa é o tempo entre dois ciclos; os três arcos só rodam enquanto trabalha
  function volta(x, y, r, e, a, t) {
    if (e.volta != null) {
      g.globalAlpha = a;
      g.strokeStyle = e.mau ? '#ff6b6b' : '#ffd98a';
      g.lineWidth = 2;
      g.beginPath();
      g.arc(x, y, r + 3.5, -Math.PI / 2, -Math.PI / 2 + e.volta * TAU);
      g.stroke();
    }
    if (e.trabalha) {
      g.globalAlpha = a;
      g.strokeStyle = '#58e0a2';
      g.lineWidth = 1.6;
      const v = calmo.matches ? 0 : t * 2.4;
      for (let k = 0; k < 3; k++) {
        g.beginPath();
        g.arc(x, y, r + 7.5, v + (k * TAU) / 3, v + (k * TAU) / 3 + 1.1);
        g.stroke();
      }
    }
  }

  function cometas(tm) {
    g.globalCompositeOperation = 'lighter';
    const vivos = [];
    S.cometas.forEach(c => {
      const u = (tm - c.t0) / c.dur;
      if (u >= 1) {
        if (c.fim) c.fim(c);
        return;
      }
      if (u < 0) {
        vivos.push(c);
        return;
      }
      vivos.push(c);
      const h = u < 0.5 ? 2 * u * u : 1 - Math.pow(-2 * u + 2, 2) / 2,
        n = S.qual < 1 ? 7 : 12,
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
      const r = (5 + c.forca * 8) * ps;
      g.globalAlpha = foc;
      g.drawImage(brilho(c.cor), px - r, py - r, r * 2, r * 2);
    });
    S.cometas = vivos.concat(S.cometas.filter(c => c.t0 >= tm && !vivos.includes(c)));
    S.ondas = S.ondas.filter(o => tm - o.t0 < 900);
    g.globalCompositeOperation = 'source-over';
    S.ondas.forEach(o => {
      const u = (tm - o.t0) / 900,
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
  function rotulos(tm, pl) {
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
    const max = tel ? 26 : 60;
    let k = 0;
    L.forEach(o => {
      const n = o[1];
      if (k >= max && o[0] < 300) return;
      const grande = n === S.sel || n === S.sobre;
      let tam = n.def ? (tel ? 12 : 13) : n.tipo === 'pais' ? (tel ? 11.5 : 12.5) : 12,
        txt = n.nome,
        cor = n.def ? '#edf0ea' : n.tipo === 'pais' ? '#a9c6e2' : '#edf0ea';
      if (n.tipo === 'pais' && n.p && n.p.n > 1) txt += ' ' + n.p.n;
      if (n.tipo === 'centro') {
        cor = '#ffe6b0';
        tam += 2;
      }
      if (grande) tam += 1;
      const cabe = tel ? 24 : 34;
      if (txt.length > cabe && !grande) txt = txt.slice(0, cabe - 1) + '…';
      const c = letreiro(txt, tam, n.def || grande ? 700 : 500, cor),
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
      const serve = q => livre(q[0] + 4, q[1] + 5, c.w - 8, c.h - 10);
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
        (n === S.sel || n === S.sobre ? 1 : n.def ? (S.plano > 0.5 || S.sel ? 1 : prende(1 + n.d / 150, 0.42, 1)) : prende(0.8 + n.d / 900, 0.5, 1));
      g.drawImage(n.lc, n.lx, n.ly, n.lc.w, n.lc.h);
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
        const c = letreiro(h + ' h', 11.5, 700, '#7ea6c9'),
          x = T.sx - c.w / 2,
          y = T.sy - c.h / 2;
        if (!livre(x, y, c.w, c.h)) return;
        g.globalAlpha = 0.95;
        g.drawImage(c, x, y, c.w, c.h);
      });
    S.frases = S.frases.filter(f => tm - f.t0 < 1700);
    S.frases.forEach(f => {
      const u = (tm - f.t0) / 1700,
        k = S.frases.filter(o => o.n === f.n && o.t0 > f.t0).length;
      f.sobe = (f.sobe || 0) + (k * 16 - (f.sobe || 0)) * 0.25;
      const c = letreiro(f.txt, 13, 700, css(f.cor, 1));
      g.globalAlpha = Math.min(1, (1 - u) * 2) * f.n.vida;
      g.drawImage(c, f.n.sx - c.w / 2, f.n.sy - 30 - f.sobe - u * 14 - c.h / 2, c.w, c.h);
    });
    g.globalAlpha = 1;
  }

  // ---------------------------------------------------------------- linha do tempo
  let barras = null;
  const largFita = {w: 0, h: 0};
  const xDe = t => {
    const a = S.ref - HORAS_ATRAS * H;
    return ((t - a) / ((HORAS_ATRAS + HORAS_FRENTE) * H)) * largFita.w;
  };
  function fazFita() {
    const r = fita.getBoundingClientRect(),
      e = S.dpr;
    largFita.w = r.width;
    largFita.h = r.height;
    fita.width = r.width * e;
    fita.height = r.height * e;
    S.ref = relogio();
    barras = document.createElement('canvas');
    barras.width = fita.width;
    barras.height = fita.height;
    const x = barras.getContext('2d');
    x.scale(e, e);
    const w = r.width,
      h = r.height - 16,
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
        const a = (alto * c[k]) / c.s;
        y -= a;
        x.globalAlpha = fut ? 0.38 : 0.92;
        x.fillStyle = css(COR[k], 1);
        x.fillRect(i * lw + 0.4, y, Math.max(1, lw - 1), Math.max(0.8, a - 0.3));
      });
    });
    x.globalAlpha = 1;
    x.fillStyle = 'rgba(160,196,228,.3)';
    x.fillRect(0, h, w, 1);
    x.font = '500 11px Jura, system-ui';
    x.fillStyle = '#9fb0c4';
    x.textBaseline = 'alphabetic';
    x.textAlign = 'center';
    const cada = w < 520 ? 6 : 3;
    for (let t = Math.ceil(ini / H) * H; t < ini + (HORAS_ATRAS + HORAS_FRENTE) * H; t += H) {
      const hh = O.horaDe(t),
        z = Number(hh.slice(0, 2));
      if (z % cada) continue;
      const px = ((t - ini) / passo_) * lw;
      if (px < 16 || px > w - 16) continue;
      x.fillRect(px, h, 1, 3);
      x.fillText(z + ' h', px, r.height - 2);
    }
  }
  function pintaFita() {
    if (!barras) return;
    const e = S.dpr,
      h = largFita.h - 16;
    q.setTransform(1, 0, 0, 1, 0, 0);
    q.clearRect(0, 0, fita.width, fita.height);
    q.drawImage(barras, 0, 0);
    q.scale(e, e);
    const xa = xDe(relogio());
    q.fillStyle = '#ffd98a';
    q.fillRect(xa - 0.75, 0, 1.5, h + 2);
    if (S.modo === 'rever') {
      const x = xDe(S.t);
      q.fillStyle = 'rgba(237,240,234,.1)';
      q.fillRect(0, 0, x, h);
      q.fillStyle = '#edf0ea';
      q.fillRect(x - 1, 0, 2, h + 2);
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
        q.fillRect(xDe(S.marca) - 0.75, 0, 1.5, h);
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
    novos.forEach(e => l.prepend(el('li', {}, linhaEv(e))));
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
    telegram: 'Recebe o alerta «Overs altos».',
    codigo: 'Alterações ao código do projeto.',
    pensador: 'Procura quedas que costumam acertar e segue o que escolhe.',
    cerebro: 'Procura padrões que levam a acerto e confirma-os com jogos novos.',
    lab: 'Mede se um mercado antecipa os outros e corre o teste final das seis estratégias.',
    overs: 'Avisa quando três ou mais linhas Over caem 10 % no mesmo jogo.',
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
          ['Pedidos falhados em 24 h', String(meus.filter(e => e.erro).length)]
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
    const s = (d, extra) => {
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
      el('p', {cls: 'frase'}, 'Nada se mexe sem motivo: cada luz é um acontecimento com hora, tirado dos registos do projeto.'),
      el('h3', {}, 'A montanha'),
      ul(
        it([c(4, '#ffe9b8')], 'O cume é o goal-roi. Uma luz que sobe a encosta é uma nova fotografia das odds, de 20 em 20 minutos.'),
        it(
          [c(4, '#b79dff'), ['ellipse', {cx: 11, cy: 11, rx: 9, ry: 3.6, fill: 'none', stroke: '#cdbcff'}]],
          'Junto ao cume, quem decide: Pensador, Cérebro, Lab e alertas.'
        ),
        it(
          [c(6, 'none', '#d5e2ee'), ['path', {d: 'M11 2a9 9 0 0 1 9 9', fill: 'none', stroke: '#ffd98a', 'stroke-width': 2}]],
          'A meio, os robôs. O arco dourado dá a volta até ao próximo ciclo; os arcos verdes rodam enquanto trabalham.'
        ),
        it(
          [['path', {d: 'M11 3l7 4v8l-7 4-7-4V7z', fill: 'none', stroke: '#dfe7ea', 'stroke-width': 1.5}]],
          'Na base, as fontes de dados e o Telegram.'
        )
      ),
      el('h3', {}, 'O mundo'),
      ul(
        it(
          [c(4, '#edf0ea')],
          'Um ponto é um jogo por começar. Quanto mais perto da montanha, menos falta: os anéis marcam 1, 3, 6, 12 e 24 horas. Os maiores são os que mais mexeram.'
        ),
        it([c(3.5, '#edf0ea'), c(8, 'none', '#58e0a2')], 'No sopé, os jogos em curso; o arco verde é o tempo jogado.'),
        it([c(4, 'none', '#9fb0c4')], 'Por baixo do mundo, os que acabaram e esperam resultado. A verde, os que já o têm.'),
        it([c(6, '#0a1a30', '#86b4dc')], 'Os países seguem a ordem do mapa, de oeste para leste.')
      ),
      el('h3', {}, 'As luzes'),
      ul(
        ...Object.keys(O.GRUPOS).map(k =>
          it(
            [c(5, css(COR[k], 1))],
            {
              golos: 'Odds de golos a mexer.',
              resultado: 'Odds do vencedor ou do handicap a mexer.',
              decisao: 'Uma decisão do Pensador, do Cérebro ou das Quedas múltiplas.',
              alerta: 'Um alerta enviado para o Telegram.',
              jogo: 'Um jogo que começou ou recebeu resultado.',
              robo: 'Trabalho dos robôs, erros das fontes e código novo.'
            }[k]
          )
        )
      ),
      el(
        'p',
        {cls: 'mudo'},
        '«Em direto» repete a última hora com dados, porque as odds só chegam de 20 em 20 minutos. O estado dos robôs é o do momento. Arrasta a linha do tempo para ver outra hora.'
      )
    );
  }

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
          el('b', {}, 'Em direto, ' + O.horaDe(t) + '.'),
          ' Odds lidas às ' +
            O.horaDe(m) +
            (r.mau ? '; a recolha está atrasada.' : r.proximo && r.proximo > t ? ', as próximas por volta das ' + O.horaDe(r.proximo) + '.' : '.')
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
    const antes = S.dadosAte;
    junta();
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
    if (S.modo === 'direto') S.E.filter(e => e.g === 'robo' && !antes.has(chave(e)) && e.t > relogio() - 10 * MIN && e.t <= relogio()).forEach(acontece);
    fazFita();
    if (S.sel) ficha();
  }
  function github() {
    if (CFG.demo) return Promise.resolve();
    S.ultGh = Date.now();
    const pr = Date.now() - (S.ghPr) > 14 * MIN;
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
  function dados() {
    return Promise.all([
      ler(CFG.vivo).then(x => {
        S.V = x;
      }),
      ler(CFG.lab)
        .then(x => {
          S.L = x;
        })
        .catch(() => {})
    ]);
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
        S.entrada = performance.now();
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
    if (t > (S.ghEspera) && t - (S.ultGh) > 150000) {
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
  const vista = p => {
    S.planoAlvo = p;
    $('v3d').setAttribute('aria-pressed', String(!p));
    $('vplano').setAttribute('aria-pressed', String(!!p));
    if (!S.sel) voa({x: 0, y: 66, z: 0}, distBase());
  };
  $('v3d').onclick = () => vista(0);
  $('vplano').onclick = () => vista(1);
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
    const n = S.pronto && rato && !dedos.size ? sob(rato.x, rato.y) : null;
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
        rato = {x: e.clientX, y: e.clientY};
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
    S.W = window.innerWidth;
    S.H = window.innerHeight;
    S.dpr = Math.min(window.devicePixelRatio || 1, 2);
    const e = S.dpr * S.qual;
    tela.width = Math.round(S.W * e);
    tela.height = Math.round(S.H * e);
    letras.clear();
    pintaFundo();
    if (!manter && !S.sel) cam.dist = distBase();
    if (S.pronto) fazFita();
  }
  function entra(u) {
    cam.pitch = mistura(1.25, 0.37, u);
    cam.dist = distBase() * mistura(1.9, 1, u);
    cam.yaw = mistura(-2.1, -0.55, u);
  }
  let ult = 0,
    lento = 0,
    seg = 0,
    larguraAnt = 0;
  function quadro(tm) {
    requestAnimationFrame(quadro);
    // poupa bateria: 30 imagens por segundo no telemóvel, 60 com o dedo no ecrã
    if (tm - ult < (S.W < 820 && !dedos.size ? 22 : 13)) return;
    if (!S.pronto) {
      // sem dados ainda: a montanha vista de cima, de onde parte a entrada
      ult = tm;
      if (!calmo.matches) entra(0);
      pinta(tm);
      return;
    }
    const dt = Math.min(400, tm - ult || 16);
    ult = tm;
    lento = lento * 0.95 + dt * 0.05;
    if (lento > 34 && S.qual > 0.55 && tm - S.entrada > 5000 && !document.hidden) {
      S.qual = Math.max(0.5, S.qual - 0.2);
      lento = 18;
      mede(true);
    }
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
    if (!calmo.matches && !S.sel && !S.sobre && S.plano < 0.5 && tm > cam.parado) cam.yaw += dt * 0.000042;
    const en = tm - S.entrada;
    if (en < 2600 && !calmo.matches) entra(1 - Math.pow(1 - en / 2600, 3));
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
      if (S.sel && tm - S.ultFicha > (S.modo === 'rever' ? 5000 : 30000) && tm - S.toqueFicha > 1500 && !document.querySelector('#ficha :focus')) ficha();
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
  window.VisaoOlimpo = {estado: S, camara: cam, abre: abre};
})();
