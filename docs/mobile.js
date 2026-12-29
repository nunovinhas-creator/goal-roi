// Vista de telemóvel: põe em cada célula o nome da sua coluna (data-label), para mobile.css mostrar as tabelas como
// cartões, e mantém o separador activo à vista na fila de separadores. Funciona com tabelas preenchidas mais tarde.
(function () {
  'use strict';
  function label(table) {
    var heads = table.tHead && table.tHead.rows.length ? table.tHead.rows[table.tHead.rows.length - 1].cells : null;
    if (!heads) return;
    var names = Array.prototype.map.call(heads, function (th) { return (th.textContent || '').trim(); });
    table.classList.add('m-cards');
    Array.prototype.forEach.call(table.tBodies, function (tb) {
      Array.prototype.forEach.call(tb.rows, function (tr) {
        var col = 0;
        Array.prototype.forEach.call(tr.cells, function (td) {
          if (!td.hasAttribute('data-label')) td.setAttribute('data-label', td.colSpan > 1 ? '' : (names[col] || ''));
          col += td.colSpan || 1;
        });
      });
    });
  }
  function all() { Array.prototype.forEach.call(document.querySelectorAll('table:not(.pv-t)'), label); }   // as das Previsões já cabem
  var pending = false;
  function later() {
    if (pending) return;
    pending = true;
    (window.requestAnimationFrame || setTimeout)(function () { pending = false; all(); });
  }
  function keepTabVisible() {
    var on = document.querySelector('nav.tabsbar a.on');
    if (on && on.scrollIntoView) on.scrollIntoView({block: 'nearest', inline: 'center'});
  }
  function start() {
    all();
    new MutationObserver(later).observe(document.body, {childList: true, subtree: true});
    window.addEventListener('hashchange', function () { setTimeout(keepTabVisible, 0); });
    setTimeout(keepTabVisible, 0);
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
  else start();
})();
