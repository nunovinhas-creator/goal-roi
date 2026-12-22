/* Atribuição das fontes na página: fornecedor dos dados, casa de apostas, abertura, fecho e origem dos resultados.
   Os textos são os de scripts/fontes.py (tests/test_fontes.py confirma). */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.Fontes = factory();
})(typeof self !== 'undefined' ? self : this, function () {
  'use strict';
  var FONTES = {
    oddspapi: {
      dados: 'OddsPapi', url: 'https://oddspapi.io/', casa: 'Pinnacle',
      abertura: 'preço em vigor 24 h antes do início ou, se não havia, o primeiro dessas 24 h',
      fecho: 'último preço antes da hora real de início indicada pela OddsPapi ou, sem ela, da hora marcada'
    },
    pinnapi: {
      dados: 'pinnapi', url: 'https://pinnapi.com/', casa: 'Pinnacle',
      abertura: 'preço em vigor 24 h antes do início ou, se só o vimos depois, a nossa primeira fotografia',
      fecho: 'última fotografia antes da hora marcada (uma de 20 em 20 min)'
    }
  };
  var RESULTADOS = {bsd: 'BSD', espn: 'ESPN', sportscore: 'SportScore', highlightly: 'Highlightly', oddspapi: 'OddsPapi'};
  // O motor do Backtest chama "pinnacle" ao ficheiro da OddsPapi; aqui passa ao nome do fornecedor.
  var MOTOR = {pinnacle: 'oddspapi', pinnapi: 'pinnapi', oddspapi: 'oddspapi'};

  function de(chave) { return FONTES[MOTOR[chave]] || null; }
  function dados(chave) { var f = de(chave); return f ? f.dados : (chave ? String(chave) : '—'); }
  function etiqueta(chave) { var f = de(chave); return f ? f.dados + ' · ' + f.casa : dados(chave); }
  function resultado(fonte, como) {
    if (!fonte) return '';
    var nome = RESULTADOS[fonte] || String(fonte), c = String(como || '');
    return nome + (c === 'aproximada' ? ' · nome aproximado' : c === 'llm' ? ' · confirmado pelo LLM' :
      c.indexOf('outro:') === 0 ? ' · via ' + c.slice(6) : '');
  }
  function lista(nomes) { return nomes.length < 2 ? nomes.join('') : nomes.slice(0, -1).join(', ') + ' e ' + nomes[nomes.length - 1]; }
  // chaves: 'oddspapi pinnapi'; campos: 'abertura fecho resultados' (só o que a área mostra)
  function bloco(chaves, campos) {
    var ks = String(chaves || '').split(/\s+/).filter(function (k) { return FONTES[k]; });
    var cs = String(campos || '').split(/\s+/).filter(Boolean);
    var tem = function (c) { return cs.indexOf(c) >= 0; };
    var casas = ks.map(function (k) { return FONTES[k].casa; }).filter(function (c, i, a) { return a.indexOf(c) === i; });
    var html = '<b>Dados:</b> ' + lista(ks.map(function (k) {
      return '<a href="' + FONTES[k].url + '" target="_blank" rel="noopener">' + FONTES[k].dados + '</a>'; })) +
      ' · <b>Casa:</b> ' + lista(casas) +
      (tem('resultados') ? ' · <b>Resultados:</b> ' + lista(Object.keys(RESULTADOS).map(function (k) { return RESULTADOS[k]; })) : '');
    var como = ks.map(function (k) {
      return (tem('abertura') ? '<li><b>Abertura (' + FONTES[k].dados + '):</b> ' + FONTES[k].abertura + '.</li>' : '') +
        (tem('fecho') ? '<li><b>Fecho (' + FONTES[k].dados + '):</b> ' + FONTES[k].fecho + '.</li>' : '');
    }).join('');
    return '<p>' + html + '</p>' + (como ? '<details><summary>Como se mede' + (tem('abertura') && tem('fecho') ? 'm a abertura e o fecho' : tem('abertura') ? ' a abertura' : ' o fecho') + '</summary><ul>' + como + '</ul></details>' : '');
  }
  function preencher(doc) {
    Array.prototype.forEach.call(doc.querySelectorAll('[data-fontes]'), function (el) {
      el.innerHTML = bloco(el.getAttribute('data-fontes'), el.getAttribute('data-campos'));
    });
  }
  return {FONTES: FONTES, RESULTADOS: RESULTADOS, dados: dados, etiqueta: etiqueta, resultado: resultado, bloco: bloco, preencher: preencher};
});
