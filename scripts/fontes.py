"""De onde vêm os dados publicados: fornecedor, casa de apostas, abertura, fecho e resultados.

O fornecedor (OddsPapi, pinnapi) e a casa que fixou a odd (Pinnacle, 1xBet) nunca se confundem. `docs/fontes.js` tem os
mesmos textos para a página; `tests/test_fontes.py` confirma que são iguais.
"""
FONTES = {
    'oddspapi': {
        'dados': 'OddsPapi', 'url': 'https://oddspapi.io/', 'casa': 'Pinnacle',
        'abertura': 'preço em vigor 24 h antes do início ou, se não havia, o primeiro dessas 24 h',
        'fecho': 'último preço antes da hora real de início indicada pela OddsPapi ou, sem ela, da hora marcada',
    },
    'pinnapi': {
        'dados': 'pinnapi', 'url': 'https://pinnapi.com/', 'casa': 'Pinnacle',
        'abertura': 'preço em vigor 24 h antes do início ou, se só o vimos depois, a nossa primeira fotografia',
        'fecho': 'última fotografia antes da hora marcada (uma de 20 em 20 min)',
    },
}
CASAS = {'pinnacle': 'Pinnacle', '1xbet': '1xBet'}
RESULTADOS = {'bsd': 'BSD', 'espn': 'ESPN', 'sportscore': 'SportScore', 'highlightly': 'Highlightly', 'oddspapi': 'OddsPapi'}


def meta(fonte, outras_casas=()):
    """Bloco `fonte` gravado em cada ficheiro de dados público."""
    f = FONTES[fonte]
    out = {'dados': f['dados'], 'url': f['url'], 'casa': f['casa'], 'abertura': f['abertura'], 'fecho': f['fecho'],
           'resultados': 'por jogo, em ft_source: ' + ', '.join(RESULTADOS.values())}
    if outras_casas:
        out['outras_casas'] = {campo: CASAS[casa] for campo, casa in outras_casas}
    return out
