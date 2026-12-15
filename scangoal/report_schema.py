"""Contrato do data/report.json (C1 da revisão de 15/12/2026).

O relatório tem vários consumidores (dashboard e páginas v6, notify, certificação, llm, watch, scripts de auditoria e
corte). Este módulo declara as chaves de topo e as de `brain`, com o tipo, o significado e quem as lê. É a fonte de
`docs/report-schema.md` (`python -m scangoal.report_schema --write-doc`) e dos testes que falham quando o relatório e o
contrato se desencontram.

Versão: `report['schema'] == {'name': SCHEMA_NAME, 'version': SCHEMA_VERSION}`. Subir a versão quando uma chave é
retirada, muda de tipo ou muda de significado; acrescentar uma chave nova não obriga a subir (os consumidores ignoram o
que não conhecem), mas obriga a declará-la aqui.
"""
import sys
from pathlib import Path

SCHEMA_NAME = 'goal-roi/report'
SCHEMA_VERSION = 2   # 2: brain.presentation guarda os jogos por índice (games + game_idx) em vez de game_ids

NUM = (int, float)
OPT_STR = (str, type(None))

# chave: (tipos aceites, significado, consumidores principais)
TOP = {
    'schema': (dict, 'Nome e versão deste contrato.', 'consumidores que queiram verificar compatibilidade'),
    'generated_at_utc': (str, 'Relógio do relatório (ISO 8601 UTC): tudo o resto é o que o sistema sabia neste instante.',
                         'dashboard, v6, notify, certification, llm, scripts de corte'),
    'messages': (int, 'Mensagens do bot lidas (todas as versões contam uma vez).', 'dashboard, v6, scripts de auditoria'),
    'types': (dict, 'Contagem de mensagens por tipo de sinal.', 'v6'),
    'unparsed': (int, 'Mensagens que o parser não reconheceu.', 'dashboard, v6'),
    'unparsed_samples': (list, 'Cabeçalhos das últimas 10 mensagens não reconhecidas.', 'testes v6'),
    'excluded_first_seen_with_result': (int, 'Apostas excluídas: já tinham resultado quando foram lidas pela primeira vez.', 'dashboard, v6'),
    'excluded_edited_before_seen': (int, 'Apostas excluídas: editadas antes da primeira leitura.', 'dashboard, v6'),
    'excluded_burst': (int, 'Apostas excluídas: rajada de mensagens (leitura tardia em bloco).', 'dashboard, v6'),
    'excluded_low_odds': (int, 'Apostas excluídas: odd abaixo do mínimo (parser.MIN_ODDS).', 'dashboard, v6'),
    'audit': (dict, 'Contadores de qualidade dos dados (versões, desacordos com a marca do bot, fontes de resultados, ...).',
              'dashboard, v6, notify, scripts de auditoria'),
    'unique_bets': (int, 'Apostas únicas pela regra fixa.', 'dashboard, v6, scripts de auditoria'),
    'settled_bets': (int, 'Apostas únicas com resultado liquidado.', 'dashboard, v6, notify, scripts de auditoria'),
    'unsettled_market': (int, 'Apostas com resultado final conhecido mas mercado não liquidável por ele.', 'v6'),
    'first_signal_utc': (OPT_STR, 'Hora do primeiro sinal com aposta (None sem apostas).', 'dashboard, v6'),
    'min_settled': (int, 'Mínimo de resultados para o cérebro mudar o estado de uma hipótese (report.MIN_SETTLED).', 'dashboard'),
    'groups': (dict, 'Resumo por grupo de sinais (tipo e fase).', 'dashboard, v6, notify, llm_eval, strategy_board'),
    'accuracy': (dict, 'Taxa de acerto por tipo, só apostas elegíveis.', 'dashboard, v6, scripts de auditoria'),
    'insights': (dict, 'Análise e interpretação sem LLM (scangoal/insights.py).', 'dashboard, v6'),
    'brain': (dict, 'Cérebro de hipóteses: ver a tabela `brain` abaixo.', 'dashboard, v6, notify, certification, llm'),
    'simulation': (dict, 'Simulador de banca.', 'dashboard, v6'),
    'operational': (dict, 'Evidência operacional (sinais decidíveis na hora).', 'dashboard, notify, scripts de corte'),
    'questions': (dict, 'Perguntas pré-definidas (exploratórias).', 'dashboard, v6'),
    'reference_decidable': (dict, 'Referência de sinais decidíveis por grupo (auditoria).', 'nenhum consumidor no repositório'),
    'recent_bets': (list, 'Últimas 60 apostas, mais recente primeiro.', 'dashboard, v6'),
    'unsettled': (list, 'Até 60 apostas por liquidar.', 'dashboard, v6'),
    'matches': (dict, 'Histórias dos jogos das últimas apostas.', 'dashboard, v6, brain, dropping_odds_alerts'),
    'timeline': (list, 'Linha do tempo das apostas (até 600 pontos).', 'dashboard, v6, notify'),
    'daily': (list, 'Resumo por dia.', 'dashboard, v6, notify'),
    'polymarket_over25': (list, 'Indícios Polymarket Over 2,5 pré-jogo.', 'v6, notify'),
}

BRAIN = {
    'rules': (dict, 'Regras e limiares em vigor no cérebro.', 'dashboard, v6, shadow, scripts'),
    'status_rules': (str, 'Identificador das regras de estado (muda a referência dos avisos de estado).', 'notify, certification, scripts de corte'),
    'evidence_scope': (str, 'Âmbito da evidência usada nos estados.', 'v6, notify, scripts de corte'),
    'eligibility': (dict, 'Contagens de exclusão por motivo de elegibilidade.', 'dashboard, v6'),
    'hypotheses': (int, 'Hipóteses no registo visíveis neste relógio.', 'dashboard, v6, notify, llm_eval'),
    'tested': (int, 'Hipóteses com jogos suficientes para serem testadas.', 'dashboard, v6, scripts'),
    'corrected_bar': ((float, type(None)), 'Fasquia corrigida para comparações múltiplas (descritiva).', 'scripts de auditoria'),
    'expected_by_chance': (NUM, 'Quantas hipóteses "boas" seriam de esperar por acaso.', 'dashboard, v6'),
    'multiplicity': (dict, 'Controlo de comparações múltiplas.', 'dashboard, v6, scripts'),
    'counts': (dict, 'Hipóteses por estado.', 'dashboard, v6, notify, strategy_board'),
    'exploratory': (dict, 'Avaliação exploratória (inclui sinais não elegíveis; nunca certifica).', 'scripts de corte'),
    'top': (list, 'Hipóteses em destaque com estatísticas completas.', 'dashboard, v6, notify, llm'),
    'abandoned': (list, 'Hipóteses abandonadas.', 'v6'),
    'status_list': (dict, 'Estado de cada hipótese (referência dos avisos de mudança de estado).', 'dashboard, v6, notify, certification'),
    'board': (dict, 'Quadro em destaque: melhores e piores táticas apostáveis.', 'dashboard'),
    'agenda': (dict, 'Sinais em aberto que encaixam nas melhores táticas.', 'dashboard, v6'),
    'watch': (list, 'Oportunidades atuais para avisos (só as ainda apostáveis neste relógio).', 'dashboard, v6, notify'),
    'track': (dict, 'Acompanhamento das hipóteses propostas.', 'dashboard, v6, llm'),
    'walk_forward': (dict, 'Validação walk-forward.', 'dashboard, v6, scripts'),
    'validation': (dict, 'Estado da certificação (registo de seleções, provas).', 'dashboard, v6, notify, certification'),
    'strategy_board': (dict, 'Quadro de estratégias.', 'dashboard, v6, llm'),
    'presentation': (dict, 'Apresentação por hipótese (estado, certificado, ...). Desde a versão 2, os jogos de cada hipótese são índices `game_idx` na lista única `games` (antes: `game_ids` com os nomes).', 'dashboard, notify'),
    'llm': (list, 'Hipóteses propostas pelo investigador (LLM).', 'dashboard, v6, llm'),
    'llm_total': (int, 'Total de hipóteses do investigador.', 'dashboard, v6'),
    'llm_runs': (int, 'Execuções do investigador.', 'dashboard, v6'),
    'llm_last_run_utc': (OPT_STR, 'Última execução do investigador.', 'v6'),
    'llm_last_outcome': (OPT_STR, 'Resultado da última execução do investigador.', 'v6'),
    'llm_today': (dict, 'Consumo do investigador hoje.', 'dashboard, v6, notify'),
    'llm_evaluation': (dict, 'Avaliação científica do investigador (PR 4).', 'dashboard, v6'),
    'notes': (list, 'Notas recentes do investigador (até 12).', 'dashboard, v6'),
    'entry_points': (list, 'Pontos de entrada (resumo por minuto do sinal).', 'dashboard'),
}


def _check(section, spec, value, problems, prefix=''):
    if not isinstance(value, dict):
        problems.append(f'{prefix or "report"}: expected an object')
        return
    for key in sorted(set(spec) - set(value)):
        problems.append(f'{prefix}{key}: missing')
    for key in sorted(set(value) - set(spec)):
        problems.append(f'{prefix}{key}: not declared in scangoal/report_schema.py ({section})')
    for key in sorted(set(spec) & set(value)):
        types = spec[key][0]
        v = value[key]
        if isinstance(v, bool) and bool not in (types if isinstance(types, tuple) else (types,)):
            problems.append(f'{prefix}{key}: bool where {types} expected')
        elif not isinstance(v, types):
            problems.append(f'{prefix}{key}: {type(v).__name__} where {types} expected')


def problems(report):
    """Lista de desvios do contrato (vazia = conforme)."""
    out = []
    _check('TOP', TOP, report, out)
    if isinstance(report, dict) and isinstance(report.get('brain'), dict):
        _check('BRAIN', BRAIN, report['brain'], out, 'brain.')
    if isinstance(report, dict) and report.get('schema') != {'name': SCHEMA_NAME, 'version': SCHEMA_VERSION}:
        out.append('schema: expected %r' % {'name': SCHEMA_NAME, 'version': SCHEMA_VERSION})
    return out


def _tname(types):
    types = types if isinstance(types, tuple) else (types,)
    names = {int: 'inteiro', float: 'número', str: 'texto', dict: 'objeto', list: 'lista', type(None): 'null'}
    return ' ou '.join(dict.fromkeys(names.get(t, t.__name__) for t in types))


def document():
    lines = ['# Contrato do `report.json`', '',
             'Gerado por `python -m scangoal.report_schema --write-doc` a partir de `scangoal/report_schema.py`. Não editar à mão.',
             '', f'Versão: `{{"name": "{SCHEMA_NAME}", "version": {SCHEMA_VERSION}}}` na chave `schema`. A versão sobe quando uma '
             'chave é retirada, muda de tipo ou de significado; uma chave nova só tem de ser declarada.', '']
    for title, spec in (('Topo', TOP), ('`brain`', BRAIN)):
        lines += [f'## {title}', '', '| Chave | Tipo | Significado | Lida por |', '|---|---|---|---|']
        lines += [f'| `{k}` | {_tname(t)} | {d} | {c} |' for k, (t, d, c) in spec.items()]
        lines.append('')
    return '\n'.join(lines)


DOC = Path(__file__).resolve().parents[1] / 'docs' / 'report-schema.md'

if __name__ == '__main__':
    if '--write-doc' in sys.argv:
        DOC.write_text(document(), encoding='utf-8')
        print('written', DOC)
    else:
        import json
        found = problems(json.loads(Path(sys.argv[1] if len(sys.argv) > 1 else 'data/report.json').read_text(encoding='utf-8')))
        print('\n'.join(found) or 'REPORT_SCHEMA_OK')
        sys.exit(1 if found else 0)
