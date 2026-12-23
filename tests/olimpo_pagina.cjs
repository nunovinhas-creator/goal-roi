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

// Abre a página às 12:05 de 23/12/2026 com a amostra real; «mundo» diz o que cada endereço responde
async function abre(browser, mundo, aparelho) {
  const ctx = await browser.newContext(Object.assign({viewport: {width: 1366, height: 700}, timezoneId: 'Europe/Lisbon'}, aparelho));
  const page = await ctx.newPage(), erros = [], pedidos = [];
  page.on('pageerror', e => erros.push(e.message));
  page.on('console', m => { if (m.type() === 'error' && !/Failed to load resource/.test(m.text())) erros.push('consola: ' + m.text()); });
  await page.clock.install({time: new Date(FIXO.agora)});
  const json = (r, o) => r.fulfill({status: 200, headers: {'access-control-allow-origin': '*'}, contentType: 'application/json', body: JSON.stringify(o)});
  await page.route(u => u.hostname !== '127.0.0.1', r => {
    const u = r.request().url();
    pedidos.push(u);
    if (mundo.semRede) return r.abort();
    if (u.endsWith('/pinnapi-dados/pinnapi.json')) return json(r, mundo.vivo);
    if (u.endsWith('/cross-market-painel-dados/cross_market.json')) return json(r, mundo.lab);
    if (u.startsWith('https://api.github.com/repos/nunovinhas-creator/goal-roi/')) {
      if (mundo.limite) return r.fulfill({status: 403, headers: {'access-control-allow-origin': '*', 'access-control-expose-headers': 'x-ratelimit-reset',
        'x-ratelimit-reset': String(Date.parse(FIXO.agora) / 1000 + 1500)}, body: '{}'});
      return json(r, u.includes('/actions/runs') ? mundo.runs : mundo.pulls);
    }
    erros.push('pedido inesperado: ' + u);
    return r.abort();
  });
  await page.goto('http://127.0.0.1:' + servidor.address().port + '/olimpo.html');
  return {ctx, page, erros, pedidos};
}
const mundo = o => Object.assign(structuredClone(FIXO), o);
const pronto = page => page.waitForSelector('html[data-pronto="1"]', {state: 'attached', timeout: 60000});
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
    await ate(() => texto(page, '#estado'), t => /^Em direto, 12:05\. Odds lidas às 12:03, as próximas por volta das 12:2\d\.$/.test(t), 'estado');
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
    assert.match(await texto(page, '#legenda'), /Nada se mexe sem motivo/);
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
    await page.clock.fastForward('03:00');
    await ate(() => texto(page, '#lista'), t => /12:06\s*Testes\s*Começou a trabalhar/.test(t), 'execução nova');
    // e a recolha seguinte publica: a página passa a contar o que acabou de chegar
    m.vivo.generated_at_utc = '2026-12-23T12:23:10Z';
    m.vivo.drops_api = {at: '2026-12-23T12:23:00Z', rows: [{category: 'golos', market: 'total', designation: 'over', points: 4.5, from: 2.1, to: 1.9, drop_pct: 9.5,
      ts: Date.parse('2026-12-23T12:21:00Z'), is_live: false, event_id: 1642282846, league: 'Turkey - Cup', home: 'Erzurumspor'}].concat(m.vivo.drops_api.rows)};
    await page.clock.fastForward('20:00');
    await ate(() => texto(page, '#estado'), t => /Odds lidas às 12:23/.test(t), 'recolha nova');
    await ate(() => texto(page, '#lista'), t => /12:21\s*Erzurumspor – Antalyaspor\s*Mais de 4,5: odd de 2,10 para 1,90/.test(t), 'queda nova');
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
  const browser = await chromium.launch({args: ['--no-sandbox']});
  let mau = 0;
  for (const [nome, corre] of Object.entries(TESTES)) {
    try {
      const [ctx, erros] = await corre(browser);
      assert.deepEqual(erros, []);
      await ctx.close();
      console.log('ok - ' + nome);
    } catch (e) { mau++; console.log('FALHOU - ' + nome + '\n' + (e.stack || e)); }
  }
  await browser.close();
  servidor.close();
  process.exit(mau ? 1 : 0);
})();
