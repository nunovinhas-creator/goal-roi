// Visão do Olimpo no navegador (Chromium/Playwright, sem rede: tudo o que a página pede é respondido aqui).
//   node tests/olimpo_pagina.cjs                    -> arranque, passagem do tempo, falhas e telemóvel
//   OLIMPO_SHOTS=pasta node tests/olimpo_pagina.cjs -> também grava imagens
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const http = require('node:http');
const assert = require('node:assert/strict');
const {chromium} = require('playwright');

const DOCS = path.join(__dirname, '..', 'docs');
const FIXO = JSON.parse(fs.readFileSync(path.join(__dirname, 'fixtures', 'olimpo.json'), 'utf8'));
const TIPOS = {'.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8', '.css': 'text/css', '.woff2': 'font/woff2', '.json': 'application/json'};
const SHOTS = process.env.OLIMPO_SHOTS;

const servidor = http.createServer((req, res) => {
  const f = path.join(DOCS, decodeURIComponent(new URL(req.url, 'http://x').pathname));
  if (!f.startsWith(DOCS) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { res.writeHead(404); return res.end(); }
  res.writeHead(200, {'content-type': TIPOS[path.extname(f)] || 'application/octet-stream'});
  res.end(fs.readFileSync(f));
});

// Abre a página às 12:05 de 23/12/2026 com a amostra real; «mundo» diz o que cada endereço responde.
// Por omissão desenha em 2D, que é rápido sem placa gráfica; a cena em WebGL2 tem um teste próprio.
async function abre(browser, mundo, aparelho, opcoes = {gl: false}) {
  const ctx = await browser.newContext(Object.assign({viewport: {width: 1366, height: 700}, timezoneId: 'Europe/Lisbon'}, aparelho));
  const page = await ctx.newPage(), erros = [], pedidos = [];
  page.on('pageerror', e => erros.push(e.message));
  page.on('console', m => { if ((m.type() === 'error' && !/Failed to load resource/.test(m.text())) || /Visão do Olimpo/.test(m.text())) erros.push('consola: ' + m.text()); });
  await page.addInitScript(o => { window.OLIMPO = o; }, opcoes);
  if (opcoes.conta) await page.addInitScript(() => {
    // conta as imagens postas no grafo ao tamanho certo e em píxeis inteiros, e as outras
    const de = CanvasRenderingContext2D.prototype.drawImage;
    window.certas = window.tortas = 0;
    CanvasRenderingContext2D.prototype.drawImage = function (i, ...x) {
      if (this.canvas.id === 'tela') {
        const m = this.getTransform(), oito = x.length === 8, [X, Y, w, h] = oito ? x.slice(4) : [x[0], x[1], x[2] ?? i.width, x[3] ?? i.height];
        const certa = [m.a * X + m.e, m.d * Y + m.f].every(Number.isInteger) && !m.b && !m.c && m.a * w === (oito ? x[2] : i.width) && m.d * h === (oito ? x[3] : i.height);
        window[certa ? 'certas' : 'tortas']++;
      }
      return de.call(this, i, ...x);
    };
  });
  if (opcoes.semWebGL) await page.addInitScript(() => {
    const de = HTMLCanvasElement.prototype.getContext;
    HTMLCanvasElement.prototype.getContext = function (t, ...x) { return t === 'webgl2' ? null : de.call(this, t, ...x); };
  });
  if (!opcoes.relogioReal) await page.clock.install({time: new Date(FIXO.agora)});
  const json = (r, o) => r.fulfill({status: 200, headers: {'access-control-allow-origin': '*'}, contentType: 'application/json', body: JSON.stringify(o)});
  await page.route(u => u.hostname !== '127.0.0.1', r => {
    const u = r.request().url();
    pedidos.push(u);
    if (mundo.semRede) return r.abort();
    const tarde = (n, f) => setTimeout(() => f().catch(() => {}), n * (mundo.compasso || 0)); // a página pode já ter fechado
    if (u.endsWith('/pinnapi-dados/pinnapi.json')) return json(r, mundo.vivo);
    if (u.endsWith('/cross-market-painel-dados/cross_market.json')) return tarde(3, () => json(r, mundo.lab));
    if (u.startsWith('https://api.github.com/repos/nunovinhas-creator/goal-roi/')) {
      if (mundo.limite) return r.fulfill({status: 403, headers: {'access-control-allow-origin': '*', 'access-control-expose-headers': 'x-ratelimit-reset',
        'x-ratelimit-reset': String(Date.parse(FIXO.agora) / 1000 + 1500)}, body: '{}'});
      return tarde(1, () => json(r, u.includes('/actions/runs') ? mundo.runs : mundo.pulls));
    }
    erros.push('pedido inesperado: ' + u);
    return r.abort();
  });
  await page.goto('http://127.0.0.1:' + servidor.address().port + '/olimpo.html');
  return {ctx, page, erros, pedidos};
}
const mundo = o => Object.assign(structuredClone(FIXO), o);
const pronto = page => page.waitForSelector('html[data-pronto="1"]', {state: 'attached', timeout: 60000});
const emWebGL = page => page.waitForSelector('html[data-cena="webgl"]', {state: 'attached', timeout: 60000}); // depois de compilada
// O relógio simulado só se mexe parado: se um salto apanhasse um passo em tempo real a meio, o fim desse passo punha-o para trás
const para = async page => {
  await page.clock.pauseAt(new Date(await page.evaluate(() => Date.now()) + 1000));
  await new Promise(r => setTimeout(r, 100));
};
const salta = async (page, quanto) => { await para(page); await page.clock.fastForward(quanto); await page.clock.resume(); };
const texto = (page, s) => page.locator(s).innerText();
const foto = async (page, nome) => { if (SHOTS) { fs.mkdirSync(SHOTS, {recursive: true}); await page.screenshot({path: path.join(SHOTS, nome + '.png')}); } };
const ate = async (faz, serve, que) => {
  for (let i = 0; i < 100; i++) { if (serve(await faz())) return; await new Promise(r => setTimeout(r, 100)); }
  assert.fail(que + ': ' + JSON.stringify(await faz()));
};

const TESTES = {
  async 'arranca com os dados e responde a cliques'(b) {
    const m = mundo(), {ctx, page, erros} = await abre(b, m);
    await pronto(page);
    await ate(() => texto(page, '#estado'), t => /^Em direto, 12:05:\d\d Odds lidas às 12:03\. Novas dentro de 1\d:\d\d\.$/.test(t), 'estado');
    assert.ok(await page.locator('#lista li').count() > 5);
    assert.match(await texto(page, '#filtros'), /Golos[\s\S]*Vencedor e handicap[\s\S]*Decisões[\s\S]*Alertas[\s\S]*Inícios e resultados[\s\S]*Robôs e código/);
    await page.fill('#procura', 'erzur');
    await page.keyboard.press('Enter');
    const f = await texto(page, '#ficha');
    assert.match(f, /Erzurumspor – Antalyaspor[\s\S]*Turquia, Cup[\s\S]*Começa às 13:00[\s\S]*Odds da Pinnacle[\s\S]*Quem está de olho/);
    await foto(page, 'jogo');
    await page.keyboard.press('Escape');
    assert.equal(await page.locator('#ficha').isHidden(), true);
    await page.click('#ler');
    assert.match(await texto(page, '#legenda'), /é um acontecimento com hora[\s\S]*são cenário/);
    assert.match(await texto(page, '.fontes'), /Dados: pinnapi · Casa: Pinnacle · Resultados: BSD/);
    await page.click('#vplano');
    await page.click('#rever');
    await ate(() => texto(page, '#estado'), t => /^A rever 22\/12 às \d\d:\d\d$/.test(t), 'rever');
    await page.click('#direto');
    assert.match(await texto(page, '#estado'), /^Em direto/);
    await foto(page, 'plano');
    return [ctx, erros];
  },

  async 'mostra o que chega entretanto'(b) {
    const m = mundo(), {ctx, page, erros} = await abre(b, m);
    await pronto(page);
    // 3 min depois: o GitHub já dá uma execução nova dos testes
    m.runs.workflow_runs.unshift({path: '.github/workflows/tests.yml', status: 'in_progress', conclusion: null, run_started_at: '2026-12-23T12:06:30Z',
      created_at: '2026-12-23T12:06:30Z', updated_at: '2026-12-23T12:06:30Z', html_url: 'https://github.com/nunovinhas-creator/goal-roi/actions/runs/1'});
    await salta(page, '03:00');
    await ate(() => texto(page, '#lista'), t => /12:06\s*Testes\s*Começou a trabalhar/.test(t), 'execução nova');
    // e a recolha seguinte publica: a página passa a contar o que acabou de chegar, mesmo que o GitHub responda a meio da leitura
    m.compasso = 300;
    m.vivo.generated_at_utc = '2026-12-23T12:23:10Z';
    m.vivo.drops_api = {at: '2026-12-23T12:23:00Z', rows: [{category: 'golos', market: 'total', designation: 'over', points: 4.5, from: 2.1, to: 1.9, drop_pct: 9.5,
      ts: Date.parse('2026-12-23T12:21:00Z'), is_live: false, event_id: 1642282846, league: 'Turkey - Cup', home: 'Erzurumspor'}].concat(m.vivo.drops_api.rows)};
    await salta(page, '20:00');
    await ate(() => texto(page, '#estado'), t => /Odds lidas às 12:23/.test(t), 'recolha nova');
    await ate(() => texto(page, '#lista'), t => /12:21\s*Erzurumspor – Antalyaspor\s*Mais de 4,5: odd de 2,10 para 1,90/.test(t), 'queda nova');
    return [ctx, erros];
  },

  async 'a câmara de cinema vai aos jogos e larga quando lhe mexem'(b) {
    const {ctx, page, erros} = await abre(b, mundo(), {viewport: {width: 900, height: 560}});
    await pronto(page);
    const ve = () => page.evaluate(() => {
      const S = VisaoOlimpo.estado, c = VisaoOlimpo.camara;
      return {filme: S.filme, longe: Math.hypot(c.x, c.z), dist: c.dist, yaw: c.yaw, legenda: S.chamada && S.chamada.tit, num: S.chamada && S.chamada.num};
    });
    await para(page);
    let v = await ve();
    assert.equal(v.filme, true);
    for (let i = 0; i < 40 && !(v.longe > 120 && v.dist < 700 && v.legenda); i++) { await page.clock.runFor(700); v = await ve(); }
    assert.ok(v.longe > 120 && v.dist < 700, 'a câmara não saiu do centro: ' + JSON.stringify(v));
    assert.match(v.legenda, / – /);
    assert.match(v.num, /→|pp|a \d|\d/);
    await foto(page, 'filme');
    // um arrasto pára-a; «3D» entrega o comando
    await page.mouse.move(30, 400);
    await page.mouse.down();
    await page.mouse.move(120, 410, {steps: 4});
    await page.mouse.up();
    const a = await ve();
    await page.clock.runFor(1200);
    const d = await ve();
    assert.ok(Math.abs(a.yaw - d.yaw) < 0.01 && Math.abs(a.dist - d.dist) < 1, 'a câmara não largou');
    await page.click('#v3d');
    await page.clock.runFor(3000);
    v = await ve();
    assert.equal(v.filme, false);
    assert.ok(v.longe < 1, 'em 3D a câmara não devia sair do centro');
    return [ctx, erros];
  },

  async 'WebGL2: a cena tem muitas cores e nenhuma falha'(b) {
    // com menos movimento a cena fica parada: a imagem é sempre a mesma, por mais lenta que seja a máquina
    const {ctx, page, erros} = await abre(b, mundo(), {viewport: {width: 900, height: 560}, reducedMotion: 'reduce'}, {nivel: 3, relogioReal: true});
    await pronto(page);
    await emWebGL(page);
    // lê a imagem em ponto pequeno, num quadro em que a página acabou de desenhar: depois disso o navegador limpa-a
    const r = await page.evaluate(() => new Promise(ok => {
      const S = VisaoOlimpo.estado, fim = S.quadros + 8;
      let antes = S.quadros;
      const f = () => {
        const novo = S.quadros !== antes;
        antes = S.quadros;
        if (!novo || S.quadros < fim) return requestAnimationFrame(f);
        const c = document.createElement('canvas');
        c.width = 90; c.height = 56;
        const x = c.getContext('2d', {willReadFrequently: true});
        x.drawImage(document.getElementById('cena'), 0, 0, 90, 56);
        const d = x.getImageData(0, 0, 90, 56).data, tons = new Array(12).fill(0);
        let preto = 0;
        for (let i = 0; i < d.length; i += 4) {
          const a = Math.max(d[i], d[i + 1], d[i + 2]), m = Math.min(d[i], d[i + 1], d[i + 2]), k = a - m;
          if (a <= 2) preto++;
          if (a < 50 || k < a * 0.35) continue;
          const h = a === d[i] ? ((d[i + 1] - d[i + 2]) / k + 6) % 6 : a === d[i + 1] ? (d[i + 2] - d[i]) / k + 2 : (d[i] - d[i + 1]) / k + 4;
          tons[Math.floor(h * 2) % 12]++;
        }
        ok({preto: preto / (d.length / 4), tons});
      };
      requestAnimationFrame(f);
    }));
    assert.ok(r.preto < 0.05, 'zonas pretas: ' + r.preto);
    assert.ok(r.tons.filter(n => n > 12).length >= 5, 'poucas cores: ' + r.tons);
    await foto(page, 'webgl');
    return [ctx, erros];
  },

  async 'WebGL2: a imagem tem sempre os píxeis do ecrã e nenhum texto fica a meio de um'(b) {
    // o detalhe mínimo, com e sem WebGL2, num ecrã normal e com o Windows a 125 %
    let ctx, page, erros;
    for (const [opcoes, dpr] of [[{nivel: 4}, 1], [{gl: false, nivel: 3}, 1], [{gl: false, nivel: 3}, 1.25]]) {
      if (ctx) { assert.deepEqual(erros, []); await ctx.close(); }
      ({ctx, page, erros} = await abre(b, mundo(), {viewport: {width: 900, height: 560}, deviceScaleFactor: dpr}, Object.assign({conta: true}, opcoes)));
      await pronto(page);
      if (opcoes.gl !== false) await emWebGL(page);
      await para(page);
      await page.clock.runFor(1500);
      const r = await page.evaluate(() => {
        const t = document.getElementById('tela'), c = document.getElementById('cena');
        return {tela: [t.width, t.height], cena: [c.width, c.height], certas: window.certas, tortas: window.tortas};
      });
      assert.deepEqual(r.tela, [900 * dpr, 560 * dpr]);
      if (opcoes.gl !== false) assert.deepEqual(r.cena, r.tela);
      assert.ok(r.certas > 500, 'nada desenhado: ' + JSON.stringify(r));
      assert.equal(r.tortas, 0, 'imagens ampliadas ou fora dos píxeis');
    }
    return [ctx, erros];
  },

  async 'WebGL2: um aparelho lento perde efeitos, nunca nitidez'(b) {
    const {ctx, page, erros} = await abre(b, mundo(), {viewport: {width: 640, height: 400}}, {});
    await pronto(page);
    await emWebGL(page);
    const ve = () => page.evaluate(() => {
      const S = VisaoOlimpo.estado, t = document.getElementById('tela'), c = document.getElementById('cena');
      return {modo: document.documentElement.dataset.cena, nivel: S.nivel, tela: t.width, cena: c.width};
    });
    // o relógio salta 130 ms de imagem para imagem, como se a placa gráfica não chegasse
    await para(page);
    const passou = [];
    for (let i = 0; i < 400; i++) {
      await page.clock.fastForward(130);
      const v = await ve();
      assert.equal(v.tela, 640);
      if (v.modo === 'webgl') assert.equal(v.cena, 640);
      const k = v.modo + v.nivel;
      if (passou.at(-1) !== k) passou.push(k);
      if (v.modo === '2d' && v.nivel === 3) break;
    }
    assert.ok(passou.includes('webgl4') && passou.at(-1) === '2d3', 'degraus: ' + passou);
    assert.deepEqual(passou, passou.slice().sort((x, y) => (x[0] === y[0] ? x.localeCompare(y) : x[0] === 'w' ? -1 : 1)), 'só devia descer: ' + passou);
    // na visita seguinte começa um degrau acima do último, já em 2D
    await page.reload();
    await pronto(page);
    const v = await ve();
    assert.deepEqual([v.modo, v.nivel, v.tela], ['2d', 2, 640]);
    return [ctx, erros];
  },

  async 'sem WebGL2 desenha em 2D'(b) {
    const {ctx, page, erros} = await abre(b, mundo(), {}, {semWebGL: true});
    await pronto(page);
    assert.equal(await page.evaluate(() => document.documentElement.dataset.cena), '2d');
    assert.equal(await page.locator('#cena').isHidden(), true);
    await ate(() => texto(page, '#estado'), t => /^Em direto/.test(t), 'estado');
    // com a câmara virada para um jogo, a frente da montanha continua a ser a frente: a curva do sopé desenha-se com força
    const forca = await page.evaluate(() => new Promise(ok => {
      const S = VisaoOlimpo.estado, c = VisaoOlimpo.camara, P = CanvasRenderingContext2D.prototype, {beginPath, lineTo, stroke} = P, fim = S.quadros + 5;
      let m = 0, linhas = 0;
      S.entrada = -1e9;
      Object.assign(c, {x: Math.sin(c.yaw) * 330, z: Math.cos(c.yaw) * 330, parado: 1e12});
      P.beginPath = function () { linhas = 0; return beginPath.call(this); };
      P.lineTo = function (x, y) { linhas++; return lineTo.call(this, x, y); };
      P.stroke = function (...x) {
        if (linhas > 10 && this.canvas.id === 'tela' && this.strokeStyle === '#1a48ff') m = Math.max(m, this.globalAlpha); // traços vazios não contam
        return stroke.apply(this, x);
      };
      const f = () => { if (S.quadros < fim) return requestAnimationFrame(f); Object.assign(P, {beginPath, lineTo, stroke}); ok(m); };
      f();
    }));
    assert.ok(forca > 0.5, 'montanha apagada de perto: ' + forca);
    await foto(page, '2d');
    return [ctx, erros];
  },

  async 'texto vindo dos dados nunca é lido como página'(b) {
    const m = mundo(), mau = '<img src=x onerror="document.title=\'mau\'">';
    m.lab.jogos.concat(m.vivo.upcoming).forEach(j => { if (j.casa) j.casa += mau; if (j.home) j.home += mau; });
    m.pulls[0].title = 'ScanGoal ' + mau;
    const {ctx, page, erros} = await abre(b, m);
    await pronto(page);
    await page.evaluate(() => VisaoOlimpo.abre('codigo'));
    assert.match(await texto(page, '#ficha'), /bot <img src=x/);
    assert.equal(await page.locator('img').count(), 0);
    assert.equal(await page.title(), 'Visão do Olimpo');
    assert.doesNotMatch(await page.locator('body').innerText(), /scan\s*goal/i);
    return [ctx, erros];
  },

  async 'sem rede diz o que se passa e recupera'(b) {
    const m = mundo({semRede: true}), {ctx, page, erros} = await abre(b, m);
    await ate(() => texto(page, '#estado'), t => /^Os dados não chegaram\. Verifica a ligação\. Tentar outra vez$/.test(t.trim()), 'aviso');
    await page.click('#rever');                                                  // sem dados, os comandos do tempo não fazem nada
    await page.click('#direto');
    await page.locator('#fita').press('ArrowLeft');
    await page.locator('#fita').click();
    await page.waitForTimeout(1300);                                             // o aviso fica até haver dados
    assert.match(await texto(page, '#estado'), /^Os dados não chegaram/);
    m.semRede = false;
    await page.click('#estado button');
    await pronto(page);
    return [ctx, erros];
  },

  async 'limite do GitHub não pára a página'(b) {
    const m = mundo({limite: true}), {ctx, page, erros} = await abre(b, m);
    await pronto(page);
    await page.evaluate(() => VisaoOlimpo.abre('liquidacao'));
    await ate(async () => { await page.evaluate(() => VisaoOlimpo.abre('liquidacao')); return texto(page, '#ficha'); },
      t => /Estado por confirmar no GitHub\.[\s\S]*volta às 12:30/.test(t), 'limite');
    return [ctx, erros];
  },

  async 'cabe no telemóvel'(b) {
    const m = mundo(), {ctx, page, erros} = await abre(b, m, {viewport: {width: 393, height: 780}, isMobile: true, hasTouch: true, deviceScaleFactor: 2});
    await pronto(page);
    await page.tap('#pega');
    assert.ok(await page.locator('#lista li').first().isVisible());
    await page.evaluate(() => VisaoOlimpo.abre('pensador'));
    assert.match(await texto(page, '#ficha'), /Pensador[\s\S]*35 em 55/);
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= 393));
    const baixos = await page.evaluate(() => [...document.querySelectorAll('.cmd button, .pe button, #pega')].filter(x => x.offsetParent && x.getBoundingClientRect().height < 42).length);
    assert.equal(baixos, 0);
    await foto(page, 'telemovel');
    return [ctx, erros];
  }
};

(async () => {
  await new Promise(r => servidor.listen(0, '127.0.0.1', r));
  // A placa gráfica simulada só serve os testes da cena: no resto, faria o desenho em 2D passar por ela, muito devagar
  const normal = await chromium.launch({args: ['--no-sandbox']});
  const comWebGL = await chromium.launch({args: ['--no-sandbox', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--disable-accelerated-2d-canvas',
    '--disable-gpu-compositing', '--disable-gpu-rasterization']});
  let mau = 0;
  for (const [nome, corre] of Object.entries(TESTES)) {
    const t0 = Date.now();
    try {
      const [ctx, erros] = await corre(nome.startsWith('WebGL2: ') ? comWebGL : normal);
      assert.deepEqual(erros, []);
      await ctx.close();
      console.log('ok - ' + nome + ' (' + Math.round((Date.now() - t0) / 1000) + ' s)');
    } catch (e) { mau++; console.log('FALHOU - ' + nome + '\n' + (e.stack || e)); }
  }
  await normal.close();
  await comWebGL.close();
  servidor.close();
  process.exit(mau ? 1 : 0);
})();
