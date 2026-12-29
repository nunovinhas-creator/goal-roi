"""Fases 10 e 11: classifica, ordena e escreve os registos (CSV), a cobertura, as tabelas dos documentos e os dados do painel.

  python3 research/blackbox/relatorios.py --base PASTA --saida PASTA [--ensaios PASTA ...]

Os documentos .md são escritos à mão; as tabelas entre <!-- tabela:nome --> e <!-- fim --> são refeitas aqui.
"""
import csv
import json
import pickle
import re
import sys
import warnings
from pathlib import Path

import numpy as np
import polars as pl

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import atributos as at  # noqa: E402
import correr as co  # noqa: E402
import nucleo as n  # noqa: E402

warnings.filterwarnings('ignore')
CLASSE = {'ROBUSTO': 'ROBUST', 'VALIDADO': 'VALIDATED', 'PROMETEDOR': 'PROMISING', 'EXPLORATÓRIO': 'EXPLORATORY', 'REJEITADO': 'REJECTED'}
ORDEM = ['ROBUST', 'VALIDATED', 'PROMISING', 'EXPLORATORY', 'REJECTED']
EST = {'resultado': 'resultado do jogo', 'movimento': 'movimento da odd'}


def v(x, casas=1, sinal=False, pct=False):
    if x is None or (isinstance(x, float) and not np.isfinite(x)):
        return '—'
    t = (('%+.' if sinal else '%.') + str(casas) + 'f') % (100 * x if pct else x)
    if float(t) == 0:
        t = t.lstrip('+-')
    return t.replace('.', ',').replace('-', '−') + (' %' if pct else '')


def mil(x):
    return '{:,}'.format(int(x)).replace(',', ' ')


def ler(p):
    return json.load(open(p, encoding='utf-8')) if Path(p).exists() else None


def exps(p):
    return [json.loads(l_) for l_ in open(Path(p) / 'experiencias.jsonl', encoding='utf-8')] if (Path(p) / 'experiencias.jsonl').exists() else []


def escreve(nome, linhas, cols=None):
    cols = cols or list(dict.fromkeys(k for r in linhas for k in r))
    with open(AQUI / nome, 'w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, cols, extrasaction='ignore', lineterminator='\n')
        w.writeheader()
        for r in linhas:
            w.writerow({k: ('%.4g' % r[k] if isinstance(r.get(k), float) else r.get(k)) for k in cols})
    print(nome, len(linhas), 'linhas', round((AQUI / nome).stat().st_size / 1024), 'kB')


# --------------------------------------------------------------------------------------------- registo das experiências
def registo(E, versao):
    out = []
    for r in E:
        t = sum(r['avaliadas'].values())
        # os primeiros ensaios guardavam menos coisas e não faziam o percurso completo nos mundos sorteados
        s, a = r.get('seleccao') or dict(candidatos=r['candidatos'], passam=r['passam_validacao'], confirmam_teste=None, z_va=r['z_va_medio'], z_te=r['z_te_medio']), r.get('seleccao_acaso')
        out.append(dict(versao=versao, id=r['id'], experiencia=r['nome'], descricao=r['texto'], origem=r['origem'], decisao=r['relogio'], estudo=EST[r['estudo']], quando_utc=r['quando'], segundos=r['segundos'],
                        jogos_treino=r['jogos']['treino'], jogos_validacao=r['jogos']['validacao'], jogos_teste=r['jogos']['teste'], condicoes=r['condicoes'], variaveis=r['variaveis'], apostas=len(r['alvos']),
                        **{'avaliadas_%s' % o: r['avaliadas'].get(o, 0) for o in '1234'}, avaliadas_total=t, sem_jogos_suficientes=sum(r['sem_jogos'].values()),
                        **{'z_max_%s' % o: r['z_max'].get(o) for o in '1234'}, **{'z_max_acaso_%s' % o: float(np.mean(r['z_max_acaso'][o])) if o in r['z_max_acaso'] else None for o in '1234'},
                        z3=sum(r['z3'].values()), z3_acaso=float(sum(np.mean(x) for x in r['z3_acaso'].values())), persistencia=r['persistencia']['real'],
                        persistencia_acaso_min=min(r['persistencia']['acaso'], default=None), persistencia_acaso_max=max(r['persistencia']['acaso'], default=None), pares_persistencia=r['persistencia']['pares'],
                        candidatos=s['candidatos'], passam_validacao=s['passam'], confirmam_teste=s['confirmam_teste'], z_medio_validacao=s['z_va'], z_medio_teste=s['z_te'],
                        passam_validacao_acaso=float(np.mean([x['passam'] for x in a])) if a else None, confirmam_teste_acaso=float(np.mean([x['confirmam_teste'] for x in a])) if a else None))
    return out


# --------------------------------------------------------------------------------------------- padrões
def familia(r):
    a = r['alvo']
    if a in ('emp',):
        g = 'empate'
    elif a in ('mais',) or a.startswith(('o', 'gcasa_mais', 'gvisi_mais', 'gfav_mais', 'gnfav_mais')):
        g = 'golos a mais'
    elif a in ('menos',) or a.startswith('u') or a.endswith('_menos'):
        g = 'golos a menos'
    elif a in ('fav', 'ah_fav'):
        g = 'favorito'
    elif a in ('nfav', 'ah_nfav'):
        g = 'não favorito'
    else:
        g = 'casa ou fora'
    return g


def pp(r, k):
    """Efeito em pontos percentuais: no resultado vem em probabilidade."""
    return None if r.get(k) is None else r[k] * (100 if r['estudo'] == 'resultado' else 1)


def padrao(r, i):
    a = r['adv']
    q = a['ataques']
    res = a.get('resultado') or {}
    liq = a.get('liquido') or [None] * 3
    o = r.get('outra_base') or {}
    return dict(id='%s-%03d' % (r['id'], i), classe=CLASSE[r['classe']], estudo=EST[r['estudo']], experiencia=r['experiencia'], familia=familia(r), condicoes=' E '.join(r['textos']), aposta=r['aposta'], ordem=r['ordem'],
                unidade='pp que a probabilidade justa andou' if r['estudo'] == 'movimento' else 'pp acima do que a odd previa', n_treino=r['n_tr'], n_validacao=r['n_va'], n_teste=r['n_te'], efeito_treino=pp(r, 'ef_tr'), efeito_validacao=pp(r, 'ef_va'), efeito_teste=pp(r, 'ef_te'),
                z_treino=r['z_tr'], z_validacao=r['z_va'], z_teste=r['z_te'], p_validacao=r['p_va'], p_validacao_bh=r['p_va_bh'], p_teste=r['p_te'], p_teste_holm=r.get('p_te_holm'),
                n_depois=a['depois']['n'], efeito_depois=a['depois']['efeito'] * (100 if r['estudo'] == 'resultado' else 1), z_depois=a['depois']['z'], ligas_depois=a.get('ligas'),
                valor_a_odd_da_hora_pct=liq[0], valor_lo=liq[1], valor_hi=liq[2], jogos_com_resultado=res.get('jogos'), acerto=res.get('acerto'), previsto_pela_odd=res.get('prevista'), odd_media=res.get('odd'), ganhas=res.get('ganhas'), perdidas=res.get('perdidas'), devolvidas=res.get('devolvidas'),
                roi=res.get('roi'), roi_lo=res.get('roi_lo'), roi_hi=res.get('roi_hi'), yield_sem_devolvidas=res.get('yield_'), queda_max_unidades=res.get('queda_max'), factor_lucro=res.get('factor_lucro'),
                outra_base=o.get('base'), outra_base_n=o.get('n'), outra_base_efeito=None if o.get('efeito') is None else o['efeito'] * (100 if r['estudo'] == 'resultado' else 1), outra_base_z=o.get('z'),
                ataques=len(q), resistiu=sum(x['resiste'] for x in q.values()), falhou='; '.join(k for k, x in q.items() if not x['resiste']))


def linha_empate(saida, em):
    """O empate com 2,4 golos ou menos (precos.py): não passou a validação da C-EU-PRE; entra como exploratório, com o motivo."""
    d = pickle.load(open(Path(saida) / 'C-EU-PRE.pkl', 'rb'))
    r = next(c for c in d['cand'] if c['alvo'] == 'emp' and [(d['atomos'][x]['var'], d['atomos'][x].get('op'), d['atomos'][x].get('lim')) for x in c['conds']] == [('lam', '<=', em['limiar'])])
    eu, gr, ca = em['europa']['PRE'], em['goalroi']['T2'], em['europa']['PRE']['casas']['Bet365']
    q = {'%s: %s' % (nm, k): x['resiste'] for nm, a in (('Europa', em['ataques_europa']), ('Goal-ROI', em['ataques_goalroi'])) for k, x in a['ataques'].items()}
    return dict(id=d['res']['id'] + '-empate', classe='EXPLORATORY', estudo=EST['resultado'], experiencia='C-EU-PRE', familia='empate', condicoes=d['atomos'][r['conds'][0]]['texto'], aposta='empate', ordem=1, unidade='pp acima do que a odd previa',
                n_treino=r['n_tr'], n_validacao=r['n_va'], n_teste=r['n_te'], efeito_treino=100 * r['ef_tr'], efeito_validacao=100 * r['ef_va'], efeito_teste=100 * r['ef_te'], z_treino=r['z_tr'], z_validacao=r['z_va'], z_teste=r['z_te'],
                p_validacao=r['p_va'], p_validacao_bh=r['p_va_bh'], p_teste=r['p_te'], n_depois=eu['periodos']['depois']['n'], efeito_depois=eu['periodos']['depois']['pp'], z_depois=eu['periodos']['depois']['z'], ligas_depois=len(em['ligas']),
                jogos_com_resultado=eu['n'], acerto=eu['empates'], previsto_pela_odd=eu['previsto'], odd_media=ca['odd'], roi=ca['roi'], roi_lo=ca['lo'], roi_hi=ca['hi'], outra_base='R-T2', outra_base_n=gr['n'], outra_base_efeito=gr['excesso_pp'], outra_base_z=gr['z'],
                ataques=len(q), resistiu=sum(q.values()), falhou='; '.join(['não passou a validação da C-EU-PRE (p corrigido %s)' % v(r['p_va_bh'], 2), *(k for k, x in q.items() if not x)]))


PER = {'treino': 'treino', 'validacao': 'validação', 'teste': 'teste', 'depois do treino': 'depois do treino', 'tudo': 'tudo'}
EPOCA = lambda s: '20%s/%s' % (s[:2], s[2:])                                                              # noqa: E731


def med(x, casas=1):
    """Média com intervalo a 95 %, das contas de casas.py."""
    return '—' if not x or x.get('media') is None else '%s (%s a %s)' % tuple(v(x[k], casas, True, True) for k in ('media', 'lo', 'hi'))


def linha_casas(X):
    """Comparar casas (casas.py) como mais um padrão, com os mesmos campos."""
    E = X['europa']
    f = {r['periodo']: r for r in E['limiares'] if r['limiar'] == .02}
    q, g = E['ataques'], next(r for r in X['goalroi'] if r['hora'] == '2 h' and 'uma por jogo' in r['grupo'])
    t, d = f['tudo'], f['depois do treino']
    return dict(id=X['id'], classe=CLASSE[X['classe']], estudo='valor da odd entre casas', experiencia='CASAS', familia='comparar casas', condicoes='a melhor odd do mercado paga mais 2 % do que o preço justo da Pinnacle', aposta='1X2, Mais/Menos de 2,5 e handicap', ordem=1,
                unidade='% de valor face ao preço justo da Pinnacle no fecho', **{'n_' + k: f[k]['n'] for k in ('treino', 'validacao', 'teste')}, **{'efeito_' + k: 100 * f[k]['pinnacle']['media'] for k in ('treino', 'validacao', 'teste')}, **{'z_' + k: f[k]['pinnacle']['z'] for k in ('treino', 'validacao', 'teste')},
                p_validacao=f['validacao']['pinnacle']['p'], p_validacao_bh=f['validacao']['pinnacle']['p'] * 3, p_teste=f['teste']['pinnacle']['p'], p_teste_holm=f['teste']['pinnacle']['p'], n_depois=d['n'], efeito_depois=100 * d['pinnacle']['media'], z_depois=d['pinnacle']['z'], ligas_depois=q['ligas com valor positivo']['n'],
                valor_a_odd_da_hora_pct=100 * d['pinnacle']['media'], valor_lo=100 * d['pinnacle']['lo'], valor_hi=100 * d['pinnacle']['hi'], jogos_com_resultado=t['n'], odd_media=t['odd'], roi=t['roi']['media'], roi_lo=t['roi']['lo'], roi_hi=t['roi']['hi'], queda_max_unidades=t['queda_max'], factor_lucro=t['factor'],
                outra_base='Goal-ROI, 1xBet às 2 h', outra_base_n=g['n'], outra_base_efeito=100 * g['pinnacle']['media'], outra_base_z=g['pinnacle']['z'], ataques=len(q), resistiu=sum(x['resiste'] for x in q.values()), falhou='; '.join(k for k, x in q.items() if not x['resiste']))


def tab_casas(L, chave, cab, nome=str):
    return tabela([*cab, 'Apostas', 'Odd média', 'Valor previsto', 'Valor no fecho da Pinnacle (95 %)', 'Valor no fecho da média das casas (95 %)', 'ROI (95 %)', 'Lucro (u)', 'Maior queda (u)'],
                  [(*(nome(r[k]) if k != 'periodo' else PER[r[k]] for k in chave), mil(r['n']), v(r['odd'], 2), v(r['previsto'], 1, True, True), med(r['pinnacle']), med(r['media']), med(r['roi']), v(r['lucro'], 0, True), v(r['queda_max'], 0)) for r in L], range(len(cab), len(cab) + 8))


def tab_casas_livros(L):
    return tabela(['Casa', 'Mercados', 'Épocas', 'Apostas', 'Valor no fecho da Pinnacle (95 %)', 'Valor no fecho da média (95 %)', 'ROI (95 %)', 'Só depois do treino: apostas', 'valor no fecho da Pinnacle (95 %)'],
                  [(r['casa'], r['mercados'], EPOCA(r['epocas'][0]) + (' a ' + EPOCA(r['epocas'][-1]) if len(r['epocas']) > 1 else ''), mil(r['n']), med(r['pinnacle']), med(r['media']), med(r['roi']), mil(r['depois']['n']) if r['depois']['n'] else '—', med(r['depois'].get('pinnacle'))) for r in L], (3, 4, 5, 6, 7, 8))


def tab_casas_ataques(A):
    f = lambda x: med(x) if x.get('media') is not None else '%d de %d' % (x['a_favor'], x['n'])              # noqa: E731
    return tabela(['Ataque', 'O que sobra', ''], [(k, f(x), 'resiste' if x['resiste'] else '**falha**') for k, x in A.items()], (1,))


def tab_casas_tectos(L):
    f = {(r['tecto'], r['periodo']): r for r in L}
    return tabela(['Odds até', 'Apostas', 'Valor no fecho da Pinnacle (95 %)', 'ROI (95 %)', 'Depois do treino: apostas', 'valor (95 %)', 'ROI (95 %)'],
                  [('sem limite' if t is None else v(t, 0), *(x for k in ('tudo', 'depois do treino') for x in (mil(f[(t, k)]['n']), med(f[(t, k)]['pinnacle']), med(f[(t, k)]['roi'])))) for t in dict.fromkeys(r['tecto'] for r in L)], range(1, 7))


def tab_casas_frescura(L):
    return tabela(['Época', 'Pinnacle: jogos com a mesma odd à sexta e no fecho', 'Média das casas: o mesmo', 'Distância entre as duas à sexta', 'Distância no fecho'],
                  [(EPOCA(r['epoca']), v(r['iguais_PS'], 1, pct=True), v(r['iguais_Avg'], 1, pct=True), v(r['distancia_pre'], 2) + ' pp', v(r['distancia_fecho'], 2) + ' pp') for r in L if r['iguais_PS'] is not None], range(1, 5))


def tab_casas_goalroi(L):
    return tabela(['Hora', 'A 1xBet paga acima do justo da Pinnacle', 'Apostas', 'Jogos com oportunidade', 'Jogos vistos', 'Valor previsto', 'Valor no fecho, mesma linha (95 %)', 'ROI (95 %)'],
                  [(r['hora'], r['grupo'], mil(r['n']), mil(r['jogos']), mil(r['jogos_vistos']), v(r['previsto'], 1, True, True), med(r['pinnacle']), med(r['roi'])) for r in L], range(2, 8))


def ordenar(L):
    """Posição: primeiro a classe; dentro dela, a média dos lugares em sete critérios (todos medidos fora do treino)."""
    if not L:
        return L
    crit = [('z_depois', 1), ('efeito_depois', 1), ('n_depois', 1), ('ligas_depois', 1), ('p_teste', -1), ('valor_a_odd_da_hora_pct', 1), ('resistiu', 1)]
    M = []
    for k, s in crit:
        x = np.array([np.nan if r.get(k) is None else float(r[k]) for r in L]) * s
        if k == 'resistiu':
            x = x / np.array([r['ataques'] for r in L])
        x = np.where(np.isfinite(x), x, np.nanmin(x) if np.isfinite(x).any() else 0)
        M.append(x.argsort().argsort() / max(len(x) - 1, 1))
    # estabilidade entre treino, validação e teste
    e = np.array([[r['efeito_treino'], r['efeito_validacao'], r['efeito_teste']] for r in L], float)
    est = -np.nanstd(e, 1) / np.maximum(np.abs(np.nanmean(e, 1)), 1e-9)
    M.append(est.argsort().argsort() / max(len(est) - 1, 1))
    p = np.mean(M, 0)
    for r, x in zip(L, p):
        r['pontuacao'] = float(x)
    L.sort(key=lambda r: (ORDEM.index(r['classe']), -r['pontuacao']))
    for i, r in enumerate(L, 1):
        r['posicao'] = i
    return L


def rejeitados(saida, adv):
    out = [dict(r, motivo='mudou de sinal no teste' if r['efeito_teste'] <= 0 else 'chumbou nos ataques') for r in adv if r['classe'] == 'REJECTED']
    for f in sorted(Path(saida).glob('*.pkl')):
        d = pickle.load(open(f, 'rb'))
        R = d['res']
        for i, r in enumerate(d['cand']):
            if r['passa_va']:
                continue
            m = 'poucos jogos na validação' if r['n_va'] < co.CFG['seleccao']['n_validacao_min'] else 'sinal contrário na validação' if r['z_va'] <= 0 else 'não passa a correcção para testes múltiplos na validação'
            out.append(dict(id='%s-r%03d' % (R['id'], i), classe='REJECTED', estudo=EST[R['estudo']], experiencia=R['nome'], familia=familia(r), condicoes=' E '.join(d['atomos'][c]['texto'] for c in r['conds']), aposta=r['alvo'], ordem=r['ordem'],
                            n_treino=r['n_tr'], n_validacao=r['n_va'], n_teste=r['n_te'], **{'efeito_' + nm: None if r[k] is None else r[k] * (100 if R['estudo'] == 'resultado' else 1) for nm, k in (('treino', 'ef_tr'), ('validacao', 'ef_va'), ('teste', 'ef_te'))},
                            z_treino=r['z_tr'], z_validacao=r['z_va'], z_teste=r['z_te'],
                            p_validacao=r['p_va'], p_validacao_bh=r['p_va_bh'], motivo=m))
    return out


def hipoteses_csv(saida, H):
    out = []
    for r in H['linhas']:
        p = r.get('p_bh_todas')
        out.append(dict(tipo='nomeada', id=r['hipotese'], experiencia=r['onde'], hipotese=H['texto'][r['hipotese']], definicao=H['definicao'].get(r['hipotese'], ''), aposta=r['aposta'], n=r.get('jogos'), z=r.get('z'), p=r.get('p'), p_corrigido=p,
                        acerto=r.get('acerto'), previsto=r.get('prevista'), roi=r.get('roi'), estado='poucos jogos' if r.get('jogos', 0) < 20 else 'rejeitada' if p is None or p > .05 else 'por confirmar'))
    out.append(dict(tipo='nomeada', id='H4', experiencia='nenhuma', hipotese=H['texto']['H4'], definicao=H['definicao']['H4'], estado='não se pode testar: não há odds de ambas marcam'))
    for r in H['h9']:
        out.append(dict(tipo='nomeada', id='H9', experiencia=r['onde'], hipotese=H['texto']['H9'], definicao='tamanho e sentido no mesmo ajuste', aposta=r['alvo'], n=r['n'], z=r['t_tamanho'], p=r['p_tamanho'], estado='rejeitada' if r['p_tamanho'] > .05 / 12 else 'por confirmar'))
    for r in H['h10']:
        out.append(dict(tipo='nomeada', id='H10', experiencia=r['onde'] + ', ' + r['estudo'], hipotese=H['texto']['H10'], definicao='mesmos movimentos por outra ordem (teste global, etiquetas baralhadas)', testes=len(r['tabela']), p=r['p_global'],
                        estado='rejeitada' if r['p_global'] > .05 else 'por confirmar'))
    for f in sorted(Path(saida).glob('*.pkl')):
        d = pickle.load(open(f, 'rb'))
        R, L = d['res'], d['atomos']
        o, k, c, n_, z = d['simples_e_pares']
        i = np.where(o == 1)[0]
        for a in np.unique(c[i, 0]):
            q = i[c[i, 0] == a]
            b = q[z[q].argmax()]
            out.append(dict(tipo='condição simples (todas as apostas)', id='%s-c%03d' % (R['id'], a), experiencia=R['nome'], hipotese=L[a]['texto'], definicao=L[a]['nome'], aposta=R['alvos'][k[b]], n=int(n_[b]), z=float(z[b]), testes=len(q),
                            estado='levada à pesquisa'))
        for r in d['cand']:
            out.append(dict(tipo='candidata', id=R['id'], experiencia=R['nome'], hipotese=' E '.join(L[x]['texto'] for x in r['conds']), definicao=' & '.join(r['nomes']), aposta=r['alvo'], n=r['n_tr'], z=r['z_tr'], p=r['p_va'], p_corrigido=r['p_va_bh'],
                            estado='passou a validação' if r['passa_va'] else 'rejeitada na validação'))
        for od, q in R['avaliadas'].items():
            out.append(dict(tipo='agregado', id=R['id'], experiencia=R['nome'], hipotese='todas as combinações de %s condições' % od, testes=q, z=R['z_max'][od], definicao='z máximo no acaso: %s' % v(float(np.mean(R['z_max_acaso'][od])), 2), estado='avaliadas'))
    return out


# --------------------------------------------------------------------------------------------- cobertura
def cobertura(base):
    B = at.Base(base)
    J, F = B.J, B.F
    N = len(J)
    c = {'jogos': np.ones(N, bool), 'com_resultado': np.isfinite(B.hg), 'taca': J['taca'].to_numpy()}
    for nm, k in (('1x2', 'pH'), ('handicap', 'L_ah'), ('total', 'L_tot'), ('golos_casa', 'L_tt_home'), ('golos_fora', 'L_tt_away')):
        for i, t in enumerate(at.INST):
            c['%s_%s' % (nm, t)] = np.isfinite(F[k][:, i])
    z = np.load(Path(base) / 'casas.npz')
    x = np.zeros(N, bool)
    x[z['jogo']] = True
    c['1xbet'] = x
    for f in ('ambas', 'pinnapi', 'oddspapi'):
        c['recolha_' + f] = J['fonte'].to_numpy() == f
    D = pl.DataFrame(dict(pais=J['pais'], liga=J['liga_nome'], chave=J['liga'], dia=J['dia'], **{k: v_.astype(int) for k, v_ in c.items()}))
    L = D.group_by('chave').agg(pl.col('liga').mode().min(), pl.col('dia').min().alias('primeiro_dia'), pl.col('dia').max().alias('ultimo_dia'), *[pl.col(k).sum() for k in c]).sort(['jogos', 'chave'], descending=[True, False])
    tot = {k: int(v_.sum()) for k, v_ in c.items()}
    return L, tot, D


def auditoria(base):
    """Amostra por recolha, resultados por fonte e empates que faltam nas taças."""
    B = at.Base(base)
    J, F = B.J, B.F
    m = json.load(open(Path(base) / 'manifesto.json'))
    r, v_ = np.isfinite(B.hg), np.isfinite(J['hg_visto'].cast(pl.Float64).to_numpy())
    f, dia = J['fonte'].to_numpy(), J['dia'].to_numpy()
    nomes = dict(ambas='nas duas recolhas', pinnapi='só na recolha própria (pinnapi)', oddspapi='só na OddsPapi')
    A = [(nomes[k], mil((f == k).sum()), mil((r & (f == k)).sum()), str(dia[f == k].min()), str(dia[f == k].max())) for k in ('ambas', 'pinnapi', 'oddspapi')] + [('**total**', mil(len(J)), mil(r.sum()), str(dia.min()), str(dia.max()))]
    hg, ag, taca = (J[k].to_numpy() for k in ('hg_visto', 'ag_visto', 'taca'))
    emp = hg == ag
    pD = F['pD'][:, 2]
    T = []
    for nm, q in (('jogos de taça', taca), ('campeonatos', ~taca)):
        q = q & v_ & np.isfinite(pD)
        T.append((nm, mil(q.sum()), v(pD[q].sum(), 1), int(emp[q].sum()), v(float((emp[q] - pD[q]).sum() / np.sqrt((pD[q] * (1 - pD[q])).sum())), 1, True)))
    R = [(k or '?', mil(n_)) for k, n_ in J.filter(pl.col('hg').is_not_null())['res_fonte'].value_counts(sort=True).iter_rows()]
    ext = dict(ligas=J['liga'].n_unique(), paises=J['pais'].n_unique(), topo=int(J['topo'].sum()), jovem=int(J['jovem'].sum()), feminino=int(J['feminino'].sum()), taca=int(taca.sum()))
    return tabela(['Recolha', 'Jogos', 'Com resultado usado', 'De', 'A'], A, (1, 2)), tabela(['Tipo', 'Jogos com resultado', 'Empates previstos pela odd', 'Empates vistos', 'z'], T, (1, 2, 3, 4)), tabela(['Fonte do resultado', 'Jogos'], R, (1,)), m, ext


# --------------------------------------------------------------------------------------------- tabelas dos documentos
def tabela(cab, linhas, dir_=()):
    s = '| ' + ' | '.join(cab) + ' |\n|' + '|'.join('--:' if i in dir_ else '---' for i in range(len(cab))) + '|\n'
    return s + '\n'.join('| ' + ' | '.join(str(x) for x in l_) + ' |' for l_ in linhas)


def preencher(s, T):
    """Troca o miolo de cada <!-- tabela:nome --> … <!-- fim -->. O miolo pode estar vazio; nunca passa por cima da marca de outra tabela."""
    return re.sub(r'(<!-- tabela:(\S+) -->\n)(?:(?!<!-- tabela:).)*?(<!-- fim -->)', lambda m: m.group(1) + T.get(m.group(2), 'FALTA A TABELA ' + m.group(2)) + '\n' + m.group(3), s, flags=re.S)


def poe_tabelas(T):
    for p in sorted(AQUI.glob('*.md')):
        s = p.read_text(encoding='utf-8')
        n = preencher(s, T)
        if n != s:
            p.write_text(n, encoding='utf-8')
        falta = set(re.findall(r'<!-- tabela:(\S+) -->', s)) - set(T)
        print(p.name, 'tabelas', len(re.findall(r'<!-- tabela:', s)), 'em falta' if falta else '', falta or '')


def tab_experiencias(E):
    L = []
    for r in E:
        o = max(r['z_max'], key=lambda k: r['z_max'][k] - np.mean(r['z_max_acaso'][k]))
        a = r['persistencia']['acaso']
        s, q = r['seleccao'], r['seleccao_acaso']
        L.append((r['nome'], r['texto'], mil(sum(r['avaliadas'].values())), '%s (acaso %s a %s)' % (v(r['z_max'][o], 1), v(min(r['z_max_acaso'][o]), 1), v(max(r['z_max_acaso'][o]), 1)),
                  '%s (acaso %s a %s)' % (v(r['persistencia']['real'], 2, True), v(min(a), 2, True), v(max(a), 2, True)), s['candidatos'], '%d (acaso %s)' % (s['passam'], v(np.mean([x['passam'] for x in q]), 1)),
                  '%d (acaso %s)' % (s['confirmam_teste'], v(np.mean([x['confirmam_teste'] for x in q]), 1))))
    return tabela(['Experiência', 'O que mede', 'Combinações', 'Maior z', 'Persistência', 'Candidatos', 'Passam a validação', 'Confirmados no teste'], L, (2, 5))


def tab_jogos(E):
    return tabela(['Experiência', 'Treino', 'Validação', 'Teste', 'Condições', 'Variáveis', 'Apostas', '1 condição', '2', '3', '4', 'Sem jogos suficientes', 'Segundos'],
                  [(r['nome'], mil(r['jogos']['treino']), mil(r['jogos']['validacao']), mil(r['jogos']['teste']), r['condicoes'], r['variaveis'], len(r['alvos']), *(mil(r['avaliadas'].get(o, 0)) for o in '1234'), mil(sum(r['sem_jogos'].values())), round(r['segundos']))
                   for r in E], range(1, 13))


def tab_ataques(adv):
    nomes = list(dict.fromkeys(k for r in adv for k in r['adv']['ataques']))
    es = sorted({r['experiencia'] for r in adv})
    L = []
    for a in nomes:
        c = []
        for e in es:
            q = [r['adv']['ataques'][a]['resiste'] for r in adv if r['experiencia'] == e and a in r['adv']['ataques']]
            c.append('%d de %d' % (len(q) - sum(q), len(q)) if q else '—')
        L.append((a, *c))
    return tabela(['Ataque', *('Falham em ' + e for e in es)], L, range(1, len(es) + 1))


# ------------------------------------------------------------------- perguntas do pedido fora da pesquisa (perguntas.py)
ESTUDO = {'R-T6': 'resultado, 6 h antes', 'R-T2': 'resultado, 2 h antes', 'R-T0': 'resultado, no início', 'R-EU-PRE': 'Europa: resultado, sexta ou terça', 'R-EU-FECHO': 'Europa: resultado, fecho', 'M-T2-T0': 'movimento das 2 h ao início',
          'M-EU': 'Europa: movimento até ao fecho'}


def coef(x, casas=2):
    return '%s (%s)' % (v(x[0], casas, True), v(x[1], 1, True))


def tab_interaccoes(L):
    f = lambda x, casas, sinal=False: '%s (acaso %s a %s)' % (v(x[0], casas, sinal), v(min(x[1]), casas, sinal), v(max(x[1]), casas, sinal))                         # noqa: E731
    return tabela(['Estudo', 'Pares × apostas', 'Maior z, em valor absoluto', 'Persistência', 'Candidatos', 'Passam a validação', 'Confirmados no teste'],
                  [(ESTUDO[r['experiencia']], mil(r['pares']), f((r['z_max'], r['z_max_acaso']), 1), f((r['persistencia'], r['persistencia_acaso']), 2, True), r['candidatos'], '%d (acaso %s)' % (r['passam'], v(np.mean(r['passam_acaso']), 1)),
                    '%d (acaso %s)' % (r['confirmam'], v(np.mean(r['confirmam_acaso']), 1))) for r in L], (1, 4))


def tab_sequencias(L):
    out = []
    for c in dict.fromkeys((r['texto'], r['decisao']) for r in L):
        g = [r for r in L if (r['texto'], r['decisao']) == c]
        q = [r for r in g if r.get('jogos', 0) >= 20]
        b = min(q, key=lambda r: r['p']) if q else None
        o = g[0]['por_outra'] if g[0]['na_mesma_fotografia'] is None else '%d (%d ao mesmo tempo)' % (g[0]['por_outra'], g[0]['na_mesma_fotografia'])
        m = next(r for r in g if r['alvo'] == 'mais')
        out.append(('%s: %s' % (g[0]['sequencia'], c[0]), c[1], g[0]['com'], o, *((b['aposta'], '%s contra %s' % (v(b['acerto'], 1, pct=True), v(b['prevista'], 1, pct=True)), '%s (%s a %s)' % tuple(v(b[k], 1, True, True) for k in ('roi', 'roi_lo', 'roi_hi')), v(b['p_corrigido'], 2)) if b else ('poucos jogos', '—', '—', '—')),
                    '%s contra %s (t %s)' % (v(m['mov'], 2, True), v(m['mov_outra_ordem'], 2, True), v(m['mov_dif_t'], 1, True)) if m.get('mov') is not None else '—'))
    return tabela(['Sequência', 'Decisão', 'Jogos por esta ordem', 'Mesmos movimentos por outra ordem', 'Melhor aposta', 'Acerto contra previsto', 'ROI (95 %)', 'p corrigido', 'Mais golos a seguir, em pp: esta ordem contra a outra'], out, (2, 3, 5, 6, 7, 8))


def tab_caminhos(L):
    return tabela(['Movimento', 'Este caminho', 'O outro', 'Jogos', 'Resultado a favor do movimento, em pp', 'Diferença, ao mesmo tamanho (t)', 'p corrigido'],
                  [(r['mercado'], r['grupo'], r['outro'], '%s / %s' % (mil(r['n']), mil(r['n_outro'])), '%s / %s' % (v(r['efeito'], 1, True), v(r['efeito_outro'], 1, True)), coef((r['diferenca'], r['t']), 1), v(r['p_corrigido'], 2)) for r in L], (3, 4, 5, 6))


def tab_confirmacao(L):
    c = lambda r, k: ('%s (%s)' % (v(r[k]['mov'], 2, True), v(r[k]['t_mov'], 1, True)), '%s (%s)' % (v(r[k]['res'], 1, True), v(r[k]['z_res'], 1, True)))                 # noqa: E731
    return tabela(['Da abertura às 2 h', 'Jogos', 'Favorito no handicap: movimento a seguir (t)', 'resultado face à odd (z)', 'Mais golos: movimento a seguir (t)', 'resultado face à odd (z)'],
                  [(r['caso'].replace('favorito sobe', 'favorito ganha força').replace('favorito desce', 'favorito perde força'), mil(r['mais']['n_mov']), *c(r, 'ah_fav'), *c(r, 'mais')) for r in L], range(1, 6))


def tab_assimetria(L):
    return tabela(['Aposta', 'Depois de subir: treino (t)', 'jogos seguintes (t)', 'Depois de descer: treino (t)', 'validação (t)', 'teste (t)', 'Descer menos subir, todos (t)', 'Jogos'],
                  [(AP[r['alvo']], coef(r['treino']['subir']), coef(r['depois']['subir']), *(coef(r[k]['descer']) for k in ('treino', 'validacao', 'teste')), coef(r['tudo']['diferenca']), mil(r['tudo']['n'])) for r in L], range(1, 8))


def tab_instantes(L):
    return tabela(['Jogos', 'Mercado', 'N.º', 'Abertura', '6 h', '2 h', 'Início', 'Da abertura às 6 h, em milésimas (95 %)', 'Das 6 h às 2 h', 'Das 2 h ao início'],
                  [(r['amostra'].split(', ')[1], r['mercado'], mil(r['n']), *(v(x, 4) for x in r['perda'] + [None] * (4 - len(r['perda']))), *('%s (%s a %s)' % tuple(v(y, 1, True) for y in x) for x in r['mudanca_milesimas']), *['—'] * (3 - len(r['mudanca_milesimas']))) for r in L], range(2, 10))


def tab_excesso(L, EU):
    d = {(r['mercado'], r['de'], r['ate']): r for r in L}
    J = (('AB', 'T6'), ('T6', 'T2'), ('T2', 'T0'), ('AB', 'T0'))
    eu = {r['mercado']: r for r in EU if r['epoca'] == 'todas'}
    par = {'1X2, favorito': '1X2, favorito', 'empate': 'empate', 'handicap': 'handicap', 'total de golos': 'Mais de 2,5'}
    return tabela(['Mercado', 'Abertura às 6 h (t)', '6 h às 2 h (t)', '2 h ao início (t)', 'Abertura ao início (t)', 'Europa, até ao fecho (t)'],
                  [(m, *(coef((d[(m, *j)]['coef'], d[(m, *j)]['t'])) for j in J), coef((eu[par[m]]['coef'], eu[par[m]]['t'])) if m in par else '—') for m in dict.fromkeys(r['mercado'] for r in L)], range(1, 6))


def tab_outros_metodos(M):
    """Árvores, perfis, anomalias e percurso: quantos testes, e o melhor deles depois de corrigido."""
    A, Q, N, C = (M[k] for k in ('arvores', 'perfis', 'anomalias', 'percurso'))
    N = [r for r in N if r['estudo'] == 'resultado' and not r['alvo'].endswith(('menos', 'ah_nfav'))]
    pa = [n.p_unilateral((r['z_va'] + r['z_te']) / 2 ** .5) for r in A]
    pn = [2 * n.p_unilateral(abs((r['z_va'] * r['n_va'] ** .5 + r['z_te'] * r['n_te'] ** .5) / (r['n_va'] + r['n_te']) ** .5)) for r in N]
    c = lambda p: v(float(n.bh(p)[1].min()), 2)                                                              # noqa: E731
    return tabela(['Método', 'Testes', 'No treino', 'Depois do treino', 'Menor p corrigido'],
                  [('melhor folha de cada árvore de decisão (2 a 4 níveis)', len(A), 'z médio %s' % v(np.mean([r['z_tr'] for r in A]), 1, True), 'z médio %s' % v(np.mean([(r['z_va'] + r['z_te']) / 2 for r in A]), 1, True), c(pa)),
                   ('perfis de percurso, 6, 10 e 16 grupos', len(Q), '—', 'correlação com o treino %s' % v(np.mean([r['corr'] for r in Q]), 2, True), c([r['p_depois'] for r in Q])),
                   ('jogos anómalos, o resultado foge à odd?', len(N), '—', 'z entre %s e %s' % (v(min(min(r['z_va'], r['z_te']) for r in N), 1, True), v(max(max(r['z_va'], r['z_te']) for r in N), 1, True)), c(pn)),
                   ('18 variáveis do percurso, sabido o ponto de chegada', len(C), '—', 'uma só amostra', c([r['p_percurso'] for r in C]))], (1, 4))


def desempenho(adv):
    """Desempenho de cada padrão que passou a validação, por competição (as 12 com mais jogos depois do treino) e por época ou semana."""
    out = []
    for i, r in enumerate(adv):
        if r['classe'] == 'REJEITADO':
            continue
        f = 100 if r['estudo'] == 'resultado' else 1
        tempo = 'época' if 'EU' in r['experiencia'] else 'semana'
        for g, L in (('competição', r['adv'].get('por_liga') or {}), (tempo, r['adv'].get('por_tempo') or {})):
            out += [dict(id='%s-%03d' % (r['id'], i), classe=CLASSE[r['classe']], por=g, nome=EPOCA(k) if g == 'época' and len(k) == 4 and k.isdigit() else k, jogos=c, efeito_pp=round(f * x, 3)) for k, (c, x) in L.items()]
    return out


def tab_classes(P):
    es = sorted({r['experiencia'] for r in P})
    return tabela(['Classe', *es, 'Total'], [(c, *(sum(r['classe'] == c and r['experiencia'] == e for r in P) for e in es), sum(r['classe'] == c for r in P)) for c in ORDEM], range(1, len(es) + 2))


def tab_padroes(P, quantos=None, exp=None):
    L = [r for r in P if r['classe'] != 'REJECTED' and (exp is None or r['experiencia'] in exp)][:quantos]
    return tabela(['N.º', 'Classe', 'Quando', 'A odd que encurta', 'Jogos depois do treino', 'Movimento a favor', 'Valor à odd da hora', 'Acerto', 'Previsto pela odd'],
                  [(r['posicao'], r['classe'], r['condicoes'], r['aposta'], mil(r['n_depois']), v(r['efeito_depois'], 2, True) + ' pp', '%s %% (%s a %s)' % (v(r['valor_a_odd_da_hora_pct'], 1, True), v(r['valor_lo'], 1, True), v(r['valor_hi'], 1, True)),
                    v(r['acerto'], 1, pct=True), v(r['previsto_pela_odd'], 1, pct=True)) for r in L], (0, 4, 5, 7, 8))


def tab_resultado(P):
    """Padrões de resultado que passaram a validação (e a pista do empate): o que fizeram em cada período."""
    L = [r for r in P if r['estudo'] == EST['resultado']]
    return tabela(['Classe', 'Experiência', 'Quando', 'Aposta', 'Treino', 'Validação', 'Teste', 'p corrigido na validação', 'p no teste', 'ROI de todos os jogos, Bet365'],
                  [(r['classe'], r['experiencia'], r['condicoes'], r['aposta'], *('%s pp em %s' % (v(r['efeito_' + k], 1, True), mil(r['n_' + k])) for k in ('treino', 'validacao', 'teste')), v(r['p_validacao_bh'], 2), v(r['p_teste'], 2),
                    '%s (%s a %s)' % (v(r['roi'], 1, True, True), v(r['roi_lo'], 1, True, True), v(r['roi_hi'], 1, True, True))) for r in L], range(4, 9))


def tab_empate_margem(L):
    return tabela(['Onde', 'Margem tirada por', 'Limiar', 'Jogos', 'Empates a mais nesses jogos', 'Empates a mais nos outros', 'Diferença', 'z da diferença'],
                  [(r['onde'], r['metodo'], v(r['limiar'], 1), mil(r['poucos']['n']), v(r['poucos']['pp'], 1, True) + ' pp', v(r['resto']['pp'], 1, True) + ' pp', v(r['diferenca'], 1, True) + ' pp', v(r['z_diferenca'], 1, True)) for r in L if r['metodo'] == 'potência' or r['limiar'] == 2.4], range(2, 8))


def tab_hipoteses(H):
    L = []
    for h in ('H1', 'H2', 'H3', 'H5', 'H6', 'H7', 'H8'):
        for o in ('goal-roi 2 h', 'goal-roi início', 'Europa, fecho'):
            g = [r for r in H['linhas'] if r['hipotese'] == h and r['onde'] == o and r.get('jogos', 0) >= 20]
            if not g:
                continue
            r = min(g, key=lambda x: x['p'])
            L.append((h, H['texto'][h], onde(o), r['aposta'], mil(r['jogos']), v(r['acerto'], 1, pct=True), v(r['prevista'], 1, pct=True), '%s (%s a %s)' % (v(r['roi'], 1, True, True), v(r['roi_lo'], 1, True, True), v(r['roi_hi'], 1, True, True)), v(r['p'], 3), v(r['p_holm'], 2), v(r['p_bh_todas'], 2)))
    return tabela(['Hipótese', 'O que diz', 'Onde', 'Melhor aposta entre as testadas', 'Jogos', 'Acerto', 'Previsto', 'ROI (95 %)', 'p', 'p corrigido na hipótese', 'p corrigido em todas'], L, (4, 5, 6, 8, 9, 10))


AP = {'fav': 'vence o favorito', 'emp': 'empate', 'nfav': 'vence o não favorito', 'ah_fav': 'favorito no handicap', 'ah_nfav': 'não favorito no handicap', 'mais': 'Mais golos', 'menos': 'Menos golos', 'gfav_mais': 'golos do favorito: Mais',
      'gnfav_mais': 'golos do não favorito: Mais', 'o2.5': 'Mais de 2,5', 'u2.5': 'Menos de 2,5'}
QD = {'T6': '6 h antes', 'T2': '2 h antes', 'T0': 'início', 'Europa PRE': 'Europa, sexta ou terça', 'Europa FECHO': 'Europa, fecho'}


def onde(x):
    return x.replace('goal-roi', 'Goal-ROI')


def tab_modelos(R, estudo):
    if estudo == 'resultado':
        return tabela(['Decisão', 'Aposta', 'Modelo', 'Jogos previstos', 'R² fora do treino', 'Apostas com valor previsto', 'ROI delas (95 %)', 'ROI de todas'],
                      [(QD[r['relogio']], AP[r['alvo']], r['modelo'], mil(r['n']), '%s %% (%s a %s)' % (v(r['r2'], 2, True), v(r['lo'], 2, True), v(r['hi'], 2, True)), mil(r['apostas']),
                        '%s (%s a %s)' % (v(r['roi'], 1, True, True), v(r['roi_lo'], 1, True, True), v(r['roi_hi'], 1, True, True)) if r['apostas'] >= 30 else '— (poucas)', v(r['roi_todas'], 1, True, True)) for r in R['resultado']], (3, 5, 7))
    return tabela(['Decisão', 'Até', 'Aposta', 'Modelo', 'Jogos previstos', 'R² fora do treino', '10 % com maior previsão: movimento', 'valor à odd da hora (95 %)', 'valor de todas'],
                  [(QD[r['relogio']], QD.get(r['ate'], r['ate']), AP[r['alvo']], r['modelo'], mil(r['n']), '%s %% (%s a %s)' % (v(r['r2'], 1, True), v(r['lo'], 1, True), v(r['hi'], 1, True)), v(r['dec_topo_mov'], 2, True) + ' pp',
                    '%s %% (%s a %s)' % (v(r['dec_topo_liquido'], 1, True), v(r['dec_topo_lo'], 1, True), v(r['dec_topo_hi'], 1, True)), v(r['liquido_todos'], 1, True) + ' %') for r in R['movimento']], (4, 6, 8))


def tab_poder(C):
    return tabela(['Estudo', 'Vantagem verdadeira plantada', 'ROI verdadeiro', 'Jogos do padrão no treino', 'Encontrada na validação', 'Confirmada no teste'],
                  [({'R-T2': 'Goal-ROI, 2 h antes', 'R-EU-PRE': 'Europa, sexta ou terça'}[r['estudo']], '+%s pp' % v(r['efeito_pp'], 0), v(r['roi_verdadeiro'], 0, True, True), round(r['n_treino']), v(r['encontrado'], 0, pct=True), v(r['confirmado'], 0, pct=True)) for r in C['poder']], range(1, 6))


def linha_conta(nm, r):
    if r.get('apostas', 0) < 5:
        return (nm, r.get('apostas', 0), *['—'] * 9)
    k = r['kelly']
    return (nm, mil(r['apostas']), v(r['odd'], 2), v(r['acerto'], 1, pct=True), v(r['previsto'], 1, pct=True), '%s (%s a %s)' % (v(r['roi'], 1, True, True), v(r['roi_lo'], 1, True, True), v(r['roi_hi'], 1, True, True)),
            '%s (%s a %s)' % (v(r['clv'], 1, True, True), v(r['clv_lo'], 1, True, True), v(r['clv_hi'], 1, True, True)) if r.get('clv') is not None else '—', v(r['lucro'], 1, True), v(r['queda_max'], 1), v(r['factor_lucro'], 2), v(k['final'], 0))


CAB_CONTA = ['Conta', 'Apostas', 'Odd média', 'Acerto', 'Previsto pela odd', 'ROI (95 %)', 'CLV (95 %)', 'Lucro (u)', 'Maior queda (u)', 'Factor de lucro', 'Banca de 100 com Kelly a 1/4']


def tab_exclusoes(R):
    ks = list(dict.fromkeys(k for r in ('T6', 'T2', 'T0') for k in R['exclusoes ' + r]))
    return tabela(['Jogos', '6 h antes', '2 h antes', 'início'], [(k, *(mil(R['exclusoes ' + r][k]) if k in R['exclusoes ' + r] else '—' for r in ('T6', 'T2', 'T0'))) for k in ks], (1, 2, 3))


def tab_acerto(R):
    L = []
    for rel, tx in (('T6', '6 h antes'), ('T2', '2 h antes'), ('T0', 'início')):
        for o in ('1.3', '1.7'):
            r = R['acerto ' + rel][o]
            L.append((tx, 'odd média ≥ ' + o.replace('.', ','), mil(r['avaliados']), v(r['acerto_tr'], 1, pct=True), v(r['acerto_dep'], 1, pct=True), v(r['previsto_dep'], 1, pct=True), v(r['roi_tr'], 1, True, True), v(r['roi_dep'], 1, True, True)))
    return tabela(['Decisão', 'Filtro', 'Condições e pares ordenados', 'Acerto dos 20 melhores no treino', 'Acerto deles depois', 'O que a odd previa', 'ROI no treino', 'ROI depois'], L, range(2, 8))


def tab_acerto_lista(R, rel='T2', o='1.7', k=10):
    return tabela(['Aposta', 'Quando', 'Odd média', 'Acerto no treino', 'Acerto depois', 'A odd previa', 'Jogos (treino / depois)'],
                  [(r['aposta'], ' E '.join(r['condicoes']), v(r['odd'], 2), v(r['acerto_tr'], 0, pct=True), v(r['acerto_dep'], 0, pct=True), v(r['previsto_dep'], 0, pct=True), '%d / %d' % (r['n_tr'], r['n_dep'])) for r in R['acerto ' + rel][o]['linhas'][:k]], (2, 3, 4, 5, 6))


def tab_u1(U, H):
    L = []
    for r in U:
        for nm, k in (('tudo', 'tudo'), ('treino', 'tr'), ('validação', 'va'), ('teste', 'te')):
            x = r[k]
            if x.get('jogos'):
                L.append((onde(r['onde']), nm, mil(x['jogos']), v(x['odd'], 2), v(x['acerto'], 1, pct=True), v(x['prevista'], 1, pct=True), '%s (%s a %s)' % (v(x['roi'], 1, True, True), v(x['roi_lo'], 1, True, True), v(x['roi_hi'], 1, True, True)), v(x['z'], 1, True)))
        for nm, x in r.get('epocas', {}).items():
            L.append((onde(r['onde']), 'época 20%s/%s' % (nm[:2], nm[2:]), mil(x['jogos']), v(x['odd'], 2), v(x['acerto'], 1, pct=True), v(x['prevista'], 1, pct=True), '%s (%s a %s)' % (v(x['roi'], 1, True, True), v(x['roi_lo'], 1, True, True), v(x['roi_hi'], 1, True, True)), v(x['z'], 1, True)))
    return tabela(['Onde', 'Período', 'Jogos', 'Odd média', 'Acerto de Mais de 2,5', 'Previsto pela odd', 'ROI (95 %)', 'z'], L, (2, 3, 4, 5, 7))


def tab_xbet(R):
    alv = {'fav', 'nfav', 'ah_fav', 'mais', 'menos', 'o2.5', 'o3.5', 'gfav_mais'}
    R = dict(R, xbet_fecho=[r for r in R['xbet_fecho'] if r['hora'] == 'T2' and (r['grupo'] == 'todos' or r['grupo'].startswith('Pinnacle já'))])
    return tabela(['Hora', 'Aposta', 'Grupo', 'Jogos', 'Odd 1xBet', 'Odd Pinnacle', 'Valor na 1xBet (95 %)', 'Valor na Pinnacle', 'ROI na 1xBet (95 %)'],
                  [('6 h' if r['hora'] == 'T6' else '2 h', r['aposta'], r['grupo'], mil(r['n']), v(r['odd_1xbet'], 2), v(r['odd_pinnacle'], 2), '%s %% (%s a %s)' % tuple(v(x, 1, True) for x in r['valor']), v(r['valor_pinnacle'], 1, True) + ' %',
                    '%s (%s a %s)' % tuple(v(x, 1, True, True) for x in r['roi'])) for r in R['xbet_fecho'] if r['alvo'] in alv], (3, 4, 5, 7))


def tab_conta(Q):
    L = []
    for r in Q:
        for f, x in r['factores'].items():
            if r['alvo'] in ('mais', 'ah_fav'):
                L.append((r['aposta'], f, mil(x['n']), v(x['sozinho'], 2, True) + ' pp', v(x['coef'], 2, True) + ' pp', v(x['t'], 1, True)))
    return tabela(['Aposta', 'Factor', 'Jogos', 'Movimento médio', 'Efeito próprio, com os outros no ajuste', 't'], L, (2, 3, 4, 5))


def ic(x, k='roi', casas=1):
    """ROI com intervalo, a partir de uma conta de precos.empate."""
    return '—' if not x or x.get(k) is None else '%s (%s a %s)' % (v(x[k], casas, True, True), v(x['lo'], casas, True, True), v(x['hi'], casas, True, True))


def tab_replica(R, q=15):
    return tabela(['Aposta', 'Quando', 'Europa, treino', 'Europa, épocas seguintes', 'Goal-ROI, 2 h antes', 'p das duas juntas', 'p corrigido'],
                  [(r['aposta'], ' E '.join(r['condicoes']), '%s pp em %s' % (v(r['pp_treino'], 1, True), mil(r['n_treino'])), '%s pp em %s' % (v(r['pp_depois'], 1, True), mil(r['n_depois'])),
                    '%s pp em %s' % (v(r['pp_goalroi'], 1, True), mil(r['n_goalroi'])), v(r['p_junto'], 3), v(r['p_corrigido'], 2)) for r in R['linhas'][:q]], range(2, 7))


def tab_empate(E):
    L = []
    for k, t in (('PRE', 'Europa, odd de sexta ou terça'), ('FECHO', 'Europa, fecho')):
        r = E['europa'][k]
        L.append((t, mil(r['n']), v(r['empates'], 1, pct=True), v(r['previsto'], 1, pct=True), v(r['excesso_pp'], 1, True) + ' pp', v(r['z'], 1, True), ic(r['casas']['Pinnacle']), 'Bet365 ' + ic(r['casas']['Bet365']) + '; melhor odd ' + ic(r['casas']['melhor odd'])))
    for k, t in (('T6', 'Goal-ROI, 6 h antes'), ('T2', 'Goal-ROI, 2 h antes'), ('T0', 'Goal-ROI, início')):
        r = E['goalroi'][k]
        L.append((t, mil(r['n']), v(r['empates'], 1, pct=True), v(r['previsto'], 1, pct=True), v(r['excesso_pp'], 1, True) + ' pp', v(r['z'], 1, True), ic(r['pinnacle']), ('1xBet ' + ic(r['xbet'])) if r.get('xbet') else '—'))
    return tabela(['Onde', 'Jogos', 'Empates', 'Previstos pela odd', 'Diferença', 'z', 'ROI na Pinnacle (95 %)', 'ROI noutras odds (95 %)'], L, (1, 2, 3, 4, 5))


def tab_empate_epocas(E):
    return tabela(['Época', 'Jogos', 'Empates', 'Previstos', 'z', 'ROI na Bet365', 'ROI na Pinnacle', 'ROI à melhor odd'],
                  [('20%s/%s' % (r['epoca'][:2], r['epoca'][2:]), mil(r['n']), v(r['empates'], 1, pct=True), v(r['previsto'], 1, pct=True), v(r['z'], 1, True), v(r['roi_bet365'], 1, True, True), v(r['roi_pinnacle'], 1, True, True), v(r['roi_melhor'], 1, True, True)) for r in E['epocas']], range(1, 8))


def tab_empate_faixas(E):
    f = lambda x: '%s pp em %s' % (v(x['pp'], 1, True), mil(x['n']))                                    # noqa: E731
    return tabela(['Golos esperados', 'Europa, treino', 'Europa, épocas seguintes', 'Goal-ROI, 2 h antes'], [('%s a %s' % (v(r['de'], 1), v(r['ate'], 1)) if r['ate'] < 9 else 'mais de ' + v(r['de'], 1), f(r['treino']), f(r['depois']), f(r['goalroi'])) for r in E['faixas']], (1, 2, 3))


def tab_empate_ataques(E):
    L = []
    ks = list(dict.fromkeys([*E['ataques_europa']['ataques'], *E['ataques_goalroi']['ataques']]))
    for k in ks:
        L.append((k, *('—' if k not in E[q]['ataques'] else 'resiste' if E[q]['ataques'][k]['resiste'] else '**falha**' for q in ('ataques_europa', 'ataques_goalroi'))))
    return tabela(['Ataque', 'Europa, épocas seguintes', 'Goal-ROI, validação e teste'], L)


def tab_atributos(base):
    """Dicionário das variáveis, com a definição e a hora a que cada uma fica disponível."""
    DISP = {'ab_6': '6 h antes', '6_2': '2 h antes', 'ab_2': '2 h antes', '2_0': 'última fotografia', 'ab_0': 'última fotografia'}
    B = at.Base(base)
    visto = {}
    for rel in ('T6', 'T2', 'T0'):
        for k, d in at.mesa(B, rel)['D'].items():
            r = visto.setdefault(k, dict(d, relogios=[]))
            r['relogios'].append(rel)
    G = {'nivel': 'nível', 'mov': 'movimento', 'odd': 'odd em bruto', 'relacao': 'relação entre mercados', 'marca': 'marca (0 ou 1)', 'marca3': 'sentido (−1, 0, 1)', 'percurso': 'percurso'}
    H = {'T6': '6 h antes', 'T2': '2 h antes', 'T0': 'última fotografia'}
    A = [('`%s`' % k, d['texto'], G[d['grupo']], DISP.get(d['janela']) or ('percurso completo: última fotografia' if d['grupo'] == 'percurso' or k == 'ordem' else 'abertura' if k.endswith('_ab') else 'na hora da decisão'), ', '.join(H[x] for x in d['relogios'])) for k, d in visto.items()]
    E = {}
    for rel in ('PRE', 'FECHO'):
        M, _ = co.ler_mesa(base, 'europa', rel)
        for k, d in M['D'].items():
            E.setdefault(k, dict(d, relogios=[]))['relogios'].append(rel)
    C = [('`%s`' % k, d['texto'], G[d['grupo']], 'fecho' if d['janela'] else 'na hora da decisão', ' e '.join({'PRE': 'odd de sexta ou terça', 'FECHO': 'odd de fecho'}[x] for x in d['relogios'])) for k, d in E.items()]
    cab = ['Variável', 'O que é', 'Tipo', 'Disponível a partir de', 'Usada nas decisões']
    return tabela(cab, A), tabela(cab, C), len(A), len(C)


# --------------------------------------------------------------------------------------------- dados do painel
def r3(x, c=3):
    return None if x is None or not np.isfinite(x) else round(float(x), c)


def painel(E, P, X, tot, comb_ensaios):
    """Só números já resumidos: nenhuma série de odds, nada que permita reconstruí-las."""
    em = X['precos']['empate']
    cz = lambda c: None if not c or c.get('roi') is None else [r3(c['roi']), r3(c['lo']), r3(c['hi']), c['n']]             # noqa: E731
    fr = next(r for r in X['empate'] if r['onde'].startswith('Goal-ROI, 2 h') and r['metodo'] == 'potência' and r['limiar'] == 2.3)
    pista = dict(classe='EXPLORATORY', p_corrigido=r3(next(r for r in P if r['id'].endswith('-empate'))['p_validacao_bh'], 2), fragil=dict(limiar=2.3, pp=r3(fr['poucos']['pp'], 1), n=fr['poucos']['n']), limiar=em['limiar'], junto=dict(z=r3(em['junto']['z'], 2), p=r3(em['junto']['p'], 5), n=em['junto']['n']), prova=em['prova'],
                 epocas=[dict(onde='20%s/%s' % (r['epoca'][:2], r['epoca'][2:]), n=r['n'], visto=r3(r['empates']), previsto=r3(r['previsto'])) for r in em['epocas']],
                 onde=[dict(onde=t, n=r['n'], visto=r3(r['empates']), previsto=r3(r['previsto']), z=r3(r['z'], 1), pp=r3(r['excesso_pp'], 2)) for t, r in (('Europa, oito épocas', em['europa']['PRE']), ('Goal-ROI, 6 h antes', em['goalroi']['T6']), ('Goal-ROI, 2 h antes', em['goalroi']['T2']), ('Goal-ROI, no início', em['goalroi']['T0']))],
                 roi=[dict(onde=t, roi=cz(c)) for t, c in (('Europa, Bet365', em['europa']['PRE']['casas']['Bet365']), ('Europa, Pinnacle', em['europa']['PRE']['casas']['Pinnacle']), ('Europa, melhor odd do mercado', em['europa']['PRE']['casas']['melhor odd']), ('Goal-ROI, Pinnacle às 6 h', em['goalroi']['T6']['pinnacle']),
                                                                 ('Goal-ROI, Pinnacle às 2 h', em['goalroi']['T2']['pinnacle']), ('Goal-ROI, 1xBet às 6 h', em['goalroi']['T6']['xbet']), ('Goal-ROI, 1xBet às 2 h', em['goalroi']['T2']['xbet'])) if cz(c)])
    B, H, R, M, C, U, Q = (X[k] for k in ('backtest', 'hipoteses', 'relacoes', 'modelos', 'controlos', 'alerta_u1', 'o_que_conta'))
    Z = X['casas']['europa']
    m4 = lambda x: None if not x or x.get('media') is None else [r3(x[k], 6) for k in ('media', 'lo', 'hi')]             # noqa: E731
    lin = lambda nm, r: dict(nome=nm, n=r['n'], previsto=r3(r['previsto'], 4), pinnacle=m4(r['pinnacle']), media=m4(r.get('media')), roi=m4(r['roi']), lucro=r3(r.get('lucro'), 0), queda=r3(r.get('queda_max'), 0))                       # noqa: E731
    cs = dict(classe=CLASSE[X['casas']['classe']], limiar=.02, periodos=[lin(PER[r['periodo']], r) for r in Z['limiares'] if r['limiar'] == .02], mercados=[lin(r['mercado'], r) for r in Z['mercados'] if r['periodo'] == 'tudo'], epocas=[lin(EPOCA(r['epoca']), r) for r in Z['epocas']],
              casas=[lin(r['casa'], r) for r in Z['casas']], pior=m4(Z['ataques']['outro juiz e preço 1 % pior']), pior1=m4(Z['ataques']['preço 1 % pior do que o publicado']), chega=int(np.ceil((2.8 * Z['chega']['desvio_valor'] / next(r for r in Z['limiares'] if r['limiar'] == .02 and r['periodo'] == 'depois do treino')['pinnacle']['media']) ** 2)),
              goalroi=[dict(lin(r['grupo'], dict(r, media=None)), hora=r['hora'], vistos=r['jogos_vistos'], jogos=r['jogos']) for r in X['casas']['goalroi'] if 'uma por jogo' in r['grupo']])
    exp = []
    for r in E:
        a, s = r['persistencia']['acaso'], r['seleccao']
        exp.append(dict(nome=r['nome'], texto=r['texto'], estudo=r['estudo'], comb=sum(r['avaliadas'].values()), por_ordem=[r['avaliadas'].get(o, 0) for o in '1234'], jogos=list(r['jogos'].values()), persist=[r3(r['persistencia']['real']), r3(min(a)), r3(max(a))],
                        cand=s['candidatos'], passam=s['passam'], conf=s['confirmam_teste'], passam_acaso=r3(np.mean([x['passam'] for x in r['seleccao_acaso']]), 1), id=r['id']))
    al = []
    for u in U:
        x = u['tudo']
        al.append(dict(onde=u['onde'], n=x['jogos'], odd=r3(x['odd'], 2), acerto=r3(x['acerto']), previsto=r3(x['prevista']), roi=r3(x['roi']), lo=r3(x['roi_lo']), hi=r3(x['roi_hi']), europa='Europa' in u['onde'],
                       epocas=[dict(onde='20%s/%s' % (k[:2], k[2:]), n=y['jogos'], acerto=r3(y['acerto']), previsto=r3(y['prevista']), roi=r3(y['roi']), lo=r3(y['roi_lo']), hi=r3(y['roi_hi'])) for k, y in u.get('epocas', {}).items()]))
    ac = [dict(hora=rel, odd=o, tr=r3(q['acerto_tr']), dep=r3(q['acerto_dep']), prev=r3(q['previsto_dep']), roi_tr=r3(q['roi_tr']), roi_dep=r3(q['roi_dep']), n=q['avaliados'],
               lista=[dict(aposta=y['aposta'], quando=' e '.join(y['condicoes']), odd=r3(y['odd'], 2), tr=r3(y['acerto_tr']), dep=r3(y['acerto_dep']), prev=r3(y['previsto_dep']), n_tr=y['n_tr'], n_dep=y['n_dep']) for y in q['linhas']] if (rel, o) == ('T2', '1.7') else [])
          for rel in ('T6', 'T2', 'T0') for o, q in B['acerto ' + rel].items()]
    grupos = [dict(grupo=r['grupo'], **{k: dict(n=r[k]['n'], mov=r3(r[k]['mov'], 2), t=r3(r[k]['t'], 1)) for k in ('mais', 'ah_fav')}) for r in R['por_grupo']]
    rel = [dict(min=r['minutos'], margem_golos=r3(r['mrg_tot'], 2), margem_handicap=r3(r['mrg_ah'], 2), margem_1x2=r3(r['mrg_ml'], 2), mais=r3(r['liq_mais'], 2), mais_forte=r3(r['liq_mais_forte'], 2), menos=r3(r['liq_menos'], 2)) for r in R['relogio']['curva']]
    pares = [dict(aposta=r['aposta'], grupo=r['grupo'], entre=r['entre'], n=r['n'], dif=[r3(x, 2) for x in r['dif']]) for r in R['relogio']['pares']]
    pad = [dict(pos=r['posicao'], classe=r['classe'], estudo=r['experiencia'], quando=r['condicoes'], aposta=r['aposta'], familia=r['familia'], n=r['n_depois'], mov=r3(r['efeito_depois'], 2), valor=r3(r['valor_a_odd_da_hora_pct'], 1), acerto=r3(r['acerto']), previsto=r3(r['previsto_pela_odd']),
                odd=r3(r['odd_media'], 2), roi=r3(r['roi']), lo=r3(r['roi_lo']), hi=r3(r['roi_hi']), jogos=r['jogos_com_resultado'], ataques=[r['resistiu'], r['ataques']], outra=r3(r['outra_base_efeito'], 2)) for r in P if r['classe'] in ('ROBUST', 'VALIDATED')][:60]
    hip = []
    for h in ('H1', 'H2', 'H3', 'H4', 'H5', 'H6', 'H7', 'H8', 'H9', 'H10'):
        g = [r for r in H['linhas'] if r['hipotese'] == h and r.get('jogos', 0) >= 20]
        if g:
            r = min(g, key=lambda x: x['p'])
            hip.append(dict(id=h, texto=H['texto'][h], melhor='%s (%s)' % (r['aposta'], r['onde']), n=r['jogos'], acerto=r3(r['acerto']), previsto=r3(r['prevista']), p=r3(r['p'], 4), p_corr=r3(r['p_bh_todas']), estado='não se confirma'))
        elif h == 'H4':
            hip.append(dict(id=h, texto=H['texto'][h], estado='não se pode testar: não há odds de ambas marcam'))
        elif h == 'H9':
            r = min(H['h9'], key=lambda x: x['p_tamanho'])
            hip.append(dict(id=h, texto=H['texto'][h], melhor='%s (%s)' % (r['alvo'], r['onde']), n=r['n'], p=r3(r['p_tamanho'], 4), estado='não se confirma'))
        elif h == 'H10':
            hip.append(dict(id=h, texto=H['texto'][h], p=r3(min(r['p_global'] for r in H['h10']), 3), estado='não se confirma'))
    G = X['perguntas']
    for q in 'AB':
        r = min((r for r in G['sequencias'] if r['sequencia'] == q and r.get('jogos', 0) >= 20), key=lambda x: x['p'])
        hip.append(dict(id='Sequência ' + q, texto=r['texto'], melhor='%s (%s)' % (r['aposta'], r['decisao']), n=r['jogos'], acerto=r3(r['acerto']), previsto=r3(r['prevista']), p_corr=r3(r['p_corrigido']), estado='não se confirma'))
    c = [r for r in G['sequencias'] if r['sequencia'] == 'C' and r['decisao'] == '2 h' and r['alvo'] == 'fav']
    hip.append(dict(id='Sequência C', texto=c[0]['texto'].split(', a favor')[0], n=sum(r['com'] for r in c), estado='quase não acontece: em %s jogos os dois mexem na mesma fotografia' % mil(sum(r['na_mesma_fotografia'] for r in c))))
    r = min(G['caminhos'], key=lambda x: x['p'])
    hip.append(dict(id='Percurso', texto='o mesmo movimento, depressa ou devagar, cedo ou tarde, com ou sem recuos', n=r['n'] + r['n_outro'], p_corr=r3(r['p_corrigido']), estado='não se confirma'))
    a, b = (sum(r['confirmam'] for r in G['interaccoes'] if r['estudo'] == k) for k in ('resultado', 'movimento'))
    hip.append(dict(id='Interacções', texto='duas condições juntas dão mais do que a soma das duas (%s contrastes)' % mil(sum(r['pares'] for r in G['interaccoes'])), estado='no resultado, %s; no movimento da odd, %d confirmadas, sem lucro' % ('nenhuma' if not a else a, b)))
    bt = []
    for rel_, tx in (('T6', '6 h antes'), ('T2', '2 h antes'), ('T0', 'no início')):
        r = B['procedimento ' + rel_]
        bt.append(dict(hora=tx, n=r.get('apostas'), acerto=r3(r.get('acerto')), previsto=r3(r.get('previsto')), roi=r3(r.get('roi')), lo=r3(r.get('roi_lo')), hi=r3(r.get('roi_hi')), clv=r3(r.get('clv')), queda=r3(r.get('queda_max'), 1), kelly=r3((r.get('kelly') or {}).get('final'), 0)))
    xb = [dict(hora=r['hora'], aposta=r['aposta'], grupo=r['grupo'], n=r['n'], valor=[r3(x, 1) for x in r['valor']], pinnacle=r3(r['valor_pinnacle'], 1)) for r in R['xbet_fecho'] if r['alvo'] in ('mais', 'o2.5', 'fav', 'ah_fav', 'gfav_mais')]
    mod = [dict(hora=r['relogio'], ate=r['ate'], aposta=r['alvo'], r2=r3(r['r2'], 1), lo=r3(r['lo'], 1), hi=r3(r['hi'], 1), topo=r3(r['dec_topo_mov'], 2), valor=r3(r['dec_topo_liquido'], 1)) for r in M['movimento'] if r['modelo'] == 'boosting' and r['alvo'] in ('mais', 'ah_fav', 'fav', 'emp', 'o2.5')]
    cont = [dict(aposta=r['aposta'], factores=[dict(nome=k, n=x['n'], sozinho=r3(x['sozinho'], 2), proprio=r3(x['coef'], 2), t=r3(x['t'], 1)) for k, x in r['factores'].items()]) for r in Q if r['alvo'] in ('mais', 'ah_fav')]
    return dict(gerado=max(r['quando'] for r in E), jogos=tot['jogos'], com_resultado=tot['com_resultado'], europa=49146, combinacoes=sum(sum(r['avaliadas'].values()) for r in E), combinacoes_ensaios=comb_ensaios, experiencias=exp, alerta=al, acerto=ac, grupos=grupos, relogio=rel, pares=pares,
                pista=pista, casas=cs, padroes=pad, classes={c: sum(r['classe'] == c for r in P) for c in ORDEM}, hipoteses=hip, backtest=bt, xbet=xb, modelos=mod, conta=cont, poder=[{k: (r3(x, 3) if isinstance(x, float) else x) for k, x in r.items()} for r in C['poder']])


def main(base, saida, ensaios=()):
    saida = Path(saida)
    E = exps(saida)
    ordem = {k: i for i, k in enumerate([*co.EXP, 'C-EU-PRE', 'C-EU-FECHO'])}
    E.sort(key=lambda r: ordem[r['nome']])
    X = {k: ler(saida / ('%s.json' % k)) for k in ('backtest', 'hipoteses', 'relacoes', 'modelos', 'controlos', 'alerta_u1', 'o_que_conta', 'adversario', 'precos', 'empate', 'casas', 'perguntas')}
    adv = X['adversario']
    P = ordenar([padrao(r, i) for i, r in enumerate(adv)] + [linha_empate(saida, X['precos']['empate']), linha_casas(X['casas'])])
    log, comb = [], 0
    for i, p in enumerate(ensaios, 1):
        L = registo(exps(p), 'ensaio %d' % i)
        log += L
        comb += sum(r['avaliadas_total'] for r in L)
    log += registo(E, 'final')
    Z = X['casas']
    f = {r['periodo']: r for r in Z['europa']['limiares'] if r['limiar'] == .02}
    log.append(dict(versao='final', id=Z['id'], experiencia='CASAS', descricao='regra conhecida, não procurada: a melhor odd paga mais do que o preço justo da Pinnacle', origem='europa e goal-roi', decisao='PRE, 6 h e 2 h', estudo='valor da odd entre casas',
                    **{'jogos_' + k: f[k]['jogos'] for k in ('treino', 'validacao', 'teste')}, avaliadas_total=Z['regras_testadas'], candidatos=1, passam_validacao=int(Z['classe'] != 'REJEITADO'), confirmam_teste=int(Z['classe'] not in ('REJEITADO', 'EXPLORATÓRIO'))))
    escreve('EXPERIMENT_LOG.csv', log)
    escreve('DISCOVERED_PATTERNS.csv', [r for r in P if r['classe'] != 'REJECTED'], ['posicao', 'classe', 'pontuacao', *(k for k in P[0] if k not in ('posicao', 'classe', 'pontuacao'))] if P else None)
    escreve('PATTERNS_BY_GROUP.csv', desempenho(adv))
    escreve('REJECTED_PATTERNS.csv', rejeitados(saida, P))
    hip = hipoteses_csv(saida, X['hipoteses'])
    for r in X['casas']['europa']['limiares']:
        hip.append(dict(tipo='nomeada', id='CASAS', experiencia='Europa, ' + PER[r['periodo']], hipotese='a melhor odd paga acima do preço justo da Pinnacle', definicao='mais de %s; valor medido no fecho da Pinnacle' % v(r['limiar'], 0, pct=True), aposta='1X2, Mais/Menos de 2,5 e handicap', n=r['n'], z=r['pinnacle']['z'],
                        p=r['pinnacle']['p'], p_corrigido=min(1, 4 * r['pinnacle']['p']), roi=r['roi']['media'], estado='passou a validação' if r['periodo'] == 'validacao' else 'medida'))
    G = X['perguntas']
    for r in G['sequencias']:
        hip.append(dict(tipo='nomeada', id='SEQ-' + r['sequencia'], experiencia='Goal-ROI, ' + r['decisao'], hipotese=r['texto'], definicao='passos de 1,5 pp, 0,8 pp ou 0,08 golos, em fotografias diferentes', aposta=r['aposta'], n=r.get('jogos'), z=r.get('z'), p=r.get('p'), p_corrigido=r.get('p_corrigido'),
                        acerto=r.get('acerto'), previsto=r.get('prevista'), roi=r.get('roi'), estado='poucos jogos' if r.get('p_corrigido') is None else 'rejeitada' if r['p_corrigido'] > .05 else 'por confirmar'))
    for r in G['caminhos']:
        hip.append(dict(tipo='nomeada', id='CAMINHO', experiencia='Goal-ROI, início', hipotese='%s: %s contra %s' % (r['mercado'], r['grupo'], r['outro']), definicao='resultado a favor do movimento, ao mesmo tamanho de movimento', n=r['n'] + r['n_outro'], z=r['t'], p=r['p'], p_corrigido=r['p_corrigido'],
                        estado='rejeitada' if r['p_corrigido'] > .05 else 'por confirmar'))
    for r in G['interaccoes']:
        hip.append(dict(tipo='agregado', id='INTERACCOES', experiencia=r['experiencia'], hipotese='interacção entre duas condições, todos os pares', definicao='z máximo no acaso: %s' % v(float(np.mean(r['z_max_acaso'])), 2), z=r['z_max'], testes=r['pares'], estado='avaliadas'))
        for x in r['melhores']:
            hip.append(dict(tipo='interacção que passou a validação', id='INTERACCOES', experiencia=r['experiencia'], hipotese=x['a'] + ' COM ' + x['b'], definicao='contraste 2x2', aposta=x['aposta'], z=x['z_treino'], p_corrigido=x['p_bh'], estado='confirmada no teste' if x['p_holm'] <= .05 else 'não confirmada no teste'))
    escreve('HYPOTHESIS_REGISTRY.csv', hip)
    L, tot, D = cobertura(base)
    L.write_csv(AQUI / 'COVERAGE.csv')
    (AQUI / 'EXCLUDED.csv').write_text(''.join(x for x in open(Path(base) / 'excluidos.csv', encoding='utf-8') if x.strip()), encoding='utf-8')
    print('COVERAGE.csv', len(L), 'competições', tot)
    dic, dic_eu, na, ne = tab_atributos(base)
    amostra, tacas, fontes_res, man, ext = auditoria(base)
    print(man, ext)
    mk = pl.read_csv(Path(base) / 'cobertura_mercados.csv')
    B, H, R, M, C, U, Q = (X[k] for k in ('backtest', 'hipoteses', 'relacoes', 'modelos', 'controlos', 'alerta_u1', 'o_que_conta'))
    T = dict(experiencias=tab_experiencias(E), jogos=tab_jogos(E), ataques=tab_ataques(adv), classes=tab_classes(P), padroes_goalroi=tab_padroes(P, 25, ('M-T2-T0', 'S-T2')), padroes_europa=tab_padroes(P, 25, ('M-EU',)), padroes=tab_padroes([r for r in P if r['familia'] != 'comparar casas'], 10), hipoteses=tab_hipoteses(H),
             modelos_resultado=tab_modelos(M, 'resultado'), modelos_movimento=tab_modelos(M, 'movimento'), poder=tab_poder(C), exclusoes=tab_exclusoes(B), acerto=tab_acerto(B), acerto_lista=tab_acerto_lista(B), u1=tab_u1(U, H), xbet=tab_xbet(R), o_que_conta=tab_conta(Q),
             contas_empate=tabela(CAB_CONTA, [linha_conta(k.replace('empate ', ''), r) for k, r in B.items() if k.startswith('empate')], range(1, 11)),
             relogio_pares=tabela(['Aposta', 'Jogos em que', 'Do momento ao momento', 'Jogos', 'Diferença de valor, em pontos (95 %)'], [({'mais': 'Mais golos', 'menos': 'Menos golos'}[r['aposta']], r['grupo'], r['entre'], mil(r['n']), '%s (%s a %s)' % tuple(v(x, 2, True) for x in r['dif'])) for r in R['relogio']['pares']], (3, 4)),
             detectavel=tabela(['Apostas', 'Vantagem mínima que se vê', 'ROI correspondente'], [(mil(r['apostas']), v(r['efeito_pp'], 1, True) + ' pp', v(r['roi'], 1, True, True)) for r in C['detectavel']], (0, 1, 2)),
             replica=tab_replica(X['precos']['replica']), empate=tab_empate(X['precos']['empate']), empate_epocas=tab_empate_epocas(X['precos']['empate']), empate_faixas=tab_empate_faixas(X['precos']['empate']), empate_ataques=tab_empate_ataques(X['precos']['empate']), empate_margem=tab_empate_margem(X['empate']), padroes_resultado=tab_resultado(P),
             casas_periodos=tab_casas([r for r in Z['europa']['limiares'] if r['periodo'] != 'depois do treino'], ('limiar', 'periodo'), ('Paga acima do justo', 'Período'), lambda x: 'mais de ' + v(x, 0, pct=True)),
             casas_mercados=tab_casas([r for r in Z['europa']['mercados'] if r['periodo'] != 'depois do treino'], ('mercado', 'periodo'), ('Mercado', 'Período')), casas_epocas=tab_casas(Z['europa']['epocas'], ('epoca',), ('Época',), EPOCA),
             casas_livros=tab_casas_livros(Z['europa']['casas']), casas_ataques=tab_casas_ataques(Z['europa']['ataques']), casas_goalroi=tab_casas_goalroi(Z['goalroi']), casas_tectos=tab_casas_tectos(Z['europa']['tectos']), casas_frescura=tab_casas_frescura(Z['europa']['frescura']),
             atributos=dic, atributos_europa=dic_eu, amostra=amostra, tacas=tacas, fontes_resultado=fontes_res,
             procedimento=tabela(CAB_CONTA, [linha_conta('método repetido, decisão %s' % t_, B['procedimento ' + k]) for k, t_ in (('T6', '6 h antes'), ('T2', '2 h antes'), ('T0', 'no início'))]
                                 + [linha_conta('20 melhores do treino, decisão %s' % t_, B['carteira ' + k]) for k, t_ in (('T6', '6 h antes'), ('T2', '2 h antes'), ('T0', 'no início'))] + [linha_conta(k.replace('carteira Europa', '20 melhores do treino, Europa').replace('U1 Europa', 'alerta, Europa').replace('U1', 'alerta às').replace('às início', 'no início'), r) for k, r in B.items() if k.startswith(('carteira Europa', 'U1'))], range(1, 11)),
             mercados=tabela(['Casa', 'Recolha', 'Mercado', 'Jogos', 'Selecções', 'Linhas', 'Com odd às 6 h (confirmadas)', 'Com odd às 2 h (confirmadas)', 'Com fecho limpo', 'Com hora da observação', 'Liquidadas'],
                             [(r['casa_de_apostas'], r['recolha'], r['mercado'], mil(r['jogos']), mil(r['seleccoes']), r['linhas'] or '—', '%s (%s)' % (mil(r['com_6h']), mil(r['confirmadas_6h'])), '%s (%s)' % (mil(r['com_2h']), mil(r['confirmadas_2h'])), mil(r['com_fecho']), mil(r['com_hora']), mil(r['liquidadas']))
                              for r in mk.iter_rows(named=True)], range(3, 11)),
             ligas=tabela(['Competição', 'Jogos', 'Com resultado', '1X2 às 2 h', 'Handicap às 2 h', 'Total às 2 h', 'Total no fecho', '1xBet'], [(r['liga'], r['jogos'], r['com_resultado'], r['1x2_T2'], r['handicap_T2'], r['total_T2'], r['total_T0'], r['1xbet']) for r in L.head(15).iter_rows(named=True)], range(1, 8)),
             proprio=tabela(['Onde', 'Aposta', 'Modelo', 'Só o próprio mercado (R²)', 'Todos os mercados (R²)', 'Ganho (95 %)'],
                            [(onde(r['onde']), AP[r['alvo']], r['modelo'], v(r['r2_proprio'], 1, True) + ' %', v(r['r2_todos'], 1, True) + ' %', '%s (%s a %s)' % (v(r['ganho'], 1, True), v(r['ganho_lo'], 1, True), v(r['ganho_hi'], 1, True))) for r in R['proprio_ou_todos']]
                            + [(r['onde'], AP[r['alvo']], r['modelo'], v(r['r2_proprio'], 1, True) + ' %', v(r['r2_mercados'], 1, True) + ' %', '%s (%s a %s)' % tuple(v(x, 1, True) for x in r['ganho_mercados'])) for r in R['proprio_ou_todos_europa']], (3, 4, 5)),
             grupos=tabela(['Tipo de jogo', 'Jogos', 'Mais golos: movimento das 2 h ao início', 't', 'Favorito no handicap', 't'], [(r['grupo'], mil(r['mais']['n']), v(r['mais']['mov'], 2, True) + ' pp', v(r['mais']['t'], 1, True), v(r['ah_fav']['mov'], 2, True) + ' pp', v(r['ah_fav']['t'], 1, True)) for r in R['por_grupo']], range(1, 6)),
             casas_corrige=tabela(['Mercado', 'Pares', 'Jogos', 'A 1xBet corrige (t)', 'A Pinnacle corrige (t)'], [(r['mercado'], mil(r['n']), mil(r['jogos']), '%s (%s)' % (v(r['xbet_segue'][0], 2, True), v(r['xbet_segue'][1], 0, True)), '%s (%s)' % (v(r['pinnacle_segue'][0], 2, True), v(r['pinnacle_segue'][1], 0, True))) for r in R['duas_casas']['ajuste']], range(1, 5)),
             valor_xbet=tabela(['Hora', 'A 1xBet paga acima do justo da Pinnacle', 'Apostas', 'Jogos', 'Valor pela mesma linha da Pinnacle 4 h depois', 'Valor pelo fecho limpo (n)', 'ROI (n)'],
                               [(r['hora'], '%s a %s' % (v(r['de'], 0, True, True), v(r['ate'], 0, True, True)), mil(r['n']), mil(r['jogos']), *('%s (%s a %s)%s' % (*(v(x, 1, True, True) for x in r[k]), ' (%s)' % mil(r['n_' + k]) if k != 'quatro_horas' else '') if r[k] else '—' for k in ('quatro_horas', 'fecho', 'roi'))) for r in R['valor_xbet']], range(2, 7)),
             lideranca=tabela(['Quem mexe', 'Quem segue', 'Treino (t)', 'Validação (t)', 'Teste (t)'], [(r['de'], r['para'], *('%s (%s)' % (v(r[k]['coef'], 2, True), v(r[k]['t'], 1, True)) for k in ('treino', 'validacao', 'teste'))) for r in R['lideranca']], (2, 3, 4)),
             relogio=tabela(['Minutos antes', 'Margem do 1X2', 'Margem do handicap', 'Margem dos totais', 'Valor de Mais golos', 'O mesmo, favorito forte', 'Valor de Menos golos'],
                            [(r['minutos'], *(v(r[k], 2, k.startswith('liq')) + ' %' for k in ('mrg_ml', 'mrg_ah', 'mrg_tot', 'liq_mais', 'liq_mais_forte', 'liq_menos'))) for r in R['relogio']['curva']], range(7)))
    T.update(interaccoes=tab_interaccoes(G['interaccoes']), sequencias_pedido=tab_sequencias(G['sequencias']), caminhos=tab_caminhos(G['caminhos']), confirmacao=tab_confirmacao(R['confirmacao']), assimetria=tab_assimetria(G['assimetria']),
             instantes=tab_instantes(R['perda_por_instante']), excesso=tab_excesso(R['excesso'], R['excesso_europa']), outros_metodos=tab_outros_metodos(M))
    poe_tabelas(T)
    D_ = painel(E, P, X, tot, comb)
    p = AQUI.parents[1] / 'docs' / 'blackbox-dados.json'
    p.write_text(json.dumps(D_, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    print(p.name, round(p.stat().st_size / 1024), 'kB | variáveis', na, ne, '| combinações finais', mil(D_['combinacoes']), 'ensaios', mil(comb), '| classes', D_['classes'])
    return T, D_


if __name__ == '__main__':
    import argparse
    c = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    c.add_argument('--base', required=True)
    c.add_argument('--saida', required=True)
    c.add_argument('--ensaios', nargs='*', default=[])
    a = c.parse_args()
    main(a.base, a.saida, a.ensaios)
