#!/usr/bin/env python3
"""Extracto leve do histórico para o separador Backtest (docs/pinnacle.html).

Lê um ficheiro de estado (pinnacle_estado.json ou pinnapi_estado.json) e escreve só o que o backtest precisa dos jogos
já liquidados: identidade, resultado e, por mercado da Pinnacle, a odd de abertura da janela e a odd 6 h antes do início
(`p6`). As odds da 1xBet (`x1`) ficam de fora de propósito: o backtest mede a Pinnacle.

    python3 scripts/backtest_hist.py --state pinnacle_estado.json --source pinnacle --out pinnacle_hist.json

Nunca falha a publicação: se o estado não se ler, escreve um extracto vazio com o erro.
"""
import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fontes  # noqa: E402

VERSION = 1
ENTRY_HOURS = 6


def _odd(value):
    try:
        x = float(value)
    except (TypeError, ValueError):
        return None
    return round(x, 3) if x > 1 else None


def _num(x):
    return ('%g' % float(x))


def game_row(g):
    ft = g.get('ft')
    if not (isinstance(ft, list) and len(ft) == 2 and all(isinstance(v, int) and v >= 0 for v in ft)):
        return None
    if g.get('status') not in (None, 'ok') or not g.get('kickoff'):
        return None
    markets = {}
    for key, v in (g.get('mk') or {}).items():
        if not isinstance(v, dict) or not key.split('|')[0] in ('ml', 'tot', 'ah', 'tt'):
            continue
        o, p6 = _odd(v.get('o')), _odd(v.get('p6'))
        if o and p6:
            markets[key] = [o, p6]
    for line in g.get('lines') or []:
        if not isinstance(line, dict) or line.get('side') not in ('over', 'under') or line.get('line') is None:
            continue
        key = 'tot|%s|%s' % (_num(line['line']), line['side'])
        o, p6 = _odd(line.get('open')), _odd(line.get('p6'))
        if o and p6:
            markets.setdefault(key, [o, p6])
    if not markets:
        return None
    return {
        'id': str(g.get('fixtureId') or ''),
        'ko': g['kickoff'],
        'h': g.get('home') or '',
        'a': g.get('away') or '',
        'lg': g.get('league') or '',
        'ft': ft,
        'st': g.get('settled_at'),
        'fr': g.get('ft_source'),
        'm': markets,
    }


def build(state, source):
    games = state.get('games') or {}
    rows = [r for r in (game_row(g) for g in (games.values() if isinstance(games, dict) else games)
                        if isinstance(g, dict)) if r]
    rows.sort(key=lambda r: (r['ko'], r['id']))
    return {
        'version': VERSION,
        'source': source,
        'generated_at_utc': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
        'entry_hours': ENTRY_HOURS,
        'fonte': dict(fontes.meta('oddspapi' if source == 'pinnacle' else 'pinnapi'), resultados='por jogo, em fr'),
        'note': 'Jogos liquidados; m = {mercado: [odd de abertura da janela, odd 6 h antes do início]} da Pinnacle.',
        'games': rows,
    }


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--state', required=True)
    ap.add_argument('--source', required=True, choices=['pinnacle', 'pinnapi'])
    ap.add_argument('--out', required=True)
    args = ap.parse_args(argv)
    try:
        with open(args.state, encoding='utf-8') as fh:
            out = build(json.load(fh), args.source)
    except Exception as exc:  # o extracto nunca pode impedir a publicação dos dados
        out = {'version': VERSION, 'source': args.source, 'games': [], 'error': '%s: %s' % (type(exc).__name__, exc)}
    tmp = args.out + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as fh:
        json.dump(out, fh, ensure_ascii=False, separators=(',', ':'))
    os.replace(tmp, args.out)
    print('backtest_hist: %s jogos -> %s%s' % (len(out['games']), args.out,
                                               (' (erro: %s)' % out['error']) if out.get('error') else ''),
          file=sys.stderr)
    return 0


if __name__ == '__main__':
    sys.exit(main())
