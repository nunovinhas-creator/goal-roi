"""Cross-Market Lab: as seis estratégias do plano, com os pesos e limiares do protocolo congelado (protocolo.json).

Cada estratégia prevê, em pp, quanto a probabilidade de Over da linha geral vai mudar até ao início. Só há sinal quando a
previsão passa o limiar. A entrada é a odd que estava à vista nessa hora; nunca se usa o fecho para entrar.
"""
import hashlib
import json
from pathlib import Path

try:
    from . import nucleo as n
except ImportError:                      # corrido como script, com esta pasta no caminho
    import nucleo as n

FICHEIRO = Path(__file__).with_name('protocolo.json')


def protocolo(caminho=FICHEIRO):
    b = Path(caminho).read_bytes()
    p = json.loads(b)
    p['sha256'] = hashlib.sha256(b).hexdigest()
    return p


def variaveis(j, t, mediana):
    """Tudo o que as estratégias podem usar a t. None = não se sabe (não é zero)."""
    b = j.familia('tot', t)
    if not b or t - 60 * n.JANELA < min(v[0][0] for v in j.s.values()):
        return None
    m = n.movimento(j, 'tot', t)
    if m is None:
        return None
    e, d1, d0 = n.eco(j, t), n.expectativas(j, t).get('desvio'), n.expectativas(j, t - 60 * n.JANELA).get('desvio')
    return {'mercado': b[0], 'p': b[1]['p'], 'over': b[1]['odds'][0], 'under': b[1]['odds'][1], 'idade': b[1]['idade'],
            'qualidade': n.qualidade(b[1]['idade']), 'margem': b[1]['margem'],
            'm_tot': m[0], 'x_golos': e and e['golos'], 'x_res': e and e['resultado'],
            'dev': None if d1 is None else d1 - mediana, 'd_dev': None if d1 is None or d0 is None else d1 - d0}


def previsao(v, est):
    """pp previstos até ao início, ou None se faltar alguma variável ou qualidade."""
    if v is None or (est['so_alta'] and v['idade'] > n.ALTA):
        return None
    y = 0.0
    for nome, peso, lim in zip(est['variaveis'], est['pesos'], est['cortes']):
        if v.get(nome) is None:
            return None
        y += peso * max(-lim, min(lim, v[nome]))
    return y


def sinais(j, prot):
    """Sinais do jogo, um por estratégia no máximo, à hora de decisão de cada uma."""
    out, cache = [], {}
    for sigla, est in prot['estrategias'].items():
        t = j.inicio - 60 * est['minutos_antes']
        if t not in cache:
            cache[t] = variaveis(j, t, prot['mediana_desvio'])
        v = cache[t]
        y = previsao(v, est)
        if y is None or abs(y) < est['limiar']:
            continue
        lado = 'over' if y > 0 else 'under'
        out.append({'e': sigla, 'jogo': j.id, 't': t, 'mercado': v['mercado'], 'lado': lado, 'odd': v[lado],
                    'p': v['p'] if lado == 'over' else 1 - v['p'], 'previsto': y, 'idade': v['idade'], 'qualidade': v['qualidade']})
    return out


def medir(j, s):
    """CLV líquido (%), movimento a favor (pp) e origem do fecho de um sinal. Só depois do início."""
    f = n.fecho(j, s['mercado'])
    if not f:
        return None
    pc = f[0] if s['lado'] == 'over' else 1 - f[0]
    return {'clv': 100 * (s['odd'] * pc - 1), 'mov': 100 * (pc - s['p']), 'fecho': f[1], 'pc': pc}
